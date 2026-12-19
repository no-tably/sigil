---
description: "Lint a Sigil file and explain each diagnostic"
argument-hint: "<file.sigil>"
---

Validate the Sigil document $1 with the sigil skill's linter.

1. Run: `python3 <sigil-skill-dir>/scripts/bin/sigil lint $1`
   Exit code 0 means clean, 1 warnings only, 2 errors.
2. For each `severity:line:rule: message` diagnostic, quote the offending line
   and suggest a concrete fix (consult the sigil skill's
   `references/language.md` when a rule is unclear).
3. Do not rewrite the file unless the user asks; if they do, re-run the linter
   afterwards to confirm it is clean.
4. If the document is a `#!spec` the user wants to build from,
   `python3 <sigil-skill-dir>/scripts/bin/sigil export $1 --out DIR` exports it as a build skeleton.
   It runs the linter and `sigil check --export` first, and prints what blocks the
   export (exit 2) until both are clean.

(`<sigil-skill-dir>` is the directory containing the sigil skill's SKILL.md.)
