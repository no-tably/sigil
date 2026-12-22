# RFC 0005 — State guards

- **Status:** Accepted 2026-12-22 (implemented)
- **Date:** 2026-12-21
- **Spec:** language.md "State machines (and lifecycle)" ("Only in certain
  states"; the per-transition modifiers line) · "Recognised invariants" (the note
  on a transition's condition) · the group table
- **Tools:** `lint/hardening.py` (SGL202), `core/tokens.py` (`state_conditions`), `rules/state.py`
  (`Facts.state_conditions`, SGC140, SGC149), `rules/inv.py` (SGC301 skips a
  transition's condition), `check.py` (the catalog names); for a guard on a call,
  `core/graph.py` (`guard_chains`, `guard_callers`), `model/scene.py`
  (`Wire.guards`), `model/sim` (`canonical`, the engine's step, `route_guard`)

## Problem

A design could not say, in a way a tool reads, that something happens only in
certain states. Four trial designs wanted it and wrote around it
(category-theory-evals `evals/toy-2026-12-21` and `-round2`, each `notes.md`
under "Could not say in Sigil"):

| Trial | Wanted | Wrote |
|---|---|---|
| 3A | "charge only when the order is Placed, cancel only when Placed or Paid" | nothing on the commands; eight self-loop triggers so the machine ignores wrong-state events |
| 10B | "DualWrite to NewReads only while quiet" | a comment on the transition, and `?> {Quiet}` on a store write the machine does not read |
| 2B | "`LocalChange` triggers a sync only while online" | the event always goes to `[SyncClient]`; `Offline` absorbs it with a self-loop |
| 4A | "retry's input is an import in state Failed" | nothing; `Completed` and `Running` absorb `ImportRetried` |

## What scouting found

The notation was already there. What was missing is that nothing connected it to
the machine, and one half of it was documented in a single clause.

1. **A guard on a flow exists.** `[Orders] ?> {Order}.state = Placed -> …` parses,
   lints clean and draws (language.md "Referencing states inline"). But the
   condition was read as no token at all: `?> {Order}.state = Plaecd` and
   `∈ {Paid, Shipped}` on a machine with neither state gave no finding from lint or
   check. Lint SGL194 judges the field (`.state`), never its value.
2. **A guard on a transition exists.** RFC 0003 settled it for
   `ambiguous-transition` (SGC143): two transitions from one state on one trigger
   are a choice when each carries a per-transition `@inv`
   (`Running -<done>-> Ok @inv {Job}.exit = 0`), and the simulator already lists
   that choice as a scenario. language.md said only "Per-transition modifiers:
   `×N`, `@inv`, `@timeout`, etc.", so no trial author found it. And each such
   condition was reported by `inv-unchecked` (SGC301) as "taken on trust … restate
   it with a recognised head", which tells the author to remove it.
3. **`?> cond` after a transition's target is dropped silently.**
   `DualWrite -<Advance>-> NewReads ?> {Quiet}` lints clean and nothing reads it.
   It is not used anywhere in the 315 documents at hand.

So the smallest gap is in the checks and the documentation, not the notation.

## Design

No glyph, arrow, modifier or `@inv` head is added.

- **A condition on a glyph's `.state` is read against the machine that glyph
  owns**, wherever it is written: a `?>` guard, a transition's `@inv`, any other
  `@inv`, a loop's condition. The forms read are `= S`, `== S`, `!= S`, `∈ {S, T}`
  and `∉ {S, T}`. A state's name is matched ignoring case, as a trigger's is.
- **`guard-state-unknown` (SGC149, advisory, global group).** A condition names a
  state the machine does not have. What it gates never runs (`=`, `∈`) or always
  does (`!=`, `∉`). Answered by naming a state the machine has, or by a transition
  into the named one.
- **`guarded-event-dropped` (SGC140, advisory, global group).** A flow guarded on
  `X.state` raises an event that drives X's machine
  (`[Orders] ?> {Order}.state ∈ {Placed, Paid} ~> <Paid>`), and the guard lets
  through a state where no transition takes that event. The guard and the machine
  are two statements of when the event may happen, and they disagree. Answered by a
  narrower guard, or by a transition from that state; a self-loop takes the event
  ("ignored on purpose") and so answers it too.
- **A condition written as a transition's `@inv` is its guard.** It says what the
  machine does, so `inv-unchecked` no longer lists it. With no other transition for
  the trigger from that state, the trigger does nothing there while the condition
  does not hold. A second transition with its own condition says what happens
  otherwise, and the two are the choice SGC143 and the simulator already read.

Both rules are structural (they read the document, no run), so they are in the
global group and no `#%` kind turns them off. Both are advisory: each finding is a
fact of the document, but a state kept outside the document or an event raised
where it is meant to be dropped is a fair design, so neither binds.

### What is not judged

- A glyph that owns no machine, or two; a field other than `.state`
  (`{Stage}.kind`, `{Order}.status`); a value that is no plain name.
- A guarded call that raises no event (`?> {Order}.state = Placed -> (Gateway) :
  charge(…)`): nothing ties the call to a trigger, so SGC140 does not judge it.
  SGC149 still reads its state names, and every other rule reads it as
  `[Orders]`'s call ("A guard on a call").
- An event carried in a payload under a guard (`: append(<OrderPaid>)`). A handler
  may pass on an event after the transition it caused, so the machine is then
  rightly in a state that no longer takes it. Only an event that is the guarded
  flow's target is judged.
- An event the machine does not name, or one aimed at another owner (narrowing).

## What reads it

| Reader | Reads |
|---|---|
| `sigil check` | SGC149 and SGC140, above. SGC143 as before: a condition on each duplicate answers it. SGC301 skips a transition's condition. |
| `sigil view --sim`, the trace rules | As before: two guarded transitions from one state on one trigger are a scenario choice (`Controller.DualWrite-<Advance>->DualWrite`). A `?>` guard is taken or not as the scenario says; the run does not decide it from the machine's state. A flow on from a guard's data subject is a step of the guard's caller, taken where the guard is ("A guard on a call", below). |
| the flow, state and trace rules | A flow on from a guard's data subject as its caller's, so a guarded call is judged as the same call with no guard. |
| lint | `SGL202` (error): a `?> cond` after a transition's target, which nothing reads (open question 3). Otherwise unchanged. |
| highlighters, views, export | Unchanged. The condition was already highlighted as a statement's. |

### A guard on a call

In `[Orders] ?> {Order}.state = Placed -> (Gateway) : charge(…)` the parser draws
`[Orders] ?> {Order}` and `{Order} -> (Gateway)`. The data glyph is the condition,
not a sender: the flow on from it, on the guard's line, is the guard's first
source's. There is one definition of that reading, `core.graph.guard_chains`
(`guard_callers` is its callers), and three readers take it:

- **the export model** (`model.systems.collect_flows`), as before;
- **the canonical scene** (`sim.canonical`, `scene.build_scene(guards=True)`), which
  the simulator and every check rule run on: the wire of `{Order} -> (Gateway)`
  has src `[Orders]` and names the `?>` wires that gate it (`Wire.guards`). It
  keeps the key and ident of the edge as written, so a trace or a finding still
  maps onto the edge a view draws. A scene a view draws is built without the
  option and is as written.
- **the run**: the call is a step of `[Orders]`'s body, after the guard's own step,
  and is taken only where the scenario takes every guard that gates it. The guard
  is still a scenario choice. `{Order}` has no work of that line, so landing on it
  (the guard taken, or an event narrowed to it) runs none.

A chain (`[A] ?> {X}.f ?> {Y}.g -> [B]`) gates the flow by each guard, and each
later guard by the ones before it. A `!>` under a guarded call's line guards the
call and not the `?>` wire (a condition is consulted; it is no call that fails).
Only a data subject is a condition: `[A] ?> [B] -> [C]` is two hops, in all three
readers.

## Evidence

Measured with `python3 -m sigil check FILE --mode spec --budget 1 --overlaps off`
and `sigil lint` on the 315 `.sigil` files of this repository, statesmon,
pi-sidequest and category-theory-evals, before and after.

- **SGC149 and SGC140 are silent on every one of them.** No document writes a
  condition on a state its machine lacks, or a guarded raise.
- **One file reads differently:** `tests/fixtures/checks/state-ambiguous-transition-invs.sigil`,
  the one document that uses a per-transition condition. It loses its two
  `inv-unchecked` infos (`@inv {Job}.exit = 0`, `@inv {Job}.exit != 0`). Every
  other file's lint and check output is the same.
- **On copies of the trial designs:**
  - 10B with `DualWrite -<Advance>-> NewReads @inv {Quiet}` and
    `DualWrite -<Advance>-> DualWrite @inv not {Quiet}`: no new finding, and the
    scenario list gains the choice between them.
  - 3A with `[Orders] ?> {Order}.state ∈ {Placed, Paid} ~> <OrderCancelled>` and
    `[Orders] ?> {Order}.state = Placed ~> <OrderPaid>`: no new finding. With
    `Payed` for `Paid`, SGC149 names it; with `!= Cancelled` on the `<OrderPaid>`
    raise and the `Paid -<OrderPaid>-> Paid` self-loop removed, SGC140 names
    `Paid`.
  - 2B with `<LocalChange> ?> {Connection}.state != Offline -> [SyncClient]`: no
    new finding.

## Compatibility

- No notation changes, so every document parses, draws, lints and exports as before.
- SGC149 and SGC140 are new advisory findings, and only where a document writes a
  `.state` condition on a glyph that owns a machine.
- A per-transition `@inv` with no recognised head is no longer listed by SGC301.
  A per-transition `@inv` with a recognised head (`idempotent(key)`) is checked as
  before.

## Open questions for the owner

Accepted 2026-12-22 as implemented. A question not marked resolved below is left
for a later change.

1. **Should a run decide a `?>` from the machine's state?** Today a guard is a
   scenario choice whatever it says. A run that took `?> {Order}.state = Placed`
   only while the order is in `Placed` would let a guard answer `event-ignored`
   and `ordering-unstated`, and make 3A's eight self-loops unnecessary. It changes
   how existing guarded documents run, so it is not done here.
2. **Resolved: a guard on a call added noise that was not about the guard.** In
   `[Orders] ?> {Order}.state = Placed -> (Gateway) : charge(…)` the simulator and
   the check rules read `{Order}` as a step of the path, where the export read the
   flow on from it as the caller's. On 3A that added a `saga-uncompensated` hint
   naming `{Order}` as what can fail, and, because `<expire> -> {Order}` also
   narrows that event to the order's machine, a `poison-message` error on the way
   to `<expire>`: landing on `{Order}` ran every flow written from it. Now all
   three take one reading ("A guard on a call", above). 3A with the guard on its
   `charge` has the findings of 3A without it (in spec mode; only the budget
   note's count of unrun overlap runs differs, the guard being one more choice),
   and the guard stays a scenario choice (question 1 is still open). Measured with `sigil check`,
   `sigil check --mode spec --budget 1 --overlaps off` and `sigil view --sim all`
   on the 327 `.sigil` files of this repository, statesmon, pi-sidequest and
   category-theory-evals, before and after: no check output changed, and six
   files' run lists did, each a document with a guard on a data glyph (5B of
   round 2 and five fixtures here). In each the runs are shorter and nothing
   else differs: taking one guard no longer runs the other lines written from
   its subject, and a flow into the subject no longer runs the guarded call.
   Left as it was: a guard whose subject is a component
   (`<LocalChange> ?> [Link].state != Offline -> [Sync]`) is two hops in every
   reader, the export included, so `[Link]` is still a step there.
3. **`?> cond` after a transition's target** (`S -<T>-> D ?> {Quiet}`) is what a
   trial author reached for first. It was dropped silently. Either lint should
   say so, or it should be a second spelling of the guard. This RFC keeps the one
   spelling RFC 0003 chose.
   **Resolved 2026-12-22: lint says so.** `SGL202` (error, `lint/hardening.py`)
   reports a `?>` in a transition's tail, says the condition is not read, and gives
   the same line with the condition as the transition's `@inv`
   (`DualWrite -<Advance>-> NewReads @inv {Quiet}`). It stays one spelling: the
   transition and its other modifiers are read as before, and the `?>` text is
   still read by nothing. A warning, not an error, because the transition itself
   is kept and no document at hand writes the form (0 of 327 `.sigil` files gain
   the diagnostic; their lint and check output is unchanged).
4. **One unguarded transition beside guarded ones as "otherwise".**
   `S -<T>-> A @inv c` with a bare `S -<T>-> S` is still `ambiguous-transition`:
   every duplicate needs a condition, so the second must be written `@inv not c`.
   Reading the bare one as the otherwise case would relax a binding rule.
5. **A `branch on {X}.state { … }` is not read.** Its arm labels could be held to
   the machine's states as `branch-not-exhaustive` holds a field's cases (10B
   wanted both routing branches to cover every stage; there the field is
   `{Stage}.kind` and the machine is `[Controller]`'s, so nothing ties them).
6. **Tier.** SGC149 is advisory. It could bind: within one document a condition on
   a state the machine never names cannot hold. It is advisory here because a
   machine may be partly kept outside the document.
