"""
statements — a document read once: the statement walk. The parser
(sigil.core.parse) builds the model from it and lint's rules judge it; neither
reads the text again.

    read_document(text, dialect=None, result=None) → Walk
    read_lines(lines, dialect=None, result=None) → Walk
    read_statement(k, code, lx) → Statement   one statement, as the walk reads it
    read_fields(st) → fields | None           a data expansion's line as its fields
    level_statements(doc), data_shapes(doc)   where those lines are
    field_statements(doc)                     the shapes' field lines (no flows)

The reading: the lines with their block strings folded (lex.fold_block_strings)
and the dialect's prepasses run (`result` takes what a prepass reports; a
scratch one when None), each line's Code (comment cut, strings blanked), and the
document walked line by line the way the model reads it — sections,
declarations, definitions (`X := …`, whose `{ … }` body is read as a document
of its own), `state` machines, control blocks, branch arms — down to each
statement, which is read into tokens (sigil.core.tokens) once, its composition
branch marker first and the dialect's strips after.

The Walk is that reading twice over: `doc`, the documents and items in reading
order the parser builds from (Doc, and the item records below), and the flat
records lint's rules judge (statements, blocks, headers, sections,
transitions, bare branches, continuation lines, definitions, codes). The walk
only records what it reads; what is wrong with it is for the reader to judge.
"""

import re
from bisect import bisect_left
from dataclasses import dataclass
from typing import NamedTuple, Optional

from sigil.core.kinds import Kind, is_kind_line, read_kind
from sigil.core.dialects import DialectError, _hook
from sigil.core.lex import (
    ALIAS_RE, ANY_GLYPH_RE, ARM_RE, ARROW_RE, BARE_BRANCH_RE, BLOCK_OPEN_RE,
    CONVERSION_HEAD_RE,
    BRANCH_ANY_RE, BRANCH_PARENT_RE, BRANCH_RE, DEFINE_RE, DIALECT_COL, EXPANSION_OPEN_RE,
    CLOSERS, COMMENT_START_RE, GLYPH_PREFIXES, GLYPH_RE, LOOP_HEAD_RE, OPENERS,
    SCOPE_HEAD_RE, SECTION_RE,
    DECLARATION_MARK, DECLARATION_RE, STATE_HEAD_RE, STATE_OPEN_RE, close_at, comment_start,
    declaration_name, fold_block_strings, in_string, is_mode_line, mask_strings, net_braces,
    split_lines)
from sigil.core.tokens import (
    NO_DIALECT, Code, Lexicon, Tok, code_line, lexicon, tokenize_statement)

# What a glyph's text carries around its name: its prefixes and brackets (and
# spaces) — a definition head's name is its text less them.
_GLYPH_MARKS = GLYPH_PREFIXES + OPENERS + CLOSERS + " "


# ---------------------------------------------------------------------------
# What lint judges
# ---------------------------------------------------------------------------

class Statement(NamedTuple):
    """A statement: its source line (1-based), its Code span (the dialect's strips
    applied) and its tokens (columns in the span). `alias`: the body of a
    one-line definition (`[R] := [A] -> [B]`). `branch`: the index in `toks` of
    its composition branch marker (a `branch` token), or -1. `marks`: the
    columns (in the span) of every `\\-` that stands where a branch marker may
    (its start, after a glyph-only parent, after the leading marker). `quiet`:
    the model reads it, lint judges it by a rule of its own only (a bare branch,
    a malformed section header, a definition that draws nothing). `shift`: the
    column its document line starts at (a definition's body read from the
    middle of a line). `cont`: it starts with an arrow (a continuation line, as
    written: before the strips)."""
    line: int
    code: Code
    alias: bool = False
    toks: tuple = ()
    branch: int = -1
    marks: tuple = ()
    quiet: bool = False
    shift: int = 0
    cont: bool = False

    @property
    def col(self) -> int:
        """The column of the statement's first character in its line."""
        text = self.code.text
        return self.code.col + len(text) - len(text.lstrip())


class Block(NamedTuple):
    """A block the walk opened: kind (alias state loop parallel branch scope owns mapping
    keyword), the line of its `{`, whether a statement sits in it, whether a `}`
    closed it."""
    kind: str
    line: int
    content: bool
    closed: bool


class Header(NamedTuple):
    """A control-block header (`loop …`, `parallel …`, `branch …`, a scope, an
    owns block, a dialect keyword), with or without its `{`: `head` is its text
    before the `{`."""
    kind: str
    line: int
    head: str


class Continuation(NamedTuple):
    """A line that starts with an arrow: `subject` when a flow above gives it its
    source, `after_blank` when a blank line separates it from that flow."""
    line: int
    text: str
    subject: bool
    after_blank: bool


# A line of a `state` block: `Src -<trigger>-> Dst` or `Src -> Dst`, optionally
# followed by per-transition modifiers (`×3`, `@timeout(…)`, …).
TRANSITION_RE = re.compile(r"^(\S+)\s+(?:-<([^<>]*)>->|->)\s+(\S+)\s*(.*)$")


class Transition(NamedTuple):
    """A line of a `state` block, read once: the model builds its edge from it
    and lint judges it. `line` 1-based; `text` its code (strings blanked) and
    `raw` as written, both stripped, the comment cut. `src` / `trigger` / `dst`
    / `rest` the model's reading of `raw` (TRANSITION_RE): `src` None when the
    line is no transition (the model drops it), `trigger` None for `Src -> Dst`
    and "" for an empty `-<>->`, `rest` the modifiers after `Dst`."""
    line: int
    text: str
    raw: str
    src: Optional[str] = None
    trigger: Optional[str] = None
    dst: Optional[str] = None
    rest: str = ""

    @property
    def kind(self) -> str:
        """"triggered" (`Src -<t>-> Dst`), "untriggered" (an edge with no cause:
        `Src -> Dst`, `Src -<>-> Dst`), "malformed" (no transition, with a `-<`
        in its code: a trigger the model cannot read) or "unread" (no transition)."""
        if self.src is not None:
            return "triggered" if self.trigger else "untriggered"
        return "malformed" if "-<" in self.text else "unread"

    @property
    def triggers(self) -> tuple:
        """Its triggers, in order: one for `-<t>->`, each of a list `-<a, b>->`
        (an empty item stays "", for lint to report)."""
        if not self.trigger:
            return ()
        return tuple(part.strip() for part in self.trigger.split(","))

    @property
    def writes_trigger(self) -> bool:
        """Its code (not a string in it) writes part of a `-<trigger>->`."""
        return "-<" in self.text or ">->" in self.text


def read_transition(line: int, text: str, raw: str) -> Transition:
    """The Transition of a `state` block line: `text` its code, `raw` as written."""
    text, raw = text.strip(), raw.strip()
    m = TRANSITION_RE.match(raw)
    if m is None:
        return Transition(line, text, raw)
    src, trigger, dst, rest = m.groups()
    return Transition(line, text, raw, src, trigger, dst, rest.strip())


# ---------------------------------------------------------------------------
# What the parser builds from: a document's items, in reading order
# ---------------------------------------------------------------------------
# `line` is a 0-based line index of the whole source (a body's lines too).

class Note(NamedTuple):
    """A comment on a line of its own."""
    line: int
    text: str


class Blank(NamedTuple):
    """A line with no code and no comment of its own (it detaches the comments
    waiting above)."""
    line: int


class Declaration(NamedTuple):
    """A declaration: a line-leading `#& name …` (lex.declaration_name; `name` its
    name) or the opener of a dialect's DECLARATION_BLOCKS (`name` None). It draws
    nothing; a `{ … }` block it opens is its body, consumed. `body`: a `#&`
    declaration's body text as written (declaration_body; "" for a dialect's
    opener, and for a block never closed)."""
    line: int
    name: Optional[str] = None
    body: str = ""


class SectionHead(NamedTuple):
    line: int
    level: Optional[str]
    title: str


class Definition(NamedTuple):
    """`name := …`: `name`, `kind` (service, data, None for a bare word) or
    `glyph` (a dialect glyph's text) name the node. `form` "block" (`{ … }`) or
    "inline" (`X := expr`); `body` the body read as a document; `closed`
    whether its `}` came; `tail` the text after that `}`; `rhs` an inline
    definition's text."""
    line: int
    name: str
    kind: Optional[str]
    glyph: Optional[str]
    form: str
    body: Optional["Doc"] = None
    closed: bool = False
    tail: str = ""
    rhs: str = ""


class StateHead(NamedTuple):
    """`state <owner> {`: `owner` the owner glyph's text, None when there is none."""
    line: int
    owner: Optional[str]


class StateEnd(NamedTuple):
    """A `state` block's end: its body lines (Transition records), the text after
    its `}`, and the line of its head."""
    line: int
    lines: tuple
    tail: str
    head: int


class BlockOpen(NamedTuple):
    """A control block's header (loop parallel branch scope owns keyword), or a
    conversion's that opens its body (mapping): `head`
    its text before the `{`, `toks` the tokens of that text, `header` an owns or
    mapping header read as a statement, `rest` the text after the `{`, `code` the span
    before the `{` (`toks`' columns index it)."""
    line: int
    kind: str
    head: str
    toks: tuple
    header: Optional[Statement]
    rest: str = ""
    code: Optional[Code] = None


class BlockClose(NamedTuple):
    line: int


class MapLine(NamedTuple):
    """One line of a conversion's body (`{A} => {B} { name => given, family }`,
    RFC 0004): the source fields it names and the target fields they go to, as
    read_mapping gives them. `sources` is () for `_ => field` (the field has no
    source) and None, with `targets`, for a line that is no mapping (lint
    SGL201; the model reads nothing from it). `text`: the line as written."""
    line: int
    sources: Optional[tuple]
    targets: Optional[tuple]
    text: str


class BlockMods(NamedTuple):
    """`} @inv …`: modifiers after a control block's `}`."""
    line: int
    text: str


class Flow(NamedTuple):
    """A flow statement; `arm` the label of the branch arm it is the body of (an
    empty arm has no statement)."""
    line: int
    statement: Optional[Statement]
    arm: Optional[str] = None


class Doc(NamedTuple):
    """A document — the whole text, or a definition's body: its items in reading
    order; `end` the line index past its last line; `unclosed` the line of a
    definition, `state` or declaration block left open at its end (its lines
    are dropped from there); `top` the whole text; `texts` {line: text} of the
    lines read from a piece of a source line."""
    items: tuple
    end: int
    unclosed: Optional[int]
    top: bool
    texts: dict


class Walk(NamedTuple):
    """What a document's reading found. For the parser: `doc`, `lines` (block
    strings folded, prepasses run), `comments` ({line index: (text, own_line)}
    of the top level, read before the prepasses), `bodies` ({line index: a
    block string's text}), `lexicon`. For lint, each in reading order:
    `statements`; `blocks` (the closed ones as they close, then those left
    open); `headers`; `sections` and `bare_branches` as (line, text): a `--…`
    line, a branch body written without its `\\-`; `transitions`: the
    Transition of each line of a `state` block that has an owner (the model's
    one reading of it); `continuations`; `definitions` (every name defined with
    `:=`); `codes` (every line's Code); `unterminated` (the index of an opening
    `\"\"\"` never closed, or None). `inner`: the comments of a definition's
    body lines, read after the prepasses (a body is read as written then).
    `spans`: (header line, closing line) of every block a `}` closed — control
    blocks, `state` blocks, definition bodies, dialect declarations — as they
    close; `quoted`: the indices of the lines a block string's body consumed;
    `declared`: the indices of the lines a declaration holds (a `#&` line or a
    dialect's opener, and its block's body), which no rule reads. `kind`: the
    `#%` system kind (sigil.core.kinds.Kind, read here once from `lines`, with
    every `#%` line as written); lint, check and the Graph read this record."""
    statements: tuple
    blocks: tuple
    headers: tuple
    sections: tuple
    transitions: tuple
    bare_branches: tuple
    continuations: tuple
    definitions: frozenset
    codes: tuple
    doc: Doc = None
    lines: tuple = ()
    comments: dict = {}
    bodies: dict = {}
    unterminated: Optional[int] = None
    lexicon: Lexicon = NO_DIALECT
    inner: dict = {}
    spans: tuple = ()
    quoted: frozenset = frozenset()
    declared: frozenset = frozenset()
    kind: Kind = Kind()


# ---------------------------------------------------------------------------
# Data shapes
# ---------------------------------------------------------------------------
#
# A data expansion's bare names are its fields (language.md "Data shapes"):
# `{Doc} := { path, text, note?, rows: {Row}, {Meta} }`, comma- or
# newline-separated, in written order. A field is a name, a name with `?`
# (optional), a data glyph (a nested shape, named after the glyph) or `name:
# {Glyph}` (a named nested shape), `?` after either making it optional. Names
# only: there are no types.

_FIELD_NAME_RE = re.compile(r"[^\W\d][\w-]*")
_FIELD_TOKENS = frozenset({"word", "mark", "glyph", "payload"})


def read_fields(st: Statement) -> Optional[tuple]:
    """The fields a statement writes, ((name, optional, glyph text), …) in written
    order, when every comma-separated piece of it is a field; None when it is
    anything else (a flow, a declaration with modifiers, a piece that is no
    field). `name` is None for a glyph written alone (`{Meta}`: a field named
    after the glyph, field_name), `glyph` None for a plain name. Whether the line is in a data expansion is the caller's to know
    (level_statements, data_shapes)."""
    if not st.toks or st.alias or st.branch >= 0 \
            or any(t.kind not in _FIELD_TOKENS or (t.kind == "mark" and t.text != "?")
                   for t in st.toks):
        return None
    out = []
    for piece in _split_commas(st.code.text):
        f = _field(piece.strip())
        if f is None:
            return None
        out.append(f)
    return tuple(out)


def _split_commas(text: str) -> list:
    """`text` split at each comma outside a bracket (`{Cache<K,V>}` is one piece)."""
    out, depth, cur = [], 0, []
    for ch in text:
        if ch in "<([{":
            depth += 1
        elif ch in ">)]}":
            depth -= 1
        if ch == "," and depth <= 0:
            out.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    out.append("".join(cur))
    return out


def _field(piece: str) -> Optional[tuple]:
    """One field as read_fields gives it, or None (no field)."""
    optional = piece.endswith("?")
    if optional:
        piece = piece[:-1].rstrip()
    if _data_glyph(piece) is not None:
        return None, optional, piece
    name, sep, glyph = piece.partition(":")
    name, glyph = name.strip(), glyph.strip()
    if sep:
        if name.endswith("?"):              # `rows?: {Row}`
            if optional:
                return None
            optional, name = True, name[:-1].rstrip()
        g = _data_glyph(glyph)
        if not _FIELD_NAME_RE.fullmatch(name) or name == "_":
            return None
        if g is None:                       # `status: hit / miss`: the field's cases
            return (name, optional, None) if _case_list(glyph) else None
        return name, optional, glyph
    if not _FIELD_NAME_RE.fullmatch(name) or name == "_":
        return None
    return name, optional, None


def _case_list(text: str) -> tuple:
    """The cases written after a field's `:` (`hit / miss` → ("hit", "miss")):
    two or more plain names with `/` between, each once. () for anything else:
    one name is no list (a field has no type), and a glyph is the field's shape."""
    parts = [p.strip() for p in text.split("/")]
    if len(parts) < 2 or len(set(parts)) != len(parts):
        return ()
    if not all(_FIELD_NAME_RE.fullmatch(p) and p != "_" for p in parts):
        return ()
    return tuple(parts)


def read_field_cases(st: Statement) -> dict:
    """{field name: its cases} for the fields of a statement that list them
    (`status: hit / miss`, RFC 0004): a closed set of names the field takes, as
    `{A} / {B}` is a closed set of shapes. {} when the line is no field line."""
    if read_fields(st) is None:
        return {}
    out = {}
    for piece in _split_commas(st.code.text):
        piece = piece.strip()
        if piece.endswith("?"):
            piece = piece[:-1].rstrip()
        name, sep, rest = piece.partition(":")
        cases = _case_list(rest) if sep and _data_glyph(rest.strip()) is None else ()
        if cases:
            out[name.strip().rstrip("?").rstrip()] = cases
    return out


def sum_cases(rhs: str) -> tuple:
    """The shapes a one-line data definition is one of (`{A} / {B} / {C}` →
    ("A", "B", "C")), its modifiers aside; () when the right-hand side is
    anything else."""
    parts = [p.strip() for p in rhs.split("@", 1)[0].split("/")]
    names = [_data_glyph(p) for p in parts]
    if len(parts) < 2 or any(n is None for n in names) or len(set(names)) != len(names):
        return ()
    return tuple(names)


def read_mapping(text: str) -> Optional[tuple]:
    """A line of a conversion's body (strings masked) as (source fields, target
    fields): `name => given, family` → (("name",), ("given", "family")); `_ =>
    currency` → ((), ("currency",)), a target with no source. One `=>`, a
    comma-separated list of fields either side, a field written as a data shape
    writes it (a name, or a glyph alone). None for anything else: no `=>` or
    another arrow, an empty side, a name twice on one side, `_` among names or
    as the target (a field that goes nowhere is `@inv drops(…)`)."""
    parts = ARROW_RE.split(text)
    if len(parts) != 3 or parts[1] != "=>":
        return None
    sides = []
    for side in (parts[0], parts[2]):
        names = [_mapped_name(p.strip()) for p in _split_commas(side)]
        if None in names or len(set(names)) != len(names):
            return None
        sides.append(tuple(names))
    sources, targets = sides
    if "_" in targets or ("_" in sources and len(sources) > 1):
        return None
    return (() if sources == ("_",) else sources), targets


def _mapped_name(piece: str) -> Optional[str]:
    """A field named on a mapping line: `_`, a plain name, or a data glyph
    written alone (a field named after the glyph)."""
    glyph = _data_glyph(piece)
    if glyph is not None:
        return glyph
    return piece if _FIELD_NAME_RE.fullmatch(piece) else None


def field_name(name: Optional[str], glyph: Optional[str]) -> str:
    """A field's name: as written, or its glyph's name for a glyph written alone."""
    return name if name is not None else _data_glyph(glyph)


def _data_glyph(text: str) -> Optional[str]:
    """The name of a plain data glyph `{Row}` (no `~` / `*` prefix), or None."""
    m = GLYPH_RE.fullmatch(text)
    if m is None or m.group("open") != "{" or m.group("close") != "}" \
            or m.group("mut") or m.group("stream"):
        return None
    return m.group("name").strip()


def level_statements(doc: "Doc") -> tuple:
    """The statements a document level writes outside every control block, in
    order: where a data expansion's fields are written."""
    out, depth = [], 0
    for it in doc.items:
        if isinstance(it, BlockOpen):
            depth += 1
        elif isinstance(it, BlockClose):
            depth = max(depth - 1, 0)
        elif isinstance(it, Flow) and it.statement is not None and depth == 0:
            out.append(it.statement)
    return tuple(out)


def is_shape(it) -> bool:
    """Whether a walk item is a data expansion `{X} := { … }` (a closed or open
    block body of a core data glyph)."""
    return isinstance(it, Definition) and it.kind == "data" and it.glyph is None \
        and it.form == "block" and it.body is not None


def _shape_opens(kind: Optional[str], glyph: Optional[str], rhs: str) -> bool:
    """Whether a data definition's right-hand side (strings masked) opens its
    shape's body with no space after the `{`: `{S} := {a, b: {X}}` is the same
    shape as `{S} := { a, b: {X} }`, whatever the whitespace. The body's `}` ends
    the right-hand side or comes before its modifiers (`{S} := {a} @inv …`);
    one never closed on the line goes on below, as a spaced one does."""
    if kind != "data" or glyph is not None or not rhs.startswith("{"):
        return False
    cut = close_at(rhs[1:], 1)
    return cut is None or rhs[cut + 2:].strip()[:1] in ("", "@")


def field_statements(doc: "Doc") -> frozenset:
    """id() of every statement that is a data shape's line of fields
    (read_fields): it writes the shape, not a flow, so no flow rule judges it."""
    return frozenset(id(st) for _d, sts in data_shapes(doc) for st in sts
                     if read_fields(st) is not None)


def data_shapes(doc: "Doc") -> list:
    """[(Definition, statements)]: every data expansion of a document (the walk's
    `doc`), every level, in reading order, with its level_statements."""
    out, todo = [], [doc]
    while todo:
        d = todo.pop()
        found = []
        for it in d.items:
            if isinstance(it, Definition) and it.body is not None:
                if is_shape(it):
                    out.append((it, level_statements(it.body)))
                found.append(it.body)
        todo.extend(reversed(found))
    out.sort(key=lambda p: p[0].line)
    return out


# ---------------------------------------------------------------------------
# Comments
# ---------------------------------------------------------------------------

def comment_of(line: str, marker) -> Optional[tuple]:
    """A line's comment: (text, own_line), or None. Core comments start with `#`
    (not the `#!` mode line, nor a `#&` — a declaration when it leads the line,
    see lex.COMMENT_START_RE); a dialect's markers (`marker`, one pattern) too. A
    marker inside a `"…"` string starts no comment."""
    c = _comment_at(line, marker)
    return c[1:] if c else None


def title_of(lines, marker) -> str:
    """A document's title: the first comment line of its opening notes, a
    heading's extra `#`s dropped. Blank lines, `#!` mode lines, the `#%` kind
    line and `#&` declarations (with the `{ … }` block one opens) are stepped
    over; a comment is read as comment_of reads it (`marker`: the dialect's
    comment markers, one pattern, or None). "" when another statement (or a
    bare `#`) comes first."""
    depth = 0                           # braces a declaration's block holds open
    for line in lines:
        if depth > 0:
            depth += net_braces(line)
            continue
        if not line.strip() or is_mode_line(line) or is_kind_line(line):
            continue
        if declaration_name(line) is not None:
            depth = net_braces(line)
            continue
        c = comment_of(line, marker)
        return c[0].lstrip("#").strip() if c and c[1] else ""
    return ""


def _comment_at(line: str, marker) -> Optional[tuple]:
    """comment_of with the column its marker starts at: (column, text, own_line)."""
    if marker is None and "#" not in line:
        return None
    if is_mode_line(line) or is_kind_line(line) or declaration_name(line) is not None:
        return None
    m = comment_start(line, notes_only=True)
    if marker:
        hits = [m, next((h for h in marker.finditer(line)
                         if not in_string(line, h.start())), None)]
        hits = [h for h in hits if h]
        m = min(hits, key=lambda h: h.start()) if hits else None
    if m is None:
        return None
    text = line[m.end():].strip()
    return (m.start(), text, not line[:m.start()].strip()) if text else None


# An acknowledgement (sigil.core.comments.parse_ack) is never a continuation.
_ACK_LEAD_RE = re.compile(r"^accepts:")


def collect_comments(lines: list, marker) -> dict:
    """{line index: (text, own_line)} for every comment (comment_of; `marker`
    a dialect's comment markers, or None). A continued trailing comment is one
    comment: a comment-only line right below a trailing comment (or below a line
    that continues one) whose marker sits at the same column continues it — its
    text joins that trailing comment's, on the trailing comment's line, and the
    line holds no comment of its own. A comment-only line right below a statement
    line that holds no comment and opens no block (_bare_statement_col), its
    marker deeper than that line's first column, starts that line's trailing
    comment the same way (lines below it at its column continue it); at the
    line's own column, under a block opener, or above a continuation line (an
    arrow first: the statement goes on below it), it stays a header for what
    follows, as before. A `# accepts:` line never continues one nor starts one.
    A `#&` declaration line holds no comment but the acknowledgement trailing it
    (_declaration_ack); nothing continues that one."""
    out, root, col = {}, None, None     # the trailing comment being continued
    bare = None                         # (index, first column) of a bare statement line
    inside = _above_a_continuation(lines, marker)
    for k, line in enumerate(lines):
        if DECLARATION_MARK in line and declaration_name(line) is not None:
            ack = _declaration_ack(line, marker)
            if ack is not None:
                out[k] = (ack, False)
            root, bare = None, None
            continue
        c = _comment_at(line, marker)
        if c is None:
            root = None
            bare = _bare_statement_col(line)
            bare = (k, bare) if bare is not None else None
            continue
        at, text, own = c
        below, bare = bare, None
        if own and not _ACK_LEAD_RE.match(text):
            if root is not None and at == col:
                out[root] = (f"{out[root][0]} {text}", False)
                continue
            if below is not None and at > below[1] and k not in inside:
                out[below[0]] = (text, False)
                root, col = below[0], at
                continue
        out[k] = (text, own)
        root, col = (None, None) if own else (k, at)
    return out


def _declaration_ack(line: str, marker) -> Optional[str]:
    """The acknowledgement trailing a `#&` declaration line (`#& name {   #
    accepts: rule — reason`): the text of its first comment (a `#`, or one of the
    dialect's markers, outside a `"…"` string and past the leading `#&`) that
    reads `accepts:`, or None. The line is the dialect's otherwise — its text,
    comments included, stays the declaration's body (statements.declaration_body)
    and makes no note — but an acknowledgement is core's, and covers the
    declaration (its block, when it opens one) as one written above it does."""
    lead = DECLARATION_RE.match(line).end()
    hits = [m for m in COMMENT_START_RE.finditer(line, lead)
            if not in_string(line, m.start())]
    if marker:
        hits += [m for m in marker.finditer(line, lead) if not in_string(line, m.start())]
    for m in sorted(hits, key=lambda h: h.start()):
        text = line[m.end():].strip()
        if _ACK_LEAD_RE.match(text):
            return text
    return None


def _above_a_continuation(lines: list, marker) -> set:
    """The indices of the comment-only lines whose run (of comment-only lines)
    the next line ends is a continuation line: one whose code starts with an
    arrow."""
    out, run = set(), []
    for k, line in enumerate(lines):
        c = _comment_at(line, marker)
        if c is not None and c[2]:
            run.append(k)
            continue
        code = line if c is None else line[:c[0]]
        if run and ARROW_RE.match(mask_strings(code).strip()):
            out.update(run)
        run = []
    return out


def _bare_statement_col(line: str) -> Optional[int]:
    """The first column of a line `collect_comments` may give a trailing comment
    written below it (the line holds no comment): one holding a statement or a
    statement's continuation — not blank, not the mode, kind or a declaration
    line, not a section header, not a line that closes a block (`}` first) nor
    one that opens one (`{` last). None for any other line."""
    lead = line.strip()
    if (not lead or is_mode_line(line) or is_kind_line(line)
            or declaration_name(line) is not None or SECTION_RE.match(lead)):
        return None
    code = mask_strings(line).strip()
    if code.startswith("}") or code.endswith("{"):
        return None
    return len(line) - len(line.lstrip())


# ---------------------------------------------------------------------------
# The reading
# ---------------------------------------------------------------------------

def declaration_body(lines: list) -> str:
    """The body of a `#&` declaration written on the source `lines` (its opener
    first, and the line that closes its block last when it opens one): the lines
    between the opener and that closing line, verbatim, with the text after the
    opener's `{` and before the closing `}` when they hold any (a one-line block:
    the text between its braces, trimmed). With no block, the text after the
    name, trimmed: `#& header a b` → `a b`."""
    opener = lines[0]
    at = mask_strings(opener).find("{")
    if at < 0:
        lead = opener.strip()
        return lead[DECLARATION_RE.match(lead).end():].strip()
    after = opener[at + 1:]
    if len(lines) == 1:
        cut = close_at(after, 1)
        return (after if cut is None else after[:cut]).strip()
    depth = 1 + net_braces(after) + sum(net_braces(ln) for ln in lines[1:-1])
    cut = close_at(lines[-1], depth)
    last = lines[-1] if cut is None else lines[-1][:cut]
    body = ([after.strip()] if after.strip() else []) + list(lines[1:-1]) \
        + ([last.rstrip()] if last.strip() else [])
    return "\n".join(body)


def read_document(text: str, dialect=None, result=None) -> Walk:
    """Read a document once (see the module notes); its lines end at \\n,
    \\r\\n or \\r only (lex.split_lines)."""
    return read_lines(split_lines(text), dialect, result)


def read_lines(lines: list, dialect=None, result=None) -> Walk:
    """read_document of a document's lines."""
    lx = lexicon(dialect)
    source = tuple(lines)               # as written: a declaration's body is read here
    bodies: dict = {}
    folded = fold_block_strings(list(lines), bodies)
    lines = folded.lines
    comments = collect_comments(lines, lx.marker)
    prepasses = list(_hook(dialect, "prepasses"))
    if prepasses:
        from sigil.core.vocab import LintResult
        report = result if result is not None else LintResult()
        for prepass in prepasses:
            before = len(lines)
            lines = prepass(lines, report)
            if len(lines) != before:
                raise DialectError(f"sigil dialect {getattr(dialect, 'NAME', '?')!r}: "
                                   f"prepass {_name(prepass)} must keep the line count "
                                   f"({before} lines in, {len(lines)} out)")
        inner = collect_comments(lines, lx.marker)
    else:
        inner = comments
    codes = tuple(code_line(raw, lx) for raw in lines)
    w = _Walker(lines, codes, comments, inner, lx,
                keywords=set(_hook(dialect, "BLOCK_KEYWORDS", set())),
                decl_blocks=list(_hook(dialect, "DECLARATION_BLOCKS")), source=source)
    return w.finish(w.read(), tuple(lines), comments, bodies, folded)


def walk_statements(lines: list, dialect=None) -> Walk:
    """The Walk of a document's lines (read_lines; a test's view of the walk)."""
    return read_lines(lines, dialect)


@dataclass
class _Frame:
    """An open control block (or a dialect keyword's block) while its body is read."""
    kind: str             # loop parallel branch scope owns keyword mapping
    line: int
    depth: int
    content: bool = False   # any statement inside
    glyphs: bool = False    # a statement inside drew a glyph (the block's subject)


@dataclass
class _Body:
    """A definition's `{ … }` body its header just opened: the Definition's index
    among the items, its line, the brace depth after the header, the text after
    the header's `{` (its first line, when not blank) and that text's column."""
    item: int
    line: int
    depth: int
    piece: str
    col: int


@dataclass
class _State:
    """A `state` block being read."""
    owner: Optional[str]
    lines: list
    depth: int
    head: int
    content: bool = False


class _Walker:
    """What every document level of one reading shares: the lines, their Codes
    and comments, the dialect's reading, and lint's records."""

    def __init__(self, lines, codes, comments, inner, lx, keywords=(), decl_blocks=(),
                 source=None):
        self.lines, self.codes, self.lx = lines, codes, lx
        self.source = lines if source is None else source   # the lines as written
        self.leads = [line.strip() for line in lines]       # each line stripped
        self.heads = [code.raw.strip() for code in codes]   # each line's code stripped
        self.comments, self.inner = comments, inner
        self.keyword_re = (re.compile(r"^(" + "|".join(map(re.escape, sorted(keywords)))
                                      + r")\b") if keywords else None)
        self.decl_blocks = list(decl_blocks)
        self.stmts: list = []
        self.blocks: list = []      # closed, as they close
        self.open_blocks: list = []
        self.headers: list = []
        self.sections: list = []
        self.transitions: list = []
        self.bare: list = []
        self.continuations: list = []
        self.spans: list = []       # (header line, closing line), 1-based, as they close
        self.declared: set = set()  # line indices a declaration holds
        self.defined = frozenset(filter(None, (self.definition_name(c) for c in codes
                                                if ":=" in c.raw)))

    def finish(self, doc, lines, comments, bodies, folded) -> Walk:
        return Walk(tuple(self.stmts), tuple(self.blocks + self.open_blocks),
                    tuple(self.headers), tuple(self.sections), tuple(self.transitions),
                    tuple(self.bare), tuple(self.continuations), self.defined, self.codes,
                    doc, lines, comments, bodies, folded.unterminated, self.lx, self.inner,
                    tuple(self.spans), folded.quoted, frozenset(self.declared),
                    read_kind(lines))

    # -- the document, line by line ----------------------------------------------

    def read(self) -> Doc:
        """Read every line once. A definition's body is read as it arrives by a
        reader of its own — the stack's innermost — and ends with the `}` that
        balances its `{`; nesting grows the stack, not the Python call stack.

        Every open body counts the same braces on a line it does not close, so one
        running sum `acc` stands for all: body i's depth is offs[i] + acc. The
        bodies a line closes are those whose depth it takes to 0 or below; the
        outermost is found by bisecting the running minimum of offs. Inside it,
        each deeper body reads that line's text before its `}` as a line of its
        own, and ends there too if its `}` is in that text; a deeper body that
        does not is left unclosed (the model drops it)."""
        top = _DocReader(self, top=True)
        stack = [top]                       # each reader but the last has an open body
        offs: list = []                     # offs[i]: depth of stack[i]'s body, less acc
        lows: list = []                     # lows[i]: -min(offs[:i + 1]) (ascending)
        acc = 0
        for t, code in enumerate(self.codes):
            line = self.heads[t]
            delta = (self.delta(self.leads[t], code.raw)
                     if offs and line and not is_mode_line(line) else 0)
            j = bisect_left(lows, acc + delta)
            if j == len(lows):              # closes no body: the innermost reads it
                acc += delta
                self._feed(stack, offs, lows, acc, t, None)
                continue
            # Body j closes; the text before its `}` goes on down the open bodies.
            text, tail = _close_head(code.raw.rstrip(), offs[j] + acc)
            closed = {j: tail}              # body index → the text after its `}`
            fed = set()                     # readers that read the line's text
            text = text if text.strip() else None
            i = j + 1
            while text is not None and i < len(stack):
                fed.add(i)
                if i == len(stack) - 1:
                    self._feed(stack, offs, lows, acc, t, text)
                    break
                stack[i].texts[t] = text
                t_line = text.strip()
                if t_line and not is_mode_line(t_line):
                    before = offs[i] + acc
                    if before + self.delta(t_line, text) <= 0:
                        text, closed[i] = _close_head(text.rstrip(), before)
                        text = text if text.strip() else None
                i += 1
            while len(stack) > j + 1:
                child = stack.pop()
                offs.pop()
                lows.pop()
                home = stack[-1]
                if len(stack) - 1 in closed:
                    doc = child.finish(self._body_end(child, t, len(stack) in fed))
                    home.body_read(doc, True, closed[len(stack) - 1], t)
                else:
                    home.body_read(child.finish(t), False, "")
            acc += delta
        while len(stack) > 1:               # bodies left open at the end of the text
            child = stack.pop()
            stack[-1].body_read(child.finish(len(self.lines)), False, "")
        return top.finish(len(self.lines))

    def _feed(self, stack, offs, lows, acc, t, piece):
        """The innermost reader reads line t (`piece`: the text it reads instead of
        the line); a body that line opens is pushed and reads the text after its
        header's `{`."""
        p = stack[-1]
        if piece is not None:
            p.texts[t] = piece
        p.line(t, piece, 0)
        while p.opening is not None:
            b, p.opening = p.opening, None
            child = _DocReader(self, top=False)
            child.base = t if b.piece.strip() else t + 1
            child.item, child.def_line = b.item, b.line
            off = b.depth - acc
            offs.append(off)
            lows.append(max(lows[-1], -off) if lows else -off)
            stack.append(child)
            if not b.piece.strip():
                break
            child.texts[t] = b.piece
            child.line(t, b.piece, b.col)
            p = child

    def _body_end(self, child, t: int, fed: bool) -> int:
        """Where a body that line t closes ends (`fed`: the closing line's text
        before its `}` is its last line). A last blank line is no line of it."""
        end = t + 1 if fed else t
        if not fed and end > child.base and (end - 1) not in child.texts \
                and self.lines[end - 1] == "":
            end -= 1
        return end

    def delta(self, raw_lead: str, text: str) -> int:
        """Net braces a line opens. A declaration read on the raw line (a `#&`
        declaration or a raw-matched dialect opener, erased with the comment)
        counts on the raw line."""
        if self.opener(raw_lead, None):
            return net_braces(raw_lead)
        return net_braces(text)

    def opener(self, raw_lead: str, line: Optional[str]) -> Optional[bool]:
        """Whether the line opens a declaration, and how its braces are read: True
        on the raw line (a `#&` declaration — core's, whatever the dialect — or a
        dialect opener matched there), False on its code (`line`; None: those
        openers are not tried); None when it opens none."""
        if declaration_name(raw_lead) is not None:
            return True
        for rx, on_raw in self.decl_blocks:
            if on_raw and rx.match(raw_lead):
                return True
            if not on_raw and line is not None and rx.match(line):
                return False
        return None

    def code(self, k: int, piece: Optional[str], shift: int) -> Code:
        if piece is None:
            return self.codes[k]
        c = code_line(piece, self.lx)
        return Code(c.text, c.raw, shift)

    # -- definition heads ------------------------------------------------------

    def definition_head(self, code: Code) -> Optional[tuple]:
        """(name, kind, dialect glyph text, column of the right-hand side) when the
        code is a definition `name := …` (`[name]`, `{name}`, a bare word, or a
        glyph the dialect's tokenizers read); else None."""
        raw = code.raw
        if ":=" not in raw:
            return None
        lead = len(raw) - len(raw.lstrip())
        t = raw.strip()
        am = ALIAS_RE.match(t)
        if am:
            name = (am.group("svc") or am.group("data") or am.group("word")).strip()
            kind = ("service" if am.group("svc") is not None
                    else "data" if am.group("data") is not None else None)
            return name, kind, None, lead + am.start("rhs")
        if not self.lx.tokenizers:
            return None
        from sigil.core.graph import Node
        s = mask_strings(raw)
        for tok in self.lx.tokenizers:
            hit = tok(s, lead, False, "L1", Node)
            if hit:
                new, end, _prev = hit
                dm = DEFINE_RE.match(s, end)
                if dm and any(kind == "glyph" for kind, _v in new):
                    name = raw[lead:end].strip(_GLYPH_MARKS)
                    return name, None, raw[lead:end], dm.start("rhs")
                return None
        return None

    def definition_name(self, code: Code) -> Optional[str]:
        head = self.definition_head(code)
        return head[0] if head else None

    # -- statements --------------------------------------------------------------

    def statement(self, k: int, code: Code, alias: bool, quiet: bool, shift: int) -> Statement:
        """Read one statement (read_statement, with this reading's dialect)."""
        return read_statement(k, code, self.lx, alias, quiet, shift)


def read_statement(k: int, code: Code, lx: Lexicon = NO_DIALECT, alias: bool = False,
                   quiet: bool = False, shift: int = 0) -> Statement:
    """Read one statement (`k`: its 0-based line index): its composition branch
    marker (the model's rule: at its start or after a glyph-only parent), the
    dialect's strips on what is left, and its tokens. Pure: it needs no other
    line, so a reader of one line at a time (sigil.present.highlight) reads a
    statement exactly as the walk does."""
    s = code.text
    lead = len(s) - len(s.lstrip())
    cont = bool(ARROW_RE.match(code.raw.strip()))
    marked = "\\-" in s                  # every branch marker starts `\-`
    m = BRANCH_RE.search(s, lead) if marked else None
    if m is not None and m.start() > lead \
            and not BRANCH_PARENT_RE.match(code.raw[lead:m.start()]):
        m = None
    if m is None:
        marks = []
        x = BRANCH_ANY_RE.search(s, lead) if marked else None
        if x is not None and (x.start() == lead
                              or BRANCH_PARENT_RE.match(code.raw[lead:x.start()])):
            marks.append(x.start())
        body = _strip(code, lead, lx)
        toks = tokenize_statement(body, lx)
        return Statement(k + 1, body, alias, tuple(toks), -1, tuple(marks), quiet, shift,
                         cont)
    marks = [m.start()] + [x.start() for x in BRANCH_ANY_RE.finditer(s, m.end())]
    later = [(x.start(), x.end()) for x in BRANCH_RE.finditer(s, m.end())]
    code = code.blank(later)
    left = _strip(code.cut(0, m.start()), lead, lx) if s[lead:m.start()].strip() else None
    rest = _strip(code.cut(m.end()), 0, lx)
    toks = tokenize_statement(left, lx) if left is not None else []
    branch = len(toks)
    toks.append(Tok("branch", m.group(0), m.start()))
    toks += _shift(tokenize_statement(rest, lx), m.end())
    whole = Code((left.text if left is not None else code.text[:m.start()])
                 + code.text[m.start():m.end()] + rest.text,
                 (left.raw if left is not None else code.raw[:m.start()])
                 + code.raw[m.start():m.end()] + rest.raw, code.col)
    return Statement(k + 1, whole, alias, tuple(toks), branch, tuple(marks), quiet, shift,
                     cont)


def _strip(code: Code, start: int, lx: Lexicon) -> Code:
    """The code with the dialect's strips run on its text from `start` (they
    blank, never delete)."""
    if not lx.strips:
        return code
    before = code.raw[start:]
    after = before
    for strip in lx.strips:
        after = strip(after)
        if len(after) != len(before):
            raise DialectError(f"a dialect strip ({_name(strip)}) must keep the "
                               "line's length (blank, never delete)")
    if after == before:
        return code
    return code.blank([(start + i, start + i + 1)
                       for i, (a, b) in enumerate(zip(before, after)) if a != b])


def _name(fn) -> str:
    return getattr(fn, "__qualname__", None) or repr(fn)


def _shift(toks: list, by: int) -> list:
    return [t._replace(col=t.col + by) for t in toks] if by else list(toks)


def _close_head(stripped: str, before: int) -> tuple:
    """The line that closes a body open `before` deep: the text before its `}`
    (the body's last line) and the text after it (the defined node's
    modifiers)."""
    cut = close_at(stripped, before)
    if cut is None:
        return stripped, ""
    return stripped[:cut], stripped[cut + 1:]


class _DocReader:
    """One document level being read — the whole text, or a definition's body
    (read as a document of its own, as the model reads it): its items, its open
    control blocks, the `state` block or declaration it is inside, the body it
    is collecting, and lint's view of the subject a continuation line takes."""

    def __init__(self, w: _Walker, top: bool, alias: bool = False):
        self.w, self.top, self.alias = w, top, alias
        self.items: list = []
        self.frames: list = []
        self.opening: Optional[_Body] = None   # a body the last line opened
        self.open_body: Optional[tuple] = None  # (item, line) of the body being read
        self.base = 0                  # a body's first line
        self.item = self.def_line = 0  # a body's Definition (its index in the parent)
        self.state: Optional[_State] = None
        self.decl = None               # [on_raw, depth] of an open declaration block
        self.decl_line = 0
        self.decl_item = None          # index of its Declaration among the items
        self.texts: dict = {}
        self.subject = False           # a flow above that a continuation line takes
        self.blank = False             # a blank line since the last statement
        self.content = False           # a statement sits in this document

    def read(self, entries: list) -> Doc:
        """Read a one-line body (its lines as (index, text, column)): a body its
        own line opens stays open — the model reads no further."""
        for k, piece, shift in entries:
            self.texts[k] = piece
            self.line(k, piece, shift)
        return self.finish(entries[-1][0] + 1 if entries else 0)

    def finish(self, end: int) -> Doc:
        unclosed = None
        if self.opening is not None:           # a body opened on the last line read
            b, self.opening = self.opening, None
            self.body_read(Doc((), b.line, None, False, {}), False, "")
        if self.open_body is not None:
            unclosed = self.open_body[1]
        if self.state is not None:
            st, self.state = self.state, None
            unclosed = st.head
            self.w.open_blocks.append(Block("state", st.head + 1, st.content, False))
        if self.decl is not None:
            unclosed = self.decl_line
        for fr in self.frames:
            self.w.open_blocks.append(Block(fr.kind, fr.line, fr.content, False))
        self.frames = []
        return Doc(tuple(self.items), end, unclosed, self.top, self.texts)

    def body_read(self, doc: Doc, closed: bool, tail: str, end: Optional[int] = None):
        """The body this reader's last definition opened is read: `doc` (`closed`
        by a `}` on line index `end`)."""
        item, line = self.open_body if self.open_body else (len(self.items) - 1, doc.end)
        self.open_body = None if closed else (item, self.items[item].line)
        content = any(isinstance(i, (Flow, Definition, BlockOpen, StateHead))
                      for i in doc.items)
        block = Block("alias", self.items[item].line + 1, content, closed)
        if closed:
            self.w.blocks.append(block)
            self.w.spans.append((block.line, end + 1))
        else:
            self.w.open_blocks.insert(0, block)
        self.items[item] = self.items[item]._replace(body=doc, closed=closed, tail=tail)

    # -- a line ------------------------------------------------------------------

    def line(self, k: int, piece: Optional[str], shift: int):
        w = self.w
        if piece is None:
            code, raw_lead, line = w.codes[k], w.leads[k], w.heads[k]
        else:
            code = w.code(k, piece, shift)
            raw_lead, line = piece.strip(), code.raw.strip()
        if self.state is None and self.decl is None:
            c = None if piece is not None else (w.comments if self.top else w.inner).get(k)
            if c and c[1]:                  # a comment on its own line
                self.items.append(Note(k, c[0]))
                return
            if not line:
                self.items.append(Blank(k))
        if self._declaration(k, raw_lead, line):
            return
        if not line:
            if not raw_lead:
                self.blank = True
            return
        if self._section(k, line, code) or is_mode_line(line):
            return
        if self.state is not None:
            self._state_line(k, line, code)
        elif line.startswith("--") and not ARROW_RE.match(line):
            # A malformed section header: read as a flow (the model's reading); lint
            # reports it by its own rule.
            w.sections.append((k + 1, code.text.strip()))
            self.statement(k, code, quiet=True, shift=shift)
        else:
            self.statement(k, code, shift=shift)
        self.blank = False

    def _declaration(self, k: int, raw_lead: str, line: str) -> bool:
        """Declarations (a `#&` line, a dialect's DECLARATION_BLOCKS opener) and
        their blocks: consumed whole, never read. One read on the raw line (a `#…`
        marker, erased with the comment) counts its braces there."""
        if self.decl is not None:
            self.w.declared.add(k)
            txt = raw_lead if self.decl[0] else line
            self.decl[1] += net_braces(txt)
            if self.decl[1] <= 0:
                self.decl = None
                self.w.spans.append((self.decl_line + 1, k + 1))
                self._declared_body(k)
            return True
        if not (self.w.decl_blocks or DECLARATION_MARK in raw_lead):
            return False
        on_raw = self.w.opener(raw_lead, line)
        if on_raw is None:
            return False
        depth = net_braces(raw_lead if on_raw else line)
        self.decl = [on_raw, depth] if depth > 0 else None
        self.decl_line, self.decl_item = k, len(self.items)
        self.w.declared.add(k)
        self.items.append(Declaration(k, declaration_name(raw_lead)))
        if self.decl is None:
            self._declared_body(k)
        self.subject = False
        return True

    def _declared_body(self, end: int):
        """The `#&` declaration opened on decl_line is read up to line `end`: its
        item takes its body (declaration_body of its source lines)."""
        it = self.items[self.decl_item]
        if it.name is not None:
            lines = self.w.source[self.decl_line:end + 1]
            self.items[self.decl_item] = it._replace(body=declaration_body(lines))

    def _section(self, k: int, line: str, code: Code) -> bool:
        sec = SECTION_RE.match(line) if line.startswith("--") else None
        if not sec:
            return False
        self.w.sections.append((k + 1, code.text.strip()))
        self.items.append(SectionHead(k, sec.group(1), sec.group(2)))
        self.subject = False
        self.blank = False
        return True

    # -- statements --------------------------------------------------------------

    def statement(self, k: int, code: Code, quiet: bool = False, shift: int = 0):
        """One statement: a definition, a `state` head, a block header, a line
        inside / closing an open block, or a flow."""
        if not code.raw.strip():
            return
        mapping = bool(self.frames) and self.frames[-1].kind == "mapping"
        if not mapping and (self._definition(k, code, shift) or self._state_head(k, code)
                            or self._block_head(k, code, shift)):
            return
        line = self._map_line if mapping else self._flow
        if self.frames:
            fr = self.frames[-1]
            before = fr.depth
            fr.depth += net_braces(code.raw)
            if fr.depth <= 0:                   # the line closes the innermost block
                cut = close_at(code.raw, before)
                cut = len(code.raw) if cut is None else cut
                if code.raw[:cut].strip():
                    line(k, code.cut(0, cut), quiet, shift)
                self._close(k)
                rest = code.cut(cut + 1)
                if rest.raw.strip():            # `} !> [X]`, `} }`, `} @inv …`
                    if rest.raw.strip().startswith("@"):
                        self.items.append(BlockMods(k, rest.raw))
                    else:
                        self.statement(k, rest, quiet, shift)
                return
        line(k, code, quiet, shift)

    def _mark_content(self):
        self.content = True
        if self.frames:
            self.frames[-1].content = True

    def _push(self, kind: str, k: int, glyphs: bool = False):
        self._mark_content()
        self.frames.append(_Frame(kind, k + 1, 1, glyphs=glyphs))
        self.subject = False

    def _close(self, k: int):
        fr = self.frames.pop()
        self.w.blocks.append(Block(fr.kind, fr.line, fr.content, True))
        self.w.spans.append((fr.line, k + 1))
        self.items.append(BlockClose(k))
        self.subject = fr.glyphs
        if self.frames:
            self.frames[-1].glyphs |= fr.glyphs

    # -- definitions ---------------------------------------------------------------

    def _definition(self, k: int, code: Code, shift: int) -> bool:
        """`name := …`: a `{ … }` body is read as a document of its own (the
        caller pushes its reader: `opening`); a one-line body (`X := { … }`,
        `X := expr`) is read at once."""
        head = self.w.definition_head(code)
        if head is None:
            return False
        name, kind, glyph, at = head
        self._mark_content()
        self.subject = False
        rhs_raw = code.raw[at:]
        lead = len(rhs_raw) - len(rhs_raw.lstrip())
        rhs = rhs_raw.strip()
        masked = mask_strings(rhs)
        rcol = code.col + at + lead            # the column rhs starts at
        item = len(self.items)
        opens = EXPANSION_OPEN_RE.match(masked) or _shape_opens(kind, glyph, masked)
        if opens or masked.endswith("{"):
            if opens:
                piece, pcol = rhs[1:], rcol + 1
            else:
                piece, pcol = "", rcol + len(rhs)
            self.items.append(Definition(k, name, kind, glyph, "block"))
            cut = close_at(piece, 1)
            if cut is not None:                 # `[X] := { … }`: its body is right here
                doc = _DocReader(self.w, top=False).read([(k, piece[:cut], pcol)])
                self.open_body = (item, k)
                self.body_read(doc, True, piece[cut + 1:], k)
            else:
                self.open_body = (item, k)
                self.opening = _Body(item, k, 1 + net_braces(piece), piece, pcol)
            return True
        self.items.append(Definition(k, name, kind, glyph, "inline", rhs=rhs))
        doc = _DocReader(self.w, top=False, alias=True).read([(k, rhs, rcol)])
        self.items[item] = self.items[item]._replace(body=doc, closed=True)
        return True

    # -- state machines --------------------------------------------------------------

    def _state_head(self, k: int, code: Code) -> bool:
        """`state <owner> { … }`: its lines are collected (transitions); with no
        owner glyph (`state {`, `state Foo {`) the block is consumed unread."""
        if "state" not in code.raw:
            return False
        line = code.raw.strip()
        sm = STATE_HEAD_RE.match(line)
        if not sm:
            if not STATE_OPEN_RE.match(line):
                return False
            self._mark_content()
            self.items.append(StateHead(k, None))
            depth = net_braces(line)
            if depth > 0:
                self.state = _State(None, [], depth, k)
            else:
                self.items.append(StateEnd(k, (), "", k))
            return True
        self._mark_content()
        owner = sm.group(1)
        self.items.append(StateHead(k, owner))
        body = line[sm.end():]
        cut = close_at(body, 1)
        if cut is not None:                     # one line: `state {X} { A -> B }`
            text = body[:cut].strip()
            lines = (self._transition(k, code, body[:cut], owner),) if text else ()
            self.w.blocks.append(Block("state", k + 1, bool(text), True))
            self.w.spans.append((k + 1, k + 1))
            self.items.append(StateEnd(k, lines, body[cut + 1:], k))
            return True
        self.state = _State(owner, [], 1 + net_braces(body), k)
        if body.strip():
            self.state.content = True
            self.state.lines.append(self._transition(k, code, body, owner))
        return True

    def _state_line(self, k: int, line: str, code: Code):
        st = self.state
        before = st.depth
        st.depth += net_braces(line)
        if st.depth > 0:
            st.lines.append(self._transition(k, code, line, st.owner))
            st.content = True
            return
        cut = close_at(line, before)
        if cut is not None and line[:cut].strip():
            st.lines.append(self._transition(k, code, line[:cut], st.owner))
            st.content = True
        tail = line[cut + 1:] if cut is not None else ""
        self.state = None
        self.w.blocks.append(Block("state", st.head + 1, st.content, True))
        self.w.spans.append((st.head + 1, k + 1))
        self.items.append(StateEnd(k, tuple(st.lines), tail, st.head))

    def _transition(self, k: int, code: Code, text: str, owner: Optional[str]) -> Transition:
        """A `state` block line (`text`: a piece of `code.raw`) read once; lint's
        record keeps it unless its machine has no owner (the model drops the
        whole block, lint reports it at the head)."""
        raw = text.strip()
        at = code.raw.find(raw)
        masked = code.text[at:at + len(raw)] if at >= 0 else mask_strings(raw)
        t = read_transition(k + 1, masked, raw)
        if owner is not None:
            self.w.transitions.append(t)
        return t

    # -- control blocks ------------------------------------------------------------

    def _block_head(self, k: int, code: Code, shift: int) -> bool:
        """A control-block header — `loop …`, `parallel …`, `branch on X`, a scoped
        `name {`, an `[X] @owns |R| {`, a dialect keyword — opens a block whose
        body statements are ordinary flows."""
        t = code.raw.strip()
        hm = LOOP_HEAD_RE.match(t)
        keyword = (hm is None and self.w.keyword_re is not None
                   and self.w.keyword_re.match(t))
        if hm is None and not keyword and "{" not in code.text:
            return False                        # no header and no `{` to open a block
        om = BLOCK_OPEN_RE.search(code.text)
        head_raw = code.raw[:om.start()] if om else code.raw
        if hm:
            kind = hm.group(1)
        elif keyword:
            kind = "keyword"
        elif om and SCOPE_HEAD_RE.match(t):
            kind = "scope"
        elif om and "@owns" in head_raw and GLYPH_RE.search(head_raw):
            kind = "owns"
        elif om and CONVERSION_HEAD_RE.match(code.text[:om.start()]):
            kind = "mapping"                    # `{A} => {B} {`: where its fields go
        else:
            return False
        head_text = code.text[:om.start()] if om else code.text
        self.w.headers.append(Header(kind, k + 1, head_text))
        if om is None:                          # a header with no body: nothing to read
            return True
        head = code.cut(0, om.start())
        header = None
        if kind in ("owns", "mapping"):         # the header is itself a statement
            header = self.w.statement(k, head, self.alias, False, shift)
            self.w.stmts.append(header)
            self._mark_content()
        toks = tuple(tokenize_statement(head, self.w.lx)) if header is None else header.toks
        body = code.cut(om.end())
        self.items.append(BlockOpen(k, kind, head.raw.strip(), toks, header, body.raw, head))
        glyphs = kind in ("branch", "owns") and bool(ANY_GLYPH_RE.search(head_text))
        self._push(kind, k, glyphs)
        if body.raw.strip():                    # statements after the header's `{`
            self.statement(k, body, shift=shift)
        return True

    def _map_line(self, k: int, code: Code, quiet: bool, shift: int):
        """A line of a conversion's body: where fields go, never a flow."""
        self._mark_content()
        found = read_mapping(code.text) or (None, None)
        self.items.append(MapLine(k, found[0], found[1], code.raw.strip()))

    # -- flows ---------------------------------------------------------------------

    def _flow(self, k: int, code: Code, quiet: bool, shift: int):
        """A flow statement: a branch arm's label is read off first."""
        fr = (next((f for f in reversed(self.frames) if f.kind != "keyword"), None)
              if self.frames else None)
        arm = None
        if fr is not None and fr.kind == "branch":
            t = code.raw.strip()
            am = ARM_RE.match(t)
            if am and not ARROW_RE.match(t):
                fr.content = True
                self.subject = False
                arm = am.group("label")
                body = am.group("body")
                if not body.strip():
                    self.items.append(Flow(k, None, arm))
                    return
                code = code.cut(code.raw.find(body))
        self._mark_content()
        masked = code.text.strip()
        bare = bool(BARE_BRANCH_RE.match(masked))
        if bare:
            self.w.bare.append((k + 1, masked))
        quiet = quiet or bare
        st = self.w.statement(k, code, self.alias, quiet, shift)
        has_glyph = bool(ANY_GLYPH_RE.search(code.text) or DIALECT_COL in code.text)
        if self.alias and not quiet and not (has_glyph and ARROW_RE.search(code.text)):
            st = st._replace(quiet=True)
        lead = masked.lstrip("}").strip() if not self.frames else masked
        if ARROW_RE.match(lead):                # a continuation line
            self.w.continuations.append(Continuation(k + 1, lead, self.subject, self.blank))
        elif has_glyph and not bare:
            self.subject = True
            if self.frames:
                self.frames[-1].glyphs = True
        self.w.stmts.append(st)
        self.items.append(Flow(k, st, arm))
