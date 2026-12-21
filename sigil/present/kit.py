"""
sigil.present.kit — the drawing kit every view of sigil view shares.

Not a command: the app (sigil.present.app) loads it, and the views
(sigil.present.views: graph, tree, flow, run) draw with it. It holds:

    styles      the theme's colours as (fg, bg, bold) styles — apply_theme(),
                use_theme(), use_dialect(), kind_color(), edge_style(), muted()
    cells       cell_width() — a drawn width in terminal columns (wide CJK 2,
                combining marks 0), never len() — and cut_cells, ljust_cells,
                wrap_cells by it
    Canvas      a grid of (char, style) cells with box-drawing strokes that merge
    frames      FrameMemo, Plan, Retained: what a run drawn frame after frame
                keeps — a drawing laid out once, then only what changed repainted
    runs        a glyph / payload / modifier / label as styled text runs; chips
                (a scene wire's: wire_chip_text, chip_lists)
    wire looks  colour_of (a theme role → its Colour now), wire_style (a run's
                overlay states)
    the model   block titles, sections, notes and their tags; the graph readings
                they use (node_lines, edge_blocks, note_index, …) are core's
                (sigil.core.graph, sigil.core.comments), named here for the views
    fit panels  the corner panels that take comments and payloads when a
                drawing is wider than the window (_fit_panel)
    checks      CheckMarks (findings named as a Scene names things) and their
                marks and styles, in the theme's ui.error / ui.warn roles
    output      ansi(), clip(), row_len(); doc_title(), doc_mode(), run_lint()

The generic parts come from cure (vendored under sigil.vendor): cell widths
by grapheme cluster (Text: width, put, cut, wrap — char_cells, cell_width,
cut_cells, wrap_cells, clip and the Canvas text layer measure with them, so
the live view, --once and the frames hosts agree), the colour maths of muted /
faded / tints (Theme's derive), hex reading (Style), the stroke glyphs,
direction bits and ranks (Canvas's junctions and charset), and the frame plans
and dirty rows (Memo: Plan, held, slot, FrameMemo's Memo, Retained's moved).
The Canvas grid itself, same_look and the ANSI text stay sigil's: the views
reach the grid's cells, and colours compare by role. wrap_cells keeps
textwrap's lines for text of one-column clusters (every drawing's wrapping as
it was); cure's Wrap fills any other.

Theme application rebinds this module's style globals (GREY, EDGE_COLOR,
PAYLOAD_STYLE, … — see _theme_styles()), so other modules read them as
`kit.NAME` at call time, never as copies.
"""

from __future__ import annotations

import functools
import itertools
import re
import textwrap
from typing import NamedTuple

from sigil.core.comments import (  # noqa: F401  (some for the views, as kit.NAME)
    BLOCK_NOTE, DOC_NOTE, block_lines, block_note_key, block_string_of, note_index)
from sigil.core.graph import (  # noqa: F401  (some for the views, as kit.NAME)
    ALL_DEPTH, DIALECT_KINDS as _DIALECT_KINDS, GLYPH_KINDS, PSEUDO_LABEL,
    access_kind, base_kind as _base_kind, drawn_join, edge_blocks, node_lines,
    section_of, use_dialect_kinds, walk_breadth as _walk)
from sigil.core import graph as _graph
from sigil.core.lex import (
    BLOCK_SENTINEL, GLYPH_PREFIXES, MODIFIER_RE, PAYLOAD_PIECE_RE,
    first_content, glyph_kind, is_hidden, is_mode_line, split_lines, visible)
from sigil.core.statements import title_of
from sigil.core.tokens import lexicon
from sigil.core.vocab import Diagnostic
from sigil.analyse.lint import lint as _lint_document
from sigil.model import scene
from sigil.model.scene import EDGE_ROLE
from sigil.model.slice import STUB as _STUB
from sigil.present import themes

# cure (vendored, sigil.vendor; Present's __init__ puts it on the path): the
# generic drawing parts sigil stands on — Theme's colour maths, Style's hex
# reading, Canvas's stroke glyphs and ranks, Memo's plans and dirty rows.
from cure.core.style import parse_hex
from cure.core.text import Line as _Line, cluster as _cluster, cut as _cut, put as _put
from cure.core.text import width as _text_width, wrap as _wrap
from cure.core.text.width import cells as _cluster_cells
from cure.draw.canvas.junctions import (
    E, N, OPPOSITE, RANK, S, W, glyph as _junction_glyph, part as _junction_part)
from cure.draw.memo import Looks, Memo, Plan, held, moved, slot  # noqa: F401  (kit.NAME)
from cure.draw.theme.charset import Charset
from cure.draw.theme.derive import desaturate, mix


# ---------------------------------------------------------------------------
# Styles — a style is (fg, bg, bold) with "#rrggbb" colours or None. Colours
# come from the theme (themes/<name>.yaml, see present.themes); each one remembers
# its theme role, so a drawing can be re-coloured by role (the site does).
# ---------------------------------------------------------------------------

class Colour(str):
    """A "#rrggbb" colour tagged with its theme role, e.g. "kinds-service"."""
    role: str = ""

    def __new__(cls, value: str, role: str = ""):
        c = super().__new__(cls, value)
        c.role = role
        return c


# Node kinds: glyph brackets (core.graph.GLYPH_KINDS) and border; apply_theme()
# fills in each "color". A dialect adds kinds through its NODE_KINDS mapping (same
# keys; optional "label": fn(node) -> str); a theme's `kinds:` map recolours any
# kind by name.
_BORDERS = {"service": {"border": "square", "legend": "component"},
            "data": {"border": "square"}, "event": {"border": "square"},
            "actor": {"border": "round"}, "store": {"border": "square"},
            "state": {"border": "round"}, "alias": {"border": "square"}}
CORE_KINDS = {kind: {**GLYPH_KINDS[kind], **look} for kind, look in _BORDERS.items()}
KINDS: dict = {}                    # CORE_KINDS + the dialect's kinds, coloured
THEME: dict = {}                    # the theme in use, over the built-in colours

# The built-in colours: the sigil theme (themes/sigil.yaml), in its sections and
# role names. Every theme is applied over a fresh copy of these, so a partial
# theme overrides only what it names. Without a theme they are used as-is.
_BUILTIN_THEME = {
    "palette": {"bg": "#0d1117"},
    "kinds": {"service": "#8aa0ff", "data": "#d2a8ff", "event": "#e85d9e",
              "actor": "#7ee787", "store": "#ffbf47", "state": "#5ccfe6", "hole": "#6e7681",
              "alias": "#f08cac"},
    "edges": {"fail": "#f85149", "maybe": "#6e7681", "async": "#8b949e", "split": "#6e7681",
              "arm": "#5abea0", "access": "#bc8cff", "default": "#c9d1d9"},
    "ui": {"text": "#c9d1d9", "muted": "#8b949e", "dim": "#6e7681", "tree": "#6e7681",
           "relation": "#5abea0", "label": "#5abea0", "title": "#c9d1d9",
           "payload": "#8b949e", "note": "#8b949e", "note_tag": "#6e7681",
           "note_block": "#8b7aad", "note_inline": "#a5d6ff", "name_saturation": "0.4",
           "sim_trail": "0.6", "sim_faint": "0.4",
           "bar_fg": "#c9d1d9", "bar_bg": "#161b22", "bar_name": "#e6edf3",
           "key_fg": "#e6edf3", "key_bg": "#30363d",
           "error": "#f85149", "warn": "#ffbf47", "ok": "#3fb950", "fill": "0.22",
           "frame": "#6e7681", "section": "#8b7aad", "mode": "#e3c000"},
    # Code roles (highlight/sigil.tmTheme): payloads are drawn highlighted.
    "syntax": {"operator": "#e85d9e", "cardinality": "#f59cc4", "modifier": "#ffe0b0",
               "keyword": "#c850e0", "ref": "#bc8cff", "string": "#a5d6ff",
               "number": "#79c0ff", "punct": "#586e75", "tag": "#c9d1d9",
               "call": "#5abea0", "call_name": "#f08cac"},
    # A run whose episodes overlap: each episode's tokens in its own colour
    # (episode k: episode_((k - 1) mod 6 + 1)).
    "run": {"episode_1": "#a5d6ff", "episode_2": "#ffbf47", "episode_3": "#7ee787",
            "episode_4": "#f59cc4", "episode_5": "#bc8cff", "episode_6": "#5abea0"},
}
def _hex(value) -> str | None:
    """value as "#rrggbb" when it is a "#rrggbb" / "#rgb" colour (cure's
    parse_hex reads it), else None; its letters keep their case."""
    if not isinstance(value, str) or parse_hex(value) is None:
        return None
    return value if len(value) == 7 else "#" + "".join(ch * 2 for ch in value[1:])


def _rgb_hex(rgb) -> str:
    return "#%02x%02x%02x" % tuple(rgb)


def _fraction(value, default) -> float:
    """value as a number in 0..1, else the default."""
    try:
        k = float(value)
    except (TypeError, ValueError):
        k = float(default)
    return min(max(k, 0.0), 1.0) if k == k else float(default)


_MUTED: dict = {}


def muted(colour: "Colour") -> "Colour":
    """A glyph name's colour: its kind's colour at NAME_SATURATION of the
    saturation (HSL). Its role, "muted:<role>", lets the page do the same."""
    key = (str(colour), getattr(colour, "role", ""), NAME_SATURATION)   # one hex, two roles
    if key not in _MUTED:                                   # cure's desaturate: the same HLS maths
        _MUTED[key] = Colour(_rgb_hex(desaturate(parse_hex(colour), NAME_SATURATION)),
                             "muted:" + getattr(colour, "role", ""))
    return _MUTED[key]


_FADED: dict = {}


def faded(colour: "Colour", k: float, kind: str) -> "Colour":
    """A colour mixed toward the background, keeping fraction `k` of it — a sim
    overlay's rank: "trail" (a wire taken before, ui.sim_trail) the colour,
    "faint" (never taken, ui.sim_faint) its muted() colour. Its role,
    "<kind>:<role>", lets the page do the same. Raises ValueError for another kind."""
    if kind not in ("trail", "faint"):
        raise ValueError(f"kind must be trail or faint, not {kind!r}")
    role = getattr(colour, "role", "")
    base = muted(colour) if kind == "faint" else colour
    key = (str(base), role, kind, k, str(BG))
    if key not in _FADED:                                   # cure's mix toward the ground
        mixed = _rgb_hex(mix(parse_hex(base), parse_hex(BG), k))
        _FADED[key] = Colour(mixed, f"{kind}:{role}" if role else "")
    return _FADED[key]


def _theme_styles(t: dict) -> dict:
    """Every themed module-level style, by name, from a theme merged over the
    built-ins (apply_theme binds them). A value that isn't a colour (or a fill
    that isn't a number) falls back to the built-in."""
    def pick(section: str, key: str) -> Colour:
        value = _hex(t[section].get(key)) or _BUILTIN_THEME[section][key]
        return Colour(value, f"{section}-{key.replace('_', '-')}")

    try:
        fill = float(t["ui"]["fill"])
    except (TypeError, ValueError):
        fill = float(_BUILTIN_THEME["ui"]["fill"])
    if fill != fill:                                    # nan
        fill = float(_BUILTIN_THEME["ui"]["fill"])
    bar_bg = pick("ui", "bar_bg")
    return {
        "BG": pick("palette", "bg"),
        "FILL": min(max(fill, 0.0), 1.0),
        "HOLE_COLOR": pick("kinds", "hole"),
        "GREY": {"dim": pick("ui", "dim"), "mid": pick("ui", "muted"),
                 "light": pick("ui", "text")},
        "EDGE_COLOR": {arrow: pick("edges", role) for arrow, role in EDGE_ROLE.items()},
        "EDGE_DEFAULT": pick("edges", "default"),
        "LABEL_STYLE": (pick("ui", "label"), None, False),          # edge / trigger labels
        "REL_STYLE": (pick("ui", "relation"), None, True),          # & ? $ … in the tree
        "TREE_STYLE": (pick("ui", "tree"), None, False),            # outline rails
        "TITLE_STYLE": (pick("ui", "title"), None, True),
        "PAYLOAD_STYLE": (pick("ui", "payload"), None, False),
        "NOTE_TAG_STYLE": (pick("ui", "note_tag"), None, False),
        "NOTE_TEXT_STYLE": (pick("ui", "note"), None, False),
        # block comments vs inline (trailing) ones: tag, callout text and list
        "NOTE_STYLE": {"block": (pick("ui", "note_block"), None, False),
                       "inline": (pick("ui", "note_inline"), None, False)},
        "SYNTAX": {role: (pick("syntax", role), None, False)
                   for role in _BUILTIN_THEME["syntax"]},
        "NAME_SATURATION": _fraction(t["ui"].get("name_saturation"),
                                     _BUILTIN_THEME["ui"]["name_saturation"]),
        "SIM_TRAIL": _fraction(t["ui"].get("sim_trail"), _BUILTIN_THEME["ui"]["sim_trail"]),
        "SIM_FAINT": _fraction(t["ui"].get("sim_faint"), _BUILTIN_THEME["ui"]["sim_faint"]),
        "FRAME_STYLE": (pick("ui", "frame"), None, False),          # block frames / brackets
        "SECTION_STYLE": (pick("ui", "section"), None, False),      # `--- section ---` rules
        "MODE_STYLE": (pick("ui", "mode"), bar_bg, True),           # `#!sketch` in the bar
        "BAR_STYLE": (pick("ui", "bar_fg"), bar_bg, False),
        "BAR_NAME_STYLE": (pick("ui", "bar_name"), bar_bg, True),
        "KEY_STYLE": (pick("ui", "key_fg"), pick("ui", "key_bg"), True),
        "OK_COLOR": pick("ui", "ok"),
        "SEVERITY_COLOR": {"error": pick("ui", "error"), "warn": pick("ui", "warn")},
        "EPISODE_COLORS": tuple(pick("run", key) for key in _BUILTIN_THEME["run"]),
        "_KIND_COLOR": {kind: pick("kinds", kind) for kind in CORE_KINDS},
    }


def apply_theme(theme: dict) -> None:
    """Colour everything from a resolved theme (themes.load()), laid over a fresh
    copy of the built-in colours: whatever the theme leaves out is sigil's, never
    a previously applied theme's. Binds the names _theme_styles() returns."""
    merged = {**theme}
    for section, builtin in _BUILTIN_THEME.items():
        own = theme.get(section)
        merged[section] = {**builtin, **(own if isinstance(own, dict) else {})}
    THEME.clear()
    THEME.update(merged)
    styles = _theme_styles(merged)
    for kind, colour in styles.pop("_KIND_COLOR").items():
        CORE_KINDS[kind]["color"] = colour
    globals().update(styles)
    _refresh_kinds()


def use_theme(spec: str | None = None, dialect=None) -> None:
    """Load a theme by name or path and apply it: `spec` (an explicit --theme)
    wins, then $SIGIL_THEME, then the dialect's THEME, else sigil (themes.load).
    Without sigil.present.themes the built-in sigil colours stay. Raises
    ValueError for a theme that can't be found or read."""
    if themes is not None:
        apply_theme(themes.load(spec, dialect))
    elif spec:
        raise ValueError("--theme needs sigil.present.themes")


def use_dialect(dialect) -> None:
    """Make the dialect's extra node kinds (if any) drawable (and named so by
    core.graph.node_label)."""
    use_dialect_kinds(dialect)
    _refresh_kinds()


_STYLED = 0     # bumped when a theme or a dialect is applied: FrameMemo drops its plans


def _refresh_kinds() -> None:
    global _STYLED
    _STYLED += 1
    KINDS.clear()
    KINDS.update(CORE_KINDS)
    themed = THEME.get("kinds", {})
    for name, spec in _DIALECT_KINDS.items():
        colour = _hex(themed.get(name))
        KINDS[name] = ({**spec, "color": Colour(colour, f"kinds-{name}")}
                       if colour else spec)


# The built-in colours until a theme is applied (`sigil view` applies --theme /
# $SIGIL_THEME). Defines BG, FILL, HOLE_COLOR, GREY, EDGE_COLOR, EDGE_DEFAULT,
# the *_STYLE tuples, OK_COLOR, SEVERITY_COLOR and EPISODE_COLORS — see _theme_styles().
apply_theme({})


def kind_color(kind: str) -> str:
    return KINDS.get(kind, {}).get("color", GREY["light"])


def _tint(hex_colour: str) -> str:
    """The colour mixed toward the background — a box fill that keeps the label legible."""
    mixed = _rgb_hex(mix(parse_hex(hex_colour), parse_hex(BG), FILL))
    role = getattr(hex_colour, "role", "")
    return Colour(mixed, "tint:" + role if role else "")


def edge_style(kind: str):
    if kind == "trigger":                     # event ⇢ the owner of the state it drives
        return (kind_color("event"), None, False)
    return (EDGE_COLOR.get(_base_kind(kind), EDGE_DEFAULT), None, False)


# A run whose episodes overlap (sim.Frame.episodes holds more than one): each
# token moving or returning is drawn as its episode's number, one cell, in that
# episode's colour from the run palette (theme section `run`); a failed or
# cancelled token keeps its ✕ / ⊘. With one episode running, tokens are as ever.
EPISODE_MARKS = "123456789abcdefghijklmnopqrstuvwxyz"


def episode_mark(k: int) -> str:
    """Episode k's one-cell mark: 1 … 9, then a … z, then `+`."""
    return EPISODE_MARKS[k - 1] if 1 <= k <= len(EPISODE_MARKS) else "+"


def episode_colour(k: int) -> Colour:
    """Episode k's colour: the run palette's (run.episode_1 …), in turn."""
    return EPISODE_COLORS[(k - 1) % len(EPISODE_COLORS)]


def episode_glyph(tok, mark: str, style: tuple, overlap: bool) -> tuple:
    """(mark, style) of the token `tok` (a sim.Token) a view draws as (mark,
    style): while episodes overlap (`overlap`: more than one runs in its frame)
    its episode's mark and colour, bold as it was — unless it failed or was
    cancelled; otherwise as it is."""
    if not overlap or tok.state in ("failed", "cancelled"):
        return mark, style
    return episode_mark(tok.episode), (episode_colour(tok.episode), None, style[2])


# A flow's `: payload` drawn in the graph view as a chip on its edge (not a glyph,
# so not in KINDS): the edge runs src → chip → dst, the chip on its own layer. A
# chip also carries an edge's modifiers (m key) and a branch arm's label.
CHIP = "payload"
# A joined endpoint (`&` all, `&?` race, `/` one of): a bar the joined edges fork
# from or meet at, labelled with the join. A branch's choice: a ◇ decision node.
JOIN = "join"
DECISION = "decision"
SYNTHETIC = (CHIP, JOIN, DECISION)


STUB_MARK = "⋯"         # after a slice stub's label: the slice's boundary


def is_stub(n) -> bool:
    """Whether a node is a slice's stub (sigil.model.slice): a node outside the
    slice that a kept edge reaches, drawn muted, unfilled, its label ` ⋯`."""
    return bool(getattr(n, "attrs", None) and n.attrs.get(_STUB))


def node_styles(n):
    """(border style, label style) for a node box, colour-coded by kind (a
    slice stub: the kind's muted colour, no fill)."""
    if is_stub(n):
        colour = muted(HOLE_COLOR if n.is_hole else kind_color(n.kind))
        return (colour, None, False), (colour, None, False)
    if n.kind == CHIP:
        return (GREY["dim"], None, False), (PAYLOAD_STYLE[0], None, False)
    if n.kind in (JOIN, DECISION):
        return FRAME_STYLE, (SYNTAX["keyword"][0], None, True)
    colour = HOLE_COLOR if n.is_hole else kind_color(n.kind)
    fill = _tint(colour)
    return (colour, fill, False), (colour, fill, True)


def node_label(n) -> str:
    """A drawn node's label: a chip or join its text, a decision `◇ text`, a
    glyph as the notation writes it (core.graph.node_label); a control or format
    character escaped in each (lex.visible)."""
    if n.kind in (CHIP, JOIN):
        return visible(n.name)
    if n.kind == DECISION:
        return f"◇ {visible(n.name)}"
    if is_stub(n):
        return f"{_graph.node_label(n)} {STUB_MARK}"
    return _graph.node_label(n)


# A stream's mark beside its label where no box shape can show it (tree rows).
STREAM_MARK = "≋"


def edge_text(g, e) -> str:
    return f"{node_label(g.nodes[e.src])} {e.kind} {node_label(g.nodes[e.dst])}"


# ---------------------------------------------------------------------------
# Canvas — a grid of (char, style); lines are stored as direction bitmasks so
# crossings and corners resolve to the right box-drawing junction.
# ---------------------------------------------------------------------------

U, R, D, L = N, E, S, W              # cure's direction bits: up, right, down, left
_OPP = OPPOSITE

# A stroke's weight in cure's junctions (sigil's names: hdash is heavy-dashed,
# the trigger stroke) and the rank by which crossing strokes take a cell.
_WEIGHT = {"light": "light", "heavy": "heavy", "double": "double", "dashed": "dashed",
           "dotted": "dotted", "hdash": "heavy-dashed"}
_STROKE_RANK = {stroke: RANK[weight] for stroke, weight in _WEIGHT.items()}
_CHARSET = Charset()                # cure's Unicode box drawing
_DASHES = ("dashed", "dotted", "heavy-dashed")


def _stroke_char(stroke: str, mask: int) -> str:
    """The glyph a stroke draws at a cell of direction mask `mask`, from cure's
    charset: a dashed stroke is dashed only where it runs straight (or ends);
    its corners, tees and crosses are light (sigil's look: a heavy-dashed
    trigger turns a light corner too). No arm: a blank."""
    if not mask:
        return " "
    weight = _WEIGHT.get(stroke, "light")
    if weight in _DASHES and _junction_part(mask) not in ("h", "v"):
        weight = "light"
    return _junction_glyph(mask, weight, _CHARSET)

# Each arrow kind's source marker in the tree view (its stroke comes from _stroke).
# A `<->` lane starts in ▶ (its row also gets ◀: ◀──▶ both ways); a permission
# lane (the a key) starts in its access letter: r read, w write, b borrow, ƀ a
# borrow narrowed to read (`@borrow(read)`: b with its write struck off).
SOURCE_MARK = {"->": "●", "~>": "○", "=>": "◆", "!>": "✖", "?>": "◇", "*>": "✱",
               "<->": "▶", "trigger": "◎",
               "access:r": "r", "access:w": "w", "access:b": "b", "access:ƀ": "ƀ"}


def _stroke(kind: str) -> str:
    """The stroke an arrow kind draws with: one per kind, so a drawing reads
    without colour (`->` / `!>` / `<->` share the light stroke and differ in their
    heads). Triggers are heavy-dashed (╍╏), never the dashed ╌╎ of `~>`."""
    return _STROKES.get(_base_kind(kind), "light")


_STROKES = {"=>": "heavy", "*>": "double", "~>": "dashed", "trigger": "hdash",
            "?>": "dotted", "]>[": "dotted", "arm": "dotted", "access": "dotted"}


# ---------------------------------------------------------------------------
# Cells — what a drawing measures, by cure's Text (round 12): a terminal shows
# text by grapheme cluster, each cluster 0, 1 or 2 columns from cure's one
# |WideTable| (a CJK character two, a letter and its combining marks one, an
# emoji ZWJ sequence or a flag two, Hangul L V T jamo one syllable of two), so a
# drawn width is cell_width(text), never len(text). A Canvas cell is one column:
# a wide cluster takes two, the second holding WIDE_TAIL. The hosts (the Claude
# Code pane, pi, the page) read the same widths from frames' packed rows.
# ---------------------------------------------------------------------------

WIDE_TAIL = ""          # the second cell of a wide character: draws nothing


def char_cells(ch: str) -> int:
    """The columns one grapheme cluster `ch` takes (a single code point is
    measured as a cluster of its own): cure's cluster rule, 0, 1 or 2."""
    return 1 if ch < "\x80" and len(ch) == 1 else _cluster_cells(ch)


def clusters(s: str) -> tuple:
    """`s` cut into grapheme clusters (cure's Graphemes)."""
    return tuple(s) if s.isascii() and s.isprintable() else _cluster(s)


def unhidden(s: str) -> str:
    """`s` with each control or format character that takes a cell (char_cells 1)
    drawn as `?`, so a canvas never writes one to the terminal and every column
    stays where its width put it. A zero-width one (ZWSP, ZWJ …) stays joined to
    the character before it, as in an emoji. Names are escaped before they are
    measured (lex.visible, via node_label); this guards every other text drawn."""
    return "".join("?" if is_hidden(ch) and char_cells(ch) == 1 else ch for ch in s)


def cell_width(s: str) -> int:
    """The columns text takes in a terminal (len(s) for ASCII): cure's width."""
    if s.isascii():
        return len(s)
    return _text_width(s)


def cut_cells(s: str, n: int) -> str:
    """The longest start of s that fits n columns (s[:n] for ASCII): cure's
    cut, so a wide cluster that would straddle the edge is left out and a
    combining mark stays with its base."""
    if s.isascii():
        return s[:max(n, 0)]
    return _cut(_Line.of(s), max(n, 0)).plain


def _one_per_cell(s: str, n: int | None = None) -> bool:
    """Whether every code point of `s` is a cluster of its own one column wide
    (so an index into `s` is a column); `n`: its cell_width, when known."""
    if s.isascii():
        return True
    return (cell_width(s) if n is None else n) == len(s) == len(_cluster(s))


def plural(n: int, word: str) -> str:
    """`1 unit`, `3 units`."""
    return f"{n} {word}{'' if n == 1 else 's'}"


def ljust_cells(s: str, n: int, fill: str = " ") -> str:
    """s padded with fill to n columns (str.ljust by drawn width)."""
    return s + fill * (n - cell_width(s))


_BREAKS = str.maketrans("\n\r\v\f", "    ")    # textwrap's replace_whitespace


def wrap_cells(text: str, width: int, indent: str = "", hyphens: bool = True,
               long_words: bool = True) -> list:
    """textwrap.wrap by drawn width (indent: its subsequent_indent, hyphens:
    break_on_hyphens, long_words: break_long_words). Text whose clusters are
    one column each gets textwrap's own lines (as every drawing always has);
    any other text cure's Wrap fills, by cluster width: CJK breaks between any
    two wide characters, and a word wider than its line is cut by columns
    when long_words, else left whole on a line of its own. Read as textwrap
    reads it: tabs expanded, line breaks taken as spaces. A width under 1 is
    taken as 1; an indent as wide as the line is dropped."""
    width = max(width, 1)
    if _one_per_cell(text) and _one_per_cell(indent):
        return textwrap.wrap(text, width, subsequent_indent=indent,
                             break_on_hyphens=hyphens, break_long_words=long_words)
    if cell_width(indent) >= width:
        indent = ""
    if not text.isprintable():
        text = text.expandtabs().translate(_BREAKS)
    return [line.plain for line in _wrap(text, width, indent=indent, hyphens=hyphens,
                                         long_words=long_words)]


class Probe(tuple):
    """A style that draws exactly like the (fg, bg, bold) it wraps but equals
    only another Probe, so Canvas.rows never merges it into a plain run and
    the cells drawn in it can be found in the finished rows (probed_box): a
    view's sim focus — where a frame's action is — read back out of a drawing
    made with its tokens and active nodes in Probe styles."""
    __slots__ = ()

    def __eq__(self, other):
        return isinstance(other, Probe) and tuple.__eq__(self, other)

    def __ne__(self, other):
        return not self == other

    __hash__ = tuple.__hash__


def probed(runs: list) -> list:
    """runs with every style a Probe (an unstyled run a plain-text Probe)."""
    return [(text, Probe(style if style is not None else (None, None, False)))
            for text, style in runs]


def probed_box(rows) -> tuple | None:
    """(x, y, w, h) around every cell drawn in a Probe style; None: none."""
    cells = []
    for y, row in enumerate(rows):
        x = 0
        for text, style in row:
            n = cell_width(text)
            if isinstance(style, Probe) and n:
                cells += [(x, y), (x + n - 1, y)]
            x += n
    if not cells:
        return None
    xs, ys = [x for x, _y in cells], [y for _x, y in cells]
    return min(xs), min(ys), max(xs) - min(xs) + 1, max(ys) - min(ys) + 1


def _line_cell(line) -> tuple | None:
    """A Canvas.lines entry [mask, stroke, style] as the (char, style) it draws."""
    if line is None:
        return None
    mask, stroke, style = line
    ch = _LINE_CHARS.get((stroke, mask))
    if ch is None:
        ch = _LINE_CHARS[(stroke, mask)] = _stroke_char(stroke, mask)
    return ch, style


_LINE_CHARS = {}    # (stroke, mask) → its char, as _line_cell finds them


MAX_CELLS = 1_000_000    # the largest drawing a view draws (columns × rows)


class TooLarge(ValueError):
    """A drawing larger than MAX_CELLS: a view says so instead of drawing it
    (bounded) — a fan-in of thousands of wires is millions of cells, and its
    working state many times that."""

    def __init__(self, w: int, h: int):
        self.w, self.h = w, h
        super().__init__(f"the drawing would be {w}×{h} cells, over {MAX_CELLS:,}")


def check_size(w: int, h: int) -> None:
    """Raise TooLarge when a w × h drawing is over MAX_CELLS (a view checks
    its layout's size before it routes or paints; every Canvas as it grows)."""
    if w * h > MAX_CELLS:
        raise TooLarge(w, h)


def bounded(view: str):
    """A view's compose wrapped so a TooLarge drawing comes back as one row
    saying so (and its width) rather than an exhausted machine."""
    def wrap(fn):
        @functools.wraps(fn)
        def compose(*args, **kwargs):
            try:
                return fn(*args, **kwargs)
            except TooLarge as exc:
                text = (f"{view}: not drawn: {exc}; draw less of it (--depth, "
                        "a section of its own) or try another view")
                return [[(text, (GREY["mid"], None, False))]], cell_width(text)
        return compose
    return wrap


class Canvas:
    CORNERS: dict = {}          # a line's char → the char drawn instead (a subclass's look)

    def __init__(self):
        self.text: dict = {}    # (x, y) → (char, style)
        self.lines: dict = {}   # (x, y) → [mask, stroke, style]
        self.w = 0
        self.h = 0
        self._kept = None       # a kept canvas (keep_rows): y → {span: its runs}, once worked out
        self._xs = None         # … and y → {span: the columns drawn in it} (ROW_SPAN wide)
        self._wide = False      # a wide character was put: rows mend split ones
        self._under = {}        # a kept canvas: cell → what this frame's overlay() covered

    def _grow(self, x, y):
        if x >= self.w or y >= self.h:
            self.w = max(self.w, x + 1)
            self.h = max(self.h, y + 1)
            check_size(self.w, self.h)

    def put(self, x, y, s, style=None):
        """Text from column x on row y, laid by cure's Text (put): one cell a
        grapheme cluster, two a wide one (its second WIDE_TAIL); a cluster's
        combining marks and joiners ride its cell; a mark with no base before
        it in `s` is dropped."""
        if not s:
            return
        if not s.isprintable():
            s = unhidden(s)
        if s.isascii():
            n = len(s)
            self.text.update(zip(zip(range(x, x + n), itertools.repeat(y)),
                                 zip(s, itertools.repeat(style))))
            self._grow(x + n - 1, y)
            return
        at = x
        for c in _put(_Line.of(s)):
            if c.width == 0:            # a wide cluster's tail
                self._wide = True
            self.text[(at, y)] = (c.glyph, style)
            at += 1
        if at > x:
            self._grow(at - 1, y)

    def link(self, a, b, kind, style, fixed=frozenset()):
        """Connect adjacent cells a → b with a line of the given arrow kind. A cell
        takes the higher-ranked stroke of the lines through it, unless it is in
        `fixed` (its stroke is settled; the line only joins it)."""
        (ax, ay), (bx, by) = a, b
        d = R if bx > ax else L if bx < ax else D if by > ay else U
        stroke = _stroke(kind)
        self._join(a, d, stroke, style, fixed)
        self._join(b, _OPP[d], stroke, style, fixed)
        self._grow(max(ax, bx), max(ay, by))

    def _join(self, cell, bit, stroke, style, fixed=frozenset()):
        """link()'s half at one cell: its mask gains bit, its stroke the higher-ranked."""
        cur = self.lines.get(cell)
        if cur is None:
            self.lines[cell] = [bit, stroke, style]
            return
        cur[0] |= bit
        if _STROKE_RANK[stroke] > _STROKE_RANK[cur[1]] and cell not in fixed:
            cur[1], cur[2] = stroke, style

    def stub(self, cell, bit, kind, style):
        """Half a link: a line from `cell` toward one neighbour, not into it."""
        self.lines.setdefault(cell, [0, _stroke(kind), style])[0] |= bit

    def path(self, pts, kind, style):
        """link() along a polyline through pts (inlined: the views' hot loop)."""
        stroke = _stroke(kind)
        rank, lines = _STROKE_RANK[stroke], self.lines
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            dx = (x2 > x1) - (x2 < x1)
            dy = (y2 > y1) - (y2 < y1)
            if not (dx or dy):
                continue
            d = R if dx > 0 else L if dx < 0 else D if dy > 0 else U
            back = _OPP[d]
            x, y = x1, y1
            while (x, y) != (x2, y2):
                for cell, bit in (((x, y), d), ((x + dx, y + dy), back)):
                    cur = lines.get(cell)
                    if cur is None:
                        lines[cell] = [bit, stroke, style]
                    else:
                        cur[0] |= bit
                        if rank > _STROKE_RANK[cur[1]]:
                            cur[1], cur[2] = stroke, style
                x, y = x + dx, y + dy
            self._grow(max(x1, x2), max(y1, y2))

    def run(self, x0, x1, y, kind, style, hops=None, fixed=frozenset()) -> set:
        """A line x0 → x1 along row y that hops every column x where hops(x): it
        stops a cell short on each side (─│─), so it never reads as joined there.
        `fixed` as for link(). Returns the cells it drew into."""
        drawn = set()
        if x1 <= x0:
            return drawn
        stroke, lines = _stroke(kind), self.lines
        rank = _STROKE_RANK[stroke]
        hop = [hops(x) for x in range(x0, x1 + 1)] if hops is not None else None
        right = None                    # the rightmost cell a link reached
        for x in range(x0, x1):
            a, b = (x, y), (x + 1, y)
            a_hop, b_hop = (hop[x - x0], hop[x - x0 + 1]) if hop else (False, False)
            if a_hop and b_hop:
                continue
            if b_hop:
                self.stub(a, R, kind, style)
                drawn.add(a)
            elif a_hop:
                self.stub(b, L, kind, style)
                drawn.add(b)
            else:                       # link(a, b), inlined: _join at each end
                for cell, bit in ((a, R), (b, L)):
                    cur = lines.get(cell)
                    if cur is None:
                        lines[cell] = [bit, stroke, style]
                    else:
                        cur[0] |= bit
                        if rank > _STROKE_RANK[cur[1]] and cell not in fixed:
                            cur[1], cur[2] = stroke, style
                drawn.add(a)
                drawn.add(b)
                right = x + 1
        if right is not None:
            self._grow(right, y)
        return drawn

    def blit(self, other: "Canvas", ox: int, oy: int):
        """Copy another canvas's cells in at an offset (lines keep their strokes)."""
        for (x, y), v in other.text.items():
            self.text[(x + ox, y + oy)] = v
        for (x, y), v in other.lines.items():
            self.lines[(x + ox, y + oy)] = list(v)
        if other.w and other.h:
            self._grow(ox + other.w - 1, oy + other.h - 1)
        self._wide = self._wide or other._wide

    def cell(self, x, y):
        if (x, y) in self.text:
            return self.text[(x, y)]
        if (x, y) in self.lines:
            ch, style = _line_cell(self.lines[(x, y)])
            return self.CORNERS.get(ch, ch), style
        return " ", None

    def rows(self):
        """Yield each row as a list of (run_text, style) runs."""
        w, h = self.w, self.h
        if self._kept is not None:                  # a kept canvas: each span worked out once
            for y in range(h):
                yield self._kept_row(y, w)
            return
        if type(self).cell is not Canvas.cell:      # a subclass's cells: ask for each
            grid = [{x: self.cell(x, y) for x in range(w)} for y in range(h)]
        else:                                       # else only the drawn cells, by row
            grid, corners = [{} for _y in range(h)], self.CORNERS
            for (x, y), line in self.lines.items():
                if 0 <= x < w and 0 <= y < h:
                    grid[y][x] = _line_cell(line)
                    if corners:
                        ch, style = grid[y][x]
                        grid[y][x] = corners.get(ch, ch), style
            for (x, y), v in self.text.items():
                if 0 <= x < w and 0 <= y < h:
                    grid[y][x] = v
        for cells in grid:
            yield self._runs(self._mend(cells), w)

    def _mend(self, cells: dict) -> dict:
        """A row's cells ({x: (char, style)}) with every wide character that
        lost a half to a later put drawn as a blank, so the row keeps its
        columns. Unchanged when no wide character was put."""
        if not self._wide:
            return cells
        for x, (ch, st) in list(cells.items()):
            if ch == WIDE_TAIL:
                head = cells.get(x - 1)
                if head is None or not head[0] or char_cells(head[0]) != 2:
                    cells[x] = (" ", st)
            elif ch and char_cells(ch) == 2:
                tail = cells.get(x + 1)
                if tail is None or tail[0] != WIDE_TAIL:
                    cells[x] = (" ", st)
        return cells

    @staticmethod
    def _runs(cells: dict, w: int) -> list:
        """One row's runs: its drawn cells ({x: (char, style)}) merged by style,
        the blanks between them unstyled, the last run's trailing blanks cut."""
        return _cut_tail(Canvas._span(cells, 0, w))

    @staticmethod
    def _span(cells: dict, lo: int, hi: int) -> list:
        """The runs of columns lo … hi-1 of a row (`cells`: its drawn cells
        there, {x: (char, style)}): merged by style, the blanks unstyled, up
        to hi (no blanks cut). Neighbours merge only when they draw alike
        (same_look): one hex in two theme roles stays two runs."""
        runs = []
        last = None                     # the open run: [chars, style]
        at = lo                         # the next column to fill
        for x in sorted(cells) + [hi]:
            if x > at:                  # blank cells up to x
                if last is not None and last[1] is None:
                    last[0].append(" " * (x - at))
                else:
                    last = [[" " * (x - at)], None]
                    runs.append(last)
            if x == hi:
                break
            ch, st = cells[x]
            if last is not None and same_look(last[1], st):
                last[0].append(ch)
            else:
                last = [[ch], st]
                runs.append(last)
            at = x + 1
        return [("".join(t), s) for t, s in runs]

    def _kept_row(self, y: int, w: int) -> list:
        """Row y of a kept canvas: each span of ROW_SPAN columns worked out once
        (until a cell of it changes), the spans' runs joined — the row as
        _runs works it out. A row with a wide character or a subclass's
        cells is worked out whole (a wide character may straddle two spans)."""
        spans = self._kept.setdefault(y, {})
        if self._wide or type(self).cell is not Canvas.cell:
            if None not in spans:
                spans[None] = self._runs(self._mend(self._row_cells(y)), w)
            return list(spans[None])
        xs, out = self._xs.get(y, {}), []
        for k in range((w + ROW_SPAN - 1) // ROW_SPAN):
            lo, hi = k * ROW_SPAN, min((k + 1) * ROW_SPAN, w)
            got = spans.get(k)
            if got is None or got[0] != hi:
                got = spans[k] = (hi, self._span(self._cells_at(y, xs.get(k, ())), lo, hi))
            _join_runs(out, got[1])
        return _cut_tail(out)

    def _cells_at(self, y: int, xs) -> dict:
        """{x: (char, style)} of a kept canvas's row y at the columns xs."""
        out, corners = {}, self.CORNERS
        for x in xs:
            if not 0 <= x < self.w:
                continue
            v = self.text.get((x, y))
            if v is None:
                ch, style = _line_cell(self.lines[(x, y)])
                v = (corners.get(ch, ch), style) if corners else (ch, style)
            out[x] = v
        return out

    def _row_cells(self, y: int) -> dict:
        """{x: (char, style)}: the cells rows() reads on row y of a kept canvas."""
        if type(self).cell is not Canvas.cell:
            return {x: self.cell(x, y) for x in range(self.w)}
        out, corners = {}, self.CORNERS
        for x in sorted(x for xs in self._xs.get(y, {}).values() for x in xs):
            if not 0 <= x < self.w:
                continue
            v = self.text.get((x, y))
            if v is None:
                ch, style = _line_cell(self.lines[(x, y)])
                v = (corners.get(ch, ch), style) if corners else (ch, style)
            out[x] = v
        return out

    def keep_rows(self) -> "Canvas":
        """This canvas kept from frame to frame of a run (Retained): its rows are
        worked out once each and kept, and from now on only splice() may
        change it. Returns itself."""
        self._kept, self._xs = {}, {}
        for x, y in itertools.chain(self.text, self.lines):
            self._xs.setdefault(y, {}).setdefault(x // ROW_SPAN, set()).add(x)
        return self

    def splice(self, other: "Canvas", ys) -> None:
        """A kept canvas's rows `ys` replaced by the same rows of `other` (a
        drawing of the same size whose rows ys are right; the rest of it may
        be anything): their cells are other's, their runs worked out again."""
        ys = set(ys)
        for y in ys:
            for xs in self._xs.pop(y, {}).values():
                for x in xs:
                    self.text.pop((x, y), None)
                    self.lines.pop((x, y), None)
            self._kept.pop(y, None)
        for (x, y), v in other.text.items():
            if y in ys:
                self.text[(x, y)] = v
                self._xs.setdefault(y, {}).setdefault(x // ROW_SPAN, set()).add(x)
        self._wide = self._wide or other._wide
        for (x, y), v in other.lines.items():
            if y in ys:
                self.lines[(x, y)] = list(v)
                self._xs.setdefault(y, {}).setdefault(x // ROW_SPAN, set()).add(x)

    def patch(self, other: "Canvas", cells) -> None:
        """A kept canvas's `cells` replaced by the same cells of `other` (a
        drawing whose cells `cells` are right; elsewhere it may be anything):
        each takes other's text and line there, or none; only their rows are
        worked out again. splice() by the cell, for a drawing whose rows are
        wide (a row of many elements, a few of which look different)."""
        text, lines = other.text, other.lines
        for cell in cells:
            self._set(cell, text.get(cell), lines.get(cell))
        self._wide = self._wide or other._wide

    def _set(self, cell, text, line) -> None:
        """One cell of a kept canvas set to `text` and `line` (None: none)."""
        x, y = cell
        if text is None:
            self.text.pop(cell, None)
        else:
            self.text[cell] = text
        if line is None:
            self.lines.pop(cell, None)
        else:
            self.lines[cell] = list(line)
        k = x // ROW_SPAN
        xs = self._xs.setdefault(y, {}).setdefault(k, set())
        if text is None and line is None:
            xs.discard(x)
        else:
            xs.add(x)
            self._grow(x, y)
        spans = self._kept.get(y)
        if spans is not None:
            spans.pop(k, None)
            spans.pop(None, None)

    def overlay(self, x, y, s, style=None) -> None:
        """put() onto a kept canvas for one frame only (a run's tokens): the
        cells it covers remember what they held, and clear_overlay() puts
        that back. A later overlay over an earlier one wins its cells."""
        top = Canvas()
        top.put(x, y, s, style)
        for cell, v in top.text.items():
            if cell not in self._under:
                self._under[cell] = self.text.get(cell)
            self._set(cell, v, self.lines.get(cell))
        self._wide = self._wide or top._wide

    def clear_overlay(self) -> None:
        """A kept canvas as it was before this frame's overlay() calls."""
        under, self._under = self._under, {}
        for cell, v in under.items():
            self._set(cell, v, self.lines.get(cell))


ROW_SPAN = 128      # a kept canvas works a row out in spans this wide (Canvas._kept_row)


def _join_runs(out: list, runs: list) -> None:
    """runs appended to out, the first merged into out's last when they draw
    alike (same_look: same style, each colour of the same role)."""
    if out and runs and same_look(out[-1][1], runs[0][1]):
        out[-1] = (out[-1][0] + runs[0][0], out[-1][1])
        out.extend(runs[1:])
    else:
        out.extend(runs)


def _cut_tail(runs: list) -> list:
    """A row's runs with the last one's trailing blanks cut (and it dropped when
    nothing is left of it)."""
    if runs:
        runs[-1] = (runs[-1][0].rstrip(), runs[-1][1])
    return [(t, s) for t, s in runs if t]


def _first_fit(cols: list, lo: int, hi: int) -> int:
    """Interval packing: the first column whose spans all clear [lo, hi] by a cell
    (a new column when none does). Records the span there; returns the column."""
    for k, spans in enumerate(cols):
        if all(hi < a - 1 or lo > b + 1 for a, b in spans):
            spans.append((lo, hi))
            return k
    cols.append([(lo, hi)])
    return len(cols) - 1


# ---------------------------------------------------------------------------
# Frames — what drawing a run frame after frame keeps. A run's frames differ
# only in how things look (a wire lit or muted, a label's status, a badge, a
# token's cell); the layout holds still (every badge padded to its widest over
# the run). So a view lays a drawing out once per plan (FrameMemo) and repaints
# only the rows of what looks different (Retained).
# ---------------------------------------------------------------------------

# Plan, held and slot are cure's Memo (imported above): a Plan per drawing,
# what it works out once (held) and the slots one compose fills in order.

class FrameMemo(Memo):
    """What a caller that draws a run frame after frame (view.ViewState, a
    pane) keeps between its frames: a Plan per drawing — a view, its options
    and width, the document, the run and the checks overlay drawn — the
    newest KEEP of them (cure's Memo). Pass one to view.compose_view for every
    frame of a run; a drawing made with it is the drawing made without it. A
    theme or a dialect applied in between starts every plan afresh (what they
    keep is drawn in the colours and kinds of then): the memo's epoch is the
    kit's style count."""
    KEEP = 8

    def __init__(self):
        super().__init__(self.KEEP)

    def plan(self, key: tuple, holds: tuple) -> Plan:
        """The Plan of the drawing `key` names (the view's name and options) of
        the objects `holds` (the document, the run, the overlay: the same
        objects, not equal ones), begun (Plan.begin)."""
        return super().plan(key, holds, epoch=_STYLED).begin()


def same_look(a, b) -> bool:
    """a and b draw alike: equal, and each colour in them (a Colour, at the same
    place in both) of the same theme role — "#6e7681" as edges-maybe is not
    "#6e7681" as edges-split."""
    return a is b or (a == b and _same_roles(a, b))


def _same_roles(a, b) -> bool:
    """Every colour in a of the role of its counterpart in b (a == b)."""
    if isinstance(a, str):
        return getattr(a, "role", "") == getattr(b, "role", "")
    if isinstance(a, (tuple, list)):
        return all(_same_roles(x, y) for x, y in zip(a, b))
    if isinstance(a, dict):
        return all(_same_roles(v, b[k]) for k, v in a.items())
    return True


class _Look:
    """A look as cure's Retained compares it: equal only when it draws alike
    (same_look, roles included)."""
    __slots__ = ("look",)

    def __init__(self, look):
        self.look = look

    def __eq__(self, other):
        return isinstance(other, _Look) and same_look(self.look, other.look)

    def __ne__(self, other):
        return not self == other

    __hash__ = None


def _looks(now: dict) -> Looks:
    """{element: (rows, look)} as cure's Looks, each look compared by same_look."""
    return Looks.of({e: (rows, _Look(look)) for e, (rows, look) in now.items()})


class Retained:
    """A drawing kept from frame to frame of a run: its canvas, and for each
    element drawn on it (a box, a wire, the tokens …) the rows it takes and the
    look it was drawn with. repaint() redraws only the rows of the elements
    whose look or rows changed (cure's Memo `moved`). Looks compare by value
    and by role (same_look): a colour of another role repaints, though its hex
    is the same, so the drawing keeps every colour's role (the page re-colours
    by role)."""

    def __init__(self, canvas: Canvas, now: dict):
        """`now`: {element: (its rows, its look)} — every element of the drawing."""
        self.canvas = canvas.keep_rows()
        self.now = now
        self._looks = _looks(now)

    def repaint(self, now: dict, paint) -> Canvas:
        """The canvas as drawn with the looks `now` (as __init__'s): the rows of
        every element whose look or rows changed since the last paint (both its
        old rows and its new) come from paint(rows) — a drawing whose rows
        `rows` are right (of every element taking any of them, the rest may be
        left out); the others are kept."""
        looks = _looks(now)
        dirty = frozenset(y for y in moved(self._looks, looks) if 0 <= y < self.canvas.h)
        if dirty:
            self.canvas.splice(paint(dirty), dirty)
        self.now, self._looks = now, looks
        return self.canvas


# A payload drawn as code: glyphs with their kind's brackets and an off-white
# name, calls with coloured ( ), the rest by syntax role. The pieces are core's
# colouring split (sigil.core.lex.PAYLOAD_PIECE_RE), shared with
# sigil.present.highlight; what it reads decides no fact.
_PAYLOAD_TOKEN = PAYLOAD_PIECE_RE


def glyph_runs(tok: str, kind: str, bold: bool = False, bg=None) -> list:
    """A glyph as runs: lead (~ *) and brackets in the kind's colour, the name in
    the same colour, muted (ui.name_saturation). Brackets are the kind's own (`[[` `]]` for an
    alias, a dialect's `<<` `>>`), else one character each side."""
    lead = tok[:len(tok) - len(tok.lstrip(GLYPH_PREFIXES))]
    body = tok[len(lead):]
    colour = (kind_color(kind), bg, bold)
    spec = KINDS.get(kind, {})
    op, cl = spec.get("open") or "", spec.get("close") or ""
    if not (op and cl and len(body) > len(op) + len(cl) - 1
            and body.startswith(op) and body.endswith(cl)):
        op, cl = body[:1], body[-1:]
    if len(body) < len(op) + len(cl):
        return [(tok, colour)]
    return [(lead + op, colour), (body[len(op):len(body) - len(cl)],
                                  (muted(kind_color(kind)), bg, bold)),
            (cl, colour)]


def payload_runs(text: str) -> list:
    """A payload as styled runs, colour-coded like the code highlighter: a call's
    ( ) in syntax.call, its name in the complement (syntax.call_name)."""
    runs, last, parens, pending = [], 0, [], False
    for m in _PAYLOAD_TOKEN.finditer(text):
        if m.start() > last:
            runs.append((text[last:m.start()], PAYLOAD_STYLE))
        role, tok = m.lastgroup, m.group()
        if role == "glyph":
            runs += glyph_runs(tok, glyph_kind(tok))
        elif role == "call":
            runs.append((tok, SYNTAX["call_name"]))
            pending = True
        elif role == "hole":
            runs.append((tok, (HOLE_COLOR, None, False)))
        elif tok == "(":
            parens.append(pending)
            runs.append((tok, SYNTAX["call"] if pending else SYNTAX["punct"]))
            pending = False
        elif tok == ")":
            runs.append((tok, SYNTAX["call"] if parens and parens.pop() else SYNTAX["punct"]))
        else:
            runs.append((tok, SYNTAX[role]))
        last = m.end()
    if last < len(text):
        runs.append((text[last:], PAYLOAD_STYLE))
    return runs


# Modifiers (the m key): compact chips — `@timeout 30s ×3`, `^10k drop`, `!`, `?`.
# The access modifiers and `@owns` are not repeated: the a key and the block
# frames draw them.
HIDDEN_MODS = {"read", "write", "borrow", "owns"}
MOD_ARG_MAX = 18                                # a longer argument is cut with …
_MOD_TOKEN = re.compile(r"(?P<modifier>@[\w-]+)|(?P<cardinality>[×^]\S+)|(?P<word>[^\s@×^]+|[@×^])")


def mod_text(pair) -> str:
    """One modifier as chip text: ("timeout", "30s") → `@timeout 30s`, ("×", "3")
    → `×3`, ("^", "10k@drop") → `^10k drop`, ("!", None) → `!`, (".", "age") → `.age`."""
    name, arg = pair
    arg = " ".join(str(arg).split()) if arg is not None else None
    if arg and cell_width(arg) > MOD_ARG_MAX:
        arg = cut_cells(arg, MOD_ARG_MAX - 1) + "…"
    if name in ("×", "^", "."):
        return name + (arg or "").replace("@", " ")
    if name in ("!", "?"):
        return name
    return f"@{name} {arg}" if arg else f"@{name}"


def mods_text(mods) -> str:
    """A node's / edge's modifiers as one chip text ("" when none are shown)."""
    return " ".join(mod_text(p) for p in mods or () if p[0] not in HIDDEN_MODS)


def mod_runs(text: str) -> list:
    """Modifier chip text as runs: `@name` in syntax.modifier, `×N` / `^N` in
    syntax.cardinality, arguments in the payload colour."""
    runs, last = [], 0
    for m in _MOD_TOKEN.finditer(text):
        if m.start() > last:
            runs.append((text[last:m.start()], PAYLOAD_STYLE))
        role = m.lastgroup
        runs.append((m.group(), SYNTAX[role] if role in SYNTAX else PAYLOAD_STYLE))
        last = m.end()
    if last < len(text):
        runs.append((text[last:], PAYLOAD_STYLE))
    return runs


def _payload_is_mods(e) -> bool:
    """A payload that is only the edge's modifiers (a state transition keeps its
    `@timeout(1d)` / `×3` as payload text too): not repeated beside the mods."""
    if not e.mods or not e.payload:
        return False
    rest = MODIFIER_RE.sub(" ", e.payload)
    rest = re.sub(r"×\s*\w+|\bx(?:\d+|N)\b|\^\S+|(?<!\S)[!?](?!\S)", " ", rest)
    return not rest.strip()


def edge_mods(e) -> list:
    """An edge's modifiers as its chip lists them: the destination's cardinality
    written on the flow (Edge.card, `-> [App]×N`) as `×N` first, then Edge.mods
    (where a `×N` is a retry). A wire carries no card: just its mods."""
    card = getattr(e, "card", None)
    return ([("×", card)] if card else []) + list(e.mods or ())


BLOCK_PREVIEW = 24      # the most of a block-string's first line a chip shows


def block_preview(body: str) -> str:
    """A block-string as a chip shows it: its first line (to BLOCK_PREVIEW
    characters, cut at a word) in triple quotes, `…` when there is more (`\"\"\"You are a strict
    rubric…\"\"\"`)."""
    lines = block_lines(body)
    first = lines[0] if lines else ""
    more = len(lines) > 1 or cell_width(first) > BLOCK_PREVIEW
    if cell_width(first) > BLOCK_PREVIEW:       # cut at a word, else mid-word
        cut = cut_cells(first, BLOCK_PREVIEW + 1).rfind(" ")
        first = (first[:cut] if cut > 0 else cut_cells(first, BLOCK_PREVIEW)).rstrip()
    return '"""' + first + ("…" if more else "") + '"""'


def shown_payload(e):
    """An edge's payload as written, a block-string's masked STR shown by its
    preview (block_preview)."""
    payload, body = e.payload, block_string_of(e)
    if payload and body is not None and BLOCK_SENTINEL in payload:
        payload = payload.replace(BLOCK_SENTINEL, block_preview(body), 1)
    return payload


def chip_parts(e, payloads: bool, mods: bool):
    """(payload, modifiers) an edge's chip shows — each None when not shown."""
    payload = shown_payload(e) if payloads else None
    mtext = mods_text(edge_mods(e)) if mods else ""
    if payload and mtext and _payload_is_mods(e):
        payload = None
    return payload or None, mtext or None


def chip_text(payload, mods) -> str:
    """The chip as one line of text: `payload ┆ mods` (either part may be absent)."""
    return " ┆ ".join(p for p in (payload, mods) if p)


def wire_chip_text(w, payloads: bool, mods: bool) -> str:
    """The chip a scene wire carries: its payload (payloads) and modifiers (mods),
    `payload ┆ mods` — a call's payload as call_text shows it; an emit wire's
    legs' chips joined ` · `."""
    if w.role == "emit":
        return " · ".join(t for t in (wire_chip_text(leg, payloads, mods) for leg in w.legs) if t)
    payload, mtext = chip_parts(w, payloads, mods)
    if payload and w.call is not None:
        payload = scene.call_text(w.call)
    return chip_text(payload, mtext)


def chip_lists(scn, payloads: bool, mods: bool, unit=scene.ANY_UNIT) -> dict:
    """{key: [chip text, …]} for every flow and emit stroke that carries one:
    every call on the stroke its own chip, in written order — several payloads
    into one target kept apart, never merged. `unit` (a unit owner, None: the
    document): only the strokes drawn in that unit."""
    return scene.keyed_all(scn, lambda w: wire_chip_text(w, payloads, mods), unit)


STATES = ("plain", "active", "trail", "inactive", "failed")     # wire_style overlays


def colour_of(role: str):
    """A theme role ("edges-fail", "kinds-service") as the theme's Colour now."""
    section, _, key = role.partition("-")
    if section == "kinds":
        return kind_color(key)
    arrow = next((a for a, r in EDGE_ROLE.items() if r == key), None)
    return EDGE_COLOR[arrow] if arrow else EDGE_DEFAULT


def wire_style(w, state: str = "plain"):
    """The (fg, bg, bold) style a wire's stroke and head are drawn in. A
    simulation overlay ranks a run's wires bright > trail > faint: "active" (a
    token on it now) full colour and bold, "trail" (taken before) the colour
    faded to ui.sim_trail, "inactive" (never taken) the muted colour faded to
    ui.sim_faint; "failed" edges-fail and bold. Raises ValueError for an
    unknown state."""
    if state not in STATES:
        raise ValueError(f"state must be one of {', '.join(STATES)}, not {state!r}")
    if state == "failed":
        return (colour_of("edges-fail"), None, True)
    colour = colour_of(w.colour)
    if state == "inactive":
        return (faded(colour, SIM_FAINT, "faint"), None, False)
    if state == "trail":
        return (faded(colour, SIM_TRAIL, "trail"), None, False)
    return (colour, None, state == "active")


def label_runs(n, bold: bool = True, bg=None) -> list:
    """A node's label as runs: brackets in the kind's colour, the name off-white.
    A dialect's custom label or a pseudo-state stays one run in the kind colour."""
    spec = KINDS.get(n.kind, {})
    label = node_label(n)
    if is_stub(n):                              # a slice's boundary: muted, unbold
        return [(label, (muted(HOLE_COLOR if n.is_hole else kind_color(n.kind)), bg, False))]
    colour = (HOLE_COLOR if n.is_hole else kind_color(n.kind), bg, bold)
    if n.kind == DECISION:                      # ◇ {Request}.kind: the header as code
        return [("◇ ", (SYNTAX["keyword"][0], bg, True))] + payload_runs(visible(n.name))
    if n.kind == JOIN:
        return [(label, LABEL_STYLE)]
    if n.kind == CHIP or "label" in spec or n.attrs.get("pseudo") in PSEUDO_LABEL:
        return [(label, colour)]
    if not spec.get("open"):                    # a state: just its name
        return [(label, (muted(kind_color(n.kind)), bg, bold))]
    return glyph_runs(label, n.kind, bold, bg) if not n.is_hole else [(label, colour)]


def _put_runs(cv: Canvas, x, y, runs) -> int:
    """Draw styled runs from x; returns the x after them."""
    for text, style in runs:
        cv.put(x, y, text, style)
        x += cell_width(text)
    return x


def chip_runs(n) -> list:
    """A chip's content: a branch arm's label, or the payload (as code) and the
    edge's modifiers, `┆`-separated."""
    if n.attrs.get("arm"):
        return [(visible(n.name), (EDGE_COLOR["arm"], None, True))]
    payload, mods = n.attrs.get("payload"), n.attrs.get("mods")
    if payload is None and mods is None:
        return payload_runs(visible(n.name))
    runs = payload_runs(visible(payload)) if payload else []
    if payload and mods:
        runs.append((" ┆ ", (GREY["dim"], None, False)))
    return runs + (mod_runs(visible(mods)) if mods else [])


# ---------------------------------------------------------------------------
# Document → sections → styled rows: the model helpers both views draw from
# ---------------------------------------------------------------------------

CALLOUT_TEXT = 24                               # callout box text width, given room
# Comment text may scale to the window, between these. Below 16 columns a line
# holds two or three words and prose turns into a word ladder; past 40 a side
# note stops reading at a glance (half an 80-column terminal) and crowds the
# drawing. Boxes only grow past CALLOUT_TEXT to avoid cutting a comment off.
CALLOUT_MIN = 16
CALLOUT_MAX = 40
NOTE_WIDTH = 76                                 # notes list wrap width


class Rule(str):
    """A part title drawn as a section divider (`── L2 · Payments ─────`) rather
    than an expansion's `── [X] := { … } ──` heading."""


def section_name(sec) -> str:
    """`--- L2: Payments ---` → `L2 · Payments`; a topic header is its title."""
    return f"{sec.level} · {sec.title}" if sec.level else sec.title


# A self-edge that is no call (a state's self-transition) is marked SELF_LOOP
# beside its node; ↺ is a self-call's alone.
SELF_LOOP = "↶"

# A block's glyph before its title; a loop has none (↺ is a self-call's alone).
BLOCK_GLYPH = {"loop": "", "parallel": "∥", "branch": "◇", "scope": "□", "owns": "□"}
_BLOCK_WORD = {"loop": "loop", "parallel": "parallel", "branch": "branch on"}


def _block_lead(b) -> str:
    """A block title's keyword part: its glyph and word (`∥ parallel`, `loop`,
    `□`), each followed by a space."""
    glyph = BLOCK_GLYPH.get(b.kind, "□")
    word = _BLOCK_WORD.get(b.kind, "")
    return "".join(part + " " for part in (glyph, word) if part)


def block_title(b) -> str:
    """`loop @while |Q|.nonempty`, `∥ parallel @all`, `◇ branch on {Request}.kind`,
    `□ checkout`, `□ [Handler] @owns |Conn|`."""
    return f"{_block_lead(b)}{b.header}".rstrip()


def block_title_runs(b) -> list:
    """The title as runs: glyph and keyword as code keywords, the header as code."""
    text = block_title(b)
    lead = text[:len(_block_lead(b))]
    return [(lead, SYNTAX["keyword"])] + payload_runs(text[len(lead):])


# Notes are tagged #N either way; colour tells a block comment (own lines above
# a statement, ui.note_block) from an inline one (trailing it, ui.note_inline).


def note_label(num: int) -> str:
    """A note's label in the lists: `#N`, or `¶` for the document's own note
    (number 0, tagged on nothing, listed first)."""
    return f"#{num}" if num else "¶"


def node_notes(entries) -> list:
    """The notes drawn on the node itself: its block note, and inline notes from
    lines that drew no flow (a branch or a bare node line is about that node)."""
    return [e for e in entries if e[2] == "block" or not e[3]]


def edge_notes(idx: dict) -> dict:
    """(src, dst, kind) → [(number, text)]: inline notes about a flow's line."""
    out = {}
    for entries in idx.values():
        for num, text, kind, edges in entries:
            if kind == "inline":
                for key in edges:
                    out.setdefault(key, []).append((num, text))
    return out


def note_tag(entries) -> str:
    """Tags as text: `#1`, or `#1 #2`."""
    return " ".join(f"#{e[0]}" for e in entries)


def note_tag_runs(entries) -> list:
    """The tags as styled runs, each in its note kind's colour."""
    runs = []
    for e in entries:
        runs += [(" ", None), (f"#{e[0]}", NOTE_STYLE[e[2]])]
    return runs


def note_rows(idx: dict, width: int = NOTE_WIDTH):
    """The notes list: `#N text` (`¶ text` for the document's), wrapped under its
    tag, in its kind's colour."""
    rows = []
    for num, text, kind, _edges in sorted(e for entries in idx.values() for e in entries):
        tag = f"{note_label(num)} "
        wrapped = [w for part in text.split("\n")
                   for w in wrap_cells(part, max(width - len(tag), 20)) or [""]]
        for k, ln in enumerate(wrapped):
            rows.append([(tag if k == 0 else " " * len(tag), NOTE_STYLE[kind]),
                         (ln, NOTE_STYLE[kind] if kind == "inline" else NOTE_TEXT_STYLE)])
    return rows


class RuleRow(list):
    """A title row (`── name ───`) whose rule is stretched to the drawing's width
    once that is known (stretch_rules), so every title looks the same."""


TITLE_STEP = "  ›  "             # between an expansion's title and its parent's


def fit_title(name: str, room: int) -> str:
    """A part title cut to `room` columns (a str subclass, Rule, kept): a nested
    expansion's oldest ancestors first, as `…  ›  [Risk] := { … }`, then the
    end, `[VeryLong…`. Untouched when it fits."""
    if room < 1 or cell_width(name) <= room:
        return name
    steps, out = name.split(TITLE_STEP), name
    while len(steps) > 1 and cell_width(out) > room:
        steps = steps[1:]
        out = "…" + TITLE_STEP + TITLE_STEP.join(steps)
    if cell_width(out) > room:
        out = cut_cells(out, max(room - 1, 0)).rstrip(" …") + "…"
    return type(name)(out) if isinstance(name, Rule) else out


def section_rule(name: str, width: int = 0) -> list:
    """`── L2 · Payments ──`, the rule run out to `width` columns: the rails in
    ui.section, the name as code (a glyph in it keeps its colours). Every title —
    sections, expansions, state machines, lists — is one of these."""
    runs = [("── ", SECTION_STYLE)] + [(t, (st[0], st[1], True)) for t, st in payload_runs(name)]
    n = row_len(runs)
    return RuleRow(runs + [(" " + "─" * max(width - n - 1, 2), SECTION_STYLE)])


NARROW_ADVICE = "the tree view reads narrow panes best"
CIRCLED = 20                    # ① … ⑳; past them «21», as the circled 21+ are wide


def plug_label(n: int) -> str:
    """The n-th plug's number (from 1): ① … ⑳, then «21» … — the flow view's cut
    wires and the tree view's folded lanes."""
    return chr(0x2460 + n - 1) if n <= CIRCLED else f"«{n}»"


def wide_hint(view: str, what: str, over: int, width: int,
              advice: str | None = NARROW_ADVICE) -> list:
    """The rows that end a drawing still wider than `width` after its view's
    wrap ladder (it never switches view by itself): `VIEW: WHAT is OVER wide,
    WIDTH here;` and the advice, dim, rewrapped when a line is wider than width."""
    dim = (GREY["dim"], None, False)
    hint = [f"{view}: {what} is {over} wide, {width} here" + (";" if advice else "")]
    hint += [advice] if advice else []
    if any(cell_width(text) > width for text in hint):
        hint = wrap_cells(" ".join(hint), width)
    return [[(ln, dim)] for ln in hint]


def stretch_rules(rows, width: int):
    """Run every title rule out to `width` columns."""
    for row in rows:
        if isinstance(row, RuleRow) and row_len(row) < width:
            text, style = row[-1]
            row[-1] = (text + "─" * (width - row_len(row)), style)
    return rows


# ---------------------------------------------------------------------------
# Fitting — panels of relocated comments / payloads, placed in an empty corner
# of the drawing when one is big enough, else above (top-left) or below it,
# right-aligned (bottom-right). Only comment text rewraps; the drawing never
# changes shape.
# ---------------------------------------------------------------------------

def _letter(k: int) -> str:
    """The k-th marker letter: a … z, aa, ab, …"""
    s, k = "", k + 1
    while k:
        k, r = divmod(k - 1, 26)
        s = chr(97 + r) + s
    return s


def _chip_marker(letter: str) -> list:
    """`┆a┆`: a small payload chip standing in for a relocated payload."""
    dim = (GREY["dim"], None, False)
    return [("┆", dim), (letter, PAYLOAD_STYLE), ("┆", dim)]


def _callout_lines_cap(kind: str, tw: int) -> int:
    """How many lines a callout may take at text width tw: 3 for a block note (2
    inline) from CALLOUT_TEXT up; a narrowed box may take as many lines as it
    needs to hold what that box holds at CALLOUT_MAX, so narrowing never cuts a
    comment off sooner."""
    base = 3 if kind == "block" else 2
    return base if tw >= CALLOUT_TEXT else max(base, -(-base * CALLOUT_MAX // tw))


def _callout_lines(text: str, kind: str, tw: int) -> list:
    """A callout's text wrapped at tw, cut with … past its line limit."""
    lines = wrap_cells(text, tw) or [""]
    limit = _callout_lines_cap(kind, tw)
    if len(lines) > limit:
        lines = lines[:limit]
        lines[-1] = cut_cells(lines[-1], tw - 1) + "…"
    return lines


def _callout_need(blocks: dict) -> int:
    """The narrowest text width from CALLOUT_TEXT up to CALLOUT_MAX that shows
    every callout whole (CALLOUT_MAX if none does)."""
    need = CALLOUT_TEXT
    for entries in blocks.values():
        for _num, text, kind, _e in entries:
            while (need < CALLOUT_MAX
                   and len(wrap_cells(text, need)) > _callout_lines_cap(kind, need)):
                need += 1
    return need


def _callout_panel(entries, tw: int):
    """Block notes as a stack of framed boxes, each headed by its `#N` (the same
    tag sits on its entity's row); returns (rows, width)."""
    tag_w = max(len(f"#{num}") for num, _t, _k in entries) + 1
    rows = []
    for num, text, kind in entries:
        lines = _callout_lines(text, kind, tw)
        style, k = NOTE_STYLE[kind], len(lines)
        for j, ln in enumerate(lines):
            if k == 1:
                lside, rside = "│ ", " │"
            else:
                lside, rside = {0: ("╭ ", " ╮"), k - 1: ("╰ ", " ╯")}.get(j, ("│ ", " │"))
            tag = f"#{num}".ljust(tag_w) if j == 0 else " " * tag_w
            rows.append([(tag, style), (lside, style), (ljust_cells(ln, tw), style), (rside, style)])
    return rows, tag_w + tw + 4


def _panel_rows(items, tw: int, most: int | None = None):
    """A panel: each item is (marker runs, [(text, kind)]); kind "code" is a
    payload (drawn as code), else a note kind. Each text wraps at tw under its
    marker (a payload, being code, at no less than its own length up to
    CALLOUT_MAX — unless that would make the panel wider than `most`).
    Returns (rows, width)."""
    mark_w = max(row_len(m) for m, _ in items) + 1
    rows = []
    for marker, texts in items:
        first = True
        for text, kind in texts:
            wrap = max(tw, min(cell_width(text), CALLOUT_MAX)) if kind == "code" else tw
            if most is not None:
                wrap = max(min(wrap, most - mark_w), 1)
            for ln in wrap_cells(text, wrap) or [""]:
                lead = (marker + [(" " * (mark_w - row_len(marker)), None)] if first
                        else [(" " * mark_w, None)])
                body = (payload_runs(ln) if kind == "code"
                        else [(ln, NOTE_STYLE[kind] if kind == "inline" else NOTE_TEXT_STYLE)])
                rows.append(lead + body)
                first = False
    return rows, max(row_len(r) for r in rows)


def _occupancy(rows, width: int):
    """Prefix sums of the non-blank cells in rows (clipped to width): a rectangle's
    count of drawn cells in O(1)."""
    acc = [[0] * (width + 1)]
    for row in rows:
        text = _one_per_column("".join(t for t, _ in row))[:width].ljust(width)
        line, run = [0], 0
        for x, ch in enumerate(text):
            run += ch != " "
            line.append(acc[-1][x + 1] + run)
        acc.append(line)
    return acc


def _one_per_column(text: str) -> str:
    """text with one character a column: a wide character's second column
    repeats it, a combining mark is dropped (what is drawn where, by column)."""
    if text.isascii():
        return text
    return "".join(c[0] * char_cells(c) for c in clusters(text))


def _empty_spot(acc, ph: int, pw: int, width: int, corner: str):
    """Where a ph×pw panel fits with blank clearance all round, in the
    corner's quarter of the drawing ("tl": topmost, then leftmost; "br":
    bottommost, then rightmost); None when nowhere."""
    h = len(acc) - 1
    if ph > h or pw > width:
        return None

    def blank(y, x):                    # a row of clearance, two columns
        y0, y1 = max(y - 1, 0), min(y + ph + 1, h)
        x0, x1 = max(x - 2, 0), min(x + pw + 2, width)
        return acc[y1][x1] - acc[y0][x1] - acc[y1][x0] + acc[y0][x0] == 0

    if corner == "tl":
        ys, xs = range(0, (h - ph) // 2 + 1), range(0, (width - pw) // 2 + 1)
    else:
        ys = range(h - ph, (h - ph + 1) // 2 - 1, -1)
        xs = range(width - pw, (width - pw + 1) // 2 - 1, -1)
    for y in ys:
        for x in xs:
            if blank(y, x):
                return y, x
    return None


def _splice(row, x: int, runs, w: int):
    """row with runs (w columns) written over its columns from x."""
    left = clip(row, 0, x)
    right = clip(row, x + w, 1 << 30)
    pad = x - row_len(left)
    fill = w - row_len(runs)
    return (left + ([(" " * pad, None)] if pad else []) + runs
            + ([(" " * fill, None)] if right and fill > 0 else []) + right)


def _fit_panel(rows, make, width: int, corner: str, pref: int):
    """Place a panel (make(text width, most=None) → (rows, width)) in the drawing:
    in an empty region of its corner if one is big enough at some text width (pref
    first, then CALLOUT_MAX down to CALLOUT_MIN), else above the drawing (tl) or
    below it, right-aligned (br), at the widest text width within `width` (made
    with most=width when even CALLOUT_MIN is wider: code wraps too)."""
    acc = _occupancy(rows, width)
    tries = [pref] + [t for t in range(CALLOUT_MAX, CALLOUT_MIN - 1, -4) if t != pref]
    for tw in tries:
        panel, pw = make(tw)
        spot = _empty_spot(acc, len(panel), pw, width, corner)
        if spot:
            y, x = spot
            out = list(rows)
            for j, prow in enumerate(panel):
                out[y + j] = _splice(out[y + j], x, prow, pw)
            return out
    tw = pref
    panel, pw = make(tw)
    while pw > width and tw > CALLOUT_MIN:
        tw -= 1
        panel, pw = make(tw)
    if pw > width:
        panel, pw = make(tw, width)
    if corner == "tl":
        return panel + [[]] + list(rows)
    right = min(width, max([pw] + [row_len(r) for r in rows]))
    pad = max(right - pw, 0)
    return list(rows) + [[]] + [([(" " * pad, None)] if pad else []) + r for r in panel]


# ---------------------------------------------------------------------------
# Legends (the samples both views' legend rows share) and documents
# ---------------------------------------------------------------------------

ARROW_LEGEND = (("->", "call"), ("~>", "async"), ("=>", "produces"), ("!>", "error"),
                ("?>", "maybe"), ("*>", "broadcast"), ("<->", "both ways"))


def _stroke_sample(kind: str) -> str:
    return _stroke_char(_stroke(kind), L | R)


# ---------------------------------------------------------------------------
# Checks overlay — composition-check findings (sigil check) marked on a drawing.
# the app maps each finding's anchor onto the Scene a view draws (CheckMarks);
# both views then mark what it names alike: a marked box's border / a marked
# wire's stroke in its worst finding's colour, and each finding's number after
# the node's label (graph: beside a wire's head; tree: on its target's row).
# Colours are the theme's ui.error / ui.warn roles only; an acknowledged
# finding is drawn dimmed (the role's muted colour), never bold.
# ---------------------------------------------------------------------------

CHECK_GLYPH = {"error": "◆", "warn": "▲", "info": "△"}
ACKED_GLYPH = "✓"                                 # an acknowledged finding, dimmed
_CHECK_RANK = {"info": 0, "warn": 1, "error": 2}


class CheckMark(NamedTuple):
    """One finding as a drawing marks it: its number in the checks list, its
    severity ("error" | "warn" | "info") and whether it is acknowledged."""
    number: int
    severity: str
    acked: bool = False


class CheckMarks(NamedTuple):
    """The findings a drawing marks, named as its Scene names things:
    {node id: (CheckMark, …)} and {wire ident: (CheckMark, …)}, number order;
    `witnesses`: ((scenario name, tick, CheckMark), …) — where a behavioural
    finding shows in its witness run (the run view's ruler)."""
    nodes: dict
    wires: dict
    witnesses: tuple = ()

    def by_key(self) -> dict:
        """{wire key: (CheckMark, …)}: the wires' marks gathered by the stroke
        that draws them (a wire's ident is its key and an ordinal)."""
        out = {}
        for ident, marks in self.wires.items():
            out.setdefault(tuple(ident[:-1]), []).extend(marks)
        return {key: tuple(sorted(set(ms))) for key, ms in out.items()}


def check_mark_style(m: CheckMark) -> tuple:
    """A finding's style: ui.error for an error, ui.warn for a warning (bold)
    or an info (not bold); acknowledged, that colour muted."""
    colour = SEVERITY_COLOR["error" if m.severity == "error" else "warn"]
    if m.acked:
        return (muted(colour), None, False)
    return (colour, None, m.severity != "info")


def check_worst(marks) -> CheckMark:
    """The mark a stroke or border is drawn in: an open finding before an
    acknowledged one, then the most severe, then the first."""
    return max(marks, key=lambda m: (not m.acked, _CHECK_RANK.get(m.severity, 0), -m.number))


def check_glyph(m: CheckMark) -> str:
    """`◆3` / `▲3` / `△3`, or `✓3` for an acknowledged finding."""
    return (ACKED_GLYPH if m.acked else CHECK_GLYPH.get(m.severity, "△")) + str(m.number)


def check_runs(marks) -> list:
    """The runs after a label (or beside a head) for its findings: ` ▲1 ◆3`."""
    return [(" " + check_glyph(m), check_mark_style(m)) for m in marks]


def doc_title(text: str, dialect=None) -> str:
    """A document's title: the first comment line of its opening notes, a
    heading's extra `#`s dropped. Blank lines, `#!` mode lines, the `#%` kind line and `#&`
    declarations (lex.declaration_name, with the `{ … }` block one opens) are
    stepped over; a comment is read the dialect's way (statements.comment_of with
    its COMMENT_MARKERS). "" when another statement (or a bare `#`) comes first.
    Read in core (statements.title_of)."""
    return title_of(split_lines(text), lexicon(dialect).marker)


def doc_mode(text: str) -> str:
    """The document's mode line (`#!sketch`, `#!craft`, …): its first `#!` line
    before any statement; "" when it has none."""
    lines = split_lines(text)
    k = first_content(lines)
    return lines[k].split()[0] if k is not None and is_mode_line(lines[k]) else ""


def _call(fn, text, dialect):
    return fn(text, dialect=dialect) if dialect is not None else fn(text)


def run_lint(text, dialect=None, base=None):
    """The lint findings on a document; `base`: its folder, where `# see:` paths
    are read (None: not checked), as `sigil lint FILE` reads them."""
    try:
        return _lint_document(text, dialect=dialect, base=base).diagnostics
    except Exception as exc:   # a linter crash must not take the view down
        return [Diagnostic("error", 0, "lint-crash", f"{type(exc).__name__}: {exc}")]


# ---------------------------------------------------------------------------
# ANSI
# ---------------------------------------------------------------------------

def _sgr(style) -> str:
    fg, bg, bold = style
    codes = []
    if bold:
        codes.append("1")
    for base, colour in ((38, fg), (48, bg)):
        if colour:
            codes.append(f"{base};2;{int(colour[1:3], 16)};{int(colour[3:5], 16)};{int(colour[5:7], 16)}")
    return f"\x1b[{';'.join(codes)}m" if codes else ""


def ansi(row, colour: bool = True) -> str:
    """A row of runs as terminal text (with SGR colours when `colour`); a control
    character a run still holds escaped (lex.visible), so no text drawn or
    printed by a view reaches the terminal as a command."""
    if not colour:
        return "".join(visible(t, controls_only=True) for t, _ in row)
    out = []
    for t, st in row:
        t = visible(t, controls_only=True)
        if st:
            out.append(_sgr(st) + t + "\x1b[0m")
        else:
            out.append(t)
    return "".join(out)


def clip(row, start: int, width: int):
    """Slice a row of runs to the columns [start, start + width). A wide
    character cut in half by either edge leaves a blank column in its place."""
    out, x = [], 0
    for t, st in row:
        n = cell_width(t)
        if _one_per_cell(t, n):
            a, b = max(start - x, 0), min(start + width - x, n)
            if a < b:
                out.append((t[a:b], st))
        else:
            part = _clip_cells(t, start - x, start + width - x)
            if part:
                out.append((part, st))
        x += n
        if x >= start + width:
            break
    return out


def _clip_cells(t: str, lo: int, hi: int) -> str:
    """The columns [lo, hi) of text with wide characters (cure's cut): a wide
    cluster straddling lo or hi becomes a blank column, combining marks stay
    with their base."""
    start = max(lo, 0)
    if hi <= start:
        return ""
    kept = _cut(_Line.of(t), hi - start, start=start).plain
    want = max(min(hi, cell_width(t)) - start, 0)      # a straddler at hi: its cells inside
    return kept + " " * (want - cell_width(kept))


def row_len(row) -> int:
    """A row of runs' drawn width, in columns."""
    return sum(cell_width(t) for t, _ in row)
