# RFCs

Design records for changes to the notation and its tools. Each RFC states the problem,
the design, the questions the owner decided, and where the result lives in the spec.

| RFC | Title | Status | Spec |
|---|---|---|---|
| [0001](./0001-composition-tree.md) | Composition trees | Accepted 2026-09-30 | language.md "Composition trees" |
| [0002](./0002-state-owners-and-triggers.md) | State-machine owners and event triggers | Accepted 2026-09-30 | language.md "State machines (and lifecycle)" |
| [0003](./0003-composition-checks.md) | Composition checks ([rule catalog](./0003-composition-checks.catalog.md)) | Accepted 2026-10-03 | language.md "Checks", `check.py` |
| [0004](./0004-laws-and-conversions.md) | Laws and conversions | Accepted 2026-12-21 | language.md "Recognised invariants", "Sums", "Conversions", "Parallel execution", `rules/data.py` |
| [0005](./0005-state-guards.md) | State guards | Accepted 2026-12-22 | language.md "State machines (and lifecycle)" ("Only in certain states"), `rules/state.py` |
| [0006](./0006-addressed-events.md) | Addressed events | Accepted 2026-12-22 | language.md "State machines (and lifecycle)" ("One machine per record"), `rules/trace.py` |
| [0007](./0007-instance-stores.md) | Instance stores | Accepted 2026-12-22 | language.md "Composition trees" ("One per instance"), `rules/state.py` |
| [0008](./0008-staleness-bounds.md) | Staleness bounds | Accepted 2026-12-22 | language.md "Recognised invariants" ("How stale a copy may be"), `rules/inv.py` |
| [0009](./0009-language-version.md) | Language version | Accepted 2026-12-22 | language.md "Modes" ("Language version"), `core/language.py` |
