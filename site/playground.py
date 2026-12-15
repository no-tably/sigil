"""
playground.py — the page's playground: the repo's own sigil package (the views,
lint, the simulator and check) run in the browser by Pyodide. build_site.py copies
this file and the package verbatim into _site/py/; site.js writes them into one
directory of Pyodide's file system and calls the functions below, each taking
and returning JSON text. Nothing here re-implements the notation: it only asks
the package for a drawing and packs it (sigil.present.frames) the way frames.json
is packed. build_site.py puts the cure it draws with beside the lock, as
sigil/vendor/cure (taken from the shared store at the lock's commit), so the
package loads it as an archive's copy: only its pure packages, core and draw, ship
here; the terminal's parts stay out (build_site.NOT_IN_PLAYGROUND), so nothing here
may reach them.

    draw(request)    the document drawn in one view, its lint and its scenarios
    sim(request)     one frame of a scenario's run, drawn over the same view
    check(request)   the document's composition findings (the checker at k = 1, CHECK_RUNS runs)

A request: {"text", "view": "tree"|"graph"|"flow"|"run", "width": cols|null, "depth",
"payloads", "notes", "events"} (+ "scenario", "frame" for sim; "text" and
"mode" for check). Every drawing response carries "styles": the style table so far (ids are stable for the session, so
the page only adds the entries it has not seen).

Standard library only; runs under CPython too (tests/test_site.py drives it).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
# the sigil package: beside this file in the browser (_site/py/), one up in the repo
_TOOLS = _HERE if (_HERE / "sigil").is_dir() else _HERE.parent
if str(_TOOLS) not in sys.path:
    sys.path.insert(0, str(_TOOLS))

from sigil.analyse import check as checker  # noqa: E402  (after the path is set)
from sigil.core.parse import parse_document  # noqa: E402
from sigil.model import scene  # noqa: E402
from sigil.model import sim as simulator  # noqa: E402
from sigil.present import app, frames, kit  # noqa: E402
kit.use_dialect(None)
kit.use_theme(None)

MAX_DEPTH = 99
CHECK_K = 1                 # failure combinations per scenario: the RFC's playground k
CHECK_RUNS = 96             # runs per exploration: below `sigil check`'s default, since overlap
                            # runs fill whatever budget a large many-entry document is given
                            # (coverage.sigil craft: ~5.5s at the default, ~1.6s here, natively);
                            # the bundled examples find exactly what the default finds
STYLES = frames.Styles()
_player: dict = {}          # the run being shown: {"key": (text, scenario), "player",
                            # "graph", "memo": its frames' kit.FrameMemo}


def _opts(req: dict) -> dict:
    name = app.view_name(req.get("view") or app.DEFAULT_VIEW)
    tree = name == "tree"
    events = req.get("events") or app.DEFAULT_EVENTS[name]
    width = req.get("width")
    return {"view": name, "tree": tree, "depth": int(req.get("depth", MAX_DEPTH)),
            "payloads": bool(req.get("payloads", True)),
            "notes": req.get("notes") or ("callouts" if tree else "off" if name == "run"
                                          else "markers"),   # the run view: its run notes
            "triggers": True, "spaced": True,
            "width": int(width) if width else None,
            "access": bool(req.get("access", False)), "mods": bool(req.get("mods", False)),
            "events": events}


def _graph(text: str):
    return parse_document(frames.autoclose(text.split("\n")))


def _rows(g, o: dict, trace=None, tick: int = 0, memo=None, sides: dict | None = None) -> list:
    """The drawing packed; `memo` (kit.FrameMemo) as compose_view's: kept while
    one run steps, so a frame repaints only what changed (the same drawing);
    `sides`: where its side tables go (see _packed)."""
    rows, _w = app.compose_view(g, o["view"], depth=o["depth"], payloads=o["payloads"],
                                 notes=o["notes"], triggers=o["triggers"],
                                 spaced=o["spaced"], width=o["width"], access=o["access"],
                                 mods=o["mods"], events=o["events"], trace=trace, tick=tick, memo=memo)
    return _packed(rows, {} if sides is None else sides, "rows")


def _packed(rows, sides: dict, field: str) -> list:
    """rows packed as `sigil frames` packs them (frames.packed, cure's Wire);
    their side tables kept in `sides[field]` when a cluster needs one."""
    tables: list = []
    out = frames.packed(rows, STYLES, tables)
    tables = frames.side_tables(tables)
    if tables:
        sides[field] = tables
    return out


def _legend(o: dict, g, sim: bool, sides: dict | None = None) -> list:
    """The view's legend rows (the tree's key, the flow view's wires, the run's
    markers), wrapped."""
    rows = app.legend_rows(g, o["view"], depth=o["depth"], payloads=o["payloads"],
                           events=o["events"], sim=sim, triggers=o["triggers"],
                           access=o["access"], mods=o["mods"], arrows=False)
    width = min(app.LEGEND_WIDTH, o["width"] or app.LEGEND_WIDTH)
    return _packed([ln for r in rows for ln in app.wrap_legend(r, width)],
                   {} if sides is None else sides, "legend")


def _scenarios(g) -> list:
    try:
        sc = simulator.scenarios(simulator.canonical(g))
    except Exception as exc:              # a half-typed document must not break the page
        return [{"name": "happy", "label": f"(no run: {type(exc).__name__})", "group": ""}]
    return [{"name": s.name, "label": s.label or "", "group": "overlaps" if s.starts else ""}
            for s in sc]


def draw(request: str) -> str:
    """{"rows", "legend", "lint": [{severity, line, rule, message}], "nodes",
    "edges", "scenarios": [{name, label, group}], "styles"}, and "clusters":
    {"rows" / "legend": side tables} when a cluster needs one (rows are cure's
    Wire, as `sigil frames` sends them); group is "overlaps" for a
    scenario that starts an entry at a tick (Scenario.starts), else ""."""
    req = json.loads(request)
    text, o = req.get("text", ""), _opts(req)
    g = _graph(text)
    diags = kit.run_lint(text)
    sides: dict = {}
    out = {"rows": _rows(g, o, sides=sides), "legend": _legend(o, g, False, sides),
           "lint": [{"severity": d.severity, "line": d.line, "rule": d.rule,
                     "message": d.message} for d in diags],
           "nodes": len(g.nodes), "edges": len(g.edges),
           "scenarios": _scenarios(g), "styles": STYLES.table}
    if sides:
        out["clusters"] = sides
    return json.dumps(out, ensure_ascii=False)


def sim(request: str) -> str:
    """{"rows", "legend", "frame", "last", "tick", "ticks", "choice", "log": [lines so far, newest
    last], "say": the run in plain words at this frame (the latest beat,
    `tNNN …`; "" before any), "story": [the beats so far, newest last], "beats":
    [the frame of every beat, for stepping by event], "trail": the hops of the
    frame's episode so far as text (the viewer's path row, the hop now marked `▸`),
    "path": that row as the viewer draws it (packed rows, the hop now bold), "outcome" (on the final frame), "styles"}; an
    unknown scenario: {"error"}. The wording is the simulator's narration — the
    viewer's narration line, recent events and path row say the same."""
    req = json.loads(request)
    text, o = req.get("text", ""), _opts(req)
    name = req.get("scenario") or "happy"
    key = (text, name)
    if _player.get("key") != key:
        g = _graph(text)
        try:
            player = app.SimPlayer(g, name)
        except app.UnknownScenario as exc:
            return json.dumps({"error": str(exc)})
        _player.update(key=key, player=player, graph=g, memo=kit.FrameMemo())
    player, g = _player["player"], _player["graph"]
    player.at = max(0, min(int(req.get("frame", 0)), player.last))
    shown = player.shown(scene.SceneOptions(o["events"], o["triggers"], o["access"],
                                                 o["depth"]))
    log = [ln for f in player.trace.frames[:player.at + 1] for ln in f.log]
    sides: dict = {}
    out = {"rows": _rows(g, o, shown, player.at, _player["memo"], sides),
           "legend": _legend(o, g, True, sides),
           "frame": player.at, "last": player.last,
           "tick": player.trace.frames[player.at].tick, "ticks": player.trace.frames[-1].tick,
           "choice": player.choice(), "log": log[-40:],
           "say": player.narration(),
           "story": [app.beat_line(b) for b in player.told()][-40:],
           "beats": [b.frame for b in player.beats], "trail": player.path(),
           "path": _packed(app.path_rows(player.path_branches(),
                                         min(app.LEGEND_WIDTH, o["width"] or app.LEGEND_WIDTH),
                                         hold=True), sides, "path"),
           "outcome": player.trace.outcome if player.at == player.last else None,
           "styles": STYLES.table}
    if sides:
        out["clusters"] = sides
    return json.dumps(out, ensure_ascii=False)


def _finding(f) -> dict:
    """The fields the findings panel shows (`sigil check --json`'s record, trimmed)."""
    d = f.to_dict()
    return {key: d[key] for key in ("severity", "line", "rule", "name", "message", "tier",
                                    "why", "fix", "acknowledged")}


def check(request: str) -> str:
    """{"mode", "k", "findings": [{severity, line, rule, name, message, tier, why,
    fix}], "hidden": count, "acknowledged": [… + "acknowledged" (the reason)]};
    a document the checker cannot read: {"error"}. "mode" in the request overrides
    the document's mode line (null: the document's). Always k = CHECK_K and at
    most CHECK_RUNS runs per exploration (what that leaves unrun is SGC090's
    finding, as on the command line); the page also bounds the wall time itself."""
    req = json.loads(request)
    text = frames.autoclose(req.get("text", "").split("\n"))
    try:
        report = checker.check(text, mode=req.get("mode") or None, k=CHECK_K,
                               budget=CHECK_RUNS)
    except ValueError as exc:                # an unknown mode
        return json.dumps({"error": str(exc)})
    except Exception as exc:                 # a half-typed document must not break the page
        return json.dumps({"error": f"no check: {type(exc).__name__}"})
    out = {"mode": report.mode, "k": report.k,
           "findings": [_finding(f) for f in report.shown],
           "hidden": len(report.findings) - len(report.shown),
           "acknowledged": [_finding(f) for f in report.acknowledged]}
    return json.dumps(out, ensure_ascii=False)
