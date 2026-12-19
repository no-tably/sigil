"""
Lint design rules (SGL196–SGL199): how a document reads as one design rather
than as notes about one — prose that outgrows the wiring, a definition that
draws nothing, a failure routed into a part that does nothing, and a `# see:`
link to nothing. None of them is a parse problem: the parser reads all of it.

    SGL196 prose-heavy           info, every mode: comments past a third of
                                 the non-blank lines (once per document), a
                                 run of more than RUN comment-only lines, a
                                 `--- section ---` that draws no node
    SGL197 prose-definition      warn: `X := two or more plain words` (any
                                 head: `[X]`, `{X}`, a word, `|S|`, `<E>`)
                                 names X and draws nothing
    SGL198 error-route-dead-end  info (warn in #!spec): a bare `!> [X]` (no
                                 call) into a component with no flow out, no
                                 expansion, no `\\-` subtree and no state machine
    SGL199 see-link              warn: `# see: PATH[#anchor]` whose PATH, read
                                 relative to the document, does not exist (run
                                 only when lint knows the document's folder)

The prose lines are the parsed model's (Graph.prose, comments.prose_lines);
the sections' nodes are the slicer's (sigil.core.graph.section_size), so
`view --slices` and these rules count the same lines and nodes.
"""

from fractions import Fraction
from pathlib import Path
from typing import Optional

from sigil.core.comments import see_link
from sigil.core.graph import section_ranges, section_size, walk_depth
from sigil.core.statements import Definition, Walk, level_statements
from sigil.core.vocab import LintResult
from sigil.analyse.lint.reading import documents

SHARE = Fraction(1, 3)          # comment lines past this share of the non-blank ones
RUN = 12                        # comment-only lines in a row past which a run is long
FIX = ("move normative detail to a linked doc (`# see: path#anchor`) or turn it into "
       "notation (`@inv`, `@timeout`, `^N`, a data shape)")


def lint_design(walk: Walk, graph, mode: Optional[str], result: LintResult,
                base: Optional[Path] = None):
    """Report SGL196–SGL199 on `result`. `graph`: the parsed document (None
    when the parser failed: the rules that read it are skipped); `mode` the
    document's mode line (`#!spec`, …); `base` the folder the document is in
    (None: read from stdin, and `# see:` links are not checked)."""
    if graph is not None:
        _prose_heavy(walk, graph, result)
        _dead_end_routes(graph, mode, result)
    _prose_definitions(walk, result)
    if base is not None:
        _see_links(walk, base, result)


def _prose_heavy(walk: Walk, graph, result: LintResult):
    """SGL196: the document's comment share, each long comment run, each
    section that draws no node."""
    prose = set(graph.prose)
    filled = sum(1 for line in walk.lines if line.strip())
    if filled and Fraction(len(prose), filled) > SHARE:
        first = next(k for k, line in enumerate(walk.lines) if line.strip()) + 1
        result.add("info", first, "SGL196",
                   f"prose-heavy: {len(prose)} of {filled} non-blank lines are comments "
                   f"({round(100 * len(prose) / filled)}%, over a third). Comments explain "
                   f"the wiring: {FIX}.")
    run = []
    for line in range(1, len(walk.lines) + 2):
        if line in prose:
            run.append(line)
            continue
        if len(run) > RUN:
            result.add("info", run[0], "SGL196",
                       f"prose-heavy: {len(run)} comment lines in a row (more than {RUN}): "
                       f"{FIX}.")
        run = []
    for sec, (lo, hi) in zip(graph.sections, section_ranges(graph)):
        if section_size(graph, lo, hi) == 0:
            result.add("info", sec.line, "SGL196",
                       f"prose-heavy: section `{sec.title}` draws no node: it is prose. "
                       f"Fold it into the parts it describes, or {FIX}.")


def _prose_definitions(walk: Walk, result: LintResult):
    """SGL197: a one-line `name := …` whose right-hand side is two or more plain
    words (`[Baseline] := WK-00 reproduce the baseline`): it names the node and
    draws nothing. That holds for every head a writer gives it: `[X]`, `{X}`, a
    bare word, or a store or event (`|PROV| := immutable JSON-LD store`, which
    the language does not define at all). A modifier (`retry := @after(…)`), a
    glyph (`[Cache] := {Summary} store`) or one word keeps it a definition; a
    dialect glyph's definition is the dialect's to read."""
    for doc in documents(walk.doc):
        for it in doc.items:
            if isinstance(it, Definition):
                if it.form != "inline" or it.glyph is not None or it.body is None:
                    continue
                toks = [t for st in level_statements(it.body) for t in st.toks]
                name = walk.codes[it.line].raw.split(":=", 1)[0].strip()
                rhs = it.rhs
            else:
                toks = list(getattr(getattr(it, "statement", None), "toks", ()) or ())
                if len(toks) < 3 or toks[0].kind != "glyph" or toks[1].kind != "alias":
                    continue
                name, rhs = toks[0].text, " ".join(t.text for t in toks[2:])
                toks = toks[2:]
            if not _prose(toks):
                continue
            result.add("warn", it.line + 1, "SGL197",
                       f"prose-definition: `{name} := {rhs}` names {name} but draws "
                       f"nothing: its right-hand side is plain words. Describe it in a "
                       f"comment above its first line (`# {name}: …`); a task plan is no "
                       f"design (keep it in the campaign's markdown).")


def _prose(toks) -> bool:
    """Two or more plain words and nothing else but marks and, last, one
    parenthetical aside (`read-path semantic interface (hydration)`)."""
    if toks and toks[-1].kind == "glyph" and toks[-1].text.startswith("("):
        toks = toks[:-1]
    words = [t for t in toks if t.kind == "word"]
    return len(words) >= 2 and all(t.kind in ("word", "mark") for t in toks)


def _dead_end_routes(graph, mode: Optional[str], result: LintResult):
    """SGL198: each component a bare `!>` routes to that does nothing — no flow
    out of it at any level, no expansion (a unit or a state machine) and no `\\-`
    subtree: an outcome written as a component. A route that calls the component
    (`!> [Inventory] : release({Hold})`) is a compensation, not an outcome. Once
    per component, at its first `!>` line. Info, a warning in `#!spec`."""
    levels = list(walk_depth(graph))
    acts = {e.src for g, _o, _l in levels for e in g.edges if not e.implied}
    acts |= {nid for g, _o, _l in levels for nid in g.expansions}
    acts |= {g.tree[t.parent].node for g, _o, _l in levels for t in g.tree
             if t.parent is not None}
    first = {}
    for g, _o, _l in levels:
        for e in g.edges:
            node = g.nodes.get(e.dst)
            if e.kind == "!>" and not (e.payload or e.target_op) and node is not None \
                    and node.kind == "service" and not node.is_hole and e.dst not in acts:
                if e.dst not in first or e.line < first[e.dst][0]:
                    first[e.dst] = (e.line, node)
    severity = "warn" if mode == "#!spec" else "info"
    for line, node in sorted(first.values(), key=lambda p: (p[0], p[1].id)):
        glyph = f"[{node.name}]"
        result.add(severity, line, "SGL198",
                   f"error-route-dead-end: `!> {glyph}` routes the failure into {glyph}, "
                   f"which has no flow out, no expansion and no state machine: an outcome "
                   f"written as a component. Route it to an event that names the outcome "
                   f"(`!> <{node.name}>` if {glyph} is one) or a state; if {glyph} handles "
                   f"the failure, write the call (`!> {glyph} : op(…)`) or give {glyph} "
                   f"its flows.")


def _see_links(walk: Walk, base: Path, result: LintResult):
    """SGL199: each `# see: PATH[#anchor]` comment whose PATH does not exist
    relative to `base` (the document's folder). A URL is not checked."""
    for k in sorted(walk.comments):
        link = see_link(walk.comments[k][0])
        if link is None or "://" in link[0]:
            continue
        if not (base / link[0]).exists():
            result.add("warn", k + 1, "SGL199",
                       f"see-link: `# see: {link[0]}` names no file beside the document "
                       f"({base / link[0]} does not exist). Fix the path, or write the "
                       f"linked doc.")
