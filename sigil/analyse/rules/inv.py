"""
rules.inv — Sigil composition checks over the document's own `@inv`
declarations (RFC 0003, rfcs/0003-composition-checks.catalog.md §4).

A rule module for sigil.analyse.check: `rules(ck)` returns this module's
`ck.Rule`s, where `ck` is sigil.analyse.check itself (passed in, so this
module never imports it). Rules:

    SGC301 inv-unchecked       an `@inv` with no recognised head (listed, never failed)
    SGC302 inv-dangling        a recognised `@inv` naming what its anchor never touches
    SGC303 inv-contradicted    a recognised `@inv` the wiring visibly breaks
    SGC304 layer-inversion     a sync call up the declared `layers(…)` order
    SGC306 timeout-below-sla   a caller's `@timeout` below the callee's declared `@sla`
    SGC307 inv-key-unknown     a keyed `@inv` whose key is no field of the data it guards
    SGC308 lag-bound-unmet     a `consistent(lag<t)` shorter than a time stated on what fills the store

`consistent(…, lag<t)` (RFC 0008: the store is at most t behind what it copies) is
read by SGC303 (a bound that is no duration) and SGC308 (a write into the store
whose stated worst case, or a writer's `@sla` percentile, is above the bound).

`agrees([A], [B], …)` (RFC 0004 §5) is read by SGC302 (an argument that is no
component the design draws, fewer than two components) and SGC303 (an op both are
called with, written with unrelated data).

`inverse(a, b)` (RFC 0004 §6: b undoes a) is read by SGC302 (an argument that is
no op a call is written with and no event, or not two arguments) and SGC303 (two
events of one machine: a move on the first that the second does not take back).

`ranks(a < b < …)` (RFC 0004 §7: whoever may do a thing, everyone ranked above
may too) is read by SGC302 (a name that is no component or actor the design draws
and no case a field lists, or no order at all) and SGC303 (a name ranked above
itself; a store's `@read(…)` / `@write(…)` list that names a principal and not
one ranked above it).

SGC173's declared-order clause (`@inv lock-order(…)`) lives with the lock-order
graph in rules.state.

Recognised heads are the document's (`doc.inv_heads`): sigil.analyse.check's
INV_HEADS plus the loaded dialect's rule-pack heads. Each rule only checks what a declaration
says; none asks for the wiring to change to fit a claim (catalog SGC303 "Declare").

Reading of the catalog's SGC302 query: a store or event a recognised invariant
names that the document never draws is dangling whatever the head (a typo);
`atomic(…)` must name what its anchor writes or emits, `lock-order(…)` resources
some `@owns` acquires, `layers(…)` tiers some `@loc` uses. The catalog's key hint
(`idempotent(order_id)` with the key in no payload) is left out: payloads rarely
name a key, so on the corpus fixtures it flagged every keyed invariant and no
typo.

Standard library only. Deterministic: written order, never set order.
"""

from __future__ import annotations

import re
from functools import cached_property
from typing import NamedTuple, Optional

from sigil.core import graph as core_graph
from sigil.core.lex import (ANY_GLYPH_RE, GLYPH_PREFIXES, OPEN_TO_KIND, PREFIXES_CLASS,
                            glyph_name_source)
from sigil.analyse.rules import flow as flow_rules       # effects, for `pure`
from sigil.analyse.rules import state as state_rules     # machines, for `inverse`


SYNC_KINDS = ("->", "→", "<->", "*>", "?>")       # the caller waits (as rules.flow)
BOUND_HEADS = ("depth", "hops", "concurrency")
# RFC 0004. Heads written on a conversion (`{A} => {B}`), about what it keeps.
CONVERSION_HEADS = ("lossless", "drops")
# Heads that name a field of an item: stating one with no field says nothing.
FIELD_HEADS = ("unique", "monotonic")
# Heads whose argument is a key or field of the data they guard (SGC307).
KEYED_HEADS = ("idempotent", "dedup", "ordered", "cas", "unique", "monotonic")
# Components that give the same answer for the same input: `agrees([A], [B], …)`.
AGREES_KIND = "service"
# What `ranks(a < b)` orders when it names nodes: a permission graph's principals.
RANK_KINDS = ("service", "actor")
_RANK_SEP_RE = re.compile(r"<=|≤|<")
_NAME_RE = re.compile(r"[A-Za-z_][\w-]*")
_BARE_NAME_RE = re.compile(r"[A-Za-z_][\w.-]*")
_OP_NAME_RE = re.compile(r"\s*([A-Za-z_][\w.-]*)\s*\(")
_OP_ARG_RE = re.compile(r"([A-Za-z_][\w.-]*)\s*(?:\(\s*\))?")    # `undo`, `undo()`
_DATA_REF_RE = re.compile(f"{PREFIXES_CLASS}?{glyph_name_source('data', 'data')}")
_BARE_REF_RE = re.compile(r"^\s*\$\{[^}]*\}\s*$")
_ARITHMETIC_RE = re.compile(r"[-+*/]")

# A store or event glyph (core's patterns, a `~` / `*` prefix allowed), its name
# in the group of its kind.
_GLYPH_REF_RE = re.compile(f"(?P<pre>{PREFIXES_CLASS}?)(?:{glyph_name_source('store', 'store')}"
                           f"|{glyph_name_source('event', 'event')})")
_BOUND_RE = re.compile(r"^\s*[\w-]+\s*(?:<=|≤|<)\s*(?P<n>\S+)\s*$")
_LAG_RE = re.compile(r"^lag\s*(?:<=|≤|<)\s*(?P<t>.*)$")
_SLA_RE = re.compile(r"p(?P<p>\d+(?:\.\d+)?)\s*(?:<=|≤|<)\s*(?P<t>\d+(?:\.\d+)?\s*[a-z]+)")
_OPERATOR_RE = re.compile(r"\+\+|\|\||[-+*/]")


# ---------------------------------------------------------------------------
# Reading one `@inv` argument (pure)
# ---------------------------------------------------------------------------

def paren_args(arg: str) -> list:
    """The comma-separated arguments inside the head's parentheses, stripped:
    `atomic(|S|, <E>)` → ["|S|", "<E>"]; [] with no parentheses. Commas inside
    nested brackets do not split."""
    start = arg.find("(")
    if start < 0:
        return []
    out, depth, cur = [], 0, []
    for ch in arg[start + 1:]:
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            if depth == 0:
                break
            depth -= 1
        elif ch == "," and depth == 0:
            out.append("".join(cur).strip())
            cur = []
            continue
        cur.append(ch)
    out.append("".join(cur).strip())
    return [a for a in out if a]


def keyless(arg: str) -> bool:
    return not paren_args(arg)


def field_args(arg: str) -> list:
    """The fields a head names: in its parentheses (`unique(email)`), or after a
    colon, the older way of writing one (`unique:email`)."""
    found = paren_args(arg)
    if not found and ":" in arg and "(" not in arg:
        found = [a.strip() for a in arg.split(":", 1)[1].split(",") if a.strip()]
    return found


class GlyphRef(NamedTuple):
    kind: str                        # "store" | "event"
    name: str
    text: str                        # as written: `|Orders|`, `<Placed>`


def glyph_refs(arg: str) -> list:
    """The stores and events an argument names, in written order."""
    out = []
    for m in _GLYPH_REF_RE.finditer(arg):
        kind = "store" if m.group("store") is not None else "event"
        out.append(GlyphRef(kind, (m.group(kind) or "").strip(), m.group(0)))
    return out


def chain(arg: str, sep: str) -> list:
    """`layers(ui > data)` with sep ">" → ["ui", "data"]."""
    inner = ",".join(paren_args(arg))
    return [p.strip() for p in inner.split(sep) if p.strip()]


def closure(chains) -> frozenset:
    """(earlier, later) for every pair the chains order, closed transitively."""
    pairs = {(a, b) for ch in chains for i, a in enumerate(ch) for b in ch[i + 1:]}
    while True:
        more = {(a, d) for a, b in pairs for c, d in pairs if b == c} - pairs
        if not more:
            return frozenset(pairs)
        pairs |= more


def bound_ok(arg: str) -> bool:
    """`depth <= N` with N a positive integer."""
    m = _BOUND_RE.match(arg)
    return bool(m and m.group("n").isdigit() and int(m.group("n")) > 0)


def lag_text(arg: str) -> Optional[str]:
    """The bound of `consistent(eventual, lag<5s)` as written (`5s`): how far
    behind its source the store may be. None when no argument states one."""
    found = (_LAG_RE.match(a) for a in paren_args(arg))
    return next((m.group("t").strip() for m in found if m), None)


def value_op_over_state(payload: Optional[str]) -> bool:
    """A value-operator update over the store's own state: `${state.n} + 1`."""
    text = payload or ""
    if "${state." not in text:
        return False
    return bool(_OPERATOR_RE.search(re.sub(r"\$\{[^}]*\}", "", text)))


def sla_percentiles(arg: Optional[str]) -> list:
    """(percentile, duration text) of an `@sla` argument: `p99<800ms` → [(99.0, "800ms")]."""
    return [(float(m.group("p")), m.group("t").replace(" ", ""))
            for m in _SLA_RE.finditer(arg or "")]


def squash(text: str) -> str:
    return re.sub(r"\s+", "", text)


# ---------------------------------------------------------------------------
# The document's invariants and the facts the rules read
# ---------------------------------------------------------------------------

class Inv(NamedTuple):
    """One `@inv`: where it is written (a node, a wire, a block), its anchor's
    glyph text, its argument and line, and the node ids that act for the anchor
    (a node and its expansion, a wire's source, a block's members)."""
    where: str
    anchor: str
    arg: str
    line: int
    actors: tuple
    head: str


def mods_of(mods) -> list:
    return [arg or "" for name, arg in mods if name == "inv"]


def mod_arg(mods, name: str) -> Optional[str]:
    return next(("" if a is None else a for n, a in mods if n == name), None)


def expansion_ids(graph, nid: str, walk) -> tuple:
    """nid and every node of its `:= { … }` expansion, nested ones included."""
    sub = graph.expansions.get(nid)
    if sub is None:
        return (nid,)
    return (nid,) + tuple(x for g, _o, _l in walk(sub) for x in g.nodes)


def glyph_pattern(name: str, delims: Optional[dict]) -> "re.Pattern":
    """The node as written: its name inside its kind's delimiters (`[A]`, `|S|`),
    so `[A]` never matches `[AB]`; a kind with no delimiters (a state) is the bare
    name, not glued to a longer word."""
    op, cl = (delims or {}).get("open") or "", (delims or {}).get("close") or ""
    if op:
        return re.compile(re.escape(op) + r"\s*" + re.escape(name) + r"\s*" + re.escape(cl))
    return re.compile(r"(?<![\w.-])" + re.escape(name) + r"(?![\w-])")


def locate(code: list, arg: str, glyph: "re.Pattern", fallback: int) -> int:
    """The 1-based line whose code writes `@inv arg`: among those that write the
    anchor's glyph, the fallback (the anchor's own line) when it is one, else the
    first; with no such line, the first line writing the `@inv`, else the fallback."""
    want = squash(f"@inv{arg}")
    hits = [n for n, text in enumerate(code, start=1) if want in squash(text)]
    named = [n for n in hits if glyph.search(code[n - 1])]
    if fallback in named:
        return fallback
    return (named or hits or [fallback])[0]


def block_line(code: list, arg: str, head: int, close: int) -> int:
    """The line of a block's `@inv arg`: its head when the head writes it, else
    its closing `}` (a block with no close line keeps its head)."""
    if head and squash(f"@inv{arg}") in squash(code[head - 1]):
        return head
    return close or head


class Facts:
    """What this module's rules read off one check.Doc, each on first use."""

    def __init__(self, ck, doc):
        self.ck = ck
        self.doc = doc

    @cached_property
    def code(self) -> list:
        """Every line as the walk read it, strings intact: its comment cut (a
        dialect's comment markers too), a block string folded to one value and
        its body lines blank."""
        return [c.raw for c in self.doc.walk.codes]

    @cached_property
    def nodes(self) -> dict:
        out = {}
        for g, _o, _l in self.doc.graphs:
            for nid, n in g.nodes.items():
                out.setdefault(nid, n)
        return out

    @cached_property
    def mods(self) -> dict:
        """{node id: [(name, arg)]} over every occurrence in every graph."""
        out = {}
        for g, _o, _l in self.doc.graphs:
            for nid, n in g.nodes.items():
                mine = out.setdefault(nid, [])
                mine += [p for p in n.mods if p not in mine]
        return out

    def kind(self, nid: str) -> str:
        n = self.nodes.get(nid)
        return n.kind if n is not None else ""

    def label(self, nid: str) -> str:
        n = self.nodes.get(nid)
        return f"`{core_graph.node_label(n)}`" if n is not None else f"`{nid}`"

    def ids_named(self, kind: str, name: str) -> list:
        return [nid for nid, n in self.nodes.items() if n.kind == kind and n.name == name]

    @cached_property
    def invs(self) -> list:
        """Every `@inv` of the document, in line order, each once."""
        found = {}
        walk, node_lines = core_graph.walk_depth, core_graph.node_lines
        for g, _o, _l in self.doc.graphs:
            lines = node_lines(g, notes=False)
            for nid, n in g.nodes.items():
                args = mods_of(n.mods)
                glyph = glyph_pattern(n.name, self.delims(n.kind)) if args else None
                for arg in args:
                    line = locate(self.code, arg, glyph, lines.get(nid, 0))
                    self._add(found, "node", self.label(nid), arg, line,
                              expansion_ids(g, nid, walk))
            for e in g.edges:
                if e.implied:
                    continue
                # e.src_mods are also the source node's mods, read above.
                for arg in mods_of(e.mods):
                    self._add(found, "wire", self.label(e.src), arg, e.line, (e.src,))
            for b in getattr(g, "blocks", None) or []:
                head_line, close_line = b.lines
                actors = tuple(dict.fromkeys(list(b.subject) + list(b.refs) + list(b.members)))
                for arg in mods_of(b.modifiers):
                    self._add(found, "block", f"`{b.header}`", arg,
                              block_line(self.code, arg, head_line, close_line), actors)
        return sorted(found.values(), key=lambda i: (i.line, i.arg, i.anchor))

    def _add(self, found: dict, where: str, anchor: str, arg: str, line: int, actors):
        """One written `@inv` is one invariant: a second reading of the same
        argument on the same line (a node's and its block header's) adds its
        actors to the first."""
        key = (arg, line)
        first = found.get(key)
        if first is None:
            found[key] = Inv(where, anchor, arg, line, tuple(actors), self.ck.inv_head(arg))
        else:
            merged = tuple(dict.fromkeys(first.actors + tuple(actors)))
            found[key] = first._replace(actors=merged)

    def delims(self, kind: str) -> Optional[dict]:
        return core_graph.kind_spec(kind) or core_graph.GLYPH_KINDS.get(kind)

    def recognised(self) -> list:
        return [i for i in self.invs if i.head in self.doc.inv_heads]

    @cached_property
    def flows(self) -> list:
        return [w for w in self.doc.sc.wires if w.role == "flow"
                and not getattr(w.edge, "implied", None)]

    def writes(self, actors: tuple, sid: str) -> bool:
        """Some actor writes the store: a writer by declaration, ownership or a
        write flow, or a flow into it whose mode is unknown."""
        if set(actors) & set(self.doc.writers(sid)):
            return True
        return any(w.src in actors and w.dst == sid and self.doc.access_mode(w) == "unknown"
                   for w in self.flows)

    def emits(self, actors: tuple, eid: str) -> bool:
        return any(w.src in actors and w.dst == eid for w in self.flows)

    @cached_property
    def owned(self) -> frozenset:
        """The names of the stores some `@owns` acquires (on a node or a block)."""
        args = [a for mods in self.mods.values() for n, a in mods if n == "owns"]
        args += [a for g, _o, _l in self.doc.graphs for b in getattr(g, "blocks", None) or []
                 for n, a in b.modifiers if n == "owns"]
        return frozenset(r.name for a in args for r in glyph_refs(a or "") if r.kind == "store")

    def loc(self, nid: str) -> Optional[str]:
        arg = mod_arg(self.mods.get(nid, ()), "loc")
        return arg.strip() if arg else None

    @cached_property
    def tiers(self) -> frozenset:
        return frozenset(t for t in (self.loc(nid) for nid in self.nodes) if t)


def facts_of(ck, doc) -> Facts:
    """The Facts of a document, built once and kept on it."""
    found = doc.__dict__.get("_inv_facts")
    if found is None:
        found = doc.__dict__["_inv_facts"] = Facts(ck, doc)
    return found


# ---------------------------------------------------------------------------
# SGC301 inv-unchecked
# ---------------------------------------------------------------------------

def find_unchecked(ck, f: Facts):
    """A condition on a transition (`S -<T>-> D @inv cond`) is its guard (RFC
    0005): what the machine does, not a claim a check could hold it to."""
    guards = {e.line for g, _o, _l in f.doc.graphs if g.role == "state" for e in g.edges}
    for inv in f.invs:
        if inv.head in f.doc.inv_heads or (inv.where == "wire" and inv.line in guards):
            continue
        yield ck.Hit(inv.line, f"`@inv {inv.arg}` is taken on trust: no recognised "
                               "invariant states it",
                     f"`{inv.arg}` is taken on trust. Is there a recognised invariant "
                     "that states it?",
                     anchor=("line", inv.line), scopes=(("inv", inv.arg),))


# ---------------------------------------------------------------------------
# SGC302 inv-dangling
# ---------------------------------------------------------------------------

def find_dangling(ck, f: Facts):
    for inv in f.recognised():
        if inv.head == "agrees":
            yield from unnamed_subject_hits(ck, f, inv)
            continue
        if inv.head == "inverse":
            yield from unnamed_step_hits(ck, f, inv)
            continue
        if inv.head == "ranks":
            yield from unranked_hits(ck, f, inv)
            continue
        missing = [r for r in glyph_refs(inv.arg) if not drawn(f, r)]
        if missing:
            yield from (undrawn_hit(ck, f, inv, r) for r in missing)
        elif inv.head == "atomic":
            yield from untouched_hits(ck, f, inv)
        elif inv.head == "lock-order":
            yield from unowned_hits(ck, f, inv)
        if inv.head == "layers":
            yield from unused_tier_hits(ck, f, inv)
        if inv.head in CONVERSION_HEADS:
            yield from misplaced_conversion_hits(ck, f, inv)


def drawn(f: Facts, ref: GlyphRef) -> bool:
    """The design draws the glyph, or (a store) some `@owns` acquires it."""
    return bool(f.ids_named(ref.kind, ref.name)) or (ref.kind == "store"
                                                     and ref.name in f.owned)


def dangling_hit(ck, inv: Inv, statement: str, ask: str, fix: str):
    return ck.Hit(inv.line, statement, ask, anchor=("line", inv.line), fix=fix,
                  scopes=(("inv", inv.arg),))


def undrawn_hit(ck, f: Facts, inv: Inv, ref: GlyphRef):
    names = {n.name for n in f.nodes.values() if n.kind == ref.kind}
    names = sorted(names | f.owned if ref.kind == "store" else names)
    near = ck.nearest_name(ref.name, names)
    shown = f"|{near}|" if ref.kind == "store" else f"<{near}>"
    hint = f" Did you mean `{shown}`?" if near else ""
    return dangling_hit(
        ck, inv, f"`@inv {inv.arg}` names `{ref.text}`, which the design never draws",
        f"`{ref.text}` appears nowhere in the design.{hint or ' What should it name?'}",
        f"write `{shown}`" if near else "name a glyph the design draws")


def untouched_hits(ck, f: Facts, inv: Inv):
    for ref in glyph_refs(inv.arg):
        ids = f.ids_named(ref.kind, ref.name)
        touched = any(f.writes(inv.actors, i) if ref.kind == "store" else
                      f.emits(inv.actors, i) for i in ids)
        if touched:
            continue
        verb = "writes" if ref.kind == "store" else "emits"
        yield dangling_hit(
            ck, inv, f"{inv.anchor} never {verb} `{ref.text}`, which `@inv {inv.arg}` names",
            f"{inv.anchor} never {verb} `{ref.text}`. Which effect does `atomic` mean?",
            f"name what {inv.anchor} {verb}, or move the `@inv` to the node that does")


def unowned_hits(ck, f: Facts, inv: Inv):
    for ref in glyph_refs(inv.arg):
        if ref.kind == "store" and ref.name not in f.owned:
            yield dangling_hit(
                ck, inv, f"`{ref.text}` is in `@inv {inv.arg}` but no `@owns` acquires it",
                f"No `@owns` acquires `{ref.text}`. Which resource does the order mean?",
                f"name a resource an `@owns` acquires, or drop `{ref.text}` from the order")


class Subject(NamedTuple):
    """One argument of `agrees(…)`: as written, the kind of glyph it writes (None
    for a bare name, "" for what is neither), its name, and the component it names."""
    text: str
    kind: Optional[str]
    name: str
    nid: Optional[str]


def agree_subjects(f: Facts, inv: Inv) -> list:
    """The arguments of `agrees(…)`, in written order. A component is named by
    its glyph (`[A]`) or, as a `@write(…)` list names a principal, bare (`A`)."""
    out = []
    for text in paren_args(inv.arg):
        body = text.lstrip(GLYPH_PREFIXES).strip()
        m = ANY_GLYPH_RE.fullmatch(body)
        if m:
            kind, name = OPEN_TO_KIND.get(body[0], ""), body[1:-1].strip()
        elif _BARE_NAME_RE.fullmatch(body):
            kind, name = None, body
        else:
            kind, name = "", body
        ids = f.ids_named(AGREES_KIND, name) if kind in (None, AGREES_KIND) else []
        out.append(Subject(text, kind, name, ids[0] if ids else None))
    return out


def unnamed_subject_hits(ck, f: Facts, inv: Inv):
    """`agrees(…)` naming what is no component the design draws, or fewer than
    two components: there is nothing to compare."""
    found = agree_subjects(f, inv)
    for s in found:
        if s.nid is not None:
            continue
        if s.kind in (None, AGREES_KIND):
            names = sorted({n.name for n in f.nodes.values() if n.kind == AGREES_KIND})
            near = ck.nearest_name(s.name, names)
            hint = f" Did you mean `[{near}]`?" if near else ""
            yield dangling_hit(
                ck, inv, f"`@inv {inv.arg}` names `{s.text}`, which is no component "
                         "the design draws",
                f"No component is called `{s.name}`.{hint or ' Which component is meant?'}",
                f"write `[{near}]`" if near else "name a component the design draws")
        else:
            yield dangling_hit(
                ck, inv, f"`@inv {inv.arg}` names `{s.text}`, which is no component: "
                         "`agrees` compares what components answer",
                f"`{s.text}` is no component. Which components give the same answer?",
                "name the components (`[A]`, `[B]`); `derived(…)` says one store is "
                "computed from another, `{A} <=> {B}` that two shapes hold the same")
    if len({s.text if s.nid is None else s.nid for s in found}) < 2:
        yield dangling_hit(
            ck, inv, f"`@inv {inv.arg}` names fewer than two components",
            "`agrees` compares components. Which ones give the same answer?",
            "two or more components in parentheses (`@inv agrees([A], [B])`)")


class Step(NamedTuple):
    """One argument of `inverse(…)`: as written, what it names ("op", "event", ""
    for a glyph that is neither, None for a name the design never writes) and
    the name."""
    text: str
    kind: Optional[str]
    name: str


def op_names(f: Facts) -> list:
    """The op names calls are written with (`: name(…)`), in written order."""
    found = (_OP_NAME_RE.match(w.call.op or "") for w in f.flows if w.call is not None)
    return list(dict.fromkeys(m.group(1) for m in found if m))


def trigger_name(label: str) -> str:
    """A transition's trigger as an event name: `<Advance>` → "Advance"."""
    return label[1:-1].strip() if label.startswith("<") and label.endswith(">") else ""


def event_names(f: Facts) -> list:
    """The events the design draws and the triggers its machines name."""
    drawn = [n.name for n in f.nodes.values() if n.kind == "event"]
    triggers = [trigger_name(t.label) for m in state_rules.facts_of(f.doc).machines
                for t in m.transitions]
    return list(dict.fromkeys(n for n in drawn + triggers if n))


def inverse_steps(f: Facts, inv: Inv) -> list:
    """The arguments of `inverse(…)`, in written order. An op is named bare, as a
    call writes it (`undo`, `undo()`); an event by its glyph (`<Retreat>`) or
    bare. A bare name that is both is the op."""
    ops, events = set(op_names(f)), {n.lower() for n in event_names(f)}
    out = []
    for text in paren_args(inv.arg):
        body = text.lstrip(GLYPH_PREFIXES).strip()
        bare = _OP_ARG_RE.fullmatch(body)
        if bare:
            name = bare.group(1)
            kind = "op" if name in ops else "event" if name.lower() in events else None
        elif ANY_GLYPH_RE.fullmatch(body) and OPEN_TO_KIND.get(body[0]) == "event":
            name = body[1:-1].strip()
            kind = "event" if name.lower() in events else None
        else:
            name, kind = body, ""
        out.append(Step(text, kind, name))
    return out


def unnamed_step_hits(ck, f: Facts, inv: Inv):
    """`inverse(…)` naming what is no op a call is written with and no event, or
    not naming two things: there is nothing to pair."""
    found = inverse_steps(f, inv)
    for s in found:
        if s.kind:
            continue
        if s.kind is None:
            glyph = s.text.lstrip(GLYPH_PREFIXES).startswith("<")
            known = event_names(f) if glyph else op_names(f) + event_names(f)
            near = ck.nearest_name(s.name, sorted(known))
            shown = f"<{near}>" if near and (glyph or near not in op_names(f)) else near
            what = "no event the design draws" if glyph else (
                "no op a call is written with and no event")
            yield dangling_hit(
                ck, inv, f"`@inv {inv.arg}` names `{s.text}`, which is {what}",
                f"`{s.text}` is {what}." + (f" Did you mean `{shown}`?" if near else
                                           " What does it name?"),
                f"write `{shown}`" if near else "name an op some call is written with "
                                                "(`: undo(…)`), or an event")
        else:
            yield dangling_hit(
                ck, inv, f"`@inv {inv.arg}` names `{s.text}`, which is no op and no "
                         "event: `inverse` pairs what is done with what undoes it",
                f"`{s.text}` is no op and no event. What is done, and what undoes it?",
                "name the two ops as calls write them (`inverse(apply, undo)`) or the "
                "two events (`inverse(<Advance>, <Retreat>)`); `{A} <=> {B}` says two "
                "shapes convert both ways")
    if len(found) != 2:
        yield dangling_hit(
            ck, inv, f"`@inv {inv.arg}` does not name two things: what is done, then "
                     "what undoes it",
            "`inverse` pairs what is done with what undoes it. Which two?",
            "two ops or two events in parentheses (`@inv inverse(apply, undo)`)")


class Ranked(NamedTuple):
    """One name of a `ranks(…)` chain: as written, what it names ("principal",
    "case", "" for a glyph that is neither, None for a name the design never
    writes), the name, and the principal's node."""
    text: str
    kind: Optional[str]
    name: str
    nid: Optional[str]

    @property
    def key(self) -> str:
        return self.nid or f"{self.kind}:{self.name}"


def case_names(f: Facts) -> list:
    """Every case some field of a written shape lists (`role: viewer / admin`)."""
    found = [c for g, _o, _l in f.doc.graphs
             for fields in (getattr(g, "shapes", None) or {}).values()
             for fld in fields for c in fld.cases]
    return list(dict.fromkeys(found))


def principal_named(f: Facts, name: str, kinds: tuple = RANK_KINDS) -> Optional[str]:
    """The component or actor a name means, as a `@write(…)` list reads it: the
    exact name first, then a generic role's base name (`Worker` → `[Worker<N>]`)."""
    for test in (lambda n: n.name == name, lambda n: n.base_name == name):
        hit = next((nid for nid, n in f.nodes.items()
                    if n.kind in kinds and not n.is_hole and test(n)), None)
        if hit:
            return hit
    return None


def ranked(f: Facts, text: str, cases: frozenset) -> Ranked:
    """One name of a chain. A principal is named bare, as a `@write(…)` list
    names it, or by its glyph (`[Editor]`, `(Admin)`); a case bare. A bare name
    that is both is the principal."""
    body = text.lstrip(GLYPH_PREFIXES).strip()
    if ANY_GLYPH_RE.fullmatch(body):
        kind, name = OPEN_TO_KIND.get(body[0], ""), body[1:-1].strip()
        nid = principal_named(f, name, (kind,)) if kind in RANK_KINDS else None
        return Ranked(text, ("principal" if nid else None) if kind in RANK_KINDS else "",
                      name, nid)
    if not _BARE_NAME_RE.fullmatch(body):
        return Ranked(text, "", body, None)
    nid = principal_named(f, body)
    kind = "principal" if nid else "case" if body in cases else None
    return Ranked(text, kind, body, nid)


def rank_chains(f: Facts, inv: Inv) -> list:
    """The chains of `ranks(a < b, c < b)`, lowest first: one list of Ranked per
    comma-separated argument (`<=` and `≤` read as `<`)."""
    cases = frozenset(case_names(f))
    return [[ranked(f, p.strip(), cases) for p in _RANK_SEP_RE.split(arg) if p.strip()]
            for arg in paren_args(inv.arg)]


def unranked_hits(ck, f: Facts, inv: Inv):
    """`ranks(…)` naming what is no component or actor the design draws and no
    case a field lists, or ordering nothing: there is no order to hold rights to."""
    chains = rank_chains(f, inv)
    known, clean = None, True
    for r in (r for ch in chains for r in ch):
        if r.kind:
            continue
        clean = False
        if r.kind is None:
            if known is None:
                known = sorted({n.base_name for n in f.nodes.values()
                                if n.kind in RANK_KINDS and not n.is_hole}
                               | set(case_names(f)))
            near = ck.nearest_name(r.name, known)
            yield dangling_hit(
                ck, inv, f"`@inv {inv.arg}` names `{r.text}`, which is no component "
                         "or actor the design draws and no case a field lists",
                f"Nothing in the design is called `{r.name}`."
                + (f" Did you mean `{near}`?" if near else " Which role is meant?"),
                f"write `{near}`" if near else
                "name a component or an actor, or list the roles as a field's cases "
                "(`role: viewer / editor / admin`)")
        else:
            yield dangling_hit(
                ck, inv, f"`@inv {inv.arg}` names `{r.text}`, which is no principal "
                         "and no case: `ranks` orders who may do what",
                f"`{r.text}` is no component, actor or case. Which roles are ranked?",
                "name components or actors as a `@write(…)` list does, or the cases "
                "of a field, lowest first (`ranks(Viewer < Editor < Admin)`)")
    if clean and not any(len(ch) > 1 for ch in chains):
        yield dangling_hit(
            ck, inv, f"`@inv {inv.arg}` ranks nothing above anything",
            "`ranks` orders roles, lowest first. Which is above which?",
            "two or more names with `<` between them "
            "(`@inv ranks(Viewer < Editor < Admin)`)")


def conversions_at(f: Facts, line: int) -> list:
    """The conversions written on a line: a `=>` between two data glyphs."""
    return [e for g, _o, _l in f.doc.graphs for e in g.edges
            if e.line == line and e.kind == "=>" and not e.implied
            and f.kind(e.src) == "data" and f.kind(e.dst) == "data"]


def field_names(f: Facts, nid: str) -> dict:
    """{plain name: name as written} of the fields a data glyph's own shape writes."""
    out = {}
    for g, _o, _l in f.doc.graphs:
        for fld in (getattr(g, "shapes", None) or {}).get(nid, ()):
            out.setdefault(plain_key(fld.name), fld.name)
    return out


def misplaced_conversion_hits(ck, f: Facts, inv: Inv):
    """`lossless` / `drops(…)` on a line that writes no conversion; `drops(…)`
    naming what is no field of the source's written shape."""
    found = conversions_at(f, inv.line)
    if not found:
        yield dangling_hit(
            ck, inv, f"`@inv {inv.arg}` is on no conversion between two data shapes",
            f"`{inv.head}` says what a conversion keeps. Which conversion is meant?",
            "write it on the conversion's line (`{A} => {B} @inv " + inv.head + "…`)")
        return
    if inv.head != "drops":
        return
    for e in found:
        have = field_names(f, e.src)
        for name in paren_args(inv.arg) if have else ():
            if plain_key(name) not in have:
                yield dangling_hit(
                    ck, inv, f"`@inv {inv.arg}` names `{name}`, which is no field of "
                             f"{f.label(e.src)}",
                    f"`{name}` is no field of {f.label(e.src)}. Which field is dropped?",
                    f"name a field of {f.label(e.src)}")


def unplaced_fields(f: Facts, e) -> list:
    """The fields of a conversion's source that go nowhere, as its shape writes
    them: the target has none of that name, no line of the conversion's body
    (Edge.mapping) names it as a source, and no `drops(…)` on the conversion
    names it. [] when either shape is not written."""
    src, dst = field_names(f, e.src), field_names(f, e.dst)
    if not src or not dst:
        return []
    placed = set(dst)
    placed |= {plain_key(x) for m in e.mapping or () for x in m.sources}
    placed |= {plain_key(x) for a in mods_of(e.mods) if f.ck.inv_head(a) == "drops"
               for x in paren_args(a)}
    return [name for key, name in src.items() if key not in placed]


def unplaced_field_hits(ck, f: Facts, inv: Inv):
    """`lossless` on a conversion that carries a body, with a source field the
    target has not by name and no line of the body places. Without a body the
    claim is taken as stated: a renamed field cannot be told from a lost one."""
    for e in conversions_at(f, inv.line):
        gone = unplaced_fields(f, e) if e.mapping is not None else []
        if not gone:
            continue
        names = ", ".join(f"`{x}`" for x in gone)
        it = "it" if len(gone) == 1 else "them"
        yield contradicted_hit(
            ck, inv, f"`@inv {inv.arg}` says nothing is lost, yet {f.label(e.src)} has "
                     f"{names}, which {f.label(e.dst)} does not, and no line of the "
                     f"conversion's body says where {'it goes' if len(gone) == 1 else 'they go'}",
            f"Where {'does' if len(gone) == 1 else 'do'} {names} of {f.label(e.src)} go?",
            f"a line for {it} in the body (`{gone[0]} => …`), or `@inv "
            f"drops({', '.join(gone)})` in place of `lossless`")


def kept_field_hits(ck, f: Facts, inv: Inv):
    """`drops(x)` on a conversion whose target's written shape still has `x`."""
    for e in conversions_at(f, inv.line):
        have = field_names(f, e.dst)
        for name in paren_args(inv.arg):
            if plain_key(name) in have:
                yield contradicted_hit(
                    ck, inv, f"`@inv {inv.arg}` says `{name}` is dropped, yet "
                             f"{f.label(e.dst)} has it",
                    f"{f.label(e.dst)} has `{name}`. Is it dropped or kept?",
                    f"take `{name}` out of `drops(…)`, or out of {f.label(e.dst)}'s shape")


def unused_tier_hits(ck, f: Facts, inv: Inv):
    for tier in chain(inv.arg, ">"):
        if tier not in f.tiers:
            near = ck.nearest_name(tier, sorted(f.tiers))
            hint = f" Did you mean `{near}`?" if near else ""
            yield dangling_hit(
                ck, inv, f"the tier `{tier}` in `@inv {inv.arg}` is on no `@loc`",
                f"No node carries `@loc({tier})`.{hint or ' Which tier is meant?'}",
                f"write `{near}`" if near else f"put `@loc({tier})` on its nodes")


# ---------------------------------------------------------------------------
# SGC303 inv-contradicted
# ---------------------------------------------------------------------------

def find_contradicted(ck, f: Facts):
    for inv in f.recognised():
        if inv.head == "immutable":
            yield from immutable_hits(ck, f, inv)
        elif inv.head == "idempotent" and keyless(inv.arg):
            yield from counter_hits(ck, f, inv)
        elif inv.head in BOUND_HEADS and not bound_ok(inv.arg):
            yield contradicted_hit(
                ck, inv, f"`@inv {inv.arg}` states no positive integer bound",
                f"`{inv.arg}` gives no positive whole number. What is the bound?",
                f"a positive whole number after `<=` (`@inv {inv.head} <= 8`)")
        elif inv.head == "ordered" and keyless(inv.arg):
            yield from unordered_hits(ck, f, inv)
        elif inv.head == "consistent":
            yield from unbounded_lag_hits(ck, f, inv)
        elif inv.head == "pure":
            yield from impure_hits(ck, f, inv)
        elif inv.head == "derived":
            yield from underived_hits(ck, f, inv)
        elif inv.head in ("commutative", "convergent"):
            yield from order_bound_hits(ck, f, inv)
        elif inv.head == "drops":
            yield from kept_field_hits(ck, f, inv)
        elif inv.head == "lossless":
            yield from unplaced_field_hits(ck, f, inv)
        elif inv.head == "agrees":
            yield from disagreeing_hits(ck, f, inv)
        elif inv.head == "inverse":
            yield from not_taken_back_hits(ck, f, inv)
        elif inv.head == "ranks":
            yield from outranked_hits(ck, f, inv)
        elif inv.head in FIELD_HEADS and not field_args(inv.arg):
            yield contradicted_hit(
                ck, inv, f"`@inv {inv.arg}` names no field",
                f"`{inv.head}` on which field?",
                f"the field in parentheses (`@inv {inv.head}(id)`)")


def contradicted_hit(ck, inv: Inv, statement: str, ask: str, fix: str):
    return ck.Hit(inv.line, statement, ask, anchor=("line", inv.line), fix=fix,
                  scopes=(("inv", inv.arg),))


def subjects(f: Facts, inv: Inv, kinds: tuple) -> list:
    """The glyphs an invariant is about: those of `kinds` its argument names, else
    its anchor when it is one of them."""
    named = [i for r in glyph_refs(inv.arg) for i in f.ids_named(r.kind, r.name)
             if f.kind(i) in kinds]
    if named:
        return named
    return [a for a in inv.actors[:1] if f.kind(a) in kinds]


def lag_seconds(f: Facts, inv: Inv) -> Optional[float]:
    """The seconds of the invariant's `lag<t`; None when it states none, or one
    that is no positive duration."""
    seconds = f.doc.sim.duration(lag_text(inv.arg))
    return seconds if seconds else None


def unbounded_lag_hits(ck, f: Facts, inv: Inv):
    """`consistent(lag<t)` with a t that is no positive duration."""
    text = lag_text(inv.arg)
    if text is None or lag_seconds(f, inv) is not None:
        return
    yield contradicted_hit(
        ck, inv, f"`@inv {inv.arg}` states no duration for its `lag`",
        f"`lag<{text}` gives no time. How far behind may {inv.anchor} be?",
        "a positive duration after `lag<` (`@inv consistent(eventual, lag<5s)`)")


def immutable_hits(ck, f: Facts, inv: Inv):
    for sid in subjects(f, inv, ("store",)):
        n, label = f.nodes[sid], f.label(sid)
        if n.is_mutable:
            yield contradicted_hit(
                ck, inv, f"{label} is a mutable `~|…|` store, yet declared `@inv immutable`",
                f"{label} is declared mutable and immutable. Which is it?",
                "the plain `|S|` kind for a write-once store, or drop `immutable`")
            continue
        for w in f.flows:
            if w.dst == sid and value_op_over_state(w.payload):
                yield contradicted_hit(
                    ck, inv, f"{f.label(w.src)} updates {label} over its own state "
                             f"(`{w.payload}`), yet it is declared `@inv immutable`",
                    f"{f.label(w.src)} changes {label} in place. How is it immutable?",
                    "a store kind that matches the writes, or drop `immutable`")
                break


def counter_hits(ck, f: Facts, inv: Inv):
    for w in f.flows:
        if w.src in inv.actors and f.kind(w.dst) == "store" and value_op_over_state(w.payload):
            yield contradicted_hit(
                ck, inv, f"{f.label(w.src)} updates {f.label(w.dst)} by `{w.payload}` on "
                         "every call, yet `@inv idempotent` names no key",
                f"{f.label(w.src)} changes {f.label(w.dst)} on every call. How is a "
                "repeat idempotent without a key?",
                "`@inv idempotent(key)`: the key a repeat is recognised by")
            return


def counted(f: Facts, nid: str, w) -> bool:
    """The consumer runs as several instances: `×N` (N > 1 or symbolic) on it or
    on the flow into it."""
    arg = mod_arg(f.mods.get(nid, ()), "×") or getattr(w.edge, "card", None)
    return bool(arg) and not (arg.strip().isdigit() and int(arg) <= 1)


def unordered_hits(ck, f: Facts, inv: Inv):
    for sid in subjects(f, inv, ("event", "store")):
        if not f.nodes[sid].is_stream:
            continue
        for w in f.flows:
            if w.src != sid or not counted(f, w.dst, w):
                continue
            if mod_arg(f.mods.get(w.dst, ()), "owns") is not None:
                continue
            yield contradicted_hit(
                ck, inv, f"{f.label(sid)} is consumed by several {f.label(w.dst)} instances "
                         "with no owner, yet `@inv ordered` names no key",
                f"Several {f.label(w.dst)} instances consume {f.label(sid)}. How is the "
                "order kept without a key?",
                "`@inv ordered(key)` with key-partitioned consumers, or `@owns` on the "
                "consumer")
            break


def impure_hits(ck, f: Facts, inv: Inv):
    """`@inv pure` on a component whose own work has an effect. A `pure` written
    on one call is taken as stated: the call's callee may be pure for that op only."""
    if inv.where != "node":
        return
    facts = flow_rules.flow_facts(f.doc)
    for nid in inv.actors[:1]:
        if f.kind(nid) in flow_rules.NOT_CALLEES:
            continue
        eff = flow_rules.own_effect(facts, nid)
        if eff is not None:
            yield contradicted_hit(
                ck, inv, f"{inv.anchor} is declared `@inv pure`, yet it {eff.what}",
                f"{inv.anchor} {eff.what}. How is it pure?",
                "drop `pure`, move the effect to its caller, or declare what it calls "
                "`@inv pure` too")


def data_reach(f: Facts, sources: list, through: frozenset = frozenset()) -> set:
    """Every node data from the sources can reach: along a flow, and back along a
    flow into a store its caller may read. Nothing is carried on through a node
    of `through` (the derived stores: what one writer put there feeds no other)."""
    nxt = {}
    for w in f.flows:
        if w.src in through or w.dst in through:
            continue
        nxt.setdefault(w.src, set()).add(w.dst)
        if f.kind(w.dst) == "store" and f.doc.access_mode(w) != "write":
            nxt.setdefault(w.dst, set()).add(w.src)
    seen, todo = set(sources), list(sources)
    while todo:
        for n in nxt.get(todo.pop(), ()):
            if n not in seen:
                seen.add(n)
                todo.append(n)
    return seen


def underived_hits(ck, f: Facts, inv: Inv):
    """`@inv derived(|Src|, …)` on a store: it names a source, no actor writes the
    store directly, and every writer is reached by data from a source."""
    stores = [a for a in inv.actors[:1] if f.kind(a) == "store"]
    sources = [i for r in glyph_refs(inv.arg) if r.kind == "store"
               for i in f.ids_named("store", r.name) if i not in stores]
    if not stores:
        return
    if not sources:
        yield contradicted_hit(
            ck, inv, f"`@inv {inv.arg}` names no store {inv.anchor} is derived from",
            f"{inv.anchor} is derived from which store?",
            "the source stores in parentheses (`@inv derived(|Orders|)`)")
        return
    reach = data_reach(f, sources, frozenset(stores))
    named = ", ".join(f.label(s) for s in sources)
    for sid in stores:
        for src in dict.fromkeys(w.src for w in f.flows if w.dst == sid
                                 and f.doc.access_mode(w) in ("write", "rw", "unknown")):
            if f.kind(src) == "actor":
                yield contradicted_hit(
                    ck, inv, f"{f.label(src)} writes {f.label(sid)} directly, yet it is "
                             f"declared derived from {named}",
                    f"{f.label(src)} writes {f.label(sid)} itself. How is that derived "
                    f"from {named}?",
                    "route the write through the source, or drop `derived`")
            elif src not in reach:
                yield contradicted_hit(
                    ck, inv, f"{f.label(src)} writes {f.label(sid)} but nothing from "
                             f"{named} reaches it",
                    f"{f.label(src)} writes {f.label(sid)}. Where does it read {named}?",
                    f"a flow from {named} to {f.label(src)}, another source in "
                    "`derived(…)`, or drop `derived`")


def data_names(text: Optional[str]) -> tuple:
    """The data glyphs a payload or a return writes, by name, in written order."""
    return tuple(dict.fromkeys((m.group("data") or "").strip()
                               for m in _DATA_REF_RE.finditer(text or "")))


def signatures(f: Facts, nid: str) -> dict:
    """{op name: (data it is called with, data it returns)} over every call into a
    component that names an op, each the names written on any such call."""
    out = {}
    for w in f.flows:
        call = w.call
        m = _OP_NAME_RE.match(call.op or "") if w.dst == nid and call is not None else None
        if not m:
            continue
        takes, gives = out.setdefault(m.group(1), ([], []))
        takes += [n for n in data_names(call.op) if n not in takes]
        gives += [n for n in data_names(call.returns) if n not in gives]
    return out


def related_shapes(f: Facts) -> dict:
    """{data name: the names it is related to, itself included}: joined by a
    conversion (either way), as a sum and one of its cases, or as a shape and a
    shape one of its fields holds; closed over chains of those."""
    group = {}

    def join(a: str, b: str):
        ga, gb = group.setdefault(a, {a}), group.setdefault(b, {b})
        if ga is not gb:
            ga |= gb
            for x in gb:
                group[x] = ga

    name = lambda nid: f.nodes[nid].name if nid in f.nodes else ""
    for g, _o, _l in f.doc.graphs:
        for e in g.edges:
            if (e.kind == "=>" and not e.implied and f.kind(e.src) == "data"
                    and f.kind(e.dst) == "data"):
                join(name(e.src), name(e.dst))
        for did, cases in (getattr(g, "sums", None) or {}).items():
            for case in cases:
                join(name(did), case)
        for did, fields in (getattr(g, "shapes", None) or {}).items():
            for fld in fields:
                if fld.glyph:
                    join(name(did), fld.glyph)
    return group


def apart(mine: list, theirs: list, related: dict) -> bool:
    """Both sides write data and no shape of one is, or is related to, one of the
    other's."""
    if not mine or not theirs:
        return False
    return not any(b in related.get(a, {a}) for a in mine for b in theirs)


def disagreeing_hits(ck, f: Facts, inv: Inv):
    """`@inv agrees([A], [B])` where an op both are called with is written with
    unrelated data: called with shapes that share nothing, or returning shapes
    that share nothing, and no conversion, sum or field relating them. Ops only
    one of them has, and data either leaves unwritten, are not compared."""
    ids = list(dict.fromkeys(s.nid for s in agree_subjects(f, inv) if s.nid is not None))
    sigs = {nid: signatures(f, nid) for nid in ids}
    related = related_shapes(f) if len(ids) > 1 else {}
    shown = lambda names: ", ".join("`{" + n + "}`" for n in names)
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            for op, (a_takes, a_gives) in sigs[a].items():
                if op not in sigs[b]:
                    continue
                b_takes, b_gives = sigs[b][op]
                for verb, mine, theirs in (("is called with", a_takes, b_takes),
                                           ("returns", a_gives, b_gives)):
                    if not apart(mine, theirs, related):
                        continue
                    yield contradicted_hit(
                        ck, inv, f"`{op}` on {f.label(a)} {verb} {shown(mine)}, on "
                                 f"{f.label(b)} {shown(theirs)}, yet they are declared "
                                 f"`@inv {inv.arg}`",
                        f"`{op}` {verb} {shown(mine)} on {f.label(a)} and "
                        f"{shown(theirs)} on {f.label(b)}. How do they agree?",
                        "a conversion between the shapes (`{A} => {B}`, `{A} <=> {B}`), "
                        "the same shape on both, or drop `agrees`")


def labelled(t, name: str) -> bool:
    return trigger_name(t.label).lower() == name.lower()


def not_taken_back_hits(ck, f: Facts, inv: Inv):
    """`@inv inverse(<A>, <B>)` over a machine that names both triggers: a move
    `S -<A>-> T` between two named states where no `<B>` transition out of T
    returns to S or ends the machine (it goes elsewhere, or T drops `<B>`).
    Moves out of `+` and `_`, moves into `$` and self-loops are not judged: the
    machine does not say what state there is to return to. Two ops are taken as
    stated: what an op undoes is its effect, which no call writes."""
    steps = inverse_steps(f, inv)
    if len(steps) != 2 or any(s.kind != "event" for s in steps):
        return
    did, undo = steps[0].name, steps[1].name
    for m in state_rules.facts_of(f.doc).machines:
        if not any(labelled(t, undo) for t in m.transitions):
            continue
        for t in m.transitions:
            if not labelled(t, did) or t.src == t.dst:
                continue
            if t.src not in m.states or t.dst not in m.states:
                continue
            back = [b for b in m.outgoing(t.dst) if labelled(b, undo)]
            if any(b.dst == t.src or b.dst in m.end for b in back):
                continue
            src, dst = m.name(t.src), m.name(t.dst)
            where = (f"leads to `{m.name(back[0].dst)}`" if back else
                     f"is dropped in `{dst}`")
            yield contradicted_hit(
                ck, inv, f"`{m.owner_glyph}` moves `{src}` to `{dst}` on `{t.label}`, "
                         f"and `<{undo}>` {where}, not back to `{src}`, yet they are "
                         f"declared `@inv {inv.arg}`",
                f"After `{src} -{t.label}-> {dst}`, `<{undo}>` {where}. How does it "
                f"undo the move?",
                f"a transition `{dst} -<{undo}>-> {src}`, or drop `inverse`")


def may(f: Facts, nid: str, store: str, mode: str) -> bool:
    """The design gives the principal this access to the store by any means: a
    `@read(…)` / `@write(…)` list, a `@borrow` (one narrowed to the other mode
    aside), `@owns`, or a flow it draws between the two in that mode (one whose
    mode is unknown counts)."""
    doc = f.doc
    if mode in doc.declared_access(nid, store) or "owns" in doc.writers(store).get(nid, ()):
        return True
    if mode == "write" and nid in doc.writers(store):
        return True
    if any(a.mode == "borrow" and a.narrow is None and a.principal == nid and a.store == store
           for access, _nodes in doc.access_index.units for a in access):
        return True
    return any({w.src, w.dst} == {nid, store} and doc.access_mode(w) in (mode, "rw", "unknown")
               for w in f.flows)


def outranked_hits(ck, f: Facts, inv: Inv):
    """`@inv ranks(a < b)`: a name ranked above itself; and a store whose
    `@read(…)` / `@write(…)` list names a principal while one ranked above it has
    that access by no means the design writes (see `may`). Cases of a field are
    ordered and not judged: no list names them."""
    chains = [[r for r in ch if r.kind] for ch in rank_chains(f, inv)]
    shown = {r.key: r.name for ch in chains for r in ch}
    above = closure([r.key for r in ch] for ch in chains)
    looped = [shown[a] for a in shown if (a, a) in above]
    if looped:
        yield contradicted_hit(
            ck, inv, f"`@inv {inv.arg}` ranks `{looped[0]}` above itself",
            f"`{looped[0]}` is ranked above itself. Which order holds?",
            "an order with no name above itself")
        return
    missing = {}                      # (store, mode) → {higher key: [lower names]}
    for access, _nodes in f.doc.access_index.units:
        for a in access:
            if a.mode not in ("read", "write") or a.principal not in shown or not a.store:
                continue
            for hi in shown:
                if ((a.principal, hi) in above and hi in f.nodes
                        and not may(f, hi, a.store, a.mode)):
                    missing.setdefault((a.store, a.mode), {}).setdefault(hi, []).append(a.name)
    for (store, mode), found in missing.items():
        label, verb = f.label(store), mode
        higher = listing_of(shown[h] for h in shown if h in found)
        lower = listing_of(dict.fromkeys(n for ns in found.values() for n in ns))
        yield contradicted_hit(
            ck, inv, f"{label} lists {lower} in `@{mode}(…)` and not {higher}, ranked "
                     f"above by `@inv {inv.arg}`",
            f"{lower} may {verb} {label}; {higher}, ranked above, may not as written. "
            f"May {higher} {verb} it?",
            f"add {higher} to `@{mode}(…)` on {label}, or correct the order")


def listing_of(names) -> str:
    """`A`, `B` and `C` of the names, in the order given; "" for none."""
    quoted = [f"`{n}`" for n in names]
    if len(quoted) < 2:
        return "".join(quoted)
    return ", ".join(quoted[:-1]) + " and " + quoted[-1]


def order_bound_hits(ck, f: Facts, inv: Inv):
    """`@inv commutative` / `convergent` on a store a flow overwrites with a
    carried value (the last write wins, so order matters); `convergent` also on
    one updated by arithmetic over its own state (a repeat counts twice)."""
    for sid in subjects(f, inv, ("store",)):
        for w in f.flows:
            if w.dst != sid:
                continue
            payload = w.payload or ""
            if _BARE_REF_RE.match(payload):
                why, ask = "overwrites it with", "the last write wins"
            elif (inv.head == "convergent" and value_op_over_state(payload)
                    and _ARITHMETIC_RE.search(re.sub(r"\$\{[^}]*\}", "", payload))
                    and "++" not in payload and "||" not in payload):
                why, ask = "updates it by", "a repeat counts twice"
            else:
                continue
            yield contradicted_hit(
                ck, inv, f"{f.label(w.src)} {why} `{payload.strip()}`, yet {f.label(sid)} "
                         f"is declared `@inv {inv.head}`",
                f"{f.label(w.src)} {why} `{payload.strip()}`: {ask}. How is "
                f"{f.label(sid)} {inv.head}?",
                "a merge the store applies (a set union, a max, a keyed upsert), "
                f"`@inv serialised(…)` / `cas(…)` for writes that need an order, or drop "
                f"`{inv.head}`")
            break


# ---------------------------------------------------------------------------
# SGC307 inv-key-unknown
# ---------------------------------------------------------------------------

def plain_key(text: str) -> str:
    """A key as compared: its first dotted part, case and `_` / `-` aside."""
    return re.sub(r"[_-]", "", text.split(".", 1)[0]).lower()


def edit_distance(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, start=1):
        cur = [i]
        for j, y in enumerate(b, start=1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


def near_miss(key: str, fields: dict) -> Optional[str]:
    """The field a key most likely mistypes: one edit away (two for a key of
    eight or more characters), compared as plain keys; the nearest, then the
    first in name order. None when no field is that close."""
    k = plain_key(key)
    limit = 2 if len(k) >= 8 else 1
    found = sorted((edit_distance(k, p), name) for p, name in fields.items()
                   if abs(len(p) - len(k)) <= limit)
    return found[0][1] if found and found[0][0] <= limit else None


def shape_names(f: Facts) -> dict:
    """{data node id: {plain name: name as written}} of every written shape: its
    fields, and those of the shapes its fields hold, however deep (a key may be a
    field of an item the data carries)."""
    own, holds = {}, {}
    for g, _o, _l in f.doc.graphs:
        for did, fields in (getattr(g, "shapes", None) or {}).items():
            names = own.setdefault(did, {})
            for fld in fields:
                for n in (fld.name, fld.glyph):
                    if n:
                        names.setdefault(plain_key(n), n)
                if fld.shape:
                    holds.setdefault(did, []).append(fld.shape)
    out = {}
    for did in own:
        names, seen, todo = dict(own[did]), {did}, list(holds.get(did, ()))
        while todo:
            inner = todo.pop()
            if inner in seen:
                continue
            seen.add(inner)
            for k, v in own.get(inner, {}).items():
                names.setdefault(k, v)
            todo += holds.get(inner, ())
        out[did] = names
    return out


def guarded_shapes(f: Facts, inv: Inv, shapes: dict) -> list:
    """The shaped data an invariant's key can be a field of: the data glyph it is
    written on; else the data named on its own line (a call's payload and return);
    for a store or component, the data on every flow line into or out of it."""
    anchor = inv.actors[0] if inv.actors else ""
    if inv.where == "node" and f.kind(anchor) == "data":
        return [anchor] if anchor in shapes else []
    lines = {inv.line}
    if inv.where == "node":
        lines |= {w.line for w in f.flows if anchor in (w.src, w.dst)}
    found = []
    for n in sorted(lines):
        for m in _DATA_REF_RE.finditer(f.code[n - 1] if 0 < n <= len(f.code) else ""):
            found += f.ids_named("data", (m.group("data") or "").strip())
    return [d for d in dict.fromkeys(found) if d in shapes]


def find_key_unknown(ck, f: Facts):
    """A key that is no field of the data it guards and is a near miss of one that
    is (`ordr_id` against `order_id`). A key that resembles no field says nothing:
    most keys name a field of data the line does not show (the catalog's earlier
    key check, without the near miss, flagged every keyed invariant and no typo)."""
    shapes = shape_names(f)
    if not shapes:
        return
    for inv in f.recognised():
        if inv.head not in KEYED_HEADS:
            continue
        keys = [a for a in field_args(inv.arg) if _NAME_RE.fullmatch(a.split(".", 1)[0])]
        guarded = guarded_shapes(f, inv, shapes) if keys else []
        if not guarded:
            continue
        fields = {}
        for d in guarded:
            fields.setdefault(plain_key(f.nodes[d].name), f.nodes[d].name)
            for k, v in shapes[d].items():
                fields.setdefault(k, v)
        held = ", ".join(f.label(d) for d in guarded)
        for key in keys:
            if plain_key(key) in fields:
                continue
            near = near_miss(key, fields)
            if not near:
                continue
            yield ck.Hit(inv.line, f"`@inv {inv.arg}`: `{key}` is no field of {held}",
                         f"`{key}` is no field of {held}. Did you mean `{near}`?",
                         anchor=("line", inv.line), scopes=(("inv", inv.arg),),
                         fix=f"write `{near}`, or add `{key}` to the shape")


# ---------------------------------------------------------------------------
# SGC304 layer-inversion
# ---------------------------------------------------------------------------

def find_layer_inversion(ck, f: Facts):
    above = closure(chain(i.arg, ">") for i in f.recognised() if i.head == "layers")
    if not above:
        return
    for w in f.flows:
        if w.kind not in SYNC_KINDS or w.src == w.dst:
            continue
        lo, hi = f.loc(w.src), f.loc(w.dst)
        if lo and hi and (hi, lo) in above:
            src, dst = f.label(w.src), f.label(w.dst)
            yield ck.Hit(w.line, f"{src} ({lo}) calls {dst} ({hi}), a tier above it",
                         f"{src} ({lo}) calls {dst} ({hi}) above it. Is that upcall "
                         "intended?",
                         anchor=("wire", w.ident),
                         fix="correct the `@loc` or the `layers(…)` order, or send an "
                             "event up (`~>`)")


# ---------------------------------------------------------------------------
# SGC306 timeout-below-sla
# ---------------------------------------------------------------------------

def unit_graph(f: Facts, w):
    prog = f.doc.prog
    ui = prog.wire_unit.get(id(w))
    return prog.units[ui].graph if ui is not None else f.doc.graph


def enclosing_blocks(g, w) -> list:
    """(index, Block) of the blocks enclosing w, innermost first."""
    blocks = getattr(g, "blocks", None) or []
    out, bi = [], w.block
    while bi is not None and 0 <= bi < len(blocks):
        out.append((bi, blocks[bi]))
        bi = blocks[bi].parent
    return out


def routed(f: Facts, w, chain_ids: set) -> bool:
    """A `!>` route takes w's failure: one continuing its line, one after an
    enclosing block, or the node's own."""
    ui = f.doc.prog.wire_unit.get(id(w), 0)
    for _r, g in f.doc.prog.routes.get((ui, w.src), ()):
        if g is None or (g[0] == "calls" and ("call", w.ident) in g[1]) or (
                g[0] == "block" and g[1] in chain_ids):
            return True
    return False


def races(g, w, blocks: list) -> bool:
    """w is a member of a race: `&?`, or a `parallel @any` body."""
    joins = getattr(g, "joins", None) or []
    j = getattr(w.edge, "dst_join", None)
    if j is not None and 0 <= j < len(joins) and joins[j].kind == "&?":
        return True
    return any(b.kind == "parallel" and any(n == "any" for n, _a in b.modifiers)
               for _i, b in blocks)


def cuts_tail(f: Facts, w, policy: list) -> bool:
    """The call cuts the callee's tail on purpose: a `@fallback`, a route, a race."""
    if mod_arg(policy, "fallback") is not None:
        return True
    g = unit_graph(f, w)
    blocks = enclosing_blocks(g, w)
    return routed(f, w, {i for i, _b in blocks}) or races(g, w, blocks)


def worst_percentile(sim, sla: Optional[str], bound: float) -> Optional[tuple]:
    """(percentile, duration text) of the lowest stated percentile above the bound."""
    over = [(p, t) for p, t in sla_percentiles(sla)
            if sim.duration(t) is not None and sim.duration(t) > bound]
    return min(over, default=None)


def find_timeout_below_sla(ck, f: Facts):
    sim, scene = f.doc.sim, f.doc.scene
    for w in f.flows:
        if w.kind not in SYNC_KINDS or w.src == w.dst:
            continue
        policy = scene.call_policy(w)
        timeout = mod_arg(policy, "timeout")
        bound = sim.duration(timeout)
        sla = mod_arg(f.mods.get(w.dst, ()), "sla")
        if bound is None or not sla:
            continue
        found = worst_percentile(sim, sla, bound)
        if found is None or cuts_tail(f, w, policy):
            continue
        p, stated = found
        share = f"{100 - p:g}%"
        src, dst = f.label(w.src), f.label(w.dst)
        yield ck.Hit(w.line, f"{src} gives up on {dst} after {timeout}, below its declared "
                             f"p{p:g} of {stated}: more than {share} of calls time out by "
                             "design",
                     f"{dst} declares p{p:g} {stated} but {src} gives up at {timeout}. "
                     "Is cutting the tail intended?",
                     anchor=("wire", w.ident),
                     fix=f"a timeout of at least {stated}, a `@fallback` or `!>` route on "
                         "the call, or a corrected `@sla`")


# ---------------------------------------------------------------------------
# SGC308 lag-bound-unmet
# ---------------------------------------------------------------------------

def fills(f: Facts, sid: str) -> list:
    """(write flow, writer) of every flow that puts something into the store, in
    written order."""
    sf = state_rules.facts_of(f.doc)
    found = [(w, p) for w, p, m in sf.store_flows.get(sid, ())
             if state_rules.puts(sf, w, sid, m)]
    return sorted(found, key=lambda x: x[0].line)


def timed(f: Facts, w) -> bool:
    """The call states its own time: a `@timeout` or a `@deadline` that parses."""
    policy = f.doc.scene.call_policy(w)
    return any(f.doc.sim.duration(mod_arg(policy, n)) for n in ("timeout", "deadline"))


def find_lag_unmet(ck, f: Facts):
    """A store declared `@inv consistent(…, lag<t)`, and a time above t stated on
    what fills it: the worst case of a write into it (its attempts × its
    `@timeout` and the waits between them, cut to its `@deadline`), or a
    percentile of a writer's `@sla`. One finding per write, one per writer."""
    sim = f.doc.sim
    durations = flow_rules.Durations(flow_rules.flow_facts(f.doc))
    for inv in f.recognised():
        bound = lag_seconds(f, inv) if inv.head == "consistent" else None
        if bound is None:
            continue
        stated = f"lag<{lag_text(inv.arg)}"
        for sid in (a for a in inv.actors[:1] if f.kind(a) == "store"):
            writes = fills(f, sid)
            for w, p in writes:
                worst = durations.step(w) if timed(f, w) else None
                if worst is None or worst <= bound:
                    continue
                took = flow_rules.fmt_seconds(worst)
                yield ck.Hit(w.line, f"{f.label(p)} may take {took} to write "
                                     f"{f.label(sid)}, declared `{stated}`",
                             f"{f.label(sid)} is to be at most {lag_text(inv.arg)} behind, "
                             f"but this write may take {took}. Which number holds?",
                             anchor=("wire", w.ident),
                             fix=f"a `lag` of at least {took}, or a shorter `@timeout`, "
                                 "fewer retries or a `@deadline` on the write")
            for p in dict.fromkeys(p for _w, p in writes):
                over = worst_percentile(sim, mod_arg(f.mods.get(p, ()), "sla"), bound)
                if over is None:
                    continue
                pct, t = over
                yield ck.Hit(inv.line, f"{f.label(p)}, which writes {f.label(sid)}, declares "
                                       f"p{pct:g} {t}, above the store's `{stated}`",
                             f"{f.label(p)} writes {f.label(sid)} and declares p{pct:g} {t}; "
                             f"the store is to be at most {lag_text(inv.arg)} behind. "
                             "Which number holds?",
                             anchor=("line", inv.line),
                             fix=f"a `lag` of at least {t}, or a corrected `@sla` on "
                                 f"{f.label(p)}")


# ---------------------------------------------------------------------------
# The module's rules (catalog §4)
# ---------------------------------------------------------------------------

class Spec(NamedTuple):
    """One rule's registry data; `find(ck, facts)` yields its Hits.

    satisfiers are the declarations that clear a candidate (catalog §1.6), never
    the ones that switch the rule on: SGC303 fires on a recognised `@inv` head,
    SGC304 on `layers(…)` with `@loc`, SGC306 on a `@timeout` against an `@sla`.
    Clearing that depends on a value (a positive bound, a timeout at or above the
    percentile, a corrected `@sla` or `@loc`, a store kind that matches
    `immutable` given how it is written) is left to `find`.
    """
    id: str
    name: str
    tier: str
    find: object
    ask: str
    why: str
    fix: str
    satisfiers: tuple = ()


SPECS = (
    Spec("SGC301", "inv-unchecked", "hint", find_unchecked,
         "This invariant is taken on trust. Is there a recognised invariant that states it?",
         "An invariant no check can read protects only as far as readers trust it.",
         "restate it with a recognised head (language.md \"Recognised invariants\"), or "
         "leave it as a claim for readers"),
    Spec("SGC302", "inv-dangling", "advisory", find_dangling,
         "This invariant names something its anchor never touches. What should it name?",
         "A claim about a misspelt or stale name protects nothing.",
         "name what the anchor really touches, or move the `@inv` to the node that does",
         satisfiers=(("document", "@loc"), ("owner", "@owns"))),
    Spec("SGC303", "inv-contradicted", "binding", find_contradicted,
         "The wiring breaks this invariant as written. Which form of it holds?",
         "A declared invariant the design visibly breaks misleads every reader.",
         "the form the wiring supports: a key, a positive integer bound, or a matching "
         "store kind",
         satisfiers=(("callee", "idempotent(key)"), ("store", "ordered(key)"),
                     ("owner", "@owns"))),
    Spec("SGC304", "layer-inversion", "binding", find_layer_inversion,
         "A lower tier calls a higher one. Is that upcall intended?",
         "Layers mean something only while calls go down them (Dijkstra 1968; "
         "Parnas 1979).",
         "correct the `@loc` or the `layers(…)` order, or send an event up (`~>`)",
         satisfiers=(("call", "~>"),)),
    Spec("SGC306", "timeout-below-sla", "advisory", find_timeout_below_sla,
         "The caller gives up before the callee's declared percentile. Is cutting the "
         "tail intended?",
         "A timeout below the callee's stated percentile fails a share of calls by "
         "design.",
         "a timeout at or above the percentile, a `@fallback` or `!>` route, or a "
         "corrected `@sla`",
         satisfiers=(("call", "@fallback"), ("call", "!>"), ("call", "&?"),
                     ("block", "@any"))),
    Spec("SGC307", "inv-key-unknown", "hint", find_key_unknown,
         "This invariant's key is a near miss of a field of the data it guards. Which "
         "field is the key?",
         "A mistyped key names a field the data does not have: nothing can be "
         "recognised by it.",
         "the field's name as its shape writes it, or the key added to the shape"),
    Spec("SGC308", "lag-bound-unmet", "advisory", find_lag_unmet,
         "This store may fall further behind than its declared `lag`. Which number "
         "holds?",
         "A staleness bound shorter than the time the write that fills the store may "
         "take is broken by design.",
         "a `lag` at or above that time, or a shorter `@timeout`, fewer retries or a "
         "`@deadline` on the write, or a corrected `@sla` on the writer"),
)


def spec_rule(ck, spec: Spec):
    def match(doc):
        yield from spec.find(ck, facts_of(ck, doc))
    return ck.Rule(spec.id, spec.name, spec.tier, ask=spec.ask, why=spec.why, fix=spec.fix,
                   match=match, satisfiers=spec.satisfiers, family=spec.id[3:5])


def rules(ck) -> list:
    return [spec_rule(ck, s) for s in SPECS]
