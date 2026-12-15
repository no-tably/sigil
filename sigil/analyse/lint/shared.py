"""
Lint shared contracts (SGL098, `sigil lint --deep`): two documents that share a
contract — the same data shapes, stores and events, each written in both — mark
it `# shared: OTHER.sigil` above the shared declarations. One document is one
system and imports nothing: the marker only says the names below it, to the end
of its `--- section ---` (or of the document), are written in OTHER too, and
this rule reads OTHER (relative to the document) to check that they are:

    a data shape `{X} := { … }`   OTHER writes a shape for {X}, with the same
                                  fields (names, `?`, nested glyphs) in order
    a store `|S|` (`~|S|`, `*|S|`) OTHER writes |S|, with the same prefixes
    an event `<E>`                OTHER writes <E>

Each name that is missing or has drifted is one warning, on the line it is
first written in the scope; a marker whose OTHER cannot be read is one too.
Comments and modifiers are each document's own (`@read`/`@write` lists differ
by who reads the store): they are not compared.
"""

from pathlib import Path
from typing import NamedTuple, Optional

from sigil.core.comments import SHARED_MARK
from sigil.core.graph import walk_depth
from sigil.core.parse import parse_document
from sigil.core.statements import Walk, read_document
from sigil.core.tokens import glyph_spans
from sigil.core.vocab import LintResult



class Contract(NamedTuple):
    """What a document writes that a contract compares: {name: fields} of its
    data shapes, {name: (mutable, stream)} of its stores (`~` / `*` written
    before any mention of it), the names of its events."""
    shapes: dict
    stores: dict
    events: frozenset


def contract_of(walk: Walk, graph) -> Contract:
    """Every data shape, store and event a document (its reading and model)
    writes, at any level."""
    shapes, stores = {}, {}
    for g, _o, _l in walk_depth(graph):
        for nid, fields in g.shapes.items():
            node = g.nodes.get(nid)
            if node is not None:
                shapes.setdefault(node.name, fields)
    events = {n.name for g, _o, _l in walk_depth(graph) for n in g.nodes.values()
              if n.kind == "event" and not n.is_hole}
    for k, code in enumerate(walk.codes):
        if k in walk.declared or k in walk.quoted:
            continue
        for span in glyph_spans(code.text):
            if span.kind == "store" and span.name != "?":
                lead = code.text[:span.start]
                prefix = lead[len(lead.rstrip("~*")):]
                was = stores.get(span.name, (False, False))
                stores[span.name] = (was[0] or "~" in prefix, was[1] or "*" in prefix)
    return Contract(shapes, stores, frozenset(events))


def markers(walk: Walk, graph) -> list:
    """[(0-based line, OTHER, end)] of each `# shared: OTHER` comment: its scope
    runs to the line before the next `--- section ---` header (`end`, 1-based
    exclusive), or to the end of the document."""
    heads = sorted(s.line for s in graph.sections)
    out = []
    for k in sorted(walk.comments):
        text = walk.comments[k][0].strip()
        if not text.startswith(SHARED_MARK) or not text[len(SHARED_MARK):].strip():
            continue
        other = text[len(SHARED_MARK):].split()[0]
        end = next((h for h in heads if h > k + 1), len(walk.lines) + 1)
        out.append((k, other, end))
    return out


def lint_shared(walk: Walk, graph, base: Path, result: LintResult, dialect=None):
    """Report SGL098 on `result` for each `# shared: OTHER` marker of the
    document (`walk`, `graph`: its reading and model) in folder `base`; OTHER
    is read with the same dialect."""
    if graph is None:
        return
    mine = contract_of(walk, graph)
    for k, other, end in markers(walk, graph):
        path = base / other
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            result.add("warn", k + 1, "SGL098",
                       f"shared-contract: `# shared: {other}`: cannot read {path} "
                       f"({exc.strerror or exc}). Fix the path.")
            continue
        their_walk = read_document(text, dialect)
        theirs = contract_of(their_walk, parse_document(text, dialect, their_walk))
        for line, problem in _drift(walk, graph, mine, theirs, k + 1, end, other):
            result.add("warn", line, "SGL098", f"shared-contract: {problem}")


def _drift(walk: Walk, graph, mine: Contract, theirs: Contract, lo: int, hi: int,
           other: str) -> list:
    """[(line, problem)] for the names written in lines [lo, hi) that OTHER
    lacks or writes otherwise."""
    out, seen = [], set()
    defs = {g.nodes[nid].name: line for g, _o, _l in walk_depth(graph)
            for nid, line in (g.defs or {}).items()
            if nid in g.shapes and nid in g.nodes}
    for name, line in sorted(defs.items(), key=lambda p: p[1]):
        if lo <= line < hi:
            seen.add(("data", name))
            problem = _shape_drift(name, mine.shapes.get(name, ()), theirs, other)
            if problem:
                out.append((line, problem))
    for k in range(lo - 1, min(hi - 1, len(walk.codes))):
        for span in glyph_spans(walk.codes[k].text):
            key = (span.kind, span.name)
            if span.kind not in ("store", "event") or key in seen or span.name == "?":
                continue
            seen.add(key)
            problem = (_store_drift(span.name, mine, theirs, other) if span.kind == "store"
                       else None if span.name in theirs.events
                       else f"<{span.name}> is marked shared with {other}, which writes no "
                            f"<{span.name}>. Add it there, or move it out of the shared part.")
            if problem:
                out.append((k + 1, problem))
    return sorted(out)


def _fields(fields) -> str:
    return ", ".join(f.name + ("?" if f.optional else "")
                     + (f": {{{f.glyph}}}" if f.glyph and f.glyph != f.name else "")
                     for f in fields) or "no fields"


def _shape_drift(name: str, fields, theirs: Contract, other: str) -> Optional[str]:
    there = theirs.shapes.get(name)
    if there is None:
        return (f"{{{name}}} is marked shared with {other}, which writes no shape for it. "
                f"Write the same shape there, or move it out of the shared part.")
    key = [(f.name, f.optional, f.glyph) for f in fields]
    if key == [(f.name, f.optional, f.glyph) for f in there]:
        return None
    return (f"{{{name}}} has drifted from its copy in {other}: here {{ {_fields(fields)} }}, "
            f"there {{ {_fields(there)} }}. Make the two the same.")


def _store_drift(name: str, mine: Contract, theirs: Contract, other: str) -> Optional[str]:
    there = theirs.stores.get(name)
    if there is None:
        return (f"|{name}| is marked shared with {other}, which writes no |{name}|. Add it "
                f"there, or move it out of the shared part.")
    here = mine.stores.get(name, there)
    if here == there:
        return None
    return (f"|{name}| has drifted from its copy in {other}: here {_store(name, here)}, "
            f"there {_store(name, there)}. Write the same prefixes in both.")


def _store(name: str, flags: tuple) -> str:
    mutable, stream = flags
    return f"`{'~' if mutable else ''}{'*' if stream else ''}|{name}|`"
