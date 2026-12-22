# Sigil

A notation for system designs (`language.md`) and its tools (`sigil/`, one command:
`bin/sigil`). Design records are in `rfcs/`, the tools reference in `docs/tools.md`.

## Test

```sh
python3 -m unittest discover -s tests
```

Run it before handing off a change. It takes about six minutes and needs no network.

## Release rules

One version covers the tools and the plugin: `sigil.__version__` in
`sigil/__init__.py`, equal to `version` in `plugin/meta.json` (a test keeps them
equal). Pushing the tag `vX.Y.Z` makes CI run `build.py --version`, which refuses a
tag that is not that version, and attach the archives to a GitHub release.

1. The language version is the first two numbers of the tool version: sigil
   `0.8.1` reads language `0.8`. Read it through `sigil.core.language`; add no
   second constant.
2. A change to the language is a change to `language.md`, the grammar, the
   recognised words, or how a document reads or is checked. Make it on a named
   branch `lang/NAME`, with its RFC in `rfcs/`. Merge that branch to `main` only as
   part of a language release, which bumps the second number.
3. A tooling change leaves every document reading the same: the viewer, keys,
   performance, messages, bug fixes. Make it on `main`. It releases as a patch, which
   bumps the third number.
4. A release that carries both bumps the second number.
5. When a language release changes how existing documents read, add its version to
   `REREAD` in `sigil/core/language.py`, and say in `CHANGELOG.md` what authors must
   re-check and re-export. Lint then warns on older documents (SGL007).
6. Do not bump the version, tag, or reinstall the plugin unless the owner asks.
7. Run the released install (`sigil` on `PATH`, from the plugin or the pi
   extension) for design work. Use the working tree's `bin/sigil` only to test the
   change you are making.
