"""
sigil.model.slice — one piece of a design to draw: a `--- section ---`, a
unit (`[X] := { … }`, a `state` machine, a `\\-` composition tree), a glyph
and its neighbours, or a range of source lines (`sigil view --focus SPEC`).

A slice is cut at the Graph level: sliced(g, s) is a smaller Graph of the same
document, so every view draws it as it draws any graph, and a simulation run on
the whole graph projects onto it (edges keep their lines: sim.project still
finds them). Pure: no drawing here.

    s = resolve(g, "L2")              # a Slice; SliceError when nothing matches
    small = sliced(g, s)              # the Graph a view draws
    candidates(g)                     # what can be sliced, in document order

SPEC: a comma list of terms; the slice is their union.
    [Narrator]  {Quest}  |Ledger|  (Operator)  <Paid>     a glyph, optionally +N:
        a glyph that owns an expansion, a state machine or a `\\-` subtree is a
        unit — the glyph, its expansion kept whole, its subtree, its machine
        (radius 0 unless +N says otherwise); any other glyph is itself and its
        N-hop neighbours (N defaults to 1). A glyph written only inside a
        sub-graph re-roots the slice on that sub-graph (Slice.inside).
    bare text   a section, case-insensitive, the first rule that hits: the exact
        title (`L2: Campaign` or `Campaign`); a level (`L2`: every L2 section);
        a unique title prefix; a unique substring; else a unique glyph name of
        any kind (`Narrator`).
    #A-B        source lines A..B.

MEMBERSHIP (a section or a line range [lo, hi)): the nodes whose home is in
the range — where they are DEFINED (Graph.defs) when they are, else where they
are first written (core.graph.node_lines) — plus the nodes of the composition
tree entries and the access principals / stores written in it. Kept edges:
every edge touching a member, and every edge written in the range. Stubs: the
far ends of kept edges (and of the triggers into a member's machine) that are
not members; a stub's Node carries attrs[STUB] (the views draw it muted, ` ⋯`).
An access entry (`@read` / `@write`) is kept when it touches a member and its
other end is kept too: a permission alone makes no stub.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from typing import NamedTuple, Optional

from sigil.core.graph import (  # noqa: F401  (section_ranges, homes, END: slice.<name> too)
    END, homes, kind_spec, node_label, range_members, section_ranges, section_size)

STUB = "slice_stub"                 # Node.attrs key: a node at the slice's boundary
HIDDEN = -1                         # Block.parent of a block the slice empties: no view's
                                    # top level (parent None) nor any block's child


class SliceError(ValueError):
    """A spec that names no slice (or names several): `.candidates` the
    slices there are (Candidate)."""

    def __init__(self, message: str, candidates=()):
        super().__init__(message)
        self.candidates = tuple(candidates)


class Candidate(NamedTuple):
    """Something to slice: kind section | unit | tree | state, its name as a
    spec names it (`L2: Campaign`, `[Narrator]`), its line, how many nodes it
    holds, the other names that give the same slice (a section that defines
    one unit: that unit), the units it sits inside (a nested unit), the last
    line it is written on (`line`..`end`: the lines to read to edit it) and
    how many of those lines are prose (Graph.prose: comment-only lines)."""
    kind: str
    name: str
    line: int
    size: int
    aliases: tuple = ()
    path: tuple = ()
    end: int = 0
    comments: int = 0


@dataclass(frozen=True)
class Slice:
    """What a spec resolved to. members / stubs: node ids of the graph it is
    rooted on (the document's, or a sub-graph's: `inside` names the owners
    down to it); edges: indices into that graph's edges kept; ranges: the
    [lo, hi) source line ranges it covers (covers())."""
    name: str
    spec: str
    members: frozenset
    stubs: frozenset
    ranges: tuple
    nodes_total: int
    edges_total: int
    inside: tuple = ()
    edges: tuple = ()
    root: tuple = ()                # node ids from the document down to the sub-graph

    def covers(self, line) -> bool:
        """Whether a source line is in the slice (a diagnostic, a finding)."""
        try:
            line = int(line)
        except (TypeError, ValueError):
            return False
        return any(lo <= line < hi for lo, hi in self.ranges)

    @property
    def kept(self) -> frozenset:
        return self.members | self.stubs


# ---------------------------------------------------------------------------
# Reading the graph
# ---------------------------------------------------------------------------

def section_label(sec) -> str:
    """`--- L2: Campaign ---` → `L2: Campaign`; a topic header its title."""
    return f"{sec.level}: {sec.title}" if sec.level else sec.title


def _walk(g, path=()):
    """(graph, owner path) for g and every nested graph, depth first."""
    yield g, path
    for nid, sub in g.expansions.items():
        yield from _walk(sub, path + (nid,))


def span(g) -> tuple:
    """(lo, hi): the source lines a graph's statements are written on (0, 0
    when none carry one)."""
    lines = []
    for cur, _p in _walk(g):
        lines += [e.line for e in cur.edges]
        lines += [t.line for t in cur.tree]
        lines += [ln for b in cur.blocks for ln in b.lines]
        lines += [ln for ln, _n in cur.heads]
        lines += list(getattr(cur, "defs", {}).values())
    lines = [ln for ln in lines if ln]
    return (min(lines), max(lines) + 1) if lines else (0, 0)


def subtree(g, nid: str) -> list:
    """Node ids under every tree entry of nid (its `\\-` children, theirs, …)."""
    out, under = [], set(i for i, t in enumerate(g.tree) if t.node == nid)
    for i, t in enumerate(g.tree):
        if t.parent is not None and t.parent in under:
            under.add(i)
            out.append(t.node)
    return list(dict.fromkeys(out))


def _is_unit(g, nid: str) -> bool:
    return nid in g.expansions or bool(subtree(g, nid))


def _unit_size(g, nid: str) -> int:
    n = len(subtree(g, nid))
    sub = g.expansions.get(nid)
    if sub is not None:
        n += sum(len(cur.nodes) for cur, _p in _walk(sub))
    return n


def _graph_at(g, root: tuple):
    for nid in root:
        g = g.expansions[nid]
    return g


def _path_labels(g, path: tuple) -> tuple:
    """The owners down a root path as written (`[Core]`, `[Worker]`)."""
    return tuple(_label(_graph_at(g, path[:k]), path[k]) for k in range(len(path)))


def _label(g, nid) -> str:
    n = g.nodes.get(nid)
    return node_label(n) if n is not None else nid


# ---------------------------------------------------------------------------
# Candidates
# ---------------------------------------------------------------------------

_NOT_PARTS = ("data", "event", "state", "alias")   # what a section holds besides its parts


def _section_units(g, lo: int, hi: int) -> list:
    """[(root path, node id)] of the outermost `:=` units (no data shape, no
    machine) defined in lines [lo, hi), at any depth: a unit nested in one of
    them is that one's."""
    found = [(path, nid) for cur, path in _walk(g) for nid, line in (cur.defs or {}).items()
             if lo <= line < hi and nid in cur.expansions
             and cur.expansions[nid].role != "state" and cur.nodes[nid].kind != "data"]
    return [(p, n) for p, n in found
            if not any(p[:len(q) + 1] == q + (m,) for q, m in found)]


def section_unit(g, lo: int, hi: int) -> Optional[tuple]:
    """(root path, node id) of the one unit a section's lines [lo, hi) define
    when it holds no other part (only data, events, machines, the unit's own
    glyph wherever it is written, and what is inside the unit), at whatever
    depth the unit is defined; else None. The
    section and the unit are then one slice."""
    units = _section_units(g, lo, hi)
    if len(units) != 1:
        return None
    root, unit = units[0]
    inner = root + (unit,)
    for cur, path in _walk(g):
        if path[:len(inner)] == inner:
            continue
        for m in range_members(cur, homes(cur), lo, hi):
            if m != unit and cur.nodes[m].kind not in _NOT_PARTS and m not in cur.expansions:
                return None
    return units[0]


def _prose(g, line: int, end: int) -> int:
    """How many of lines line..end are prose (Graph.prose)."""
    return sum(1 for k in getattr(g, "prose", ()) if line <= k <= end)


def _end(g, cur, nid: str, line: int) -> int:
    """The last line of a unit or machine defined on `line` (in graph `cur`):
    the `}` that closes its body (Graph.closes), else its last statement."""
    close = (getattr(g, "closes", None) or {}).get(line)
    if close:
        return close
    sub = cur.expansions.get(nid)
    hi = span(sub)[1] - 1 if sub is not None else line
    return max(line, hi)


def candidates(g) -> list:
    """Every slice the document has, in document order: its sections, its
    `:=` units (not data shapes) and state machines at any depth, and its
    composition roots that have children. A section that defines one unit
    and holds no other part (only data, events, machines; section_unit, at
    any depth) has that unit as an alias: the two slices show the same piece.
    Each gives its lines (`line`..`end`) and how many of them are prose."""
    out = []
    last = getattr(g, "length", 0) or 0
    for sec, (lo, hi) in zip(g.sections, section_ranges(g)):
        one = section_unit(g, lo, hi)
        alias = (_label(_graph_at(g, one[0]), one[1]),) if one else ()
        end = max(sec.line, (hi - 1) if hi != END else last)
        out.append(Candidate("section", section_label(sec), sec.line, section_size(g, lo, hi),
                             alias, (), end, _prose(g, sec.line, end)))
    for cur, path in _walk(g):
        names = _path_labels(g, path)
        for nid, sub in cur.expansions.items():
            n = cur.nodes.get(nid)
            if n is None or (n.kind == "data" and sub.role != "state") or n.kind == "alias":
                continue
            kind = "state" if sub.role == "state" else "unit"
            line = (cur.defs or {}).get(nid, 0)
            end = _end(g, cur, nid, line)
            out.append(Candidate(kind, _label(cur, nid), line, _unit_size(cur, nid), (),
                                 names, end, _prose(g, line, end)))
        for t in cur.tree:
            if t.parent is None and subtree(cur, t.node) and t.node not in cur.expansions:
                under = set(subtree(cur, t.node))
                end = max([t.line] + [x.line for x in cur.tree if x.node in under and x.line])
                out.append(Candidate("tree", _label(cur, t.node), t.line,
                                     1 + len(under), (), names, end, _prose(g, t.line, end)))
    seen, uniq = set(), []
    for c in sorted(out, key=lambda c: (c.line, c.kind != "section")):
        if (c.kind, c.name, c.path) not in seen:
            seen.add((c.kind, c.name, c.path))
            uniq.append(c)
    return uniq


def candidate_names(g) -> list:
    """The names a spec can give, one per candidate (a nested one as written)."""
    return [c.name for c in candidates(g)]


# ---------------------------------------------------------------------------
# Resolving a spec
# ---------------------------------------------------------------------------

_GLYPH = re.compile(r"^([~*]*)([\[\{\|\(<])(.+)([\]\}\|\)>])\s*(?:\+\s*(\d+))?$")
_LINES = re.compile(r"^#\s*(\d+)\s*(?:[-–]\s*(\d+))?$")
_HOPS = re.compile(r"^(.*?)\s*\+\s*(\d+)$")


def split_spec(spec: str) -> list:
    """The terms of a spec: split on commas outside brackets (`[Cache<K,V>]`
    is one term), stripped, empty ones dropped."""
    terms, cur, depth = [], "", 0
    for ch in spec or "":
        if ch in "[{(<":
            depth += 1
        elif ch in "]})>" and depth:
            depth -= 1
        if ch == "," and depth == 0:
            terms.append(cur)
            cur = ""
        else:
            cur += ch
    terms.append(cur)
    return [t.strip() for t in terms if t.strip()]


class _Part(NamedTuple):
    name: str
    root: tuple
    members: frozenset
    ranges: tuple
    extra_edges: tuple = ()         # edge indices written in the range


def _range_part(g, name: str, ranges: list) -> _Part:
    home = homes(g)
    members, extra, spans = set(), [], list(ranges)
    for lo, hi in ranges:
        members |= range_members(g, home, lo, hi)
        extra += [i for i, e in enumerate(g.edges) if lo <= e.line < hi]
    for nid in members:
        if nid in g.expansions:
            a, b = span(g.expansions[nid])
            if a:
                spans.append((min(a, (g.defs or {}).get(nid, a)), b))
    return _Part(name, (), frozenset(members), tuple(spans), tuple(extra))


def _hop(g, start: set, n: int) -> set:
    adj = {}
    for e in g.edges:
        if e.src != e.dst:
            adj.setdefault(e.src, set()).add(e.dst)
            adj.setdefault(e.dst, set()).add(e.src)
    seen, edge = set(start), set(start)
    for _ in range(n):
        edge = {m for x in edge for m in adj.get(x, ())} - seen
        seen |= edge
    return {x for x in seen if x in g.nodes}


def _find_glyph(g, bracket: str, name: str) -> list:
    """[(root path, node id)] of the nodes written as this glyph: a unit (one
    that owns an expansion, a machine or a subtree) before a plain mention,
    the document's before a sub-graph's; an exact name before a case-folded
    one."""
    def hits(cur, fold):
        want = name.lower() if fold else name
        out = []
        for nid, n in cur.nodes.items():
            if kind_spec(n.kind).get("open", "[")[:1] != bracket:
                continue
            names = (n.name, n.base_name)
            if want in ((x.lower() for x in names) if fold else names):
                out.append(nid)
        return out

    for fold in (False, True):
        found = [(path, nid) for cur, path in _walk(g) for nid in hits(cur, fold)]
        if not found:
            continue
        units = [(p, nid) for p, nid in found if _is_unit(_graph_at(g, p), nid)]
        for pool in (units, found):
            top = [x for x in pool if not x[0]]
            if top or pool:
                return top or _outermost(pool)
    return []


def _outermost(found: list) -> list:
    """The hits at the shallowest depth among `found`."""
    least = min(len(p) for p, _n in found)
    return [x for x in found if len(x[0]) == least]


def _glyph_part(g, root: tuple, nid: str, hops: Optional[int]) -> _Part:
    cur = _graph_at(g, root)
    if _is_unit(cur, nid):
        members = {nid} | set(subtree(cur, nid))
        if hops:
            members = _hop(cur, members, hops)
    else:
        members = _hop(cur, {nid}, 1 if hops is None else hops)
    ranges = []
    for m in members:
        line = (cur.defs or {}).get(m)
        if m in cur.expansions:
            a, b = span(cur.expansions[m])
            if a or line:
                ranges.append((min(x for x in (a, line) if x), max(b, (line or 0) + 1)))
        elif line:
            ranges.append((line, line + 1))
    ranges += [(t.line, t.line + 1) for t in cur.tree if t.node in members and t.line]
    label = _label(cur, nid) + (f" +{hops}" if hops else "")
    return _Part(label, root, frozenset(members), tuple(ranges))


def _section_terms(g, text: str):
    """The sections a bare term names, by the first rule that hits: [(index)]
    or None (no rule hit). Raises SliceError when a rule hits several."""
    secs = list(g.sections)
    low = text.lower().strip()
    exact = [i for i, s in enumerate(secs)
             if low in (section_label(s).lower(), s.title.lower())]
    if exact:
        return exact
    level = [i for i, s in enumerate(secs) if s.level and s.level.lower() == low]
    if level:
        return level
    for test in (lambda s: s.title.lower().startswith(low)
                 or section_label(s).lower().startswith(low),
                 lambda s: low in section_label(s).lower()):
        hit = [i for i, s in enumerate(secs) if test(s)]
        if len(hit) == 1:
            return hit
        if len(hit) > 1:
            raise SliceError(f"'{text}' matches {len(hit)} sections: "
                             + ", ".join(section_label(secs[i]) for i in hit),
                             candidates(g))
    return None


def _name_glyph(g, text: str) -> list:
    """[(root, nid)] of the nodes of any kind named `text` (case folded): units
    first, then the document's before a sub-graph's (_find_glyph's order)."""
    low = text.lower()
    found = [(path, nid) for cur, path in _walk(g) for nid, n in cur.nodes.items()
             if low in (n.name.lower(), n.base_name.lower())]
    if not found:
        return []
    units = [(p, nid) for p, nid in found if _is_unit(_graph_at(g, p), nid)]
    for pool in (units, found):
        top = [x for x in pool if not x[0]]
        if top or pool:
            return top or _outermost(pool)
    return []


def _term(g, term: str) -> list:
    """The parts one term names. Raises SliceError."""
    m = _LINES.match(term)
    if m:
        lo = int(m.group(1))
        hi = int(m.group(2) or lo)
        lo, hi = min(lo, hi), max(lo, hi)
        return [_range_part(g, f"lines {lo}-{hi}", [(lo, hi + 1)])]
    m = _GLYPH.match(term)
    if m:
        lead, op, name, _cl, hops = m.groups()
        found = _find_glyph(g, op, name.strip())
        if not found:
            raise SliceError(f"no glyph {term!r}", candidates(g))
        roots = {r for r, _n in found}
        if len(found) > 1 and len(roots) > 1:
            raise SliceError(f"{term!r} is written in {len(found)} units: "
                             + ", ".join(" › ".join(r) for r in roots), candidates(g))
        return [_glyph_part(g, r, nid, int(hops) if hops else None) for r, nid in found]
    text, hops = term, None
    mh = _HOPS.match(term)
    if mh:
        text, hops = mh.group(1), int(mh.group(2))
    if hops is None:
        idx = _section_terms(g, text)
        if idx is not None:
            ranges = section_ranges(g)
            secs = list(g.sections)
            one = section_unit(g, *ranges[idx[0]]) if len(idx) == 1 else None
            if one is not None and one[0]:
                # the section is its one unit, nested in another (an alias): its
                # lines are no slice of the top level, the unit is
                return [_glyph_part(g, one[0], one[1], None)._replace(
                    name=section_label(secs[idx[0]]))]
            name = ", ".join(section_label(secs[i]) for i in idx)
            if len(idx) > 1 and all(secs[i].level == secs[idx[0]].level for i in idx):
                name = f"{secs[idx[0]].level} ({len(idx)} sections)"
            return [_range_part(g, name, [ranges[i] for i in idx])]
    found = _name_glyph(g, text)
    if len(found) == 1:
        root, nid = found[0]
        return [_glyph_part(g, root, nid, hops)]
    if len(found) > 1:
        raise SliceError(f"'{text}' names {len(found)} glyphs: "
                         + ", ".join(_label(_graph_at(g, r), n) for r, n in found),
                         candidates(g))
    raise SliceError(f"no section, unit or glyph matches '{term}'", candidates(g))


def resolve(g, spec: str) -> Slice:
    """The Slice a spec names in g (see SPEC in the module docstring). Raises
    SliceError when it names nothing, or several things where it must name one."""
    terms = split_spec(spec)
    if not terms:
        raise SliceError("an empty focus names no slice", candidates(g))
    parts = [p for t in terms for p in _term(g, t)]
    roots = {p.root for p in parts}
    if len(roots) > 1:
        raise SliceError("the terms name pieces of different units: "
                         + ", ".join(sorted(p.name for p in parts)), candidates(g))
    root = parts[0].root
    cur = _graph_at(g, root)
    members = frozenset().union(*(p.members for p in parts))
    extra = {i for p in parts for i in p.extra_edges}
    kept = sorted(i for i, e in enumerate(cur.edges)
                  if i in extra or e.src in members or e.dst in members)
    stubs = set()
    for i in kept:
        stubs |= {cur.edges[i].src, cur.edges[i].dst}
    for t in cur.triggers:
        if t.event in members or t.owner in members:
            stubs |= {t.event, t.owner}
    stubs = frozenset(x for x in stubs if x in cur.nodes) - members
    ranges = [r for p in parts for r in p.ranges]
    ranges += [(cur.edges[i].line, cur.edges[i].line + 1) for i in kept if cur.edges[i].line]
    inside = _path_labels(g, root)
    name = ", ".join(dict.fromkeys(p.name for p in parts))
    return Slice(name, spec, members, stubs, tuple(sorted(set(ranges))),
                 len(cur.nodes), len(cur.edges), inside, tuple(kept), root)


# ---------------------------------------------------------------------------
# The sliced graph
# ---------------------------------------------------------------------------

def _tree(tree: list, kept: frozenset) -> list:
    out, index = [], {}
    for i, t in enumerate(tree):
        if t.node not in kept:
            continue
        parent = index.get(t.parent) if t.parent is not None else None
        depth = out[parent].depth + 1 if parent is not None else 0
        index[i] = len(out)
        out.append(replace(t, parent=parent, depth=depth))
    return out


def _block(b, members_of: frozenset, kept: frozenset, keys: set):
    """A block cut to the slice: its members that are the slice's, or ends of
    the kept flows it draws (a stub the block only holds is left out); empty
    when none is left."""
    ends = {x for k in b.edges if k in keys for x in k[:2]}
    members = [m for m in b.members if m in members_of or m in ends]
    if not members:
        return replace(b, members=[], edges=[], arms=[], refs=[], subject=[], after=[],
                       arm_nodes=[], parent=HIDDEN)
    return replace(
        b, members=members,
        edges=[k for k in b.edges if k in keys],
        arms=[(lab, [k for k in ks if k in keys]) for lab, ks in b.arms
              if any(k in keys for k in ks)],
        refs=[r for r in b.refs if r in kept],
        subject=[s for s in b.subject if s in kept],
        after=[k for k in b.after if k in keys],
        arm_nodes=[(lab, [n for n in ns if n in kept]) for lab, ns in b.arm_nodes
                   if any(n in kept for n in ns)])


def sliced(g, s: Slice):
    """A copy of g cut to the slice s (see the module docstring): the members
    in document order, then the stubs (attrs[STUB]); the kept edges as they
    are; members' expansions, shapes and definitions; the tree entries of
    kept nodes (an orphan made a root); the access entries and triggers
    touching a member (an access entry: both ends kept); the notes of kept
    nodes or covered lines; the sections that hold a member or a kept edge; every block (the list's length kept:
    scenes and a run's frames index it), cut to what is kept — one left with
    nothing is hidden (parent HIDDEN, so no view frames it). Pure."""
    top, cur = g, _graph_at(g, s.root)
    kept = s.kept
    nodes = {nid: n for nid, n in cur.nodes.items() if nid in s.members}
    for nid, n in cur.nodes.items():
        if nid in s.stubs:
            nodes[nid] = replace(n, attrs={**n.attrs, STUB: True})
    edges = [cur.edges[i] for i in s.edges]
    keys = {e.key for e in edges}
    home = homes(cur)
    lines = [home.get(m, 0) for m in s.members] + [e.line for e in edges]
    secs = list(top.sections)
    ranges = section_ranges(top)
    held = [sec for sec, (lo, hi) in zip(secs, ranges) if any(lo <= ln < hi for ln in lines if ln)]
    blocks = [_block(b, s.members, kept, keys) for b in cur.blocks]
    notes = [n for n in (top.notes if s.root else cur.notes)
             if (n.node in kept) or (n.node is None and n.block is None and s.covers(n.line))
             or (n.node is None and n.block is not None and not s.root
                 and 0 <= n.block < len(blocks) and blocks[n.block].members)]
    triggers = [t for t in (top.triggers if not s.root else [])
                if t.event in s.members or t.owner in s.members]
    return replace(
        cur,
        nodes=nodes,
        edges=edges,
        expansions={k: v for k, v in cur.expansions.items() if k in s.members},
        shapes={k: v for k, v in cur.shapes.items() if k in s.members},
        defs={k: v for k, v in (cur.defs or {}).items() if k in s.members},
        tree=_tree(cur.tree, kept),
        heads=[(ln, nid) for ln, nid in cur.heads if nid in kept],
        access=[a for a in cur.access if (a.principal in s.members or a.store in s.members)
                and a.principal in kept and a.store in kept],
        triggers=triggers,
        narrowed=[t for t in (top.narrowed if not s.root else [])
                  if t.event in kept and t.owner in kept],
        notes=notes,
        sections=held,
        blocks=blocks,
        dropped=[d for d in top.dropped if s.covers(d.line)],
        kind=top.kind,
    )


def summary(path_name: str, s: Slice, g_sliced) -> str:
    """`pipeline.sigil: slice "L2: Campaign" — 14 of 50 nodes, 9 of 22 edges,
    6 stubs`."""
    where = f" inside {' › '.join(s.inside)}" if s.inside else ""
    return (f"{path_name}: slice \"{s.name}\"{where} — {len(s.members)} of {s.nodes_total} "
            f"nodes, {len(s.edges)} of {s.edges_total} edges, {len(s.stubs)} stubs")


def error_text(err: SliceError, limit: int = 12) -> str:
    """`no section … matches 'Foo'; slices: L1: Saga, L2: Campaign, [Narrator], …`."""
    names = [c.name for c in err.candidates]
    more = ", …" if len(names) > limit else ""
    return f"{err}; slices: {', '.join(names[:limit])}{more}" if names else str(err)
