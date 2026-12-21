"""
sigil view — Live terminal view of a Sigil document's graph.

Usage:
    sigil view <file.sigil>              # live view: redraws on every save
    sigil view <file.sigil> --once       # print the drawing + lint once, exit
    sigil view <file.sigil> --once --depth all --payloads --color always

Options:
    --depth N|all    Show `X := { … }` expansions as sections below the graph,
                     nested up to N levels (default: 1); the run view (and
                     --run --json) folds deeper lanes into their node's lane
                     (default: every level, none folded).
    --payloads       Show each flow's `: payload`: as a chip on its edge in the
                     graph view, in a list under the tree in the tree view.
    --no-lint        Skip lint diagnostics.
    --no-legend      --once: no legend rows under the drawing (by default the
                     view's legend, as the live view's ? shows it).
    --dialect NAME   Load a dialect (default: env SIGIL_DIALECT).
    --once           Print to stdout and exit (for agents / CI). Exit status is 1
                     when lint reports an error. Also used when stdout is not a tty.
    --color WHEN     auto (default: colour when stdout is a tty) | always | never.
    --theme NAME     Colour theme: a name in themes/ or a .yaml path (default:
                     env SIGIL_THEME, else the dialect's THEME, else sigil). See
                     sigil themes.
    --events MODE    land | nodes: how a pass-through event is drawn. land: where
                     it lands — no row / box of its own, each emitter wired straight
                     to each destination in the event's colour (tree: the › emit
                     marker, the event named on the destination row; graph: the
                     event named beside the edge's head). nodes: as a row / box of
                     its own (a hub). Default: tree land, graph and flow nodes;
                     given, it sets every view.
    --graph          Graph: boxes and edges, laid out top-down in layers.
    --tree           Tree + wires: the composition tree (`\\-` branches and `:=`
                     expansions) as an outline, every flow as a lane in a gutter —
                     ● marks a lane's source, ◀ each target; a row's run hops a lane
                     it only crosses (─│─) and joins (┤ ┴ ┬ ┼) only a lane it taps.
    --flow           Flow: a call graph read left to right — bare glyph labels (no
                     boxes) in columns by call depth, a node's first callee on its
                     row and the rest below, wires bending between the columns
                     (─┬─▶ ├─▶ ╰─▶), each flow's chip on its wire. The default view;
                     --graph, --tree and --run pick one of the others.
    --run            Run: one simulated run as a timeline — a lane per participant,
                     composition instance and recursion level, time (ticks) left to
                     right; --sim's run, else the happy one (the title says so).
    --unroll N|all   The run view: instances of one node shown before the rest fold
                     into `…×k more` (default 3; all: none fold).
    --compact        The view's compact form: the tree without the blank row
                     between top-level units, the graph with one-row boxes
                     (--boxes compact); the flow and run views are compact
                     already (said on stderr).
    --boxes MODE     auto | compact | full: the graph view's boxes. compact: one
                     row each — the label, its brackets carrying the shape a
                     border would (a state ⟨Paid⟩, a stream ≋); auto (the
                     default) compacts a drawing too wide for the width (before
                     wrapping it) or too tall for the window; full never does.
    --wires MODE     auto | bundle | quiet | off | all: the tree view's lanes.
                     all: a lane per flow; bundle: every flow of one kind into
                     one target (or out of one source) on one trunk lane; quiet:
                     bundled, the lanes into data and events written after the
                     source's label (→ {Plan} › <Paid>); off: no gutter, lane
                     counts after each label (→3 ◀2); auto (the default):
                     all, else the first of bundle, folded plugs, quiet, off
                     that fits the width.
    --no-triggers    Start without event → state triggers (lanes / wires).
    --notes MODE     off | markers (#N tags + a notes list) | callouts (tree view:
                     boxes in a left margin tied to their rows).
    --width N        --once: the columns to fit (default: the terminal's width,
                     else 100). See "Fitting" below.
    --layout MODE    wrap | pan: how a drawing wider than the window is shown.
                     wrap (the default) fits it to the width, centred, and lets
                     it grow down; pan keeps its natural layout and pans across.
                     auto, the old default, reads as wrap.
    --mods           Show modifiers as compact chips: an edge's (`@timeout 30s ×3`,
                     `!`, `?`) after its payload on its chip, a node's (`@sla …`,
                     `^10k drop`, `@loc …`) after its label. Off by default.
    --access         Show the permission graph (`@read` / `@write` / `@borrow`):
                     dotted edges principal → store headed r / w / b (tree: lanes
                     whose source is marked r / w / b), a store badged with its
                     writers, `1w` (one owns it) or `Nw` (shared). Off by default.
    --sim SCENARIO   Simulate a pathway of the design (the simulator): `happy` (every
                     default), a scenario's name (an unknown one lists them all),
                     or `a+b` to combine two. With --once: the final frame of the
                     run (or --frame's) drawn over the view, the sim legend, then the outcome and
                     the run in plain words, one `tNNN …` line per step (sim.narrate).
                     Live: start in sim mode on that scenario.
                     `list`: the scenarios, one a line with its label. `all`: run
                     every scenario and print, with no drawing, a line per run —
                     name, outcome, frames, label — then its facts (machines' end
                     states, what failed, routes taken, ignored events, nodes left
                     waiting, open joins, bounds hit) and a summary line; diff
                     two versions' tables to see what changed. Exit status 0.
    --frame N|last   With --sim: frame N of the run (0-based) or its last frame
                     (past the end: the last). --once draws that frame instead of
                     the final one, in any view (the run view: its playhead at
                     it), and the path under the outcome is the path so far.
                     Live: the run starts there, paused unless --play.
    --play           Live, with --sim: start the run playing (from --frame, else
                     from the first frame).
    --json           With --sim list / all: the same as JSON. With a scenario: that
                     run as JSON, no drawing — its facts (as --sim all lists them),
                     "steps" (the run in plain words: frame, tick, text) and "log"
                     (the simulator's own lines). With --run: the run's timeline as
                     data — lanes (key, label, parent, born, owner, spawned, folds),
                     spans (enter, leave, how, waits), moves, marks.
    --checks         The composition checks overlay (sigil check, the document's mode):
                     with --once, the findings marked on the drawing, the checks
                     legend, then the findings list (each finding's question) after
                     lint. Live: start with the overlay on (key c).
    --structure      No drawing: the design read as units (sigil.model.structure) —
                     each unit's kind, parent, members, internal flows and what it
                     depends on (calls / nests); cycles between units and flows
                     into an enclosing unit; the parts that call an actor; reach
                     per component (what it can drive and be driven by), largest
                     first; pass-throughs; units over 9 components; a name declared
                     in two units; writers per store. --json: the same as data.
                     Any mode, exit status 0.

Keys (live view): sigil.present.hotkeys holds every key, what it does and in
which views; `sigil view --help` lists them, and the keys row (?) shows the
ones that work in the view on screen.

Zero dependencies: python3 standard library only. The graph comes from
core's parse_document (the same parse sigil export --mermaid draws), laid out
top-down in layers (cycle breaking, longest-path layering, barycenter ordering,
block-merged x placement, one track per fan-out) and drawn with box-drawing
characters. The live view is an alternate-screen terminal loop on cure (the
shared terminal UI library, vendored under sigil.vendor): its Term sets the
modes and handles the signals (resize, Ctrl-Z, TERM / HUP), its Input decodes
keys and mouse reports, its Clock's Playback times a run, its Layout Viewport
pans and follows, its Files watch notices a save, and the screen repaints only
what changed (cure's Display). Wrapped
(--layout wrap, the default) it shows the drawing rearranged to the pane's
width (sections side by side when the window is wider), centred across and
from its top row, scrolled down when taller; panned (pan, key o) it opens on
the design's entry (home_x) and shows the drawing as --once without --width
would, panning freely in x and y — keys, mouse drag, the wheel — clamped so
part of it always stays on screen. A drawing narrower than the window is
centred across it, top-aligned. The status bar says which.
A resize re-fits and re-centres the drawing unless you have panned it (then
your place is kept). Under the drawing: the kind legend's rule and one hint row
(`? keys · l lint: OK`, the first lint error under it); ? shows the keys and
the view's legend, l the lint panel, within a third of the pane.

Fitting: a drawing wider than the window (the live pane, or --width) is
rearranged, never squashed — boxes, labels and the outline keep their shapes —
and grows down. Comment text rewraps between 16 and 40 columns; block comments
move to a panel at the top-left (their entity keeps its #N tag), payloads and
inline comments to one at the bottom-right (the flow keeps a ┆a┆ marker; in the
graph view a chip shrinks to its letter). A panel takes an empty corner of the
drawing when one is big enough. Then each view wraps: the graph view's layers
onto the layers below, the tree view's lanes into numbered plugs (●① … ◀───①),
the flow view into bands joined by plugs, the run view into bands of ticks; a
drawing that still can't fit says so under it. The summary and lint lines wrap
too. When everything fits, the drawing is exactly the natural one.

Boxes are colour-coded by node type (border + tinted fill); the sigil theme:
    [component] periwinkle   {data} violet   <event> pink   (actor) green
    |store| amber   state cyan   ? hole grey   (a dialect may register more kinds)
Border shape:  (actor) ╭╮ round   ~mutable ┏┓ heavy   [[alias]] rose
               ? hole ┄┆ dashed     ▸ collapsed expansion   ▾ shown below
               *stream ┒┃┛ shadowed   [Role‹N›] ╖║╜ stacked (a generic role: N
               members); tree rows mark a stream ` ≋`
Edge strokes:  ->  │─ light ▼      ~>  ╎╌ dashed      =>  ┃━ heavy
               *>  ║═ double       ?>  ┆┄ dotted       !>  │─ light, head ✖ (red)
               <-> heads both ends  ╏╍ pink  event ⇢ owner (e: a trigger)
               ╭┄┄╮ a chip on its edge: its payload (p) ┆ its modifiers (m)
               ┆┆r ┆┆w ┆┆b  principal → store access (a)  1w / Nw writers
               Two edges of different kinds between one pair are two strokes.
Structure:     ── L2 · Payments ──── a `--- section ---`: its flows and nodes
               ╭╌ loop @while … ╌╮ a control block's frame (∥ parallel,
               ◇ branch on, □ scope / @owns); a branch draws ╱◇ X.kind╲ with a
               ┆‹arm›┆ chip to each arm's entry; a `!>` after `}` leaves its subject
               ━┷┯┷━ &  a join bar where an `&` / `&?` / `/` endpoint forks or meets
               Tree view: blocks are brackets in a gutter left of the outline
               (┌─ header, ├─ member rows), a branch arm's label beside its entry
               (‹read›), a joined flow's taps marked (◀& ◀&? ◀/), sections a
               divider row, `<->` lanes ◀──▶.
The status bar shows the document's `#!mode`.

Flow view (--flow, 3): the call graph left to right, as the page's toy graphs
draw it. A node sits in the column of its call depth, its first callee on its
row; wires from one source share a trunk (─┬─▶ ├─▶ ╰─▶), wires into one target
with one head share its last run (─┴─▶), a target fed by several kinds of
arrow takes their heads stacked (▶┐ ✖┘). Strokes and heads are the graph's
(━ =>, ╌ ~>, ═ *>, ┄ ?>, ✖ !>, ◀─▶ <->, ╍ a trigger); a wire that only
crosses another hops it (─│─); a wire back to an earlier column runs along a
return row under the drawing (╰──╯) and comes up into its target. A chip sits
on its wire between the columns (─┆{Cart}┆─▶), a transition's or arm's label
and what the graph writes beside a head as bare text there; a self-call's chip
hangs on a stub under its subject (╰─● ┆ ↺ plan() ┆). Expansions and state
machines are parts under the document's; a control block's flows are drawn in
its frame under them (╭╌ loop … ╌╮); a joined endpoint's wire carries its
join before its head (─&▶ ─&?▶ ─/▶).

Simulation (x, --sim): the run's tokens travel the drawn wires — ● out (bold,
in the wire's colour), ○ a return or fallback, ✕ a failure (edges.fail), a faint
⊘ cancelled. Wires rank bright > taken > faint: the one a token is on now in
full colour and bold, those taken before faded (ui.sim_trail), those never
taken fainter (ui.sim_faint); untouched boxes muted; a node running is bold (▸
in the tree); after a label … waiting, ✕ failed, ×n spawned instances, ↻k
recursion depth, `◉ State` on a machine's owner when the machine is not drawn;
◉ before a drawn machine's current state. The status bar shows `sim <scenario>
▶ <speed> · t<tick>/<last> · episode <k>: <entry>` (the outcome on the last
frame). Under the footer, in words a mono terminal reads as well: `path` and
the hops of the episode so far in notation, numbered by branch — each run of
hops that starts again from a node already on the path is a branch, ① ② … —
with ✖ on a hop that failed, ⊘ one cancelled, ×N one repeated, and the hop a
token is on now bold, as its wire is (`▸` before it without colour):
`① (Shopper) -> [API] -> [Payments] ✖×4   ② [API] !> <PaymentFailed>` (on two
rows at most; when longer, the oldest branches fold into `①–③ …`); then the
last few events dim, and the narration line after `›` — what is happening now
in plain words (`[API] calls [Payments] with charge(total) — attempt 2 of 4`),
held while a token travels. --once --sim prints the path under its outcome.

Run view (--run, 4): one run as a timeline (views/run.py over sim.timeline) —
what did happen, where the other three views draw what can. Time runs left to
right on a tick ruler, one column a tick (a quiet stretch of more than 3 ticks
folds into one ≈ column); one lane per participant, composition instance
(`{Transform·2}`) and recursion level (`↻2` sub-rows), in the order they first
acted, an expansion's lanes indented under its node, a lane's activations at
once on `∥2` sub-rows; `i2` on the ruler where a loop's next iteration starts. █ working, ░ waiting, ◆
an event landing, then ✕ failed / ⊘ cancelled; a call drawn at its send tick
(╰──▶ in its arrow's stroke into the callee's first cell, a fan-out sharing one
vertical ├══▶ ╰══▶), an attempt failing on arrival ╰───✖ (retries repeat it), a
reply ───↩ on the callee's lane, ↺ a self-call, ┤ the base case, ⇱ a host op, •
an actor reached; ┆ between episodes; a spawned lane ◌ while its spawn hop
flies; `{…×k more}` a fold. A note per lane in plain words. During a run the
playhead ▼ (┊ down the blank cells) is the frame's tick: nothing right of it,
lanes appear as they are born, ● / ○ tokens ride the transits, ▸ marks the
lanes working. Without a run chosen it draws the happy run's final frame and
says so (x plays it). Narrow: notes shrink, then move below, then the timeline
wraps into bands, each with its own ruler and the lanes active in it.

Checks (c, --checks): sigil check's findings, as the document's mode shows them,
marked on the drawing in the theme's ui.error / ui.warn colours — a box's
border, a wire's stroke (graph) or lane (tree) in its worst finding's colour,
and each finding's number after the label (◆ error, ▲ warning, △ info; a
wire's beside its head in the graph, on its target's row in the tree; in the
run view also on the ruler at the tick a behavioural finding shows, when the
run drawn is its witness). Acknowledged findings (`# accepts: rule — reason`)
are drawn dimmed, numbered ✓N. The panel under the drawing lists each
finding's line, rule and the question it asks (an acknowledged one: its
reason). A finding anchored on no drawn node or wire (a block, the document)
is listed only.

Modules: this file is the app (the --once printer, the live view, the CLI). The
drawing lives beside it in sigil.present — kit.py (styles, canvas, runs, notes,
fit panels) and views/graph.py (the graph view), views/tree.py (the tree view),
views/flow.py (the flow view) and views/run.py (the run view), read here as kit,
vgraph, vtree, vflow and vrun. Only the live view's terminal side (tui, the
key decoding, the run's clock, the file watch) imports cure's edge and interact
packages, and only when it runs: the playground (Pyodide) carries cure's core
and draw only.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import signal
import sys
import time
from dataclasses import replace
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

from sigil.core import parse
from sigil.core.lex import SourceError, read_source, visible
from sigil.present import hotkeys, kit, prefs
from sigil.present.views import graph as vgraph
from sigil.present.views import tree as vtree
from sigil.present.views import flow as vflow
from sigil.present.views import run as vrun
from sigil.model import scene
from sigil.model import sim as simulator
from sigil.model import slice as slicer

# cure (vendored; Present's __init__ puts it on the path): only its pure core and
# draw packages here, as the playground has them. The terminal side (cure.edge,
# cure.interact) is imported where the live view runs (tui, parse_keys, the
# run's clock, the file watch).
from cure.core.buffer.rows import cells as grid_cells
from cure.core.geometry import Rect
from cure.core.style import Style, resolve
from cure.draw.layout.viewport import Viewport


# ---------------------------------------------------------------------------
# Options and legends — the --notes modes, the --once widths, the legend rows
# ---------------------------------------------------------------------------

NOTE_MODES = ("off", "markers", "callouts")
EVENT_MODES = scene.EVENTS                       # --events / v: "land" | "nodes"
# The views, in the order `t` steps through them and keys 1, 2, 3 … select them.
# A new view goes at the end (its key the next digit).
VIEWS = ("graph", "tree", "flow", "run")
DEFAULT_VIEW = "flow"                           # the view the viewer starts in
DEFAULT_EVENTS = {"graph": "nodes", "tree": "land", "flow": "nodes",
                  "run": "nodes"}               # each view's own (the run view draws a trace)
RUN_NOTES = vrun.RUN_NOTES                      # n in the run view: run → design → off
RUN_UNROLL = (vrun.sim.RUN_SHOW, 8, 0)          # u in the run view: instances shown before
                                                # folding (0: all)
DEFAULT_DEPTH = 1                               # --depth not given: graph, tree and flow


def view_name(view) -> str:
    """The name of a view (a key of DEFAULT_EVENTS / ViewState.events): a name in
    VIEWS as it is, or a bool as the old tree flag (True: tree, False: graph).
    Raises ValueError for an unknown name."""
    if isinstance(view, bool):
        return "tree" if view else "graph"
    if view not in VIEWS:
        raise ValueError(f"view must be one of {', '.join(VIEWS)}, not {view!r}")
    return view


def start_view(view: str | None, tree: bool = False) -> str:
    """The view to start in: `view` (a name in VIEWS) when given, else the tree
    view for the old tree flag, else DEFAULT_VIEW."""
    return view_name(view) if view else "tree" if tree else DEFAULT_VIEW


def drawn_depth(view, depth: int | None) -> int:
    """The expansion depth `view` (view_name's argument) is drawn to: `depth`
    (--depth) when given; not given (None), the run view every level
    (kit.ALL_DEPTH, as --run --json) and the others DEFAULT_DEPTH."""
    if depth is not None:
        return depth
    return kit.ALL_DEPTH if view_name(view) == "run" else DEFAULT_DEPTH


def view_keys() -> str:
    """The keys that select a view, as the legend writes them (`1 2 3 4`)."""
    return " ".join(str(k) for k in range(1, len(VIEWS) + 1))


def events_by_view(events: str | None) -> dict:
    """{view: events mode} to start with: `events` (--events) for every view when
    given, else each view's default."""
    return {v: events or d for v, d in DEFAULT_EVENTS.items()}


# How a drawing wider than its window is shown (--layout, key o): wrap — fitted
# to the width, growing down, centred across; pan — the natural layout, panned
# in x and y. The first is the default.
LAYOUTS = ("wrap", "pan")


def layout_of(value: str | None) -> str:
    """A layout name as LAYOUTS writes it: `auto`, the old default (it picked
    wrap or pan by the drawing), and None read as the default; anything else
    unchanged (a caller checks it is in LAYOUTS)."""
    return LAYOUTS[0] if value in (None, "auto") else value


ONCE_WIDTH = 100                                # --once width when stdout isn't a tty
LEGEND_WIDTH = 100                              # --once legend wrap width


def wrap_legend(row, cols: int):
    """Wrap a legend row (a label run, then (marker, word) run pairs) to `cols`,
    breaking between entries; continuation lines are indented under the label. An
    entry wider than a line on its own breaks between its words, the rest under
    its first word."""
    label, items = row[0], [row[i:i + 2] for i in range(1, len(row), 2)]
    indent = (" " * kit.cell_width(label[0]), None)
    out, cur = [], [label]
    for item in items:
        if kit.row_len(cur) + kit.row_len(item) > cols and len(cur) > 1:
            out.append(cur)
            cur = [indent]
        if kit.row_len(cur) + kit.row_len(item) > cols and len(item) == 2:
            (mark, mstyle), (word, wstyle) = item
            pad = " " * (len(word) - len(word.lstrip()))
            lead = kit.row_len(cur) + kit.cell_width(mark) + len(pad)
            parts = kit.wrap_cells(word.lstrip(), max(cols - lead, 8), long_words=False)
            if len(parts) > 1:
                cur = cur + [(mark, mstyle), (pad + parts[0], wstyle)]
                for part in parts[1:]:
                    out.append(cur)
                    cur = [(" " * lead, None), (part, wstyle)]
                cur.append(("  ", wstyle))    # the gap an entry's word ends with
                continue
        cur = cur + item
    out.append(cur)
    return [_rstrip_row(r) for r in out]


def _rstrip_row(row):
    """A row with its trailing blanks dropped (an entry's spacing after the last
    one on a line)."""
    row = list(row)
    while row and not row[-1][0].strip():
        row.pop()
    if row:
        row[-1] = (row[-1][0].rstrip(), row[-1][1])
    return row


def drawn_call_marks(graph, depth: int, payloads: bool) -> frozenset:
    """The call marks the drawing of `graph` to `depth` shows — the tree legend
    lists only these: each call wire's mark (scene.call_mark: `↻`, `⇱`, `↺`),
    `⇱` for an external op's far node, `↶` (kit.SELF_LOOP) for a self-edge that
    is no call (a state's self-transition), and `↩` when a call returns something and
    payloads are on; with them the glyph marks a node of it carries (`≋` a
    stream, `‹›` a generic role) and `ƀ` when a `@borrow(read)` is declared
    (listed only with the access entries), and the outline's structure marks
    (vtree.outline_marks: `┄` internals, `⎫` a one-of set). A missing graph
    (a parse error) shows none."""
    if graph is None:
        return frozenset()
    scn = scene.build_scene(graph, depth=depth)
    calls = [w.call for w in scn.wires if w.call is not None]
    marks = {scene.call_mark(c) for c in calls}
    if any(n.external for n in scn.nodes.values()):
        marks.add("⇱")
    if any(w.src == w.dst and w.call is None for w in scn.wires):
        marks.add(kit.SELF_LOOP)
    if any(sn.node.is_stream for sn in scn.nodes.values()):
        marks.add(kit.STREAM_MARK)
    if any(getattr(sn.node, "is_role", False) for sn in scn.nodes.values()):
        marks.add("‹›")
    if any(w.kind == "access:ƀ" for w in scene.access_wires(graph)):
        marks.add("ƀ")
    if payloads and any(c.returns for c in calls):
        marks.add("↩")
    marks |= vtree.outline_marks(graph, depth)
    return frozenset(marks - {""})


def legend_rows(g, view: str, *, depth: int, payloads: bool, events: str,
                triggers: bool = True, access: bool = False, mods: bool = False,
                drawn=None, sim: bool = False, checks: bool = False,
                calls: frozenset | None = None, arrows: bool = True) -> list:
    """The legend rows (unwrapped) under a drawing of `g` in `view` — live (`?`),
    --once and in the hosts (sigil frames draw, the playground): the view's
    own — the graph's arrows (its compact boxes' marks when `drawn`, the
    drawing's rows, has them), the tree's key (the wires mode `drawn` was
    drawn in, the call marks it shows: `calls`, else drawn_call_marks), the
    flow view's wires, the run view's markers — then (`sim`) a run's marks, the
    run view its path's only, and (`checks`) the checks overlay's. `arrows`:
    the graph's arrows rows; a host's pane (False) keeps only its compact
    boxes' marks, as the live view's default footer shows no arrows, so the
    pane's rows go to the drawing."""
    if view == "tree":
        legend = vtree.tree_legend(
            triggers, payloads, access, mods, events,
            calls=drawn_call_marks(g, depth, payloads) if calls is None else calls,
            wires_mode=vtree.wires_drawn(drawn))
    elif view == "flow":
        legend = [vflow.flow_legend(triggers, payloads, access, mods, events)]
    elif view == "run":
        legend = [vrun.run_legend()]
    elif arrows:
        legend = [vgraph.graph_legend(triggers, payloads, access, mods, events,
                                      compact=vgraph.compact_drawn(drawn))]
    else:
        legend = [vgraph.compact_legend()] if vgraph.compact_drawn(drawn) else []
    if sim:
        legend += [path_legend()] if view == "run" else [sim_legend(view == "tree"),
                                                         path_legend()]
    return legend + ([checks_legend()] if checks else [])


def _legend_word(hk, state) -> tuple[str, bool] | None:
    """(word, bright) for hotkey `hk` in the keys row of a ViewState — the
    setting it shows (`notes:off`, `layout:wrap`), bright when it is not the
    default or is on — or None: not listed now."""
    run = state.view == "run"
    a = hk.action
    if a == "view":
        return f"view:{state.view}", state.view != DEFAULT_VIEW
    if a == "notes":
        mode = state.run_notes if run else state.notes
        return f"notes:{mode}", mode != "off"
    if a == "unroll":
        return f"unroll:{state.unroll or 'all'}", state.unroll != RUN_UNROLL[0]
    if a == "events":
        return f"events:{state.events_mode}", state.events_mode != DEFAULT_EVENTS[state.view]
    if a == "boxes":
        mode = state.boxes if state.view == "graph" else state.wires
        return f"{'boxes' if state.view == 'graph' else 'wires'}:{mode}", mode != "auto"
    if a == "depth":
        depth = state.drawn_depth
        return f"depth:{'all' if depth >= kit.ALL_DEPTH else depth}", depth > 0
    if a == "layout":
        return f"layout:{state.layout}", state.layout != LAYOUTS[0]
    if a == "pick":                # the status bar says the slice's name whole
        return f"slice:{_short(state.slice.name) if state.slice else 'all'}", state.slice is not None
    if a == "whole":               # what F does now: the whole design / the last slice
        if state.focus is not None:
            return hk.word, False
        return ("last", False) if state.last_focus is not None else None
    on = {"sim": state.sim_on, "checks": state.show_checks, "triggers": state.show_triggers,
          "spacing": state.spaced, "payloads": state.payloads, "lint": state.show_lint,
          "mods": state.show_mods, "access": state.show_access}
    return hk.word, bool(on.get(a))


SLICE_WORD = 24                                 # cells of a slice's name in the keys row


def _short(name: str, most: int = SLICE_WORD) -> str:
    """`name` in at most `most` cells, cut with `…`."""
    if kit.cell_width(name) <= most:
        return name
    return "".join(t for t, _ in kit.clip([(name, None)], 0, most - 1)).rstrip() + "…"


def keys_legend(state, brief: bool = False):
    """The hotkeys row for a ViewState: the view's hotkeys (hotkeys.HOTKEYS)
    that work in its view, each with the setting it shows; toggles that are
    on, and settings off their default, are bright. `brief`: each key and
    its word alone (`n notes`, not `n notes:off`), for a pane the settings
    would push keys out of."""
    dim, mid = (kit.GREY["dim"], None, False), (kit.GREY["mid"], None, False)
    row = [("keys   ", dim)]
    for hk in hotkeys.of_mode("view"):
        said = _legend_word(hk, state) if hk.row and hk.works_in(state.view) else None
        if said is None:
            continue
        word, bright = said
        if brief:
            word = word.partition(":")[0]
        label = view_keys() if hk.action == "view" else hk.label
        row += [(label, kit.KEY_STYLE),
                (f" {word}  ", (kit.GREY["light"], None, bright) if bright else mid)]
    return row


def sim_keys_legend(player=None, follow: bool | None = None):
    """The sim-mode hotkeys row (shown while sim mode is on); with a SimPlayer, the
    scenario entry says which of how many is chosen and what it is
    (`[ ] scenario 2/14 · Auth fails → Unauthorized`) and the speed entry the
    speed (`- + speed 2 frames/s`); `follow`: the follow toggle's state
    (`w follow:on`), bright while on."""
    mid = (kit.GREY["mid"], None, False)
    row = [("sim    ", (kit.GREY["dim"], None, False))]
    for hk in hotkeys.of_mode("sim"):
        key, word = hk.label, hk.word
        style = mid
        if key == "[ ]" and player is not None:
            word = player.choice()
        elif key == "- +" and player is not None:
            word = f"speed {speed_text(player.fps)}"
            style = (kit.GREY["light"], None, True)
        elif key == "w" and follow is not None:
            word = f"follow:{'on' if follow else 'off'}"
            style = (kit.GREY["light"], None, True) if follow else mid
        row += [(key, kit.KEY_STYLE), (f" {word}  ", style)]
    return row


def sim_legend(tree: bool = False) -> list:
    """The legend row of the simulation overlay's marks, one row for every view so
    they can't drift apart: tokens (● out in its wire's colour, ○ a return or
    fallback, ✕ failed, a muted ⊘ cancelled — vgraph.sim_look, which the flow
    view draws with too, and vtree's lanes draw them alike; a failed node's
    badge shares the token's ✕ and its meaning, so it is listed once, here), wires
    now, taken before or untouched, the other badges after a label (… waiting, ×n, ↻k) and the
    drawn machine's current state. `tree`: adds the tree view's own entry, `▸` an
    active row."""
    dim, mid = (kit.GREY["dim"], None, False), (kit.GREY["mid"], None, False)
    wire = (kit.EDGE_DEFAULT, None, True)
    trail = (kit.faded(kit.EDGE_DEFAULT, kit.SIM_TRAIL, "trail"), None, False)
    faint = (kit.faded(kit.EDGE_DEFAULT, kit.SIM_FAINT, "faint"), None, False)
    fail = (kit.colour_of("edges-fail"), None, True)
    light = (kit.GREY["light"], None, False)
    state = (kit.kind_color("state"), None, True)
    active = [("▸", (kit.GREY["light"], None, True)), (" active  ", mid)] if tree else []
    return ([("run    ", dim),
             ("●", wire), (" out  ", mid), ("○", wire), (" return / fallback  ", mid),
             ("✕", fail), (" failed  ", mid), (vtree.CANCELLED_MARK, faint), (" cancelled  ", mid),
             ("─", wire), (" now  ", mid), ("─", trail), (" taken  ", mid),
             ("─", faint), (" untouched  ", mid)]
            + active
            + [("…", light), (" waiting  ", mid),
               ("×n", light), (" instances  ", mid), ("↻k", light), (" recursion  ", mid),
               ("◉", state), (" current state  ", mid), ("◉ State", state),
               (" its owner's, machine not drawn", mid)])


def path_legend() -> list:
    """The legend row of the run's path (the row under the footer, path_rows):
    the hops taken so far, ①② its branches, the marks on a hop, and the hop a
    token is on now — bold, or `▸` where there is no colour."""
    dim, mid = (kit.GREY["dim"], None, False), (kit.GREY["mid"], None, False)
    light = (kit.GREY["light"], None, False)
    return [("path   ", dim), ("", mid), ("the hops taken so far:  ", mid),
            ("①②", light), (" its branches  ", mid), ("✖", light), (" failed  ", mid),
            ("⊘", light), (" cancelled  ", mid), ("×N", light), (" repeated  ", mid),
            ("▸", (kit.GREY["mid"], None, True)), (" the hop now (bold in colour)", mid)]


# ---------------------------------------------------------------------------
# Simulation — one document's run and the controls over it (the simulator does the
# running; the views draw a Frame). Pure: the clock comes in as `now`.
# ---------------------------------------------------------------------------

SIM_SPEEDS = (0.25, 0.5, 1, 2, 4, 8, 16, 32)   # frames per second, - / + steps (cure's
                                                # Playback SPEEDS; site.js mirrors them)
SIM_SPEED = 3                                   # the starting speed: 2 frames a second (a hop
                                                # of Limits.hop = 4 ticks takes 2 s)
SIM_LOG_ROWS = 3                                # the recent events above the narration line
_FRACTIONS = {0.25: "¼", 0.5: "½"}


def speed_text(fps: float) -> str:
    """A speed as the status bar writes it: `2 frames/s`, `½ frame/s`, `1 frame/s`."""
    n = _FRACTIONS.get(fps, f"{fps:g}")
    return f"{n} frame{'s' if fps > 1 else ''}/s"


def frame_index(frame: int | None, last: int, default: int = 0) -> int:
    """The frame a --frame N|last value shows in a run whose final frame is
    `last`: N itself, the last for -1 or past the end, `default` for None."""
    if frame is None:
        return default
    return frame if 0 <= frame <= last else last


class UnknownScenario(LookupError):
    """A scenario name the document doesn't have; the message lists the known ones."""


def doc_limits(graph, limits=None):
    """The simulator's bounds for a run of `graph`: the one merge
    (sim.limits_for) of the defaults, the document's `#%` limits and `limits`
    (--limit's "name=N" pairs, laid over them; None: none; a sim.Limits is
    used as it is, so a merged set passes through unchanged)."""
    return simulator.limits_for(simulator.document_limits(graph), limits)


class SimPlayer:
    """The simulator's controls over one parsed document: its scenarios, the
    chosen one's Trace (on the canonical scene), the frame shown, play / pause
    and speed. shown(options) is the run named as a view drawn with those
    SceneOptions draws it (sim.project, cached per options); `at` the frame shown.
    The timing (play / pause, speed, advance, the frame due) is cure's
    Playback (Clock), made only while the run plays and restored (due_at=)
    when the speed, the frame or the document changes: a player that is only
    told a frame (--once, frames draw, the playground) never imports cure's
    terminal-side packages. Its choices (scenario, beats, events) stay here.

    `name`: the scenario to start on (None: `happy`; `a+b` combines two and is
    added to the list); `limits`: --limit's pairs laid over the document's own
    `#%` limits and the defaults (sim.limits_for; None: no flags; a sim.Limits is
    used as it is), kept as given (`given`) for a rebuilt player; `self.limits` the
    merged bounds the runs have. `depth`: the expansion depth the run is drawn to (None: every node drawn) —
    the narration (beats) and the path (hops) name the drawn nodes, a folded
    node by its host (sim.folded_hosts); the owner may change it at any time.
    Raises UnknownScenario for an unknown name."""

    def __init__(self, graph, name: str | None = None, limits=None,
                 depth: int | None = None):
        self.graph = graph
        self.given = limits
        self.limits = doc_limits(graph, limits)
        self.depth = depth
        self.canon = simulator.canonical(graph)
        self.scenarios = simulator.scenarios(self.canon, limits=self.limits)
        names = [sc.name for sc in self.scenarios]
        if name is not None and name not in names:
            try:
                self.scenarios.append(simulator.scenario(self.canon, name, limits=self.limits))
            except KeyError as exc:
                raise UnknownScenario(exc.args[0]) from None
            names.append(name)
        self.index = names.index(name) if name is not None else 0
        self._speed = SIM_SPEED         # an index into SIM_SPEEDS
        self._clock = None              # cure's Playback, only while playing
        self._at = 0                    # the frame shown while paused (no clock)
        self._run()

    def _run(self) -> None:
        """Simulate the chosen scenario and show its first frame (playing on,
        when it was playing)."""
        due = self.due
        self.trace = simulator.simulate(self.canon, self.scenarios[self.index],
                                        limits=self.limits)
        self._resume(0, due)
        self._shown = {}                # SceneOptions → the trace projected onto them
        self._told_at = {}              # depth → (sim.narrate, sim.hops) of the run there

    # -- the clock: cure's Playback over frames 0..last, only while playing -----

    def _resume(self, at: int, due: float | None) -> None:
        """Show frame `at`: playing on with its next frame `due` (monotonic
        seconds; a kept state restored as cure's Playback(..., due_at=)) when
        `due` is given and `at` is not the last frame, else paused (no clock)."""
        if due is None or at >= self.last:
            self._clock, self._at = None, at
            return
        from cure.edge.clock.playback import Playback   # terminal side: see the class
        self._clock = Playback(self.last, fps=float(self.fps), at=at, due_at=due)

    @property
    def at(self) -> int:
        """The frame shown."""
        return self._at if self._clock is None else self._clock.at

    @at.setter
    def at(self, frame: int) -> None:
        self._resume(frame, self.due)

    @property
    def playing(self) -> bool:
        return self._clock is not None and self._clock.playing

    @playing.setter
    def playing(self, on: bool) -> None:
        """Pause, or play on from the frame shown (its next frame due now)."""
        if not on:
            self.pause()
        elif not self.playing:
            self._resume(self.at, time.monotonic())

    @property
    def due(self) -> float | None:
        """When (monotonic seconds) the next frame shows; None while paused."""
        return None if self._clock is None else self._clock.due_at

    @property
    def speed(self) -> int:
        """The speed, an index into SIM_SPEEDS."""
        return self._speed

    @speed.setter
    def speed(self, index: int) -> None:
        self._speed = index
        self._resume(self.at, self.due)

    def pause(self) -> None:
        """Stop playing (the frame shown stays; the clock goes)."""
        self._resume(self.at, None)

    def _told(self) -> tuple:
        """(beats, hops) of the run drawn to self.depth, worked out once per depth."""
        if self.depth not in self._told_at:
            hosts = (None if self.depth is None
                     else simulator.folded_hosts(self.canon, self.depth))
            self._told_at[self.depth] = (simulator.narrate(self.trace, hosts),
                                         simulator.hops(self.trace, hosts))
        return self._told_at[self.depth]

    @property
    def beats(self) -> tuple:
        """The run in plain words (sim.narrate): a Beat per frame where something
        happens, naming the nodes drawn at self.depth."""
        return self._told()[0]

    @property
    def hops(self) -> tuple:
        """Every hop the run sets out on (sim.hops), for the path, between the
        nodes drawn at self.depth."""
        return self._told()[1]

    @property
    def scenario(self):
        return self.scenarios[self.index]

    @property
    def last(self) -> int:
        """The index of the run's final frame."""
        return len(self.trace.frames) - 1

    def rebuilt(self, graph) -> "SimPlayer":
        """A player on a re-parsed document keeping this one's scenario (when it
        still exists, else `happy`), depth, position (clamped), play state and
        speed."""
        try:
            new = SimPlayer(graph, self.scenario.name, self.given, self.depth)
        except UnknownScenario:
            new = SimPlayer(graph, None, self.given, self.depth)
        new._speed = self._speed
        new._resume(min(self.at, new.last), self.due)
        return new

    # -- controls (each returns True when the shown frame changed) -------------

    def choose(self, delta: int) -> bool:
        """The previous (-1) / next (+1) scenario, wrapping; its run from the start."""
        self.index = (self.index + delta) % len(self.scenarios)
        self._run()
        return True

    def step(self, delta: int) -> bool:
        """Pause and move `delta` frames, clamped to the run."""
        self.pause()
        at = max(0, min(self._at + delta, self.last))
        changed, self._at = at != self._at, at
        return changed

    def step_event(self, delta: int) -> bool:
        """Pause and move to the next (+1) / previous (-1) frame where something
        happens (a beat); past the last beat: the final frame, before the first:
        the first frame."""
        self.pause()
        frames = [b.frame for b in self.beats]
        if delta > 0:
            at = next((k for k in frames if k > self.at), self.last)
        else:
            at = next((k for k in reversed(frames) if k < self.at), 0)
        changed, self.at = at != self.at, at
        return changed

    def toggle(self, now: float) -> bool:
        """Play / pause; playing from the final frame starts the run over
        (cure's Playback.play)."""
        if self.playing:
            self.pause()
            return False
        from cure.edge.clock.playback import Playback   # terminal side: see the class
        clock = Playback(self.last, fps=float(self.fps), at=self.at)
        changed = clock.play(now)
        self._clock = clock
        return changed

    def start(self, frame: int | None, play: bool, now: float) -> None:
        """Where the run starts (--frame / --play): at `frame` (None: the first;
        -1 or past the end: the last), playing from there when `play` and it is
        not the last."""
        self._resume(frame_index(frame, self.last), now + self.interval if play else None)

    def faster(self, delta: int, now: float | None = None) -> None:
        """Speed up (+1) / slow down (-1) a step, clamped to SIM_SPEEDS; given
        `now`, the next frame is due a frame at the new speed from it (cure's
        Playback.speed), else when it was due."""
        index = max(0, min(self._speed + delta, len(SIM_SPEEDS) - 1))
        if now is None or not self.playing:
            self.speed = index
        else:
            self._speed = index
            self._clock.speed(float(self.fps), now)

    @property
    def fps(self) -> float:
        """The speed: frames a second."""
        return SIM_SPEEDS[self._speed]

    @property
    def interval(self) -> float:
        return 1.0 / SIM_SPEEDS[self._speed]

    def advance(self, now: float) -> bool:
        """Playing and due by `now`: show the next frame (pausing on the last) —
        or a later one when drawing has fallen behind the speed, so a run plays
        in the same time however slow its frames are to draw (Playback.advance)."""
        if self._clock is None or not self._clock.advance(now):
            return False
        if not self._clock.playing:                    # paused on the last frame
            self.pause()
        return True

    def wait(self, now: float) -> float | None:
        """Seconds until the next frame is due (None: paused)."""
        return None if self._clock is None else self._clock.due(now)

    # -- what is shown -------------------------------------------------------

    def shown(self, options, graph=None):
        """The run (a Trace) named as a view drawn with `options`
        (scene.SceneOptions) draws it — a view of `graph` (a slice of the
        document's, sigil.model.slice.sliced; None: the whole document's). The
        run is always the whole design's: a slice only names less of it."""
        key = (options, None if graph is None else id(graph))
        if key not in self._shown:
            view = scene.build_scene(self.graph if graph is None else graph,
                                     **options._asdict())
            self._shown[key] = (graph, simulator.project(self.trace, view))
        return self._shown[key][1]

    def outside(self, shown) -> bool:
        """Whether the shown frame acts only outside a slice's drawing: the
        whole run has tokens moving there, `shown` (the frame as the slice
        names it) none."""
        return bool(self.trace.frames[self.at].tokens) and not shown.frames[self.at].tokens

    def choice(self) -> str:
        """`scenario <k>/<n> · <label>` — the chosen scenario among them all."""
        sc = self.scenario
        text = f"scenario {self.index + 1}/{len(self.scenarios)}"
        return text + (f" · {sc.label}" if sc.label else "")

    def status(self) -> str:
        """`sim <scenario> ▶ <speed>/s · t<tick>/<last> · episode <k>: <entry>`,
        then the outcome on the final frame."""
        f = self.trace.frames[self.at]
        mark = "▶" if self.playing else "❚❚"
        text = (f"sim {self.scenario.name} {mark} {speed_text(self.fps)} · "
                f"t{f.tick}/{self.trace.frames[-1].tick}")
        if f.entry is not None:
            text += f" · episode {f.episode}: {self.node_name(f.entry)}"
        return text + (f" · {self.trace.outcome}" if self.at == self.last else "")

    def node_name(self, nid: str) -> str:
        """A node id of the run as the document writes it (`(Shopper)`)."""
        sn = self.canon.nodes.get(nid)
        if sn is not None:
            return kit.node_label(sn.node)
        return scene.decision_name(self.canon, nid) or nid

    def log_line(self) -> str:
        """The run's latest log line at the shown frame ("" before any)."""
        return next((f.log[-1] for f in reversed(self.trace.frames[:self.at + 1]) if f.log), "")

    def told(self) -> list:
        """The beats up to the shown frame, oldest first."""
        return [b for b in self.beats if b.frame <= self.at]

    def narration(self) -> str:
        """The latest beat at or before the shown frame, as `tNNN text` ("" before
        any): what is happening, in plain words, while a token travels."""
        told = self.told()
        return beat_line(told[-1]) if told else ""

    def path_branches(self) -> list:
        """The hops the shown frame's episode has taken so far, as branches
        (sim_path): outcomes as far as the shown frame knows them, the hop a
        token is on now marked."""
        f = self.trace.frames[self.at]
        start = next((k for k in range(self.at, -1, -1)
                      if self.trace.frames[k].episode != f.episode), -1) + 1
        return sim_path([h for h in self.hops if start <= h.frame <= self.at],
                        self.node_name, self.at)

    def path(self, mono: bool = True) -> str:
        """The path row's text without its label (path_text): `① (Shopper) -> [API]
        ▸-> [Payments] ×2`; mono: the hop now marked `▸`."""
        return path_text(self.path_branches(), mono)


PATH_ARROW = {"trigger": "⇢", "arm": "◇"}        # hops with no arrow of their own
PATH_MARK = {"failed": "✖", "cancelled": "⊘"}     # how a hop ended
PATH_LABEL = "path   "                           # as wide as the legend's labels
PATH_GAP = "   "                                 # between two branches
PATH_ROWS = 2                                    # the most rows the path takes
PATH_NOW = "▸"                                   # the hop now, where there is no colour


def info_lines(text: str, cols: int, indent: int = 2) -> list[str]:
    """A line of text under a drawing (the summary, a diagnostic) wrapped at
    `cols` between words, each continuation indented `indent`; a ` · ` stays
    with the word after it, a word longer than cols stays whole, and a line
    that fits is kept as it is."""
    if kit.cell_width(text) <= cols:
        return [text]
    lines = kit.wrap_cells(text.replace(" · ", " ·\xa0"), cols, indent=" " * indent,
                           long_words=False, hyphens=False)
    return [ln.replace("\xa0", " ") for ln in lines] or [text]


def beat_line(beat) -> str:
    """A sim.Beat as one line: `tNNN [API] calls [Payments] with charge(total)`,
    the tick zero-padded as the log pads it; a name's control or format character
    escaped (lex.visible)."""
    return visible(f"t{beat.tick:03} {beat.text}")


class PathHop(NamedTuple):
    """One hop of the path as written: `-> [Payments] ✖×4` (text) and whether a
    token is on it now (now)."""
    text: str
    now: bool


def branch_number(n: int) -> str:
    """①, ②, … ⑳, then (21), (22), …"""
    return chr(0x245F + n) if 1 <= n <= 20 else f"({n})"


def sim_path(hops: list, name, at: int | None = None) -> list:
    """Hops (sim.Hop, in order) as the path's branches, [(start, [PathHop])]: a
    hop that goes on from where the last one arrived continues the branch
    (`(Shopper) -> [API] -> [Payments]`), any other starts a new one from its
    source; a hop repeated straight after itself (a retry) counts `×N`. A hop
    that failed on arrival is marked `✖` (`✖×4` repeated), one cancelled `⊘` —
    the latest of a repeat's attempts says. at: the frame shown — only outcomes
    reached by then are marked, and a hop whose token is on its wire then is
    `now` (None: every outcome, nothing now). name(node id) -> text."""
    branches, last, prev = [], None, None
    for h in hops:
        end = h.frame if h.end is None else h.end
        outcome = h.outcome if at is None or end <= at else ""
        now = at is not None and h.frame <= at <= end
        if prev is not None and (h.src, h.kind, h.dst) == prev:
            g = branches[-1][1][-1]
            g[1], g[2], g[3] = g[1] + 1, outcome, g[3] or now
            continue
        if h.src != last or not branches:
            branches.append((name(h.src), []))
        branches[-1][1].append([f"{PATH_ARROW.get(h.kind, h.kind)} {name(h.dst)}", 1, outcome, now])
        last, prev = h.dst, (h.src, h.kind, h.dst)
    out = []
    for start, group in branches:
        written = []
        for text, k, outcome, now in group:
            mark = PATH_MARK.get(outcome, "") + (f"×{k}" if k > 1 else "")
            written.append(PathHop(text + (f" {mark}" if mark else ""), now))
        out.append((start, written))
    return out


def path_text(branches: list, mono: bool = True) -> str:
    """The branches (sim_path) on one line: `① (Shopper) -> [API] -> [Payments]
    ✖×4   ② [API] !> <PaymentFailed>`; mono: the hop now marked `▸` (in colour
    it is bold instead, path_rows)."""
    return PATH_GAP.join(
        " ".join([f"{branch_number(i)} {start}"]
                 + [(PATH_NOW if h.now and mono else "") + h.text for h in hs])
        for i, (start, hs) in enumerate(branches, 1))


def path_rows(branches: list, cols: int, hold: bool = False, mono: bool = False) -> list:
    """The path row under the footer as styled rows: `path` and the branches
    (sim_path), wrapped between hops onto at most PATH_ROWS rows (the next under
    the first's text). Longer, the oldest branches fold into `①–③ …` at the start
    (then the newest branch's oldest hops into `④ …`) so the newest stay whole.
    The hop now is bold (mono: marked `▸`). hold: always PATH_ROWS rows, so the
    rows above don't move as the path grows."""
    dim, mid = (kit.GREY["dim"], None, False), (kit.GREY["mid"], None, False)
    num, bold = (kit.GREY["light"], None, False), (kit.GREY["mid"], None, True)
    width = max(cols - kit.cell_width(PATH_LABEL), 1)

    def hop(h):
        return [((PATH_NOW if h.now and mono else "") + h.text, bold if h.now else mid)]

    def words(folded: int, cut: int):
        """(gap, runs, keep) words, a branch's number and start glued to its first
        hop: the first `folded` branches folded, `cut` hops of the next one left
        out. keep: a branch's width from its first word, to start it on a new row
        rather than split it when it fits there. Lazy: laid() stops at the
        first row too many."""
        any_out = bool(folded)
        if folded:
            span = branch_number(1) + ("" if folded == 1 else "–" + branch_number(folded))
            yield ("", [(span + " …", dim)], 0)
        for i, (start, hs) in enumerate(branches[folded:], folded + 1):
            hs = hs[cut if i == folded + 1 else 0:]
            first = [(branch_number(i) + " ", num), ("…" if cut else start, dim if cut else mid)]
            ws = [first + ([(" ", None)] + hop(hs[0]) if hs else [])] + [hop(h) for h in hs[1:]]
            keep = sum(kit.row_len(w) for w in ws) + len(ws) - 1
            yield (PATH_GAP if any_out else "", ws[0], keep)
            any_out = True
            yield from ((" ", w, 0) for w in ws[1:])

    def laid(ws):
        rows, x = [[]], 0
        for gap, runs, keep in ws:
            n = kit.row_len(runs)
            if rows[-1] and (x + len(gap) + n > width
                             or x + len(gap) + keep > width >= keep):
                if len(rows) == PATH_ROWS:
                    return None
                rows.append([])
                x = 0
            if rows[-1]:
                rows[-1].append((gap, None))
                x += len(gap)
            if n > width:
                return None
            rows[-1] += runs
            x += n
        return rows

    tries = [(k, 0) for k in range(len(branches))] or [(0, 0)]     # no hops: `path` alone
    if branches:
        tries += [(len(branches) - 1, j) for j in range(1, len(branches[-1][1]))]
    body = next((r for r in (laid(words(k, j)) for k, j in tries) if r is not None), None)
    if body is None:                     # one hop wider than a row: its end, cut
        k, j = tries[-1]
        line = [run for gap, runs, _keep in words(k, j) for run in [(gap, None)] + runs]
        over = kit.row_len(line) - width + 2
        body = [[("… ", dim)] + kit.clip(line, over, width - 2)]
    body = body or [[]]
    rows = [[(PATH_LABEL, dim)] + body[0]]
    rows += [[(" " * kit.cell_width(PATH_LABEL), None)] + r for r in body[1:]]
    if hold:
        rows += [[("  ", None)] for _k in range(PATH_ROWS - len(rows))]
    return rows


def sim_report(player: SimPlayer, cols: int = LEGEND_WIDTH, colour: bool = False) -> list[str]:
    """The text --once --sim prints under the drawing: the scenario, its outcome
    and length, the run's path at the shown frame (path_rows, as the live view's
    row under its footer: the hop now bold, or `▸` without colour), the
    simulator's reading conventions, then the run in plain words — one `tNNN …`
    line per beat (sim.narrate). The raw log is in --json. A frame before the
    final one (--frame) is named in the head: `· drawn at frame N (tT)`."""
    sc, trace = player.scenario, player.trace
    head = f"sim {sc.name}" + (f" ({sc.label})" if sc.label else "")
    head += f": {trace.outcome} · {len(trace.frames)} frames"
    if player.at != player.last:
        head += f" · drawn at frame {player.at} (t{trace.frames[player.at].tick:03d})"
    path = [kit.ansi(r, colour).rstrip()
            for r in path_rows(player.path_branches(), cols, mono=not colour)]
    conventions = simulator.Beat(0, 0, simulator.CONVENTIONS)
    return (info_lines(visible(head), cols) + path + [beat_line(conventions)]
            + [beat_line(b) for b in player.beats])


def sim_run(player: SimPlayer, limits=None) -> dict:
    """One run as --sim NAME --json prints it: its facts (sim_facts), then
    "steps" — the run in plain words, [{frame, tick, text}] (sim.narrate) — and
    "log", the simulator's own log lines."""
    out = sim_facts(player.trace, player.limits if limits is None else limits)
    out["steps"] = [b._asdict() for b in player.beats]
    out["log"] = list(player.trace.end["log"])
    return out


# -- every scenario at once (--sim list / --sim all): text an agent reads and
#    diffs between two versions of a design. Running is the edge (run_all); the
#    facts and the table are pure. No scenario is named `list` or `all`: sim
#    names a deviation after its choice point, always with punctuation
#    (`API.charge:fails`, `Risk?>Review`, `Order.Open-Paid->Settled`). --------

SIM_BATCH = ("list", "all")
SIM_WIDTH = 100                                 # the table's columns
SIM_NAME = 24                                   # the name column (a longer name pushes)
SIM_FACTS = ("states", "failed", "routes", "ignored", "replayed", "waiting", "open", "bounds")


def run_all(graph, limits=None):
    """Every scenario of the document (sim.scenarios), each run once, yielded one
    Trace at a time, keeping only its final frame (sim_facts reads the rest from
    `end`). A generator: a reader that keeps only each run's facts holds one run's
    events at a time, not every run's (a large spec's table took gigabytes)."""
    limits = doc_limits(graph, limits)
    canon = simulator.canonical(graph)
    for sc in simulator.scenarios(canon, limits=limits):
        yield simulator.simulate(canon, sc, limits=limits, keep=False)


def _state_text(scn, nid) -> str:
    """A machine state as a transition writes it (`Open`, `+`, `$`)."""
    sn = scn.nodes.get(nid)
    if sn is None:
        return str(nid)
    return {"start": "+", "end": "$", "any": "_"}.get(sn.node.attrs.get("pseudo"), sn.node.name)


def sim_facts(trace, limits=None) -> dict:
    """What one run did, as an agent judges it: the scenario's name and label, its
    outcome and length, then each fact (SIM_FACTS, lists of text, written order,
    no repeats) — `states` each machine's end state, `failed` what failed (a node,
    or a call `A -> B`, `↩ fallback` / `critical`), `routes` the failure routes
    taken, `ignored` events a machine's state had no transition for (`replayed`
    instead, only in a state start, those on the machine's way to its start
    state: sim.replayed, the rule SGC203 reads), `waiting`
    nodes still blocked at the end, `open` `&` joins left open, `bounds` every
    simulator bound hit (base case, visit limit, spawn cap, a loop capped or run
    at the cap with no `@times`, a cut). An overlap run (`Entry@t`) also lists
    `episodes`: each one's number, entry and start tick, in start order.
    `limits`: as doc_limits takes them, for the run's document."""
    limits = doc_limits(trace.scene.graph, limits)
    scn, end, sc = trace.scene, trace.end, trace.scenario
    name = lambda nid: kit.node_label(scn.nodes[nid].node) if nid in scn.nodes else str(nid)
    wires = {w.ident: w for w in scn.wires}
    wire = lambda ident: (f"{name(wires[ident].src)} {wires[ident].kind} "
                          f"{name(wires[ident].dst)}" if ident in wires else str(ident))
    facts = {k: [] for k in SIM_FACTS}
    facts["states"] = [f"{name(o)} {_state_text(scn, s)}" for o, s in end["machines"].items()]
    for ev in end["events"]:
        kind = ev["kind"]
        if kind == "fail":
            what, at = ev["origin"]
            text = name(at) if what == "node" else wire(at)
            text += " ↩ fallback" if ev.get("fallback") else " critical" if ev.get("critical") else ""
            facts["failed"].append(text)
        elif kind == "route":
            facts["routes"].append(wire(ev["wire"]))
        elif kind == "ignored":
            facts["replayed" if ev.get("replayed") else "ignored"].append(f"{name(ev['event'])} in {name(ev['owner'])} "
                                    f"{_state_text(scn, ev['state'])}")
        elif kind == "limit":
            facts["bounds"].append(_bound_text(ev, name, scn))
    facts["bounds"] += _capped_loops(trace, limits, name)
    facts["waiting"] = [name(n) for n in end["stalled"]]
    facts["open"] = [f"{name(d['target'])} missing "
                     + ", ".join(name(m) for m in d["missing"]) for d in end["deposits"]]
    facts = {k: list(dict.fromkeys(v)) for k, v in facts.items()}
    if not sc.machines:     # only a state start replays
        del facts["replayed"]
    out = {"name": sc.name, "label": sc.label, "outcome": trace.outcome,
           "frames": trace.frames[-1].tick + 1, **facts}
    if sc.starts:   # an overlap run: when each episode began
        out["episodes"] = [{**e, "entry": name(e["entry"])} for e in end.get("episodes", ())]
    return out


_BOUND_TEXT = {"depth": "base case", "visits": "visit limit", "spawns": "spawn cap",
               "iterations": "loop capped"}


def _block_ref(scn, owner, index):
    """The scene.BlockRef of a unit's block (None: not in this scene)."""
    return next((b for b in scn.blocks if b.owner == owner and b.index == index), None)


def _block_line(scn, owner, index) -> int:
    ref = _block_ref(scn, owner, index)
    return ref.block.lines[0] if ref is not None and ref.block.lines else 0


def _bound_text(ev: dict, name, scn) -> str:
    """A `limit` event as a bound: `base case at [Walker]`, `cut: frames limit`."""
    what = ev["name"]
    if what not in _BOUND_TEXT:
        if what == "frames" and "frames" in ev:    # counted per episode
            return f"cut: frames limit ({ev['frames']} frames of an episode, from t{ev['start']})"
        return f"cut: {what} limit"
    if what == "iterations":
        return f"loop capped at line {_block_line(scn, ev['node'], ev.get('block'))}"
    return f"{_BOUND_TEXT[what]} at {name(ev['node'])}" if ev.get("node") else _BOUND_TEXT[what]


def _capped_loops(trace, limits, name) -> list:
    """Loops with no `@times` that ran the simulator's cap of iterations (the
    design says nothing about when they stop)."""
    most = trace.end["loops"]
    out = []
    for (owner, index), k in most.items():
        ref = _block_ref(trace.scene, owner, index)
        if ref is None or any(n == "times" for n, _a in ref.block.modifiers):
            continue
        if k >= limits.iterations:
            out.append(f"loop at line {_block_line(trace.scene, owner, index)} "
                       f"ran {k}/{limits.iterations} (the cap, no @times)")
    return out


def expansion_counts(g) -> str:
    """The summary's expansions, units apart from data shapes (`1 unit, 23
    shapes`; no shapes: `2 units`): a shape (`{Doc} := { … }`, Graph.shapes)
    is a data's fields, not a part of the design."""
    shapes = sum(1 for nid in g.expansions if nid in g.shapes)
    units = kit.plural(len(g.expansions) - shapes, "unit")
    return f"{units}, {kit.plural(shapes, 'shape')}" if shapes else units


def _fit(head: str, tail: str, width: int) -> list[str]:
    """head + tail on one line when it fits in width, else tail on an indented
    line of its own."""
    if not tail:
        return [head.rstrip()]
    if kit.cell_width(head) + kit.cell_width(tail) <= width:
        return [head + tail]
    return [head.rstrip(), "    " + tail]


def sim_list(scenarios, width: int = SIM_WIDTH) -> list[str]:
    """--sim list: one line per scenario, its name then its label."""
    pad = min(max((kit.cell_width(sc.name) for sc in scenarios), default=0), 32)
    return [ln for sc in scenarios
            for ln in _fit(kit.ljust_cells(sc.name, pad) + "  ", sc.label, width)]


def sim_table(facts: list, width: int = SIM_WIDTH) -> list[str]:
    """--sim all: per scenario a line `name  outcome  N frames  label` (the label
    on a line of its own when it doesn't fit), then an indented line per fact it
    has (`  failed: …`, wrapped at width); then a summary line. Columns are
    fixed (SIM_NAME), never fitted to the other runs, so a diff between two
    versions of a design shows only the runs that changed."""
    out = []
    for f in facts:
        head = f"{kit.ljust_cells(f['name'], SIM_NAME)} {f['outcome']:<6} {f['frames']:>4} frames  "
        out += _fit(head, f["label"], width)
        out += [ln for k in SIM_FACTS if f.get(k) for ln in _fact_lines(k, f[k], width)]
    return out + [sim_summary(facts)]


def _fact_lines(key: str, items: list, width: int) -> list[str]:
    """`  key: a · b · c`, wrapped between items (never inside one) at width."""
    lines, line = [], f"  {key}: {items[0]}"
    for item in items[1:]:
        if kit.cell_width(line) + 3 + kit.cell_width(item) > width:
            lines.append(line)
            line = "      " + item
        else:
            line += " · " + item
    return lines + [line]


def sim_summary(facts: list) -> str:
    """`N scenarios: a ok, b failed, c cut`."""
    n = {o: sum(f["outcome"] == o for f in facts) for o in ("ok", "failed", "cut")}
    return (f"{len(facts)} scenario{'s' if len(facts) != 1 else ''}: "
            f"{n['ok']} ok, {n['failed']} failed, {n['cut']} cut")


def sim_batch(path: Path, mode: str, dialect=None, as_json: bool = False,
              limits=None) -> int:
    """--sim list | all: print the scenarios (list) or every run's facts (all),
    as text or JSON; no drawing, no lint. Exit status 0: a run is information,
    not a verdict. `limits`: --limit's pairs (doc_limits; None: none given)."""
    kit.use_dialect(dialect)
    g = kit._call(parse.parse_document, read_source(path), dialect)
    limits = doc_limits(g, limits)
    if mode == "list":
        found = simulator.scenarios(simulator.canonical(g), limits=limits)
        text = (json.dumps([{"name": sc.name, "label": sc.label} for sc in found], indent=2,
                           ensure_ascii=False) if as_json else "\n".join(sim_list(found)))
    else:
        facts = [sim_facts(t, limits) for t in run_all(g, limits)]
        text = (json.dumps({"scenarios": facts, "summary": sim_summary(facts)}, indent=2,
                           ensure_ascii=False) if as_json else "\n".join(sim_table(facts)))
    print(text if as_json else visible(text, keep="\n"))
    return 0


# -- the structure reading (--structure): the design as units and the reach of its
#    parts, for refining it (sigil.model.structure reads it; the text is here). --


def structure_text(s, width: int = SIM_WIDTH) -> list[str]:
    """--structure: the reading as text, a section per part, `(none)` under an
    empty one, then the summary. Written order, fixed columns: a diff between two
    versions of a design shows what changed."""
    from sigil.model import structure     # the export model: not in the playground
    out = []

    def section(title: str, lines: list):
        out.extend([title] + (lines or ["  (none)"]) + [""])

    def unit_line(u) -> list:
        where = f" in {u.parent}" if u.parent is not None else ""
        lines = [f"  {u.key}  {u.kind}{where} · {structure.breakdown(u)} · "
                 f"{structure.count(len(u.internal), 'internal flow')}"]
        lines += _fact_lines("  members", list(u.members), width) if u.members else []
        lines += _fact_lines("  calls", list(u.calls), width) if u.calls else []
        lines += _fact_lines("  nests", list(u.nests), width) if u.nests else []
        return lines

    def link_lines(k) -> list:
        return [f"  {k.src} → {k.dst}"] + [
            f"      {f.text}  (line {f.line})"
            + (f"  carries {' '.join(f.carries)}" if f.carries else "") for f in k.flows]

    section("units", [ln for u in s.units for ln in unit_line(u)])
    section("cycles (units whose flows depend on one another)",
            [ln for n, c in enumerate(s.cycles, 1)
             for ln in [f"  cycle {n}: {' · '.join(c.units)}"]
             + [x for k in c.links for x in link_lines(k)]])
    section("up (a unit's flows into a unit enclosing it)",
            [ln for k in s.up for ln in link_lines(k)])
    section("edge (parts that call an actor)",
            [f"  {e.component} in {e.unit} → {' '.join(e.actors)}" for e in s.edge])
    pad = min(max((kit.cell_width(r.component) for r in s.reach), default=0), SIM_NAME) + 2
    section("reach (what each part can drive / be driven by, largest first)",
            [_reach_line(r, pad) for r in s.reach if r.out or r.into
             or r.out_actors or r.in_actors])
    section("pass-throughs (one caller, one callee, no actor)",
            [f"  {p.component} in {p.unit}: {p.caller} → {p.component} → {p.callee}"
             for p in s.pass_throughs])
    section(f"units over {structure.LARGE} components",
            [f"  {u.key}  {structure.count(structure.components(u), 'component')}"
             for u in s.large])
    section("a name declared in two units (one name, one entity)",
            [f"  {r.component}: {' · '.join(r.units)}" for r in s.repeated])
    section("writers per store",
            [_writers_line(w) for w in s.writers])
    return out + [structure.summary(s)]


def _reach_line(r, pad: int) -> str:
    line = (f"  {kit.ljust_cells(r.component, pad)}out {len(r.out):>3}  "
            f"in {len(r.into):>3}  {r.unit}")
    if r.out_actors:
        line += f"  → {' '.join(r.out_actors)}"
    if r.in_actors:
        line += f"  ← {' '.join(r.in_actors)}"
    return line


def _writers_line(w) -> str:
    who = " · ".join(f"{p} ({', '.join(how)})" for p, how in w.writers) or "no writer"
    return f"  {w.store} in {w.unit}  {len(w.writers)}: {who}"


def structure_reading(path: Path, dialect=None, as_json: bool = False) -> int:
    """--structure: print the structure reading of `path` (text or JSON); no
    drawing, no lint, any mode. Exit status 0."""
    from sigil.model import structure
    kit.use_dialect(dialect)
    g = kit._call(parse.parse_document, read_source(path), dialect)
    s = structure.structure_of(
        g, path.stem, kinds=getattr(dialect, "NODE_KINDS", None) or {},
        read_verbs=scene.READ_VERBS + tuple(sorted(
            v for v in getattr(dialect, "READ_VERBS", None) or () if v not in scene.READ_VERBS)))
    print(json.dumps(structure.as_json(s), indent=2, ensure_ascii=False) if as_json
          else visible("\n".join(structure_text(s)), keep="\n"))
    return 0


def sim_json(path: Path, name: str, dialect=None, limits=None,
             depth: int | None = None) -> int:
    """--sim NAME --json: print one run (sim_run) as JSON; no drawing, no lint.
    `depth` (--depth; None: not given, every node named): its steps name the
    nodes a view drawn to it draws. Exit status 0; raises UnknownScenario for
    an unknown name."""
    kit.use_dialect(dialect)
    g = kit._call(parse.parse_document, read_source(path), dialect)
    player = SimPlayer(g, name, limits, depth)
    print(json.dumps(sim_run(player), indent=2, ensure_ascii=False))
    return 0


def run_json(path: Path, name: str | None, dialect=None, limits=None,
             unroll: int | None = None, depth: int | None = None) -> int:
    """--run --json [--sim NAME]: print the run's timeline (vrun.timeline_json:
    lanes with their labels, spans, moves, marks) as JSON — the scenario's run,
    else the happy one; no drawing, no lint. `depth` (--depth; None: not given,
    every level): the timeline as the run view drawn to it. Exit status 0;
    raises UnknownScenario for an unknown name."""
    kit.use_dialect(dialect)
    g = kit._call(parse.parse_document, read_source(path), dialect)
    player = SimPlayer(g, name, limits)
    data = vrun.timeline_json(player.trace, player.limits, unroll,
                              kit.ALL_DEPTH if depth is None else depth)
    print(json.dumps(data, indent=2, ensure_ascii=False))
    return 0


# ---------------------------------------------------------------------------
# Checks — sigil check's findings on one document, mapped onto the Scene a view
# draws (kit.CheckMarks; the views mark them) and listed in a panel. Running
# the checker is the edge (run_checks); the rest is pure.
# ---------------------------------------------------------------------------

CHECK_ROWS = 10                                 # live panel rows (with its summary row)
FOOTER_ROWS = 2                                 # the footer's own rows: the legend rule, the hint


class ChecksUnavailable(RuntimeError):
    """The checker can't run here (sigil.analyse.check is missing)."""


def run_checks(text: str, dialect=None):
    """sigil check's Report on `text` in its document mode. Raises ChecksUnavailable
    without the checker; the checker's own errors pass through."""
    if importlib.util.find_spec("sigil.analyse.check") is None:
        raise ChecksUnavailable("sigil view: checks need sigil.analyse.check")
    from sigil.analyse import check
    return check.check(text, dialect=dialect)


def checks_summary(report) -> str:
    """sigil check's one-line summary of a Report."""
    from sigil.analyse import check
    return check.summary(report)


class CheckEntry(NamedTuple):
    """A finding as the overlay lists and marks it."""
    mark: object                                # kit.CheckMark
    finding: object                             # check.Finding


def check_entries(report) -> list:
    """[CheckEntry]: the findings the report shows, then the acknowledged ones,
    numbered from 1 in that order (sigil check's own output order)."""
    found = [(f, False) for f in report.shown] + [(f, True) for f in report.acknowledged]
    return [CheckEntry(kit.CheckMark(n, f.severity, acked), f)
            for n, (f, acked) in enumerate(found, 1)]


def _line_of(at) -> int:
    try:
        return int(at)
    except (TypeError, ValueError):
        return 0


def finding_targets(anchor: tuple, view, idmap: dict, hosts: dict) -> tuple:
    """(node ids, wire idents) of `view` (a Scene) that a finding's anchor names.
    `idmap` / `hosts`: sim.ident_map / sim.host_map from the canonical Scene
    (the checker's) to `view`. A node: the drawn node standing for it, or the
    wires a landed event rides; a machine: its owner; a wire: the view's wires
    for it; a line (or an acknowledgement's comment): the wires written on it;
    anything else (a block, the document, a limit): nothing."""
    kind, at = anchor
    if kind in ("node", "machine"):
        host = hosts.get(at, at if at in view.nodes else None)
        if host is not None:
            return {host}, set()
        return set(), {w.ident for w in view.wires if w.via == at}
    if kind == "wire":
        return set(), {v for v, _off, _scale in idmap.get(tuple(at), ())}
    if kind in ("line", "comment"):
        line = _line_of(at)
        return set(), {w.ident for w in view.wires if line and w.line == line}
    return set(), set()


def check_marks(entries: list, canon, view):
    """kit.CheckMarks: every entry's mark on what its anchor names in `view`
    (finding_targets), from the canonical Scene `canon`, and the witness tick
    of each one a run shows (check's Hit.at)."""
    idmap = simulator.ident_map(canon, view)
    hosts = simulator.host_map(canon, view)
    nodes, wires, seen = {}, {}, []
    for e in entries:
        hit = e.finding.hit
        ns, ws = finding_targets(hit.anchor, view, idmap, hosts)
        for nid in sorted(ns):
            nodes.setdefault(nid, []).append(e.mark)
        for ident in sorted(ws):
            wires.setdefault(ident, []).append(e.mark)
        if hit.witness is not None and getattr(hit, "at", None) is not None:
            seen.append((hit.witness, hit.at, e.mark))
    return kit.CheckMarks({k: tuple(v) for k, v in nodes.items()},
                          {k: tuple(v) for k, v in wires.items()}, tuple(seen))


def finding_question(f) -> str:
    """What the panel says of a finding: the question it asks (its craft-mode
    message, with what it guessed and the findings folded into it), or
    `accepted: <reason>` for an acknowledged one; a name's control or format
    character escaped (lex.visible)."""
    if f.ack is not None:
        return visible(f"accepted: {f.ack.reason}")
    return visible(replace(f, mode="craft").message)


def entry_rows(e: CheckEntry, cols: int) -> list:
    """An entry's panel rows: `▲1 12:rule-name the question…`, wrapped to `cols`
    under its text; the glyph in its finding's style, the text dimmed when
    acknowledged."""
    glyph = kit.check_glyph(e.mark)
    f = e.finding
    text = f"{glyph} {f.line}:{f.rule.name} {finding_question(f)}"
    lines = kit.wrap_cells(text, max(cols, kit.cell_width(glyph) + 12), long_words=False,
                           indent=" " * (kit.cell_width(glyph) + 1)) or [glyph]
    body = (kit.GREY["dim"] if e.mark.acked else kit.GREY["light"], None, False)
    return ([[(glyph, kit.check_mark_style(e.mark)), (lines[0][len(glyph):], body)]]
            + [[(ln, body)] for ln in lines[1:]])


def checks_panel(summary: str, entries: list, cols: int, limit: int | None = None) -> list:
    """The findings panel: sigil check's summary, then each entry's rows
    (entry_rows); at most `limit` rows (None: all), the last then saying how
    many entries are left out."""
    rows = [[(summary, (kit.GREY["mid"], None, False))]]
    for k, e in enumerate(entries):
        more = entry_rows(e, cols)
        if limit is not None and len(rows) + len(more) > limit - (k < len(entries) - 1):
            rows.append([(f"… {len(entries) - k} more (sigil check)", (kit.GREY["mid"], None, False))])
            break
        rows += more
    return rows


def checks_legend() -> list:
    """The legend row of the checks overlay's marks, one row for every view."""
    dim, mid = (kit.GREY["dim"], None, False), (kit.GREY["mid"], None, False)
    error, warn = kit.CheckMark(0, "error"), kit.CheckMark(0, "warn")
    acked = kit.CheckMark(0, "warn", True)
    return [("checks ", dim),
            (kit.CHECK_GLYPH["error"] + "N", kit.check_mark_style(error)), (" error  ", mid),
            (kit.CHECK_GLYPH["warn"] + "N", kit.check_mark_style(warn)), (" warning  ", mid),
            (kit.CHECK_GLYPH["info"] + "N", kit.check_mark_style(kit.CheckMark(0, "info"))),
            (" info  ", mid),
            (kit.ACKED_GLYPH + "N", kit.check_mark_style(acked)), (" acknowledged (dimmed)  ", mid),
            ("─", kit.check_mark_style(warn)), (" a marked wire / box  ", mid),
            ("N", mid), (" the finding's number in the checks list", mid)]


class ChecksOverlay:
    """One document's findings for the overlay: its Report, the numbered
    entries, and their marks named as each view's Scene names things (marks(),
    cached per scene.SceneOptions, like SimPlayer.shown). `summary`: the
    panel's first row (checks_summary)."""

    def __init__(self, graph, report, summary: str):
        self.graph = graph
        self.report = report
        self.summary = summary
        self.entries = check_entries(report)
        self._canon = None
        self._marks = {}

    def marks(self, options, view_graph=None):
        """kit.CheckMarks for a view drawn with `options` (scene.SceneOptions)
        of `view_graph` (a slice's graph; None: the document's): a finding on a
        node or wire the slice does not draw marks nothing (the panel lists it)."""
        key = (options, None if view_graph is None else id(view_graph))
        if key not in self._marks:
            if self._canon is None:
                self._canon = simulator.canonical(self.graph)
            view = scene.build_scene(self.graph if view_graph is None else view_graph,
                                     **options._asdict())
            self._marks[key] = (view_graph, check_marks(self.entries, self._canon, view))
        return self._marks[key][1]

    def run_marks(self):
        """kit.CheckMarks named as the canonical scene names things — what the
        run view draws (its lanes are the run's nodes)."""
        if "run" not in self._marks:
            if self._canon is None:
                self._canon = simulator.canonical(self.graph)
            self._marks["run"] = (None, check_marks(self.entries, self._canon, self._canon))
        return self._marks["run"][1]

    def panel(self, cols: int, limit: int | None = None, sl=None) -> list:
        """The findings panel; with a slice `sl` (sigil.model.slice.Slice) the
        summary says how many are in it (Slice.covers their line) and those
        come first."""
        if sl is None:
            return checks_panel(self.summary, self.entries, cols, limit)
        inside = [e for e in self.entries if sl.covers(e.finding.line)]
        rest = [e for e in self.entries if not sl.covers(e.finding.line)]
        return checks_panel(f"{self.summary} ({len(inside)} in slice)", inside + rest,
                            cols, limit)


# ---------------------------------------------------------------------------
# --once
# ---------------------------------------------------------------------------

def run_notes_of(notes: str) -> str:
    """The run view's notes (RUN_NOTES) for a --notes mode: off (the default)
    the run's notes, markers or callouts the design's notes on each lane's node."""
    return "run" if notes == "off" else "design"


def compose_view(g, view, *, depth: int, payloads: bool, notes: str, triggers: bool,
                 spaced: bool, width: int | None, access: bool, mods: bool, events: str,
                 trace=None, tick: int = 0, checks=None, limits=None, unroll=None,
                 run_notes: str | None = None, memo=None, keep=None, boxes: str = "auto",
                 wires: str = "auto", rows: int | None = None):
    """(rows, width): the drawing of `g` in a view — a name in VIEWS, or a bool
    as the old tree flag (view_name) — see compose / compose_flow /
    compose_tree / compose_run. `trace`, `tick`: a simulation run drawn over it at
    frame `tick`, named as this view's scene names it (SimPlayer.shown — the same
    Trace object for every frame, so the graph view's per-trace badge slots are
    worked out once), or None. `checks`: the checks overlay's kit.CheckMarks,
    named as this view's scene names things (ChecksOverlay.marks; the run view:
    ChecksOverlay.run_marks), or None. The run view draws `trace` as a timeline
    (None: the happy run, said so; `limits` its bounds), its notes `run_notes`
    (a RUN_NOTES mode; None: run_notes_of(notes)), `unroll` the instances it
    shows before folding (None: sim.RUN_SHOW, 0: all). `memo` (kit.FrameMemo):
    kept by a caller that draws a run frame after frame, so each frame repaints
    only what changed (the drawing is the same); None: from scratch. `keep`:
    the run view of a slice — the node ids it draws (the rest fold into one
    `⋯ outside the slice` lane); the other views are given the slice's graph.
    `boxes` (vgraph.BOXES): the graph view's boxes; `rows`: the pane's height,
    which a graph drawn with boxes auto compacts to fit (None: any height);
    `wires` (vtree.WIRES): the tree view's lanes."""
    view = view_name(view)
    if view == "run":
        return vrun.compose_run(g, trace, tick if trace is not None else None, width,
                                run_notes or run_notes_of(notes), checks, unroll, limits,
                                trace is not None, depth=depth, keep=keep)
    if view == "tree":
        return vtree.compose_tree(g, depth, triggers, spaced, notes, payloads, width, access,
                                  mods, events, trace=trace, tick=tick, checks=checks,
                                  memo=memo, wires=wires)
    if view == "flow":
        return vflow.compose_flow(g, depth, payloads, notes, triggers, width, access, mods,
                                  events, trace=trace, tick=tick, checks=checks, memo=memo)
    return vgraph.compose(g, depth, payloads, notes, triggers, width, access, mods, events,
                          trace=trace, tick=tick, checks=checks, memo=memo, boxes=boxes,
                          rows=rows)


def sim_focus(g, view, *, depth: int, payloads: bool, notes: str, triggers: bool,
              spaced: bool, width: int | None, access: bool, mods: bool, events: str,
              trace, tick: int, limits=None, unroll=None, run_notes: str | None = None,
              memo=None, keep=None, boxes: str = "auto", wires: str = "auto",
              rows: int | None = None):
    """(x, y, w, h): the cells of compose_view's rows (same arguments) where frame
    `tick` of `trace` acts — its tokens and the nodes it has active — in any
    view; None when the frame has nothing drawn in motion. Draws the frame once
    more with those in kit.Probe styles and reads them back (kit.probed_box)."""
    view = view_name(view)
    if view == "graph":
        return vgraph.sim_focus(g, depth, payloads, notes, triggers, width, access, mods,
                                events, trace=trace, tick=tick, memo=memo, boxes=boxes,
                                rows=rows)
    if view == "run":
        rows, _w = vrun.compose_run(g, trace, tick, width, run_notes or run_notes_of(notes),
                                    show=unroll, limits=limits, probe=True, depth=depth,
                                    keep=keep)
    elif view == "tree":
        rows, _w = vtree.compose_tree(g, depth, triggers, spaced, notes, payloads, width,
                                      access, mods, events, trace=trace, tick=tick, probe=True,
                                      memo=memo, wires=wires)
    else:
        rows, _w = vflow.compose_flow(g, depth, payloads, notes, triggers, width, access, mods,
                                      events, trace=trace, tick=tick, probe=True, memo=memo)
    return kit.probed_box(rows)


def focus_slice(g, focus: str | None):
    """(Slice, the graph a view draws) for a --focus spec — the slice and
    sigil.model.slice.sliced of it — or (None, g) without one. Raises
    slicer.SliceError for a spec that names no slice."""
    if not focus:
        return None, g
    s = slicer.resolve(g, focus)
    return s, slicer.sliced(g, s)


def slice_keep(view_graph) -> frozenset:
    """The node ids a slice's graph holds, its kept expansions' too: the run
    view's lanes it keeps (the rest fold into one)."""
    return frozenset(nid for cur, _o, _l in parse.walk_depth(view_graph) for nid in cur.nodes)


def lint_count(diags) -> str:
    """`1 error, 2 warnings`: the diagnostics by severity."""
    words = []
    for sev, word in (("error", "error"), ("warn", "warning"), ("info", "info")):
        n = sum(1 for d in diags if d.severity == sev)
        if n:
            words.append(f"{n} {word}" + ("s" if n > 1 and word != "info" else ""))
    return ", ".join(words) or f"{len(diags)} diagnostics"


def split_diags(diags, sl) -> tuple:
    """(in the slice, outside it): lint is always the whole document's; a
    slice (Slice.covers) shows its own first."""
    inside = [d for d in diags if sl.covers(d.line)]
    return inside, [d for d in diags if not sl.covers(d.line)]


def once(path: Path, depth: int | None, payloads: bool, do_lint: bool,
         dialect=None, colour: bool = False, tree: bool = False,
         triggers: bool = True, spaced: bool = True, notes: str = "off",
         width: int | None = None, access: bool = False, mods: bool = False,
         events: str | None = None, sim: str | None = None, checks: bool = False,
         limits=None, view: str | None = None, unroll: int | None = None,
         layout: str = LAYOUTS[0], frame: int | None = None,
         focus: str | None = None, boxes: str = "auto", wires: str = "auto",
         legend: bool = True) -> int:
    """Print the drawing once, in `view` (a name in VIEWS; None: start_view —
    the tree view when `tree`, else DEFAULT_VIEW). The run view draws `sim`'s run as a
    timeline, or the happy run when no scenario is given (`unroll`: the
    instances it shows before folding; None: sim.RUN_SHOW, 0: all). `width`: the columns to fit it to (None: its
    natural width); the legend wraps at the narrower of that and LEGEND_WIDTH.
    `events`: "land" | "nodes" (None: the view's default, DEFAULT_EVENTS).
    `layout` (LAYOUTS): pan draws the drawing at its natural width whatever
    `width` (the legend and the lines under it still wrap at it); wrap fits it.
    `sim`: a scenario name — the run's frame `frame` (--frame N|last, as
    frame_index reads it; None: the final frame) is drawn over the view (the
    run view: its playhead there) and its legend, outcome and log printed after
    the summary (raises UnknownScenario for an unknown one). `checks`: the checks overlay over the drawing, its
    legend, and the findings panel after lint (the checker failing: why, in
    its place; the exit status stays lint's).
    `depth` (--depth; None: not given): the view is drawn to drawn_depth, the
    run told (narration, path) at `depth` — every node when not given.
    The summary line ends with the document's `#!mode`, when it has one.
    `focus`: a slice spec (sigil.model.slice) — the drawing is that slice of
    the design (a stub ` ⋯` where a kept edge leaves it), the run still the
    whole design's, lint the whole document's with the slice's diagnostics
    first; raises slicer.SliceError for a spec that names no slice.
    `boxes` (vgraph.BOXES): the graph view's boxes — compact ones drawn add
    their legend row under the drawing; `wires` (vtree.WIRES): the tree
    view's lanes. `legend`: the legend rows under the drawing (legend_rows, as
    the live view's `?` shows them; --no-legend: none)."""
    kit.use_dialect(dialect)
    text = read_source(path)
    g = kit._call(parse.parse_document, text, dialect)
    sl, vg = focus_slice(g, focus)
    limits = doc_limits(g, limits)
    view = start_view(view, tree)
    tree = view == "tree"
    told, depth = depth, drawn_depth(view, depth)
    events = events or DEFAULT_EVENTS[view]
    options = scene.SceneOptions(events, triggers, access, depth)
    player = shown = None
    if sim is not None:
        player = SimPlayer(g, sim, limits, told)
        player.at = frame_index(frame, player.last, default=player.last)
        shown = player.shown(options, vg if sl is not None else None)
    overlay = check_failed = None
    if checks:
        try:
            report = run_checks(text, dialect)
            overlay = ChecksOverlay(g, report, checks_summary(report))
        except Exception as exc:       # the drawing still prints
            check_failed = f"checks failed: {type(exc).__name__}: {exc}"
    run = view == "run"
    marks = None
    if overlay is not None:
        marks = overlay.run_marks() if run else overlay.marks(
            options, vg if sl is not None else None)
    if run and player is not None:          # the run view draws the run's own trace
        shown = player.shown(options)
    rows, _w = compose_view(g if run else vg, view, depth=depth, payloads=payloads,
                            notes=notes, triggers=triggers, spaced=spaced,
                            width=None if layout == "pan" else width, access=access,
                            mods=mods, events=events, trace=shown,
                            tick=player.at if player else 0, checks=marks, limits=limits,
                            unroll=unroll, boxes=boxes, wires=wires,
                            keep=slice_keep(vg) if run and sl is not None else None)
    out = [kit.ansi(r, colour) for r in rows]
    legend = legend_rows(vg, view, depth=depth, payloads=payloads, events=events,
                         triggers=triggers, access=access, mods=mods, drawn=rows,
                         sim=player is not None, checks=overlay is not None) if legend else []
    legend_w = LEGEND_WIDTH if width is None else min(LEGEND_WIDTH, width)
    if legend:
        out += [""] + [kit.ansi(ln, colour) for r in legend for ln in wrap_legend(r, legend_w)]
    out.append("")
    mode = kit.doc_mode(text)
    head = (slicer.summary(path.name, sl, vg) if sl is not None else
            f"{path.name}: {len(g.nodes)} nodes, {len(g.edges)} edges, {expansion_counts(g)}")
    out += info_lines(head + (f" · {mode}" if mode else ""), legend_w)
    status = 0
    if do_lint:
        diags = kit.run_lint(text, dialect, path.parent)
        if diags and sl is not None:
            inside, outside = split_diags(diags, sl)
            out.append(f"lint: {lint_count(diags)} ({len(inside)} in slice)")
            out.extend(ln for d in inside for ln in info_lines(d.format(), legend_w))
            out.extend(ln for d in outside
                       for ln in info_lines("(outside) " + d.format(), legend_w))
        elif diags:
            out.extend(ln for d in diags for ln in info_lines(d.format(), legend_w))
        else:
            out.append("lint: OK")
        status = 1 if any(d.severity == "error" for d in diags) else 0
    if overlay is not None:
        out += [""] + [kit.ansi(r, colour) for r in overlay.panel(legend_w, sl=sl)]
    elif check_failed:
        out += [""] + info_lines(check_failed, legend_w)
    if player is not None:
        out += [""] + sim_report(player, legend_w, colour)
    print("\n".join(out))
    return status


# ---------------------------------------------------------------------------
# Live view — ViewState is the whole app minus the terminal (tests drive it);
# tui() is the stdlib alternate-screen loop around it.
# ---------------------------------------------------------------------------

DEPTHS = (0, 1, kit.ALL_DEPTH)
SCROLL_X = 4                                    # columns per left / right key / wheel notch
# The keys that pan: (dx, dy) a press moves the origin (pgup / pgdn / space: dy pages).
PAN_KEYS = {"up": (0, -1), "k": (0, -1), "down": (0, 1), "j": (0, 1),
            "left": (-SCROLL_X, 0), "h": (-SCROLL_X, 0), "right": (SCROLL_X, 0), "L": (SCROLL_X, 0),
            "pgup": (0, -1), "pgdn": (0, 1), " ": (0, 1)}
WHEEL_Y = 3                                     # rows per wheel notch
POLL_S = 0.3                                    # how often to stat the file
TICK_S = 0.1                                    # key wait per loop turn
FOLLOW_MARGIN = 2                               # cells kept around a followed run's focus


# -- placing the drawing in the viewport: cure's Viewport (Layout) keeps the
#    origin — the drawing cell at the viewport's first cell; negative = blank
#    lead-in — its bounds (fitted: clamped, natural: free) and the follow. The
#    helpers below are one axis of it; home and the centre are sigil's. --------

def _axis(size: int, view: int, origin: int = 0, fit: bool = True) -> Viewport:
    """One axis as a Viewport (the other axis empty): fitted is cure's
    clamped mode, natural its free one."""
    return Viewport(size, 0, view, 0, x=origin, free=not fit)


def lead_in(width: int, cols: int) -> int:
    """The blank columns before a drawing `width` wide in a `cols`-wide window:
    a narrower drawing is centred across it, a wider one starts at its edge."""
    return max((cols - width) // 2, 0)


def _content_span(row) -> tuple[int, int] | None:
    """(first, end) columns of a row's drawn cells, its blanks either side
    left out; None for a blank row."""
    x, lo, hi = 0, None, 0
    for text, _st in row:
        w = kit.cell_width(text)
        if text.strip():
            if lo is None:
                lo = x + len(text) - len(text.lstrip())
            hi = x + w - (len(text) - len(text.rstrip()))
        x += w
    return None if lo is None else (lo, hi)


def home_x(body, cols: int, vh: int) -> int:
    """Where a drawing wider than the window opens across (the origin's x):
    centred on its entry — the first run of drawn rows in its first `vh` (up
    to a blank row; a section's rule, run out to the drawing's width, left
    out) — so a drawing whose sections are centred within the widest opens on
    its entry, not on a blank column 0; at the start of that span when it is
    wider than the window. 0 for a drawing that fits (lead_in centres it)."""
    width = max((kit.row_len(r) for r in body), default=0)
    if width <= cols:
        return 0
    spans = []
    for r in body[:vh]:
        sp = None if isinstance(r, kit.RuleRow) else _content_span(r)
        if sp is not None:
            spans.append(sp)
        elif spans:
            break
    if not spans:
        return 0
    lo, hi = min(a for a, _b in spans), max(b for _a, b in spans)
    x = lo if hi - lo > cols else (lo + hi) // 2 - cols // 2
    return max(0, min(x, width - cols))


def centre_origin(size: int, view: int) -> int:
    """The drawing's middle on the viewport's middle (key z, across)."""
    return (size - view) // 2 if size > view else -((view - size) // 2)


def pan_bounds(size: int, view: int, fit: bool) -> tuple[int, int]:
    """(lowest, highest) origin, the Viewport's bounds. Fitted: pinned at its
    start while the drawing fits, else scrolled within it. Natural (free pan):
    anywhere that keeps at least half the viewport (or all of a smaller drawing)
    on screen."""
    return _axis(size, view, fit=fit).bounds[0]


def placed(vp: Viewport, request: str | None, home: int = 0) -> Viewport:
    """`vp` with `request` resolved, clamped to its bounds: "home" — the
    drawing's top row at `home` across (home_x); "centre" — centred across
    (centre_origin), its row kept; None — its origin kept."""
    if request == "home":
        return vp.scroll_to(home, 0)
    if request == "centre":
        return vp.scroll_to(centre_origin(vp.content_w, vp.view_w), vp.y)
    return vp.clamped()


def place(size: int, view: int, origin: int, fit: bool, request: str | None) -> int:
    """The origin to draw at on one axis: placed() of it."""
    return placed(_axis(size, view, origin, fit), request).x


def wheel_step(code: int) -> tuple[int, int]:
    """(dx, dy) of a wheel notch from its SGR button code: up / down scroll rows,
    a sideways wheel or shift+wheel scrolls columns."""
    sign = -1 if code & 1 == 0 else 1          # 64 up / 66 left: back; 65 / 67: on
    if code & 2 or code & 4:
        return sign * SCROLL_X, 0
    return 0, sign * WHEEL_Y


def _valid_events(v) -> bool:
    return (isinstance(v, dict) and set(v) <= set(DEFAULT_EVENTS)
            and all(m in EVENT_MODES for m in v.values()))


# The live view's settings (sigil.present.prefs): every one a key changes, as
# ViewState.settings() reads them and apply_settings() sets them. A view opens
# with the call's flags over the ones saved last over these defaults.
VIEW_SETTINGS = (
    prefs.Setting("view", DEFAULT_VIEW, prefs.one_of(*VIEWS)),
    prefs.Setting("layout", LAYOUTS[0], prefs.one_of(*LAYOUTS)),
    prefs.Setting("depth", None, lambda v: v is None or prefs.one_of(*DEPTHS)(v)),
    prefs.Setting("notes", NOTE_MODES[0], prefs.one_of(*NOTE_MODES)),
    prefs.Setting("run_notes", run_notes_of(NOTE_MODES[0]), prefs.one_of(*RUN_NOTES)),
    prefs.Setting("unroll", RUN_UNROLL[0], prefs.one_of(*RUN_UNROLL)),
    prefs.Setting("triggers", True, prefs.is_bool),
    prefs.Setting("events", dict(DEFAULT_EVENTS), _valid_events),
    prefs.Setting("spacing", True, prefs.is_bool),
    prefs.Setting("boxes", vgraph.BOXES[0], prefs.one_of(*vgraph.BOXES)),
    prefs.Setting("wires", vtree.WIRES[0], prefs.one_of(*vtree.WIRES)),
    prefs.Setting("payloads", False, prefs.is_bool),
    prefs.Setting("mods", False, prefs.is_bool),
    prefs.Setting("access", False, prefs.is_bool),
    prefs.Setting("checks", False, prefs.is_bool),
    prefs.Setting("sim", False, prefs.is_bool),
    prefs.Setting("lint", False, prefs.is_bool),
    prefs.Setting("keys", False, prefs.is_bool),
    prefs.Setting("follow", True, prefs.is_bool),
    prefs.Setting("speed", SIM_SPEEDS[SIM_SPEED], prefs.one_of(*SIM_SPEEDS)),
)


def explicit_settings(a) -> dict:
    """The settings a `sigil view` call gives by its flags (the parsed args):
    only those it names, as VIEW_SETTINGS names them."""
    out = {}
    view = next((v for v in VIEWS if getattr(a, v, False)), None)
    if view is not None:
        out["view"] = view
    for name, given in (("layout", a.layout), ("depth", a.depth), ("unroll", a.unroll),
                        ("boxes", getattr(a, "boxes", None)
                         or ("compact" if getattr(a, "compact", False) else None)),
                        ("wires", getattr(a, "wires", None))):
        if given is not None:
            out[name] = given
    if a.notes is not None:
        out["notes"], out["run_notes"] = a.notes, run_notes_of(a.notes)
    if a.events is not None:
        out["events"] = events_by_view(a.events)
    for name, flag in (("payloads", "payloads"), ("access", "access"), ("mods", "mods"),
                       ("checks", "checks")):
        if getattr(a, flag, False):
            out[name] = True
    if a.no_triggers:
        out["triggers"] = False
    if getattr(a, "compact", False):
        out["spacing"] = False
    if a.sim is not None:
        out["sim"] = True
    return out


class ViewState:
    def __init__(self, path: Path, depth: int | None = None, payloads: bool = False,
                 do_lint: bool = True, dialect=None, tree: bool = False,
                 triggers: bool = True, spaced: bool = True, notes: str = "off",
                 access: bool = False, mods: bool = False, events: str | None = None,
                 sim: str | None = None, checks: bool = False, limits=None,
                 view: str | None = None, unroll: int | None = None, layout: str = LAYOUTS[0],
                 focus: str | None = None, boxes: str = "auto", wires: str = "auto",
                 remember=None):
        """`remember`: called with {setting: value} (VIEW_SETTINGS) for each
        setting a key changes (None: nothing is kept). `boxes`: the graph view's boxes (vgraph.BOXES; key b there), `wires`
        the tree view's lanes (vtree.WIRES; key b there). `layout`: how a drawing wider than the window is shown, a name in
        LAYOUTS (key o; `auto` read as wrap: layout_of). `view`: the view to start
        in (a name in VIEWS; None: start_view — the tree view when `tree`, else
        DEFAULT_VIEW). `unroll`: the run view's instances shown
        before folding (None: sim.RUN_SHOW; 0: all; key u). `events`: the events mode every view starts
        in (None: each view's default, DEFAULT_EVENTS); each view then keeps its
        own (key v). `sim`: a
        scenario to start in sim mode on (None: sim mode off until x).
        `checks`: start with the checks overlay on (key c). `depth` (--depth;
        None: not given, see drawn_depth) the expansion depth (key d gives one).
        `focus`: a slice spec (sigil.model.slice; --focus) — the views draw
        that slice of the design (view_graph); / picks another, { } step
        through them, F turns it off and on. The run and lint stay the whole design's."""
        self.path = path
        self.limits = limits                   # --limit's pairs, over the document's own (doc_limits)
        self.show_access = access
        self.show_mods = mods
        self.mode = ""
        self.view = start_view(view, tree)
        self.events = events_by_view(events)   # {view: "land" | "nodes"}
        self.notes = notes
        self.run_notes = run_notes_of(notes)   # the run view's own (n there): RUN_NOTES
        self.unroll = RUN_UNROLL[0] if unroll is None else unroll
        self.show_triggers = triggers
        self.spaced = spaced
        self.boxes = boxes                     # b in the graph view: vgraph.BOXES
        self.wires = wires                     # b in the tree view: vtree.WIRES
        self._depth = depth                    # --depth or d (None: not given, drawn_depth)
        self.payloads = payloads
        self.do_lint = do_lint         # --no-lint: no lint count in the hint row
        self.show_lint = False         # l: the lint panel open (else a count in the hint row)
        self.show_keys = False         # ?: the full keys and the view's legend under the drawing
        self.dialect = dialect
        kit.use_dialect(dialect)
        self.stamp = None
        self.text = None
        self.graph = None
        self.error = None
        self.diags = []
        self.updated = ""
        self.title = ""
        self.layout = layout_of(layout)    # o: wrap | pan (LAYOUTS)
        self.placing = "wrap"          # what the last frame drew: wrap (fitted) | pan (natural)
        self.sx = self.sy = 0          # the origin: drawing cell at the viewport's top-left
        self._place = "home"           # a pending "home" / "centre", resolved by frame()
        self._moved = False            # the reader moved the origin since the last frame
        self._anchor = None            # (x, y) fractions of the drawing the reader panned to
                                       # (None: not panned — a resize re-homes)
        self._extent = None            # (cols, vh, placing) of the last frame
        self._drag = None              # (x, y, sx, sy) where a mouse drag started
        self._vh = 1                   # viewport height of the last frame (a page)
        self._natural = None           # (pane rows, rows, width): the drawing at its natural width
        self._fit = None               # ((cols, pane rows), rows, width): fitted to cols
        self._pane = None              # the last frame's viewport height (None: no frame yet)
        self.sim_on = sim is not None  # x: the run drawn over the view
        self.player = None             # SimPlayer, made on the first sim mode with a graph
        self.sim_error = None          # why the simulator could not run (a footer row)
        self._sim_name = sim           # the scenario that player starts on
        self.sim_start = None          # (frame | None, play): where it starts (--frame, --play)
        self.follow = True             # w: pan to keep the run's focus in view
        self._speed = SIM_SPEEDS[SIM_SPEED]    # the speed a new player starts at (frames/s)
        self.remember = remember
        self._followed = None          # what the last follow panned for (see _follow)
        self.show_checks = checks      # c: the checks overlay and its panel
        self.checks = None             # ChecksOverlay of the current text (made while on)
        self.check_error = None        # why the checker could not run (a footer row)
        self.memo = kit.FrameMemo()    # what a run's frames keep (compose_view's memo)
        self._calls = None             # (graph, depth, payloads, drawn_call_marks of them)
        self.focus = focus or None     # the slice spec (--focus, / or { })
        self.slice = None              # its sigil.model.slice.Slice (None: the whole design)
        self.last_focus = None         # the slice last shown and left for the whole design
        self.focus_error = None        # the spec matches nothing in this version (a footer row)
        self.picking = None            # / typed so far: the slice picker is open
        self._sliced = None            # (graph, spec, sliced graph)

    @property
    def fit(self) -> bool:
        """Whether the last frame drew the drawing fitted (wrap) rather than
        natural (pan); setting it sets the layout to wrap or pan."""
        return self.layout == "wrap"

    @fit.setter
    def fit(self, on: bool) -> None:
        self.layout = self.placing = "wrap" if on else "pan"

    @property
    def tree(self) -> bool:
        """Whether the tree view is shown (setting it: the tree, else the graph)."""
        return self.view == "tree"

    @tree.setter
    def tree(self, on: bool) -> None:
        self.view = view_name(bool(on))

    @property
    def events_mode(self) -> str:
        """The active view's events mode."""
        return self.events[self.view]

    @property
    def view_graph(self):
        """The graph the views draw: the slice's (sigil.model.slice.sliced,
        cached per graph and spec), else the document's."""
        if self.slice is None or self.graph is None:
            return self.graph
        if (self._sliced is None or self._sliced[0] is not self.graph
                or self._sliced[1] != self.slice):
            self._sliced = (self.graph, self.slice, slicer.sliced(self.graph, self.slice))
        return self._sliced[2]

    def _resolve_focus(self) -> None:
        """Resolve the focus spec on the current graph: its Slice, or — it
        matching nothing now (a section renamed) — the whole document and a
        footer row saying so."""
        self.slice, self.focus_error = None, None
        if not self.focus or self.graph is None:
            return
        try:
            self.slice = slicer.resolve(self.graph, self.focus)
        except slicer.SliceError:
            self.focus_error = f"focus '{self.focus}' no longer matches: F clears, / picks"

    def set_focus(self, spec: str | None) -> None:
        """Show the slice `spec` names (None: the whole design) and home the
        view."""
        if self.slice is not None and not spec:
            self.last_focus = self.focus       # F brings it back
        self.focus = spec or None
        self._resolve_focus()
        self.home()
        self._recompose()

    def settings(self) -> dict:
        """The view's settings now, as VIEW_SETTINGS names them."""
        return {"view": self.view, "layout": self.layout, "depth": self._depth,
                "notes": self.notes, "run_notes": self.run_notes, "unroll": self.unroll,
                "triggers": self.show_triggers, "events": dict(self.events),
                "spacing": self.spaced, "boxes": self.boxes, "wires": self.wires,
                "payloads": self.payloads, "mods": self.show_mods,
                "access": self.show_access, "checks": self.show_checks,
                "sim": self.sim_on, "lint": self.show_lint, "keys": self.show_keys,
                "follow": self.follow,
                "speed": self.player.fps if self.player is not None else self._speed}

    def apply_settings(self, values: dict) -> None:
        """Open with `values` (prefs.resolve over VIEW_SETTINGS): before the
        first frame."""
        self.view, self.layout, self._depth = values["view"], values["layout"], values["depth"]
        self.notes, self.run_notes, self.unroll = (values["notes"], values["run_notes"],
                                                   values["unroll"])
        self.show_triggers, self.spaced = values["triggers"], values["spacing"]
        self.events = {**DEFAULT_EVENTS, **values["events"]}
        self.boxes, self.wires = values["boxes"], values["wires"]
        self.payloads, self.show_mods = values["payloads"], values["mods"]
        self.show_access, self.show_checks = values["access"], values["checks"]
        self.sim_on, self.show_lint, self.show_keys = (values["sim"], values["lint"],
                                                       values["keys"])
        self.follow, self._speed = values["follow"], values["speed"]

    def _keep_changed(self, before: dict) -> None:
        """Hand `remember` the settings that differ from `before`."""
        after = self.settings()
        changed = {k: v for k, v in after.items() if before.get(k) != v}
        if changed:
            self.remember(changed)

    def candidates(self) -> list:
        """The slices of the current graph (sigil.model.slice.candidates)."""
        return slicer.candidates(self.graph) if self.graph is not None else []

    def picks(self) -> list:
        """The candidates the picker's text matches (case folded), at most 9."""
        text = (self.picking or "").lower()
        return [c for c in self.candidates()
                if text in c.name.lower() or any(text in a.lower() for a in c.aliases)][:9]

    # -- model ---------------------------------------------------------------

    def reload(self, force: bool = False) -> bool:
        """Re-read the file if it changed (cure's Files watch: its mtime, size,
        inode and device; missing mid-save, or never seen: the last view kept).
        Returns True when the view changed."""
        from cure.edge.files.watch import watch   # terminal side (see tui)
        stamp = watch(self.path, self.stamp)
        if stamp is None or (stamp == self.stamp and not force):
            return False
        self.stamp = stamp
        try:
            text = read_source(self.path)
        except SourceError as exc:     # not UTF-8, too large: say so, keep the last drawing
            self.error = f"cannot read {self.path.name}: {exc.strerror}"
            self._recompose()
            return True
        except OSError:
            return False
        self.text = text
        self.title = kit.doc_title(text, self.dialect)
        self.mode = kit.doc_mode(text)
        try:
            self.graph = kit._call(parse.parse_document, text, self.dialect)
            self.error = None
            self.memo = kit.FrameMemo()    # what the last document's frames kept goes
        except Exception as exc:       # keep the last good graph on screen
            self.error = f"parse failed: {type(exc).__name__}: {exc}"
        self.diags = kit.run_lint(text, self.dialect, self.path.parent)
        if self.error is None:
            self._resolve_focus()
        self.checks = None             # re-checked when next shown
        self.updated = time.strftime("%H:%M:%S")
        if self.error is None and self.player is not None:
            self.player = self._sim(self.player.rebuilt, self.graph)
        self._recompose()
        return True

    def _sim(self, make, *args):
        """make(*args) — a SimPlayer — or None with sim_error saying why not (the
        live view keeps running when the simulator can't). UnknownScenario passes
        through for the caller to handle."""
        try:
            player = make(*args)
        except UnknownScenario:
            raise
        except Exception as exc:
            self.sim_error = f"sim failed: {type(exc).__name__}: {exc}"
            return None
        self.sim_error = None
        player.depth = self.depth  # told where drawn (None: every node named, as --sim --json)
        return player

    def _ensure_player(self) -> None:
        """Sim mode with a graph and no player yet: make one on the requested
        scenario (an unknown name: the error shown, `happy` played)."""
        if not self.sim_on or self.player is not None or self.graph is None:
            return
        name, self._sim_name = self._sim_name, None
        try:
            self.player = self._sim(SimPlayer, self.graph, name, self.limits)
        except UnknownScenario as exc:  # say so, play `happy`
            self.player = self._sim(SimPlayer, self.graph, None, self.limits)
            self.sim_error = f"sim: {exc}"
        if self.player is not None and self.player.fps != self._speed:
            self.player.faster(SIM_SPEEDS.index(self._speed) - SIM_SPEEDS.index(self.player.fps))
        if self.player is not None and self.sim_start is not None:
            (frame, play), self.sim_start = self.sim_start, None
            self.player.start(frame, play, time.monotonic())

    def _ensure_checks(self) -> None:
        """Checks on with a graph and no findings yet: run the checker on the
        current text (it failing: check_error says why, the view runs on)."""
        if not self.show_checks or self.checks is not None or self.graph is None:
            return
        try:
            report = run_checks(self.text, self.dialect)
            self.checks = ChecksOverlay(self.graph, report, checks_summary(report))
            self.check_error = None
        except Exception as exc:
            self.check_error = f"checks failed: {type(exc).__name__}: {exc}"

    def check_marks(self):
        """The checks overlay as the active view draws it (kit.CheckMarks), or
        None: the overlay is off or has no findings to mark."""
        if not self.show_checks or self.checks is None:
            return None
        if self.view == "run":
            return self.checks.run_marks()
        return self.checks.marks(self._scene_options(),
                                 self.view_graph if self.slice is not None else None)

    @property
    def depth(self) -> int | None:
        """The expansion depth given (--depth or d), None until one is."""
        return self._depth

    @depth.setter
    def depth(self, depth: int | None) -> None:
        """Give (or, None, take back) the depth: every view is drawn there and
        the run told there, so the player is told it too and the drawing is
        composed again (no caller keeps one drawn at the old depth)."""
        self._depth = depth
        if self.player is not None:
            self.player.depth = depth
        self._recompose()

    @property
    def drawn_depth(self) -> int:
        """The depth the active view is drawn to: self.depth once given; until
        then the run view every level, the others DEFAULT_DEPTH (drawn_depth)."""
        return drawn_depth(self.view, self.depth)

    def _scene_options(self):
        """The SceneOptions the active view is drawn with."""
        return scene.SceneOptions(self.events_mode, self.show_triggers, self.show_access,
                                  self.drawn_depth)

    def sim_trace(self):
        """The run named as the active view draws it (None: sim mode is off or
        has no run); the frame shown is self.player.at."""
        if not self.sim_on or self.player is None:
            return None
        if self.view == "run" or self.slice is None:
            return self.player.shown(self._scene_options())
        return self.player.shown(self._scene_options(), self.view_graph)

    def _recompose(self):
        """Something drawn changed: drop the composed drawings (frame() composes
        the one it shows, natural or fitted, when it needs it)."""
        self._ensure_player()
        self._ensure_checks()
        self._fit = None
        self._natural = None

    def natural(self):
        """(rows, width): the drawing at its natural width; cached until the view
        (or, for a graph whose boxes auto fits to the pane, its height) changes."""
        if self._natural is None or self._natural[0] != self._pane_rows():
            self._natural = (self._pane_rows(), *self._compose(None))
        return self._natural[1:]

    def _pane_rows(self) -> int | None:
        """The pane's height a graph drawing compacts its boxes to fit (boxes
        auto, wrap layout): the last frame's viewport; else None."""
        if self.view == "graph" and self.boxes == "auto" and self.layout != "pan":
            return self._pane
        return None

    @property
    def _rows(self):
        return self.natural()[0]

    @property
    def _width(self) -> int:
        return self.natural()[1]

    def _compose(self, width: int | None):
        if self.graph is None:
            return [], 0
        run = self.view == "run"
        return compose_view(self.graph if run else self.view_graph, self.view,
                            depth=self.drawn_depth, keep=self._keep() if run else None,
                            payloads=self.payloads,
                            notes=self.notes, run_notes=self.run_notes,
                            triggers=self.show_triggers, spaced=self.spaced,
                            width=width, access=self.show_access, mods=self.show_mods,
                            events=self.events_mode, trace=self.sim_trace(),
                            tick=self.player.at if self.player else 0,
                            checks=self.check_marks(), limits=self.limits, unroll=self.unroll,
                            memo=self.memo, boxes=self.boxes, wires=self.wires,
                            rows=self._pane_rows())

    def _keep(self):
        """The run view's lanes kept for a slice (slice_keep), None: all."""
        return slice_keep(self.view_graph) if self.slice is not None else None

    def fitted(self, cols: int):
        """(rows, width): the drawing rearranged to fit `cols` columns when it can
        be (see compose / compose_tree); cached until the view or the size changes."""
        size = (cols, self._pane_rows())
        if self._fit is None or self._fit[0] != size:
            self._fit = (size, *self._compose(cols))
        return self._fit[1], self._fit[2]

    # -- keys ----------------------------------------------------------------

    def key(self, k: str, page: int | None = None, now: float = 0.0) -> bool:
        """Apply a key: the hotkey it presses (hotkeys.lookup: the picker's
        while it is open, sim mode's while that is on, then the view's — in
        the views that key works in). Returns True when the view changed.
        Paging moves by `page` rows (default: the last frame's viewport
        height). `now`: the monotonic clock, for play. A setting the key
        changes is handed to `remember`."""
        if self.remember is None:
            return self._apply_key(k, page, now)
        before = self.settings()
        changed = self._apply_key(k, page, now)
        self._keep_changed(before)
        return changed

    def _apply_key(self, k: str, page: int | None, now: float) -> bool:
        if self.picking is not None:
            return self._pick_key(k)
        if self.sim_on and self.player is not None:
            hk = hotkeys.lookup(k, "sim", self.view)
            if hk is not None:
                return self._sim_key(hk.action, k, now)
        hk = hotkeys.lookup(k, "view", self.view)
        if hk is None:
            return False
        page = self._vh if page is None else page
        return getattr(self, f"_key_{hk.action}")(k, page) is not False

    # Each _key_<action> applies its hotkey (hotkeys.HOTKEYS): (the key, a
    # page's rows); False when nothing changed.

    def _key_view(self, k, _page):     # a digit: that view (1 the first in VIEWS)
        return self._show_view(VIEWS[int(k) - 1])

    def _key_next_view(self, _k, _page):
        return self._show_view(VIEWS[(VIEWS.index(self.view) + 1) % len(VIEWS)])

    def _show_view(self, to: str):
        if to == self.view:
            return False
        self.view = to
        self.home()
        self._recompose()

    def _key_sim(self, _k, _page):     # off pauses the run: it resumes paused where it was
        self.sim_on = not self.sim_on
        if self.player is not None:
            self.player.pause()
        self._recompose()

    def _key_checks(self, _k, _page):
        self.show_checks = not self.show_checks
        self._recompose()

    def _key_notes(self, _k, _page):   # the run view's own: run → design → off
        if self.view == "run":
            self.run_notes = RUN_NOTES[(RUN_NOTES.index(self.run_notes) + 1) % len(RUN_NOTES)]
        else:
            self.notes = NOTE_MODES[(NOTE_MODES.index(self.notes) + 1) % len(NOTE_MODES)]
        self._recompose()

    def _key_unroll(self, _k, _page):  # instances shown before folding: 3 → 8 → all
        self.unroll = RUN_UNROLL[(RUN_UNROLL.index(self.unroll) + 1) % len(RUN_UNROLL)
                                 if self.unroll in RUN_UNROLL else 0]
        self._recompose()

    def _key_triggers(self, _k, _page):
        self.show_triggers = not self.show_triggers
        self._recompose()

    def _key_events(self, _k, _page):  # flips the active view's mode only
        view = self.view
        self.events[view] = EVENT_MODES[(EVENT_MODES.index(self.events[view]) + 1)
                                        % len(EVENT_MODES)]
        self._recompose()

    def _key_spacing(self, _k, _page):
        self.spaced = not self.spaced
        self._recompose()

    def _key_boxes(self, _k, _page):   # graph: boxes auto → compact → full; tree: its wires
        if self.view == "graph":
            self.boxes = vgraph.BOXES[(vgraph.BOXES.index(self.boxes) + 1) % len(vgraph.BOXES)]
        else:
            self.wires = vtree.WIRES[(vtree.WIRES.index(self.wires) + 1) % len(vtree.WIRES)]
        self._recompose()

    def _key_layout(self, _k, _page):  # re-homes unless you have panned
        self.layout = LAYOUTS[(LAYOUTS.index(self.layout) + 1) % len(LAYOUTS)]
        self._rehome()

    def _key_depth(self, _k, _page):   # the next larger depth, wrapping to the first
        self.depth = next((d for d in DEPTHS if d > self.drawn_depth), DEPTHS[0])

    def _key_payloads(self, _k, _page):
        self.payloads = not self.payloads
        self._recompose()

    def _key_mods(self, _k, _page):
        self.show_mods = not self.show_mods
        self._recompose()

    def _key_access(self, _k, _page):
        self.show_access = not self.show_access
        self._recompose()

    def _key_pick(self, _k, _page):
        self.picking = ""

    def _key_step(self, k, _page):     # the previous / next slice, in document order
        names = [c.name for c in self.candidates()]
        if not names:
            return False
        now_at = names.index(self.slice.name) if (
            self.slice is not None and self.slice.name in names) else None
        if now_at is None:
            to = 0 if k == "}" else len(names) - 1
        else:
            to = (now_at + (1 if k == "}" else -1)) % len(names)
        self.set_focus(names[to])

    def _key_whole(self, _k, _page):   # the slice off (the whole design) / the last one back on
        if self.focus is None and self.last_focus is None:
            return False
        self.set_focus(None if self.focus is not None else self.last_focus)

    def _key_lint(self, _k, _page):
        self.show_lint = not self.show_lint

    def _key_keys(self, _k, _page):
        self.show_keys = not self.show_keys

    def _key_reload(self, _k, _page):
        self.reload(force=True)

    def _key_pan(self, k, _page):
        self.pan(*PAN_KEYS[k])

    def _key_page(self, k, page):
        dx, dy = PAN_KEYS[k]
        self.pan(dx, dy * page)

    def _key_home(self, _k, _page):
        self.home()

    def _key_centre(self, _k, _page):
        self._place = "centre"
        self._moved = True

    def _key_quit(self, _k, _page):    # the loop quits (tui); here nothing changes
        return False

    def pan(self, dx: int, dy: int) -> None:
        """The reader moves the origin by (dx, dy) cells: the view is theirs
        now, kept (as a fraction of the drawing) through a resize."""
        self.sx, self.sy = self.sx + dx, self.sy + dy
        self._moved = True

    def home(self) -> None:
        """Back to where the drawing opens (frame() places it: home_x, the top
        row, centred across when it fits); a resize re-homes from now on."""
        self._place = "home"
        self._anchor = None
        self._moved = False

    def _rehome(self) -> None:
        """Home, unless the reader has panned (then their place is kept)."""
        if self._anchor is None and not self._moved:
            self.home()

    def _pick_key(self, k: str) -> bool:
        """A key while the slice picker is open: Esc closes it, Enter picks the
        first match, a digit (nothing typed yet) picks that one and 0 the whole
        design, backspace takes a character back, any other character narrows
        the list."""
        if k == "esc":
            self.picking = None
        elif k == "enter":
            picks = self.picks()
            self.picking = None
            if picks:
                self.set_focus(picks[0].name)
        elif k == "backspace":
            self.picking = self.picking[:-1]
        elif k == "0" and not self.picking:
            self.picking = None
            self.set_focus(None)
        elif k.isdigit() and not self.picking:
            picks = self.picks()
            if int(k) <= len(picks):
                self.picking = None
                self.set_focus(picks[int(k) - 1].name)
        elif len(k) == 1:
            self.picking += k
        else:
            return False
        return True

    def picker_rows(self, cols: int) -> list:
        """The picker's footer rows: what is typed, then the matching
        candidates numbered 1–9 (kind, name, line, size)."""
        mid, dim = (kit.GREY["mid"], None, False), (kit.GREY["dim"], None, False)
        rows = [[("slice ", kit.KEY_STYLE), (f"/{self.picking}▏", (kit.GREY["light"], None, True)),
                 (f"   {hotkeys.picker_hint()}", dim)]]
        for n, c in enumerate(self.picks(), 1):
            alias = f" = {', '.join(c.aliases)}" if c.aliases else ""
            where = f" in {' › '.join(c.path)}" if c.path else ""
            rows.append([(f" {n} ", kit.KEY_STYLE),
                         (f"{c.kind:<8}{c.name}{alias}{where}", mid),
                         (f"  :{c.line} · {c.size}", dim)])
        if len(rows) == 1:
            rows.append([("  no slice matches", dim)])
        return rows

    def _sim_key(self, action: str, k: str, now: float) -> bool:
        """Apply a sim-mode hotkey (hotkeys mode "sim"); the status bar always
        changes."""
        p = self.player
        changed = False
        if action == "play":
            changed = p.toggle(now)
        elif action == "frame":
            changed = p.step(1 if k == "." else -1)
        elif action == "event":
            changed = p.step_event(1 if k == ">" else -1)
        elif action == "follow":
            self.follow = not self.follow
            self._followed = None
        elif action == "scenario":
            changed = p.choose(1 if k == "]" else -1)
        else:                          # speed
            p.faster(-1 if k == "-" else 1, now)
        if changed:
            self._recompose()
        return True

    def tick(self, now: float) -> bool:
        """Playing: show the run's next frame when it is due by `now`. Returns
        True when the view changed."""
        if not self.sim_on or self.player is None or not self.player.advance(now):
            return False
        self._recompose()
        return True

    def wait(self, now: float) -> float | None:
        """Seconds until tick() has a frame to show (None: nothing is playing)."""
        return self.player.wait(now) if self.sim_on and self.player is not None else None

    def mouse(self, ev: Mouse) -> bool:
        """Apply a mouse report: a left-button drag pans (the drawing follows the
        pointer), the wheel scrolls. Returns True when the view changed."""
        if ev.code & 64:
            self.pan(*wheel_step(ev.code))
            return True
        if ev.release:
            self._drag = None
            return False
        if ev.code & 3 != 0:           # middle / right button: not ours
            return False
        if not ev.code & 32:           # press: anchor the drag
            self._drag = (ev.x, ev.y, self.sx, self.sy)
            return False
        if self._drag is None:
            return False
        x0, y0, sx0, sy0 = self._drag
        self.pan(sx0 - (ev.x - x0) - self.sx, sy0 - (ev.y - y0) - self.sy)
        return True

    # -- frame ---------------------------------------------------------------

    def _footer_rows(self, cols: int, rows: int):
        """Everything under the drawing, within the chrome budget (the status
        bar and these at most max(3, rows // 3) rows, so the drawing keeps at
        least two thirds of the pane): the kind-legend rule and the hint row
        (`? keys · l lint: OK`) always; then, as room allows and in this
        order of claim, the parse error, the simulator's error, a focus that no
        longer matches, the slice picker, in sim mode the run's path and story
        (sim_story_rows, last), the first lint error (collapsed) or the lint
        panel (l), the checks panel (c) or why the checker failed, and the full
        keys and the view's legend (?)."""
        room = max(FOOTER_ROWS, max(3, rows // 3) - 1)
        failed = (kit.SEVERITY_COLOR["error"], None, True)
        claims = []                    # (place in the footer, rows), in order of claim
        for err, colour in ((self.error, failed),
                            (self.sim_on and self.sim_error, failed),
                            (self.focus_error, (kit.SEVERITY_COLOR["warn"], None, True))):
            if err:
                claims.append((2, lambda n, err=err, colour=colour:
                               [[(ln, colour)] for ln in info_lines(err, cols)][:n]))
        if self.picking is not None:
            claims.append((3, lambda n: self.picker_rows(cols)[:n]))
        if self.sim_on and self.player is not None:
            claims.append((7, lambda n: sim_story_rows(self.player, cols, n)))
        claims.append((4, lambda n: self._lint_rows(cols, n)))
        if self.show_checks and self.check_error:
            claims.append((5, lambda n: [[(ln, failed)] for ln in
                                         info_lines(self.check_error, cols)][:n]))
        elif self.show_checks and self.checks is not None:
            claims.append((5, lambda n: self.checks.panel(cols, min(n, CHECK_ROWS),
                                                          sl=self.slice) if n else []))
        if self.show_keys:
            claims.append((1, lambda n: self._keys_rows(cols, n)))
        placed = [(0, [self._legend_rule(cols)]), (0, [self._hint_row()])]
        left = room - FOOTER_ROWS
        for at, rows_of in claims:
            got = rows_of(left) if left > 0 else []
            left -= len(got)
            placed.append((at, got))
        placed.sort(key=lambda p: p[0])
        return [kit.clip(r, 0, cols) for _at, got in placed for r in got]

    def _hint_row(self):
        """The footer's one row of keys by default: `? keys` (bright while the
        full keys are shown) and `l lint:` the lint count (OK, or `2E 3W`; with
        --no-lint, left out)."""
        mid, light = (kit.GREY["mid"], None, False), (kit.GREY["light"], None, True)
        row = [("?", kit.KEY_STYLE), (" keys", light if self.show_keys else mid)]
        if self.do_lint or self.show_lint:
            n_err = sum(1 for d in self.diags if d.severity == "error")
            n_warn = sum(1 for d in self.diags if d.severity == "warn")
            count = (f"{n_err}E {n_warn}W" if n_err or n_warn
                     else f"{len(self.diags)} info" if self.diags else "OK")
            colour = (kit.SEVERITY_COLOR["error"] if n_err else kit.SEVERITY_COLOR["warn"]
                      if n_warn else kit.GREY["mid"] if self.diags else kit.OK_COLOR)
            row += [(" · ", mid), ("l", kit.KEY_STYLE), (" lint: ", mid),
                    (count, (colour, None, bool(n_err)))]
        return row

    def _keys_rows(self, cols: int, most: int) -> list:
        """The `?` rows in at most `most`: the keys (and the sim keys), then the
        view's legend (legend_rows), each wrapped to `cols`; when they don't
        all fit, the last says `… N more` and where to see them (keys that
        don't all fit: as many as do, the last row ending `…`). Keys that
        don't fit with their settings (`n notes:off`, a slice's name) are
        written without them (keys_legend brief), so a slice costs no key."""
        if most <= 0:
            return []
        legend = legend_rows(self.view_graph, self.view, depth=self.drawn_depth,
                             payloads=self.payloads, events=self.events_mode,
                             triggers=self.show_triggers, access=self.show_access,
                             mods=self.show_mods, drawn=self._shown(), sim=self.sim_on,
                             checks=self.show_checks,
                             calls=self._call_marks() if self.view == "tree" else None)
        def wrapped(rows):
            return [ln for r in rows for ln in wrap_legend(r, cols)]

        keys = wrapped([keys_legend(self)] + ([sim_keys_legend(self.player, self.follow)]
                                              if self.sim_on else []))
        if len(keys) >= most:          # the keys before their settings: every key that works
            keys = wrapped([keys_legend(self, brief=True)]
                           + ([sim_keys_legend()] if self.sim_on else []))
        if len(keys) >= most:          # no room for the legend: keys, not a note of it
            last = keys[most - 1]
            if len(keys) > most:       # `…`: there are more keys (a taller or wider pane)
                if kit.row_len(last) + 1 > cols and len(last) > 2:
                    last = last[:-2]
                last = last + [("…", (kit.GREY["mid"], None, False))]
            return keys[:most - 1] + [last]
        rows = keys + wrapped(legend)
        if len(rows) <= most:
            return rows
        more = f"… {len(rows) - most + 1} more (a taller pane; the legend: sigil view --once)"
        return rows[:most - 1] + [[(more, (kit.GREY["mid"], None, False))]]

    def _lint_rows(self, cols: int, most: int) -> list:
        """Lint in at most `most` rows: collapsed (the count is the hint
        row's), the first error alone; open (l), `lint: OK` or a row per
        diagnostic (a slice's first), `… N more` when they don't all fit."""
        if most <= 0 or not (self.show_lint or self.do_lint):
            return []

        def said(d):
            lines = info_lines(visible(f"{d.severity}:{d.line} {d.rule}: {d.message}"), cols)
            colour = kit.SEVERITY_COLOR.get(d.severity, kit.GREY["mid"])
            head = len(f"{d.severity}:{d.line}")
            return ([[(lines[0][:head], (colour, None, True)), (lines[0][head:], None)]]
                    + [[(ln, None)] for ln in lines[1:]])

        if not self.show_lint:
            first = next((d for d in self.diags if d.severity == "error"), None)
            return said(first)[:1] if first is not None else []
        if not self.diags:
            return [[("lint: OK", (kit.OK_COLOR, None, False))]]
        diags, outside = self.diags, []
        if self.slice is not None:
            diags, outside = split_diags(self.diags, self.slice)
        rows, shown = [], 0
        more = (kit.GREY["mid"], None, False)
        tail = 1 if outside else 0             # the `… outside the slice` row
        for d in diags:
            lines = said(d)
            rest = shown + 1 < len(diags)      # a `… N more` row must fit after these
            if len(rows) + len(lines) > most - tail - rest:
                break
            rows += lines
            shown += 1
        if shown < len(diags):
            rows.append([(f"… {len(diags) - shown} more (sigil view --once)", more)])
        if outside:
            rows.append([(f"… {len(outside)} outside the slice", more)])
        return rows[:most]

    def _call_marks(self) -> frozenset:
        """drawn_call_marks of the drawing, worked out once per graph, depth and
        payloads (not once per frame of a run)."""
        vg = self.view_graph
        if (self._calls is None or self._calls[0] is not vg
                or self._calls[1:3] != (self.drawn_depth, self.payloads)):
            self._calls = (vg, self.drawn_depth, self.payloads,
                           drawn_call_marks(vg, self.drawn_depth, self.payloads))
        return self._calls[3]

    def _legend_rule(self, cols: int):
        """The rule above the lint panel, carrying the node-type colour legend."""
        rule = (kit.GREY["dim"], None, False)
        row = [("── ", rule)]
        for kind, spec in kit.KINDS.items():
            word = spec.get("legend", kind)
            row += [("■ ", (spec["color"], None, False)), (f"{word} ", (kit.GREY["mid"], None, False))]
        row.append(("─" * max(cols - kit.row_len(row), 0), rule))
        return row

    def _bar(self, cols: int):
        """The status bar: file, #!mode, view · fit / pan, title, counts, depth, time,
        lint counts."""
        d = "all" if self.drawn_depth >= kit.ALL_DEPTH else str(self.drawn_depth)
        g = self.graph
        summary = f"{len(g.nodes)} nodes · {len(g.edges)} edges" if g is not None else "no graph"
        if g is not None and self.slice is not None:
            s = self.slice
            summary = f"slice {s.name} · {len(s.members)}/{s.nodes_total} nodes"
        n_err = sum(1 for x in self.diags if x.severity == "error")
        n_warn = sum(1 for x in self.diags if x.severity == "warn")
        left = [(f" {self.path.name} ", kit.BAR_NAME_STYLE)]
        if self.mode:
            left.append((f"{self.mode} ", kit.MODE_STYLE))
        left.append((f"· {self.view} · {self.placing} ·", kit.BAR_STYLE))   # before the title
        drawn = self._drawn_mode()
        if drawn:
            left.append((f" {drawn} ·", kit.BAR_STYLE))
        if self.sim_on and self.player is not None:   # before the title: never clipped off
            out = ""
            if self.slice is not None and self.view != "run":
                try:
                    out = " · outside the slice" if self.player.outside(self.sim_trace()) else ""
                except Exception:      # a nicety: never break the bar
                    out = ""
            left.append((f" {self.player.status()}{out} ·", kit.BAR_NAME_STYLE))
        if self.title:
            left.append((f" {self.title} ·", kit.BAR_NAME_STYLE))
        left.append((f" {summary} · depth {d} · {self.updated} ", kit.BAR_STYLE))
        if n_err or n_warn:
            left.append((f"{n_err}E {n_warn}W ", (kit.SEVERITY_COLOR["error" if n_err else "warn"],
                                                  kit.BAR_STYLE[1], True)))
        return kit.clip(left + [(" " * max(cols - kit.row_len(left), 0), kit.BAR_STYLE)], 0, cols)

    def _shown(self):
        """The rows of the drawing the last frame showed (fitted or natural;
        [] before any)."""
        if self.placing == "wrap" and self._fit is not None:
            return self._fit[1]
        if self._natural is not None:
            return self._natural[1]
        return []

    def _drawn_mode(self) -> str:
        """The status bar's word for key b: the graph's `boxes compact`, the
        tree's `wires bundle` — `auto→compact` / `auto→full` (`auto→bundle`
        / `auto→all`) for auto's pick; "" in the other views."""
        if self.graph is None or self.view not in ("graph", "tree"):
            return ""
        if self.view == "graph":
            mode, drawn = self.boxes, ("compact" if vgraph.compact_drawn(self._shown())
                                       else "full")
            return f"boxes {mode if mode != 'auto' else 'auto→' + drawn}"
        mode, drawn = self.wires, vtree.wires_drawn(self._shown())
        return f"wires {mode if mode != 'auto' else 'auto→' + drawn}"

    def _focus(self, cols: int, vh: int):
        """Following a run (sim mode, w on): when the shown frame (or the view,
        size or placing) changed since the last follow, the frame's focus box
        (sim_focus) as a Rect, for the Viewport to follow (the least pan that
        brings it in view); else None: between frames the origin is the reader's
        to pan."""
        if not (self.sim_on and self.follow and self.player is not None):
            return None
        key = (self.player.index, self.player.at, self.view, self.placing, cols, vh,
               self.drawn_depth, self.unroll, self.slice)
        if key == self._followed:
            return None
        self._followed = key
        try:
            run = self.view == "run"
            box = sim_focus(self.graph if run else self.view_graph, self.view,
                            depth=self.drawn_depth, keep=self._keep() if run else None,
                            payloads=self.payloads,
                            notes=self.notes, triggers=self.show_triggers, spaced=self.spaced,
                            width=cols if self.placing == "wrap" else None,
                            access=self.show_access,
                            mods=self.show_mods, events=self.events_mode,
                            trace=self.sim_trace(), tick=self.player.at,
                            limits=self.limits, unroll=self.unroll, run_notes=self.run_notes,
                            memo=self.memo, boxes=self.boxes, wires=self.wires,
                            rows=self._pane_rows())
        except Exception:              # following is a nicety: never break the frame
            return None
        return None if box is None else Rect(*box)

    def frame(self, cols: int, rows: int):
        """Exactly `rows` rows of styled runs for a cols×rows terminal: the status bar,
        the drawing, the footer (_footer_rows, within the chrome budget), laid
        out as the layout says. Wrap: the drawing rearranged to fit `cols`
        (see fitted()), centred across, from the top, scrolled down when it
        is taller. Pan: the drawing as composed, panned freely (see
        pan_bounds), opening on its entry (home_x). A drawing narrower than
        the window is centred across it (lead_in) either way. A new size or
        placing re-homes the drawing unless the reader has panned it, whose
        place is then kept as a fraction of the drawing. Resolves a pending
        home / centre and clamps the origin."""
        footer = self._footer_rows(cols, rows)
        vh = self._vh = self._pane = max(rows - 1 - len(footer), 1)
        fit = self.layout == "wrap" or self.graph is None
        self.placing = "wrap" if fit else "pan"
        body, W = self.fitted(cols) if fit else self.natural()
        H = len(body)
        if self.graph is None and not self.error:
            body = [[("waiting for " + str(self.path), (kit.GREY["mid"], None, False))]]
            W, H = kit.row_len(body[0]), 1
        extent = (cols, vh, self.placing)
        if (self._extent is not None and extent != self._extent and self._place is None
                and not self._moved):  # (a pan since the last frame is the reader's place)
            if self._anchor is None:
                self._place = "home"
            else:                      # the reader's place, as a fraction of the drawing
                self.sx, self.sy = round(self._anchor[0] * W), round(self._anchor[1] * H)
        self._extent = extent
        lead = lead_in(W, cols)
        vp = placed(Viewport(W, H, cols - 2 * lead, vh, self.sx, self.sy, free=not fit),
                    self._place, home_x(body, cols, vh))
        self._place = None
        box = self._focus(cols, vh) if self.graph is not None else None
        if box is not None:            # hold 0: a new frame's focus is always followed
            vp = vp.follow(box, 0, hold=0, margin=FOLLOW_MARGIN)
        self.sx, self.sy = vp.x, vp.y
        if self._moved:                # where the reader panned to, kept through a resize
            self._anchor = (self.sx / max(W, 1), self.sy / max(H, 1))
            self._moved = False
        return ([self._bar(cols)] + viewport(body, self.sx - lead, self.sy, cols, vh)
                + footer)[:rows]


def sim_story_rows(player: SimPlayer, cols: int, most: int | None = None) -> list:
    """The rows under the footer in sim mode: `path` and the hops of the shown
    episode so far, by branch (path_rows: PATH_ROWS rows, the hop now bold), the
    SIM_LOG_ROWS beats before the current one (dim), then the current one after
    `›` (bright) — the narration line. Mono reads them all; colour only ranks
    them. `most`: the rows there is room for (None: all) — the earlier beats
    give way first, then the path; the narration line goes last."""
    if most is not None and most <= 0:
        return []
    most = PATH_ROWS + SIM_LOG_ROWS + 1 if most is None else most
    dim = (kit.GREY["dim"], None, False)
    log = max(min(SIM_LOG_ROWS, most - 1 - PATH_ROWS), 0)
    rows = path_rows(player.path_branches(), cols, hold=True)[:most - 1 - log]
    told = player.told()
    earlier = told[-log - 1:-1] if log else []
    rows += [[("  ", None)] for _k in range(log - len(earlier))]   # rows hold still
    rows += [[("  ", None), (beat_line(b), dim)] for b in earlier]
    now = beat_line(told[-1]) if told else ""
    rows.append([("› ", (kit.GREY["light"], None, True)), (now, (kit.GREY["light"], None, True))])
    return rows


def follow_origin(origin: int, lo: int, size: int, view: int,
                  margin: int = FOLLOW_MARGIN) -> int:
    """One axis of the Viewport's follow, unbounded: the origin moved the least
    that shows cells lo … lo + size - 1 of the drawing with up to `margin` cells
    to spare (fewer when the span and its margins don't fit); a span wider than
    the view: unchanged while the view lies inside it, else its start."""
    shift = view + margin + max(0, -origin, -lo)        # every candidate >= 0 once shifted
    content = shift + max(origin + view, lo + size) + view   # so no bound is reached
    vp = Viewport(content, 0, view, 0, x=origin + shift, free=True)
    return vp.follow(Rect(lo + shift, 0, size, 0), 0, hold=0, margin=margin).x - shift


def viewport(body, ox: int, oy: int, cols: int, vh: int):
    """`vh` rows of `body` seen through a cols-wide window whose top-left is drawing
    cell (ox, oy); a negative origin leaves blank lead-in. A title rule
    (kit.RuleRow) panned past its start is drawn from the window's left edge,
    so its title stays readable (its rule still ends where the drawing does)."""
    pad = max(-ox, 0)
    out = []
    for y in range(oy, oy + vh):
        row = body[y] if 0 <= y < len(body) else []
        if isinstance(row, kit.RuleRow) and ox > 0:     # its title at the left edge
            seen = kit.row_len(row) - ox
            title, (text, style) = row[:-1], row[-1]
            row = kit.clip(title + [(text[:1] + "─" * max(seen - kit.row_len(title), 0),
                                     style)], 0, min(seen, cols))
        else:
            row = kit.clip(row, max(ox, 0), cols - pad)
        out.append(([(" " * pad, None)] if pad and row else []) + row)
    return out


class Mouse(NamedTuple):
    """A mouse report as ViewState.mouse reads it, in SGR (1006) terms: `code`
    the button code (0 left, 1 middle, 2 right, 3 none; +4 shift, +8 meta,
    +16 ctrl, +32 motion, 64-67 wheel up / down / left / right), `x` / `y` the
    1-based cell, `release` a button let go. Made from cure's Input Mouse by
    mouse_report."""
    code: int
    x: int
    y: int
    release: bool


_BUTTON_CODE = {"left": 0, "middle": 1, "right": 2, None: 3,
                "wheel_up": 64, "wheel_down": 65, "wheel_left": 66, "wheel_right": 67}
_MOD_CODE = {"shift": 4, "alt": 8, "meta": 8, "ctrl": 16}
_KEY_NAME = {"up": "up", "down": "down", "left": "left", "right": "right",
             "page_up": "pgup", "page_down": "pgdn", "home": "home", "space": " ",
             "enter": "enter", "escape": "esc", "backspace": "backspace"}   # the last: / picker


def mouse_report(ev) -> Mouse:
    """cure's Input Mouse (0-based cell, button name, kind) as a Mouse."""
    code = _BUTTON_CODE[ev.button] + sum({_MOD_CODE.get(m, 0) for m in ev.mods})
    return Mouse(code + (32 if ev.kind == "move" else 0), ev.x + 1, ev.y + 1,
                 ev.kind == "release")


def key_names(events):
    """Yield what ViewState reads from cure's Input events: a key name ("up",
    "pgdn", " ", …; "quit" for q), a character, or a Mouse report. A named key
    held with a modifier, a control key (tab, Ctrl+…) and anything that is no
    key or mouse report give nothing (enter, Esc and backspace are named: the
    slice picker reads them); Alt+a character is the
    character (as an Esc before it always read). sigil asks for no bracketed
    paste, so a paste a terminal sends anyway is read as the keys it holds."""
    from cure.interact.input import Key, Mouse as CureMouse, Paste, decode
    for ev in events:
        if isinstance(ev, CureMouse):
            yield mouse_report(ev)
        elif isinstance(ev, Paste):
            yield from key_names(decode(ev.text.encode("utf-8", "replace")))
        elif not isinstance(ev, Key) or ev.event == "release":
            continue
        elif ev.name in _KEY_NAME:
            if not ev.mods:
                yield _KEY_NAME[ev.name]
        elif len(ev.name) == 1 and not ev.mods - {"shift", "alt"}:
            ch = ev.text or (ev.name.upper() if "shift" in ev.mods else ev.name)
            yield "quit" if ch == "q" else ch


def parse_keys(data: str):
    """Yield the keys in `data` (key_names of cure's decoding of it, as the end
    of the input: a cut-off sequence is read as far as it goes)."""
    from cure.interact.input import decode
    yield from key_names(decode(data.encode("utf-8", "replace")))


_CSI_OPEN = re.compile(r"\x1b(\[[0-?]*[ -/]*)?\Z")      # an escape sequence cut off at the end


def split_input(data: str) -> tuple[str, str]:
    """(complete, rest): `data` with an escape sequence cut off at its end moved
    to `rest`, for a caller reading text in pieces (the live view's decoder
    holds a cut sequence itself, until the rest comes or its Esc timeout)."""
    m = _CSI_OPEN.search(data)
    return (data[:m.start()], data[m.start():]) if m else (data, "")


@lru_cache(maxsize=4096)
def _cure_style(style) -> Style | None:
    """A sigil style (fg, bg, bold), its colours "#rrggbb", as cure's Style."""
    fg, bg, bold = style
    if not (fg or bg or bold):
        return None
    return Style(fg=resolve(str(fg)) if fg else None, bg=resolve(str(bg)) if bg else None,
                 bold=bool(bold))


def screen_grid(rows, cols: int, height: int):
    """The frame's rows of runs as a cols × height cure Grid for the Term's
    Display (which writes only what changed since the last frame): each run's
    text with its control characters escaped (lex.visible), as kit.ansi prints
    it; the rest of the screen blank."""
    lines = [[(visible(t, controls_only=True), _cure_style(st) if st else None)
              for t, st in row if t] for row in rows]
    return grid_cells(lines, cols, height)


def live_modes():
    """The terminal modes of the live view (cure's Term Modes): cbreak (Ctrl-C
    and Ctrl-Z stay signals), the alternate screen, button-drag mouse reports
    in SGR, no bracketed paste, no kitty keys, no probe (the environment says
    what the terminal can do)."""
    from cure.edge.term import Modes
    return Modes(input="cbreak", screen="alt", mouse="drag", paste=False, kitty=0,
                 probe=False)


_LEAVE = {"terminate": signal.SIGTERM, "hangup": signal.SIGHUP}


def tui(state: ViewState, term=None) -> None:
    """The live view: `state` drawn on the terminal (`term`: a cure Term; None:
    stdin / stdout, signals on) until q, Ctrl-C or the terminal goes. The colours are
    what the environment says the terminal shows (cure's caps: 24-bit, else the
    nearest of 256 or 16; none under NO_COLOR, as no-color.org asks). Each turn
    stats the file (every POLL_S), plays the run's due frame, repaints when
    anything changed (the Display writes only the change; a resize or a resume
    from Ctrl-Z repaints in full), then waits for input up to the next frame
    due, the decoder's Esc timeout or TICK_S. SIGTERM / SIGHUP leave with
    128 + the signal, the terminal restored (the Term's close)."""
    from cure.closed import Closed
    from cure.edge.term import Term
    from cure.interact.input import Decoder

    if term is None:
        term = Term(sys.stdin.fileno(), sys.stdout.fileno(), signals=True)
    decoder = Decoder()
    with term:
        term.open(live_modes())
        try:
            state.reload(force=True)
            dirty, last_poll, shown = True, 0.0, None
            while True:
                now = time.monotonic()
                if now - last_poll >= POLL_S:
                    last_poll = now
                    dirty |= state.reload()
                dirty |= state.tick(now)
                if dirty or term.size != shown:
                    cols, rows = shown = term.size
                    if isinstance(term.show(screen_grid(state.frame(cols, rows), cols, rows)),
                                  Closed):
                        return
                    dirty = False
                now = time.monotonic()
                waits = [TICK_S, state.wait(now),
                         None if decoder.deadline is None else decoder.deadline - now]
                data = term.read(timeout=max(min(w for w in waits if w is not None), 0.0))
                if isinstance(data, Closed):
                    if data.reason in _LEAVE:
                        raise SystemExit(128 + _LEAVE[data.reason])
                    return
                dirty |= bool(term.events)         # a resize or resume: a full repaint
                for k in key_names(decoder.feed(data, time.monotonic())):
                    if k == "quit" and state.picking is not None:
                        k = "q"                    # typed into the slice picker
                    elif k == "quit":
                        return
                    dirty |= (state.mouse(k) if isinstance(k, Mouse)
                              else state.key(k, now=time.monotonic()))
        except KeyboardInterrupt:
            pass


# ---------------------------------------------------------------------------
# Run — what `sigil view` does once sigil.cli has read its flags
# ---------------------------------------------------------------------------

class Output(NamedTuple):
    """Where a view's drawing goes, as the command found it."""
    once: bool                  # print once and exit (--once, or no terminal)
    colour: bool                # colour the --once drawing
    width: int                  # the --once drawing's columns


class FocusError(ValueError):
    """--focus names no slice: the message (sigil.model.slice.error_text)."""


def check_focus(path: Path, focus: str, dialect=None) -> None:
    """Raise FocusError when `focus` names no slice of the document (a
    document that does not parse is left to the drawing to report)."""
    kit.use_dialect(dialect)
    try:
        g = kit._call(parse.parse_document, read_source(path), dialect)
    except Exception:
        return
    try:
        slicer.resolve(g, focus)
    except slicer.SliceError as exc:
        raise FocusError("focus: " + slicer.error_text(exc)) from None


def slices_text(cands: list) -> list[str]:
    """--slices: one candidate a row — kind, name, `:line-end` (the lines to
    read to edit it), size, the share of those lines that is prose, `= alias`,
    `in [Owner]` for a nested unit."""
    if not cands:
        return ["no slices: the document has no sections, units or trees"]
    w = max(len(c.name) for c in cands)
    lines = [f":{c.line}-{c.end}" for c in cands]
    span = max(len(x) for x in lines)
    out = []
    for c, at in zip(cands, lines):
        alias = f"  = {', '.join(c.aliases)}" if c.aliases else ""
        where = f"  in {' › '.join(c.path)}" if c.path else ""
        share = round(100 * c.comments / (c.end - c.line + 1)) if c.end >= c.line else 0
        out.append(f"{c.kind:<8} {visible(c.name):<{w}}  {at:<{span}} {c.size:>4} nodes "
                   f"{share:>3}% prose{alias}{where}".rstrip())
    return out


def slices_reading(path: Path, dialect=None, as_json: bool = False) -> int:
    """`sigil view FILE --slices [--json]`: what --focus can name. Exit 0."""
    kit.use_dialect(dialect)
    g = kit._call(parse.parse_document, read_source(path), dialect)
    cands = slicer.candidates(g)
    if as_json:
        print(json.dumps([{"kind": c.kind, "name": c.name, "line": c.line, "end": c.end,
                           "size": c.size, "comments": c.comments,
                           "aliases": list(c.aliases), "inside": list(c.path)}
                          for c in cands], indent=2, ensure_ascii=False))
    else:
        print("\n".join(slices_text(cands)))
    return 0


def keeper(path: Path):
    """The live view's `remember`: saves the settings a key changed into the
    viewer settings file at `path` (prefs.write); a save that fails leaves the
    view as it is, unsaved."""
    def remember(changes: dict) -> None:
        try:
            prefs.write(path, changes)
        except OSError:
            pass
    return remember


def run(args, dialect, limits, output: Output) -> int:
    """Draw `args.file` (the parsed `sigil view` flags): the --sim list/all table,
    one run's JSON, a --once drawing, or the live view. Its exit status; raises
    UnknownScenario for an unknown --sim name (outside the live view, which
    shows it and plays `happy`)."""
    a = args
    view = next((v for v in VIEWS if getattr(a, v)), DEFAULT_VIEW)   # --graph/--tree/…
    compact = getattr(a, "compact", False)
    boxes = getattr(a, "boxes", None) or ("compact" if compact else "auto")
    wires = getattr(a, "wires", None) or "auto"
    if compact and view in ("flow", "run"):
        print(f"sigil view: --compact has no effect in the {view} view (already compact)",
              file=sys.stderr)
    if getattr(a, "structure", False):    # never drawn: the same live or --once
        return structure_reading(a.file, dialect, a.json)
    if getattr(a, "slices", False):       # never drawn: the same live or --once
        return slices_reading(a.file, dialect, a.json)
    focus = ",".join(getattr(a, "focus", None) or ()) or None
    if focus:                             # checked before anything is drawn
        check_focus(a.file, focus, dialect)
    if a.sim in SIM_BATCH:                 # never drawn: the same live or --once
        return sim_batch(a.file, a.sim, dialect, a.json, limits)
    if a.json:                             # one run, no drawing: the same live or --once
        if a.run:
            return run_json(a.file, a.sim, dialect, limits, a.unroll, a.depth)
        return sim_json(a.file, a.sim, dialect, limits, a.depth)
    if output.once:
        return once(a.file, a.depth, a.payloads, not a.no_lint, dialect, output.colour,
                    a.tree, not a.no_triggers, not a.compact, a.notes or "off", output.width,
                    a.access, a.mods, a.events, a.sim, a.checks, limits, view, a.unroll,
                    a.layout, a.frame, focus=focus, boxes=boxes, wires=wires,
                    legend=not getattr(a, "no_legend", False))
    path = prefs.settings_path(os.environ)
    state = ViewState(a.file, do_lint=not a.no_lint, dialect=dialect, sim=a.sim,
                      limits=limits, focus=focus, remember=keeper(path))
    state.apply_settings(prefs.resolve(VIEW_SETTINGS, explicit_settings(a),
                                       prefs.read(path, VIEW_SETTINGS)))
    if a.frame is not None or a.play:
        state.sim_start = (a.frame, a.play)
    tui(state)
    return 0
