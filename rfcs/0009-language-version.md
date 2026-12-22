# RFC 0009 — Language version

- **Status:** Accepted 2026-12-22 (implemented)
- **Date:** 2026-12-22
- **Spec:** language.md "Modes" ("Language version") · "Structure" (the mode-line
  row) · "Ready to export" · "Formal grammar" (`mode`, `version`)
- **Tools:** `core/language.py` (the version reader and `REREAD`),
  `lint/lines.py` (SGL001, SGL004 to SGL007), `cli.py` (the note line),
  `publish/exporter.py` (the gate, `as_spec`, the manifest's `language`);
  release rules in `AGENTS.md`

## Problem

A document did not say which version of the notation it was written for, and sigil
had no way to tell it. Every document was read by whatever sigil was installed.

- When a release changes how an existing document reads or is checked, a spec
  that was final yesterday can gain errors today, and nothing says why. 0.7.2 did
  this (its changelog: "a spec exported under 0.7.1 may gain errors: re-check
  before re-export"), and RFCs 0004 to 0008 each add checks.
- An export recorded the sigil that wrote it (`manifest.json`'s `"sigil"`), but
  not the language the spec was checked against, so a builder could not tell
  whether a re-export on a new sigil is the same design read the same way.
- A document written with newer notation, read by an older sigil, gave whatever
  that sigil made of the lines it did not know.

## Design

**The form.** The mode line may name the language version after the mode word:

```
#!spec 0.8
```

`#!craft 0.8` and `#!sketch 0.8` are the same form. The version is two numbers.

**The language version is the first two numbers of the tool version.** sigil
`0.8.1` reads language `0.8`. There is one constant, `sigil.__version__`, and one
reader of it below the command (`sigil.core.language`). The owner's rule: a change
to the language moves the second number; a change to the tools alone moves the
third. So two sigils with the same first two numbers read every document the same.

**No version.** A sketch or craft document may leave it out, and so may a document
with no mode line. It reads as it does today: as the installed language, following
its updates. `sigil lint` and `sigil check` say so in one line on stderr after the
summary. That line is no diagnostic: no rule, no exit code, nothing in `check
--json`.

**A spec is locked to a version.** A spec binds whoever builds it, so it says what
it was written against.

| Case | Lint | `sigil export` |
|---|---|---|
| `#!spec` with no version | SGL004, warn, with the line to write | refuses, with the line to write |
| a version that is not N.N | SGL005, error, every mode | refuses (lint's error) |
| a document newer than the tool | SGL006, warn; error in `#!spec` | refuses a spec (lint's error) |
| a document older than the tool | nothing | exports |
| older, and a release between changed how documents read | SGL007, warn | exports (that is the re-export) |

Promoting a document to spec writes the version. The export's promotion preview
(`--dry-run` on a sketch or craft) reads the document with the mode line a
promotion writes: `#!spec` and the version it names, else the installed one.

**The manifest records it.** `manifest.json` gains `"language"` after `"sigil"`: the
version the spec's mode line names. With the gate it is never newer than `"sigil"`.
No hash reads it and the delta ignores it, as with `"sigil"`.

**Releases that change readings.** `language.REREAD` is a small table,
`{version: what changed}`, of the language releases that changed how a document
written before them reads. A document older than such a release, read by a sigil at
or past it, gets SGL007: re-check it, re-export it, write the new version. A release
that only adds notation changes no existing reading and adds no entry. The table is
empty today.

**Trailing text.** SGL001 is as before for any other text on the mode line: a title,
a comment, words after the version. A second word that starts with a number, or
with `v` and a number (`0.8.1`, `1`, `v0.8`), was meant as a version and is SGL005.

### What is not done

- No range and no list of versions on the mode line, and no version per dialect
  (a dialect has its own `VERSION`, which the manifest already records).
- Lint does not read an older document by the older rules. There is one reader,
  the installed one; the version only lets it say when that matters.
- `sigil check` adds no diagnostic of its own for a newer or malformed version.
  Lint reports those, and the export gate runs lint.

## What reads it

| Reader | Reads |
|---|---|
| `core.language` | The mode line, once: the mode word, the version, a malformed version, trailing text (`read`). `installed()` is the language of `sigil.__version__`. |
| lint | SGL001 and SGL004 to SGL007, above. |
| `sigil lint`, `sigil check` | The note line for an unversioned sketch or craft document. |
| `sigil export` | The gate's `language:` line for a spec with no version; `as_spec` for the preview; the manifest's `language`. |
| `lex.mode_word`, `check.read_mode`, the viewer's bar | The mode word alone, as before: a version after it changes nothing they do. |
| highlighters | Unchanged. All five paint the whole `#!` line as the mode line, the version with it. |

The package's own `__init__` holds the version and imports nothing, so the layer
rule (tests/test_spine.py) now lets any layer read it, and a test keeps
`core.language` the only reader below the command.

## Measured

`sigil lint` and `sigil check` were run over every `.sigil` file of four
repositories before and after the change (329 files; outputs and exit codes
compared per file).

| Repository | Files | Sketch or craft, no version | Spec, no version |
|---|---|---|---|
| sigil | 295 | 194: the note line, in lint and in check | 101: version written, no difference |
| statesmon | 18 | 15: the note line | 3: SGL004 |
| pi-sidequest | 2 | 0 | 2: SGL004 |
| category-theory-evals | 14 | 14: the note line | 0 |

No file gained anything else, and `sigil check` changed for no spec. The five specs
outside this repository gain the one warning each; for two of them lint's exit code
moves from 0 to 1, and the other three already had a warning. None of them exports
until its version is written.

In this repository the version was written by one scripted edit on every `.sigil`
file whose mode line was exactly `#!spec` (100 files), on each `#!spec` block of
examples.md (14) and language.md (3), and by hand on the one fixture whose mode
line carries a trailing comment on purpose. The 194 sketch and craft fixtures and
examples stay unversioned. Six new fixtures under `tests/fixtures/language/` hold
the cases: a spec with no version, a newer spec, a newer craft, a malformed
version, an unversioned craft, a versioned sketch.

## Compatibility

- A sketch or craft document reads and exits as before; the one new line is on
  stderr.
- A `#!spec` with no version gains one warning, so `sigil lint` on a spec that was
  clean now exits 1 until the version is written, and `sigil export` refuses it.
- A sigil released before this RFC reads `#!spec 0.8` as trailing text (SGL001,
  an error). A team writes the version when every reader has the new sigil.
- A manifest written before the field has no `"language"`; it is read as before
  and a re-export adds the field. `"sigil_export"` stays 1.

## Open questions

Decided 2026-12-22 by the owner, as implemented:

1. **Language numbers, or the plugin's release number?** The language version is
   the first two numbers of the tool version, so one number is bumped and the two
   cannot drift.
2. **What does a document with no version get?** One plain line saying it follows
   updates. Only a spec, and the export, require the version.
3. **Where is the lock recorded?** On the mode line, and in the export's manifest
   as the language it was compiled against.
4. **How do language changes reach a release?** On a named `lang/NAME` branch with
   the RFC, merged to main only in a release that bumps the second number; tooling
   changes release as patches (`AGENTS.md`, "Release rules").

Left open:

5. **The first versioned release.** This RFC changes the language (the mode line's
   grammar), so by rule 4 its release bumps the second number. The repository's own
   spec fixtures and examples are written `#!spec 0.8`, the language of the sigil
   they were written under; they read the same under a later one.
6. **Should `sigil --version` print the language too** (`sigil 0.8.1, language
   0.8`)? Not done: nothing asked for it, and the language is the line's first two
   numbers.
