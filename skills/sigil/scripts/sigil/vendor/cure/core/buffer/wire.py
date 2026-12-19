"""[Wire]: one char per cell (wide → char + \\0); per row, a side table {column: cluster}
for the cells longer than one char; a style table (roles or hex); versioned.

Kind: service (a data class and pure functions from {Rows} to {Packed}).

What it does: packs a drawing for the hosts that paint cells without a terminal (the
web page, the Claude Code pane, the pi pane; TS code that cannot run Buffer): every
cell becomes exactly one code point, so a host crops, pans and measures by counting
code points; the cells whose cluster is longer than one code point (combining marks,
ZWJ sequences, VS16, flags) are also listed whole in a per-row side table, so a web
host can paint them whole; and every style becomes an entry of a small table, its
colours given as theme roles (the page recolours on a theme change) or as hex (a pane
paints cells). A host that ignores the side table renders exactly what it rendered
from version 1. The format is versioned: `WIRE = 2` is this one; a change to anything
below is a new version. (Version 1 was this format without the side table, with
trimming read on the wire char; it is not produced any more.)

Format version 2 (`pack(rows, *, colours="role")`):

- Cells. Each row is laid out as cells by Text's `put` (`[Wire] -> [Text] : put`:
  Wire calls `cure.core.text.put` itself, through Text's face, not [Cells]' `line`,
  which for a {Line} is that same call and so gives the same cells; Wire imports
  nothing from `cells`; the fast path below lays the cells `put` would give without
  calling it) (so widths come from the one
  |WideTable| the hosts share, controls are U+FFFD, marks ride their base, a
  base-less mark at the start of a row is dropped). Each cell is one code point on
  the wire: a narrow cell is its glyph's FIRST code point (marks, joiners and
  selectors after it are left to the side table); a head is its glyph's first code
  point; its tail is `"\\0"` (U+0000). So a wide glyph is `char + "\\0"`, and a row's
  text has exactly as many code points as the row has cells; a cell's column is its
  code-point offset in the row's text.
- Clusters (the side table). For each row, the pairs `(column, cluster)`, in
  ascending column order, one for each kept cell (see Runs: trimmed cells have none)
  whose glyph is longer than one code point: `column` is the cell's 0-based column in
  the row (for a wide glyph, its head's column; a tail never has an entry), and
  `cluster` is the cell's whole glyph exactly as Text's `put` laid it out (no
  normalization; its first code point is the wire char at that column). A cell whose
  glyph is one code point (U+FFFD for a control included) has no entry. A row with no
  such cell has the empty table `()`.
- Styles. Each style becomes an entry `(fg, bg, attrs, link)`:
  - `fg`, `bg`: `None` for no colour (a style field `None`, or a `Colour` of form
    `"default"`); otherwise, with `colours="role"`, the colour's `role` when it is
    not `""`, else its hex; with `colours="hex"`, always its hex. A colour's hex is
    `"#rrggbb"` (lower case): `Colour.hex` for forms `"rgb"` and `"ink"` (the ink's
    24-bit value), and Style's `palette_rgb(i)` for form `"index"` (i) and form
    `"name"` (`i = NAMES.index(name)`, the xterm defaults).
  - `attrs`: a `str` of the letters for the flags the style holds, in this order:
    `"b"` bold, `"d"` dim, `"i"` italic, `"u"` underline (any underline style), `"s"`
    strike, `"r"` reverse; `""` for none. The underline colour is not carried.
  - `link`: the style's `link`, or `None`.
  A `None` style is the plain entry `(None, None, "", None)`, and so is `Style()`.
  The table always starts with the plain entry at index 0; every other distinct
  entry follows in order of first appearance (rows top to bottom, cells left to
  right, trimmed cells included). Styles that encode alike share one entry.
- Runs. A row is a tuple of runs `(text, style_id)`: adjacent cells with the same id
  are one run. Trailing blanks are dropped: from the end of a row, cells whose glyph
  is exactly `" "` and whose entry has no `bg` and none of `"u"`, `"s"`, `"r"`
  (nothing a host would draw; a space carrying a mark, `" \\u0301"`, is drawn and
  kept). Then trailing empty rows are dropped, and their side tables with them, so
  `len(clusters) == len(rows)`.
- `width`: `rows.width` (the widest row in cells, before trimming), counted from the
  cells laid (a line's width is the number of cells `put` gives it), so no second pass
  measures the text; for a line that is not a {Line} (Rows stores lines as given),
  `rows.width` itself, with whatever it raises; `height`: the number of rows given
  (before trimming); `colours`: `"role"` or `"hex"`.

Speed (N5): `pack` has a fast path, and its output is the same as without it (equal
`Packed`, field for field, the same errors in the same order). A span of a plain
{Line} whose text is all narrow single-code-point cells (printable ASCII, "é", box
drawing; no control, mark, joiner, selector or regional indicator), with no ZWJ just
before it and no extender just after it (a cluster can cross a span's edge), is laid
without a `Cell` per character: its code points go into the row's runs directly, its
style entry looked up once. Each stretch of the other spans is laid by `put` on its
own, which gives there the cells it gives within the whole line (each stretch starts
and ends at a cluster break). A line that is not a plain {Line} is `put` whole.

Data (frozen dataclass, stored as given):
- `Packed(version: int, width: int, height: int, colours: str,
  styles: tuple[tuple, ...], rows: tuple[tuple[tuple[str, int], ...], ...],
  clusters: tuple[tuple[tuple[int, str], ...], ...])`. `clusters` has no default;
  `pack` gives it one table per row of `rows`, in the same order.
  - `data() -> dict`: the JSON-ready form, keys in this order: `"wire"` (version),
    `"width"`, `"height"`, `"colours"`, `"styles"` (a list of 4-lists), `"rows"` (a
    list of rows, each a list of `[text, style_id]` 2-lists), then `"clusters"` only
    when at least one row's table is non-empty: a list with one entry per row (an
    empty list for a row with none), each a list of `[column, cluster]` 2-lists in
    column order, `column` an `int` (not a string key). When every table is empty the
    key is absent, so a drawing without long clusters has exactly the version-1 keys.
  - `json() -> str`: `json.dumps(data(), ensure_ascii=False, separators=(",", ":"))`
    (so `"\\0"` appears as the JSON escape `\\u0000`; marks, joiners and selectors
    appear as themselves).

Operations:
- `pack(rows, *, colours="role") -> Packed`: the format above, from a {Rows}.
- `packed(source, *, colours="role") -> Packed`: what a host asks for: `source` is a
  {Rows}, a {Grid} (read as `runs(grid)`, so `width` is the grid's), or anything
  `Rows.of` takes; then `pack`.

Inputs: `rows`: a {Rows}; `source`: as above; `colours`: `"role"` or `"hex"`.
Outputs: {Packed}: version `WIRE` (2), the style table, the rows of runs and, per row,
  the side table of long clusters.
Errors: `TypeError` when `rows` is not a `Rows` (`pack`) or `source` is none of the
  accepted types (`packed`), or a style is neither `None` nor a `Style`; `ValueError`
  when `colours` is neither `"role"` nor `"hex"`.
Effects: none.

Usage:
    from cure.core.style import Style, resolve, Name
    from cure.core.buffer.rows import Rows
    from cure.core.buffer.wire import pack
    teal = Style(fg=resolve(Name("#2aa198", "kinds-service")), bold=True)
    p = pack(Rows.of([[("中x", teal), ("  ", None)]]))
    p.rows        # ((("中\\0x", 1),),): the trailing blanks dropped
    p.clusters    # ((),): no cell longer than one code point
    p.styles      # ((None, None, "", None), ("kinds-service", None, "b", None))
    pack(Rows.of([[("a", teal)]]), colours="hex").styles[1]   # ("#2aa198", None, "b", None)
    p.json()      # '{"wire":2,"width":5,"height":1,"colours":"role",'
                  # '"styles":[[null,null,"",null],["kinds-service",null,"b",null]],'
                  # '"rows":[[["中\\u0000x",1]]]}'   (no "clusters" key)

    m = pack(Rows.of(["cafe\\u0301!"]))     # a combining mark rides its base
    m.rows        # ((("cafe!", 0),),)
    m.clusters    # (((3, "e\\u0301"),),)
    m.json()      # '{"wire":2,"width":5,"height":1,"colours":"role",'
                  # '"styles":[[null,null,"",null]],"rows":[[["cafe!",0]]],'
                  # '"clusters":[[[3,"e\\u0301"]]]}'   (the U+0301 written as itself)

    f = pack(Rows.of(["ab", "\\U0001f1ef\\U0001f1f5 \\U0001f468\\u200d\\U0001f469\\u200d\\U0001f467"]))
    f.rows        # ((("ab", 0),), (("\\U0001f1ef\\0 \\U0001f468\\0", 0),))   (a flag, a ZWJ family)
    f.clusters    # ((), ((0, "\\U0001f1ef\\U0001f1f5"), (3, "\\U0001f468\\u200d\\U0001f469\\u200d\\U0001f467")))
    f.json()      # '{"wire":2,"width":5,"height":2,"colours":"role",'
                  # '"styles":[[null,null,"",null]],"rows":[[["ab",0]],[["\\U0001f1ef\\u0000 \\U0001f468\\u0000",0]]],'
                  # '"clusters":[[],[[0,"\\U0001f1ef\\U0001f1f5"],[3,"\\U0001f468\\u200d\\U0001f469\\u200d\\U0001f467"]]]}'
                  # (every escape but \\u0000 written as the code point itself)
"""

import json
from dataclasses import dataclass
from functools import lru_cache

from cure.core.style import NAMES, Colour, Style, palette_rgb
from cure.core.text import Cell, Line, Span, put
from cure.core.text.graphemes import RI_RANGE, ZWJ, extender
from cure.core.text.width import control, point

from .grid import Grid
from .rows import Rows, runs

WIRE = 2
COLOURS = ("role", "hex")
_PLAIN = (None, None, "", None)


@dataclass(frozen=True)
class Packed:
    """{Packed}: one drawing in wire format `version` (see the module)."""

    version: int
    width: int
    height: int
    colours: str
    styles: "tuple[tuple, ...]"
    rows: "tuple[tuple[tuple[str, int], ...], ...]"
    clusters: "tuple[tuple[tuple[int, str], ...], ...]"

    def data(self) -> dict:
        """The JSON-ready dict: wire, width, height, colours, styles, rows, then clusters when any row has one."""
        return {
            "wire": self.version,
            "width": self.width,
            "height": self.height,
            "colours": self.colours,
            "styles": [list(entry) for entry in self.styles],
            "rows": [[[text, i] for text, i in row] for row in self.rows],
        } | _cluster_data(self.clusters)

    def json(self) -> str:
        """The compact JSON text of `data()`."""
        return json.dumps(self.data(), ensure_ascii=False, separators=(",", ":"))


def pack(rows: Rows, *, colours: str = "role") -> Packed:
    """Rows packed in wire format 2: one code point per cell, runs, a style table, per-row clusters."""
    if not isinstance(rows, Rows):
        raise TypeError(f"expected Rows, got {type(rows).__name__}")
    if colours not in COLOURS:
        raise ValueError(f"colours must be one of {COLOURS}, got {colours!r}")
    table = {_PLAIN: 0}
    seen: dict = {}                  # id(style) -> (style id, a blank in it is trimmed)

    def sid(style: object) -> "tuple[int, bool]":
        got = seen.get(id(style))
        if got is None:
            entry = _entry(style, colours)
            got = seen[id(style)] = (table.setdefault(entry, len(table)),
                                     entry[1] is None and not any(a in entry[2] for a in "usr"))
        return got

    laid, widest, measured = [], 0, True
    for ln in rows.lines:
        segs: list = []
        w = _lay_line(ln, segs, sid)
        if w is None:
            w, measured = _lay_cells(put(ln), segs, sid), False
        widest = max(widest, w)
        laid.append(_trimmed(segs))
    while laid and not laid[-1]:
        laid.pop()
    width = widest if measured else rows.width   # a line not a plain Line: Text's width, as it was
    done = tuple(_row(segs) for segs in laid)
    return Packed(WIRE, width, len(rows.lines), colours, tuple(table),
                  tuple(r for r, _ in done), tuple(c for _, c in done))


def packed(source: "Rows | Grid | object", *, colours: str = "role") -> Packed:
    """A host's packed drawing from Rows, a Grid (via `runs`) or anything `Rows.of` takes."""
    if isinstance(source, Grid):
        return pack(runs(source), colours=colours)
    return pack(Rows.of(source), colours=colours)


def _cluster_data(clusters: tuple) -> dict:
    """`{"clusters": ...}` when any row's side table is non-empty, else `{}`."""
    if not any(clusters):
        return {}
    return {"clusters": [[[column, cluster] for column, cluster in table] for table in clusters]}


def _entry(style: object, colours: str) -> tuple:
    if style is None:
        return _PLAIN
    if not isinstance(style, Style):
        raise TypeError(f"a style must be None or a Style, got {type(style).__name__}")
    flags = (("b", style.bold), ("d", style.dim), ("i", style.italic),
             ("u", style.underline is not None), ("s", style.strike), ("r", style.reverse))
    attrs = "".join(letter for letter, on in flags if on)
    return (_colour(style.fg, colours), _colour(style.bg, colours), attrs, style.link)


def _colour(colour: "Colour | None", colours: str) -> "str | None":
    if colour is None or colour.form == "default":
        return None
    if colours == "role" and colour.role:
        return colour.role
    if colour.form in ("rgb", "ink"):
        return colour.hex
    index = colour.value if colour.form == "index" else NAMES.index(colour.value)
    return "#%02x%02x%02x" % palette_rgb(index)


def _plain_run(text: str) -> bool:
    """Speed: every code point of `text` is a cluster of its own of width 1 (a base no
    rule joins, not a control: printable ASCII and narrow glyphs like "é")."""
    if text.isascii() and text.isprintable():
        return True
    return all(map(_narrow_point, set(text)))


@lru_cache(maxsize=4096)
def _narrow_point(char: str) -> bool:
    """Speed: `char` is a cluster of its own wherever it stands, of width 1 (memoised: the
    table is frozen with the release)."""
    return not (control(char) or extender(char) or RI_RANGE[0] <= ord(char) <= RI_RANGE[1]
                or point(char) != 1)


def _lay_line(ln: object, segs: list, sid) -> "int | None":
    """Lays a plain Line (a tuple of Spans of `str`) into `segs` and returns its width in
    cells; None for anything else (the caller lays it through `put` whole). A span of
    narrow single-code-point cells whose neighbours cannot join it (no ZWJ before, no
    extender after) is one segment as it is (the fast path); each stretch of the other
    spans is laid by `put`, which then gives the cells it gives within the whole line."""
    if ln.__class__ is not Line or ln.spans.__class__ is not tuple:
        return None
    for span in ln.spans:
        if span.__class__ is not Span or span.text.__class__ is not str:
            return None
    spans = [span for span in ln.spans if span.text]
    w, slow, last = 0, [], len(spans) - 1
    for k, span in enumerate(spans):
        text = span.text
        if (_plain_run(text) and (k == 0 or spans[k - 1].text[-1] != ZWJ)
                and (k == last or not _joins(spans[k + 1].text[0]))):
            if slow:
                w += _lay_cells(put(Line(tuple(slow))), segs, sid)
                slow = []
            i, blank = sid(span.style)
            segs.append((text, i, blank, ()))
            w += len(text)
        else:
            slow.append(span)
    if slow:
        w += _lay_cells(put(Line(tuple(slow))), segs, sid)
    return w


@lru_cache(maxsize=4096)
def _joins(char: str) -> bool:
    """Speed: `char` joins the cluster before it (an extender: a mark, ZWJ, a selector)."""
    return extender(char)


def _lay_cells(cells: "tuple[Cell, ...]", segs: list, sid) -> int:
    """Lays cells into `segs`, one segment each, and returns how many there are."""
    for cell in cells:
        i, blank = sid(cell.style)
        glyph = cell.glyph
        char = "\0" if cell.width == 0 else glyph[0]
        segs.append((char, i, blank, ((0, glyph),) if len(glyph) > 1 else ()))
    return len(cells)


def _trimmed(segs: list) -> list:
    """The segments without the trailing blanks a host would not draw: cells whose glyph
    is exactly " " (a wire " " with no side-table entry) in a style that draws nothing."""
    while segs:
        text, i, blank, longs = segs[-1]
        if not blank:
            break
        keep = len(text.rstrip(" "))
        if longs:
            keep = max(keep, longs[-1][0] + 1)
        if keep:
            if keep < len(text):
                segs[-1] = (text[:keep], i, blank, longs)
            break
        segs.pop()
    return segs


def _row(segs: list) -> "tuple[tuple, tuple]":
    """A row's runs (adjacent segments of one style id joined) and its side table."""
    runs: list[list] = []
    longs: list = []
    column = 0
    for text, i, _, ls in segs:
        if ls:
            longs.extend((column + offset, glyph) for offset, glyph in ls)
        if runs and runs[-1][1] == i:
            runs[-1][0].append(text)
        else:
            runs.append([[text], i])
        column += len(text)
    return tuple(("".join(texts), i) for texts, i in runs), tuple(longs)
