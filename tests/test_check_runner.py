"""analyse.runner and the exploration it makes: where a run is made changes nothing.

  - sim.Stepper.late_start continues a run as `B@t` only when every tick so far
    is one that run makes too, and then ends exactly as the run made whole
  - runner.shared (prefixes shared in forked copies) and runner.ordered (worker
    processes) give what making each run whole, here, in order gives
  - an exploration's fold and counts are the same with any number of jobs, and
    one resumed from a checkpoint ends as one never stopped
  - --budget all runs everything: nothing left unrun, every start tick

Run:  python3 -m unittest tests.test_check_runner
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
_FIXTURES = ROOT / "tests" / "fixtures" / "checks"

from sigil import cli  # noqa: E402
from sigil.analyse import check as ck  # noqa: E402
from sigil.analyse import runner  # noqa: E402
from sigil.analyse.rules import trace as ct  # noqa: E402
from sigil.model import sim  # noqa: E402

OVERLAP = "trace-204-overlap.sigil"
FORKS = hasattr(os, "fork")


def make_doc(name: str, k: int = 1):
    text = (_FIXTURES / name).read_text(encoding="utf-8")
    return ck.Doc(text, "spec", k, frozenset(ck.CORE_NAMES.values()))


def whole(d, s):
    return sim.simulate(d.sc, s, limits=d.limits, keep=False)


def same_run(a, b) -> bool:
    return (a.scenario, a.outcome, a.end, a.frames) == (b.scenario, b.outcome, b.end, b.frames)


def fold_state(fold) -> tuple:
    return (fold.runs, fold.ignored, fold.ordering, fold.races, fold.joins, fold.cut,
            fold.limit_at, fold.escapes, fold.quiet)


def explored_state(ex) -> tuple:
    return ex._replace(fold=None, runs=tuple(r.scenario for r in ex.runs)), fold_state(ex.fold)


class LateStart(unittest.TestCase):
    def test_every_start_tick_ends_as_the_run_made_whole(self):
        for name in (OVERLAP, "trace-205-flagged.sigil"):
            d = make_doc(name)
            base = sim.Scenario("happy")
            end = whole(d, base).frames[-1].tick
            entries = list(d.prog.entries.get(0, ()))
            continued = refused = 0
            for node in entries:
                for t in range(0, end + 3):
                    s = sim.Scenario(f"{node}@{t}", starts=((node, t),))
                    st = sim.Stepper(d.sc, base, limits=d.limits)
                    while st.t < t and not st.done:
                        st.step(until=t)             # idle ticks skipped, never past t
                    if not st.done:
                        self.assertEqual(st.t, t)
                    if st.done or not st.late_start(s):
                        refused += 1
                        continue
                    continued += 1
                    with self.subTest(doc=name, run=s.name):
                        self.assertTrue(same_run(st.run_out(), whole(d, s)))
            self.assertGreater(continued, 0, name)
            self.assertGreater(refused, 0, name)     # an entry already begun refuses

    def test_skipping_idle_ticks_makes_the_same_run(self):
        # keep=False goes straight past a run's idle ticks; keep=True makes each
        for path in sorted(_FIXTURES.glob("trace-*.sigil")):
            d = make_doc(path.name)
            for s in (sim.scenarios(d.sc) + sim.overlap_runs(d.sc, limits=d.limits))[:40]:
                with self.subTest(doc=path.name, run=s.name):
                    every = sim.simulate(d.sc, s, limits=d.limits)
                    skipped = whole(d, s)
                    self.assertEqual((skipped.outcome, skipped.end, skipped.frames),
                                     (every.outcome, every.end, every.frames[-1:]))

    def test_another_choice_or_tick_is_refused(self):
        d = make_doc(OVERLAP)
        st = sim.Stepper(d.sc, sim.Scenario("happy"), limits=d.limits)
        node = d.prog.entries[0][-1]
        st.step()
        self.assertFalse(st.late_start(sim.Scenario("x", starts=((node, st.t + 1),))))  # not now
        self.assertFalse(st.late_start(sim.Scenario("x", (("cid", "fail"),),
                                                    starts=((node, st.t),))))
        self.assertEqual(st.scenario.name, "happy")


@unittest.skipUnless(FORKS, "needs os.fork")
class Runner(unittest.TestCase):
    def setUp(self):
        self.d = make_doc(OVERLAP)
        self.scenarios = (sim.overlap_runs(self.d.sc, limits=self.d.limits)
                          + [sim.Scenario("happy")])

    def reduce(self, t):
        return (t.scenario.name, t.outcome, t.end["log"])

    def test_shared_prefixes_give_the_whole_runs(self):
        d = self.d
        want = [self.reduce(whole(d, s)) for s in self.scenarios]
        with mock.patch.object(runner, "SHARE_FROM", 0):
            got = runner.shared(self.scenarios, lambda s: sim.Stepper(d.sc, s, limits=d.limits),
                                self.reduce, lambda s: whole(d, s))
        self.assertEqual(got, want)

    def test_workers_give_the_results_in_order(self):
        make = lambda part: [self.reduce(whole(self.d, s)) for s in part]
        serial = list(runner.ordered(self.scenarios, make, 1, chunk=2))
        self.assertEqual(list(runner.ordered(self.scenarios, make, 3, chunk=2)), serial)

    def test_a_reader_that_stops_stops_the_workers(self):
        make = lambda part: [s.name for s in part]
        got = runner.ordered(self.scenarios, make, 2, chunk=1)
        self.assertEqual(next(got), self.scenarios[0].name)
        got.close()                                  # no worker left behind
        with self.assertRaises(ChildProcessError):
            os.waitpid(-1, os.WNOHANG)

    def test_a_stopped_worker_ends_even_under_a_commands_signal_handler(self):
        # a command (sigil view's split) turns SIGTERM into SystemExit; a worker
        # forked under it must still end, not unwind into the code that forked it
        import signal
        before = signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
        try:
            me = os.getpid()
            got = runner.ordered(self.scenarios, lambda part: [s.name for s in part], 2,
                                 chunk=1)
            next(got)
            got.close()
            self.assertEqual(os.getpid(), me)
            with self.assertRaises(ChildProcessError):
                os.waitpid(-1, os.WNOHANG)
        finally:
            signal.signal(signal.SIGTERM, before)

    def test_a_worker_error_is_raised_here(self):
        def make(part):
            raise ValueError("boom")
        with self.assertRaisesRegex(RuntimeError, "boom"):
            list(runner.ordered(self.scenarios, make, 2, chunk=1))


@unittest.skipUnless(FORKS, "needs os.fork")
class Exploration(unittest.TestCase):
    def explore(self, d, budget, **kw):
        tf = ct.TraceFacts(d, ct.state_rules.facts_of(d), budget, d.limits)
        tf.prepare()
        return ct.explore(sim, d.sc, d.k, budget, d.limits, "all", True,
                          notes=lambda run: ct.notes_of(tf, run), keep=False, **kw)

    def test_the_fold_is_the_same_with_any_number_of_jobs(self):
        d = make_doc(OVERLAP)
        with mock.patch.object(runner, "SHARE_FROM", 0), mock.patch.object(runner, "CHUNK", 3):
            one = self.explore(d, 40, jobs=1)
            two = self.explore(d, 40, jobs=2)
            every = self.explore(d, None, jobs=2)
        self.assertEqual(explored_state(one), explored_state(two))
        self.assertGreater(one.fold.runs, 3)
        self.assertGreaterEqual(every.fold.runs, one.fold.runs)

    def test_a_resumed_exploration_ends_as_one_never_stopped(self):
        d = make_doc(OVERLAP)
        straight = self.explore(d, None)

        class Stops(runner.Checkpoint):
            saves = 0

            def save(self, key, state):
                super().save(key, state)
                Stops.saves += 1
                if Stops.saves == 5:
                    raise KeyboardInterrupt

        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "explore.ckpt")
            with self.assertRaises(KeyboardInterrupt):
                self.explore(d, None, checkpoint=Stops(path, every=0), key="k")
            self.assertTrue(os.path.exists(path))
            resumed = self.explore(d, None, checkpoint=runner.Checkpoint(path, every=0),
                                   key="k")
            self.assertFalse(os.path.exists(path))           # removed once it ends
        self.assertEqual(explored_state(resumed), explored_state(straight))

    def test_another_explorations_checkpoint_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "explore.ckpt")
            runner.Checkpoint(path).save("one", {})
            with self.assertRaises(runner.CheckpointMismatch):
                runner.Checkpoint(path).load("two")


class BudgetAll(unittest.TestCase):
    def test_everything_runs_and_says_so(self):
        text = (_FIXTURES / OVERLAP).read_text(encoding="utf-8")
        rep = ck.check(text, budget="all", jobs=1)
        self.assertEqual((rep.limits["budget"], rep.limits["window"]), ("all", "all"))
        d = make_doc(OVERLAP)
        d.exhaustive = True
        ex = ct.trace_facts(ck, d).explored
        self.assertEqual((ex.left_out, ex.states_left_out, ex.overlaps_left_out, ex.budget),
                         (0, 0, 0, None))
        windows = sim.overlap_windows(d.sc, limits=d.limits)
        ticks = sum(w.end - w.start + 1 for w in windows)
        self.assertGreaterEqual(ex.fold.runs, 1)
        planned = ct.Explorer(ct.Plan(sim, d.sc, 1, None, d.limits, "all", False, None, False,
                                      1), ct.Exploring()).overlap_list()
        self.assertGreaterEqual(len(planned), ticks)         # every start tick

    def test_the_flags_read_their_words(self):
        self.assertEqual((cli.budget_arg("all"), cli.budget_arg("12")), ("all", 12))
        self.assertEqual((cli.jobs_arg("auto"), cli.jobs_arg("3")), (None, 3))
        for bad in ("0", "some", "-1"):
            with self.assertRaises(Exception):
                cli.budget_arg(bad)
            with self.assertRaises(Exception):
                cli.jobs_arg(bad)


if __name__ == "__main__":
    unittest.main()
