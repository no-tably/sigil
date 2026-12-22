"""
views/graph.py — the graph view of sigil view: a Sigil document drawn as boxes and
edges.

Not a command: the app loads it. The layered layout (cycle breaking,
longest-path layering, barycenter ordering, block-merged x placement, one track
per fan-out) and its drawing, chips on edges, control-block frames, `:=`
expansions and `--- section ---`s as stacked sections, triggers, notes and the
graph legend, full or compact (one-row) boxes (BOXES), and a simulation run drawn over it all at one frame (sim_look;
compose's `trace` / `tick`; sim_focus says where that frame's action is drawn).
compose() returns the rows the app prints. What is wired to what,
in which colour, and where an event is drawn comes from the Scene (model.scene);
this module only lays it out. Drawing primitives and styles come from
sigil.present.kit (read as kit.NAME, so a theme change reaches them).
"""

from __future__ import annotations

import bisect
import itertools
import re
from collections import Counter
from dataclasses import dataclass, field, replace
from typing import NamedTuple, Optional

from sigil.core import parse
from sigil.present import kit
from sigil.model import scene


# ---------------------------------------------------------------------------
# Layout — layered, top-down: _prepare → _layer → _order → _place_x → _ports →
# _route → _paint, each phase filling in more of a _Layout.
# ---------------------------------------------------------------------------

BOX_H = 3              # a full box's rows (border, label, border)
COMPACT_H = 1          # a compact box's: its label row only
NODE_GAP = 3
ISOLATED_WRAP = 100   # wrap width for the unconnected-node grid
ORDER_SWEEPS = 6      # barycenter ordering: down + up sweeps
PLACE_SWEEPS = 8      # x placement: alternating down / up sweeps


@dataclass
class _V:
    id: str
    w: int
    dummy: bool = False
    layer: int = 0
    x: int = 0
    ins: list = field(default_factory=list)
    outs: list = field(default_factory=list)
    pw: int = 0                                     # a join bar: its width (its ports' span)
    reach: int = 0                                  # the columns it takes in its row (w, or
                                                    # wider for its self-call stubs)


@dataclass
class _Layout:
    """A graph part-way through layout."""
    g: object
    labels: dict                                    # node id → box label
    edges: list                                     # distinct, non-self edges
    ids: list                                       # linked node ids, document order
    isolated: list                                  # unconnected node ids
    V: dict = field(default_factory=dict)           # vertex id → _V (dummies too)
    chains: list = field(default_factory=list)      # (edge, reversed, [vertex ids top → bottom])
    layers: list = field(default_factory=list)      # per layer: vertex ids, left → right
    out_port: dict = field(default_factory=dict)    # u → {w: x where u → w leaves u}
    in_port: dict = field(default_factory=dict)     # w → {u: x where u → w enters w}
    tracks: list = field(default_factory=list)      # per gap: ({(u, w): track}, n tracks)
    top: list = field(default_factory=list)         # per layer: its y
    tags: dict = field(default_factory=dict)        # node id / (src, dst, kind) → tag runs
    styles: dict = field(default_factory=dict)      # (src, dst, kind) → its wire's style
    # Parallel edges between one pair (`?>` beside `->`): (chain, segment) → its
    # rank k >= 1 among them, and the channel track it jogs on (its own).
    dup: dict = field(default_factory=dict)
    dup_track: dict = field(default_factory=dict)
    stubs: dict = field(default_factory=dict)       # node id → [_Stub] hanging under its box
    drops: list = field(default_factory=list)       # per layer: rows its stubs take under it
    sim: Optional["SimLook"] = None                 # a simulation frame drawn over it
    marked: set = field(default_factory=set)        # node ids whose box ends in a self mark
    borders: dict = field(default_factory=dict)     # node id → its border's style (checks)
    wrap: Optional[int] = None                      # the columns to fit (None: natural)
    compact: bool = False                           # one-row boxes (boxes "compact")

    @property
    def box_h(self) -> int:
        """The rows a box takes: BOX_H, or COMPACT_H for a compact one."""
        return COMPACT_H if self.compact else BOX_H

    @property
    def pad(self) -> int:
        """The columns a box adds around its label: a border and a space each
        side (4), or a space each side when compact (2)."""
        return 2 if self.compact else 4

    def centre(self, vid):
        v = self.V[vid]
        return v.x + (v.pw or v.w) // 2

    def kind(self, vid) -> str:
        return "" if self.V[vid].dummy else self.g.nodes[vid].kind


@dataclass
class _Block:
    """Row nodes merged to sit side by side, centred on their mean wanted x."""
    first: int                                      # the row index of its first node
    width: int
    want: float                                     # Σ (wanted left x − offset in block)
    count: int
    offsets: list                                   # each node's x offset in the block

    def left(self) -> int:
        return round(self.want / self.count)


def _break_cycles(ids, succ):
    """DFS in document order; return the set of back edges (reversed for layering)."""
    state, back = {}, set()
    for root in ids:
        if root in state:
            continue
        stack = [(root, iter(succ[root]))]
        state[root] = 1
        while stack:
            v, it = stack[-1]
            nxt = next(it, None)
            if nxt is None:
                state[v] = 2
                stack.pop()
            elif state.get(nxt) == 1:
                back.add((v, nxt))
            elif nxt not in state:
                state[nxt] = 1
                stack.append((nxt, iter(succ[nxt])))
    return back


def layout(g, expanded: set, collapsed: set, tags: dict | None = None,
           styles: dict | None = None, selfs: dict | None = None,
           sim: Optional["SimLook"] = None, borders: dict | None = None,
           wrap: int | None = None, keep: dict | None = None,
           compact: bool = False) -> kit.Canvas:
    """g drawn as boxes and edges. `tags`: runs after a box's label (node id) or
    beside an edge's head (its wire key); `styles`: each wire key's stroke style
    (_wire_styles), an edge without one drawn in its arrow's style; `selfs`:
    each node's self-calls (_self_calls) — its box mark and the stubs under it
    (a self-edge without an entry — a state's self-transition — is marked
    kit.SELF_LOOP ↶). `sim` (sim_look): a simulation
    frame over the drawing — boxes styled by status, a state machine's states
    led by their ◉ slot, tokens on the edges' cells (styles then come from it
    too, an edge without one muted). `borders` ({node id: style}): a box's
    border drawn in that style whatever its look (the checks overlay). `wrap`:
    the columns to fit — a layer wider than that wraps onto the layers below it
    (_wrap_layers), each row's boxes are kept inside it, and the unconnected
    nodes' grid wraps at it; None: the natural layout. `compact`: one-row
    boxes — the label alone, a space each side, its brackets carrying the
    shape a border would (a state ⟨Paid⟩, a stream ≋, a chip ┆…┆), join bars
    and decisions one row too (_draw_compact).

    `keep` (a kit.Plan slot: {} the first time): this drawing kept from frame
    to frame of a run — laid out once (while its labels keep their widths),
    then only the rows of the boxes, edges and tokens that look different
    are drawn again (kit.Retained); the canvas returned is the kept one."""
    lay = _prepare(g, expanded, collapsed, tags, styles, selfs or {}, sim, compact)
    lay.borders = borders or {}
    lay.wrap = wrap
    shape = _shape(lay) if keep is not None else None
    if keep and keep["shape"] == shape:
        _laid_out_as(lay, keep["lay"])
        _check_size(lay)
        sketch = keep["sketch"]
        return keep["drawn"].repaint(_looks(lay, sketch),
                                     lambda rows: _paint(lay, rows, sketch)[0])
    _layer(lay)
    _order(lay)
    _place_x(lay)
    _ports(lay)
    _route(lay)
    _check_size(lay)
    cv, sketch = _paint(lay)
    if keep is not None:
        keep.update(shape=shape, lay=lay, sketch=sketch,
                    drawn=kit.Retained(cv, _looks(lay, sketch)))
    return cv


def _check_size(lay: "_Layout") -> None:
    """kit.TooLarge before painting a layout over kit.MAX_CELLS: its widest
    row of boxes by the rows its layers and channels take (the wires a painter
    would trace through them grow with that area)."""
    if not lay.layers:
        return
    wide = max((v.x + max(v.w, v.reach) for v in lay.V.values()), default=0)
    last = len(lay.layers) - 1
    kit.check_size(wide + 1, lay.top[last] + lay.box_h + lay.drops[last] + 1)


def _shape(lay: "_Layout") -> tuple:
    """What a layout's places depend on beyond its graph: each label's width,
    the edges, the self-call stubs' widths, the wrap — equal from frame to
    frame of a run (badges are padded to their widest)."""
    return (lay.wrap, lay.compact, tuple((nid, kit.cell_width(lab)) for nid, lab in lay.labels.items()),
            tuple((e.src, e.dst, e.kind) for e in lay.edges),
            tuple((nid, tuple(st.width() for st in sts)) for nid, sts in lay.stubs.items()))


_PLACES = ("V", "chains", "layers", "out_port", "in_port", "tracks", "top", "dup",
           "dup_track", "drops")       # what _layer … _route fill in


def _laid_out_as(lay: "_Layout", done: "_Layout") -> None:
    """lay placed as `done` (a layout of the same shape, _shape) was."""
    for name in _PLACES:
        setattr(lay, name, getattr(done, name))


def _prepare(g, expanded, collapsed, tags, styles, selfs, sim, compact=False) -> _Layout:
    """Box labels (a sim lead, then the label with #N tags, ▾ / ▸ and a
    self-call mark ↺ ↻ ⇱), the distinct edges, the self-call stubs, and the
    nodes no edge touches. `compact`: the labels as one-row boxes draw them
    (_name_text)."""
    labels, marked = {}, set()
    for nid in g.nodes:
        lab = "".join(text for text, _style in sim.lead.get(nid, ())) if sim else ""
        lab += _name_text(g.nodes[nid], compact)
        if tags and nid in tags:
            lab += "".join(text for text, _style in tags[nid])
        if nid in expanded:
            lab += " ▾"
        elif nid in collapsed:
            lab += " ▸"
        labels[nid] = lab

    # Distinct, non-self edges (a self-loop is marked on the node, once, instead).
    seen, edges, stubs = set(), [], {}
    for e in g.edges:
        if e.src == e.dst:
            if e.src not in stubs:
                mark, stubs[e.src] = selfs.get(e.src, _Selfs(kit.SELF_LOOP, []))
                labels[e.src] = labels[e.src] + " " + mark
                marked.add(e.src)
            continue
        key = (e.src, e.dst, e.kind)
        if key not in seen and e.src in g.nodes and e.dst in g.nodes:
            seen.add(key)
            edges.append(e)

    # Unconnected nodes skip layering (they would all pile into one very wide top
    # row) and are drawn as a wrapped grid under the graph.
    linked = {e.src for e in edges} | {e.dst for e in edges}
    return _Layout(g, labels, edges, ids=[i for i in g.nodes if i in linked],
                   isolated=[i for i in g.nodes if i not in linked], tags=tags or {},
                   styles=styles or {}, stubs={nid: st for nid, st in stubs.items() if st},
                   sim=sim, marked=marked, compact=compact)


def _layer(lay: _Layout) -> None:
    """Break cycles, assign longest-path layers, and split long edges with 1-wide
    dummies so every segment spans one layer gap."""
    ids, V = lay.ids, lay.V
    succ = {i: [] for i in ids}
    for e in lay.edges:
        succ[e.src].append(e.dst)
    back = _break_cycles(ids, succ)

    # DAG orientation: each edge as (top, bottom, edge, reversed?)
    dag = []
    for e in lay.edges:
        if (e.src, e.dst) in back:
            dag.append((e.dst, e.src, e, True))
        else:
            dag.append((e.src, e.dst, e, False))

    # Longest-path layering (Kahn order). A join bar is as wide as its ports need,
    # its label beside it.
    deg_in, deg_out = {i: 0 for i in ids}, {i: 0 for i in ids}
    for e in lay.edges:
        deg_out[e.src] += 1
        deg_in[e.dst] += 1
    for i in ids:
        if lay.g.nodes[i].kind == kit.JOIN:
            w, pw = _join_size(lay.labels[i], max(deg_in[i], deg_out[i]))
            V[i] = _V(i, w, pw=pw)
        else:
            w = kit.cell_width(lay.labels[i]) + lay.pad
            V[i] = _V(i, w, reach=_reach(w, lay.stubs.get(i, ())))
    indeg = {i: 0 for i in ids}
    down = {i: [] for i in ids}
    for a, b, _, _ in dag:
        down[a].append(b)
        indeg[b] += 1
    queue = [i for i in ids if indeg[i] == 0]
    while queue:
        v = queue.pop(0)
        for b in down[v]:
            V[b].layer = max(V[b].layer, V[v].layer + 1)
            indeg[b] -= 1
            if indeg[b] == 0:
                queue.append(b)
    if lay.wrap is not None:
        _wrap_layers(lay, ids, dag)

    # A long edge passes the layers between its ends as 1-wide dummies. When
    # wrapping, the edges of one trunk (_trunk: a fan-out's) share them, so a
    # wrapped fan-out passes its rows as one line, not a line per child.
    n_dummy, shared, linked = 0, {}, set()          # (trunk, layer) → its dummy
    merged = Counter()                              # top node → its edges into a trunk after the first
    for a, b, e, rev in dag:
        chain = [a]
        trunk = _trunk(a, e, rev) if lay.wrap is not None else None
        for layer in range(V[a].layer + 1, V[b].layer):
            did = shared.get((trunk, layer)) if trunk else None
            if did is None:
                n_dummy += 1
                did = f"\0d{n_dummy}"
                V[did] = _V(did, 1, dummy=True, layer=layer)
                if trunk:
                    shared[(trunk, layer)] = did
            chain.append(did)
        chain.append(b)
        for u, w in zip(chain, chain[1:]):
            if (u, w) in linked:                    # a trunk's shared segment links once
                if u == a:
                    merged[a] += 1
                continue
            if trunk:
                linked.add((u, w))
            V[u].outs.append(w)
            V[w].ins.append(u)
        lay.chains.append((e, rev, chain))
    trunk_dummies = set(shared.values())
    # A join bar a wrapped fan-out leaves takes a port per branch on its first
    # row and one for the trunk to the rows below, not one per branch.
    for i in merged:
        if V[i].pw:
            V[i].w, V[i].pw = _join_size(lay.labels[i], max(deg_in[i], deg_out[i] - merged[i]))

    # Edges of different kinds between one pair keep a stroke each: every one
    # after the first is offset (its own ports and track) instead of drawn over it.
    # A trunk's shared segment is one stroke, never offset.
    seen = {}
    for ci, (_e, rev, chain) in enumerate(lay.chains):
        for si, (u, w) in enumerate(zip(chain, chain[1:])):
            if w in trunk_dummies:
                continue
            k = seen.get((u, w, rev), 0)
            if k:
                lay.dup[(ci, si)] = k
            seen[(u, w, rev)] = k + 1

    nlayers = max((v.layer for v in V.values()), default=0) + 1
    lay.layers = [[] for _ in range(nlayers)]
    for vid, v in V.items():          # document order, dummies after
        lay.layers[v.layer].append(vid)


def _join_size(label: str, ports: int) -> tuple:
    """(width, bar width) of a join bar: the bar as wide as `ports` ports on
    its busier side need (two columns each, 5 at least), its label beside it."""
    pw = max(2 * ports + 1, 5)
    return pw + 1 + kit.cell_width(label), pw


WRAP_ROUNDS = 4       # _wrap_layers: passes that make room for the edges passing a layer


def _wrap_layers(lay: _Layout, ids: list, dag: list) -> None:
    """Fit each layer to lay.wrap: nodes in layer order (document order within
    one) each take the first layer at or below where their parents allow that
    still has room, so an overfull layer wraps onto the next ones — a node only
    ever moves down, and a layout whose layers all fit is left as it is. The
    edges passing a layer (a dummy each, 1 + NODE_GAP columns; one for all the
    edges of a fan-out's trunk, _trunk) take room too:
    each pass reserves what the last one's edges took, until nothing moves. A
    box wider than the wrap gets a layer to itself."""
    V, up = lay.V, {i: [] for i in ids}
    for a, b, _e, _rev in dag:
        up[b].append(a)
    start = {i: V[i].layer for i in ids}
    order = sorted(ids, key=start.get)              # stable: document order within a layer
    reserve, placed = Counter(), None
    for _ in range(WRAP_ROUNDS):
        layer, used = {}, Counter()                 # node → its layer; layer → columns taken
        for i in order:
            span = V[i].reach or V[i].w
            at = max([layer[p] + 1 for p in up[i]] + [start[i]])
            while used[at] and used[at] + NODE_GAP + span + reserve[at] > lay.wrap:
                at += 1
            used[at] += (NODE_GAP if used[at] else 0) + span
            layer[i] = at
        if layer == placed:
            break
        placed, passing = layer, Counter()
        lines = {(_trunk(a, e, rev) or (a, b, e.kind, rev), k)   # one per trunk
                 for a, b, e, rev in dag for k in range(layer[a] + 1, layer[b])}
        for _line, k in lines:
            passing[k] += 1 + NODE_GAP
        reserve = reserve | passing                 # only grows: the passes settle
    for i in ids:
        V[i].layer = placed[i]


def _trunk(top: str, e, rev: bool) -> Optional[tuple]:
    """The trunk a wrapped layout's long edge shares with the other edges of
    one fan-out (its top node and arrow kind) as it passes the layers between
    its ends; None for a reversed (back) edge, which keeps a line of its own."""
    return None if rev else (top, e.kind)


def _order(lay: _Layout) -> None:
    """Barycenter ordering sweeps: down orders each layer by its parents, up by
    its children."""
    V, layers = lay.V, lay.layers
    nlayers = len(layers)
    pos = {vid: i for row in layers for i, vid in enumerate(row)}

    def barycenter(vid, ref):
        nb = getattr(V[vid], ref)
        return sum(pos[n] for n in nb) / len(nb) if nb else pos[vid]

    sweep = [(i, "ins") for i in range(1, nlayers)] + \
            [(i, "outs") for i in range(nlayers - 2, -1, -1)]
    for _ in range(ORDER_SWEEPS):
        for i, ref in sweep:
            row = layers[i]
            row.sort(key=lambda vid, _ref=ref: barycenter(vid, _ref))
            pos.update((vid, k) for k, vid in enumerate(row))   # only this row moved


def _place_x(lay: _Layout) -> None:
    """Pack each layer, then pull each node toward the mean of its neighbours'
    centres (never overlapping its left neighbour), a few sweeps each way; with
    lay.wrap, every row kept inside it (_inside) after each pull."""
    V, layers = lay.V, lay.layers
    for row in layers:
        x = 0
        for vid in row:
            V[vid].x = x
            x += (V[vid].reach or V[vid].w) + NODE_GAP
    if lay.wrap is not None:
        for row in layers:
            _inside(V, row, lay.wrap)

    for sweep in range(PLACE_SWEEPS):
        order = range(len(layers)) if sweep % 2 == 0 else range(len(layers) - 1, -1, -1)
        for i in order:
            row = layers[i]
            want = []
            for vid in row:
                nb = V[vid].ins + V[vid].outs
                want.append(sum(lay.centre(n) for n in nb) / len(nb) - V[vid].w // 2
                            if nb else V[vid].x)
            _place(V, row, want)
            if lay.wrap is not None:
                _inside(V, row, lay.wrap)
    minx = min((v.x for v in V.values()), default=0)
    for v in V.values():
        v.x -= minx


def _place(V, row, want):
    """Put each node as near its wanted left x as spacing allows: overlapping
    neighbours merge into a block centred on their mean want (so siblings
    spread evenly under a shared parent instead of drifting right)."""
    blocks = []
    for k, vid in enumerate(row):
        blocks.append(_Block(k, V[vid].reach or V[vid].w, want[k], 1, [0]))
        while len(blocks) > 1:
            b, c = blocks[-2], blocks[-1]
            if b.left() + b.width + NODE_GAP <= c.left():
                break
            shift = b.width + NODE_GAP
            b.offsets += [o + shift for o in c.offsets]
            b.want += c.want - shift * c.count
            b.count += c.count
            b.width += NODE_GAP + c.width
            blocks.pop()
    for b in blocks:
        left = b.left()
        for j, off in enumerate(b.offsets):
            V[row[b.first + j]].x = left + off


def _inside(V, row, wrap: int) -> None:
    """Shift a row's nodes (left → right, already apart) the least that puts
    them all within columns 0 … wrap-1; a row that can't fit keeps its left
    edge at 0 and runs past the wrap."""
    limit = wrap
    for vid in reversed(row):
        V[vid].x = min(V[vid].x, limit - (V[vid].reach or V[vid].w))
        limit = V[vid].x - NODE_GAP
    lo = 0
    for vid in row:
        V[vid].x = max(V[vid].x, lo)
        lo = V[vid].x + (V[vid].reach or V[vid].w) + NODE_GAP


def _ports(lay: _Layout) -> None:
    """Where each segment leaves its upper vertex and enters its lower one."""
    V, centre = lay.V, lay.centre

    # Incoming edges spread across the box width so each arrowhead is distinct.
    def spread(vid, nbrs):
        v = V[vid]
        if v.dummy or len(nbrs) <= 1:
            return {n: centre(vid) for n in nbrs}
        inner = max((v.pw or v.w) - 2, 1)
        srt = sorted(nbrs, key=centre)
        return {n: v.x + 1 + (k * (inner - 1)) // max(len(srt) - 1, 1)
                for k, n in enumerate(srt)}

    def in_ports(vid):
        return spread(vid, V[vid].ins)

    # Outgoing edges leave from the box centre (a fan-out draws as one ┬ tree); a
    # back edge (drawn upward) gets its own out-port right of centre, so it never
    # merges into the node's forward fan-out tree.
    back_seg = {(ch[0], ch[1]) for _, rev, ch in lay.chains if rev}

    def out_ports(vid):
        outs = V[vid].outs
        if lay.kind(vid) == kit.JOIN:                 # a fork: each branch leaves the bar
            return spread(vid, outs)
        fwd = [n for n in outs if (vid, n) not in back_seg]
        bk = sorted((n for n in outs if (vid, n) in back_seg), key=centre)
        res = {n: centre(vid) for n in fwd}
        if bk and not V[vid].dummy:
            right = V[vid].x + V[vid].w - 2
            for k, n in enumerate(bk):
                res[n] = min(centre(vid) + (0 if not fwd and k == 0 else 2 * (k + 1)), right)
        else:
            res.update({n: centre(vid) for n in bk})
        return res

    out_port = lay.out_port = {vid: out_ports(vid) for vid in V}
    in_port = lay.in_port = {vid: in_ports(vid) for vid in V}

    # Straighten: a lone edge whose far port lies within this box's width drops
    # straight down instead of jogging a column or two sideways.
    def inside(vid, x):
        v = V[vid]
        return not v.dummy and v.x + 1 <= x <= v.x + (v.pw or v.w) - 2

    for u in V:
        for w in V[u].outs:
            sx, dx = out_port[u][w], in_port[w][u]
            if sx == dx:
                continue
            if len(V[u].outs) == 1 and inside(u, dx):
                out_port[u][w] = dx
            elif len(V[w].ins) == 1 and inside(w, sx):
                in_port[w][u] = sx


def _route(lay: _Layout) -> None:
    """Channel between layer i and i+1: one track per source port with a jog;
    then each layer's y (the rows of its self-call stubs before its channel)."""
    V, layers = lay.V, lay.layers
    lay.drops = [max((len(lay.stubs.get(vid, ())) for vid in row), default=0)
                 for row in layers]
    for i in range(len(layers) - 1):
        groups = {}
        for u in layers[i]:
            for w in V[u].outs:
                sx, dx = lay.out_port[u][w], lay.in_port[w][u]
                if sx != dx:
                    groups.setdefault(sx, []).append((u, w, min(sx, dx), max(sx, dx)))
        spans = sorted(((min(s[2] for s in segs), max(s[3] for s in segs), segs)
                        for segs in groups.values()), key=lambda t: t[0])
        cols, assign = [], {}
        for lo, hi, segs in spans:
            t = kit._first_fit(cols, lo, hi)
            for u, w, _, _ in segs:
                assign[(u, w)] = t
        extra = 0
        for (ci, si) in sorted(lay.dup):          # an offset parallel edge: its own track
            if V[lay.chains[ci][2][si]].layer == i:
                lay.dup_track[(ci, si)] = len(cols) + extra
                extra += 1
        lay.tracks.append((assign, len(cols) + extra))

    y = 0
    for i in range(len(layers)):
        lay.top.append(y)
        y += lay.box_h + lay.drops[i]
        if i < len(layers) - 1:
            y += lay.tracks[i][1] + 2


def _both_ways(e) -> bool:
    """A head at both ends: a call and its reply (`<->`), or a conversion that
    holds both ways (`<=>`, Edge.mutual)."""
    return e.kind == "<->" or bool(getattr(e, "mutual", False))


def _head(kind: str, up: bool = False) -> str:
    """An arrowhead: ✖ for `!>` (an error reads without colour), a permission
    edge's access letter (r / w / b / ƀ), else ▼ / ▲."""
    if kind == "!>":
        return "✖"
    if kind.startswith("access:"):
        return kind[-1]
    return "▲" if up else "▼"


def _free_port(v, x: int, k: int, used: set) -> int:
    """A port near x on vertex v for the k-th parallel edge: off the ports in use."""
    lo, hi = v.x + 1, v.x + (v.pw or v.w) - 2
    for d in (2 * k, -2 * k, 2 * k + 1, -2 * k - 1, k, -k):
        if lo <= x + d <= hi and x + d not in used:
            return x + d
    return min(max(x + k, lo), hi)


def _port_users(lay: _Layout) -> Counter:
    """{(vertex, "out" / "in", x): how many segments leave / enter it there} —
    a parallel edge's own offset ports left out."""
    users = Counter()
    for ci, (_e, _rev, chain) in enumerate(lay.chains):
        for k, (u, w) in enumerate(zip(chain, chain[1:])):
            if (ci, k) not in lay.dup:
                users[(u, "out", lay.out_port[u][w])] += 1
                users[(w, "in", lay.in_port[w][u])] += 1
    return users


class _Sketch(NamedTuple):
    """What a layout's whole drawing (_paint) leaves for drawing it again row
    by row: the rows each chain and each box (with its stubs) take, and what
    is worked out over the whole drawing — the chains as tokens travel them,
    the self-calls' token cells, each port's users, the size of the drawing
    before the unconnected nodes' grid under it."""
    chains: list                # per chain: the rows its cells take
    boxes: dict                 # node id → the rows its box and stubs take
    routes: list                # [_Route]
    spots: "_SelfSpots"
    ports: Counter              # _port_users
    above: tuple                # (w, h) before the unconnected nodes


def _paint(lay: _Layout, only: frozenset | None = None, sketch: _Sketch | None = None):
    """(canvas, _Sketch): edges, then boxes over them, then edge labels where
    they fit, then the grid of unconnected nodes, then a sim frame's tokens
    over it all. `only` (rows) with the `sketch` of the layout's whole
    drawing: just the chains and boxes taking any of those rows (so those rows
    come out as the whole drawing draws them — everything drawn on a row takes
    it — the rest of the canvas partial), the tokens placed by the sketch's
    routes; the sketch is returned as given."""
    V, top, g = lay.V, lay.top, lay.g
    box_h, mid = lay.box_h, lay.box_h // 2           # a box's rows; its label's row in it
    cv = kit.Canvas()
    whole = only is None
    chain_rows, box_rows = [], {}

    def hit(rows) -> bool:
        return whole or not only.isdisjoint(rows)

    def is_join(vid):
        return lay.kind(vid) == kit.JOIN

    # Edges first (boxes overwrite line cells they touch).
    heads = []
    edge_labels = []   # (x, y, runs) beside an arrowhead
    bar_style = {}     # join bar → the style of the edges it joins
    traces = []        # per chain drawn: _Trace, for the shared-cell colour rule
    drawn = []         # per chain drawn: its index in lay.chains
    ports = _port_users(lay) if whole else sketch.ports
    for ci, (e, rev, chain) in enumerate(lay.chains):
        if not whole and not hit(sketch.chains[ci]):
            continue
        key = _wire_key(g, e)
        style = lay.styles.get(key) or _unkeyed_style(e.kind, lay.sim is not None)
        trace = _Trace(style, rev, _both_ways(e), edge=e)
        traces.append(trace)
        drawn.append(ci)

        def path(pts):
            cv.path(pts, e.kind, style)
            trace.cells += _cells(pts)

        # A qualified source path's `from [A]/` sits beside its tail where the
        # tail is this edge's own (else beside its head: on a trunk shared with
        # other edges it would read as theirs too).
        tail = lay.tags.get(tail_key(key)) if e.src == key[0] else None
        if tail:
            end = 0 if not rev else len(chain) - 2
            u, w = chain[end], chain[end + 1]
            port = (u, "out", lay.out_port[u][w]) if not rev else (w, "in", lay.in_port[w][u])
            shared = (ci, end) not in lay.dup and ports[port] > 1

        for k, (u, w) in enumerate(zip(chain, chain[1:])):
            i = V[u].layer
            assign, _n = lay.tracks[i]
            sx, dx = lay.out_port[u][w], lay.in_port[w][u]
            channel = top[i] + box_h + lay.drops[i] + 1    # its first track's row
            ty = channel + assign.get((u, w), 0)
            if (ci, k) in lay.dup:                  # a parallel edge: offset ports, own track
                n = lay.dup[(ci, k)]
                if not V[u].dummy:
                    sx = _free_port(V[u], sx, n, set(lay.out_port[u].values()))
                if not V[w].dummy:
                    dx = _free_port(V[w], dx, n, set(lay.in_port[w].values()))
                ty = channel + lay.dup_track[(ci, k)]
            y0 = top[i] + box_h if not V[u].dummy else top[i]
            y1 = top[i + 1] - 1 if not V[w].dummy else top[i + 1]
            if is_join(u):                          # lines meet a join bar on its middle row
                y0 = top[i] + mid
                bar_style.setdefault(u, (style, e.kind))
            if is_join(w):
                y1 = top[i + 1] + mid
                bar_style.setdefault(w, (style, e.kind))
            if V[u].dummy:
                path([(sx, top[i]), (sx, top[i] + box_h)])
                y0 = top[i] + box_h
            pts = [(sx, y0), (sx, ty), (dx, ty), (dx, y1)] if sx != dx else [(sx, y0), (dx, y1)]
            path(pts)
            if V[w].dummy and box_h > 1:
                path([(dx, top[i + 1]), (dx, top[i + 1] + box_h - 1)])
            last = k == len(chain) - 2
            first = k == 0
            # Arrowheads at the LOGICAL destination (and both ends for <->).
            if e.label and ((last and not rev) or (first and rev)):
                edge_labels.append((dx, y1, [(e.label, kit.LABEL_STYLE)]) if not rev
                                   else (sx, y0, [(e.label, kit.LABEL_STYLE)]))
            # The tag of this flow's wire (an inline note, a landed event's name)
            # sits beside its head: a chip remembers the wire it splits, so the
            # tag follows into the chip half.
            runs = lay.tags.get(key)
            here = bool(runs) and ((last and not rev and e.dst == key[1])
                                   or (first and rev and e.src == key[0]))
            if tail and shared and ((last and not rev) or (first and rev)):
                runs, here = tail + [(" ", None)] + runs if here else tail, True
            if here:
                edge_labels.append((dx, y1, runs) if not rev else (sx, y0, runs))
            if tail and not shared and (first and not rev):
                edge_labels.append((sx, y0, tail))
            elif tail and not shared and (last and rev):
                edge_labels.append((dx, y1, tail))
            into_chip = g.nodes[chain[-1]].kind in (kit.CHIP, kit.JOIN) if not rev else False
            if last and not rev and not into_chip:
                heads.append((dx, y1, _head(e.kind), style))
            if first and rev and g.nodes[chain[0]].kind != kit.JOIN:
                heads.append((sx, y0, _head(e.kind, up=True), style))
            if _both_ways(e):
                if first and not rev:
                    heads.append((sx, y0, "▲", style))
                if last and rev:
                    heads.append((dx, y1, "▼", style))
    if whole:
        chain_rows = [frozenset(y for _x, y in tr.cells) for tr in traces]
    for cell, st in _nearest_owners(traces, cv.lines).items():
        cv.lines[cell][2] = st
    for cell, st in _fan_out_looks(lay, drawn, traces, cv.lines).items():
        cv.lines[cell][2] = st
    for x, y, ch, st in heads:
        cv.put(x, y, ch, st)

    spots = _SelfSpots({}, {})          # where a self-call's token sits
    for vid, v in V.items():
        if v.dummy:
            continue
        y = top[v.layer]
        rows = box_rows[vid] = (range(y, y + box_h) if is_join(vid)
                                else range(y, y + box_h + len(lay.stubs.get(vid, ()))))
        if not hit(rows):
            continue
        if is_join(vid):
            _draw_join(cv, v, y + mid, lay.labels[vid], set(lay.in_port[vid].values()),
                       set(lay.out_port[vid].values()), *bar_style.get(vid, (None, "->")))
            continue
        _place_box(cv, lay, vid, v.x, y, v.w, spots)

    # Edge labels (e.g. state-machine triggers) beside their arrowhead, right side
    # first, then left; skipped where they would overwrite anything. A label
    # reads as the head two cells left of it, so the left spot also wants two
    # more blank cells before it (`▼ from [A]/ ▼` would read as the first
    # head's): else the label is dropped.
    def free(x0, y, n, before=1):
        return x0 >= 0 and all(
            (x, y) not in cv.text and (x, y) not in cv.lines
            for x in range(x0 - before, x0 + n + 1))

    for x, y, runs in edge_labels:
        n = kit.row_len(runs)
        at = ((x + 2, 1), (x - 1 - n, 3))
        if lay.wrap is not None:                    # inside the wrap first
            at = [a for a in at if a[0] + n <= lay.wrap] + list(at)
        for x0, before in at:
            if free(x0, y, n, before):
                kit._put_runs(cv, x0, y, runs)
                break

    above = (cv.w, cv.h) if whole else sketch.above
    if lay.isolated:
        wrap = max(above[0], ISOLATED_WRAP)
        if lay.wrap is not None:
            wrap = min(wrap, lay.wrap)
        x, y = 0, above[1] + 1 if above[1] else 0
        row_h = box_h
        for vid in lay.isolated:
            w = kit.cell_width(lay.labels[vid]) + lay.pad
            stubs = lay.stubs.get(vid, ())
            if x and x + _reach(w, stubs) > wrap:
                x, y, row_h = 0, y + row_h, box_h
            rows = box_rows[vid] = range(y, y + box_h + len(stubs))
            if hit(rows):
                _place_box(cv, lay, vid, x, y, w, spots)
            row_h = max(row_h, box_h + len(stubs))
            x += _reach(w, stubs) + 1
    if whole:
        sketch = _Sketch(chain_rows, box_rows, [tr.route() for tr in traces], spots, ports,
                         above)
    if lay.sim is not None:
        _draw_tokens(cv, lay.sim.tokens, sketch.routes, sketch.spots)
    return cv, sketch


def _looks(lay: _Layout, sketch: _Sketch) -> dict:
    """{element: (its rows, its look)} of a layout drawn under its sim frame,
    for kit.Retained: each chain's stroke style, each box's label, lead, look
    and stub strokes (what _place_box reads), the tokens' cells."""
    sim, styles, g = lay.sim, lay.styles, lay.g
    out = {}
    for ci, (e, _rev, _chain) in enumerate(lay.chains):
        out[ci] = (sketch.chains[ci], styles.get(_wire_key(g, e))
                   or _unkeyed_style(e.kind, sim is not None))
    for vid, rows in sketch.boxes.items():
        out[vid] = (rows, _box_inputs(lay, vid))
    if sim is not None:
        cells = tuple((_token_cell(tok, sketch.routes, sketch.spots), tok.mark, tok.style)
                      for tok in sim.tokens)
        out[("tokens",)] = (frozenset(c[1] for c, _m, _s in cells if c is not None), cells)
    return out


def _box_inputs(lay: _Layout, vid) -> tuple:
    """What a box's drawing reads that a sim frame changes (_place_box,
    _box_look, _draw_stubs): its label, lead, look, probe, tags and stubs'
    strokes."""
    sim, n = lay.sim, lay.g.nodes[vid]
    stubs = tuple(lay.styles.get(st.wire.key) for st in lay.stubs.get(vid, ()))
    if sim is None:
        return lay.labels[vid], lay.tags.get(vid), stubs
    key = n.attrs.get("key") if n.kind == kit.CHIP else None
    return (lay.labels[vid], lay.tags.get(vid), stubs, sim.lead.get(vid),
            sim.looks.get(vid), sim.states.get(key) if key is not None else None,
            vid in sim.probe)


def _place_box(cv: kit.Canvas, lay: _Layout, vid, x, y, w, spots: "_SelfSpots") -> None:
    """A node's box at (x, y), w wide, as lay draws it: its look under a sim
    frame (an active box's border a _Probe style in a probe drawing), its
    border in a checks mark's style (lay.borders), its tags
    re-coloured, its self-call stubs; where its self-calls' tokens sit goes
    into spots."""
    n, label = lay.g.nodes[vid], lay.labels[vid]
    lead = lay.sim.lead.get(vid, []) if lay.sim else []
    look = _box_look(n, lay.sim) if lay.sim else None
    if look is None and lay.sim is not None and vid in lay.sim.probe:
        border, text = kit.node_styles(n)           # drawn as ever, its border findable
        look = _BoxLook(_Probe(border), text, None, True)
    if vid in lay.borders:                          # a checks mark: the border only
        look = (look or _BoxLook(*kit.node_styles(n), None, True))._replace(
            border=lay.borders[vid])
    inset, mid = lay.pad // 2, lay.box_h // 2       # the label's column and row in the box
    if lay.compact:
        _draw_compact(cv, x, y, w, label, n, look, lead)
    else:
        _draw_box(cv, x, y, w, label, n, look, lead)
    _colour_tags(cv, x + kit.row_len(lead), y, n, lay.tags.get(vid), lay.compact)
    spots.stubs.update(_draw_stubs(cv, x, y, w, n, lay.stubs.get(vid, ()), lay.styles,
                                   lay.box_h))
    if vid in lay.marked:
        spots.marks[vid] = (x + inset + kit.cell_width(label) - 1, y + mid)


@dataclass
class _Trace:
    """The cells one drawn chain passes through, in drawing order, with its
    style, whether it is drawn reversed (its head at the start), whether it
    is a `<->` (a head at both ends) and the drawn edge it is."""
    style: object
    rev: bool
    both: bool
    edge: object = None
    cells: list = field(default_factory=list)

    def route(self) -> "_Route":
        """The chain as a token travels it: its drawn ends and its cells from
        its source to its destination, each once."""
        cells = list(dict.fromkeys(self.cells))
        return _Route(self.edge.src, self.edge.dst, self.edge.kind,
                      cells[::-1] if self.rev else cells)

    def to_head(self) -> dict:
        """{cell: how many cells from it (its first pass) to this chain's nearest head}."""
        out, last = {}, len(self.cells) - 1
        for i, cell in enumerate(self.cells):
            if cell not in out:
                ahead, behind = last - i, i
                out[cell] = (min(ahead, behind) if self.both
                             else behind if self.rev else ahead)
        return out

    def runs(self) -> dict:
        """{cell: the directions the chain leaves it by, a bitmask of kit.U R D L}."""
        cells = self.cells
        out = dict.fromkeys(cells, 0)
        for a, b in zip(cells, cells[1:]):
            bit = _STEP.get((b[0] - a[0], b[1] - a[1]))
            if bit:
                out[a] |= bit
                out[b] |= kit._OPP[bit]
        return out


_STEP = {(0, -1): kit.U, (1, 0): kit.R, (0, 1): kit.D, (-1, 0): kit.L}   # a step's direction


def _cells(pts) -> list:
    """The cells a polyline through pts passes, in order, each once."""
    out = [pts[0]]
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        dx, dy = (x2 > x1) - (x2 < x1), (y2 > y1) - (y2 < y1)
        x, y = x1, y1
        while (x, y) != (x2, y2):
            x, y = x + dx, y + dy
            out.append((x, y))
    return out


def _nearest_owners(traces: list, lines: dict) -> dict:
    """{cell: style} for the line cells whose style changes under the colour
    policy's shared-cell rule: of the chains that share a run through a cell
    (leave it the same way as the chain whose style it has; a chain merely
    crossing it does not), the one nearest its own head owns it — on a tie the
    earlier chain. Style only: the cell's stroke (its glyph) stays."""
    seen = {}                                   # cell → [(chain index, dirs)]
    for k, tr in enumerate(traces):
        for cell, dirs in tr.runs().items():
            if cell in lines:
                got = seen.get(cell)
                if got is None:
                    seen[cell] = [(k, dirs)]
                else:
                    got.append((k, dirs))
    dists = {}                                  # chain index → its to_head(), when asked
    out = {}
    for cell, chains in seen.items():
        cur = lines[cell][2]
        if len(chains) == 1 and chains[0][1]:   # one chain: it owns the cell
            st = traces[chains[0][0]].style
        else:
            ref = next((dirs for k, dirs in chains if traces[k].style == cur), chains[0][1])
            sharing = []
            for k, dirs in chains:
                if dirs & ref:
                    if k not in dists:
                        dists[k] = traces[k].to_head()
                    sharing.append((dists[k][cell], traces[k].style))
            _d, st = min(sharing, key=lambda c: c[0])
        if st != cur:
            out[cell] = st
    return out


def _fan_out_looks(lay: _Layout, drawn: list, traces: list, lines: dict) -> dict:
    """{cell: style} for the line cells a fan-out's chains share (the stem
    under its source, the channel cells before they part, a wrapped fan-out's
    trunk, _trunk) — one rule, wrapped or not, with or without a run: the
    most severe chain through the cell takes it (share_rank: failed over
    active over trail over untouched under a run, then an error wire over
    the rest), so the path a run took, or an error wire, reads as its own
    from the source down, not only near its head. Of chains as severe as each
    other, the nearest-owner style stays when it is one of theirs, else the
    one nearest its own head takes the cell. Each chain's last cell (its
    head) stays its own. `drawn`: per trace, its chain's index in lay.chains."""
    out = {}
    for members in _fan_outs(lay, drawn):
        out.update(_most_severe_shared(
            [(traces[k], _chain_rank(lay, drawn[k])) for k in members], lines))
    return out


def _fan_outs(lay: _Layout, drawn: list) -> list:
    """The drawn chains (indices into `drawn`) of each fan-out: the forward
    chains leaving one source, two or more (a back edge leaves by a port of
    its own and is never one)."""
    groups = {}
    for k, ci in enumerate(drawn):
        _e, rev, chain = lay.chains[ci]
        if not rev:
            groups.setdefault(chain[0], []).append(k)
    return [ks for ks in groups.values() if len(ks) > 1]


def share_rank(kind: str, state: Optional[str] = None) -> tuple:
    """How severe a wire is where it shares cells with others (bigger wins):
    its run state's _STATE_RANK (-1: no run, or no state), then whether it is
    an error wire (`!>`)."""
    return (_STATE_RANK.get(state, -1), kind == "!>")


def _chain_rank(lay: _Layout, ci: int) -> tuple:
    """share_rank of chain ci's wire, in lay.sim's state when there is one."""
    e = lay.chains[ci][0]
    state = lay.sim.states.get(_wire_key(lay.g, e)) if lay.sim is not None else None
    return share_rank(e.kind, state)


def _most_severe_shared(members: list, lines: dict) -> dict:
    """{cell: style} of _fan_out_looks for one fan-out: `members`, (_Trace,
    its share_rank) each. A cell is shared where two or more members run
    through it the same way (a member merely crossing another does not)."""
    seen = {}                                   # cell → [(member, dirs)]
    for m, (tr, _rank) in enumerate(members):
        last = tr.cells[-1] if tr.cells else None
        for cell, dirs in tr.runs().items():
            if cell != last and cell in lines:
                seen.setdefault(cell, []).append((m, dirs))
    dists, out = {}, {}
    for cell, through in seen.items():
        sharing = [m for m, dirs in through
                   if any(dirs & d for n, d in through if n != m)]
        if len(sharing) < 2:
            continue
        top = max(members[m][1] for m in sharing)
        if top == share_rank(""):               # no run, no `!>`: the drawn
            continue                            # owner (e.g. a crossing) stays
        best = [m for m in sharing if members[m][1] == top]
        cur = lines[cell][2]
        if any(members[m][0].style == cur for m in best):
            continue
        for m in best:
            if m not in dists:
                dists[m] = members[m][0].to_head()
        out[cell] = members[min(best, key=lambda m: dists[m][cell])][0].style
    return out


def _wire_key(g, e) -> tuple:
    """The key (src, dst, kind) of the wire a drawn edge belongs to: a chip, join
    bar or branch decision standing in for an end names the end it stands for
    (its attrs["key"], the key of the first wire through it)."""
    def end(nid, side):
        n = g.nodes.get(nid)
        stands = (n.attrs.get("key") if n is not None
                  and n.kind in (kit.CHIP, kit.JOIN, kit.DECISION) else None)
        return stands[side] if stands and stands[side] is not None else nid
    return (end(e.src, 0), end(e.dst, 1), e.kind)


def _draw_join(cv: kit.Canvas, v, y, label, ins: set, outs: set, style, kind):
    """A join bar on row y (its box's middle row; a compact one's only row): ━
    with a junction where each joined edge meets it (┷ in, ┯ out, ┿ both; ┻ ┳
    ╋ for heavy `=>` edges), its label after."""
    heavy = kit._stroke(kind) == "heavy"
    marks = {(True, True): "╋" if heavy else "┿", (True, False): "┻" if heavy else "┷",
             (False, True): "┳" if heavy else "┯", (False, False): "━"}
    bar = "".join(marks[(x in ins, x in outs)] for x in range(v.x, v.x + v.pw))
    cv.put(v.x, y, bar, style)
    cv.put(v.x + v.pw + 1, y, label, kit.LABEL_STYLE)


def _colour_tags(cv: kit.Canvas, x, y, n, runs, compact: bool = False):
    """Re-colour a box's #N note tags (drawn in the label's colour) by note kind."""
    if not runs:
        return
    inset, row = (1, y) if compact else (2, y + 1)
    tx = x + inset + kit.cell_width(_name_text(n, compact))
    for text, style in runs:
        if style:
            cv.put(tx, row, text, style)
        tx += kit.cell_width(text)


def _stream_mark(n) -> str:
    """` ≋` after a mutable stream's label (`~*<Raw> ≋`): its heavy `~` box has
    no shadowed form (no glyph set is both heavy and shadowed), so the mark the
    tree draws after a stream says stream instead; "" for any other node."""
    return " " + kit.STREAM_MARK if n.is_mutable and n.is_stream else ""


STATE_BRACKETS = ("⟨", "⟩")    # a compact box's state: the brackets a state has no glyph for


def _is_state(n) -> bool:
    """A node drawn by its bare name (a state machine's state): no brackets
    of its own (kit.label_runs)."""
    spec = kit.KINDS.get(n.kind, {})
    return (n.kind not in (kit.CHIP, kit.JOIN, kit.DECISION) and "label" not in spec
            and not n.attrs.get("pseudo") and not spec.get("open"))


def _name_text(n, compact: bool = False) -> str:
    """A box's own label text, before its tags: kit.node_label and the stream
    mark (_stream_mark). A compact box has no border to carry its shape, so
    its label does: a state in ⟨ ⟩, a stream's ≋ also when its label has no
    `*` lead."""
    text = kit.node_label(n)
    if not compact:
        return text + _stream_mark(n)
    if _is_state(n):
        text = STATE_BRACKETS[0] + text + STATE_BRACKETS[1]
    if n.is_stream and (n.is_mutable or not text.lstrip("~").startswith("*")):
        text += " " + kit.STREAM_MARK
    return text


class _Border(NamedTuple):
    """A node box's border glyphs: corners, top and left strokes, and the right
    side and bottom (a stream's shadow, a role's stack draw them apart)."""
    tl: str
    tr: str
    bl: str
    br: str
    h: str                                          # the top (and bottom) stroke
    s: str                                          # the left (and right) side
    rs: str = ""                                    # the right side, when not s
    bh: str = ""                                    # the bottom stroke, when not h


def _border(n) -> _Border:
    """A node box's border glyphs, by kind: a mutable `~` box heavy, a stream
    `*` box shadowed (heavy right side and bottom, ┒┃┛; a mutable stream stays
    heavy, its label marked ` ≋`: _stream_mark), a generic role stacked
    (a double right side ╖║╜: more members behind it)."""
    if n.kind == kit.DECISION:                      # a branch's choice: ╱──╲ ◇ … ╲──╱
        return _Border("╱", "╲", "╲", "╱", "─", "│")
    if n.kind == kit.CHIP:
        return _Border("╭", "╮", "╰", "╯", "┄", "┆")
    if n.is_hole:
        return _Border("┌", "┐", "└", "┘", "┄", "┆")
    if n.is_mutable:
        return _Border("┏", "┓", "┗", "┛", "━", "┃")
    if getattr(n, "is_role", False):
        return _Border("┌", "╖", "└", "╜", "─", "│", "║")
    if n.is_stream:
        return _Border("┌", "┒", "┕", "┛", "─", "│", "┃", "━")
    if kit.KINDS.get(n.kind, {}).get("border") == "double":
        return _Border("╔", "╗", "╚", "╝", "═", "║")
    if kit.KINDS.get(n.kind, {}).get("border") == "round":
        return _Border("╭", "╮", "╰", "╯", "─", "│")
    return _Border("┌", "┐", "└", "┘", "─", "│")


def _draw_box(cv: kit.Canvas, x, y, w, label, n, look: Optional["_BoxLook"] = None,
              lead: list = ()):
    """A node's box: `label` (its lead's text first) in its border; `look`
    (_box_look) a sim frame's styles for it, else its kind's; `lead` runs
    drawn before the label."""
    tl, tr, bl, br, h, s, rs, bh = _border(n)
    border, text = look[:2] if look else kit.node_styles(n)
    cv.put(x, y, tl + h * (w - 2) + tr, border)
    cv.put(x, y + 1, s + " ", border)
    cv.put(x + 2, y + 1, kit.ljust_cells(label, w - 4), text)
    lx = kit._put_runs(cv, x + 2, y + 1, lead)
    if look and look.runs is not None:              # one run in the look's colour
        kit._put_runs(cv, lx, y + 1, look.runs)
    elif n.kind == kit.CHIP and "text" in n.attrs:  # a flow's chip: kit.wire_chip_text (_chip_runs)
        kit._put_runs(cv, lx, y + 1, _chip_runs(n.attrs["text"], n.attrs["mods"]))
    elif n.kind == kit.CHIP:                        # a payload reads as the code it is
        kit._put_runs(cv, lx, y + 1, kit.chip_runs(n))
    else:                                       # brackets in colour, name off-white
        bold = look.bold if look else True
        kit._put_runs(cv, lx, y + 1, kit.label_runs(n, bold=bold, bg=text[1]))
    cv.put(x + w - 2, y + 1, " " + (rs or s), border)
    cv.put(x, y + 2, bl + (bh or h) * (w - 2) + br, border)


def _draw_compact(cv: kit.Canvas, x, y, w, label, n, look: Optional["_BoxLook"] = None,
                  lead: list = ()):
    """A node as a one-row box: its label on its kind's fill, a blank
    column each side (w wide in all) — the
    border's shape carried by the label (_name_text): brackets in the
    kind's colour (a sim look's or a checks mark's border style, when one is
    given), a state ⟨Paid⟩, a chip between ┆ ┆ in place of its spaces.
    `look` and `lead` as _draw_box's."""
    border, text = look[:2] if look else kit.node_styles(n)
    chip = n.kind == kit.CHIP
    cv.put(x + 1, y, label, text)                   # its spaces left blank: no row ends in one
    if chip:
        cv.put(x, y, "┆", border)
        cv.put(x + w - 1, y, "┆", border)
    lx = kit._put_runs(cv, x + 1, y, lead)
    if look and look.runs is not None:              # one run in the look's colour
        runs = list(look.runs)
    elif chip and "text" in n.attrs:
        runs = _chip_runs(n.attrs["text"], n.attrs["mods"])
    elif chip:
        runs = kit.chip_runs(n)
    else:
        bold = look.bold if look else True
        runs = kit.label_runs(n, bold=bold, bg=text[1])
    if _is_state(n):
        runs = [(STATE_BRACKETS[0], border)] + runs + [(STATE_BRACKETS[1], border)]
    elif look is not None and not chip and len(runs) == 3 and n.kind not in (
            kit.JOIN, kit.DECISION):                # brackets in the border's style
        runs = [(runs[0][0], border), runs[1], (runs[2][0], border)]
    kit._put_runs(cv, lx, y, runs)


# ---------------------------------------------------------------------------
# Calls — a chip shows what a call runs (mark, op, ↩ return); a self-call
# hangs its chip on a stub under its subject's box:
#
#     ┌───────────────┐
#     │ [Scheduler] ↺ │
#     └───────────────┤
#                     └─● ┆ ↺ plan({Seed}) ↩ {Plan} ┆
# ---------------------------------------------------------------------------

class _Selfs(NamedTuple):
    """A node's self-calls in one drawing: its box mark and its stubs."""
    mark: str                                       # ↻ ↺ ⇱ (scene.self_mark)
    stubs: list                                     # [_Stub], written order


class _Stub(NamedTuple):
    """One self-call's chip under its subject's box."""
    wire: object                                    # the self-call wire (its stroke)
    runs: list                                      # the chip's content

    def width(self) -> int:
        """`└─● ` + `┆ ` + content + ` ┆`."""
        return 4 + 2 + kit.row_len(self.runs) + 2


_TEE = {"┘": "┤", "╯": "┤", "┛": "┩", "╝": "╣", "╜": "╢"}     # a box corner the stubs leave from
_DOUBLE_BENDS = ("╟", "╙")      # under a ╢ ╣ tee: its double line runs on into the light stubs


def _reach(w: int, stubs) -> int:
    """The columns a box w wide takes in its row with its stubs (they start
    under its right side)."""
    return max([w] + [w - 1 + st.width() for st in stubs])


def _draw_stubs(cv: kit.Canvas, x, y, w, n, stubs, styles: dict, box_h: int = BOX_H) -> dict:
    """The stubs of the box at (x, y), w wide and box_h rows, one row each
    under it: a line from its bottom-right corner (a compact box's right
    end: no corner tee), the arrow's source mark, then the chip — in the
    self-edge's stroke style (styles, else its arrow's). Returns {self-call
    wire ident: the cell of its source mark}."""
    if not stubs:
        return {}
    spots = {}
    tee = _TEE.get(_border(n).br, "┤") if box_h > 1 else "┤"
    if box_h > 1:
        cv.put(x + w - 1, y + box_h - 1, tee, kit.node_styles(n)[0])
    mid, last = _DOUBLE_BENDS if tee in "╢╣" else ("├", "└")
    dim = (kit.GREY["dim"], None, False)
    for k, st in enumerate(stubs):
        e = st.wire
        style = styles.get(e.key) or kit.edge_style(e.kind)
        bend = last if k == len(stubs) - 1 else mid
        sx, sy = x + w - 1, y + box_h + k
        cv.put(sx, sy, bend + "─" + kit.SOURCE_MARK.get(e.kind, "●"), style)
        spots[e.ident] = (sx + 2, sy)
        cx = kit._put_runs(cv, sx + 4, sy, [("┆ ", dim)] + st.runs)
        cv.put(cx, sy, " ┆", dim)
    return spots


_CALL_MARK = re.compile(r"^[↺↻⇱] | ↩ ")              # a call chip's marks (scene.call_text)


def _code_runs(text: str) -> list:
    """A chip's payload part as runs: code (payload_runs), a call's marks — the
    leading `↺` `↻` `⇱` and the ` ↩ ` before its return — in the operator colour."""
    op_style, runs, last = kit.SYNTAX["operator"], [], 0
    for m in _CALL_MARK.finditer(text):
        runs += kit.payload_runs(text[last:m.start()]) if m.start() > last else []
        mark = m.group()
        runs += [(mark, op_style)] if mark.startswith(" ") else [(mark[0], op_style), (" ", None)]
        last = m.end()
    return runs + (kit.payload_runs(text[last:]) if last < len(text) else [])


def _chip_runs(text: str, mtext) -> list:
    """A chip's text (kit.wire_chip_text: `payload ┆ mods`, a call's payload as
    call_text shows it) as runs: the payload part as _code_runs, then `┆` and
    the modifiers `mtext` (mod_runs) when the text ends with them."""
    if not (mtext and text.endswith(mtext)):
        return _code_runs(text)
    head = text[:-len(mtext)].removesuffix(" ┆ ")
    sep = [(" ┆ ", (kit.GREY["dim"], None, False))] if head else []
    return (_code_runs(head) if head else []) + sep + kit.mod_runs(mtext)


def _edge_chips(g, chip_lists: dict, payloads: bool, mods: bool) -> dict:
    """{id(edge): chip text} for g's edges that carry a chip (not self-edges:
    _self_calls hangs theirs): each key's chips (kit.chip_lists, written
    order) dealt to its chipped edges in g's order — the edge objects the drawn
    parts and frames keep, so two calls on one key keep two chips."""
    dealt = {key: iter(texts) for key, texts in chip_lists.items()}
    out = {}
    for e in g.edges:
        if e.src != e.dst and any(kit.chip_parts(e, payloads, mods)):
            text = next(dealt.get(e.key, iter(())), None)
            if text:
                out[id(e)] = text
    return out


def _self_calls(g, calls: dict, payloads: bool, mods: bool,
                marks: list | None = None) -> dict:
    """{node id: _Selfs} for each node with a self-edge drawn in g: `calls` is
    scene.self_calls of g's unit ({node id: [call wire]}). Its mark
    (scene.self_mark over all its calls in the unit) and a stub per call whose
    self-edge g draws and whose chip shows anything (kit.wire_chip_text: payloads
    the call, mods its modifiers), in written order. With `marks` (a list), a
    stub shows a marker letter and its text joins marks (as with_chips does for
    edge chips)."""
    drawn = {id(e) for e in g.edges if e.src == e.dst}
    out = {}
    for nid, wires in calls.items():
        here = [w for w in wires if id(w.edge) in drawn]
        if not here:
            continue
        stubs = []
        for w in here:
            text = kit.wire_chip_text(w, payloads, mods)
            if not text:
                continue
            runs = _chip_runs(text, kit.chip_parts(w, payloads, mods)[1])
            if marks is not None:
                letter = kit._letter(len(marks))
                marks.append((letter, text))
                runs = [(letter, kit.PAYLOAD_STYLE)]
            stubs.append(_Stub(w, runs))
        out[nid] = _Selfs(scene.self_mark([w.call for w in wires]), stubs)
    return out


def with_chips(g, payloads: bool = False, scn=None, marks: list | None = None,
               mods: bool = False, chips: dict | None = None):
    """The graph as the graph view draws it: each `: payload` as a chip splitting
    its edge (src → chip → dst), then — with `scn`, the document's Scene — what
    drives a machine here as an edge ⇢ its owner (scene.trigger_edges; not in a
    state machine, whose drivers scene.with_trigger_sources wires to the states
    they enter) and the permission edges
    principal → store (scene.access_edges) of g.access (graph_parts gives each
    part its own). Returns g itself when there is nothing to add. With `marks`
    (a list), each chip shows only a marker letter and the payload is appended
    to marks as (letter, payload) — for a panel beside the drawing. Joined
    endpoints (`&` `&?` `/`) fork from / meet at a join bar; `mods` adds an
    edge's modifiers to its chip. A chip or join bar names the wire it stands
    in for (attrs["key"], see _wire_key). `chips` ({id(edge): text},
    _edge_chips): the Scene's text of each edge's chip — a call's mark, op and
    `↩` return; an edge without one shows its payload as written."""
    extra = []
    if scn is not None:
        own = {(a.principal, a.store, kit.access_kind(a)) for a in getattr(g, "access", None) or []}
        drives = scene.trigger_edges(scn, g.nodes) if g.role != "state" else []
        extra = (drives + [e for e in scene.access_edges(scn, g.nodes) if (e.src, e.dst, e.kind) in own])
    chipped = any(any(kit.chip_parts(e, payloads, mods)) for e in g.edges)
    joined = any(kit.drawn_join(g, e, "src") is not None or kit.drawn_join(g, e, "dst") is not None
                 for e in g.edges)
    if not extra and not joined and not chipped:
        return g
    nodes, edges = dict(g.nodes), []
    finals = set()                              # a final segment shared through a join

    def join_node(idx, e):
        jid = f"\0j{idx}"
        if jid not in nodes:
            nodes[jid] = parse.Node(id=jid, name=g.joins[idx].kind, kind=kit.JOIN,
                                    attrs={"key": e.key})
        return jid

    for k, e in enumerate(g.edges):
        src = e.src
        sj, dj = kit.drawn_join(g, e, "src"), kit.drawn_join(g, e, "dst")
        if sj is not None:
            jid = join_node(sj, e)
            edges.append(replace(e, dst=jid, label=None, payload=None, mods=[]))
            src = jid
        if dj is not None:
            jid = join_node(dj, e)
            edges.append(replace(e, src=src, dst=jid, label=None, payload=None, mods=[]))
            src = jid
        if src != e.src and (src, e.dst, e.kind) in finals:
            continue                            # this joined segment is drawn already
        if src != e.src:
            finals.add((src, e.dst, e.kind))
        payload, mtext = kit.chip_parts(e, payloads, mods)
        if (payload or mtext) and e.src != e.dst:
            cid = f"\0p{k}"
            name = (chips or {}).get(id(e)) or kit.chip_text(payload, mtext)
            attrs = {"key": e.key, "text": name, "mods": mtext}
            if marks is not None:
                letter = kit._letter(len(marks))
                marks.append((letter, name))
                name, attrs = letter, {"key": e.key}
            nodes[cid] = parse.Node(id=cid, name=name, kind=kit.CHIP, attrs=attrs)
            edges += [replace(e, src=src, dst=cid, label=None, payload=None),
                      replace(e, src=cid, payload=None)]
        else:
            edges.append(replace(e, src=src) if src != e.src else e)
    return replace(g, nodes=nodes, edges=edges + extra)


@dataclass
class _Part:
    """One drawing part of a graph: its title, the sub-graph of its free flows
    (and unconnected nodes), and the control blocks drawn as frames under it."""
    title: str
    graph: object
    blocks: list


def graph_parts(g, top: bool = True, drivers: dict | None = None,
                access: bool = False) -> list:
    """The graph split for drawing. Flows inside a control block are drawn in
    that block's frame, not in the main layout. A top-level graph with `---`
    sections is split by them: each flow goes to the section its line is in,
    each node to every section that draws it (an unconnected node: the section
    it is first written in), each block to the section of its header.
    `drivers` ({machine id: [node id]}, _drivers): what drives a machine joins
    each part its machine is in; `access`: each of g's permissions goes, with
    its principal and store, to the part of its line (the part graph's access)."""
    eb = kit.edge_blocks(g)
    blocks = getattr(g, "blocks", None) or []
    secs = (getattr(g, "sections", None) or []) if top else []
    est = kit.node_lines(g) if secs else {}
    in_block = set()
    for k, bi in eb.items():
        in_block |= {g.edges[k].src, g.edges[k].dst}
    for b in blocks:
        in_block |= set(b.members) | set(b.refs)
    free = [k for k in range(len(g.edges)) if k not in eb]
    linked = {g.edges[k].src for k in free} | {g.edges[k].dst for k in free}
    groups = {}                                 # section index → [edges, nodes, blocks, access]

    def grp(i):
        return groups.setdefault(i, [[], set(), [], []])

    for k in free:
        e = g.edges[k]
        i = kit.section_of(secs, e.line or est.get(e.src, 0))
        grp(i)[0].append(e)
        grp(i)[1] |= {e.src, e.dst}
    for nid in g.nodes:
        if nid not in linked and nid not in in_block:
            grp(kit.section_of(secs, est.get(nid, 0)))[1].add(nid)
    for bi, b in enumerate(blocks):
        if b.parent is None:
            grp(kit.section_of(secs, b.lines[0]))[2].append(bi)
    for a in (getattr(g, "access", None) or []) if access else ():
        if a.principal in g.nodes and a.store in g.nodes:
            i = kit.section_of(secs, a.line or est.get(a.store, 0))
            grp(i)[1] |= {a.principal, a.store}
            grp(i)[3].append(a)
    parts = []
    for i in sorted(groups):
        edges, nodes, bis, acc = groups[i]
        nodes |= {src for m, srcs in (drivers or {}).items() if m in nodes
                  for src in srcs if src in g.nodes}
        sub = replace(g, nodes={nid: n for nid, n in g.nodes.items() if nid in nodes},
                      edges=edges, access=acc)
        title = kit.Rule(kit.section_name(secs[i])) if i >= 0 else ""
        parts.append(_Part(title, sub, bis))
    if not parts:
        parts.append(_Part("", replace(g, nodes={}, edges=[], access=[]), []))
    return parts


def _frame_content(g, bi: int, eb: dict, draw, tags: dict | None = None,
                   wrap: int | None = None) -> "kit.Canvas":
    """What a block's frame holds: its own flows laid out (a branch: a ◇ decision
    node with each arm's label chip on the way to the arm's entry), then its
    nested blocks' frames (titled _frame_title). `draw(sub, wrap)` lays a graph
    out; `wrap`: the columns the content fits (None: natural), a nested frame
    FRAME_PAD fewer."""
    b = g.blocks[bi]
    kids = [ci for ci, c in enumerate(g.blocks) if c.parent == bi]
    nested = set()
    for ci in kids:
        nested |= set(g.blocks[ci].members)
    own = [g.edges[k] for k, owner in eb.items() if owner == bi]
    keep = {e.src for e in own} | {e.dst for e in own}
    keep |= set(b.members) - nested
    nodes = {nid: n for nid, n in g.nodes.items() if nid in keep}
    edges = list(own)
    if b.kind == "branch":
        dec = f"\0b{bi}"
        name = b.header if b.header else "branch"
        stands = {"key": (b.refs[0], None)} if b.refs else {}
        nodes = {dec: parse.Node(id=dec, name=name, kind=kit.DECISION, attrs=stands),
                 **nodes}
        refs = set(b.refs)
        edges = [replace(e, src=dec) if e.src in refs and e.key in b.after else e
                 for e in edges]
        for ai, (label, ids) in enumerate(b.arm_nodes):
            if not ids or ids[0] not in nodes:
                continue
            cid = f"\0a{bi}.{ai}"
            nodes[cid] = parse.Node(id=cid, name=label, kind=kit.CHIP, attrs={"arm": True})
            edges += [parse.Edge(src=dec, dst=cid, kind="arm"),
                      parse.Edge(src=cid, dst=ids[0], kind="arm")]
    sub = replace(g, nodes=nodes, edges=edges, blocks=[], access=[])
    own_cv = draw(sub, wrap) if nodes else kit.Canvas()
    inner = None if wrap is None else max(wrap - FRAME_PAD, 1)
    frames = [_framed(_frame_content(g, ci, eb, draw, tags, inner), _frame_title(g.blocks[ci], tags),
                      fit=wrap)
              for ci in kids]
    return _stack(own_cv, frames, wrap)


class _Title(list):
    """A frame's title runs: the block's title (`head` runs, cut to fit), then
    its tags (never cut)."""
    head: int = 0


def _title(head: list, tags: list) -> "_Title":
    out = _Title(head + tags)
    out.head = len(head)
    return out


def _frame_title(b, tags: dict | None) -> list:
    """A block frame's title runs, then its tags (the #N of a comment above the
    block's header, kit.block_note_key) — the frame is what the comment is about."""
    return _title(kit.block_title_runs(b), (tags or {}).get(kit.block_note_key(b), []))


def _framed(content: "kit.Canvas", title_runs: list, canvas=None,
            fit: int | None = None) -> "kit.Canvas":
    """A titled frame around a drawing: ╭╌ title ╌╌╮ / ╎ … ╎ / ╰╌╌╌╯ (light dashed).
    `canvas`: the Canvas class drawn on (the flow view's rounds its corners).
    `fit`: the frame's most columns — a longer title is cut, `loop @while …`,
    its tags (_Title) kept (a wider drawing is its caller's to fit)."""
    room = None if fit is None else max(fit - 6, 1)
    if room is not None and kit.row_len(title_runs) > room:
        k = getattr(title_runs, "head", len(title_runs))
        head, tail = title_runs[:k], title_runs[k:]
        cut = kit.clip(head, 0, max(room - kit.row_len(tail) - 1, 0))
        title_runs = cut + [("…", cut[-1][1] if cut else kit.FRAME_STYLE)] + tail
    tw = kit.row_len(title_runs)
    inner = max(content.w, tw + 2)
    w = inner + 4
    cv = (canvas or kit.Canvas)()
    cv.put(0, 0, "╭╌ ", kit.FRAME_STYLE)
    x = kit._put_runs(cv, 3, 0, title_runs)
    cv.put(x, 0, " " + "╌" * (w - 2 - x) + "╮", kit.FRAME_STYLE)
    for y in range(1, content.h + 1):
        cv.put(0, y, "╎", kit.FRAME_STYLE)
        cv.put(w - 1, y, "╎", kit.FRAME_STYLE)
    cv.blit(content, 2 + (inner - content.w) // 2, 1)
    cv.put(0, content.h + 1, "╰" + "╌" * (w - 2) + "╯", kit.FRAME_STYLE)
    return cv


FRAME_GAP = 2                                   # columns between frames in a row
FRAME_PAD = 4                                   # columns a frame adds around its content


def _stack(main: "kit.Canvas", frames: list, fit: int | None = None,
           canvas=None) -> "kit.Canvas":
    """main, with the frames in rows under it (left to right, wrapped at the
    wider of main and ISOLATED_WRAP, or at `fit` when that is narrower); main is
    centred over a wider frame row. `canvas`: as _framed's."""
    if not frames:
        return main
    wrap = max(main.w, ISOLATED_WRAP)
    if fit is not None:
        wrap = min(wrap, fit)
    placed, x, y, row_h, width = [], 0, 0, 0, 0
    for f in frames:
        if x and x + f.w > wrap:
            x, y, row_h = 0, y + row_h + 1, 0
        placed.append((f, x, y))
        width = max(width, x + f.w)
        x += f.w + FRAME_GAP
        row_h = max(row_h, f.h)
    out = (canvas or kit.Canvas)()
    out.blit(main, max(width - main.w, 0) // 2, 0)
    top = main.h + 1 if main.h else 0
    for f, fx, fy in placed:
        out.blit(f, fx, top + fy)
    return out


def sections(g, depth: int, title: str = "", level: int = 0, tags: dict | None = None,
             payloads: bool = False, scn=None, fit: int | None = None,
             marks: list | None = None, mods: bool = False, _secs=None, _level=None,
             _owner: Optional[str] = None, sim: Optional[SimLook] = None,
             checks: Optional["kit.CheckMarks"] = None, wrap: int | None = None,
             plan: Optional["kit.Plan"] = None, _shared: Optional[dict] = None,
             compact: bool = False):
    """Yield (title, graph, canvas) for the graph and its expansions up to depth.
    `scn`: the document's Scene (scene.build_scene; None: built without triggers
    or permissions) — what drives each machine draws as a dashed edge into it,
    the permission graph as dotted edges, an event it lands draws as edges
    emitter → destination, every edge in its wire's colour. `payloads` draws
    each flow's payload as a chip on its edge. With `fit` (columns) and `marks`
    (a list), a section wider than `fit` that has chips is laid out again with
    marker-letter chips — kept (and its payloads appended to marks) when that
    fits, or is at least a fifth narrower.

    A top-level graph with `--- sections ---` yields one part per section (its
    title a Rule); control blocks are drawn as titled frames under their part's
    flows. `mods` puts modifiers on chips (edges) and after labels (nodes).
    `sim` (sim_look over scn): a simulation frame drawn over every part —
    strokes, boxes and tokens (its badges come in `tags`). `checks`
    (kit.CheckMarks named as scn names things): each marked wire's stroke and
    marked box's border in its worst finding's style, over the sim's (the
    findings' numbers come in `tags`, check_tags). `wrap`: the columns each
    part is laid out to fit (layout's; a frame's content FRAME_PAD fewer).
    `plan` (kit.Plan): each drawing kept in the plan's next slot (layout's
    `keep`), for the next frame of a run. `compact`: one-row boxes (layout's).
    `_shared`: what every level reads off
    the one Scene, worked out once for the whole walk (a deep chain of
    expansions stays linear)."""
    if scn is None:
        scn = scene.build_scene(g, triggers=False, depth=depth)
    if _shared is None:
        _shared = {"first_line": {}}
    if "units" not in _shared:
        _shared["units"], _shared["edges"] = _scene_views(scn)
    own = _shared["units"].get(_owner) or replace(scn, wires=[])
    g = _landed(g, own, _owner)
    show = set(g.expansions) if level < depth else set()
    collapsed = set(g.expansions) - show
    eb = kit.edge_blocks(g)
    secs = (getattr(g, "sections", None) or []) if level == 0 else (_secs or [])
    calls = scene.self_calls(own, _owner)
    chips = _edge_chips(g, kit.chip_lists(own, payloads, mods, unit=_owner), payloads, mods)
    edge_scn = _shared["edges"]
    chipped = (payloads or mods) and any(any(kit.chip_parts(e, payloads, mods))
                                         and (e.src != e.dst or e.src in calls)
                                         for e in g.edges)
    if "drivers" not in _shared:
        _shared["drivers"] = _drivers(scn)
    drivers = _shared["drivers"] if g.role != "state" else None    # a machine has its own
    if "styles" not in _shared:
        styles = sim.styles if sim is not None else _wire_styles(scn)
        borders = {}
        if checks is not None:
            styles = {**styles, **{key: kit.check_mark_style(kit.check_worst(ms))
                                   for key, ms in checks.by_key().items()}}
            borders = {nid: kit.check_mark_style(kit.check_worst(ms))
                       for nid, ms in checks.nodes.items()}
        _shared["styles"] = styles, borders
    styles, borders = _shared["styles"]

    def draw_all(part, chip_marks, within):
        def draw(sub, fit):
            gc = with_chips(sub, payloads, edge_scn, chip_marks, mods, chips)
            return layout(gc, show, collapsed, tags, styles,
                          _self_calls(sub, calls, payloads, mods, chip_marks), sim, borders, fit,
                          kit.slot(plan), compact)
        main = draw(part.graph, within) if part.graph.nodes else kit.Canvas()
        inner = None if within is None else max(within - FRAME_PAD, 1)
        frames = [_framed(_frame_content(g, bi, eb, draw, tags, inner),
                          _frame_title(g.blocks[bi], tags), fit=within)
                  for bi in part.blocks]
        return _stack(main, frames, within)

    for part in graph_parts(g, level == 0, drivers, scn.options.access):
        letters = fit is not None and marks is not None and chipped
        # The natural layout: drawn, or only weighed for letters, when wrapping.
        cv = draw_all(part, None, None) if wrap is None or letters else None
        lettered = None
        if letters and cv.w > fit:
            trial = list(marks)
            marked = draw_all(part, trial, None)
            # Worth it when that fits, or saves at least a fifth of the width.
            if marked.w < cv.w and (marked.w <= fit or marked.w * 5 <= cv.w * 4):
                cv, lettered = marked, trial
        if wrap is not None:                    # the same chips, laid out to fit
            trial = list(marks) if lettered is not None else None
            cv = draw_all(part, trial, wrap)
            lettered = trial
        if lettered is not None:
            marks[:] = lettered
        yield part.title or title, part.graph, cv
    for nid in g.expansions:
        if nid in show:
            sub = g.expansions[nid]
            what = "state machine" if getattr(sub, "role", "") == "state" else ":= { … }"
            sub_title = f"{kit.node_label(g.nodes[nid])} {what}"
            first = _first_line(sub, _shared["first_line"])
            k = kit.section_of(secs, first) if first is not None else -1
            zoom = secs[k].level if k >= 0 and secs[k].level != "L1" else None
            if zoom and zoom != _level:         # the zoom level it is written at
                sub_title = f"{zoom} · {sub_title}"
            if title and not isinstance(title, kit.Rule):
                sub_title = f"{title}{kit.TITLE_STEP}{sub_title}"
            if getattr(sub, "role", "") == "state":
                sub = scene.with_trigger_sources(edge_scn, sub, nid)
            yield from sections(sub, depth, sub_title, level + 1, tags, payloads, scn,
                                fit, marks, mods, secs, zoom or _level, nid, sim, checks, wrap,
                                plan, _shared, compact)


def _scene_views(scn) -> tuple:
    """The Scene cut down for what one level of `sections` reads, so a level
    scans only its own wires: ({unit owner: the Scene with only the wires that
    unit's self-calls and chips read — its own, and each emit wire with a leg in
    it, in wire order}, the Scene with only the driver and access wires — what
    with_chips and scene.with_trigger_sources read). Same answers as the whole
    Scene: each reader filters to these wires itself."""
    units: dict = {}
    for w in scn.wires:
        owners = {w.owner}
        if w.role == "emit":
            owners |= {leg.owner for leg in w.legs}
        for owner in owners:
            units.setdefault(owner, []).append(w)
    edges = [w for w in scn.wires
             if w.role == "access" or (w.machine is not None and w.role in ("trigger", "emit"))]
    return ({owner: replace(scn, wires=ws) for owner, ws in units.items()},
            replace(scn, wires=edges))


def _first_line(g, memo: dict) -> Optional[int]:
    """The earliest line any edge of g or of its expansions (and theirs) is
    written on, or None — each graph's answer kept in `memo` (by id), so a walk
    down a chain of expansions reads every graph once. Iterative: a chain
    thousands of levels deep needs no recursion."""
    stack = [(g, False)]
    while stack:
        cur, done = stack.pop()
        if id(cur) in memo:
            continue
        subs = list(cur.expansions.values())
        if not done:
            stack.append((cur, True))
            stack += [(s, False) for s in subs if id(s) not in memo]
            continue
        lines = [e.line for e in cur.edges if e.line]
        lines += [memo[id(s)] for s in subs if memo.get(id(s)) is not None]
        memo[id(cur)] = min(lines) if lines else None
    return memo[id(g)]


def _drivers(scn) -> dict:
    """{machine id: [node id]}: what drives each machine (scene.driver_wires) —
    the event of each trigger wire, the emitter of each landed event a trigger
    delivers — in wire order, each once."""
    out = {}
    for w in scene.driver_wires(scn):
        out.setdefault(w.machine, {})[w.src] = None
    return {m: list(srcs) for m, srcs in out.items()}


def _landed(g, scn, owner: Optional[str]):
    """g (the graph of the unit `owner`) as drawn with the events the Scene lands:
    their boxes and edges gone; an edge emitter → destination for each of the
    unit's emit wires a flow delivers (one per key, its legs' payloads and
    modifiers on it). What drives a machine is added by
    scene.with_trigger_sources. No landed events: g itself."""
    if not scn.collapsed:
        return g
    gone = scn.collapsed
    nodes = {nid: n for nid, n in g.nodes.items() if nid not in gone}
    edges = [e for e in g.edges if e.src not in gone and e.dst not in gone]
    flows = {w.key: w for w in scn.wires
             if w.role == "emit" and w.owner == owner and w.legs[1].role == "flow"}
    for w in flows.values():
        payload = " · ".join(leg.payload for leg in w.legs if leg.payload) or None
        edges.append(parse.Edge(src=w.src, dst=w.dst, kind=w.kind, payload=payload,
                                src_path=w.paths[0], dst_path=w.paths[1],
                                mods=[m for leg in w.legs for m in leg.mods], line=w.line))
    return replace(g, nodes=nodes, edges=edges)


def _wire_styles(scn) -> dict:
    """{wire key: stroke style} per the colour policy (kit.wire_style), the
    first wire of a key winning."""
    out = {}
    for w in scn.wires:
        out.setdefault(w.key, kit.wire_style(w))
    return out


def _landed_tags(scn) -> dict:
    """{key: runs}: each landed event's name beside the head of the edges that
    carry it, in the event colour — keyed by the emit wire, and by emitter ⇢
    machine for a trigger-delivered one (the overview's edge)."""
    names = {}
    for w in scn.wires:
        if w.role != "emit":
            continue
        keys = [w.key]
        if w.machine is not None:
            keys.append((w.src, w.machine, "trigger"))
        for key in keys:
            names.setdefault(key, {})[w.via] = None
    style = (kit.colour_of("kinds-event"), None, False)
    return {key: [(" · ".join(kit.node_label(scn.nodes[ev].node) for ev in evs), style)]
            for key, evs in names.items()}


# ---------------------------------------------------------------------------
# Simulation overlay — a sim Frame (sigil.model.sim, projected onto the Scene this
# drawing is built from: sim.project) drawn over the graph (sim.md §7): each
# stroke by its wire's state (kit.wire_style), tokens on the edges' cells,
# boxes by their node's status with badges (… ✕ ×n ↻k), a drawn state
# machine's current state led by ◉ (a machine not drawn: `◉ State` after its
# owner). Badges are padded to a slot (badge_slots, worked out once per trace:
# _trace_slots) so a box keeps its width from frame to frame and the layout
# holds still while a run plays. sim_focus finds a frame's action in the
# finished drawing: a probe drawing marks its tokens' and active boxes' styles
# (_Probe), and the marked cells are read back out of the rows.
# ---------------------------------------------------------------------------

_STATE_RANK = {"inactive": 0, "trail": 1, "active": 2, "failed": 3}
_STATUS_LOOK = {"active": "active", "waiting": "plain", "visited": "plain",
                "opaque": "plain", "failed": "failed", "cancelled": "muted"}
TOKEN_MARK = {"out": "●", "back": "○", "failed": "✕", "cancelled": "⊘"}


class SimLook(NamedTuple):
    """One sim frame as the graph view draws it (sim_look)."""
    styles: dict    # wire key → stroke style (the state of its busiest wire)
    states: dict    # wire key → "active" | "trail" | "inactive" | "failed"
    tokens: tuple   # _Token, task order (a later one drawn over an earlier)
    looks: dict     # node id → "active" | "plain" | "failed" | "muted"
    badges: dict    # node id → runs after its label, padded to its slot
    lead: dict      # node id → runs before its label: a drawn machine's ◉ slot
    probe: frozenset = frozenset()  # node ids whose borders are _Probe styles (sim_focus)


_Probe = kit.Probe          # (kept under its old name: tests and callers use it)


class _Token(NamedTuple):
    ident: tuple    # the wire it travels (a view ident)
    at: float       # 0 … 1 from the wire's source to its destination
    mark: str
    style: tuple


class _BoxLook(NamedTuple):
    """A box's styles under a sim frame (_box_look)."""
    border: tuple
    text: tuple
    runs: Optional[list]    # the label as one run in the look's colour (None: its kind's runs)
    bold: bool              # the kind's runs bold


class _SelfSpots(NamedTuple):
    """Where a self-call's token sits in one drawing."""
    stubs: dict     # self-call wire ident → its stub's source-mark cell
    marks: dict     # node id → the cell of its box's self mark (↺ ↻ ⇱)


class _Route(NamedTuple):
    """One drawn chain as a token travels it (_Trace.route)."""
    src: str
    dst: str
    kind: str
    cells: list     # source → destination


class _Stage(NamedTuple):
    """What of a Scene a frame's badges and leads are read against (_stage)."""
    nodes: dict     # node id → core.graph.Node, over the document and every expansion
    machines: dict  # owner id → its drawn state machine's node ids


def _stage(scn) -> _Stage:
    nodes = {nid: n for cur in kit._walk(scn.graph) for nid, n in cur.nodes.items()}
    machines = {u.owner: list(u.graph.nodes) for u in scn.units
                if getattr(u.graph, "role", "") == "state"}
    return _Stage(nodes, machines)


def wire_state(frame, ident: tuple) -> str:
    """A wire's state in a frame: "failed" (a route taken, a call that
    failed), "active" (lit), "trail" (taken before), else "inactive"."""
    if ident in frame.failed:
        return "failed"
    if ident in frame.lit:
        return "active"
    return "trail" if ident in frame.taken else "inactive"


def _key_states(scn, frame) -> dict:
    """{wire key: (state, the key's first wire)}: a key drawn as one stroke
    takes the busiest state of its wires."""
    out = {}
    for w in scn.wires:
        st = wire_state(frame, w.ident)
        if w.key not in out:
            out[w.key] = (st, w)
        elif _STATE_RANK[st] > _STATE_RANK[out[w.key][0]]:
            out[w.key] = (st, out[w.key][1])
    return out


def _token(tok, w, overlap: bool = False) -> _Token:
    """A frame's token (sim.Token) as drawn on the wire w (sim.md §7.1): ● out
    in the wire's colour + bold, ○ a return in the produces role (`=>`'s) +
    bold, a fallback return ○ muted produces, ✕ a failed attempt or route in
    edges.fail, a cancelled token ⊘ muted wire colour (the tree's mark too).
    `overlap` (more than one episode runs): ● and ○ become the token's episode
    number in its run colour (kit.episode_glyph)."""
    mark, style = kit.episode_glyph(tok, *_token_glyph(tok, w), overlap)
    return _Token(w.ident, tok.at, mark, style)


def _token_glyph(tok, w) -> tuple:
    """(mark, style) of a token on the wire w, one episode running (_token)."""
    if tok.state == "failed":
        return TOKEN_MARK["failed"], kit.wire_style(w, "failed")
    if tok.state == "cancelled":
        return TOKEN_MARK["cancelled"], kit.wire_style(w, "inactive")
    produces = kit.edge_style("=>")[0]
    if tok.state == "fallback":
        return TOKEN_MARK["back"], (kit.muted(produces), None, False)
    if tok.dir == "back":
        return TOKEN_MARK["back"], (produces, None, True)
    return TOKEN_MARK["out"], kit.wire_style(w, "active")


def _badge_runs(frame, nid: str, stage: _Stage) -> list:
    """The runs after a node's label in a frame: `…` waiting, `✕` failed,
    `×n` instances (n ≠ 1), `↻k` recursion depth, and `◉ State` for the
    current state of its machine when the drawing does not show the machine."""
    n = stage.nodes.get(nid)
    colour = (kit.kind_color(n.kind) if n is not None else kit.GREY["light"], None, False)
    runs = []
    status = frame.nodes.get(nid)
    if status == "waiting":
        runs.append((" …", colour))
    elif status == "failed":
        runs.append((" ✕", (kit.colour_of("edges-fail"), None, True)))
    count = frame.instances.get(nid)
    if count is not None and count != 1:
        runs.append((f" ×{count}", colour))
    if frame.depth.get(nid, 0) > 1:
        runs.append((f" ↻{frame.depth[nid]}", colour))
    state = frame.machines.get(nid)
    if state is not None and nid not in stage.machines:
        sn = stage.nodes.get(state)
        name = kit.node_label(sn) if sn is not None else state
        runs.append((f" ◉ {name}", (kit.kind_color("state"), None, True)))
    return runs


def _badged(frame, nodes) -> set:
    """The ids of `nodes` (a Scene's) that carry a badge in frame (_badge_runs):
    those it has waiting or failed, as other than one instance, deeper than one
    call, or in a machine state — any other node's badge runs are empty."""
    named = ({nid for nid, st in frame.nodes.items() if st in ("waiting", "failed")}
             | {nid for nid, n in frame.instances.items() if n != 1}
             | {nid for nid, k in frame.depth.items() if k > 1} | set(frame.machines))
    return {nid for nid in named if nid in nodes}


def badge_slots(trace) -> dict:
    """{node id: the widest of its badges over the trace's frames}: the columns
    sim_look pads each node's badges to. `trace` projected onto the drawing's
    Scene (sim.project; trace.scene is that Scene). Pure."""
    stage = _stage(trace.scene)
    out = {}
    for f in trace.frames:
        for nid in _badged(f, trace.scene.nodes):
            n = kit.row_len(_badge_runs(f, nid, stage))
            if n > out.get(nid, 0):
                out[nid] = n
    return out


_SLOTS_KEPT = 8
_slots_memo: list = []      # (trace, its badge_slots), most recent last


def _trace_slots(trace) -> dict:
    """badge_slots(trace), worked out once per trace object: a run plays frame
    after frame of one trace, and the slots of a long run take a while. The
    memo holds the last _SLOTS_KEPT traces (by identity — a Trace holds dicts,
    so it cannot be hashed); it is this module's only mutable state."""
    for kept, slots in _slots_memo:
        if kept is trace:
            return slots
    slots = badge_slots(trace)
    _slots_memo.append((trace, slots))
    del _slots_memo[:-_SLOTS_KEPT]
    return slots


def _node_looks(scn, frame, stage: _Stage) -> dict:
    """{node id: look}: by its status (never touched: muted); a drawn machine's
    current state "active", its other states muted."""
    looks = {nid: _STATUS_LOOK.get(frame.nodes.get(nid), "muted") for nid in scn.nodes}
    for owner, states in stage.machines.items():
        current = frame.machines.get(owner)
        for nid in states:
            looks[nid] = "active" if nid == current else "muted"
    return looks


def _leads(frame, stage: _Stage) -> dict:
    """{node id: runs}: `◉ ` before a drawn machine's current state, a blank
    slot as wide before each of its other states."""
    out = {}
    for owner, states in stage.machines.items():
        current = frame.machines.get(owner)
        for nid in states:
            out[nid] = ([("◉ ", (kit.kind_color("state"), None, True))] if nid == current
                        else [("  ", None)])
    return out


def sim_look(scn, frame, slots: dict | None = None, probe: bool = False) -> SimLook:
    """A sim Frame as the graph view draws it over `scn`, the Scene the frame's
    idents name (sim.project onto a Scene built like the drawing's). `slots`
    (badge_slots): each node's badges padded to its slot, so the layout holds
    still across frames; None: unpadded. `probe`: the tokens' styles and the
    borders of the boxes the frame has active are _Probe, for sim_focus."""
    stage = _stage(scn)
    keyed = _key_states(scn, frame)
    by_ident = {w.ident: w for w in scn.wires}
    overlap = len(frame.episodes) > 1
    tokens = tuple(_token(tok, by_ident[tok.wire], overlap) for tok in frame.tokens
                   if tok.wire in by_ident)
    if probe:
        tokens = tuple(tok._replace(style=_Probe(tok.style)) for tok in tokens)
    badges = {}
    wanted = set(slots or ()) | _badged(frame, scn.nodes)
    for nid in (nid for nid in scn.nodes if nid in wanted):
        runs = _badge_runs(frame, nid, stage)
        pad = (slots or {}).get(nid, 0) - kit.row_len(runs)
        runs += [(" " * pad, None)] if pad > 0 else []
        if runs:
            badges[nid] = runs
    return SimLook({key: kit.wire_style(w, st) for key, (st, w) in keyed.items()},
                   {key: st for key, (st, _w) in keyed.items()}, tokens,
                   _node_looks(scn, frame, stage), badges, _leads(frame, stage),
                   frozenset(nid for nid, st in frame.nodes.items() if st == "active")
                   if probe else frozenset())


def _box_look(n, sim: SimLook) -> Optional[_BoxLook]:
    """A box's styles under a sim frame, None for its kind's own: active as
    drawn; plain (visited, waiting, opaque) its colours, the label not bold;
    failed in edges.fail; muted (never touched, cancelled; a chip of a wire
    not taken). Join bars, branch decisions and arm chips keep their look."""
    if n.kind == kit.CHIP:
        key = n.attrs.get("key")
        look = "muted" if key is not None and sim.states.get(key) == "inactive" else "active"
    elif n.kind in (kit.JOIN, kit.DECISION):
        look = "active"
    else:
        look = sim.looks.get(n.id, "muted")
    if look == "active":
        return None
    border, text = kit.node_styles(n)
    if look == "plain":
        return _BoxLook(border, text, None, False)
    if look == "failed":
        st = (kit.colour_of("edges-fail"), None, True)
        return _BoxLook(st, st, [(kit.node_label(n), st)], True)
    st = (kit.muted(border[0]), None, False)
    return _BoxLook(st, st, [(kit.node_label(n), st)], False)


def _unkeyed_style(kind: str, muted: bool) -> tuple:
    """The style of an edge no wire key styles: its arrow's, muted under a sim
    frame (a wire the Scene does not name never carries a token)."""
    style = kit.edge_style(kind)
    return (kit.muted(style[0]), None, False) if muted else style


def _route_cells(routes: list, key: tuple) -> list:
    """The cells a token on the wire key = (src, dst, kind) travels, source to
    destination: the drawn chains of its kind from src to dst, through the
    chips and join bars standing in between (ids starting "\\0"); [] when
    this drawing does not draw it."""
    src, dst, kind = key

    def walk(at, seen):
        for r in routes:
            if r.src != at or r.kind != kind or r.dst in seen:
                continue
            if r.dst == dst:
                return r.cells
            if r.dst.startswith("\0"):
                rest = walk(r.dst, seen | {r.dst})
                if rest:
                    return r.cells + rest
        return []

    return walk(src, {src})


def _token_cell(tok: _Token, routes: list, spots: _SelfSpots):
    """The cell a token sits on: a self-call's on its stub's source mark (else
    its box's self mark); any other at the route cell nearest `at` of the way
    (the head cell at 1, the tail cell at 0); None when not drawn here."""
    if tok.ident in spots.stubs:
        return spots.stubs[tok.ident]
    src, dst, kind = tok.ident[:3]
    if src == dst:
        return spots.marks.get(src)
    cells = _route_cells(routes, (src, dst, kind))
    return cells[round(tok.at * (len(cells) - 1))] if cells else None


def _draw_tokens(cv: kit.Canvas, tokens, routes: list, spots: _SelfSpots) -> None:
    """A frame's tokens over the drawing, in task order (a later task's token
    wins a shared cell)."""
    for tok in tokens:
        cell = _token_cell(tok, routes, spots)
        if cell is not None:
            cv.put(cell[0], cell[1], tok.mark, tok.style)


def trigger_lines(g):
    """`<Paid> ⇢ {Order}: Open → Settled` for each event wired to a transition."""
    nodes = {}
    for cur in kit._walk(g):
        nodes.update(cur.nodes)

    def lab(nid):
        return kit.node_label(nodes[nid]) if nid in nodes else nid

    return [f"  {lab(t.event)} ⇢ {lab(t.owner)}: {lab(t.src)} → {lab(t.dst)}"
            for t in getattr(g, "triggers", [])]


def payload_lines(g):
    return [f"  {kit.edge_text(g, e)} : {e.payload}" for e in g.edges if e.payload]


def all_payload_lines(g):
    return [line for cur in kit._walk(g) for line in payload_lines(cur)]


def compose(g, depth: int, payloads: bool, notes: str = "off", triggers: bool = True,
            width: int | None = None, access: bool = False, mods: bool = False,
            events: str = "nodes", trace=None, tick: int = 0, checks=None,
            memo: Optional["kit.FrameMemo"] = None, boxes: str = "auto",
            rows: int | None = None):
    """The whole drawing as rows of (text, style) runs (a Rows: `compact` says
    whether its boxes are one-row ones), plus its width. Each
    section's canvas is centred within the widest section. `payloads` draws each
    flow's payload as a chip on its edge; `triggers` wires each event to the owner
    of the state machine it drives (and lists the transitions below). Notes (any
    mode but "off") tag commented boxes `#N` and list the notes below.

    `width`: the columns to fit (None: draw at the natural width). When the
    drawing is wider, it is rearranged — never squashed — by a ladder, each
    step taken only when the one before still doesn't fit: (a) a section too
    wide because of its payload chips draws each chip as a marker letter
    (┆ a ┆) with the payload beside its letter in a panel at the bottom-right;
    (a2) with `boxes` "auto", every box drawn as one row (compact boxes: the
    label alone, its brackets carrying its shape — layout's `compact`);
    (b) every section laid out again to fit (layout's `wrap`), with compact
    boxes under auto: a layer too wide wraps onto the layers below it, rows
    and frames kept inside the width;
    (c) a row still too wide (a box wider than the width, or more edges passing
    a layer than it holds) leaves a hint under the drawing (kit.wide_hint).
    `boxes` (BOXES): auto also compacts a drawing that fits the width but is
    taller than `rows` (the pane's height; None: any height fits) — the only
    step a natural (width None) drawing takes; full never compacts, compact
    always does.
    Block notes move to a panel at the top-left, inline notes to one at the
    bottom-right; panels go into empty corners of the drawing when one is big
    enough.

    `--- sections ---` split the drawing into parts under divider rules; control
    blocks are titled frames under their part's flows; joined endpoints fork
    from / meet at a join bar. `access`: the permission graph (dotted edges
    principal → store headed r / w / b, a store badged `1w` / `Nw` writers).
    `mods`: modifier chips on edges (with the payload) and after node labels.
    `events`: "nodes" draws an event as a box; "land" draws a pass-through
    event where it lands — no box, each emitter → destination edge in the event
    colour with the event's name beside its head (scene.land_events). Every
    edge takes its wire's colour (the Scene's colour policy).

    `trace`, `tick`: a simulation run (sigil.model.sim) drawn over the graph at frame
    `tick`; see sim_look. The trace must be named as this drawing's Scene:
    sim.project(trace, scene.build_scene(g, events=events, triggers=triggers,
    access=access, depth=depth)). Each box's badges are padded to their widest
    over the trace (badge_slots, worked out once per trace), so the layout
    holds still from frame to frame.

    `checks` (kit.CheckMarks, named as that same Scene names things): the
    checks overlay — a marked box's border and a marked wire's stroke in its
    worst finding's style (ui.error / ui.warn; an acknowledged one muted), each
    finding's number (`▲1`, `◆2`, `✓3`) after the box's label or beside the
    wire's head; None: no overlay.

    `memo` (kit.FrameMemo): kept by a caller drawing a run frame after frame —
    the drawing is laid out once and each frame repaints what changed (the
    same rows as without it); None: drawn from scratch."""
    return _compose(g, depth, payloads, notes, triggers, width, access, mods, events,
                    trace, tick, probe=False, checks=checks, memo=memo, boxes=boxes,
                    max_rows=rows)


BOXES = ("auto", "compact", "full")     # --boxes, in the order key b cycles them


class Rows(list):
    """A graph drawing's rows; `compact`: drawn with one-row boxes."""
    compact = False


def compact_drawn(rows) -> bool:
    """Whether compose drew `rows` with compact (one-row) boxes."""
    return bool(getattr(rows, "compact", False))


def sim_focus(g, depth: int, payloads: bool, notes: str = "off", triggers: bool = True,
              width: int | None = None, access: bool = False, mods: bool = False,
              events: str = "nodes", trace=None, tick: int = 0,
              memo: Optional["kit.FrameMemo"] = None, boxes: str = "auto",
              rows: int | None = None):
    """(x, y, w, h): the cells of compose's rows (same arguments) that frame
    `tick` of `trace` acts in — its tokens and its active boxes; None without a
    trace, or when the frame has nothing drawn in motion. Draws the frame once
    more, as a probe (sim_look's `probe`; `memo` as compose's)."""
    if trace is None:
        return None
    drawn, _w = _compose(g, depth, payloads, notes, triggers, width, access, mods, events,
                         trace, tick, probe=True, memo=memo, boxes=boxes, max_rows=rows)
    return _probed_box(drawn)


_probed_box = kit.probed_box


@kit.bounded("graph")
def _compose(g, depth, payloads, notes, triggers, width, access, mods, events,
             trace, tick, probe: bool, checks=None, memo=None, boxes="auto", max_rows=None):
    """compose, with the frame's tokens and active boxes in _Probe styles when
    `probe` (sim_focus)."""
    if boxes not in BOXES:
        raise ValueError(f"boxes must be one of {', '.join(BOXES)}, not {boxes!r}")
    plan = (memo.plan(("graph", depth, payloads, notes, triggers, width, access, mods, events,
                       probe, boxes, max_rows), (g, trace, checks))
            if memo is not None else None)
    scn = kit.held(plan, "scene", lambda: scene.build_scene(g, events=events, triggers=triggers,
                                                            access=access, depth=depth))
    idx = scn.notes if notes != "off" else {}
    tags = dict(kit.held(plan, "tags", lambda: _tags(scn, notes != "off", mods)))
    look = (sim_look(scn, trace.frames[tick], _trace_slots(trace), probe)
            if trace is not None else None)
    for nid, runs in (look.badges if look else {}).items():
        tags[nid] = tags.get(nid, []) + runs
    if checks is not None:
        for at, runs in kit.held(plan, "check tags", lambda: check_tags(checks)).items():
            tags[at] = tags.get(at, []) + runs
    compact = boxes == "compact"

    def drawn(**kw):
        parts = list(sections(g, depth, tags=tags, payloads=payloads, scn=scn, mods=mods,
                              sim=look, checks=checks, plan=plan, compact=compact, **kw))
        return _section_rows(parts, width)

    def whole(rows, drawing_w):
        natural = rows + ([[], kit.section_rule("notes"), []] + kit.note_rows(idx) if idx else [])
        return natural, max([drawing_w] + [kit.row_len(r) for r in natural])

    def done(rows, w):
        out = Rows(rows)
        out.compact = compact
        return out, w

    rows, drawing_w = drawn()
    natural, natural_w = whole(rows, drawing_w)
    fits = width is None or natural_w <= width
    if fits and boxes == "auto" and max_rows is not None and len(natural) > max_rows:
        compact = True                                              # too tall only
        rows, drawing_w = drawn()
        natural, natural_w = whole(rows, drawing_w)
    if fits:
        return done(kit.stretch_rules(natural, natural_w), natural_w)

    marks = []
    chipped = payloads or mods
    lettered = chipped and drawing_w > width
    if lettered:                                                    # (a)
        rows, drawing_w = drawn(fit=width, marks=marks)
    if drawing_w > width and boxes == "auto" and not compact:      # (a2)
        compact = True
        marks = []
        rows, drawing_w = drawn(fit=width, marks=marks) if lettered else drawn()
        if drawing_w <= width and not lettered:
            natural, natural_w = whole(rows, drawing_w)
            if natural_w <= width:
                return done(kit.stretch_rules(natural, natural_w), natural_w)
    if drawing_w > width:                                           # (b)
        marks = []
        rows, drawing_w = drawn(fit=width if chipped else None,
                                marks=marks if chipped else None, wrap=width)
    listed = sorted(e for entries in idx.values() for e in entries)
    block = [([(kit.note_label(num), kit.NOTE_STYLE[kind])], [(text, kind)])
             for num, text, kind, _e in listed if kind == "block"]
    side = ([(kit._chip_marker(letter), [(text, "code")]) for letter, text in marks]
            + [([(f"#{num}", kit.NOTE_STYLE[kind])], [(text, kind)])
               for num, text, kind, _e in listed if kind != "block"])
    if block:
        rows = kit._fit_panel(rows, lambda tw, most=None: kit._panel_rows(block, tw, most), width, "tl", kit.CALLOUT_MAX)
    if side:
        rows = kit._fit_panel(rows, lambda tw, most=None: kit._panel_rows(side, tw, most), width, "br", kit.CALLOUT_MAX)
    w = max([0] + [kit.row_len(r) for r in rows if not isinstance(r, kit.RuleRow)])
    if drawing_w > width:                                           # (c)
        rows = list(rows) + [[]] + kit.wide_hint("graph", "a row", drawing_w, width)
    return done(kit.stretch_rules(rows, w), max([w] + [kit.row_len(r) for r in rows]))


def _tags(scn, notes: bool, mods: bool) -> dict:
    """The runs after a box's label (node id) and beside an edge's head (wire
    key): `⇱` on the far node of an external op call (SceneNode.external), #N
    note tags (notes), then a node's modifiers (mods) and a store's writer
    badges (the Scene's, with the access option); `↩` on the `=>` edge a
    self-call returns along (Wire.returns_of), a landed event's name, a
    qualified path's prefix (`[Bullet]/`, _path_tags), then the #N of the
    inline notes about its edge's line; a qualified source path's
    `from [Bullet]/` beside its tail (key tail_key(wire key)). A control
    block's notes tag its frame's title (key kit.block_note_key); the document's are only listed."""
    tags = {nid: [(" ⇱", kit.SYNTAX["operator"])] for nid, sn in scn.nodes.items()
            if sn.external}
    note_runs = {}
    if notes:
        for nid, sn in scn.nodes.items():
            if kit.node_notes(sn.notes):
                tags[nid] = tags.get(nid, []) + kit.note_tag_runs(kit.node_notes(sn.notes))
        for key, entries in scn.notes.items():       # a block's: on its frame's title
            if key.startswith(kit.BLOCK_NOTE) and kit.node_notes(entries):
                tags[key] = kit.note_tag_runs(kit.node_notes(entries))
        for key, notes_ in scene.wire_notes(scn).items():
            if isinstance(key, tuple):               # an inline note rides its flow's edge
                note_runs[key] = [(" ".join(f"#{num}" for num, _t in notes_),
                                   kit.NOTE_STYLE["inline"])]
    for nid, text in (_node_mods(scn.graph) if mods else {}).items():
        tags[nid] = tags.get(nid, []) + [(" ", None)] + kit.mod_runs(text)
    for nid, sn in scn.nodes.items():
        if sn.badges:
            tags[nid] = tags.get(nid, []) + [(" " + badge, (kit.EDGE_COLOR["access"], None, True))
                                             for badge in sn.badges]
    heads = [_return_tags(scn), _landed_tags(scn), _path_tags(scn), note_runs]
    for key in set().union(*heads):
        parts = [h[key] for h in heads if key in h]
        tags[key] = [run for k, runs in enumerate(parts) for run in [(" ", None)][:k] + runs]
    tags.update(_path_tags(scn, 0))
    return tags


def check_tags(checks) -> dict:
    """{node id / wire key: runs}: the numbers of the findings marked on each
    box (after its label) and each stroke (beside its head), kit.check_runs."""
    out = {nid: kit.check_runs(ms) for nid, ms in checks.nodes.items()}
    out.update({key: kit.check_runs(ms) for key, ms in checks.by_key().items()})
    return out


def _return_tags(scn) -> dict:
    """{key: runs}: `↩` beside the head of each `=>` edge that carries a
    self-call's return (`[S] -> plan() => {Plan}`, Wire.returns_of), in the
    operator colour like the call marks."""
    return {w.key: [("↩", kit.SYNTAX["operator"])] for w in scn.wires
            if w.returns_of is not None}


TAIL = "\0tail"


def tail_key(key) -> tuple:
    """The tags key of what sits beside a wire's tail (its source end)."""
    return (TAIL,) + tuple(key)


def _path_tags(scn, side: int = 1) -> dict:
    """{key: runs}: the qualifying path of a flow into a qualified path
    (`[Homing] -> [Bullet]/{Transform}`, Wire.paths) beside its head — the
    path's leading glyphs and their slashes (`[Bullet]/`), since the graph has
    one box per name and the edge would read as reaching every `{Transform}`.
    A path name with no node of its own shows bare (`Bullet/`). side 0: a flow
    out of a qualified path (`[Bullet]/{Transform} -> [Render]`), keyed
    tail_key(key) and written `from [Bullet]/` (it may end up beside the head,
    and in the flow view it is text on the wire)."""
    labels = {}
    for sn in scn.nodes.values():
        labels.setdefault(sn.node.name, kit.node_label(sn.node))
    out = {}
    for w in scn.wires:
        path = w.paths[side]
        key = w.key if side else tail_key(w.key)
        if path and len(path) > 1 and key not in out:
            text = "".join(labels.get(name, name) + "/" for name in path[:-1])
            out[key] = [("from " + text if not side else text, kit.LABEL_STYLE)]
    return out


def _node_mods(g) -> dict:
    """{node id: modifiers text} from the first place each node is written with
    modifiers, over g and its expansions."""
    out = {}
    for cur in kit._walk(g):
        for nid, n in cur.nodes.items():
            text = kit.mods_text(n.mods)
            if text:
                out.setdefault(nid, text)
    return out


COLUMN_GAP = 4        # blank columns between two columns of sections


def _section_rows(parts, fit: int | None = None):
    """The sections' canvases as rows under their titles, and that width. A
    Rule title (a `--- section ---`) is a divider across its column:
    `── L2 · Payments ─────`. fit: a title is cut to it (kit.fit_title), so a
    title never widens a drawing past it; and when sections fit side by side
    in it, they are laid in columns (in order, down each column), the
    shortest such layout, so a wide window is used rather than left blank."""
    if fit is not None:
        parts = [(kit.fit_title(t, fit - 6) if t else t, sg, cv) for t, sg, cv in parts]
    cells = [(t, list(cv.rows()), cv.w, max(cv.w, kit.cell_width(t) + 6 if t else 0))
             for t, _sg, cv in parts]
    runs = _columns([(len(rows) + (3 if t else 0), w) for t, rows, _cw, w in cells], fit)
    if len(runs) == 1:
        return _column(cells)
    columns = [_column(cells[a:b]) for a, b in runs]
    columns = [(rows[next((i for i, r in enumerate(rows) if r), 0):], w)   # every column from the top row
               for rows, w in columns]
    height = max(len(rows) for rows, _w in columns)
    out = []
    for y in range(height):
        row, at = [], 0
        for k, (rows, w) in enumerate(columns):
            cell = list(rows[y]) if y < len(rows) else []
            if cell:
                row += ([(" " * at, None)] if at else []) + cell
                at = w - kit.row_len(cell)
            else:
                at += w
            at += COLUMN_GAP if k < len(columns) - 1 else 0
        out.append(row)
    return out, sum(w for _r, w in columns) + COLUMN_GAP * (len(columns) - 1)


def _column(cells):
    """(title, rows, canvas width, width) cells stacked, each centred within the
    widest, under their titles, the rules run out to that width; and that width."""
    width = max([w for _t, _r, _cw, w in cells] + [0])
    rows = []
    for title, body, cw, _w in cells:
        if isinstance(title, kit.Rule):
            rows += ([[]] if rows else []) + [kit.section_rule(title, width), []]
        elif title:
            rows += [[], kit.section_rule(title, width), []]
        pad = (width - cw) // 2
        for row in body:
            rows.append(([(" " * pad, None)] if pad and row else []) + row)
    return kit.stretch_rules(rows, width), width


def _columns(sizes, fit: int | None) -> list:
    """How (height, width) sections split, in order, into columns that fit side
    by side in `fit` columns: [(start, end), …] for the lowest tallest column
    (fewer columns on a tie). One column when nothing narrower fits.

    A column cap `top` fills each column greedily, in order; the split only
    changes where a column could take the next section, so the caps tried are
    the tallest section, then each next such height — the lowest cap that
    fits, not every sum of a run of sections."""
    n = len(sizes)
    whole = [(0, n)]
    if fit is None or n < 2:
        return whole
    # Each cap's greedy split is found by bisection over the running heights and
    # its width by a range-maximum table, so a cap costs O(columns · log n), not
    # O(n): a long run of sections (a deep chain of expansions) stays near linear.
    sums = list(itertools.accumulate((h for h, _w in sizes), initial=0))
    widest = _range_max([w for _h, w in sizes])
    top = max(h for h, _w in sizes)
    while True:
        runs, a = [], 0
        while a < n:
            e = min(max(bisect.bisect_right(sums, sums[a] + top) - 1, a + 1), n)
            runs.append((a, e, sums[e] - sums[a]))
            a = e
        if len(runs) == 1:
            return whole
        wide = sum(widest(s, e) for s, e, _h in runs) + COLUMN_GAP * (len(runs) - 1)
        if wide <= fit:
            return [(s, e) for s, e, _h in runs]
        top = min(h + sizes[e][0] for _s, e, h in runs[:-1])  # a column takes its next


def _range_max(values: list):
    """max(values[s:e]) for any 0 <= s < e <= len(values), each in O(1) after an
    O(n log n) table (a sparse table of maxima over power-of-two spans)."""
    table = [list(values)]
    span = 1
    while 2 * span <= len(values):
        prev = table[-1]
        table.append([max(prev[i], prev[i + span]) for i in range(len(prev) - span)])
        span *= 2

    def widest(s: int, e: int) -> int:
        k = (e - s).bit_length() - 1
        row = table[k]
        return max(row[s], row[e - (1 << k)])
    return widest


def compact_legend(lead: bool = True) -> list:
    """The legend row of compact (one-row) boxes: what their labels carry
    that a border would — `~` mutable, `*` stream, `‹N›` a role, `⟨state⟩`,
    ▸ / ▾ an expansion collapsed / shown. `lead`: the row's own `compact
    boxes:` heading (--once prints it alone under the drawing)."""
    dim, mid = (kit.GREY["dim"], None, False), (kit.GREY["mid"], None, False)
    box = (kit.GREY["light"], None, False)
    row = [("compact boxes: ", dim)] if lead else []
    for i, (mark, word) in enumerate((("~", "mutable"), ("*", "stream"), ("‹N›", "role"),
                                      ("⟨state⟩", ""), ("▸", "collapsed"), ("▾", "shown"))):
        sep = "" if i == 0 else ("  " if mark == "▾" else " · ")
        row += [(sep, mid), (mark, box)] + ([(" " + word, mid)] if word else [])
    return row


def graph_legend(triggers: bool = True, payloads: bool = False, access: bool = False,
                 mods: bool = False, events: str = "nodes", compact: bool = False):
    """Legend row for the graph view: the stroke and head of each arrow type,
    then the trigger edge, an event drawn where it lands (events "land": the
    event-coloured edge emitter → destination, its name beside the head),
    structure marks (block frames, joins, branch arms, a qualified path's
    `[A]/` beside its head and a qualified source's `from [A]/` beside its
    tail), the box shapes the tree marks apart (a stream's
    shadow ┒┃┛, or ≋ in a mutable stream's heavy box, a generic role's stack ╖║╜), the call marks (a box's self-call ↺, recursion ↻,
    host-provided op ⇱) and a self-edge that is no call (↶), the permission edges,
    payload chips (with a call's `↩` return) and modifier chips when they are
    shown; `compact`: the boxes are compact ones (compact_legend's marks, in
    place of the box shapes)."""
    dim, mid = (kit.GREY["dim"], None, False), (kit.GREY["mid"], None, False)
    box = (kit.GREY["light"], None, False)
    row = [("arrows ", dim)]
    for kind, word in kit.ARROW_LEGEND:
        colour = kit.EDGE_COLOR.get(kind, kit.EDGE_DEFAULT)
        sample = ("▲" + kit._stroke_sample(kind) + "▼" if kind == "<->"
                  else kit._stroke_sample(kind) * 2 + _head(kind))
        row += [(sample, (colour, None, False)), (f" {word}  ", mid)]
    if triggers:
        row += [(kit._stroke_sample("trigger") * 2 + "▼", kit.edge_style("trigger")),
                (" trigger  ", mid)]
    if events == "land":
        ev = (kit.colour_of("kinds-event"), None, False)
        row += [(kit._stroke_sample("->") * 2 + _head("->") + " <E>", ev),
                (" emits  ", mid)]
    row += [("╭╌ ∥ ◇ □", kit.FRAME_STYLE), (" block frame  ", mid),
            ("┄‹arm›┄", (kit.EDGE_COLOR["arm"], None, False)), (" branch arm  ", mid),
            ("━┷━ &", kit.LABEL_STYLE), (" join: all  ", mid), ("&?", kit.LABEL_STYLE),
            (" race  ", mid), ("/", kit.LABEL_STYLE), (" one of  ", mid),
            ("▼ [A]/", kit.LABEL_STYLE), (" in path  ", mid),
            ("│ from [A]/", kit.LABEL_STYLE), (" out of path  ", mid),
            ]
    if compact:
        row += compact_legend() + [("  ", mid)]
    else:
        row += [("┒┃┛", box), (" ", mid), (kit.STREAM_MARK, box), (" stream  ", mid),
                ("╖║╜", box), (" role  ", mid)]
    op = kit.SYNTAX["operator"]
    row += [("↺", op), (" self-call  ", mid), ("↻", op), (" recursion  ", mid),
            ("⇱", op), (" host op  ", mid), (kit.SELF_LOOP, op), (" to itself  ", mid)]
    if access:
        acc = (kit.EDGE_COLOR["access"], None, False)
        row += [("┄┄r", acc), (" read  ", mid), ("┄┄w", acc), (" write  ", mid),
                ("┄┄b", acc), (" borrow  ", mid), ("┄┄ƀ", acc), (" borrow(read)  ", mid),
                ("1w", (kit.EDGE_COLOR["access"], None, True)), (" writers  ", mid)]
    if payloads:
        row += [("╭┄{…}┄╯", dim), (" payload  ", mid), ("↩", op), (" returns", mid)]
    if mods:
        row += [("┆@… ×N┆", (kit.SYNTAX["modifier"][0], None, False)), (" modifiers", mid)]
    return row
