"""Viewer preferences: how the live view opens, kept between runs.

A setting has a default and a test of what it may hold. What a view opens with
is, per setting: the value the view call gave explicitly (a flag), else the
one saved last, else the default (`resolve`). The live view saves a setting
whenever a key changes it, so the next view opens as this one was left.

They are kept in the viewer settings file every sigil viewer shares
(`$XDG_CONFIG_HOME/sigil/viewer.json`, else `~/.config/sigil/viewer.json`;
docs/tools.md, the viewer plugin contract), beside the hosts' own keys
(`display`, `placement`), which a save keeps. `layout` is one file key for the
live view and the hosts alike.

Reading never fails a view: a missing or unreadable file, or a value its
setting refuses, reads as unset. Saving reports an OSError to its caller
(the live view goes on without saving)."""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping


@dataclass(frozen=True)
class Setting:
    name: str                        # the file's key
    default: Any
    valid: Callable[[Any], bool]     # what a saved value may be


def one_of(*values) -> Callable[[Any], bool]:
    """A test for a setting that holds one of `values` (a bool is not an int)."""
    return lambda v: any(v == x and type(v) is type(x) for x in values)


def is_bool(v) -> bool:
    return isinstance(v, bool)


def settings_path(env: Mapping[str, str]) -> Path:
    """The viewer settings file for an environment: $XDG_CONFIG_HOME (when
    absolute) or ~/.config, then sigil/viewer.json."""
    base = env.get("XDG_CONFIG_HOME") or ""
    root = Path(base) if os.path.isabs(base) else Path(env.get("HOME") or Path.home()) / ".config"
    return root / "sigil" / "viewer.json"


def read(path: Path, settings: tuple[Setting, ...]) -> dict:
    """The saved values in `path` its settings accept (anything else: unset)."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {s.name: data[s.name] for s in settings if s.name in data and s.valid(data[s.name])}


def resolve(settings: tuple[Setting, ...], explicit: Mapping[str, Any],
            saved: Mapping[str, Any]) -> dict:
    """Every setting's value: `explicit` (the view call's flags) over `saved`
    over the default."""
    out = {}
    for s in settings:
        out[s.name] = explicit[s.name] if s.name in explicit else saved.get(s.name, s.default)
    return out


def write(path: Path, changes: Mapping[str, Any]) -> None:
    """Save `changes` into `path`, keeping its other keys (a file that is not a
    JSON object is replaced). Written beside it and renamed over it, so a
    reader never sees half a file. Raises OSError."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    data.update(changes)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".viewer.", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.write("\n")
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
