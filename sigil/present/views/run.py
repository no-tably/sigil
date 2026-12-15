"""
views/run.py — the run view of sigil view: one simulated run drawn as a timeline.

Not a command: the app loads it. The other three views draw the design (what
can happen); this one draws a trace (what did happen in one run): who acted,
when, in what order, for how long, waiting on whom, on which instance, and how
each call ended. Time (sim ticks) runs left to right, one column a tick, under
a ruler; one lane per participant, composition instance and recursion level,
in the order they first acted.

                      0         10        20        30
      (Shopper)       █░░░░░░░░░░░░░░░░░░░░░░░░░░░░░✕   episode 1's entry; fails
      [API]           ╰──▶██░░░░█░░░░█░░░░█░░░░█░░░░✕   routes the failure; fails
      [Payments]           ╰───✖╰───✖╰───✖╰───✖│        4 attempts, each fails
      <PaymentFailed>                          ╰──✖◆    lands from [API]'s route

A bar per activation: █ working, ░ waiting (on a call it made, a deeper
activation of its task, the members it awaits), ◆ an event landing, then ✕ it
failed or ⊘ it was cancelled. A call is drawn at its send tick: a vertical from
the sender's lane to the receiver's, the transit along the receiver's lane in
the arrow's stroke (─ ╌ ━ ═ ┄) to its head (▶, ✖ for `!>`) in the tick before
the callee's first cell; an attempt failing on arrival ends ✖ with no bar,
retries repeat the segment, a race's loser ends ⊘; a reply runs on the callee's
lane from its last cell to ↩. A recursion's levels are sub-rows `↻k` under the
lane (flame-chart style), the deepest ending ┤ where the depth limit stopped
it; an activation that runs while one on its lane still does (another task's)
takes a sub-row `∥k` under it; a self-call is a ↺ pulse in the bar, a host op ⇱; an actor reached with no
work of its own •. A spawned instance's lane forks from its spawner by the `=>`
hop itself and carries ◌ while that hop flies. Each lane has a note in plain
words (n: run notes → the design's notes on the node → off).

Episodes: one beginning after the run went quiet has a ┆ boundary before it
and `epN` on the ruler at its start; one beginning while another runs (a
scenario's `Entry@t`) only the `epN` start mark — its lanes run beside the
others', a lane busy in two at once on a `∥k` sub-row — and under the drawing
a legend names each episode begun, `ep2 (Author)@40`, ▸ on the running ones.
Such an episode's start mark and legend item take its run colour (theme
section `run`), as its tokens do in the graph, tree and flow views.

During a run the playhead (▼ on the ruler, ┊ down the blank cells) is the
frame's tick: nothing right of it is drawn and lanes appear when they are born;
tokens ride the transits (● out, ○ a reply). Without a scenario chosen the view
draws the happy run's final frame and says so. Given a width the notes move
below the drawing, then the timeline wraps into bands (each with its own ruler
and the lanes active in it), then labels are cut. Long quiet stretches fold
into one ≈ column. The ruler says where a loop's next iteration starts (`↺2`).

compose_run() returns the rows the app prints, the same shape as the other
views' compose functions; the facts are sim.timeline()'s. Drawing primitives
and styles come from sigil.present.kit (read as kit.NAME, so a theme change reaches
them); colours are theme roles only.
"""

from __future__ import annotations

import bisect
import re
from typing import NamedTuple, Optional

from sigil.present import kit
from sigil.model import scene
from sigil.model import sim


# ---------------------------------------------------------------------------
# Glyphs and constants
# ---------------------------------------------------------------------------

WORK, WAIT, LANDS = "█", "░", "◆"
FAILED, CANCELLED = "✕", "⊘"
FAILS = "✖"                         # an attempt failing on arrival (and `!>`'s head)
REPLY, TOKEN_OUT, TOKEN_BACK = "↩", "●", "○"
SELF, HOST, BASE, REACHED = "↺", "⇱", "┤", "•"
PENDING = "◌"                      # a spawned lane whose spawn hop still flies
EPISODE, QUIET, NOW, NOW_COL, RUNNING = "┆", "≈", "▼", "┊", "▸"
LEVEL = "↻"
PAR = "∥"                          # `∥k`: a lane's k-th row of activations at once
ITERATION = "↺"                    # `↺k` on the ruler: a loop's k-th iteration starts
GUTTER = 2                         # the ▸ column and a space before the labels
LABEL_MAX = 24                     # a longer label is cut with …
NOTE_GAP = 3                       # columns between the timeline and the notes
NOTE_MIN = 16                      # notes sit beside the drawing with this many columns left
QUIET_RUN = 3                      # a quiet stretch longer than this folds into one ≈ column
BAND_FROM = 0.6                    # a band's cut is chosen in the last 40% of its width
BAND_MIN = 8                       # a band's fewest columns: labels are cut to leave them
LABEL_MIN = 4                      # the labels are never cut narrower than this
RUN_NOTES = ("run", "design", "off")   # n in the run view: run notes → the design's → off

_U, _R, _D, _L = kit.U, kit.R, kit.D, kit.L
_ROUND = {_U | _R: "╰", _D | _R: "╭", _U | _L: "╯", _D | _L: "╮",
          _U | _D | _R: "├", _U | _D | _L: "┤", _L | _R | _D: "┬", _L | _R | _U: "┴",
          _U | _D | _L | _R: "┼"}
_VERTICAL = {"light": "│", "dashed": "╎", "heavy": "┃", "double": "║", "dotted": "┆",
             "hdash": "╏"}
_HORIZONTAL = {"light": "─", "dashed": "╌", "heavy": "━", "double": "═", "dotted": "┄",
               "hdash": "╍"}


def _head(kind: str) -> str:
    """A transit's head, as the flow view draws it: ✖ for `!>`, else ▶."""
    return FAILS if kind == "!>" else "▶"


# ---------------------------------------------------------------------------
# Styles — theme roles only
# ---------------------------------------------------------------------------

def _kind_of(scn, nid: str) -> str:
    sn = scn.nodes.get(nid)
    if sn is None:
        return ""
    return "hole" if sn.node.is_hole else sn.node.kind


def _kind_colour(kind: str):
    return kit.HOLE_COLOR if kind == "hole" else kit.kind_color(kind)


def _wire_style(scn, wire, bold: bool = False) -> tuple:
    w = next((x for x in scn.wires if x.ident == wire), None)
    if w is None:
        return (kit.EDGE_DEFAULT, None, bold)
    return (kit.colour_of(scene.wire_colour(w, _kind_of(scn, w.src))), None, bold)


def _styles() -> dict:
    dim = (kit.GREY["dim"], None, False)
    return {"dim": dim, "mid": (kit.GREY["mid"], None, False),
            "error": (kit.SEVERITY_COLOR["error"], None, True),
            "op": kit.SYNTAX["operator"], "frame": kit.FRAME_STYLE,
            "section": kit.SECTION_STYLE, "note": kit.NOTE_TEXT_STYLE,
            "now": (kit.GREY["light"], None, True)}


# ---------------------------------------------------------------------------
# The grid — cells by (row, column); lines kept as direction masks so corners,
# junctions and crossings resolve, glyph cells (bars, heads, marks) over them
# ---------------------------------------------------------------------------

_BLANK = (" ", None, "")      # a cell with nothing in it, as _Grid.glyph gives it


class _Grid:
    def __init__(self):
        self.cells: dict = {}      # (r, c) → (glyph, style, kind): bar | head | mark | token
        self.lines: dict = {}      # (r, c) → [mask, stroke, style]

    def put(self, r: int, c: int, glyph: str, style, kind: str) -> None:
        self.cells[(r, c)] = (glyph, style, kind)

    def bar_at(self, r: int, c: int) -> bool:
        return self.cells.get((r, c), ("", None, ""))[2] == "bar"

    def free(self, r: int, c: int) -> bool:
        return (r, c) not in self.cells

    def line(self, r: int, c: int, mask: int, stroke: str, style) -> None:
        cur = self.lines.setdefault((r, c), [0, stroke, style])
        cur[0] |= mask

    def by_row(self) -> dict:
        """{row: {column: glyph(row, column)}} for every cell not blank — the
        drawn grid read row by row (a cell missing is _BLANK)."""
        out = {}
        for r, c in self.lines.keys() | self.cells.keys():
            out.setdefault(r, {})[c] = self.glyph(r, c)
        return out

    def glyph(self, r: int, c: int):
        """(glyph, style, kind) of a cell: a glyph cell, else its line, else blank."""
        if (r, c) in self.cells:
            return self.cells[(r, c)]
        if (r, c) in self.lines:
            mask, stroke, style = self.lines[(r, c)]
            if mask in (_L, _R, _L | _R):
                return _HORIZONTAL.get(stroke, "─"), style, "line"
            if mask in (_U, _D, _U | _D):
                return _VERTICAL.get(stroke, "│"), style, "vertical"
            return _ROUND.get(mask, "┼"), style, "line"
        return _BLANK


# ---------------------------------------------------------------------------
# Columns — one a tick; long quiet stretches fold into one ≈ column
# ---------------------------------------------------------------------------

class _Cols(NamedTuple):
    of: dict                   # tick → column
    n: int                     # columns
    quiet: frozenset           # the ≈ columns
    tick_at: dict              # column → its first tick


def _columns(tl, busy: set) -> _Cols:
    """A column per tick 0 … tl.last, except a run of more than QUIET_RUN ticks
    not in `busy` (nothing sets out, lands, enters or leaves) keeps its first
    and last tick and one ≈ column between."""
    of, quiet, tick_at, c, t = {}, set(), {}, 0, 0
    while t <= tl.last:
        if t not in busy:
            end = t
            while end + 1 <= tl.last and end + 1 not in busy:
                end += 1
            if end - t + 1 > QUIET_RUN:
                of[t], tick_at[c] = c, t
                quiet.add(c + 1)
                tick_at[c + 1] = t + 1
                for x in range(t + 1, end):
                    of[x] = c + 1
                of[end], tick_at[c + 2] = c + 2, end
                c, t = c + 3, end + 1
                continue
        of[t], tick_at[c] = c, t
        c, t = c + 1, t + 1
    return _Cols(of, c, frozenset(quiet), tick_at)


def _busy_ticks(tl) -> set:
    """The ticks never folded into ≈: the run's first and last, each where
    something happens on a drawn lane or inside a fold (tl.hidden: a host busy
    on hidden internals isn't quiet), a mark, an iteration, an episode's edge."""
    out = {0, tl.last} | sim.change_ticks(tl.spans, tl.moves) | tl.hidden
    out |= {m.t for m in tl.marks}
    out |= {it.t for it in tl.iterations}
    for _k, t, _n in tl.episodes:
        out |= {t, t - 1}
    return out


# ---------------------------------------------------------------------------
# Painting one frame of the timeline
# ---------------------------------------------------------------------------

class _Frame(NamedTuple):
    grid: _Grid
    rows: dict                 # lane key → row index
    lanes: tuple               # the lanes drawn (born by the tick), in order
    running: frozenset         # lane keys working at the tick
    cols: _Cols
    tick: int                  # the playhead's tick
    final: bool                # the run's last frame
    together: frozenset = frozenset()   # episodes (k) begun while another ran
    outside: Optional[tuple] = None     # the lane standing for those outside a slice
    n_outside: int = 0                  # how many lanes it stands for


def _paint(tl, scn, tick: int, final: bool, probe: bool = False,
           keep: frozenset = frozenset(), together: frozenset = frozenset(),
           inside: Optional[frozenset] = None) -> _Frame:
    """The grid of the timeline clipped at `tick`: bars, transits and their
    verticals, marks, the episode boundaries, the playhead and the tokens.
    `keep`: ticks never folded into ≈ (where the ruler marks a finding).
    `together`: the episodes (k) that begin while another runs (overlaps):
    each has only its start mark on the ruler (_marks), no ┆ boundary — a
    boundary is drawn before an episode that begins after the run went quiet.
    `inside`: a slice's node ids — the lanes of every other node share one
    last row (_Frame.outside), drawn dim."""
    cols = _columns(tl, _busy_ticks(tl) | ({tick} if not final else set()) | keep)
    lanes = tuple(ln for ln in tl.lanes if ln.born <= tick)
    out_key, n_out = None, 0
    if inside is not None:
        out = [ln for ln in lanes if ln.node not in inside]
        lanes = tuple(ln for ln in lanes if ln.node in inside)
        rows = {ln.key: r for r, ln in enumerate(lanes)}
        if out:
            out_key, n_out = out[0].key, len(out)
            rows.update({ln.key: len(lanes) for ln in out})
            lanes += (out[0],)
    else:
        rows = {ln.key: r for r, ln in enumerate(lanes)}
    g = _Grid()
    st = _styles()
    col = cols.of
    kinds = {}
    for ln in tl.lanes:
        if ln.key in rows:
            kinds[ln.key] = _kind_of(scn, ln.node)
    running = set()
    for s in tl.spans:                                         # bars
        r = rows.get(s.lane)
        if r is None or s.enter > tick:
            continue
        colour = _kind_colour(kinds[s.lane])
        work = (colour, None, False)
        wait = (kit.faded(colour, kit.SIM_TRAIL, "trail"), None, False)
        leave = s.leave if s.leave is not None else tl.last + 1
        stop = max(leave, s.enter + 1)
        # The waits swept once in order of start (t only grows): t waits when a
        # wait begun by t ends after it — a long span with many waits stays linear.
        waits, w_at, w_end = sorted(s.waits), 0, None
        for t in range(s.enter, min(stop, tick + 1)):
            while w_at < len(waits) and waits[w_at][0] <= t:
                w_end = waits[w_at][1] if w_end is None else max(w_end, waits[w_at][1])
                w_at += 1
            waiting = w_end is not None and t < w_end
            if t == s.enter and kinds[s.lane] == "event":
                g.put(r, col[t], LANDS, (kit.kind_color("event"), None, False), "bar")
            elif waiting:
                if not g.bar_at(r, col[t]) or g.cells[(r, col[t])][0] == WAIT:
                    g.put(r, col[t], WAIT, wait, "bar")
            else:
                g.put(r, col[t], WORK, work, "bar")
            if t == tick and not waiting:
                running.add(s.lane)
        if s.leave is not None and s.leave <= tick and s.how in ("failed", "cancelled"):
            c = col[stop] if stop in col else None
            if c is not None and g.free(r, c):
                g.put(r, c, FAILED if s.how == "failed" else CANCELLED,
                      st["error"] if s.how == "failed" else st["dim"], "head")
    for m in tl.marks:                                         # pulses, host ops, base cases
        r = rows.get(m.lane)
        if r is None or m.t > tick:
            continue
        glyph, style = {"self": (SELF, st["op"]), "host": (HOST, st["op"]),
                        "base": (BASE, st["mid"])}[m.what]
        g.put(r, col[m.t], glyph, style, "mark" if m.what != "base" else "head")
        if m.t == tick and m.what != "base":
            running.add(m.lane)
    for m in tl.moves:
        if m.start > tick:
            continue
        _paint_move(g, m, rows, col, tick, scn, st)
    for k, t, _n in tl.episodes[1:]:                           # episode boundaries
        if k in together:
            continue
        c = col.get(t - 1)
        if c is not None and t - 1 <= tick:
            for r in range(len(lanes)):
                if g.glyph(r, c)[2] == "":
                    g.put(r, c, EPISODE, st["frame"], "rule")
    if not final:                                              # the playhead
        c = col[tick]
        for r in range(len(lanes)):
            if g.glyph(r, c)[2] == "":
                g.put(r, c, NOW_COL, st["dim"], "rule")
    if probe:
        c = col[tick]
        for (r, cc), (glyph, style, kind) in list(g.cells.items()):
            if cc == c and kind in ("bar", "token", "mark", "head"):
                g.cells[(r, cc)] = (glyph, kit.Probe(style or (None, None, False)), kind)
    if out_key is not None:                                    # the outside lane: dim
        r_out = len(lanes) - 1
        for (r, c), (glyph, style, kind) in list(g.cells.items()):
            if r == r_out and kind not in ("", "rule"):
                g.cells[(r, c)] = (glyph, st["dim"], kind)
    return _Frame(g, rows, lanes, frozenset(running), cols, tick, final, together,
                  out_key, n_out)


def _paint_move(g: _Grid, m, rows: dict, col: dict, tick: int, scn, st: dict) -> None:
    """One hop: a reply along its callee's lanes to ↩; anything else a vertical
    at its send tick from the sender's lane to each receiver's, the transit
    along the receiver's lane to its head (✖ / ⊘ where an attempt failed or was
    cancelled, • an actor reached, ⇱ a host's side), its token at the tick."""
    style = _wire_style(scn, m.wire)
    stroke = kit._stroke(m.kind)
    end = m.end if m.end is not None else tick + 1
    flying = m.end is None or m.end > tick
    if m.back:
        for k in m.src:
            r = rows.get(k)
            if r is None:
                continue
            if m.how == "cancelled" and m.end is not None and m.end <= tick:
                for t in range(m.start, m.end):
                    _hline(g, r, col[t], stroke, style)
                g.put(r, col[m.end], CANCELLED, st["dim"], "head")
                continue
            for t in range(m.start, min(end - 1, tick + 1)):
                _hline(g, r, col[t], stroke, style)
            if not flying and end - 1 >= m.start:
                g.put(r, col[end - 1], REPLY, st["op"], "head")
            elif flying and tick >= m.start and tick < end:
                g.put(r, col[tick], TOKEN_BACK, (style[0], None, True), "token")
        return
    srcs = [rows[k] for k in m.src if k in rows]
    dsts = sorted(rows[k] for k in m.dst if k in rows)
    if not srcs or not dsts:
        return
    c0 = col[m.start]
    top_src, low_src = min(srcs), max(srcs)
    vstyle = style
    above = [r for r in dsts if r < top_src]
    below = [r for r in dsts if r > low_src]
    for group, toward in ((below, _U), (above, _D)):
        if not group:
            continue
        if toward == _U:
            src_r, far = top_src, max(group)
            span = range(src_r, far + 1)
        else:
            src_r, far = low_src, min(group)
            span = range(far, src_r + 1)
        away = _D if toward == _U else _U
        for r in span:
            if r == src_r:
                if g.bar_at(r, c0) or not g.free(r, c0):
                    continue
                mask = away | (_L if g.bar_at(r, c0 - 1) or (r, c0 - 1) in g.lines else 0)
                g.line(r, c0, mask, stroke, vstyle)
            elif r == far:
                g.line(r, c0, toward | _R, stroke, vstyle)
            elif r in group:
                g.line(r, c0, _U | _D | _R, stroke, vstyle)
            elif r in srcs or g.bar_at(r, c0) or not g.free(r, c0):
                continue
            else:
                g.line(r, c0, _U | _D, stroke, vstyle)
    same = [r for r in dsts if top_src <= r <= low_src]
    for r in same:                                 # a lane calling another instance on its row
        if g.free(r, c0):
            g.line(r, c0, _R, stroke, vstyle)
    for r in dsts:
        _transit(g, r, m, col, tick, end, flying, stroke, style, st)


def _hline(g: _Grid, r: int, c: int, stroke: str, style) -> None:
    if g.free(r, c):
        g.line(r, c, _L | _R, stroke, style)


def _transit(g: _Grid, r: int, m, col: dict, tick: int, end: int, flying: bool,
             stroke: str, style, st: dict) -> None:
    ended = m.how in ("failed", "cancelled")
    last_stroke = end - 1 if ended else end - 2
    for t in range(m.start + 1, min(last_stroke, tick) + 1):
        _hline(g, r, col[t], stroke, style)
    if flying:
        if m.start < tick < end:
            g.put(r, col[tick], TOKEN_OUT, (style[0], None, True), "token")
        return
    if ended:
        g.put(r, col[end], FAILS if m.how == "failed" else CANCELLED,
              st["error"] if m.how == "failed" else st["dim"], "head")
        return
    if end - 1 > m.start and g.free(r, col[end - 1]):
        g.put(r, col[end - 1], _head(m.kind), style, "head")
    if m.how == "reached" and g.free(r, col[end]):
        g.put(r, col[end], REACHED, st["mid"], "head")
    elif m.how == "opaque" and g.free(r, col[end]):
        g.put(r, col[end], HOST, st["op"], "head")


# ---------------------------------------------------------------------------
# Labels, the ruler, notes
# ---------------------------------------------------------------------------

def _shows_ordinal(tl, prog) -> set:
    """The nodes whose lanes are labelled `·k`: two instances or more, or a
    dynamic, optional or spawned child."""
    n = {}
    for ln in tl.lanes:
        if ln.inst is not None:
            n.setdefault(ln.node, set()).add(ln.inst)
    out = {nid for nid, s in n.items() if len(s) > 1}
    for _ui, _k, t in prog.tree:
        if t.spawn or t.rel in ("$", "?"):
            out.add(t.node)
    return out


def _name(scn, nid: str) -> str:
    sn = scn.nodes.get(nid)
    return kit.node_label(sn.node) if sn is not None else nid


def _inst_name(scn, key, numbered: set) -> str:
    """An instance key as a label: `[Bullet·1]`, or `[Ship]` when its node
    has one instance."""
    label = _name(scn, key[0])
    if key[0] not in numbered:
        return label
    sn = scn.nodes.get(key[0])
    close = kit.KINDS.get(sn.node.kind, {}).get("close", "]") if sn is not None else "]"
    return label[:len(label) - len(close)] + f"·{key[1]}" + close if close else label


def _label_text(ln, scn, numbered: set) -> str:
    if ln.par > 1:
        return f"{PAR}{ln.par}"
    if ln.levels:
        return f"{LEVEL}{ln.levels[0]}‥{LEVEL}{ln.levels[1]}"
    if ln.level > 1:
        return f"{LEVEL}{ln.level}"
    label = _name(scn, ln.node)
    sn = scn.nodes.get(ln.node)
    close = kit.KINDS.get(sn.node.kind, {}).get("close", "]") if sn is not None else "]"
    if ln.fold:
        opener = label[:len(label) - len(close) - len(sn.node.name if sn else "")]
        return f"{opener}…×{len(ln.fold)} more{close}"
    if ln.inst is not None and ln.node in numbered:
        return label[:len(label) - len(close)] + f"·{ln.inst[1]}" + close
    return label


def _cut(text: str, n: int) -> str:
    return text if kit.cell_width(text) <= n else kit.cut_cells(text, n - 1) + "…"


def _label_runs(ln, scn, numbered: set, tick: int, marks) -> list:
    text = _cut(_label_text(ln, scn, numbered), LABEL_MAX)
    st = _styles()
    if ln.level > 1 or ln.levels or ln.par > 1:
        runs = [(text, st["op"])]
    else:
        kind = _kind_of(scn, ln.node)
        runs = (kit.glyph_runs(text, kind) if kind not in ("", "state", "hole")
                else [(text, (_kind_colour(kind), None, False))])
    if ln.spawned is not None and ln.spawned > tick:
        runs.append((" " + PENDING, st["mid"]))
    if marks:
        runs += kit.check_runs(marks)
    return runs


SCALE_GAP = 2                             # blanks between two of the ruler's scale labels
STEPS = (1, 2, 5, 10, 20, 50, 100)        # a crowded ruler shows every step-th `↺k`


class _Mark(NamedTuple):
    """A label on the ruler: its column, text and style, and the tick from
    which a run draws it (None: from the start — the scale, an episode)."""
    col: int
    text: str
    style: object
    due: Optional[int] = None
    scale: bool = False        # the time scale's (≈, a tick): SCALE_GAP blanks from another


def _scale(fr: _Frame, tl) -> list:
    """The ruler's time scale, in the order it is placed: tick 0 (where the
    scale starts), ≈ on each folded stretch, the other ticks at multiples of
    10, the last tick."""
    st = _styles()
    tens = [_Mark(fr.cols.of[t], str(t), st["dim"], scale=True)
            for t in range(0, tl.last + 1, 10)
            if t in fr.cols.of and fr.cols.of[t] not in fr.cols.quiet]
    out = tens[:1] + [_Mark(c, QUIET, st["dim"], scale=True) for c in sorted(fr.cols.quiet)]
    out += tens[1:]
    if tl.last % 10 or fr.cols.of[tl.last] in fr.cols.quiet:     # not a tick already
        out.append(_Mark(fr.cols.of[tl.last], str(tl.last), st["dim"], scale=True))
    return out


def _marks(fr: _Frame, tl, witnessed: tuple, step: int = 1) -> list:
    """The ruler's run marks, in the order they are placed, whatever the
    playhead: each finding's number at the tick this run shows it, `epN` where
    an episode starts (in its run colour when it began while another ran:
    _start_style), `↺k` where a loop's k-th iteration starts (k ≥ 2; only
    every step-th k when step > 1)."""
    st = _styles()
    out = [_Mark(fr.cols.of[t], kit.check_glyph(m), kit.check_mark_style(m), t)
           for t, m in witnessed if t in fr.cols.of]
    out += [_Mark(fr.cols.of[t], f"ep{k}", _start_style(k, fr.together, st))
            for k, t, _n in tl.episodes[1:] if t in fr.cols.of]
    out += [_Mark(fr.cols.of[it.t], f"{ITERATION}{it.k}", st["op"], it.t)
            for it in tl.iterations
            if it.k > 1 and it.t in fr.cols.of and (step == 1 or it.k % step == 0)]
    return out


def _place(want: list, lo: int, hi: int, room: Optional[int]) -> list:
    """[_Mark]: of the wanted marks (in priority order), those in columns lo …
    hi - 1 that fit in room (None: any) and keep a blank from every mark placed
    before them (two blanks between two of the scale's, SCALE_GAP, so `100
    104` reads as two numbers); the playhead short of room is `▼` alone."""
    taken, scaled, placed = set(), set(), []
    for m in want:
        if not lo <= m.col < hi:
            continue
        n = kit.cell_width(m.text)
        if room is not None and m.col - lo + n > room:
            if not m.text.startswith(NOW):
                continue
            m, n = m._replace(text=NOW), kit.cell_width(NOW)
        if set(range(m.col - 1, m.col + n + 1)) & taken:
            continue
        if m.scale and set(range(m.col - SCALE_GAP, m.col + n + SCALE_GAP)) & scaled:
            continue
        taken |= set(range(m.col, m.col + n))
        if m.scale:
            scaled |= set(range(m.col, m.col + n))
        placed.append(m)
    return placed


def _ruler_row(placed: list, lo: int, x0: int) -> list:
    """Placed marks as one row of runs, x0 columns in."""
    row, x = [(" " * x0, None)], lo
    for m in sorted(placed, key=lambda m: m.col):
        if m.col > x:
            row.append((" " * (m.col - x), None))
        row.append((m.text, m.style))
        x = m.col + kit.cell_width(m.text)
    return row


class _Ruler:
    """A frame's ruler labels (_marks at each step, _scale), each worked out once
    and indexed by column, so each band reads only the labels in its columns:
    a run banded many times over stays near linear. `marks(step, lo, hi)` /
    `scale(lo, hi)`: those in columns lo … hi - 1, in their priority order."""

    def __init__(self, fr: _Frame, tl, witnessed: tuple):
        self.fr, self.tl, self.witnessed = fr, tl, witnessed
        self._lists: dict = {}

    def _within(self, key, make, lo: int, hi: int) -> list:
        if key not in self._lists:
            full = make()
            order = sorted(range(len(full)), key=lambda k: full[k].col)
            self._lists[key] = (full, order, [full[k].col for k in order])
        full, order, cols = self._lists[key]
        a, b = bisect.bisect_left(cols, lo), bisect.bisect_left(cols, hi)
        return [full[k] for k in sorted(order[a:b])]

    def marks(self, step: int, lo: int, hi: int) -> list:
        return self._within(("marks", step),
                            lambda: _marks(self.fr, self.tl, self.witnessed, step), lo, hi)

    def scale(self, lo: int, hi: int) -> list:
        return self._within("scale", lambda: _scale(self.fr, self.tl), lo, hi)


def _thinned(fr: _Frame, tl, witnessed: tuple, lo: int, hi: int,
             room: Optional[int], ruler: Optional[_Ruler] = None) -> list:
    """The run marks for a row of their own: the fewest `↺k` dropped — every
    step-th iteration, the smallest step at which none of them crowds out
    another (findings and episodes first). Only those in columns lo … hi - 1
    (`ruler`: the frame's labels, _Ruler)."""
    if ruler is None:
        ruler = _Ruler(fr, tl, witnessed)
    for step in STEPS:
        want = ruler.marks(step, lo, hi)
        if _fits(want, _place(want, lo, hi, room), lo, hi):
            return want
    return want


def _due(marks: list, tick: int) -> list:
    """The marks a frame at tick draws."""
    return [m for m in marks if m.due is None or m.due <= tick]


def _fits(want: list, placed: list, lo: int, hi: int) -> bool:
    """Whether every wanted mark in columns lo … hi - 1 was placed."""
    return {m for m in want if lo <= m.col < hi} <= set(placed)


def _rulers(fr: _Frame, tl, lo: int, hi: int, x0: int, witnessed: tuple = (),
            room: Optional[int] = None, whole: Optional[int] = None,
            ruler: Optional[_Ruler] = None) -> list:
    """The ruler over columns lo … hi - 1, as rows: the playhead `▼t`, the run
    marks (_marks) and the time scale (_scale), each only where it touches no
    label placed before it, no finding or `↺k` right of the playhead. One row when every
    mark fits beside the scale over the whole band (columns lo … whole - 1;
    None: hi), whatever the playhead, so the drawing holds still in a run;
    else two — the run marks over the scale, their `↺k` thinned to every
    step-th iteration (_thinned). room: the columns after x0 a label may reach
    (None: any). `ruler`: the frame's labels (_Ruler), shared by its bands.
    Every label outside lo … end - 1 is read by nothing here, so only those
    inside are taken."""
    now = [] if fr.final else [_Mark(fr.cols.of[fr.tick], NOW + str(fr.tick),
                                     _styles()["now"], fr.tick)]
    if ruler is None:
        ruler = _Ruler(fr, tl, witnessed)
    end = hi if whole is None else whole
    marks, scale = ruler.marks(1, lo, max(end, hi)), ruler.scale(lo, max(end, hi))
    together = marks + scale
    if _fits(marks, _place(together, lo, end, room), lo, end) and set(
            _place(scale, lo, end, room)) <= set(_place(together, lo, end, room)):
        return [_ruler_row(_place(now + _due(together, fr.tick), lo, hi, room), lo, x0)]
    top = _due(_thinned(fr, tl, witnessed, lo, end, room, ruler), fr.tick)
    return [_ruler_row(_place(top, lo, hi, room), lo, x0),
            _ruler_row(_place(now + _due(scale, fr.tick), lo, hi, room), lo, x0)]


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def _call_word(carries: Optional[str]) -> str:
    return re.sub(r"\(.*\)", "()", carries or "").strip()


class Clause(NamedTuple):
    """One clause of a lane's note: its text, how long it stays when the note
    must shrink (higher stays longer; an outcome, OUTCOME, goes last) and a
    shorter form tried before it is dropped."""
    text: str
    keep: int
    short: Optional[str] = None


OUTCOME, ROLE, REPEAT, WHO, ENTRY, MINOR = 9, 6, 5, 4, 3, 1


def _by_lane(items: list, lanes_of) -> dict:
    """{lane key: [the indices of the items that name it]} (lanes_of(item))."""
    out = {}
    for i, it in enumerate(items):
        for k in lanes_of(it):
            out.setdefault(k, []).append(i)
    return out


def _of_lanes(items: list, at: dict, fam) -> list:
    """The items naming any lane of fam, in their order, each once."""
    return [items[i] for i in sorted({i for k in fam for i in at.get(k, ())})]


def _loop_clauses(iterations: list, so_far: str) -> list:
    """[Clause]: how often a lane's loops ran, from the iterations its
    activations started — `loops k×` (k the most any one loop ran, k ≥ 2),
    `loops k× (inside)` for those run inside its hidden expansion (inside);
    `so_far` follows the count."""
    out = []
    for inside, where in ((False, ""), (True, " (inside)")):
        most = {}
        for it in iterations:
            if it.inside == inside:
                most[it.block] = max(most.get(it.block, 0), it.k)
        if most and max(most.values()) > 1:
            out.append(Clause(f"loops {max(most.values())}×{where}{so_far}", REPEAT))
    return out


def lane_notes(tl, scn, numbered: set, tick: int, final: bool) -> dict:
    """{lane key: [Clause, …]}: each lane's run in plain words as far as
    `tick` — who (whose instance, who spawned it, a fold's), its role (an
    episode's entry, lands, calls, fans out, routes a failure, emits, returns,
    produces, a self-call, the host, reached), how often (runs k×, k attempts,
    recursion depth) and how it ended (fails, cancelled, falls back) — read
    from the timeline's facts. During a run the counts say "so far". A lane
    with nothing notable has none."""
    so_far = "" if final else " so far"
    spans = [s for s in tl.spans if s.enter <= tick]
    moves = [m for m in tl.moves if m.start <= tick]
    marks = [m for m in tl.marks if m.t <= tick]
    by_key = {ln.key: ln for ln in tl.lanes}
    ep_of = {(t, n): k for k, t, n in tl.episodes}     # two may begin at one tick
    depth = {}
    for ln in tl.lanes:
        if ln.level > 1 and ln.born <= tick:
            top = ln.levels[1] + 1 if ln.levels else ln.level
            base = (ln.node, ln.key[1], 1)
            depth[base] = max(depth.get(base, 1), top)
    rows = {}                           # lane key → it and its ∥ sub-rows
    for ln in tl.lanes:
        rows.setdefault(ln.key[:3], set()).add(ln.key)
    # Each lane's spans, moves (by source, by destination) and marks, by index.
    span_at = _by_lane(spans, lambda s: (s.lane,))
    src_at, dst_at = _by_lane(moves, lambda m: m.src), _by_lane(moves, lambda m: m.dst)
    mark_at = _by_lane(marks, lambda m: (m.lane,))
    loops_at = {}
    for it in tl.iterations:
        loops_at.setdefault(it.act, []).append(it)
    out = {}
    for ln in tl.lanes:
        if ln.born > tick or ln.level > 1 or ln.levels or ln.par > 1:
            continue
        fam = rows[ln.key]
        mine = _of_lanes(spans, span_at, fam)
        acts = {s.act for s in mine}
        runs = {s.act for s in mine if not s.folded}   # its fold's work isn't a run
        into = [m for m in _of_lanes(moves, dst_at, fam) if not m.back]
        from_fam = _of_lanes(moves, src_at, fam)
        outof = [m for m in from_fam if not m.back]
        replies = [m for m in from_fam if m.back]
        kind = _kind_of(scn, ln.node)
        cl = []
        if ln.fold:
            owners = ln.owners
            if owners and all(o[0] == owners[0][0] for o in owners):
                cl.append(Clause(f"{_inst_range(scn, owners[0], owners[-1], numbered)}'s, alike",
                                 WHO))
            else:
                cl.append(Clause("alike", WHO))
        elif ln.spawned is not None:
            who = f"spawned by {_name(scn, ln.spawner)}" if ln.spawner else "spawned"
            short = who
            if ln.owner:
                who += f" for {_inst_name(scn, ln.owner, numbered)}"
                short = f"spawned for {_inst_name(scn, ln.owner, numbered)}"
            cl.append(Clause(who, WHO, short))
        elif ln.owner:
            cl.append(Clause(f"{_inst_name(scn, ln.owner, numbered)}'s", WHO))
        for s in mine:
            if s.caller is None and s.wire is None and (s.enter, s.node) in ep_of:
                cl.append(Clause(f"episode {ep_of[s.enter, s.node]}'s entry", ENTRY))
                break
        if kind == "event" and mine:
            n = len(acts)
            cl.append(Clause("lands" + (f" {n}×" if n > 1 else ""), MINOR))
        calls = list(dict.fromkeys(scn_dst(scn, m, tl.hosts) for m in outof
                                   if m.kind in ("->", "<->") and len(m.dst) == 1
                                   and scn_dst(scn, m, tl.hosts) != ln.node))
        if calls:
            names = [_name(scn, n) for n in calls]
            text = ("calls " + names[0] if len(names) == 1 else
                    f"calls {', '.join(names[:-1])}, then {names[-1]}")
            cl.append(Clause(text, MINOR, f"calls {len(names)} others" if len(names) > 1 else None))
        fan = {}
        for m in outof:
            if m.kind == "*>":
                fan.setdefault(m.act, set()).update(m.dst)
        if fan and max(len(v) for v in fan.values()) > 1:
            cl.append(Clause(f"fans out to {max(len(v) for v in fan.values())}, waits for all",
                             ROLE))
        if any(m.kind == "!>" for m in outof):
            cl.append(Clause("routes the failure", ROLE))
        spawning = [m for m in outof if m.kind == "=>" and any(
            k in by_key and by_key[k].spawned is not None for k in m.dst)]
        if spawning:
            dst = _name(scn, scn_dst(scn, spawning[0], tl.hosts))
            cl.append(Clause(f"produces into {dst}: a new instance", ROLE,
                             f"produces into {dst}"))
        produced = [m for m in into if m.kind == "=>"]
        if produced and ln.spawned is None:
            who = by_key.get(produced[0].src[0])
            cl.append(Clause(f"produced by {_name(scn, who.node) if who else '?'}", ROLE))
        emits = list(dict.fromkeys(scn_dst(scn, m, tl.hosts) for m in outof if m.kind == "~>"))
        if emits:
            cl.append(Clause(f"emits {_name(scn, emits[0])}, doesn't wait", ROLE,
                             "emits, doesn't wait"))
        returned = [m for m in replies if m.how == "returned" and m.carries]
        if returned:
            cl.append(Clause(f"returns {returned[-1].carries}", ROLE))
        mine_marks = _of_lanes(marks, mark_at, fam)
        selfs = [m for m in mine_marks if m.what == "self"]
        hosts = [m for m in mine_marks if m.what == "host"]
        if selfs:
            cl.append(Clause(f"runs {_call_word(selfs[0].carries) or 'a self-call'} itself",
                             ROLE))
        if hosts:
            cl.append(Clause(f"calls the host: {_call_word(hosts[0].carries)}", ROLE))
        if any(m.how == "reached" for m in into):
            cl.append(Clause("reached: an actor, no work of its own", ROLE, "reached"))
        elif any(m.how == "opaque" for m in into):
            cl.append(Clause("reached: the host's side, opaque", ROLE, "reached: opaque"))
        if len(runs) > 1 and kind != "event":
            cl.append(Clause(f"runs {len(runs)}×{so_far}", REPEAT))
        cl += _loop_clauses([it for act in acts for it in loops_at.get(act, ())
                             if it.t <= tick], so_far)
        if ln.key in depth:
            cl.append(Clause(f"recurses to depth {depth[ln.key]}"
                             + (" each time" if len(runs) > 1 else ""), REPEAT))
        attempts = [m for m in into if m.attempt]
        ended = [m for m in into if m.end is not None and m.end <= tick]
        failed_in = [m for m in ended if m.how == "failed"]
        lost = [m for m in ended if m.how == "cancelled"]
        if len(attempts) > 1 and failed_in and all(m.how == "failed" for m in ended
                                                   if m.attempt):
            cl.append(Clause(f"{_plural(len(attempts), 'attempt')}{so_far}, each fails", OUTCOME,
                             f"{len(attempts)} attempts fail"))
        elif failed_in:
            cl.append(Clause("its call fails on arrival", OUTCOME, "fails on arrival"))
        elif lost:
            cl.append(Clause("cancelled on the way: lost", OUTCOME, "lost"))
        elif len(attempts) > 1:
            cl.append(Clause(f"{_plural(len(attempts), 'attempt')}{so_far}", REPEAT))
        fb = [m for m in replies if m.how == "fallback"
              and m.end is not None and m.end <= tick]
        if fb:
            cl.append(Clause(f"falls back to {fb[-1].carries}", OUTCOME))
        hows = {s.how for s in mine if s.leave is not None and s.leave <= tick}
        if "failed" in hows:
            cl.append(Clause("fails", OUTCOME))
        elif "cancelled" in hows:
            cl.append(Clause("cancelled", OUTCOME))
        if not mine and not ended and into:
            cl.append(Clause("on its way", MINOR))
        if cl:
            out[ln.key] = cl
    return out


def scn_dst(scn, m, hosts: Optional[dict] = None) -> str:
    """The node a move goes to: its wire's target (a folded one's host, hosts:
    Timeline.hosts), else its first lane's node."""
    w = next((x for x in scn.wires if x.ident == m.wire), None)
    if w is None:
        return m.dst[0][0]
    return (hosts or {}).get(w.dst, w.dst)


def _inst_range(scn, a, b, numbered: set) -> str:
    if a == b:
        return _inst_name(scn, a, numbered)
    first = _inst_name(scn, a, numbered)
    close = first[-1]
    return first[:-1] + f"‥{b[1]}" + close if a[0] == b[0] else first


def _fit_note(clauses: list, budget: int, cut: bool = True) -> Optional[str]:
    """The clauses joined with `; ` in their order, shrunk to fit `budget`: in
    turn, the clause that stays least long first (an outcome last), each takes
    its short form if it has one, then is dropped (never the last one). Still
    too long: cut with … (cut=False: None instead)."""
    keep = [[c.text, c.keep, c.short] for c in clauses]
    text = lambda: "; ".join(k[0] for k in keep)
    for item in sorted(keep, key=lambda k: k[1]):
        if kit.cell_width(text()) <= budget:
            break
        if item[2]:
            item[0], item[2] = item[2], None
            if kit.cell_width(text()) <= budget:
                break
        if len(keep) > 1:
            keep.remove(item)
    if kit.cell_width(text()) <= budget:
        return text()
    if not cut:
        return None
    return _cut(text(), budget) if budget > 1 else ""


def _design_notes(scn, ln) -> list:
    """The design's notes (its `#` comments) on a lane's node, as clauses."""
    sn = scn.nodes.get(ln.node)
    if sn is None or ln.level > 1 or ln.levels or ln.par > 1:
        return []
    return [Clause(f"#{num} {text}" if num else text, MINOR) for num, text, _k, _e in sn.notes]


# ---------------------------------------------------------------------------
# Episodes that overlap
# ---------------------------------------------------------------------------

def overlaps(trace) -> dict:
    """{k: (the other episodes running at the tick episode k began, ascending)}
    for each episode the run began (Trace.end["episodes"]; running:
    Frame.episodes) — () for one that began alone, after the run went quiet
    (or with no frame kept at its tick)."""
    running = {f.tick: f.episodes for f in trace.frames}
    return {e["episode"]: tuple(sorted(running.get(e["start"], frozenset()) - {e["episode"]}))
            for e in trace.end.get("episodes", ())}


def _start_style(k: int, together: frozenset, st: dict) -> tuple:
    """The style of episode k's `epN` start mark on the ruler: its run colour
    (kit.episode_colour, as its tokens in the graph, tree and flow views) when
    it began while another ran (`together`), else the section rule's."""
    return (kit.episode_colour(k), None, False) if k in together else st["section"]


def _episode_label(k: int) -> str:
    """Episode k as the legend names it: `ep2`; past 9, with the one-cell
    mark its tokens carry (kit.episode_mark), `ep10=a`."""
    mark = kit.episode_mark(k)
    return f"ep{k}" if mark == str(k) else f"ep{k}={mark}"


def _episode_items(tl, scn, running: frozenset, tick: int) -> list:
    """[[(text, style)]]: an item per episode begun by `tick` — its number,
    entry and start tick as a scenario starts it, `▸ep2 (Author)@40`, in the
    episode's run colour (kit.episode_colour); ▸ and bold while it runs
    (`running`: Frame.episodes), else a blank."""
    out = []
    for k, t, n in tl.episodes:
        if t > tick:
            continue
        on = k in running
        out.append([((RUNNING if on else " ") + f"{_episode_label(k)} {_name(scn, n)}@{t}",
                     (kit.episode_colour(k), None, on))])
    return out


def _episode_rows(items: list, width: Optional[int]) -> list:
    """The episodes' legend as rows: `episodes` and the items 3 blanks apart,
    a row holding as many as fit `width` (None: one row), the next ones
    under the first."""
    head = [("episodes ", _styles()["dim"])]
    rows, row = [], list(head)
    for item in items:
        if (width is not None and len(row) > len(head)
                and kit.row_len(row) + 2 + kit.row_len(item) > width):
            rows.append(row)
            row = [(" " * kit.row_len(head), None)]
        row += ([("  ", None)] if len(row) > len(head) else []) + item
    return rows + [row]


# ---------------------------------------------------------------------------
# compose_run
# ---------------------------------------------------------------------------

_CACHE: dict = {}                  # (id(trace), show, limits, depth) → (trace, Timeline)


def run_timeline(trace, limits=None, show: Optional[int] = None,
                 depth: int = kit.ALL_DEPTH):
    """sim.timeline(trace) for a canonical trace drawn to `depth` (the lanes of
    an expansion folded there in its node's, sim.folded_hosts), cached per
    trace (a run's frames are drawn from one Timeline). `limits`: --limit's
    pairs over the run's document's own (sim.limits_for; a sim.Limits as it is)."""
    limits = sim.limits_for(sim.document_limits(trace.scene.graph), limits)
    show = sim.RUN_SHOW if show is None else show
    key = (id(trace), show, limits, depth)
    hit = _CACHE.get(key)
    if hit is None or hit[0] is not trace:
        if len(_CACHE) > 8:
            _CACHE.clear()
        hosts = sim.folded_hosts(trace.scene, depth)
        tl = sim.timeline(trace, limits=limits, show=show if show > 0 else None, hosts=hosts)
        hit = _CACHE[key] = (trace, tl)
    return hit[1]


_HAPPY: list = [None, None, None]   # [graph, limits, its happy run]


def happy_run(g, limits=None):
    """The happy run (every default) of a parsed document, on its canonical
    scene; the last one kept (the view redraws it often). `limits`: as
    run_timeline takes them, over the document's own."""
    limits = sim.limits_for(sim.document_limits(g), limits)
    if _HAPPY[0] is not g or _HAPPY[1] != limits:
        canon = sim._program_of(g).scene
        run = sim.simulate(canon, sim.scenario(canon, "happy", limits=limits), limits=limits)
        _HAPPY[:] = [g, limits, run]
    return _HAPPY[2]


def compose_run(g, trace=None, tick: Optional[int] = None, width: Optional[int] = None,
                notes: str = "run", checks=None, show: Optional[int] = None, limits=None,
                chosen: bool = True, probe: bool = False, depth: int = kit.ALL_DEPTH,
                keep: Optional[frozenset] = None):
    """The run view as rows of (text, style) runs, plus its width. `trace`: a
    run on the canonical scene (sim.simulate's; None: the happy run, and the
    title says no scenario was chosen); `tick`: the frame shown (None: the
    last). `chosen`: whether a scenario was chosen (False: the title and the
    line under the drawing say this is the happy run). `width`: the columns to
    fit — notes beside (clauses dropped to fit), then below, then bands, then
    labels cut. `notes`: run | design | off. `checks`: kit.CheckMarks named as
    the canonical scene names things (a finding this run witnesses also puts
    its number on the ruler at the tick it shows). `show`: instances per group before
    folding (sim.RUN_SHOW; 0: never fold). `probe`: the playhead's cells in
    kit.Probe styles (sim_focus). `depth`: the levels of expansions drawn
    (--depth; a folded expansion's lanes fold into its node's lane). `keep`:
    a slice's node ids (sigil.model.slice) — the other nodes' lanes fold into
    one dim `⋯ outside the slice (n)` lane under them; the ruler is the
    whole run's."""
    if trace is None:
        trace, chosen = happy_run(g, limits), False
    prog = sim._program_of(trace.scene.graph)
    scn = prog.scene                    # the canonical scene: a projected trace's events
    tl = run_timeline(trace, limits, show, depth)   # name things as it does
    last_i = len(trace.frames) - 1
    i = last_i if tick is None else max(0, min(tick, last_i))
    t = trace.frames[i].tick if trace.frames else 0
    final = i == last_i
    witnessed = tuple(sorted(((at, m) for name, at, m in getattr(checks, "witnesses", ())
                              if name == trace.scenario.name and at <= tl.last),
                             key=lambda x: (x[1].number, x[0])))
    together = frozenset(k for k, others in overlaps(trace).items() if others)
    fr = _paint(tl, scn, t, final, probe, frozenset(at for at, _m in witnessed), together,
                keep)
    numbered = _shows_ordinal(tl, prog)
    st = _styles()
    node_marks = checks.nodes if checks is not None else {}
    wire_marks = {}
    if checks is not None:
        for ident, ms in checks.wires.items():
            wire_marks.setdefault(ident[1], []).extend(ms)
    labels, label_w = {}, 0
    shown = {ln.key for ln in fr.lanes}
    if fr.outside is not None:
        lab = [(f"{kit.STUB_MARK} outside the slice ({fr.n_outside})", st["dim"])]
        labels[fr.outside] = lab
        label_w = kit.row_len(lab)
    for ln in tl.lanes:                 # every lane's widest label: the column holds still in a run
        if keep is not None and ln.node not in keep:
            continue
        depth = 0
        p = ln.parent
        while p is not None and depth < 50:
            depth += 1
            p = next((x.parent for x in tl.lanes if x.key == p), None)
        ms = () if ln.level > 1 or ln.levels or ln.par > 1 else tuple(sorted(set(
            list(node_marks.get(ln.node, ())) + wire_marks.get(ln.node, []))))
        lead = [(" " * (2 * depth), None)]
        widest = lead + _label_runs(ln, scn, numbered, -1, ms)    # with ◌ if it is ever spawned
        label_w = max(label_w, kit.row_len(widest))
        if ln.key in shown:
            labels[ln.key] = lead + _label_runs(ln, scn, numbered, t, ms)
    x0 = GUTTER + label_w + 1
    shown_cols = fr.cols.of[t] + 1
    if notes == "run":
        said = lane_notes(tl, scn, numbered, t, final)
    elif notes == "design":
        said = {ln.key: _design_notes(scn, ln) for ln in fr.lanes}
        said = {k: v for k, v in said.items() if v}
    else:
        said = {}
    if fr.outside is not None:
        said = {k: v for k, v in said.items() if k != fr.outside}
    title = _title(trace, chosen)
    total = x0 + fr.cols.n
    room = (width - total - NOTE_GAP) if width is not None else None
    beside = bool(said) and (room is None or (room >= NOTE_MIN and all(
        _fit_note(cl, room, cut=False) is not None for cl in said.values())))
    banded = width is not None and total > width
    if banded:
        beside = False
        if width - x0 < BAND_MIN and label_w > LABEL_MIN:      # labels cut to leave a band room
            label_w = max(width - GUTTER - 1 - BAND_MIN, LABEL_MIN)
            labels = {k: _cut_runs(v, label_w) for k, v in labels.items()}
            x0 = GUTTER + label_w + 1
    rows = [kit.section_rule(title if width is None else kit.fit_title(title, width - 6)), []]
    grid = fr.grid.by_row()
    marked = {r: sorted(c for c, (_g, _s, kind) in row.items()
                        if kind not in ("", "vertical", "rule"))
              for r, row in grid.items()}           # each row's columns other than lines
    bands = _bands(fr, width - x0 if banded else fr.cols.n, shown_cols, grid)
    ruler = _Ruler(fr, tl, witnessed)
    for k, (lo, hi) in enumerate(bands):
        if k:
            rows.append([])
        rows += _rulers(fr, tl, lo, hi, x0, witnessed, None if width is None else width - x0,
                        hi if banded else fr.cols.n, ruler)
        for ln in fr.lanes:
            r = fr.rows[ln.key]
            if len(bands) > 1:                  # a lane with nothing but lines here: left out
                at = bisect.bisect_left(marked.get(r, ()), lo)
                if at == len(marked.get(r, ())) or marked[r][at] >= min(hi, shown_cols):
                    continue
            at = grid.get(r, {}).get
            cells = [at(c, _BLANK) for c in range(lo, min(hi, shown_cols))]
            gutter = (RUNNING + " ", st["now"]) if ln.key in fr.running and not final \
                else (" " * GUTTER, None)
            row = [gutter] + labels[ln.key]
            row.append((" " * (x0 - kit.row_len(row)), None))
            row += [(glyph, style) for glyph, style, _k in cells]
            if beside and k == 0 and ln.key in said:
                pad = fr.cols.n - (min(hi, shown_cols) - lo) + NOTE_GAP
                budget = (width - total - NOTE_GAP) if width is not None else 10 ** 6
                text = _fit_note(said[ln.key], budget)
                if text:
                    row += [(" " * pad, None), (text, st["note"])]
            rows.append(_merge(row))
    if said and not beside:
        rows.append([])
        budget = (width - x0) if width is not None else 10 ** 6
        for ln in fr.lanes:
            if ln.key in said:
                lab = [(" " * GUTTER, None)] + labels[ln.key]
                lab.append((" " * (x0 - kit.row_len(lab)), None))
                rows.append(lab + [(_fit_note(said[ln.key], budget), st["note"])])
    if together:                                # the episodes, the running ones bright
        running = frozenset() if final else trace.frames[i].episodes
        rows.append([])
        rows += _episode_rows(_episode_items(tl, scn, running, t), width)
    if not chosen:
        head = f"happy run (every default) · {trace.outcome} · {len(trace.frames)} frames"
        keys = "x plays it   [ ] another scenario"
        rows.append([])
        if width is None or kit.cell_width(head) + 3 + kit.cell_width(keys) <= width:
            rows.append([(head, st["mid"]), ("   " + keys, st["dim"])])
        else:                                   # each on lines of its own, wrapped
            rows += [[(ln, st["mid"])] for ln in _wrapped(head, width)]
            rows += [[(ln, st["dim"])] for ln in _wrapped(keys, width)]
    w = max(kit.row_len(r) for r in rows if not isinstance(r, kit.RuleRow))
    if width is not None and w > width:         # still wider: too narrow for a band
        rows += [[]] + kit.wide_hint("run", "the timeline", w, width, advice=None)
    if width is not None:                       # the title runs out to the width
        w = max(w, width)
    rows = [_strip(r) for r in kit.stretch_rules(rows, w)]
    return rows, w


def _title(trace, chosen: bool) -> str:
    sc = trace.scenario
    if not chosen:
        return f"run · {sc.name} — no scenario chosen: the happy run"
    return f"run · {sc.name}" + (f" — {sc.label}" if sc.label else "")


def _cut_runs(row: list, w: int) -> list:
    """A label's runs cut to w columns, the last one `…`."""
    if kit.row_len(row) <= w:
        return row
    cut = kit.clip(row, 0, w - 1)
    return cut + [("…", cut[-1][1] if cut else None)]


def _wrapped(text: str, width: int) -> list:
    """Text wrapped at width between words, by drawn width (a word longer stays whole)."""
    return kit.wrap_cells(text, width, hyphens=False, long_words=False) or [text]


def _merge(row: list) -> list:
    out = []
    for text, style in row:
        if not text:
            continue
        if out and out[-1][1] == style:
            out[-1] = (out[-1][0] + text, style)
        else:
            out.append((text, style))
    return out


def _strip(row):
    if isinstance(row, kit.RuleRow) or not row:
        return row
    row = list(row)
    while row and not row[-1][0].strip():
        row.pop()
    if row:
        row[-1] = (row[-1][0].rstrip(), row[-1][1])
    return row


def _bands(fr: _Frame, band_w: int, shown: int, grid: dict) -> list:
    """[(lo, hi)] column ranges: one band when the shown columns fit band_w,
    else cuts each chosen in the last 40% of a band at the column with the
    fewest marks (an episode boundary best); only the bands up to the
    playhead."""
    n = fr.cols.n
    if n <= band_w or band_w < 8:
        return [(0, min(n, max(shown, 0)) if not fr.final else n)] if n else [(0, 0)]
    out, lo = [], 0
    while lo < n:
        if n - lo <= band_w:
            out.append((lo, n))
            break
        best, score = lo + band_w, None
        for c in range(lo + max(int(band_w * BAND_FROM), 1), lo + band_w + 1):
            s = _col_score(fr, c, grid)
            if score is None or s <= score:
                best, score = c, s
        out.append((lo, best))
        lo = best
    return [(a, b) for a, b in out if a < shown]


def _col_score(fr: _Frame, c: int, grid: dict) -> int:
    """Column c's marks (grid: _Grid.by_row()); -1 at an episode boundary."""
    marks = 0
    for r in range(len(fr.lanes)):
        glyph, _s, kind = grid[r].get(c, _BLANK) if r in grid else _BLANK
        if glyph == EPISODE:
            return -1
        if kind not in ("", "rule"):
            marks += 1
    return marks


# ---------------------------------------------------------------------------
# Legend and data
# ---------------------------------------------------------------------------

def run_legend() -> list:
    """The run view's legend row: the bars, the connectors in each arrow's
    stroke, the outcomes, the marks, the ruler's."""
    st = _styles()
    mid = st["mid"]
    work = (kit.kind_color("service"), None, False)
    wait = (kit.faded(kit.kind_color("service"), kit.SIM_TRAIL, "trail"), None, False)
    row = [("run    ", st["dim"]), (WORK, work), (" working  ", mid), (WAIT, wait),
           (" waiting  ", mid), (LANDS, (kit.kind_color("event"), None, False)),
           (" lands  ", mid)]
    for kind, word in (("->", "call"), ("~>", "async"), ("=>", "produces"),
                       ("*>", "broadcast"), ("!>", "error")):
        own = scene.arrow_colour(kind)
        colour = kit.colour_of(own) if own else kit.EDGE_DEFAULT
        sample = "╰" + kit._stroke_sample(kind) * 2 + _head(kind)
        row += [(sample, (colour, None, False)), (f" {word}  ", mid)]
    wire = (kit.EDGE_DEFAULT, None, False)
    row += [("───" + REPLY, wire), (" reply  ", mid),
            (FAILS, st["error"]), (" fails on arrival  ", mid),
            (FAILED, st["error"]), (" failed  ", mid), (CANCELLED, st["dim"]),
            (" cancelled  ", mid), (SELF, st["op"]), (" self-call  ", mid),
            (LEVEL + "k", st["op"]), (" depth k  ", mid), (PAR + "k", st["op"]),
            (" at once  ", mid), (BASE, mid), (" base case  ", mid),
            (HOST, st["op"]), (" host  ", mid), (REACHED, mid), (" reached  ", mid),
            (PENDING, mid), (" spawning  ", mid), (EPISODE, st["frame"]), (" episode  ", mid),
            (QUIET, st["dim"]), (" quiet ticks  ", mid), (ITERATION + "k", st["op"]),
            (" iteration k  ", mid), (NOW, st["now"]), (" now  ", mid),
            (RUNNING, st["now"]), (" running", mid)]
    return row


def timeline_json(trace, limits=None, show: Optional[int] = None,
                  depth: int = kit.ALL_DEPTH) -> dict:
    """The timeline of a canonical trace drawn to `depth` as data (--run
    --json): lanes with their labels, spans, moves and marks."""
    tl = run_timeline(trace, limits, show, depth)
    prog = sim._program_of(trace.scene.graph)
    scn = prog.scene
    numbered = _shows_ordinal(tl, prog)
    ov = overlaps(trace)
    key = lambda k: list(k)
    return {
        "scenario": trace.scenario.name, "outcome": trace.outcome, "last": tl.last,
        "episodes": [{"episode": k, "tick": t, "entry": _name(scn, n),
                      **({"with": list(ov[k])} if ov.get(k) else {})}
                     for k, t, n in tl.episodes],
        "folded": tl.folded,
        "iterations": [{"t": it.t, "k": it.k, "of": it.of, "owner": it.block[0],
                        "block": it.block[1], "act": it.act,
                        **({"inside": True} if it.inside else {})} for it in tl.iterations],
        "lanes": [{"key": key(ln.key), "label": _label_text(ln, scn, numbered),
                   "parent": key(ln.parent) if ln.parent else None, "born": ln.born,
                   "owner": list(ln.owner) if ln.owner else None, "spawned": ln.spawned,
                   "fold": [list(i) for i in ln.fold], "levels": list(ln.levels),
                   "par": ln.par}
                  for ln in tl.lanes],
        "spans": [{"lane": key(s.lane), "act": s.act, "task": s.task, "enter": s.enter,
                   "leave": s.leave, "how": s.how, "waits": [list(w) for w in s.waits],
                   **({"folded": True} if s.folded else {})}
                  for s in tl.spans],
        "moves": [{"id": m.id, "kind": m.kind, "back": m.back, "start": m.start,
                   "end": m.end, "how": m.how, "src": [key(k) for k in m.src],
                   "dst": [key(k) for k in m.dst], "attempt": list(m.attempt)
                   if m.attempt else None, "carries": m.carries} for m in tl.moves],
        "marks": [{"lane": key(m.lane), "t": m.t, "what": m.what} for m in tl.marks],
    }
