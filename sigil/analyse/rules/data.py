"""
rules.data — Sigil composition checks over data: a shape's closed cases and the
conversions between shapes (RFC 0004, rfcs/0004-laws-and-conversions.md).

A rule module for sigil.analyse.check: `rules(ck)` returns this module's
`ck.Rule`s. Rules:

    SGC181 conversion-loss-unstated  a conversion between two written shapes that
                                     loses a field and says neither `lossless`
                                     nor `drops(…)`
    SGC182 branch-not-exhaustive     a `branch on` a field that lists its cases,
                                     or on a sum of shapes, with a case no arm takes

Both read names only (a field's name, a case's name): nothing is typed. Both
judge only what is written: a glyph with no shape, a field with no cases and a
record that is no sum are never findings. A conversion is a `=>` between two
data glyphs with nothing calling it (`{A} => {B}`, or `{A} <=> {B}` for one that
holds both ways); who performs it is a call, as before.

Standard library only. Deterministic: written order, never set order.
"""

from __future__ import annotations

import re
from typing import NamedTuple, Optional

from sigil.core.lex import glyph_name_source
from sigil.analyse.rules import inv as inv_rules


_BRANCH_SUBJECT_RE = re.compile(
    r"^\s*~?" + glyph_name_source("data", "data") + r"(?:\.(?P<field>[^\W\d][\w-]*))?\s*$")


def data_id(f, name: str) -> Optional[str]:
    return next(iter(f.ids_named("data", name.strip())), None)


def shapes_of(f) -> dict:
    """{data id: (Field, …)} over every graph, the first written shape of each."""
    out = {}
    for g, _o, _l in f.doc.graphs:
        for did, fields in (getattr(g, "shapes", None) or {}).items():
            if fields and did not in out:
                out[did] = fields
    return out


def sums_of(f) -> dict:
    out = {}
    for g, _o, _l in f.doc.graphs:
        for did, cases in (getattr(g, "sums", None) or {}).items():
            out.setdefault(did, cases)
    return out


# ---------------------------------------------------------------------------
# Conversions
# ---------------------------------------------------------------------------

class Conversion(NamedTuple):
    edge: object
    heads: frozenset                 # the @inv heads written on it
    drops: tuple                     # the fields `drops(…)` names, as written


def conversions(f) -> list:
    """Every conversion the document writes, in line order: a `=>` between two
    data glyphs (never a call's return, which leaves a component)."""
    out = []
    for g, _o, _l in f.doc.graphs:
        for e in g.edges:
            if e.kind != "=>" or e.implied or e.src == e.dst:
                continue
            if f.kind(e.src) != "data" or f.kind(e.dst) != "data":
                continue
            args = inv_rules.mods_of(e.mods)
            heads = frozenset(f.ck.inv_head(a) for a in args)
            drops = tuple(x for a in args if f.ck.inv_head(a) == "drops"
                          for x in inv_rules.paren_args(a))
            out.append(Conversion(e, heads, drops))
    return sorted(out, key=lambda c: (c.edge.line, c.edge.src, c.edge.dst))


def lost_fields(f, c: Conversion, shapes: dict) -> list:
    """The source's fields the target does not have by name and `drops(…)` does
    not name, as written; [] when either shape is not written."""
    src, dst = shapes.get(c.edge.src), shapes.get(c.edge.dst)
    if not src or not dst:
        return []
    kept = {inv_rules.plain_key(x.name) for x in dst}
    kept |= {inv_rules.plain_key(d) for d in c.drops}
    return [x.name for x in src if inv_rules.plain_key(x.name) not in kept]


def find_conversion_loss(ck, f):
    shapes = shapes_of(f)
    for c in conversions(f):
        if c.edge.mutual or "lossless" in c.heads:
            continue
        lost = lost_fields(f, c, shapes)
        if not lost:
            continue
        a, b = f.label(c.edge.src), f.label(c.edge.dst)
        names = ", ".join(f"`{x}`" for x in lost)
        fix = (f"`@inv drops({', '.join(lost)})` for what is gone, `@inv lossless` if "
               f"{b} carries it all under other names, or `<=>` if it holds both ways")
        yield ck.Hit(c.edge.line, f"{a} has {names}, which {b} does not, and the "
                                  "conversion does not say what becomes of "
                                  f"{'it' if len(lost) == 1 else 'them'}",
                     f"{a} has {names} and {b} does not. Are they dropped, or carried "
                     "under another name?",
                     anchor=("line", c.edge.line), fix=fix)


# ---------------------------------------------------------------------------
# Branches over a closed set of cases
# ---------------------------------------------------------------------------

def branch_cases(f, header: str, shapes: dict, sums: dict) -> Optional[tuple]:
    """(what the branch is on, as written; its cases) when the header names a
    field that lists its cases (`{Entry}.status`) or a sum of shapes (`{Event}`);
    None for any other branch."""
    m = _BRANCH_SUBJECT_RE.match(header or "")
    if m is None:
        return None
    did = data_id(f, m.group("data") or "")
    if did is None:
        return None
    if m.group("field"):
        fld = next((x for x in shapes.get(did, ()) if x.name == m.group("field")), None)
        return (header.strip(), fld.cases) if fld is not None and fld.cases else None
    cases = sums.get(did)
    return (header.strip(), cases) if cases else None


def find_branch_not_exhaustive(ck, f):
    shapes, sums = shapes_of(f), sums_of(f)
    if not sums and not any(x.cases for fields in shapes.values() for x in fields):
        return
    for g, _o, _l in f.doc.graphs:
        for b in getattr(g, "blocks", None) or []:
            if b.kind != "branch":
                continue
            found = branch_cases(f, b.header, shapes, sums)
            if found is None:
                continue
            subject, cases = found
            arms = [label.strip() for label, _ids in b.arm_nodes]
            if "_" in arms:
                continue
            missing = [c for c in cases if c not in arms]
            if not missing:
                continue
            names = ", ".join(f"`{c}`" for c in missing)
            line = b.lines[0]
            yield ck.Hit(line, f"the branch on `{subject}` has no arm for {names}",
                         f"`{subject}` can be {names}, and no arm takes "
                         f"{'it' if len(missing) == 1 else 'them'}. What happens then?",
                         anchor=("line", line),
                         fix=f"an arm for {names}, or a `_ =>` arm for the rest")


# ---------------------------------------------------------------------------
# The module's rules
# ---------------------------------------------------------------------------

SPECS = (
    inv_rules.Spec(
        "SGC181", "conversion-loss-unstated", "advisory", find_conversion_loss,
        "This conversion loses fields and does not say so. Are they dropped, or carried "
        "under another name?",
        "A conversion that silently loses a field cannot be reversed, and nothing warns "
        "whoever relies on the field downstream.",
        "`@inv drops(…)` naming the fields that are gone, `@inv lossless`, or `<=>`",
        satisfiers=(("call", "lossless"), ("call", "drops"), ("call", "<=>"))),
    inv_rules.Spec(
        "SGC182", "branch-not-exhaustive", "advisory", find_branch_not_exhaustive,
        "This branch has no arm for a case its subject can be. What happens then?",
        "A closed set of cases with one unhandled is a run that falls through with "
        "nothing said about it.",
        "an arm for each case, or a `_ =>` arm for the rest"),
)


def spec_rule(ck, spec):
    def match(doc):
        yield from spec.find(ck, inv_rules.facts_of(ck, doc))
    return ck.Rule(spec.id, spec.name, spec.tier, ask=spec.ask, why=spec.why, fix=spec.fix,
                   match=match, satisfiers=spec.satisfiers, family=spec.id[3:5])


def rules(ck) -> list:
    return [spec_rule(ck, s) for s in SPECS]
