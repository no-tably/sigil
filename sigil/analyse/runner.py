"""
analyse.runner — making an exploration's runs: in order, in parallel, sharing
prefixes, and the checkpoint a long exploration resumes from.

rules.trace plans what to run and folds what the runs show; this module makes
them. Every run is the
simulator's (deterministic), so where it is made changes nothing: results
come back in the order asked for, the same with one process or many.

  ordered(scenarios, make, jobs)   the result of each scenario, in order:
                  `make(chunk)` makes a chunk's (made here when jobs is 1, or
                  in `jobs` forked worker processes, a few chunks ahead)
  shared(scenarios, start, reduce, simulate)   a chunk's results, sharing
                  prefixes: the runs that differ from one base run only by a
                  later entry's start tick (`B@t`) are continued from that
                  base, stepped to t, in a forked copy of the process
                  (sim.Stepper.late_start); any other run is made whole
  Checkpoint(path)   an exploration's state, saved and read back by key

Processes need os.fork (POSIX); without it (Windows, the browser playground)
everything is made here, whole. Standard library only; selectors and signal are
imported only where processes are made.
"""

from __future__ import annotations

import contextlib
import gc
import os
import pickle
import struct
import time
import traceback
from typing import Callable, Iterator, NamedTuple, Optional

# Scenarios per chunk a worker makes at once, and chunks asked for ahead of the
# one the caller reads next, per worker: enough to keep every worker busy, few
# enough that what comes back early stays small.
CHUNK = 32
AHEAD = 2

# A run shares its base run's prefix only when the prefix is at least this many
# ticks: below it, making the run whole costs less than forking a copy.
SHARE_FROM = 256


# A run makes and drops a great many small objects, few of them in cycles; the
# collector's default (a pass every 700 allocations) spends about a fifth of an
# exploration's time finding little.
FEW_COLLECTIONS = 100_000


@contextlib.contextmanager
def few_collections(first: int = FEW_COLLECTIONS) -> Iterator[None]:
    """The cyclic garbage collector's first-generation threshold raised to
    `first` while the block runs (workers forked in it keep it), then put back."""
    before = gc.get_threshold()
    gc.set_threshold(first, *before[1:])
    try:
        yield
    finally:
        gc.set_threshold(*before)


def can_fork() -> bool:
    return hasattr(os, "fork")


def jobs_for(asked: Optional[int]) -> int:
    """The worker processes to use: `asked` (None: one per CPU), one where the
    platform cannot fork."""
    if not can_fork():
        return 1
    if asked is None:
        return max(1, os.cpu_count() or 1)
    return max(1, asked)


# ---------------------------------------------------------------------------
# Making a chunk, sharing prefixes
# ---------------------------------------------------------------------------

def base_of(scenario) -> Optional[tuple]:
    """(base scenario, entry, tick) of a run that only starts one entry late
    (`B@t`, `dev+B@t`); None for any other."""
    if len(scenario.starts) != 1:
        return None
    node, t = scenario.starts[0]
    if t < SHARE_FROM:
        return None
    return scenario._replace(name="", label="", starts=()), node, t


def shared(scenarios: list, start: Callable, reduce: Callable, simulate: Callable) -> list:
    """reduce(trace) of each scenario's run, in order. `start(scenario)` is a
    sim.Stepper on it, `simulate(scenario)` its whole Trace. The runs of one base
    (base_of) are made from one Stepper of it: stepped to each one's tick in
    turn, forked there, and the copy continued as that run (late_start; a run it
    refuses is made whole in the copy). Without os.fork, or alone with its base,
    a run is made whole."""
    out: list = [None] * len(scenarios)
    groups: dict = {}
    for i, s in enumerate(scenarios):
        b = base_of(s) if can_fork() else None
        if b is None:
            out[i] = reduce(simulate(s))
        else:
            groups.setdefault(b[0], []).append((b[2], i))
    for base, members in groups.items():
        if len(members) == 1:
            (_t, i), = members
            out[i] = reduce(simulate(scenarios[i]))
            continue
        stepper = start(base)
        for t, i in sorted(members):
            while stepper.t < t and not stepper.done:
                stepper.step(until=t)
            if stepper.done:             # the base ended first: nothing to share
                out[i] = reduce(simulate(scenarios[i]))
            else:
                out[i] = forked(lambda s=scenarios[i]: reduce(
                    stepper.run_out() if stepper.late_start(s) else simulate(s)))
    return out


def forked(make: Callable):
    """make() computed in a forked copy of this process, its result read back
    (the copy changes nothing here)."""
    r, w = os.pipe()
    pid = os.fork()
    if pid == 0:                         # the copy
        def body() -> None:
            os.close(r)
            try:
                data = pickle.dumps(("ok", make()), pickle.HIGHEST_PROTOCOL)
            except BaseException:        # noqa: BLE001 — reported in the parent
                data = pickle.dumps(("error", traceback.format_exc()))
            _write_all(w, data)
        _as_child(body)
    os.close(w)
    try:
        data = _read_to_end(r)
    finally:
        os.close(r)
        os.waitpid(pid, 0)
    status, value = pickle.loads(data)
    if status != "ok":
        raise RuntimeError(f"a shared run failed:\n{value}")
    return value


# ---------------------------------------------------------------------------
# In order, in parallel
# ---------------------------------------------------------------------------

def chunks(items: list, size: int) -> list:
    return [items[i:i + size] for i in range(0, len(items), size)]


def ordered(scenarios: list, make: Callable, jobs: int, chunk: int = CHUNK) -> Iterator:
    """make's result for each scenario, in order: `make(chunk)` returns a chunk's
    results. With jobs 1 (or nothing to share out) every chunk is made here, one
    as it is read; otherwise in `jobs` forked workers, AHEAD chunks a worker
    ahead of the reader. A caller that stops reading stops the workers."""
    parts = chunks(scenarios, chunk)
    if jobs <= 1 or len(parts) <= 1 or not can_fork():
        for part in parts:
            yield from make(part)
        return
    pool = _Pool(make, min(jobs, len(parts)))
    try:
        yield from pool.results(parts)
    finally:
        pool.stop()


class _Worker(NamedTuple):
    pid: int
    tasks: int        # write end: chunks to make
    results: int      # read end: what came of them


class _Pool:
    """Worker processes forked from this one (so each holds the document and its
    facts already), each making one chunk at a time."""

    def __init__(self, make: Callable, n: int):
        self.workers = [self._fork(make) for _ in range(n)]

    @staticmethod
    def _fork(make: Callable) -> _Worker:
        import signal                    # a platform that forks has it
        task_r, task_w = os.pipe()
        result_r, result_w = os.pipe()
        pid = os.fork()
        if pid == 0:
            def body() -> None:
                os.close(task_w)
                os.close(result_r)
                signal.signal(signal.SIGINT, signal.SIG_IGN)     # the parent stops it
                _serve(make, task_r, result_w)
            _as_child(body)
        os.close(task_r)
        os.close(result_w)
        return _Worker(pid, task_w, result_r)

    def results(self, parts: list) -> Iterator:
        import selectors
        sel = selectors.DefaultSelector()
        for wk in self.workers:
            sel.register(wk.results, selectors.EVENT_READ, wk)
        idle, done, sent, nxt = list(self.workers), {}, 0, 0
        window = AHEAD * len(self.workers)
        while nxt < len(parts):
            while idle and sent < len(parts) and sent - nxt < window:
                _send(idle.pop().tasks, (sent, parts[sent]))
                sent += 1
            if nxt in done:
                yield from done.pop(nxt)
                nxt += 1
                continue
            for key, _ in sel.select():
                wk = key.data
                status, ident, value = _recv(wk.results)
                if status != "ok":
                    raise RuntimeError(f"a worker failed making runs:\n{value}")
                done[ident] = value
                idle.append(wk)
        sel.close()

    def stop(self) -> None:
        import signal
        for wk in self.workers:
            try:
                os.kill(wk.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        for wk in self.workers:
            os.close(wk.tasks)
            os.close(wk.results)
            try:
                os.waitpid(wk.pid, 0)
            except ChildProcessError:
                pass


def _as_child(body: Callable) -> None:
    """Run body() as a forked copy, then end the copy: it never returns into the
    code that forked it, whatever body raises. The copy may hold the parent's
    signal handlers (a command's SIGTERM → SystemExit), so it takes the default
    SIGTERM back first: the parent's stop ends it."""
    import signal
    code = 0
    try:
        signal.signal(signal.SIGTERM, signal.SIG_DFL)
        body()
    except BaseException:                # noqa: BLE001 — nothing to return to
        code = 1
    finally:
        os._exit(code)


def _serve(make: Callable, tasks: int, results: int) -> None:
    """A worker's loop: make each chunk it is sent, send back what came of it."""
    while True:
        try:
            ident, part = _recv(tasks)
        except EOFError:
            return
        try:
            reply = ("ok", ident, make(part))
        except BaseException:            # noqa: BLE001 — reported in the parent
            reply = ("error", ident, traceback.format_exc())
        _send(results, reply)


# ---------------------------------------------------------------------------
# Messages over pipes: a length, then a pickle
# ---------------------------------------------------------------------------

_LEN = struct.Struct("<Q")


def _send(fd: int, obj) -> None:
    data = pickle.dumps(obj, pickle.HIGHEST_PROTOCOL)
    _write_all(fd, _LEN.pack(len(data)) + data)


def _recv(fd: int):
    n = _LEN.unpack(_read_exactly(fd, _LEN.size))[0]
    return pickle.loads(_read_exactly(fd, n))


def _write_all(fd: int, data: bytes) -> None:
    view = memoryview(data)
    while view:
        view = view[os.write(fd, view):]


def _read_exactly(fd: int, n: int) -> bytes:
    parts, left = [], n
    while left:
        chunk = os.read(fd, min(left, 1 << 20))
        if not chunk:
            raise EOFError("the pipe closed")
        parts.append(chunk)
        left -= len(chunk)
    return b"".join(parts)


def _read_to_end(fd: int) -> bytes:
    parts = []
    while True:
        chunk = os.read(fd, 1 << 20)
        if not chunk:
            return b"".join(parts)
        parts.append(chunk)


# ---------------------------------------------------------------------------
# Checkpoints
# ---------------------------------------------------------------------------

class CheckpointMismatch(ValueError):
    """The checkpoint file holds another exploration's state."""


class Checkpoint:
    """An exploration's state in a file, written whole (a temporary file renamed
    over it) at most every `every` seconds, and read back by `key` (what the
    exploration is of: the document, its mode and bounds: check.Doc's
    exploration_key) and `version` (the sigil that wrote it: the command passes
    its own). The file is a pickle: it is this user's own state, read only from
    the path they give."""

    def __init__(self, path: str, every: float = 30.0, clock: Callable = time.monotonic,
                 version: str = ""):
        self.path = path
        self.version = version
        self.every = every
        self.clock = clock
        self._last = clock()

    def load(self, key: str):
        """The state saved under `key` (None: no file yet). Raises
        CheckpointMismatch when the file is another exploration's."""
        try:
            with open(self.path, "rb") as fh:
                saved_key, state = pickle.load(fh)
        except FileNotFoundError:
            return None
        if saved_key != (self.version, key):
            raise CheckpointMismatch(
                f"{self.path} is the checkpoint of another exploration (another "
                "document, mode, bounds or sigil version): remove it or give another path")
        return state

    def due(self) -> bool:
        return self.clock() - self._last >= self.every

    def save(self, key: str, state) -> None:
        tmp = f"{self.path}.tmp"
        with open(tmp, "wb") as fh:
            pickle.dump(((self.version, key), state), fh, pickle.HIGHEST_PROTOCOL)
        os.replace(tmp, self.path)
        self._last = self.clock()

    def clear(self) -> None:
        """The exploration finished: its checkpoint is removed."""
        try:
            os.remove(self.path)
        except FileNotFoundError:
            pass
