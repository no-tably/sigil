"""The live view's hotkeys, in one place: what each key is, where it works and
what it says. ViewState.key dispatches through `lookup`, the keys row
(app.keys_legend), the sim keys row, the slice picker's hint and `--help`'s
key list are made from HOTKEYS, and tests hold docs/tools.md and the skill to
it — so a key cannot do one thing and say another.

A Hotkey names its `action`: the ViewState method `_key_<action>` that applies
it. Its `views` are the views it works in (None: every view); outside them
the key does nothing and the keys row leaves it out."""

from __future__ import annotations

from dataclasses import dataclass

ALL_VIEWS = ("graph", "tree", "flow", "run")
DRAWN = ("graph", "tree", "flow")               # the design's views (not the run's)


@dataclass(frozen=True)
class Hotkey:
    action: str                      # ViewState._key_<action> applies it
    keys: tuple[str, ...]            # the key names that press it (app.key_names)
    label: str                       # how the keys row and --help write the keys
    word: str                        # the keys row's word (app.keys_legend may say more)
    help: str                        # --help's line
    mode: str = "view"               # view | sim (while sim mode is on) | picker (/ open)
    views: tuple[str, ...] | None = None    # the views it works in; None: all
    row: bool = True                 # listed in the keys row (else only in --help)

    def works_in(self, view: str) -> bool:
        return self.views is None or view in self.views


HOTKEYS: tuple[Hotkey, ...] = (
    # -- the view's keys, in the keys row's order --------------------------
    Hotkey("view", ("1", "2", "3", "4"), "1 2 3 4", "view",
           "the view: graph / tree / flow / run"),
    Hotkey("next_view", ("t",), "t", "next", "the next view (graph → tree → flow → run → …)"),
    Hotkey("sim", ("x",), "x", "sim",
           "sim mode: play the chosen scenario's run over the drawing (every view "
           "plays the same run; its keys below)"),
    Hotkey("checks", ("c",), "c", "checks",
           "checks: the composition checks overlay (sigil check) and the findings panel"),
    Hotkey("notes", ("n",), "n", "notes",
           "notes: off → #N markers + list → margin callouts; in the run view its "
           "own: run notes → the design's notes on each lane's node → off"),
    Hotkey("unroll", ("u",), "u", "unroll",
           "the run view: instances shown before folding, 3 → 8 → all", views=("run",)),
    Hotkey("triggers", ("e",), "e", "triggers", "triggers (event ⇢ the state it drives)",
           views=DRAWN),
    Hotkey("events", ("v",), "v", "events",
           "events: where they land / as nodes (each view keeps its own)", views=DRAWN),
    Hotkey("spacing", ("s",), "s", "spacing", "the tree view: spacing between units",
           views=("tree",)),
    Hotkey("boxes", ("b",), "b", "boxes",
           "graph: boxes auto → compact → full; tree: wires auto → bundle → quiet → "
           "off → all (the status bar says what is drawn)", views=("graph", "tree")),
    Hotkey("layout", ("o",), "o", "layout",
           "layout: wrap (fit the width, grow down; the default) ↔ pan (the natural "
           "drawing, pan across); re-homes unless you have panned"),
    Hotkey("depth", ("d",), "d", "depth", "depth: 0 → 1 → all"),
    Hotkey("payloads", ("p",), "p", "payloads", "payloads", views=DRAWN),
    Hotkey("mods", ("m",), "m", "mods", "modifiers", views=DRAWN),
    Hotkey("access", ("a",), "a", "access", "access", views=DRAWN),
    Hotkey("pick", ("/",), "/", "slice",
           "slice picker: type to filter, a digit or enter picks, 0 the whole design, "
           "esc closes"),
    Hotkey("step", ("{", "}"), "{ }", "step", "the previous / next slice, in document order"),
    Hotkey("whole", ("F", "f"), "F", "all",
           "the slice off / on: the whole design, then back to the last slice "
           "(f does the same; listed once a slice has been shown)"),
    Hotkey("lint", ("l",), "l", "lint", "lint panel (collapsed to a count by default)"),
    Hotkey("centre", ("z",), "z", "centre", "centre across, keeping the row"),
    Hotkey("home", ("g", "home"), "g", "home", "home: the entry, the top row"),
    Hotkey("reload", ("r",), "r", "reload", "reload the file"),
    Hotkey("quit", ("quit",), "q", "quit", "quit"),
    # -- listed in the hint row or --help only ----------------------------
    Hotkey("keys", ("?",), "?", "keys", "the full keys and the view's legend", row=False),
    Hotkey("pan", ("up", "k", "down", "j", "left", "h", "right", "L"), "arrows / h j k L",
           "pan", "pan (mouse: drag pans, the wheel scrolls; shift+wheel across)", row=False),
    Hotkey("page", ("pgup", "pgdn", " "), "pgup / pgdn / space", "page", "page up / down",
           row=False),
    # -- sim mode (x): these win while it is on -----------------------------
    Hotkey("play", (" ",), "space", "play/pause", "play / pause", mode="sim"),
    Hotkey("frame", (",", "."), ", .", "frame", "a frame back / on", mode="sim"),
    Hotkey("event", ("<", ">"), "< >", "event",
           "the previous / next event (a frame where something happens)", mode="sim"),
    Hotkey("scenario", ("[", "]"), "[ ]", "scenario",
           "previous / next scenario (named in the status bar)", mode="sim"),
    Hotkey("speed", ("-", "+", "="), "- +", "speed",
           "speed: ¼ ½ 1 2 4 … 32 frames a second, from 2 (= is + without shift)",
           mode="sim"),
    Hotkey("follow", ("w",), "w", "follow",
           "follow: pan to keep the run's tokens and active nodes in view", mode="sim"),
    # -- the slice picker (/), whose typing takes every other character ----
    Hotkey("pick_enter", ("enter",), "enter", "picks", "pick the first match", mode="picker"),
    Hotkey("pick_digit", ("1", "2", "3", "4", "5", "6", "7", "8", "9"), "1–9", "",
           "pick that one (nothing typed yet)", mode="picker"),
    Hotkey("pick_all", ("0",), "0", "all", "the whole design (nothing typed yet)",
           mode="picker"),
    Hotkey("pick_close", ("esc",), "esc", "closes", "close the picker", mode="picker"),
)


def of_mode(mode: str) -> tuple[Hotkey, ...]:
    """The hotkeys of one mode, in HOTKEYS order."""
    return tuple(hk for hk in HOTKEYS if hk.mode == mode)


def lookup(key: str, mode: str, view: str) -> Hotkey | None:
    """The hotkey `key` presses in `mode` and `view`, or None (no such key, or
    not one that works in this view)."""
    hk = next((h for h in of_mode(mode) if key in h.keys), None)
    return hk if hk is not None and hk.works_in(view) else None


def find(action: str) -> Hotkey:
    """The hotkey for `action` (a KeyError names an unknown one)."""
    for hk in HOTKEYS:
        if hk.action == action:
            return hk
    raise KeyError(action)


def picker_hint() -> str:
    """The picker's hint: `enter picks · 1–9 · 0 all · esc closes`."""
    return " · ".join(f"{hk.label} {hk.word}".strip() for hk in of_mode("picker"))


def help_lines(width: int = 80) -> list[str]:
    """--help's key list: every hotkey, a line each (wrapped under its text;
    `[graph · tree]`: the only views it works in), the view's, then sim
    mode's, then the picker's."""
    out = []
    for title, mode in (("", "view"), ("In sim mode (x):", "sim"),
                        ("In the slice picker (/):", "picker")):
        if title:
            out.append(f"  {title}")
        keys = of_mode(mode)
        pad = max(len(hk.label) for hk in keys) + 2
        for hk in keys:
            where = f" [{' · '.join(hk.views)}]" if hk.views is not None else ""
            out += _wrapped(f"    {hk.label:<{pad}}", hk.help + where, width)
    return out


def _wrapped(lead: str, text: str, width: int) -> list[str]:
    """`lead` + `text` wrapped to `width`, continuation lines under the text."""
    import textwrap
    return textwrap.wrap(text, width, initial_indent=lead,
                         subsequent_indent=" " * len(lead)) or [lead.rstrip()]
