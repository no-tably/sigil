"""[Draw]: Theme, Canvas, Layout, Graph, Widgets, Paint, Memo, Views.

{Context} (`context.py`) is the data every widget paints from: theme, charset, caps,
surface level (from the app's base), focus, now.

The package's names resolve on first access (`__getattr__`), so importing one
subpackage (`cure.draw.theme`, say) imports only what that subpackage needs, never
paint, layout, widgets and context with it.
"""

import importlib

__all__ = ["Frame", "Tiled", "frame", "sizes", "Context"]

# Each public name and the submodule that holds it.
_HOME = {"Frame": "paint", "Tiled": "paint", "frame": "paint", "sizes": "paint",
         "Context": "context"}


def __getattr__(name: str):
    """Import a public name's submodule on first access and keep the value here; any
    other name is Python's own AttributeError (so `from cure.draw import widgets` still
    falls through to the submodule import)."""
    home = _HOME.get(name)
    if home is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(importlib.import_module(f".{home}", __name__), name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(__all__))
