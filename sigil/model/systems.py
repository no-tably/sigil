"""
The export model: a spec read as systems of components, each with one home, an
interface, requirements and a lifecycle. Pure functions: a parsed Graph in, a
Model out; nothing here reads or writes a file.

Check's export rules read its facts (SGC401, SGC402); sigil.publish.systems
adds the per-system and per-component interface and body hashes, the
normalised JSON and the folder slugs that export writes (its model_of /
build_model fill the hashes; a Model from here leaves them "").

    model = model_of(graph, stem="shop", accepts=accepted(acks, comments))

`stem` is the top system's name: the spec file's stem, or the name the caller
gives (`sigil export --name`).
    model.shared, model.untyped

SYSTEMS (inferred, no syntax of their own)

  top        the document, named after the given stem (or name)
  expansion  every `X := { … }` (or `[X] := expr`) expansion: a system named X
             holding the nodes of its body. A nested expansion is a system of
             its own; its parent depends on it. An alias body (`name := …`) is
             no system: its nodes belong to the system it is written in. A
             `state` machine is no system: it is its owner's lifecycle. A data
             expansion (`{Doc} := { path, note? }`) is no system either: it is
             the data's shape (Graph.shapes); {Doc} stays a component, homed as
             before, and what else its body writes belongs to the system it is
             written in.
  tree       every composition-tree root (a glyph with `\\-` branches) is a
             system holding every node of its tree below it.

  A data expansion's header is no place the data is written when any other
  level writes it: it is where its shape is written, and the level is its
  candidate only when nothing else writes it. A field is no node (`{Meta}` alone
  or `rows: {Meta}`): a glyph a shape names only in its fields is no component.

  An expansion whose owner its level writes only on the `X := {` header (no
  flow, branch or other statement there names X) is the inside of the X written
  elsewhere: X is written where its other statements are, and the system nests
  under X's home (`[Core] := { [A] … }` with `[A] := { … }` at the top level:
  A's system is inside Core). An owner written nowhere else is written where
  its header is.

  A system's FACE is the node it is named after (the expansion's owner, the
  tree's root). The face is no member of its own system: it lives where it is
  written, and stands for the system there (a flow into [Shop] at the top
  level is a flow into the Shop system).

  A service written at the top level and named as the top (its name and the
  top's give one folder slug: `[Shop]` in `shop.sigil`, or as `--name` gives
  it) IS the top: when it roots a tree or owns an expansion, that is no system
  of its own but the top's face. Its tree's and expansion's nodes are written
  in the top, its own comments are the top's description (after the
  document's header), and it lives at the top (the top has no level above it),
  so it is a member of the system it is the face of. A tree member at the top
  level (`[R] \\-> [Shop]`) and any other kind (a store `|Shop|`) is no top
  face: it keeps a system of its own (the top yields to one named exactly
  like it, see KEY below).

HOMES

  A node's candidate systems are the systems it is written in (in a tree, the
  tree's system; elsewhere the system of the graph). A level that writes a node
  only as an end of its own flows is a REFERENCE, and no home candidate, when
  any other level DECLARES the node (a line of its own, a tree, a modifier
  line), wherever that level is: `[Core] := { [Text] … }` beside `[Buffer] := {
  [Cells] -> [Text] … }` homes [Text] in Core, and Buffer reaches it there. A
  level that names it only IN PASSING (a control block's header, `branch on
  {X}.f {`; a branch arm's body; a store it borrows, `[P] @borrow(read) |S|`; a
  join's member) declares it neither: it is a reference as a flow end is, and
  also when another level writes it as a flow end (a borrow beside the
  writer's flows). A level that names a node ONLY as a control block's subject
  (`branch on {X}.f {`, `loop @each x of {Xs} {`: subject_only) reads it: it is
  no candidate at all, and a node every level names only so is no component
  (its home, if any, is where it is otherwise written; a shape written for it
  keeps it a component). The parser keeps the node; only the export model
  leaves it out. It
  is a reference too into a system nested under it that writes the node in any
  way (an end of that system's own flows as well): `(Client) -> [Transport]` at
  the top level with [Transport] written inside [Remote] homes it in Remote.
  The rule never makes a node homeless: when the systems left have none
  enclosing the others (siblings), every candidate stays, so the outer level
  homes it (a {Order} used at the top and in two sibling units, declared in
  none, lives at the top, as before). A
  level that also writes the `X := {` header of the node's own expansion
  refers so only to a nested system that declares the node (a line of its own,
  a tree): the header is then only where the inside is written, and the
  expansion nests under the node's home, as a header-only one does; a nested
  system writing it only as flow ends refers back to the level instead (a
  layer `[Present] := { … }` at the top, called from inside [Cli]). An actor
  is never referred to so (its entry line stands where it is written).

  Its HOME is the remaining candidate that encloses all the others (a node
  declared at the top level and written in an expansion is shared at the top
  level). When no candidate encloses the rest (declared in two sibling
  expansions, a member of two trees, written in the flows of two siblings and
  declared nowhere, with no level above writing it) the node has no
  one home: it is listed in Model.shared (SGC401) and lives in its first
  candidate. An
  actor is not built, so it is never shared: it lives in the nearest system
  enclosing all its candidates.

  A system's KEY is its name; systems sharing a name get a ` (kind)` suffix by
  a stable rule — their face's node kind (a service keeps the plain name before
  a store, actor, event, data or a dialect's kind), then its id — never by which
  comes first in the source. The top yields: named like a system of the spec,
  it is keyed `NAME (top)`, so the top's name never renames another system.
  A top with a face keeps its name first (as a service does): another system
  named like it (a store's tree) gets the suffix.

COMPONENTS

  One per node that is a service, store, event, actor or data glyph (or a kind
  a dialect adds); holes, aliases and states are none. Each has:
  description   its `#` comments (render's notes about it), acknowledgements aside,
                but not a comment trailing a line that draws flows (or continuing
                one, or under it): that one describes those flows (Flow.note);
                for data, then the comments on its shape's fields (field_comments:
                "`note?`: one line"), so they move its body hash, not its interface
  interface     every flow in or out of it (Flow; a flow on from a `?>` guard's
                data subject is the guard's caller's, guard_callers), with the peer, arrow, mode
                (sync, async, return, failure, optional), payload, op, return,
                the call's modifiers (its policy: retries, timeouts, fallbacks),
                and its `note`: the comment its line trails (the same text on
                every flow a chain or fan-out line draws), in the body hash of
                both ends, never in an interface hash
  requirements  modifiers written on it (`@inv` `@owns` `@read` `×N` `^N` …),
                the access it is granted (`|S| @read(P)` → P reads |S|), and
                every `# accepts:` acknowledgement covering a line it is on,
                verbatim (a line it is on: an edge, access list, join or block
                header naming it, or a statement it heads — a declaration, a
                tree root, a `\\-` branch; never a glyph inside a payload or
                an op's arguments), except one of a unit's own finding
                (unit-cycle, large-unit) on a unit's header: that is the
                unit's (System.accepts) and its face's (unit_acks)
  lifecycle     its state machine (states, initial, terminal, transitions)
  attrs         the metadata a dialect's tokenizer put on its node (Node.attrs;
                core leaves it empty), its instances' merged, the first written
                first
  lines         the lines it is written on (as for its acknowledgements)
  shapes        the shapes of the data it carries, holds or is (SHAPES, by
                shapes_of): part of its interface

DECLARATIONS

  A `#& name …` declaration (Graph.declarations) belongs to the system whose
  scope holds it: one at the top level (or in an alias body there) to the top
  system, one inside an expansion's body to that expansion's system. A tree
  holds none (its statements are written in the enclosing system's scope).

BOUNDARIES AND DEPENDENCIES

  A node is IN a system when it is homed there or is its face. A flow crosses a
  system's boundary when exactly one end is in it; the system's interface is
  those flows. System A depends on B when a flow leaves a node in A for a node
  in B (`<->` both ways), on every system nested in it, and on the system a
  data glyph its flows carry is homed in: a `{D}` named in a flow's payload, op
  arguments or return, when {D} is a component (written somewhere as a part;
  one named only in payloads has no home), makes each end's systems depend on
  {D}'s (its own system when it is a face) unless that is the end's own or
  encloses it (payload_dependencies). A flow to or from an actor makes no
  system depend on another (its other end still depends on the data it
  carries). A system's shapes are those of the data its boundary flows carry and
  its face's tree holds (`\\-&` data children, by name even with no shape
  written): in its interface. A dependency is no part of any hash. A boundary flow
  with no payload (neither end a data or event glyph either) or a synchronous
  call with no `=> return` is listed in Model.untyped (SGC402).
"""

from __future__ import annotations

import hashlib
import re
from functools import partial
from dataclasses import dataclass, field, replace
from typing import Iterable, Mapping, NamedTuple, Optional

from sigil.core.graph import header_only, walk_depth
from sigil.core.lex import BLOCK_SENTINEL, GLYPH_BRACKETS, split_lines
from sigil.core.parse import parse_glyph
from sigil.core.tokens import glyph_spans


# ---------------------------------------------------------------------------
# Records
# ---------------------------------------------------------------------------

NOT_COMPONENTS = frozenset({"state", "alias"})
TYPED_KINDS = frozenset({"data", "event"})          # a glyph that is its own payload
ARROW_MODE = {"->": "sync", "→": "sync", "<->": "sync", "~>": "async", "*>": "async",
              "=>": "return", "!>": "failure", "?>": "optional"}


@dataclass(frozen=True)
class Flow:
    """One flow between two components, as written (node ids at both ends)."""
    src: str
    dst: str
    arrow: str
    line: int
    payload: Optional[str] = None
    text: Optional[str] = None          # a `\"\"\"…\"\"\"` payload's body
    op: Optional[str] = None
    returns: Optional[str] = None
    external: bool = False
    mods: tuple = ()                    # the call's policy, (name, arg) pairs
    card: Optional[str] = None
    implied: Optional[str] = None
    paths: tuple = (None, None)
    note: Optional[str] = None          # the comment its line trails (flow_notes)

    @property
    def is_call(self) -> bool:
        return self.op is not None and self.src != self.dst


@dataclass(frozen=True)
class Shape:
    """A data glyph's shape as an interface reads it (see SHAPES): its glyph, its
    fields ((name, optional, nested glyph or None), …) sorted by name, or None
    when no shape is written for it; `held`: a tree holds it (`\\-& {X}`)."""
    glyph: str
    fields: Optional[tuple]
    held: bool = False


@dataclass(frozen=True)
class Lifecycle:
    states: tuple
    initial: tuple
    terminal: tuple
    transitions: tuple                  # (from, to, on, mods)


@dataclass(frozen=True)
class Component:
    id: str
    name: str
    kind: str
    glyph: str                          # as the spec writes it: `[Api]`, `~{Session}`
    home: str                           # system key
    systems: tuple                      # every candidate system, first seen first
                                        # (picks the home; also_in lists them sorted)
    description: tuple
    flows: tuple                        # Flows touching it
    modifiers: tuple                    # (name, arg), sorted
    access: tuple                       # (mode, store glyph), sorted
    accepts: tuple                      # `accepts: …` comment texts, verbatim
    lifecycle: Optional[Lifecycle]
    lines: tuple                        # the lines it is written on
    attrs: dict = field(default_factory=dict)   # a dialect's Node.attrs, merged
    shapes: tuple = ()                  # Shape of the data it carries, holds or is
    interface_hash: str = ""
    body_hash: str = ""


@dataclass(frozen=True)
class System:
    key: str                            # unique name: the face's name or the stem
    name: str
    kind: str                           # "top" | "expansion" | "tree"
    face: Optional[str]                 # node id it is named after (None: top)
    parent: Optional[str]
    members: tuple                      # component ids homed here
    description: tuple
    interface: tuple                    # boundary Flows
    internal: tuple                     # Flows with both ends in it
    blocks: tuple                       # (kind, header, mods) of its control blocks
    depends_on: tuple
    accepts: tuple = ()                 # the top: the document-wide acknowledgements;
                                        # an expansion: its own on its header (unit_acks)
    declarations: tuple = ()            # graph.Declared in its scope, document order
    shapes: tuple = ()                  # Shape of the data crossing it or its face's tree holds
    interface_hash: str = ""
    body_hash: str = ""


@dataclass(frozen=True)
class Shared:
    """A component written in systems none of which encloses the rest (SGC401)."""
    component: str
    glyph: str
    systems: tuple
    home: str
    lines: tuple


@dataclass(frozen=True)
class Untyped:
    """A boundary flow that states no payload, or a call no return (SGC402)."""
    line: int
    src: str                            # glyphs
    dst: str
    arrow: str
    missing: str                        # "payload" | "return"
    systems: tuple                      # the systems whose boundary it crosses


@dataclass(frozen=True)
class Model:
    stem: str
    top: str
    systems: dict                       # key → System, top first
    components: dict                    # node id → Component
    shared: tuple
    untyped: tuple


# ---------------------------------------------------------------------------
# Entry points
# ---------------------------------------------------------------------------


class Accepted(NamedTuple):
    """One acknowledgement as the model keeps it: the lines it covers (`span`),
    whether it covers the whole document, its comment's text verbatim and the
    rule names it gives."""
    span: frozenset
    document: bool
    text: str
    names: tuple = ()


def accepted(acks: Iterable, comments: Mapping) -> tuple:
    """Each acknowledgement (objects with `line`, `span`, `document` and, when
    they have them, `names`, as check.Ack) with the text of its comment and its
    rule names, as [Accepted]. `comments`: the walk's
    comments they were read from, {1-based line: (text, own_line)}
    (check.Doc.comments); the one place the two are paired. A line with no
    comment gives "" (it never holds an acknowledgement)."""
    return tuple(Accepted(frozenset(a.span), a.document, comments.get(a.line, ("",))[0],
                          tuple(getattr(a, "names", ())))
                 for a in acks)


def model_of(graph, stem: str, accepts: Iterable[Accepted] = (),
             kinds: Mapping = {}, field_notes: Mapping = {}) -> Model:
    """The model of a parsed document; `accepts`: its acknowledgements, each with
    its text (accepted(acks, comments)); `kinds`: the dialect's NODE_KINDS, whose
    brackets its glyphs are written in; `field_notes`: the comments on its data
    shapes' fields (field_comments(graph, reading)), each joining its data's
    description."""
    accepts = tuple(accepts)
    layout = lay_out(graph, stem)
    nodes = {nid: insts for nid, insts in component_nodes(graph).items()
             if nid not in layout.reads}
    actors = frozenset(nid for nid, insts in nodes.items() if insts[0].kind == "actor")
    homes, shared_at = resolve_homes(layout, actors)
    flows = collect_flows(graph, nodes)
    found = index_of(graph, layout, nodes, flows, accepts)
    facts = Facts(graph, layout, homes, flows,
                  {nid: glyph([n], kinds) for g in found.graphs for nid, n in g.nodes.items()},
                  tuple(accepts), kinds,
                  nodes, field_notes, unit_acks(graph, layout, accepts),
                  flow_note_lines(flows), found)
    appears = merged(graph_lines(graph, nodes), head_lines(graph, nodes))
    components = {nid: make_component(nid, insts, appears[nid], facts)
                  for nid, insts in nodes.items()}
    inside = in_systems(components, layout)
    systems = make_systems(facts, components, inside)
    shared = tuple(Shared(nid, components[nid].glyph, cands, homes[nid],
                          components[nid].lines) for nid, cands in shared_at.items())
    untyped = untyped_flows(flows, components, inside)
    return Model(stem, layout.top, systems, components, shared, untyped)


UNIT_RULES = frozenset({"unit-cycle", "large-unit"})   # rules whose finding is a
                                        # unit's, acknowledged on its header (SGC176,
                                        # SGC177: sigil.analyse.rules.structure)


def unit_acks(graph, lay: "Layout", accepts: Iterable[Accepted]) -> dict:
    """{Accepted: system key} of the acknowledgements of a unit's own findings
    (every rule it names is one of UNIT_RULES) written on an expansion system's
    header (`[U] := {   # accepts: unit-cycle — …`, on the line above it, or on
    its `}`): what it accepts is about the unit, not about the members its span
    covers. The export lists it on the unit's system (System.accepts) and on its
    face's page, not as a requirement of each member written inside. Any other
    acknowledgement on a unit's header (`unguarded-call` for every call in it)
    covers its members' lines, so it stays each member's requirement, as on any
    block. The top's face's expansion is no unit of its own (its members are the
    top's): an acknowledgement on its header is copied onto its members."""
    heads = {}
    for line, nid in expansion_heads(graph):
        key = lay.by_face.get(nid)
        if key is not None and lay.systems[key][1] == "expansion":
            heads[line] = key
    return {a: heads[min(a.span)] for a in accepts
            if not a.document and a.names and set(a.names) <= UNIT_RULES
            and len(a.span) > 1 and min(a.span) in heads}


class Facts(NamedTuple):
    """What the components and systems are made from, gathered once."""
    graph: object                       # sigil.core.graph.Graph
    lay: "Layout"
    homes: dict                         # node id → system key
    flows: list                         # Flows, document order
    glyphs: dict                        # node id → glyph, every node
    accepts: tuple                      # Accepted, document order
    kinds: Mapping = {}                 # the dialect's NODE_KINDS
    nodes: Mapping = {}                 # node id → [Node instances], every component
    field_notes: Mapping = {}           # data node id → its fields' comments
    unit_acks: Mapping = {}             # a unit's own acknowledgement → its
                                        # system key (unit_acks)
    flow_lines: frozenset = frozenset() # lines whose comment is a flow's note
                                        # (flow_note_lines)
    found: Optional["Index"] = None     # the graphs, read once (index_of; model_of
                                        # always gives it)


class Index(NamedTuple):
    """What the components and systems read off the graphs, gathered in one walk
    so no component or system walks every graph again (a document nesting a
    thousand expansions would walk them a thousand times)."""
    graphs: list                        # walk(graph), in its order
    notes: dict                         # node id → its notes, walk order
    access: dict                        # principal id → its access lists
    held: dict                          # tree root id → data its trees hold (deep)
    children: dict                      # node id → data children (`\-&`) it holds
    by_system: dict                     # system key → its graphs, walk order
    flows: dict                         # node id → the flows it is an end of
    acks: dict = {}                     # line → positions in `accepts` of the
                                        # acknowledgements (not document-wide)
                                        # whose span holds it


def index_of(graph, lay: "Layout", nodes: Mapping, flows: list,
             accepts: tuple = ()) -> Index:
    """The Index of a document: one walk of its graphs; `accepts` its
    acknowledgements (Facts.accepts)."""
    graphs = list(walk(graph))
    notes, access, held, children, by_system, ends = {}, {}, {}, {}, {}, {}
    for g in graphs:
        for n in g.notes:
            notes.setdefault(n.node, []).append(n)
        for a in g.access:
            access.setdefault(a.principal, []).append(a)
        roots = tree_roots(g.tree)
        for i, e in enumerate(g.tree):
            if e.rel != "&" or e.parent is None or not is_data(e.node, nodes):
                continue
            held.setdefault(g.tree[roots[i]].node, {}).setdefault(e.node, None)
            children.setdefault(g.tree[e.parent].node, {}).setdefault(e.node, None)
        by_system.setdefault(lay.graph_system.get(id(g)), []).append(g)
    for f in flows:
        for end in dict.fromkeys((f.src, f.dst)):
            ends.setdefault(end, []).append(f)
    acks = {}
    for i, a in enumerate(accepts):
        if not a.document:
            for ln in a.span:
                acks.setdefault(ln, []).append(i)
    return Index(graphs, notes, access, {k: list(v) for k, v in held.items()},
                 {k: list(v) for k, v in children.items()}, by_system, ends, acks)


# ---------------------------------------------------------------------------
# Systems and homes
# ---------------------------------------------------------------------------

@dataclass
class Layout:
    """What walking the graphs finds: the systems (key → (name, kind, face,
    parent)), each node's candidate systems, the system of each graph and the
    state machines by owner."""
    top: str
    systems: dict
    by_face: dict
    candidates: dict
    graph_system: dict                  # id(graph) → system key
    machines: dict                      # owner node id → state Graph
    face_kinds: dict = field(default_factory=dict)   # face node id → its node kind
    headers: list = field(default_factory=list)      # (face id, system key) of each
                                        # expansion whose owner its level writes only
                                        # on the `X := {` header (see header_only)
    refs: dict = field(default_factory=dict)         # (node id, system key) → "passing"
                                        # | "flow" | "owner" where that level writes the node only
                                        # as an end of its flows (see reference_only)
    strong: set = field(default_factory=set)         # (node id, system key) where a
                                        # graph of that level writes it otherwise
    shaped: list = field(default_factory=list)       # (node id, system key) where a
                                        # level writes the node only as a data shape's
                                        # header: a candidate only when
                                        # nothing else writes it (see shape_owner)
    follow: list = field(default_factory=list)       # expansion owners written as
                                        # such a reference where their header is: their
                                        # system nests under their home
    top_face: Optional[str] = None      # the service named as the top (top_face_of)
    reads: frozenset = frozenset()      # nodes every level names only as a control
                                        # block's subject (drop_reads): no component


def lay_out(graph, stem: str) -> Layout:
    """The layout of a document: systems keyed first by their face's node id, then
    renamed to their names (see named_keys), so no key depends on source order."""
    lay = Layout(stem, {stem: (stem, "top", None, None)}, {}, {}, {}, {},
                 top_face=top_face_of(graph, stem))
    _lay_graph(graph, stem, lay)
    read = drop_reads(lay)
    for nid, key in lay.shaped:         # written only where a shape is
        if not lay.candidates.get(nid):
            lay.candidates[nid] = [key]
    nest_headers(lay)
    lay.reads = frozenset(nid for nid in read if not lay.candidates.get(nid))
    return renamed(lay, named_keys(lay))


def drop_reads(lay: Layout) -> set:
    """Take out of each node's candidates the levels that only read it as a
    control block's subject (subject_only): a branch or loop decides on or walks
    the node, it writes no part there. Returns the nodes that lost a candidate so
    (those left with none, once a shape or expansion header has placed them, are
    Layout.reads: no component)."""
    read = set()
    for nid, keys in list(lay.candidates.items()):
        kept = [k for k in keys if lay.refs.get((nid, k)) != "subject"]
        if len(kept) == len(keys):
            continue
        read.add(nid)
        if kept:
            lay.candidates[nid] = kept
        else:
            del lay.candidates[nid]
    return read


def top_face_of(graph, stem: str) -> Optional[str]:
    """The node that is the top's face when it roots a tree or owns an
    expansion: a service the top level writes, other than as a tree member there,
    whose name gives the top's folder slug (`[Shop]` in `shop.sigil`; the exact
    name first, then by node id, when two do). None when there is no such
    service; any other kind named as the top keeps a system of its own."""
    members = {t.node for t in graph.tree if t.parent is not None}
    want = slug(stem)
    found = [n for nid, n in graph.nodes.items()
             if n.kind == "service" and nid not in members and slug(n.name) == want]
    found.sort(key=lambda n: (n.name != stem, n.id))
    return found[0].id if found else None


def nest_headers(lay: Layout):
    """Settle the expansions whose owner their level writes only on the header
    (or only on the header and as a reference into a unit nested there, see
    reference_only): such an owner is written where its other statements are,
    and its system nests under that home (`[Core] := { [A] … }` with `[A] := { … }` at the top level: A's system
    is inside Core). An owner written nowhere else is written where its header
    is. A home inside the system itself (a cycle) leaves the parent as is."""
    for nid, key in lay.headers:
        if not lay.candidates.get(nid):
            lay.candidates[nid] = [key]
    inward = set(lay.follow)            # these move only into a unit under the header
    owners = [nid for nid, _key in lay.headers] + lay.follow
    nest = Nesting(lay.systems)
    for _ in range(len(owners)):
        changed = False
        for nid in owners:
            own = lay.by_face[nid]
            home = home_of(home_candidates(lay, nid, nest), nest)
            name, kind, face, parent = lay.systems[own]
            if home is None or home == parent or nest.encloses(own, home):
                continue
            if nid in inward and (parent is None or not nest.encloses(parent, home)):
                continue
            nest.set_parent(own, home)
            lay.systems[own] = (name, kind, face, home)
            changed = True
        if not changed:
            break


def reference_only(g, nid: str) -> Optional[str]:
    """How g writes node `nid` when it writes it only as an end of g's own flows
    or in passing (named_in_passing: a block header's subject, an arm's body, a
    borrowed store, a join's member): "passing" when g names it only so, "flow"
    when g writes it as a flow end and heads no statement with it, "owner" when g
    also writes the
    `X := {` header of its own expansion; None when g heads another statement
    with it (a declaration or modifier line) or places it in a tree, and for an
    actor (its entry line stands where it is written). Where a system nested
    under g writes the node too, such a flow is a reference into that system and
    g is no home candidate for it (home_candidates)."""
    if g.nodes[nid].kind == "actor" or any(t.node == nid for t in g.tree):
        return None
    flow_lines = {ln for e in g.edges if nid in (e.src, e.dst) for ln in (e.line, e.cont) if ln}
    if not flow_lines:
        named = not any(h == nid for _line, h in g.heads) and named_in_passing(g, nid)
        if named and subject_only(g, nid):
            return "subject"
        return "passing" if named else None
    sub, node = g.expansions.get(nid), g.nodes[nid]
    owner = sub is not None and sub.role != "state" and node.kind != "alias"
    others = sum(1 for line, h in g.heads if h == nid and line not in flow_lines)
    if others > int(owner):
        return None
    return "owner" if owner else "flow"


def named_in_passing(g, nid: str) -> bool:
    """Whether g names node `nid` where another statement is about something
    else: a control block's header (`branch on {X}.f {`, `loop @each x of {Xs}
    {`: the subject it decides on or walks; an owns header aside, whose owner
    heads it), a branch arm's body (`ok => [A]`: a route, as a flow end is), a
    store borrowed in an access list (`[P] @borrow(read) |S|`: P's statement),
    or a join's member (an end of the flow the join is on). Such a mention is a
    reference, never a declaration (reference_only)."""
    return (any(nid in b.refs for b in g.blocks if b.kind != "owns")
            or any(nid in nodes for b in g.blocks for _arm, nodes in b.arm_nodes)
            or any(a.store == nid for a in g.access if a.mode == "borrow")
            or any(nid in j.members for j in g.joins))


def subject_only(g, nid: str) -> bool:
    """Whether g names node `nid` only as the subject of a control block's header
    (`branch on {X}.f {`, `loop @each x of {Xs} {`, `loop @while |Q|.nonempty {`):
    no arm's body, access list, join or expansion of g names it, and no owns
    header (reference_only has already found no flow, statement or tree of g
    naming it). Such a level READS the node: it is no candidate system for it
    (lay_out), so a node every level names only so is no component at all."""
    return (any(nid in b.refs for b in g.blocks if b.kind != "owns")
            and not any(nid in b.refs for b in g.blocks if b.kind == "owns")
            and not any(nid in nodes for b in g.blocks for _arm, nodes in b.arm_nodes)
            and not any(nid in (a.principal, a.store) for a in g.access)
            and not any(nid in j.members for j in g.joins)
            and nid not in g.expansions)


REF_RANK = ("subject", "passing", "flow", "owner")  # how a level refers to a node,
                                        # weakest first


def home_candidates(lay: Layout, nid: str, nest: Nesting) -> list:
    """The candidates a node's home is chosen from: its candidates less each level
    that writes it only as a reference into another system — a level writing it
    only as flow ends or in passing (named_in_passing), when any other candidate
    declares it (a line of its own, a tree, a modifier line) or a candidate nested
    under it writes it too; a level naming it only in passing, when another
    candidate writes it as a flow end (a borrow beside the writer's flows); a level
    writing it as flow ends and the header of its expansion, when a candidate
    nested under it declares it (the header there is only where the inside is
    written, as for a header-only expansion). The rule never makes a node
    homeless: when the rest has no candidate enclosing the others (siblings),
    every candidate stays, so the outer level homes it."""
    cands = lay.candidates.get(nid, [])
    declared = [c for c in cands if (nid, c) in lay.strong]

    def reference(c):
        how = lay.refs.get((nid, c))
        if how in ("passing", "flow") and any(o != c for o in declared):
            return True
        if how == "passing" and any(o != c and lay.refs.get((nid, o)) != "passing"
                                    for o in cands):
            return True                 # a flow end (or a declaration) elsewhere wins
        return how is not None and any(
            o != c and nest.encloses(c, o)
            and (how != "owner" or (nid, o) not in lay.refs) for o in cands)

    kept = [c for c in cands if not reference(c)]
    if kept and home_of(kept, nest) is not None:
        return kept
    return list(cands)          # no home left: the outer levels stay (no new SGC401)


def shape_owner(g, nid: str) -> bool:
    """Whether node `nid` of g owns a data expansion there (`{Doc} := { … }`):
    the data's shape, no system."""
    sub, node = g.expansions.get(nid), g.nodes.get(nid)
    return sub is not None and sub.role != "state" and node is not None \
        and node.kind == "data"


def _lay_graph(g, key: str, lay: Layout):
    """Record g (written in system `key`): its trees, its nodes' candidates, and
    then its expansions, depth first. Iterative (a chain of expansions may nest
    deeper than Python's recursion): each expansion is a step taken when the one
    before it is done with everything nested in it, so its system is chosen
    (_lay_expansion) in the same order as a recursive walk would."""
    todo = [lambda: (g, key)]
    while todo:
        got = todo.pop()()
        if got is not None:
            todo += reversed(_lay_level(*got, lay))


def _lay_level(g, key: str, lay: Layout) -> list:
    """Record one graph g (written in system `key`): its trees and its nodes'
    candidates; return a step per expansion (_lay_expansion), in written order."""
    lay.graph_system[id(g)] = key
    roots = tree_roots(g.tree)
    member = {}
    for i, entry in enumerate(g.tree):
        if roots[i] != i:
            root = g.nodes[g.tree[roots[i]].node]
            member.setdefault(entry.node, []).append(root)
    local = {}                          # node id → the system it is written in here
    for nid in g.nodes:
        if nid not in member:
            local[nid] = key
            on_header = header_only(g, nid)
            if on_header and shape_owner(g, nid):
                lay.shaped.append((nid, key))
                continue
            if on_header:
                lay.headers.append((nid, key))
                continue
            ref = reference_only(g, nid)
            if ref is None:
                lay.strong.add((nid, key))
                lay.refs.pop((nid, key), None)
            elif (nid, key) not in lay.strong:
                was = lay.refs.get((nid, key))
                lay.refs[(nid, key)] = max(ref, was or ref, key=REF_RANK.index)
            if ref == "owner" and nid not in lay.follow and not shape_owner(g, nid):
                lay.follow.append(nid)
            _add(lay.candidates, nid, key)
            _tree_face(g, nid, key, roots, lay)
    for nid, root_nodes in member.items():
        keys = [_system_for(lay, root, "tree", None) for root in root_nodes]
        for k in keys:
            _add(lay.candidates, nid, k)
            lay.strong.add((nid, k))
            lay.refs.pop((nid, k), None)
        local[nid] = keys[0]
        _tree_face(g, nid, keys[0], roots, lay)
    return [partial(_lay_expansion, g, owner, sub, key, local, lay)
            for owner, sub in g.expansions.items()]


def _lay_expansion(g, owner: str, sub, key: str, local: dict, lay: Layout):
    """One expansion of g: a state machine is recorded (None); else (sub, the
    system it is written in) to lay next."""
    node = g.nodes.get(owner)
    if sub.role == "state":
        lay.machines.setdefault(owner, sub)
        return None
    if node is None or node.kind == "alias" or shape_owner(g, owner):
        return sub, key
    return sub, _system_for(lay, node, "expansion", local.get(owner, key))


def _tree_face(g, nid: str, parent: str, roots: list, lay: Layout):
    """A tree root with branches in g is the face of a tree system."""
    if any(roots[i] == i and _has_children(g.tree, i)
           for i, e in enumerate(g.tree) if e.node == nid):
        _system_for(lay, g.nodes[nid], "tree", parent)


def tree_roots(tree: list) -> list:
    """For each entry, the index of the root of its tree."""
    out = []
    for e in tree:
        out.append(len(out) if e.parent is None else out[e.parent])
    return out


def _has_children(tree: list, i: int) -> bool:
    return any(e.parent == i for e in tree)


def _system_for(lay: Layout, node, kind: str, parent: Optional[str]) -> str:
    """The key of the system `node` is the face of, made on first ask. A system
    first met through its members gets its parent when its face is laid out.
    The top's face (lay.top_face) stands for the top: its key is the top's."""
    if node.id == lay.top_face:
        name, k, _face, _parent = lay.systems[lay.top]
        lay.systems[lay.top] = (name, k, node.id, None)
        lay.by_face[node.id] = lay.top
        lay.face_kinds[node.id] = node.kind
        return lay.top
    key = lay.by_face.get(node.id)
    if key is not None:
        name, k, face, old = lay.systems[key]
        if old is None and parent is not None and parent != key:
            lay.systems[key] = (name, k, face, parent)
        return key
    key = FACE_KEY + node.id            # provisional: unique, renamed by lay_out
    lay.systems[key] = (node.name, kind, node.id, parent)
    lay.by_face[node.id] = key
    lay.face_kinds[node.id] = node.kind
    return key


FACE_KEY = "\0"                         # prefix of a provisional system key
KEY_KINDS = ("service", "store", "actor", "event", "data")   # who keeps a shared name


def named_keys(lay: Layout) -> dict:
    """{provisional key: system key}: a system is keyed by its name; systems that
    share a name are told apart by a stable rule — by their face's node kind
    (KEY_KINDS order, a dialect's kinds after), then its node id — never by which
    comes first in the source. The top yields its name to a system of the spec
    (`NAME (top)`), so the name given to the top never renames one of them; a
    top with a face (top_face_of) keeps it first, as a service would."""
    names, taken = {}, set()
    if lay.systems[lay.top][2] is not None:
        names[lay.top] = lay.top
        taken.add(lay.top)

    def rank(k):
        name, _kind, face, _parent = lay.systems[k]
        kind = lay.face_kinds[face]
        return (name, KEY_KINDS.index(kind) if kind in KEY_KINDS else len(KEY_KINDS),
                kind, face)

    faced = sorted((k for k in lay.systems if k != lay.top), key=rank)
    for k in faced:
        name, face = lay.systems[k][0], lay.systems[k][2]
        names[k] = unique_key(name, lay.face_kinds[face], taken)
        taken.add(names[k])
    if lay.top not in names:
        names[lay.top] = unique_key(lay.top, "top", taken)
    return names


def renamed(lay: Layout, names: dict) -> Layout:
    """lay with every system key mapped through `names` (order kept)."""
    return replace(
        lay,
        top=names[lay.top],
        systems={names[k]: (n, kd, f, names.get(p) if p is not None else None)
                 for k, (n, kd, f, p) in lay.systems.items()},
        by_face={f: names[k] for f, k in lay.by_face.items()},
        candidates={nid: [names[k] for k in ks] for nid, ks in lay.candidates.items()},
        refs={(nid, names[k]): v for (nid, k), v in lay.refs.items()},
        strong={(nid, names[k]) for nid, k in lay.strong},
        graph_system={g: names[k] for g, k in lay.graph_system.items()})


def unique_key(name: str, kind: str, taken) -> str:
    key, n = name, 1
    if key in taken:
        key = f"{name} ({kind})"
    while key in taken:
        n += 1
        key = f"{name} ({kind} {n})"
    return key


def _add(index: dict, k, value):
    vals = index.setdefault(k, [])
    if value not in vals:
        vals.append(value)


def ancestors(key: str, systems: dict) -> list:
    """key, its parent, … up to the top (a cycle stops the walk)."""
    out, seen = [], set()
    while key is not None and key not in seen:
        out.append(key)
        seen.add(key)
        key = systems[key][3]
    return out


class Nesting:
    """Which system encloses which, read off `systems` (key → (name, kind, face,
    parent)) as `c in ancestors(o, systems)` reads it, without walking a whole
    chain each time: a nesting a thousand levels deep is answered in about the
    same time as a shallow one. Built once; set_parent keeps it in step while
    nest_headers moves systems. `fixed`: the systems no longer move, so each
    key's place in a depth-first order of the tree answers in one step (keys on
    a cycle, if any, are walked)."""

    def __init__(self, systems: dict, fixed: bool = False):
        self.systems = systems
        self.children: dict = {}
        for key, sysm in systems.items():
            if sysm[3] is not None:
                self.children.setdefault(sysm[3], []).append(key)
        self.span = self._spans() if fixed else {}

    def _spans(self) -> dict:
        """{key: (entered, left)} in a depth-first walk from each top key: b is
        under a when a's span holds b's. A key on a cycle is never reached."""
        span, clock = {}, 0
        for root in (k for k, v in self.systems.items() if v[3] is None):
            todo = [(root, False)]
            while todo:
                key, done = todo.pop()
                if done:
                    span[key] = (span[key][0], clock)
                    continue
                span[key] = (clock, None)
                clock += 1
                todo.append((key, True))
                todo += [(c, False) for c in reversed(self.children.get(key, ()))]
        return span

    def set_parent(self, key: str, parent: Optional[str]):
        old = self.systems[key][3]
        if old is not None:
            self.children[old].remove(key)
        if parent is not None:
            self.children.setdefault(parent, []).append(key)

    def encloses(self, outer: str, key: str) -> bool:
        """Whether `outer` is `key` or one of the systems enclosing it (`outer in
        ancestors(key, systems)`)."""
        if outer == key:
            return True
        a, b = self.span.get(outer), self.span.get(key)
        if a is not None and b is not None:
            return a[0] <= b[0] and b[1] <= a[1]
        # walk up from key and down from outer by turns: the first walk to end
        # (or to meet its goal) answers, so the cost is the shorter of the two
        up, down = self._up(key), self._down(outer)
        while True:
            for walker, goal in ((up, outer), (down, key)):
                step = next(walker, None)
                if step is None:
                    return False
                if step == goal:
                    return True

    def _up(self, key: str):
        seen = set()
        while key is not None and key not in seen:
            seen.add(key)
            yield key
            key = self.systems[key][3]

    def _down(self, key: str):
        seen, todo = {key}, [key]
        while todo:
            k = todo.pop()
            yield k
            for c in self.children.get(k, ()):
                if c not in seen:
                    seen.add(c)
                    todo.append(c)


def home_of(cands: list, nest: Nesting) -> Optional[str]:
    """The candidate that encloses all the others, or None."""
    return next((c for c in cands if all(nest.encloses(c, o) for o in cands)), None)


def resolve_homes(lay: Layout, actors: frozenset = frozenset()) -> tuple:
    """({node id: home}, {node id: candidates} for the nodes with no one home).
    A node with no one home lives in its first candidate.
    An actor is not built, so it has no owner to share: written in systems none
    of which encloses the rest, it lives in the nearest system enclosing them all
    (and no level refers to it into a nested one, see reference_only)."""
    homes, shared = {}, {}
    nest = Nesting(lay.systems, fixed=True)
    for nid in lay.candidates:
        cands = home_candidates(lay, nid, nest)
        home = home_of(cands, nest)
        if home is None and nid in actors:
            home = enclosing(cands, lay.systems)
        if home is None:
            shared[nid] = tuple(cands)
            home = cands[0]
        homes[nid] = home
    return homes, shared


def enclosing(keys: list, systems: dict) -> Optional[str]:
    """The nearest system that is (or encloses) every one of keys."""
    chains = [ancestors(k, systems) for k in keys]
    return next((k for k in chains[0] if all(k in c for c in chains[1:])), None)


def in_systems(components: dict, lay: Layout) -> dict:
    """{node id: frozenset of the systems it is in}: its home and the system it
    is the face of."""
    return {nid: frozenset({c.home} | ({lay.by_face[nid]} if nid in lay.by_face else set()))
            for nid, c in components.items()}


# ---------------------------------------------------------------------------
# Components
# ---------------------------------------------------------------------------

def expansion_heads(graph) -> list:
    """[(line, owner id)] of every expansion's heads: the heads of its owner in the
    graph that holds the expansion, else — the expansion moved to the level it
    details (a `--- L3 ---` `[X] := {` zoomed into an L2 expansion, its header
    recorded where it was written) — the owner's last head, in any graph, at or
    before the expansion's first line. Document walk order."""
    graphs = list(walk(graph))
    every: dict = {}
    for g in graphs:
        for line, nid in g.heads:
            every.setdefault(nid, []).append(line)
    out = []
    for g in graphs:
        for nid, sub in g.expansions.items():
            if sub.role == "state":
                continue
            own = [line for line, h in g.heads if h == nid]
            if not own:
                first = min([ln for ln, _h in sub.heads] + [e.line for e in sub.edges],
                            default=None)
                before = [ln for ln in every.get(nid, ()) if first is None or ln <= first]
                own = [max(before)] if before else []
            out += [(line, nid) for line in own]
    return out


def walk(graph):
    """Every graph of the document that is no state machine, depth first."""
    for g, _owner, _level in walk_depth(graph):
        if g.role != "state":
            yield g


def component_nodes(graph) -> dict:
    """{node id: [Node instances]} of every component, first seen first."""
    out = {}
    for g in walk(graph):
        for nid, n in g.nodes.items():
            if n.kind not in NOT_COMPONENTS and not n.is_hole:
                out.setdefault(nid, []).append(n)
    return out


def glyph(insts: list, kinds: Mapping = {}) -> str:
    """A node as written: its brackets (a dialect kind's from its NODE_KINDS
    `open`/`close`), with `~` / `*` when any instance is mutable / a stream."""
    n = insts[0]
    lead = ("~" if any(i.is_mutable for i in insts) else "") + \
           ("*" if any(i.is_stream for i in insts) else "")
    spec = kinds.get(n.kind) or {}
    br = GLYPH_BRACKETS.get(n.kind) or (spec.get("open", ""), spec.get("close", ""))
    return f"{lead}{br[0]}{n.name}{br[1]}"


def make_component(nid: str, insts: list, lines: tuple, facts: Facts) -> Component:
    """The component of node `nid` (its Node instances, one per graph it is in;
    `lines`: the lines it is written on)."""
    n, lay = insts[0], facts.lay
    found = facts.found
    own = found.flows.get(nid, ())
    return Component(
        id=nid, name=n.name, kind=n.kind, glyph=glyph(insts, facts.kinds),
        home=facts.homes.get(nid, lay.top),
        systems=tuple(lay.candidates.get(nid, (lay.top,))),
        description=description(found, nid, facts.flow_lines)
        + tuple(facts.field_notes.get(nid, ())),
        flows=tuple(own),
        modifiers=tuple(sorted({norm_mod(m) for i in insts for m in i.mods},
                               key=_mod_key)),
        access=granted_access(found, nid, facts.glyphs),
        accepts=tuple(a.text for a in accepts_on(facts, lines)
                      if facts.unit_acks.get(a, lay.by_face.get(nid)) ==
                      lay.by_face.get(nid)),
        lifecycle=lifecycle(lay.machines.get(nid)),
        lines=lines,
        attrs=merged_attrs(insts),
        shapes=shapes_of(facts, [d for f in own for d in flow_data(f, facts.nodes)] + [nid],
                         found.children.get(nid, ())))


def accepts_on(facts: Facts, lines: tuple) -> list:
    """The acknowledgements (not document-wide) whose span holds one of `lines`,
    in facts.accepts order."""
    at = facts.found.acks
    return [facts.accepts[i] for i in sorted({i for ln in lines for i in at.get(ln, ())})]


def merged_attrs(insts: list) -> dict:
    """The dialect metadata of a node's instances as one dict: an attribute two
    instances give keeps the first one's value."""
    out: dict = {}
    for n in insts:
        for k, v in n.attrs.items():
            out.setdefault(k, v)
    return out


def description(found: Index, nid: str, flow_lines: frozenset = frozenset()) -> tuple:
    """The texts of the notes about a node (`found`: the document's Index), in
    line order, acknowledgements aside; `flow_lines`: the lines whose trailing
    comment describes the flows they drew (flow_note_lines), so not the line's
    first node."""
    notes = sorted((n for n in found.notes.get(nid, ())
                    if not (n.kind == "inline" and n.edges and n.line in flow_lines)),
                   key=lambda n: n.line)
    return _dedup(ws(n.text) for n in notes if not is_ack_text(n.text))


def field_comments(graph, reading) -> dict:
    """{data node id: texts} of the comments written on its shape's fields
    (`{Entry} := {` then `note?   # one line`): a comment trailing a field line
    reads "`note?`: one line", one on its own line above a field line is that
    line's, one with no field line below it in the body is kept as written.
    The parser keeps no note for a field (a field is no node), so they are read
    off the document's reading (`reading`, sigil.core.statements.Walk). They join
    the data's description: its body (and its home system's), not its interface
    (a shape's fields enter interfaces by name only). Acknowledgements aside."""
    comments = {**reading.inner, **reading.comments}
    closes = {head: close for head, close in reading.spans}     # 1-based lines
    out = {}
    for g in walk(graph):
        for head, nid in g.heads:
            if not shape_owner(g, nid) or closes.get(head, head) <= head + 1:
                continue
            body = range(head, closes[head] - 1)               # 0-based body lines
            texts = []
            for k in body:
                if k not in comments or is_ack_text(comments[k][0]):
                    continue
                text, own = comments[k]
                line = k if not own else next(
                    (j for j in body if j > k and reading.codes[j].text.strip()), None)
                code = ws(reading.codes[line].raw) if line is not None else ""
                texts.append(f"`{code}`: {ws(text)}" if code else ws(text))
            if texts:
                out.setdefault(nid, [])
                out[nid] += [t for t in texts if t not in out[nid]]
    return {nid: tuple(ts) for nid, ts in out.items()}


def is_ack_text(text: str) -> bool:
    return text.strip().startswith("accepts:")


def granted_access(found: Index, nid: str, glyphs: dict) -> tuple:
    """(mode, store glyph) for every access a store grants this principal
    (`found`: the document's Index)."""
    out = set()
    for a in found.access.get(nid, ()):
        store = glyphs.get(a.store) if a.store else ws(a.store_name)
        mode = f"{a.mode}({a.narrow})" if a.narrow else a.mode
        out.add((mode, store or ""))
    return tuple(sorted(out))


def lifecycle(machine) -> Optional[Lifecycle]:
    if machine is None:
        return None
    name = {nid: n.name for nid, n in machine.nodes.items()}
    pseudo = {nid: n.attrs.get("pseudo") for nid, n in machine.nodes.items()}
    trans = tuple(sorted({(name[e.src], name[e.dst], e.label or "",
                           tuple(sorted({norm_mod(m) for m in e.mods}, key=_mod_key)))
                          for e in machine.edges}, key=repr))
    return Lifecycle(
        states=tuple(sorted(v for k, v in name.items() if not pseudo[k])),
        initial=tuple(sorted({name[e.dst] for e in machine.edges
                              if pseudo[e.src] == "start"})),
        terminal=tuple(sorted({name[e.src] for e in machine.edges
                               if pseudo[e.dst] == "end"})),
        transitions=trans)


def graph_lines(graph, nodes: dict) -> dict:
    """{node id: lines it is written on}, as the graphs tell: the lines of the
    edges, access lists, joins and block headers naming it and the statements a
    trailing comment of its sits on. (kit.node_lines also guesses a line for
    a node nothing names, from its neighbours; a guessed line would hand it their
    acknowledgements, so head_lines adds the statements it heads instead.)"""
    out = {nid: set() for nid in nodes}

    def at(nid, line):
        if nid in out and line:
            out[nid].add(line)

    for g in walk(graph):
        for e in g.edges:
            at(e.src, e.line)
            at(e.dst, e.line)
        for a in g.access:
            at(a.principal, a.line)
            at(a.store, a.line)
        for j in g.joins:
            for m in j.members:
                at(m, j.line)
        for b in g.blocks:
            for m in b.refs:
                at(m, b.lines[0])
        for n in g.notes:
            if n.kind == "inline":
                at(n.node, n.line)
    return out


def head_lines(graph, nodes: dict) -> dict:
    """{node id: lines of the statements it heads}, as the parser recorded them
    (Graph.heads, TreeEntry.line): a declaration (`[Api] @sla(…)`), a tree root,
    a `\\-` branch's child, a definition. A glyph inside a payload or an op's
    arguments (`find(User)`) heads nothing."""
    out = {nid: set() for nid in nodes}
    for g in walk(graph):
        for line, nid in g.heads:
            if nid in out:
                out[nid].add(line)
        for t in g.tree:
            if t.node in out:
                out[t.node].add(t.line)
    return out


def merged(*found: dict) -> dict:
    """{node id: sorted lines} of several {node id: set of lines} maps."""
    out = {}
    for f in found:
        for nid, v in f.items():
            out.setdefault(nid, set()).update(v)
    return {nid: tuple(sorted(v)) for nid, v in out.items()}


# ---------------------------------------------------------------------------
# Flows
# ---------------------------------------------------------------------------

def collect_flows(graph, nodes: dict) -> list:
    """Every flow between two components, in document order. A flow out of a
    guard's subject is its caller's (guard_callers). Each carries the comment
    its line trails as its note (flow_notes)."""
    out = []
    for g in walk(graph):
        callers = guard_callers(g, nodes)
        notes = flow_notes(g)
        for e in g.edges:
            src = callers.get((e.line, e.src), e.src) if e.kind != "?>" else e.src
            if src in nodes and e.dst in nodes:
                out.append(flow_of(e, src, notes.get((e.line, e.key))))
    return sorted(out, key=lambda f: f.line)


def flow_notes(g) -> dict:
    """{(line, edge key): text} of g's comments about flows: a comment trailing
    a line that draws flows (continued, or under the statement, as the parser
    joins it) describes each flow the line drew, whitespace normalised; an
    acknowledgement is none. The views read the same notes (scene.trailing_notes)."""
    out = {}
    for n in g.notes:
        if n.kind == "inline" and n.edges and not is_ack_text(n.text):
            for key in n.edges:
                out.setdefault((n.line, key), ws(n.text))
    return out


def flow_note_lines(flows: Iterable[Flow]) -> frozenset:
    """The lines whose trailing comment went to a flow as its note: those
    comments describe no node (description)."""
    return frozenset(f.line for f in flows if f.note is not None)


def guard_callers(g, nodes: Mapping) -> dict:
    """{(line, guard subject id): caller id} for each `?>` guard of g: in
    `[Orch] ?> {Job}.ready -> [Builders] : build({Job})` the parser draws
    `[Orch] ?> {Job}` and `{Job} -> [Builders]`, but the data glyph is the
    condition, not a sender: the flow on from it, on the same line, is
    [Orch]'s. A chain of guards (`[A] ?> {X}.f ?> {Y}.g -> [B]`) leads back to
    its first source. Only a data subject is a condition (`[A] ?> [B] -> [C]`
    is two hops)."""
    into = {(e.line, e.dst): e.src for e in g.edges
            if e.kind == "?>" and e.dst in nodes and g.nodes[e.dst].kind == "data"}
    out = {}
    for (line, subject), src in into.items():
        seen = {subject}
        while (line, src) in into and src not in seen:
            seen.add(src)
            src = into[(line, src)]
        out[(line, subject)] = src
    return out


def flow_of(e, src: Optional[str] = None, note: Optional[str] = None) -> Flow:
    """Edge e as a Flow; `src`: its caller when that is not e.src (guard_callers);
    `note`: the comment its line trails (flow_notes)."""
    from sigil.model import scene
    call = scene.edge_call(e)
    payload = tight(e.payload) if e.payload else None
    text = None
    if e.block_string is not None:
        text = "\n".join(ln.rstrip() for ln in split_lines(e.block_string.strip("\n")))
        payload = payload.replace(BLOCK_SENTINEL, '"""…"""') if payload else None
    return Flow(
        src=e.src if src is None else src, dst=e.dst, arrow=e.kind, line=e.line,
        payload=payload, text=text,
        op=tight(call.op) if call and call.op else None,
        returns=tight(call.returns) if call and call.returns else None,
        external=bool(call and call.external),
        mods=tuple(sorted({norm_mod(m) for m in [*e.mods, *e.src_mods]}, key=_mod_key)),
        card=e.card, implied=e.implied,
        paths=(_path(e.src_path), _path(e.dst_path)), note=note)


def _path(p) -> Optional[str]:
    return "/".join(p) if p else None


def crossing(f: Flow, inside: dict) -> bool:
    return f.src != f.dst and inside[f.src] != inside[f.dst]


def untyped_flows(flows: list, components: dict, inside: dict) -> tuple:
    """The boundary flows that state no payload, and the synchronous calls across
    a boundary that state no return."""
    out = []
    for f in flows:
        if f.implied or not crossing(f, inside):
            continue
        missing = untyped(f, components[f.src].kind, components[f.dst].kind)
        if missing:
            out.append(Untyped(f.line, components[f.src].glyph, components[f.dst].glyph,
                               f.arrow, missing,
                               tuple(sorted(inside[f.src] ^ inside[f.dst]))))
    return tuple(out)


def untyped(f: Flow, src_kind: str, dst_kind: str) -> Optional[str]:
    """"payload", "return" or None for one boundary flow."""
    if not f.payload and src_kind not in TYPED_KINDS and dst_kind not in TYPED_KINDS:
        return "payload"
    if f.is_call and not f.returns and ARROW_MODE.get(f.arrow) == "sync":
        return "return"
    return None


# ---------------------------------------------------------------------------
# Systems, assembled
# ---------------------------------------------------------------------------

def make_systems(facts: Facts, components: dict, inside: dict) -> dict:
    """Every system with its members, boundary, flows, blocks and dependencies
    (no hashes: sigil.publish.systems adds them); the top one also holds the
    document-wide acknowledgements."""
    lay, flows, found = facts.lay, facts.flows, facts.found
    doc_accepts = tuple(a.text for a in facts.accepts if a.document)
    unit_accepts = {}
    for a in facts.accepts:
        if a in facts.unit_acks:
            _add(unit_accepts, facts.unit_acks[a], a.text)
    deps = dependencies(lay, flows, inside,
                        frozenset(nid for nid, c in components.items() if c.kind == "actor"))
    members, interface, internal = {}, {}, {}
    for nid, c in components.items():
        members.setdefault(c.home, []).append(nid)
    for f in flows:                     # in document order, each to its systems
        a, b = inside[f.src], inside[f.dst]
        for key in sorted(a & b, key=repr):
            internal.setdefault(key, []).append(f)
        if crossing(f, inside):
            for key in sorted(a ^ b, key=repr):
                interface.setdefault(key, []).append(f)
    out = {}
    for key, (name, kind, face, parent) in lay.systems.items():
        sysm = System(
            key=key, name=name, kind=kind, face=face, parent=parent,
            members=tuple(members.get(key, ())),
            description=system_description(found, lay, key, face,
                                           facts.flow_lines),
            interface=tuple(interface.get(key, ())),
            internal=tuple(internal.get(key, ())),
            blocks=system_blocks(found, lay, key),
            depends_on=tuple(sorted(deps.get(key, ()))),
            accepts=doc_accepts if kind == "top" else tuple(unit_accepts.get(key, ())),
            declarations=system_declarations(found, lay, key))
        holder = face if face is not None else lay.top_face if kind == "top" else None
        sysm = replace(sysm, shapes=shapes_of(
            facts, [d for f in sysm.interface for d in flow_data(f, facts.nodes)],
            held_data(found, holder) if holder is not None else ()))
        out[key] = sysm
    return out


def dependencies(lay: Layout, flows: list, inside: dict,
                 actors: frozenset = frozenset()) -> dict:
    """{system: {systems it depends on}}: the systems its flows reach, the
    systems the data its flows carry is homed in (payload_dependencies), and the
    systems nested in it. A flow to or from an actor is no dependency: an actor
    is not built, so no system waits on another for it."""
    deps = {}
    for key, (_n, _k, _f, parent) in lay.systems.items():
        if parent is not None and parent != key:
            _add(deps, parent, key)
    parents = {key: sysm[3] for key, sysm in lay.systems.items()}
    nest = Nesting(lay.systems, fixed=True)
    for f in flows:
        for sa, sb in payload_dependencies(f, inside, lay.by_face, parents, actors, nest):
            _add(deps, sa, sb)
        if f.src in actors or f.dst in actors:
            continue
        pairs = [(f.src, f.dst)] + ([(f.dst, f.src)] if f.arrow == "<->" else [])
        for a, b in pairs:
            for sa in inside[a]:
                for sb in reached(b, lay, inside):
                    if sa != sb:
                        _add(deps, sa, sb)
    return deps


def payload_dependencies(f: Flow, inside: dict, faces: dict, parents: dict,
                         actors: frozenset = frozenset(),
                         nest: Optional[Nesting] = None) -> list:
    """[(system, system it depends on)] for the data f carries: a `{D}` named in
    its payload, op arguments or return that is a component (written somewhere
    as a part, so it has a home) makes each end's systems depend on the systems
    a flow into {D} would reach (its home; its own system when it is a face) —
    unless that system is the end's own or encloses it. A {D} named only in
    payloads has no home, and makes no dependency. An actor end depends on
    nothing (it is not built); the other end still depends on what it carries.
    `faces`: {face node id: its system}; `parents`: {system: its parent};
    `nest`: the same nesting as a Nesting, when the caller has one (faster)."""
    out = []
    for nid in carried_data(f):
        out += payload_links(f, nid, inside, faces, parents, actors, nest)
    return out


def payload_links(f: Flow, nid: str, inside: dict, faces: dict, parents: dict,
                  actors: frozenset = frozenset(),
                  nest: Optional[Nesting] = None) -> list:
    """payload_dependencies' pairs for one `{D}` f carries (node id `nid`)."""
    out = []
    if nid not in inside:
        return out
    for end in dict.fromkeys((f.src, f.dst)):
        if end in actors:
            continue
        for sa in inside[end]:
            for sb in ({faces[nid]} if nid in faces else inside[nid]):
                if not (nest.encloses(sb, sa) if nest is not None
                        else sb in lineage(sa, parents)):
                    out.append((sa, sb))
    return out


def lineage(key: str, parents: dict) -> list:
    """key, its parent, … up to the top, from {system: parent} (a cycle stops
    the walk)."""
    out, seen = [], set()
    while key is not None and key not in seen:
        out.append(key)
        seen.add(key)
        key = parents.get(key)
    return out


def carried_data(f: Flow) -> list:
    """The node ids of the `{D}` glyphs f's payload, op and return name (outside
    strings; read as the parser reads a glyph, so `~{D}` is {D}), first written
    first."""
    ids = []
    for text in (f.payload, f.op, f.returns):
        for s in glyph_spans(text or ""):
            node = parse_glyph(text[s.start:s.end]) if s.kind == "data" else None
            if node is not None and node.id not in ids:
                ids.append(node.id)
    return ids


def flow_data(f: Flow, nodes: Mapping) -> list:
    """The data f carries (carried_data), then a data glyph at either end of it (a
    flow into or out of `{D}` carries {D}); `nodes`: component_nodes."""
    return carried_data(f) + [end for end in (f.src, f.dst) if is_data(end, nodes)]


def is_data(nid: str, nodes: Mapping) -> bool:
    return nid in nodes and nodes[nid][0].kind == "data"


# ---------------------------------------------------------------------------
# Shapes
# ---------------------------------------------------------------------------
#
# SHAPES. A data expansion's fields (Graph.shapes) enter interfaces: a
# component's shapes are those of the data its flows carry (payload, op
# arguments, return, or a data end), its own when it is data, and the data its
# tree holds (its `\-& {X}` children); a system's, those of the data its
# boundary flows carry and the data its face's tree holds (every `\-&` data
# entry of it). Each nested shape a field names counts too (followed once: a
# shape naming itself, at any depth, ends there). Carried data counts only when
# it has a shape; held data counts by name even with none (so a system a tree
# describes has an interface). Fields are sorted by name: the order they are
# written in moves no hash.

def held_data(found: Index, nid: str, deep: bool = True) -> list:
    """The data glyphs the trees node `nid` roots hold: every `\\-&` data entry
    below it (deep), or only its own children (not deep), first written first;
    `found`: the document's Index (index_of reads them)."""
    return list((found.held if deep else found.children).get(nid, ()))


def shapes_of(facts: Facts, carried: Iterable[str], held: Iterable[str]) -> tuple:
    """The Shapes an interface covers (see SHAPES): the `carried` data ids that
    have a shape, every `held` one, and each shape the fields of those name, by
    glyph."""
    written = facts.graph.shapes
    held = list(dict.fromkeys(held))
    todo = held + [d for d in dict.fromkeys(carried) if d in written and d not in held]
    seen = []
    while todo:
        d = todo.pop(0)
        if d in seen:
            continue
        seen.append(d)
        todo += [f.shape for f in written.get(d, ()) if f.shape in written]
    out = [Shape(data_glyph(d, facts.nodes),
                 None if d not in written else tuple(sorted(
                     ((f.name, f.optional, "{" + f.glyph + "}" if f.shape else None)
                      for f in written[d]), key=lambda x: (x[0], x[1], x[2] or ""))),
                 d in held)
           for d in seen]
    return tuple(sorted(out, key=lambda s: (s.glyph, repr(s))))


def data_glyph(nid: str, nodes: Mapping) -> str:
    """Data node `nid` as a shape names it, `{Name}` (no `~` or `*`: those are how
    a flow holds it, not its shape). Every id shapes_of names is a node: data a
    flow carries or a tree holds, or a shape's owner (a glyph named only in a
    field is named by Field.glyph)."""
    return "{" + nodes[nid][0].name + "}"


def reached(nid: str, lay: Layout, inside: dict) -> frozenset:
    """The systems a flow into node `nid` depends on: a face stands for its own
    system alone (the system it is written in holds it, but a flow into the face
    is no dependency on that one); any other node, every system it is in."""
    key = lay.by_face.get(nid)
    return frozenset({key}) if key is not None else inside[nid]


def system_description(found: Index, lay: Layout, key: str, face: Optional[str],
                       flow_lines: frozenset = frozenset()) -> tuple:
    """The top level's document header; an expansion's body header notes; and
    the face's own description (the top's face's too; `flow_lines` as description)."""
    top = found.graphs[0]
    texts = [n.text for g in found.by_system.get(key, ())
             if g is top or lay.systems[key][1] == "expansion"
             for n in g.notes if n.node is None and n.block is None]
    if face is not None:
        texts += description(found, face, flow_lines)
    return _dedup(ws(t) for t in texts if not is_ack_text(t))


def system_declarations(found: Index, lay: Layout, key: str) -> tuple:
    """The `#&` declarations written in system `key`'s scope, by line."""
    return tuple(sorted((d for g in found.by_system.get(key, ())
                         for d in g.declarations), key=lambda d: d.line))


def system_blocks(found: Index, lay: Layout, key: str) -> tuple:
    return tuple(sorted({(b.kind, tight(b.header),
                          tuple(sorted({norm_mod(m) for m in b.modifiers}, key=_mod_key)))
                         for g in found.by_system.get(key, ())
                         for b in g.blocks}, key=repr))


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

_SLUG_RE = re.compile(r"[^a-z0-9]+")


SLUG_MAX = 100                          # bytes (ASCII): far below any file system's 255
_SLUG_HASH = 16                         # hex digits of the name's sha256 a long slug ends in
WINDOWS_RESERVED = frozenset(
    ["con", "prn", "aux", "nul"] + [f"{d}{i}" for d in ("com", "lpt") for i in range(1, 10)])


def slug(name: str) -> str:
    """An ASCII-safe file name for a name: lower-case letters, digits and `-`;
    any other character by its code point (`Café` → `caf-e9`). Two names with
    one slug name one folder (top_face_of reads the top's face so). At most
    SLUG_MAX bytes: a longer one is cut and ends in `-` and the first _SLUG_HASH
    hex digits of the name's sha256, so two long names stay two slugs. A name
    Windows reserves for a device (`con`, `nul`, `com1` …) gets `-x`."""
    out = []
    for ch in name.lower():
        out.append(ch if ch.isascii() else f"-{ord(ch):x}-")
    s = _SLUG_RE.sub("-", "".join(out)).strip("-")
    if len(s) > SLUG_MAX:
        tag = hashlib.sha256(name.encode("utf-8", "surrogatepass")).hexdigest()[:_SLUG_HASH]
        s = s[:SLUG_MAX - _SLUG_HASH - 1].rstrip("-") + "-" + tag
    if s in WINDOWS_RESERVED:
        s += "-x"
    return s or "x"


def ws(text: str) -> str:
    """Whitespace runs as one space, ends trimmed."""
    return " ".join(text.split())


_QUOTED = re.compile(r'"(?:[^"\\]|\\.)*"')        # a quoted string, kept as written
_TIGHT = re.compile(r"\s*([()\[\]{}<>|,:])\s*")   # whitespace beside these goes


def tight(text: str) -> str:
    """Token-level form of a payload, op, return, block header or modifier
    argument: whitespace runs as one space, none beside ( ) { } [ ] < > | , :
    and one each side of `=>`; quoted strings kept as written.
    `save( {Order} )=>{Ack}` → `save({Order}) => {Ack}`."""
    parts, at = [], 0
    for q in _QUOTED.finditer(text):
        parts += [_tight_bare(text[at:q.start()]), q.group()]
        at = q.end()
    parts.append(_tight_bare(text[at:]))
    return "".join(parts).strip()


def _tight_bare(text: str) -> str:
    """tight() for text holding no quoted string (a space at its ends, next to a
    quote, is kept as one)."""
    pieces = (_TIGHT.sub(r"\1", re.sub(r"\s+", " ", p)) for p in text.split("=>"))
    return re.sub(r" ?=> ?", " => ", "=>".join(pieces))


def norm_mod(m: tuple) -> tuple:
    name, arg = m
    return (name, tight(arg) if isinstance(arg, str) else arg)


def _mod_key(m: tuple) -> tuple:
    return (m[0], m[1] or "")


def _dedup(items) -> tuple:
    return tuple(dict.fromkeys(i for i in items if i))


