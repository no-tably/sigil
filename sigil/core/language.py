"""
sigil.core.language — the language version a document is written for.

A mode line may name it after the mode word: `#!spec 0.8`. The language version
is the first two numbers of the tool's version (sigil.__version__ `0.8.1` reads
language `0.8`): a change to the language moves the second number, a change to
the tools alone the third. There is no second constant; `installed` reads it off
`sigil.__version__` each time.

    language_of(version)   "0.8" for "0.8.1"
    tool()                 the installed sigil's version
    installed()            the language this sigil reads
    read(lines)            the document's mode line: a ModeLine, or None
    written(lines)         the version its mode line writes ("": none it can read)
    as_spec_line(lines)    the mode line promotion writes: `#!spec N.N`
    newer(doc)             whether a document's version is past the installed one
    rereads(doc)           the releases after `doc`, up to the installed one,
                           that changed how existing documents read
    unversioned_note(lines)  the one plain line `sigil lint` and `sigil check` add
                           for a sketch or craft document with no version

Lint judges the mode line (lint.lines: SGL001, SGL004 to SGL007); the export gate
refuses a spec with no version and its manifest records the one written
(publish.exporter).
"""

import re
from typing import NamedTuple, Optional

import sigil
from sigil.core.lex import first_content, is_mode_line
from sigil.core.vocab import VALID_MODES

VERSION_RE = re.compile(r"\d+\.\d+")
# A second word that was meant as a version: it starts with a number, or with
# `v` and a number (`0.8.1`, `1`, `v0.8`). Any other word is trailing text.
_MEANT_RE = re.compile(r"[vV]?\d")

# The language releases that changed how a document written before them reads:
# {version: what changed, in a few words}. A document older than one of these,
# read by a sigil at or past it, gets lint's SGL007 (re-check and re-export).
# Add an entry in the release that makes such a change: one that only adds
# notation, or only judges something no document could write before, changes no
# existing reading and gets none. Empty today.
REREAD = {}


class ModeLine(NamedTuple):
    """A document's mode line as written. `version` is the second word when it
    is N.N; `malformed` the second word when it was meant as a version and is
    not one; `extra` every other word after the mode word (trailing text)."""
    index: int                     # 0-based line
    word: str                      # "#!spec", or a word no mode names
    version: str = ""
    malformed: str = ""
    extra: tuple = ()


def language_of(version: str) -> str:
    """The language version of a tool version: its first two numbers."""
    return ".".join(version.split(".")[:2])


def tool() -> str:
    """The installed sigil's own version (sigil.__version__)."""
    return sigil.__version__


def installed() -> str:
    """The language this sigil reads (language_of sigil.__version__)."""
    return language_of(tool())


def _key(version: str) -> tuple:
    return tuple(int(n) for n in version.split("."))


def read(lines) -> Optional[ModeLine]:
    """The mode line of a document (its first content line, lex.first_content,
    when that is a mode line), or None."""
    k = first_content(lines)
    if k is None or not is_mode_line(lines[k]):
        return None
    word, *rest = lines[k].split()
    if rest and VERSION_RE.fullmatch(rest[0]):
        return ModeLine(k, word, version=rest[0], extra=tuple(rest[1:]))
    if rest and _MEANT_RE.match(rest[0]):
        return ModeLine(k, word, malformed=rest[0], extra=tuple(rest[1:]))
    return ModeLine(k, word, extra=tuple(rest))


def written(lines) -> str:
    """The language version a document's mode line writes; "" when it writes
    none (or one that is not N.N, which lint's SGL005 reports)."""
    line = read(lines)
    return line.version if line else ""


def mode_of(line: Optional[ModeLine]) -> str:
    """The mode a document is read in, as a mode word: its mode line's when a
    mode names it, else `#!sketch`."""
    return line.word if line and line.word in VALID_MODES else "#!sketch"


def as_spec_line(lines) -> str:
    """The mode line a promotion to spec writes: `#!spec` and the version the
    document already names, else the installed one."""
    return f"#!spec {written(lines) or installed()}"


def newer(version: str) -> bool:
    """Whether a document's language version is past the installed one."""
    return _key(version) > _key(installed())


def rereads(version: str) -> list:
    """The REREAD releases after `version`, up to the installed language,
    oldest first: those that changed how a document written for it reads."""
    lo, hi = _key(version), _key(installed())
    return sorted((v for v in REREAD if lo < _key(v) <= hi), key=_key)


def unversioned_note(lines) -> Optional[str]:
    """The line `sigil lint` and `sigil check` print for a sketch or craft
    document (or one with no mode line) that names no language version; None
    for a spec (lint's SGL004 asks for it), a document that names one, or one
    whose version is malformed (SGL005)."""
    line = read(lines)
    mode = mode_of(line)
    if mode == "#!spec" or (line and (line.version or line.malformed)):
        return None
    now = installed()
    return (f"sigil: the document names no language version: it is read as language "
            f"{now}, the installed one, and will follow its updates "
            f"(`{mode} {now}` names it)")
