# RFC 0008 — Staleness bounds

- **Status:** Draft, implemented on rfc-0004-laws-conversions (not yet decided by the owner; see
  "Open questions")
- **Date:** 2026-12-21
- **Spec:** language.md "Recognised invariants" (the `consistent` row and "How stale
  a copy may be"), "Checks" (the group table)
- **Tools:** `check.py` (the catalog name), `rules/inv.py` (`lag_text`, the
  `consistent` clause of SGC303, SGC308 `lag-bound-unmet`)
- **Tests:** `tests/test_check_lag.py`
- **Evidence:** trial runs 1A, 1B, 3A and 3B on the `eval` branch of the
  category-theory skill's repository
  (`~/workspace/category-theory-evals/evals/toy-2026-12-21`)

## Problem

1. **A design can say a copy is eventually consistent, not how stale it may be.**
   `@inv consistent(eventual)` on a read model, a totals table or a cache says a
   reader may see old data. "Totals lag by at most 5s" and "the summary reflects an
   event within N seconds" had no notation.
2. **The numbers that bound the lag are already written, and nothing compares
   them.** The write that fills the copy carries a `@timeout` and a retry count; the
   component that keeps it carries an `@sla`. A stated bound could be held against
   them.

## Evidence

Four of the eight first-round trial designs keep a copy that another component fills,
and all four asked for the bound in their notes ("Could not say in Sigil"):

| Run | The copy | Wanted | Wrote |
| --- | --- | --- | --- |
| 1A | `\|Totals\|`, folded from the visit log by `[Counter]` | "a bound on lag (for example within 5s)" | nothing |
| 1B | `\|Counts\|`, drained from the visit log | "totals lag by at most T" | nothing: "`@sla` bounds latency of a call, not freshness of data" |
| 3A | `\|OrderSummary\|`, kept by `[Projector]` | (risk left open: "no lag bound") | `consistent(eventual)`, and `[Projector] @sla(p99<5s)` |
| 3B | `\|Summary\|`, kept by `[Projector]` | "the summary reflects an event within N seconds" | `consistent(eventual)` |

What the designs write today, and what the check says of it: the two that wrote
`consistent(eventual)` are taken as stated (the head is recognised, nothing reads its
argument); the two that wrote nothing get no finding either, since no component
writes the source and then reads the copy (`stale-read` and `stale-derived-read` ask
only then). So the bound was missing from the notation, and no check asked for it.

1B names why `@sla` is not the answer: it is the latency of a call. 3A shows what an
author reaches for without the notation: an `@sla` on the component that keeps the
copy. The design below reads both.

## Design

**One more argument of a head the language has.** `consistent(…)` on a store takes
`lag<t` (or `lag<=t`, `lag≤t`), `t` a duration as `@timeout` writes one:

```
|Totals|  @inv consistent(eventual, lag<5s)   # at most five seconds behind the log
|Summary| @inv consistent(lag<2s)             # the same claim, the model left out
```

It reads "this store is at most `t` behind what it copies". No head, modifier or
arrow is added: `consistent` was recognised, its arguments were free, and the
comparison is written as `@sla(p99<5s)` and `depth <= N` write theirs. `lag` is the
authors' own word ("totals lag by at most T").

Why not the notation already there:

- **`@sla` on the path.** An `@sla` is a percentile of one call's latency. A lag is
  the age of data, summed over a queue wait and a write, and it holds on the store
  whoever fills it. The check does read a writer's `@sla` against the bound (below),
  so the two numbers are compared, but one does not state the other.
- **`retention(t)`.** It says when items expire, not how old a live one may be.
- **A second argument with no name** (`consistent(eventual, 5s)`). A bare duration
  does not say what it bounds.

**What reads it.**

- Every rule a `consistent(…)` claim answers still reads the head alone, so a
  bounded claim answers `stale-read` (SGC135) and `stale-derived-read` (SGC137) as
  `consistent(eventual)` does.
- **SGC308 `lag-bound-unmet`** (advisory, new). For a store that declares a bound,
  it reports a time above the bound that the design states on what fills the store:
  - *a write into the store* whose worst case is longer: its attempts × its
    `@timeout`, plus the waits between attempts, cut to its `@deadline` (the
    arithmetic `timeout-budget-inverted` uses). The finding is on the write.
  - *a writer's `@sla`* that declares a percentile above the bound (the lowest such
    percentile, as `timeout-below-sla` picks it). The finding is on the claim.

  ```
  [Projector] -> |Summary| : upsert({Row}) @timeout(500ms) ×2
  [Projector] @sla(p99<5s)
  |Summary| @inv consistent(eventual, lag<1s)
  ```
  gives "`[Projector]` may take 1.5s to write `|Summary|`, declared `lag<1s`" and
  "`[Projector]`, which writes `|Summary|`, declares p99 5s, above the store's
  `lag<1s`". Each is answered by a number that agrees (a larger bound, a shorter
  timeout, fewer retries, a `@deadline`, a corrected `@sla`) or acknowledged on its
  line (`# accepts: lag-bound-unmet — …`).
- **SGC303 `inv-contradicted`** gains one clause: a `lag` that is no positive
  duration (`lag<soon`, `lag<0s`). This is certain, as the bound clause of `depth`
  and `hops` is.

**What it does not judge**, so that it stays quiet where nothing is stated:

| Case | Why nothing is asked |
| --- | --- |
| a write with no `@timeout` and no `@deadline` | no time is stated to compare |
| a symbolic retry count (`×N`) | the worst case is unknown |
| a read of the store, and a reader's `@sla` | a slow read does not age the data |
| a `!>` route into the store | it carries a failure, it does not fill the copy |
| a bound on a component or a call | taken as stated (see open question 3) |
| the queue or event between the source and the writer | no notation states its delay |

**Why advisory, and its own rule.** It compares two numbers the document states, as
`timeout-below-sla` (SGC306, advisory) does, and it can be right to leave them: a
rebuild that writes the copy with a thirty-minute timeout is a write into the store,
and the author may mean the bound for the steady state. So it is no clause of
`inv-contradicted`, which is binding and must be certain.

**When it applies.** Tier advisory: hidden in `#!sketch`, asked (warn) in `#!craft`,
warn in `#!spec`. Group **global**, as `stale-derived-read` is: a copy kept by
another component lags inside one process too, so no `#%` kind turns it off.

## Measured

- **The corpus** (315 `.sigil` files: this worktree, statesmon, pi-sidequest and the
  trial designs): no file writes `lag`, SGC308 reports nothing, and the check and lint
  output of every file is the same before and after.
- **The trial designs with the bound added** (copies; the originals are untouched):

  | Run | Added | Result |
  | --- | --- | --- |
  | 1A | `\|Totals\| @inv consistent(eventual, lag<5s)` | no new finding (the write: 4 × 100ms) |
  | 1A | the same with `lag<200ms` | one: `[Counter]` may take 400ms to write `\|Totals\|` |
  | 1B | `\|Counts\| @inv consistent(eventual, lag<5s)` | no new finding (the write states no time) |
  | 3A | `lag<5s` added to its `consistent(eventual)` | no new finding (write 1.5s, `@sla` p99 5s) |
  | 3A | the same with `lag<1s` | two: the write (1.5s) and `[Projector]`'s p99 5s |
  | 3B | `lag<5s` added to its `consistent(eventual)` | no new finding (no time stated) |

## Compatibility

- `consistent(…)` took any argument before and nothing read it. `lag<t` is read only
  when an argument starts with `lag` and a comparison sign. The four files at hand
  that write `consistent(…)` (two trial designs, two fixtures) write `eventual` or
  `read-your-writes` and read as before.
- A document that already wrote `consistent(lag<…)` with another meaning could gain
  a finding. None at hand does.
- Rule id added: SGC308. No id is reused, no head is added (`INV_HEADS` is unchanged).

## Known misses

- **A backoff schedule is not counted.** `@after(exp-backoff, cap=1min)` is no
  single duration, so the waits of 1A's write count as zero and its worst case reads
  400ms, not two minutes. This is the reading `timeout-budget-inverted` has; changing
  it belongs to both rules.
- **The path before the writer is not summed.** A stream the writer drains, a poll
  interval and an event's delivery have no stated time. Only the last hop is held
  against the bound, so a silent check does not show the bound is met.

## Open questions

For the owner; the draft implements the first answer of each.

1. **The word.** `lag<t`, or `within t` (`consistent(within 5s)`), or `stale<t`?
   *Draft:* `lag`. It is the trial authors' word and it takes the comparison form
   `@sla` uses.
2. **Should an unbounded `consistent(eventual)` be asked for a bound?** Run 3B asked
   for it ("flag an unbounded consistency claim"), and both 3A and 3B list the
   missing bound as a risk left open. *Draft:* not implemented. It would add a hint
   to documents that do not use the new notation (four of the 315 files at hand: 3A,
   3B and two fixtures), and "any staleness is fine" is a fair design that could
   only acknowledge it. If wanted, it is a hint on a store that declares
   `consistent(eventual)`, has a drawn writer and states no `lag`.
3. **A bound on a reader.** `[Stats] @inv consistent(lag<5s)` (this reader accepts
   five seconds) is recognised and compared with nothing. Should it be held against
   the writes of every store the reader reads? *Draft:* no; no trial wrote it.
4. **The `@sla` clause.** A component that keeps a copy and also serves requests
   declares an `@sla` for all of its work, and the copy's write may be an early part
   of it. *Draft:* compared, since it is advisory and it is what 3A wrote in place of
   a bound. Drop the clause if it proves noisy on real designs.
5. **Counting a backoff's cap** as the wait between attempts (the first known miss).
   *Draft:* left as it is, since `timeout-budget-inverted` shares the arithmetic.
