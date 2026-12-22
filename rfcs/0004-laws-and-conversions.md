# RFC 0004 — Laws and conversions

- **Status:** Accepted 2026-12-21 (owner sign-off: every part, and the words). Implemented
  on the branch `rfc-0004-laws-conversions`; not yet released.
- **Date:** 2026-12-21
- **Spec:** language.md "Arrows" (`<=>`), "Recognised invariants" (ten heads and what
  reads them), "Data shapes" (a field's cases), "Sums", "Conversions", "Parallel
  execution" (`@gather`), "Checks" (the group table), the grammar
- **Tools:** `check.py` (`INV_HEADS`, the catalog names), `rules/inv.py` (the
  contradiction and dangling clauses, SGC307), `rules/data.py` (new: SGC181, SGC182),
  `rules/flow.py` (`pure`, `derived`, `convergent` as satisfiers), `rules/state.py` and
  `rules/trace.py` (store resolutions, order heads, SGC137, conversions are not "unreached"),
  `core/lex.py` and `core/parse.py` (`<=>`, `Edge.mutual`, field cases, sums),
  `core/statements.py`, `lint/hardening.py` (SGL200), `sim/engine.py` (`@gather`), the
  flow and graph views, Mermaid, the highlight grammars
- **Tests:** `tests/test_check_laws.py`, `tests/fixtures/lint/SGL200*.sigil`,
  `tests/fixtures/lint/SGL201*.sigil`
- **Evidence:** fourteen trial designs, on the `eval` branch of the category-theory
  skill's repository (`~/workspace/category-theory-evals/evals/`)

## Problem

A Sigil document says how a system is wired and how its failures are handled. It
could not say several things a reviewer asks about the *data and the operations
themselves*, and those are often the requirement the system exists to meet:

1. **That an operation has no effects.** A codec or a validator was drawn as a call
   like any other, so the checks asked how it is compensated.
2. **How concurrent writes combine.** "Counts arrive from several servers" and "every
   phone ends with the same list" are properties of a merge. The only heads
   (`ordered`, `serialised`, `cas`) described the case where order *does* matter.
3. **That one store is computed from another.** A cache, a read model, a totals table.
4. **How two shapes of the same thing relate.** Stored row and domain record, v1 and
   v2 of an API: what carries over, what is dropped, whether a round trip returns the
   original.
5. **That a set of cases is closed**, and that a branch covers it.
6. **Running independent checks and reporting every failure.** `parallel @all` stops
   at the first.

Each has a precise meaning (purity; a commutative monoid or semilattice; a functional
dependency; an isomorphism or a retraction; a coproduct; an applicative that
accumulates errors). None needs that vocabulary to be stated, and the notation does
not use it.

## Evidence

**Round 1.** Four small systems, each designed twice by separate agents (Claude
Sonnet 5.5): with the Sigil skill alone (A), and with Sigil plus a category-theory
reference skill (B). Each agent wrote `design.sigil` and listed what it wanted to
state and could not. The systems: a link shortener with a cache and visit counts from
several servers; an offline-first shared list; an event-sourced order service with a
read model and two API versions; a bulk CSV import.

**Round 2.** Six more systems, B arm only, chosen to reach the theory's units round 1
did not (pullback, pushout, equalizer, exponential, lens, comonad, unfold, free
structure and interpreter, operad, preorder): a plug-in notification service; a
reconciliation report and a catalogue merge; sensor monitoring with backfill; a
multi-tenant settings editor; a workflow engine; a dual-write migration.

Runs (of 14) in which the gap was reported:

| Gap | Round 1 (8) | Round 2 (6) | Answered by |
| --- | --- | --- | --- |
| an operation is effect-free | 6 | 4 | `@inv pure` |
| a store is computed from another | 7 | 3 | `@inv derived(…)` |
| writes combine in any order; replays are harmless | 6 | 3 | `@inv commutative`, `@inv convergent` |
| a closed set of cases, handled exhaustively | 6 | 4 | field cases, sums, SGC182 |
| two shapes of one thing; what is lost between them | 4 | 3 | `=>` and `<=>` between shapes, `lossless`, `drops` |
| no two items share a field | 3 | 1 | `@inv unique(field)` |
| a field only grows | 3 | 1 | `@inv monotonic(field)` |
| report every failure, not the first | 2 | 0 | `parallel @gather` |
| two components give the same answer on the same input | 2 | 4 | `@inv agrees([A], [B])` (section 5) |

The counts are my reading of each run's notes, so treat them as approximate.

What the trials do and do not show:

- Both arms of round 1 hit the same gaps. The A agents described them in plain words;
  the B agents named the law. The gaps are in the notation, not in the vocabulary.
- **Unchecked claims get deleted.** Run 2B wrote `@inv merge(commutative)`, saw it
  reported as "taken on trust" (SGC301), and removed it. The central requirement of
  that design was stated nowhere in its document.
- **Missing purity cost real noise.** Run 3A ended with eleven `saga-uncompensated`
  findings, nearly all asking how a decode is undone; run 3B wrote six
  acknowledgements saying "the conversion is pure".
- Round 2 wrote twenty free `@inv` claims. Eight are answered by this RFC, five are
  the "same answer" gap (section 5), and the rest are single cases (lens laws, an inverse (section 6), a role
  order (section 7), a refined type).
- The trials are small: one run per cell, one model, gaps self-reported. They show
  which gaps recur, not how often they bite in real designs. The units round 2 still
  never used are adjunction and the universal property; nothing was asked of Sigil
  for them.

## Design

### 1. Eight recognised invariants

| Invariant | States that | Written on |
| --- | --- | --- |
| `pure` | the same input gives the same output and nothing else happens | a component, or one call |
| `derived(\|S\|, …)` | everything in this store can be recomputed from the named stores | a store |
| `commutative` | writes to it give the same result in any order | a store |
| `convergent` | any order, any number of repeats: replicas that saw the same writes agree | a store; a machine's owner |
| `unique(field, …)` | no two items share this field (or this combination) | a store |
| `monotonic(field)` | the field only grows | a store, a record, a machine's owner |
| `lossless` | nothing is lost: converting back returns the original | a conversion |
| `drops(field, …)` | exactly these fields are forgotten | a conversion |

All are `@inv` words, not bare modifiers. A bare modifier changes how a design is
read or run (`@timeout`, `@fallback`, `@read`, `@all`); an `@inv` is a claim the
checker tests and other rules accept as an answer, and every law Sigil already had is
written that way.

What reads each:

| Head | Satisfies | Contradicted (SGC303) when |
| --- | --- | --- |
| `pure` | `saga-uncompensated` and `retry-without-idempotency` for calls to it: the call has no effect | the component's own work writes a store, makes a host `op` call that is no read, emits an event, sends with `~>`, or calls something that does |
| `derived(…)` | `saga-uncompensated` for a write to it: it can be rebuilt | it names no store; an actor writes it directly; a writer is reached by no data from a source |
| `commutative` | `shared-writable-store`, `race` (as `serialised` and `cas` do, with the opposite claim) | a flow overwrites the store with a carried value (`: ${x}`) |
| `convergent` | the same, and `retry-without-idempotency`, `duplicate-delivery`, `ordering-unstated` | as `commutative`, or arithmetic over the store's own state (a repeat counts twice) |
| `unique(…)` | — (recognised, so no longer "taken on trust") | it names no field |
| `monotonic(…)` | `ordering-unstated` | it names no field |
| `lossless` | `conversion-loss-unstated` | — (taken as stated: renamed fields make a comparison of names inconclusive) |
| `drops(…)` | `conversion-loss-unstated`, for the fields it names | it names a field the target still has |

`lossless` or `drops` on a line with no conversion, `drops` naming what is no field of
the source, and a `derived` source the design never draws are `inv-dangling` (SGC302).

**SGC137 `stale-derived-read`** (hint; added after the trials, see "The two hints
the draft left out"): a component writes a source of a `derived(…)` store and then,
in the same episode, reads that store, which another component keeps.
`@inv consistent(…)` on the store or the reader answers it.

**SGC307 `inv-key-unknown`** (hint): the key of `idempotent`, `dedup`, `ordered`,
`cas`, `unique` or `monotonic` is no field of the shaped data on its line and is one
edit away from one that is (two for a key of eight or more characters). It is a typo
hint on purpose; see "Changes from the draft".

### 2. Conversions between shapes

`{A} => {B}` between two data glyphs says an A can be turned into a B. It is a
statement about two shapes: it places no component, nothing has to reach it (it is no
longer reported by `unreached`), and who performs it is a call as before. A
conversion that can fail is written on that call, with its `!>`.

`{A} <=> {B}` is the one new arrow: the two shapes hold the same information. It is
read as the conversion `{A} => {B}` marked as holding both ways (`Edge.mutual`), so
every tool that knows `=>` knows it; the flow and graph views draw a head at both
ends and Mermaid writes `<==>`. Anywhere but between two data glyphs it is lint
**SGL200** (error).

| Written | Means |
| --- | --- |
| `{A} <=> {B}` | the same information; either can be the source of truth |
| `{A} => {B} @inv lossless` | A fits inside B; A is the source of truth |
| `{A} => {B} @inv drops(f, …)` | one way; these fields are gone |

**SGC181 `conversion-loss-unstated`** (advisory), judged only where both shapes are
written: the source has a field the target does not have by name, and the conversion
says neither `lossless` nor `drops(…)` naming it.

**The body a conversion may carry** (deferred in the first implementation, added in
the follow-up; see "The mapping body" below):

    {OrderV1} => {OrderV2} {
      name  => given_name, family_name
      total => amount
      _     => currency                # no source: a default is needed
    } @inv lossless

A line names fields of the source and the fields of the target they go to. A field
with the same name on both sides needs no line. With a body, a mapped field is not
lost (SGC181), `lossless` is contradicted (SGC303) by a source field that is neither
same-named, mapped nor dropped, and **SGC183 `conversion-unsourced-field`** (hint)
asks about a required field of the target that nothing fills.

### 3. Closed sets of cases

A field may list the names it takes, `status: hit / miss`. A one-line data definition
with `/` between data glyphs, `{Event} := {Placed} / {Paid}`, is a sum
(`Graph.sums`). Both are names only.

**SGC182 `branch-not-exhaustive`** (advisory): a `branch on {X}.f` whose field lists
its cases, or a `branch on {X}` whose subject is a sum, has no arm for a case and no
`_` arm.

### 4. `parallel @gather`

Every member runs to its end whatever the others do; the block fails once, after the
last, when any failed. `@all` still fails at the first and cancels the rest.

### 5. Components that agree (added after the trials' second round)

`@inv agrees([A], [B], …)`: the named components give the same answer for the same
input. It was the first of the round-2 candidates and the one gap of the table above
this RFC had left open.

**What the trials wrote, and whether its subjects can be named.** Five free claims and
two "one interface" notes:

| Run | Written | Subjects | As `agrees` |
| --- | --- | --- | --- |
| round2/5B | `commutes(Preview, Dispatcher)` | two components the design draws | `agrees([Preview], [Dispatcher])` |
| round2/10B | `commutes([Legacy], [Fresh])` | two components | `agrees([Legacy], [Fresh])` |
| round2/5B | "every channel plug-in fills one role" | three components under `[Channel]` | `agrees([EmailCh], [SmsCh], [PushCh])` |
| round2/9B | "both handlers implement one interface" | the two `\-_` children of `[Handler]` | `agrees([LiveHandler], [FakeHandler])` |
| 3B | `commutes(summary, rebuild)` | a store and an op; the components are `[Projector]` and `[Evolver]` | `agrees([Projector], [Evolver])`, though `\|Summary\| @inv derived(*\|EventLog\|)` says it better |
| round2/7B | `commutes(live, backfill)` | two *paths* through one component (`[Ingest]`) | not nameable; `convergent` on the store is the claim |
| 3B | `commutes(v1_ops, v2_ops)` | two sets of ops on one component | not nameable; the conversion `{OrderV1} => {OrderV2}` carries part of it |

So four of the seven are named exactly, one loosely, and two are about paths or ops,
which Sigil still cannot name. Those two stay free text (or, written with `agrees`,
are reported as naming no component).

**Arguments.** Components only, two or more, by glyph (`[A]`) or bare as a
`@write(…)` list names a principal. The line it is written on is not a subject: 10B
wrote it on the component that calls both.

- *Stores are not subjects.* "These two stores hold the same" already has a head:
  `derived(…)` when one is computed from the other, `convergent` for replicas. A second
  way to say it would give two claims with different checks.
- *The one-of siblings of a tree (`\-_`) are named like any component.* A bare
  `agrees` on the parent meaning "all my one-of children" was considered and left out:
  it would make the claim change silently when a sibling is added, and the two runs
  that had such a group (5B, 9B) had two and three children to name.
- *Actors, events and shapes are not subjects*: an actor is outside the design, and
  `{A} <=> {B}` is how two shapes are said to hold the same.

**What the check reads.**

| | When |
| --- | --- |
| `inv-dangling` (SGC302) | an argument is no component the design draws (with the nearest name offered), or is a store, shape, event or actor; fewer than two distinct components are named |
| `inv-contradicted` (SGC303) | an op both components are called with is written with unrelated data: both calls write data glyphs and none is shared, or both returns do; "related" is a conversion either way, a sum and its case, or a shape and one a field of it holds, chained |
| satisfies | nothing |

The contradiction is certain only in that narrow case, so that is all it claims. Ops
one component lacks are not compared (5B: `whatIf` on the preview, `run` on the
dispatcher: the claim stands unexamined), nor is a payload or return either side
leaves unwritten, nor two sets of shapes with one in common (9B: `bind({Run})` and
`bind({Run}, {Script})`). On 10B as written the claim is contradicted: `read` returns
`{OldAccount}` from `[Legacy]` and `{NewAccount}` from `[Fresh]` and the document relates
the two only in a free `roundtrip(…)` claim. Written as this RFC's conversion
(`{NewAccount} => {OldAccount} @inv lossless`) the contradiction goes: the two agree
up to a declared conversion.

It satisfies no existing rule: none asks a question it answers (that two
implementations agree says nothing about retries, order or compensation).
Its use is the other one a recognised head has: it is no longer listed as "taken on
trust", its names are checked, and it marks the pair that needs a property test.

The draft's "list the pair as needing a property test" is not a finding: a finding
that every correct use of a head raises would be noise. The export of test
obligations is where that belongs.

### 6. An undo (added after the trials' second round)

`@inv inverse(a, b)`: b undoes a. The second round-2 candidate.

**What the trials wrote, and what the two names are.**

| Run | Written | What a and b name | As `inverse` |
| --- | --- | --- | --- |
| round2/8B | `@inv inverse(makePatch, undo)` on `[Undoer]` | two op names: `makePatch` is called on `[Patcher]`, `undo` on `[Api]` and `[Undoer]` | as written |
| round2/10B | "every stage has a retreat" (eight transition lines and a comment) | two events one machine moves on, `<Advance>` and `<Retreat>` | `inverse(<Advance>, <Retreat>)` |

No other `.sigil` file at hand uses the word after `@inv`. So the names are op verbs
and a machine's triggers. Neither run named a component, a store or a shape, and each
of those has its own way to say it: `{A} <=> {B}` for two shapes that convert both
ways, `!>` for the route that compensates.

**Arguments.** Exactly two, what is done and then what undoes it. An op is named bare,
as a call writes it (`undo`, or `undo()`). An event is named by its glyph
(`<Retreat>`) or bare; a trigger that only a `state` block names counts. A bare name
that is both is the op. The same name twice is allowed (a toggle undoes itself). The
line it is written on is not a subject: 8B wrote it on the component that performs
the undo.

**What the check reads.**

| | When |
| --- | --- |
| `inv-dangling` (SGC302) | an argument is no op a call is written with and no event (the nearest name is offered), or is a component, store, shape or actor; the arguments are not two |
| `inv-contradicted` (SGC303) | both are events, one machine names both, and it has a move `S -<a>-> T` between two named states where no `<b>` transition out of T returns to S or ends the machine: `<b>` leads elsewhere, or T drops it |
| satisfies | nothing |

*Two ops are taken as stated.* What an op undoes is its effect, and no call writes
that. Comparing shapes was tried on 8B and is wrong there: `makePatch` takes
`{EditRequest}` and returns `{Patch}`, `undo` takes `{UndoRequest}` and returns
`{Undone}`, and the design is right (the undo reads the patch from the log and submits
the opposite edit). A rule that asked for `undo` to take what `makePatch` returns
would have been a false error on the one real use. For ops the head is a checked name
and a marked pair for a property test, as `agrees` is.

*Two events are judged against the machine.* That is 10B's law, and its note asks for
exactly this check. On 10B the claim stands both ways round (`inverse(<Advance>,
<Retreat>)` and `inverse(<Retreat>, <Advance>)`); with the `Retired -<Retreat>->
NewReads` line removed it is contradicted at `Retired`. What is not judged, because
the machine does not say what there is to return to: a move out of `+` or `_`, a move
into `$`, and a self-loop (an event "ignored on purpose"). An undo that ends the
machine (`T -<b>-> $`) is accepted: for a record's lifecycle, undone and gone can be
the same thing (8B's `Committed -<EditUndone>-> $`). Where several `<b>` transitions
leave T, one that returns is enough. A machine that never names `<b>` is not judged,
and neither is a pair of one op and one event.

*It answers no existing rule.* `saga-uncompensated` asks what undoes an earlier step
when a later one fails, and is answered by a route that does it (`!>`), `@fallback`
or `atomic`. A declared inverse says an undo exists; it does not say anything calls it
on that failure, so it is not an answer. In 8B the undo is a user's request, never a
compensation. `fragile-compensation` asks whether a compensating call is retried, which
the claim does not touch.

### 7. An order on roles (added after the trials' second round)

`@inv ranks(a < b < c)`: whoever may do a thing, everyone ranked above may do it
too. Lowest first, as `lock-order(|A| < |B|)` is written.

**What the trials wrote.** One run, not two as the candidate list below first said
(the other note that mentions a role, 1A's, asks for an owner-only check, which is
`@requires`):

| Run | Written | What the names are | As `ranks` |
| --- | --- | --- | --- |
| round2/8B | `@inv monotone(role: viewer <= editor <= admin)` on `[Policy]`; `layers(…)` tried first and reported dangling, since its names are `@loc` tiers | three values of the field `role` of `{Principal}`; the design draws one actor, `(Member)` | `role: viewer / editor / admin` in the shape, and `ranks(viewer < editor < admin)` |

No other `.sigil` file at hand writes `ranks` after `@inv`.

**The word.** One plain word that reads as its sentence (`ranks(Viewer < Editor)`).
`layers` is taken and means something else (the direction of calls between tiers);
`monotone` names the law and not the order, and is one letter from `monotonic`.
`role-order`, after `lock-order`, was the other candidate; the owner kept `ranks`
(2026-12-22).

**Arguments.** Chains of names with `<` between them, lowest first; several chains,
comma-separated, for an order that is not a line. `<=` and `≤` read as `<` (8B wrote
`<=`). A name is one of two things the language already has:

- *a principal of the permission graph*: a component or an actor, bare as a
  `@write(…)` list names it (a generic role by its base name) or by its glyph;
- *a case a field lists* (`role: viewer / editor / admin`): roles that are data, which
  is what 8B has.

A bare name that is both is the principal. `>` is not read: `layers` writes highest
first because calls go down; an order of rights is written as orders usually are.

**What the check reads.**

| | When |
| --- | --- |
| `inv-dangling` (SGC302) | a name is no component or actor the design draws and no case a field lists (the nearest name is offered), or is a store, shape or event; no chain has two names |
| `inv-contradicted` (SGC303) | a name is ranked above itself; a store's `@read(…)` or `@write(…)` list names a ranked principal, and one ranked above it has that access by no means the design writes |
| satisfies | nothing |

"By no means" is what keeps the contradiction certain. The higher principal has the
access when it is in the list, borrows the store (unless the borrow is narrowed to
the other mode), owns it, or draws a flow to it in that mode (one of unknown mode
counts). Reading and writing are judged apart: `@read(Viewer, Editor, Admin)
@write(Admin)` holds. One finding per store and mode names every principal missing.
The fix it offers is the name added to the list; the order grants nothing by itself,
so the lists stay the one record of who may do what.

*Cases are ordered and not judged.* No list names a case, so there is no rights table
to hold the order to. 8B's notes ask for that table by path ("editors only under
`features`"); it is a guard on a call by the caller's data, which is outside this RFC
(see "Recurring and outside"). For cases the head is a checked name, a checked order
(no name above itself) and a claim that is no longer "taken on trust".

On 8B rewritten as in the table the claim stands and its SGC301 line goes; with
`editer` for `editor` it is `inv-dangling` with `editor` offered.

## When the rules apply

Severity follows the mode and the rule's tier, as for every check (language.md
"Checks"); nothing new switches a rule on or off.

| Rule | Tier | `#!sketch` | `#!craft` | `#!spec` | Off for (`#%` kind) |
| --- | --- | --- | --- | --- | --- |
| SGC181 `conversion-loss-unstated` | advisory | hidden | asked (warn) | warn | — (global) |
| SGC182 `branch-not-exhaustive` | advisory | hidden | asked (warn) | warn | — (global) |
| SGC183 `conversion-unsourced-field` | hint | not emitted | asked (info) | info | — (global) |
| SGC137 `stale-derived-read` | hint | not emitted | asked (info) | info | — (global) |
| SGC307 `inv-key-unknown` | hint | not emitted | asked (info) | info | — (global) |
| the new SGC303 clauses | binding | hidden | asked (warn) | **error** | — (global) |
| the new SGC302 clauses | advisory | hidden | asked (warn) | warn | — (global) |
| SGL200, SGL201 (lint) | — | error | error | error | — |

All five new rules are in the **global** group: what a shape holds, what a
conversion keeps and which cases a branch covers do not depend on whether the system
is a service or a library, networked or in-process, concurrent or deterministic.
`stale-derived-read` is global where `stale-read` (SGC135) is in the network group:
a read model kept by another component lags inside one process too.

The new heads are *answers* to rules that do have groups, so a kind switches them off
with the question they answer:

| Head | Answers | Group | So it is moot in |
| --- | --- | --- | --- |
| `commutative`, `convergent` | `shared-writable-store`, `race`, `ordering-unstated` | concurrency | `#% deterministic` |
| `convergent`, `pure` | `retry-without-idempotency`, `duplicate-delivery` | network | `#% in-process` |
| `pure`, `derived` | `saga-uncompensated` | global | — |
| `agrees`, `inverse`, `ranks` | nothing | — | — (their dangling and contradiction clauses are SGC302 and SGC303, global) |

A head written in a document whose kind turns its question off is still read: it is
recognised, and its contradiction is still an error in a spec. A wrong claim misleads
a reader whatever the kind.

Each finding is resolved as any other: declare what is true, or acknowledge
(`# accepts: branch-not-exhaustive — …`).

## Changes from the draft

Made while implementing, each after checking it against real documents:

- **`monotone` became `monotonic`** (owner's choice of words).
- **`inv-key-unknown` fires only on a near miss.** As first written it flagged a key
  that was no field of the data on its line. Over the 310 `.sigil` files at hand it
  gave 17 findings and no typo: most keys name a field of data the line does not show
  (the catalog's earlier key check was dropped for the same reason). With the near-miss
  test it gives none on that corpus and still catches `opp_id` for `op_id`.
- **`cases-unhandled` is not implemented.** It paired a sum's shapes with a machine's
  triggers by name. In the trial's own case (run 3B) the shapes are `{OrderPlaced}` and
  the triggers `<Placed>`: the names do not match, so the rule would have been silent
  or wrong.
- **A conversion takes no `!>`.** The draft let a failing conversion carry its route.
  The simulator holds that a flow into a value cannot fail, and the call that performs
  the conversion already carries the route, so the conversion line stays a pure
  declaration.
- **`lossless` is never contradicted by comparing names**, since a renamed or split
  field would make it a false error.
- **The field-mapping body was not in the first implementation**
  (`{A} => {B} { name => given, family }`), and with it `conversion-unsourced-field`:
  it needed a new block form in the statement reader. It was added in the follow-up;
  see "The mapping body". Without a body `lossless` still covers renames, and the
  rules compare same-named fields.
- **`lossless` is contradicted by names only where the conversion carries a body.**
  The body is where renames and splits are written, so a source field it leaves out
  is certain to go nowhere.
- **A call does not inherit `pure` from a declared conversion.** `pure` is written on
  the component or the call.
- **`convergent`'s "one merge op" hint and `derived`'s staleness hint** were left
  out: neither had a case in the corpus to calibrate against. They were calibrated
  afterwards on the trial designs restated with the new heads; see "The two hints the
  draft left out". The staleness hint is SGC137; the merge hint is dropped.
- **`commutative` with `ordered` or `cas` is not a contradiction.** It is redundant,
  not wrong, and a binding rule must be certain.
- The tree view still draws `<=>` with one head.

## The two hints the draft left out

No `.sigil` file at hand writes `convergent` or `derived` yet, so each hint was
tried on copies of the trial designs with their free claims restated: `convergent`
on the replicated stores of 2A, 2B and 7B and on the tallies of 1A and 1B;
`derived(…)` on the caches and tallies of 1A and 1B, the read models of 3A and 3B,
and the averages of 7B.

**"A `convergent` store written through two op names": dropped.** On the restated
trials it says nothing: each convergent store has one writing op (`merge`, `put`,
`add`, `bump`). Asked instead of every store in the 312 files, "is it written
through two op names?", 25 stores answer yes, and the ones an author would most
plausibly declare convergent are among them: the keyed, append-only records of the
real designs, written through one op per kind of record (one has eight:
`recordPercept`, `recordIdle`, `recordOutcome`, …), and a store with a `create`
and a `record`. A set with `add` and `remove` and a counter with `inc` and `dec`
are convergent with two ops by construction. An op name does not say whether two
ops share a merge, the hint would fire on every one of these, and no declaration
answers it: the only way to quiet it is to rename the ops, which is a check
forbidding a shape. What it was after is already claimed where it is certain: an
overwrite with a carried value, or arithmetic over the store's own state,
contradicts `convergent` (SGC303).

**"A read of a derived store after a write to its source": SGC137
`stale-derived-read`, a hint.** On the restated trials it says nothing, and that is
right: in none of them does the component that writes a source read the derived
store (in 3A and 3B the order service appends to the log and only the support
search reads the summary; in 1A and 1B the shortener writes the links and never
reads the cache). With one line added to 3A and to 3B, the order service reading
the summary after its append, it says so once in each, and is silent again with the
`@inv consistent(eventual)` both authors had already written on that store. So the
declaration that answers it is one the trial authors reach for unprompted.

What keeps it quiet where nothing is wrong:

| Case | Why nothing is asked |
| --- | --- |
| the reader writes the derived store itself (1B: `[Redirect]` fills its own cache) | it reads what it put |
| the reader calls the store's keeper before it reads, by calls that are not `~>` | the store is brought up to date inside the reader's step |
| no writer of the derived store is drawn (a database view) | nothing says the store lags |
| the write and the read are reached by no common entry, or the read is written first | not one episode |
| `\|P\| ~> \|R\|` is drawn and `stale-read` reports it | one defect, one finding: the hint folds into SGC135 |

A write is read as every store rule reads it, with one refinement: a principal in
both the `@read(…)` and the `@write(…)` list has each of its flows judged by the
flow (a verb that is no read verb, returning nothing), so a `load` by a writer is
not taken for a write. A write that returns a value (`insert_if_absent(…) => {Link}`)
is read as a read, as `access_mode` reads it, so the hint misses it.

It is a hint because it has no case in a real design yet. It reports nothing on the
312 files, whose check output is the same before and after.

## The mapping body

**The grammar.** `{A} => {B} {` (or `<=>`), with the conversion's modifiers before
the `{` or after the `}`, opens a body whose lines are `fields => fields`. It reuses
what the language has: the arm form of `branch on` (`label => …`), `_` for "nothing
here", and a field written as a shape writes it. Several sources on one line merge
(`first, last => full_name`); several targets split.

**Whether an existing document reads differently.** No. A `{` after a conversion
closed nothing before: every body line was SGL130 (an arrow with no destination)
and the `}` SGL122 (a stray closer), both errors, so no document that lints clean
contains one. Over the 325 `.sigil` files at hand (this repository's fixtures and
examples, the two downstream designs and the trial designs) none has a line ending
in a conversion and a `{`, and the lint, check and Mermaid output of every file is
the same before and after. One reading does change: a document that *ends* in
`{A} => {B} {`, with no `}`, was read as the conversion with the brace ignored and
no diagnostic; it is now SGL160 (a block never closed).

**Where the mapping lives.** On the conversion's edge (`Edge.mapping`: a tuple of
`Mapping(sources, targets, line)`, `None` for a conversion with no body). The body
belongs to one conversion, every rule that reads conversions already walks edges,
and no `Block` is made, so the views, the simulator and Mermaid, which read blocks
and edges, draw what they drew. The statement reader records each body line as a
`MapLine`; a line that is no mapping is kept there for lint (**SGL201**, error: a
dropped line, as SGL130 was for the same text) and gives the model nothing.

**What the checks read.**

| | With a body |
| --- | --- |
| `conversion-loss-unstated` (SGC181) | a field on the left of a line is placed; asked under `<=>` too, about what the body leaves out |
| `inv-contradicted` (SGC303) | `lossless`, and a source field not in the target by name, on the left of no line, in no `drops(…)` |
| `conversion-unsourced-field` (SGC183, hint) | a required target field the source has not by name and no line has on its right |

The contradiction is binding, so it must be certain. It is, under the body's own
terms: the body is the place where a field under another name is written, so a
source field it does not mention and the target does not have has nowhere to be.
Without a body `lossless` stays taken as stated.

*`conversion-unsourced-field` is asked only of a conversion with a body.* The files
at hand cannot calibrate the wider rule: three of them write a conversion, seven
conversions in all, two with both shapes written, and in neither does the target
have a required field its source lacks. The one case to judge by is language.md's
own example of a lossless conversion, `{User} => {UserRow} @inv lossless`, where
the row has an `updated_at` the user does not: asked of every conversion, the hint
would fire on the specification's example of "A fits inside B", and only a body
could answer it. So it is asked where the author has begun to say where fields come
from, and `_ => field` is the declaration that answers it.

**Left out.**

- *`field => _`* for a dropped field. `drops(…)` already says it and two ways to say
  one thing give two things to check. It is SGL201, and the message names `drops`.
- *A check that a line's names are fields of the shapes.* A misspelt source leaves
  the real field unplaced and a misspelt target leaves the real one unsourced, so
  the two rules above already point at the line's subject; a rule of its own would
  be a second finding for one slip.
- *Values and expressions* (`total * rate => amount`, a default's value). Names
  only, as a shape is.

## Candidates from round 2 (not implemented; for the owner)

`@inv inverse(a, b)` (an undo, a retreat for every stage; two runs) was the first of
these and is section 6.

An order on roles (`viewer < editor < admin`, rights upward-closed) was the second
and is section 7.

1. **Checking that a call's return is the next call's input.** Not asked in round 1;
   three runs asked in round 2. Tried and not added: read by name, the loosest form
   reported 138 times in 22 real designs and the strictest 90 times in 10, because
   designs name payloads loosely on purpose. Where a mismatch matters the author
   writes a conversion, which is checked. No opt-in word is planned.

Recurring and outside this RFC (no law or conversion): a guard on a transition by
state (four runs), events addressed to one instance of a machine (four), per-instance
against shared stores (three), a bound on staleness (four; drafted as
[RFC 0008](./0008-staleness-bounds.md)).

## Compatibility

- The eight heads were accepted before as free text and listed by SGC301. They are
  now read. `unique:email`, the older way of writing a field, reads as
  `unique(email)`. A document using one of these words with another meaning may gain a
  finding.
- `<=>` was **silently misread** before: the lexer dropped the `<` and drew
  `{A} => {B}` with no diagnostic. It is now an arrow.
- `{A} => {B}` between data draws as before and is no longer reported by `unreached`.
- `name: a / b` in a shape was dropped with SGL193, so no clean document contained it.
  One name after the colon (`status: hit`) is still SGL193.
- `@gather` on a `parallel` block was SGL040 (unknown modifier).
- `inverse` was free text too. One file at hand uses it (round2/8B,
  `inverse(makePatch, undo)`): both names are ops its calls write, so it loses its
  "taken on trust" line (SGC301) and gains nothing. The check output of the other 311
  files is unchanged.
- `ranks` was free text too. No `.sigil` file at hand (312) writes it after `@inv`,
  so no document reads differently.
- `agrees` was free text like any other word after `@inv`. No `.sigil` file at hand
  (312, the trial designs included) uses it, so no document reads differently.
- A `{` after `{A} => {B}` now opens the conversion's body. Closed, it was two lint
  errors before (SGL130, SGL122); left open at the end of a document it was ignored
  and is now SGL160.
- Rule ids added: SGC137, SGC181, SGC182, SGC183, SGC307, SGL200, SGL201. No id is
  reused.
