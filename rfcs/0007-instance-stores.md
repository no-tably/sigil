# RFC 0007 — Instance stores

- **Status:** Accepted 2026-12-22 (implemented)
- **Date:** 2026-12-21
- **Spec:** language.md "Composition trees" (the "once per instance" bullet under
  Semantics, and "One per instance") · the cardinality note under "Call
  resilience"
- **Tools:** `rules/state.py` (`Facts.places`, `home`, `instanced`, `private`,
  `concurrent_but`, `overlaps_itself`, `one_per`, `once_in_each`; SGC133 and the
  static half of SGC204),
  `rules/trace.py` (the trace half of SGC204, `race_notes`)

## Problem

A design could say that a component has many instances (`[Phone]×N`), but not
whether a store exists once for each of them or once for all. The checks took every
store as one store. Three trial designs met it (category-theory-evals
`evals/toy-2026-12-21`, each `notes.md`):

| Trial | Wanted | Wrote |
|---|---|---|
| 2B | "one Replica, Outbox, Local, CursorStore per phone; one Master for all" | `×N` on `[App]` and `[Replica]`, plain store names; "the store has no instance count, so `|Local|` looks shared" |
| 2A | "`|LocalList|` and `|Outbox|` are per phone, `|ServerLog|` is shared" | no `×N` at all, so that the phone's stores would not look contended; `@inv serialised(|ServerLog|)` "stands in for it" |
| 1A | "N redirect servers sharing one cache and one log: no per-server state" | `[Redirect]×N`; nothing says the stores are shared |

The two readings fail in opposite directions:

- Write the count, and each instance's own store is reported as contended by all
  of them: `[Replica]×N -> |Local|` is a `race` "with itself".
- Leave the count out (2A), and the one store they do share is not asked about on
  their account.

## What scouting found

1. **The notation is there.** A composition tree already says what a component is
   made of, a store may be a branch (`\-> |Listings|` in `site/examples/07-export.sigil`),
   and language.md already says a name under several parents is "the same kind of
   thing composed into each of them". A store under `[Phone]×N` reads, to a
   person, as one per phone.
2. **No check read it.** `rules/state.py` took a node as concurrent with itself for
   its own `×N`, a generic role, a spawn, a counted flow into it, a stream feed,
   many callers of its entry, or two arrivals. The tree took no part: a child of
   `[Phone]×N` had no instances, and a store under it was one store. With
   `[Phone]×N`, `\-> [Sync]`, `[Sync] -> [Server] -> |Master|`, nothing asked about
   `|Master|`; with `[Replica]×N` and `\-> |Local|`, `|Local|` was reported.
3. **`@owns` answers a different question.** `[Replica]×N @owns |Local|` is quiet
   today, because one owner is a resolution: it says writes are serialised, which
   is more than "each has its own". A phone with two writers of its list (the
   replica and the sync client) cannot use it without hiding the question between
   those two.
4. **1A's wish is the default.** A store written outside every tree is one store
   for all: nothing to add. ("No store is written by `[Redirect]` except the log"
   is an access question, which `@write(…)` lists already answer.)

## Design

No glyph, arrow, modifier, relation or `@inv` head is added.

- **A part exists once per instance of its parent.** Any branch relation counts:
  the tree says what each instance has.
- **A part that acts inherits its parents' instances.** A component or actor under
  a parent that has instances (a `×N`, a generic role, a spawned branch, a counted
  flow into it), at any depth, runs once in each, so it is concurrent with itself
  wherever it reaches outside. Data, events and stores under the parent inherit
  nothing (an entity's `{Health}` does not make the system that reads it
  concurrent).
- **A store's home is its ancestors in the tree.** For a store `S` and a principal
  `P` that touches it, the components that are ancestors of `S` and also are `P`
  or ancestors of `P` are *private* to the pair: each of their instances has its
  own `S`, used by its own `P`. Their instance counts are left out when asking
  whether two of `P`'s accesses to `S` can meet. Every other reason stands: a count
  on a part inside the instance (`\-> [Worker]×3`), a pool between them, many
  callers of an entry, a stream feed, two arrivals.
- **A principal outside the store's parents** shares none of them, so nothing is
  left out: it reaches every instance's store and is judged as before.
- **A store in no tree, at a tree's root, or under two different parents** has no
  home and reads as before.

Nothing is asked and nothing is forbidden: the change only decides which stores an
instance count multiplies contention on. The findings it adds or removes are
`race` (SGC204, both halves) and `lost-update` (SGC133); `shared-writable-store`
(SGC131) counts writer roles, not instances, and is unchanged.

```
[Phone]×N
    \-> [Replica]
    \-> |Local|
[Replica] -> |Local|  : merge({Op})      # not asked: one list per phone
[Replica] -> [Server] : sync({Batch}) => {Batch}
[Server]  -> |Master| : merge({Op})      # asked: every phone's replica calls it
```

### Which `#%` kinds turn it off

None of its own. It changes what two existing rules count; they stay in the groups
they were in, and a kind that turns those groups off turns this off with them.

## What reads it

| Reader | Reads |
|---|---|
| `sigil check` | SGC133 and the static half of SGC204 ask `Facts.overlaps_itself(principal, store)` in place of "the principal is concurrent". The trace half of SGC204 does not hold an entry's write against its own copy when the entry is private to the store (`[Phone]×N` as the caller of its own `|Local|`). |
| lint, the simulator, views, highlighters, export | Unchanged. The tree was already parsed and drawn. |

## Evidence

Measured with `python3 -m sigil lint FILE` and `python3 -m sigil check FILE --mode
spec --budget 1 --overlaps off` on the 320 `.sigil` files of this repository,
statesmon, pi-sidequest and category-theory-evals, with the code before and after.

- **All 320 outputs are identical.** 25 of the files have a composition tree, and
  two of those put a store in one (under a parent with no count).
- **On small designs the reading changes as intended** (the fixtures
  `state-instance-store*.sigil`, `trace-204-instance-entry.sigil`): the store under
  the tree is not asked about, the same store outside it is, the shared store the
  parts reach is, and a writer from outside or a counted part inside is.
- **On 2B and 2A rewritten with a `[Phone]×N` tree the findings do not change**,
  and that is right. With the `serialised` and `@write` declarations removed, 2B
  reports `[Replica]` on `|Local|` before and after, because two arrivals reach the
  replica on one phone (the member's edit and the sync client's `applyRemote`);
  2A reports `[Replica]` on `|LocalList|` for the same reason.
  That question is about one phone and the trial's `@inv serialised(|Local|)` is
  its answer. What the tree removes is only the part of the question that came
  from the number of phones.

## Compatibility

- No notation changes: every document parses, lints, draws and exports as before.
- A document with no composition tree, or whose trees have no parent with
  instances, reads exactly as before.
- A document that has a component or actor under a parent with instances may gain
  a `race` or `lost-update` on a store that part reaches outside the parent, and
  loses one on a store written under the parent. No document at hand is affected.

## Open questions for the owner

Accepted 2026-12-22 as implemented. A question not marked resolved below is left
for a later change.

1. **Is a store under a counted parent always per instance?** This RFC reads every
   relation that way (`\->`, `\-&`, `\-?`, `\-@`, …). The alternative was a mark
   on the store. The tree was preferred because it is what the trial authors meant
   and it adds nothing to learn.
2. **Should the other rules that ask "does it have instances" inherit too?**
   `rules/flow.py` `instances()` (single-point-of-failure, capacity-mismatch,
   duplicate delivery, ordering on a queue) still reads only a node's own count,
   so a part of `[Phone]×N` is "one `[App]`" to `capacity-mismatch`.
   *Measured 2026-12-22 and not changed.* Inheriting is not only quieter: over 327
   files two gain a `capacity-mismatch` (every phone's part reaching one
   `[Server]`), a `~>` into a part gains `unbounded-buffer`, and
   `[Phone]×N` with `\-> [App]!` loses `single-point-of-failure` though each phone
   still has one App. That last is right for replicas and wrong for phones, and
   the tree does not say which. A sound version needs the pairwise form the state
   rules use and a way to tell replicas from separate owners.
3. **An actor per instance.** "One member per phone" is written as a plain
   `(Member)` calling a part: one caller in each phone. `(Member)×N` then means
   many members on one phone. Putting the actor in the tree (`\-@ (Member)`) also
   works. Is the plain form clear enough, or should language.md prefer one?
4. **`@owns` by a counted component.** `[Replica]×N @owns |Local|` stays a
   resolution (finding 3). Should it also be read as placing the store in the
   owner, as a one-line spelling of the tree?
5. **A store under two parents** (`|Cache|` under `[Phone]×N` and under
   `[Tablet]`) reads as one store. Reading it as one per place needs the rules to
   follow qualified paths (`[Phone]/|Cache|`), which they do not today.
6. **The simulator runs one instance.** A run does not make N copies of a counted
   component; the static half reports what the counts imply. A per-instance store
   therefore needed no change to the runs, only to the one place the trace half
   holds an entry's write against its own copy.
7. **Saying it in the finding.** A `race` on a store whose home was read could say
   "(one per `[Phone]`)", and one asked because of inherited instances could say
   "once in each `[Phone]`". The messages are unchanged here.
   **Resolved 2026-12-22: they say it.** In `race` (SGC204, both halves) and
   `lost-update` (SGC133):
   - a store whose home has a component with instances is written
     `|Local| (one per [Phone])`, with its nearest such ancestor
     (`Facts.one_per`), whoever the writer is;
   - a writer that overlaps itself on the store only because a part inherits its
     parent's instances is said to run "once in each `[Phone]`", or "reached from
     `[Replica]`, once in each `[Phone]`" when the part is its caller
     (`Facts.once_in_each`). A writer with any other reason to overlap (a count
     of its own, many callers, a stream feed, two arrivals) gets the text it had.

   Message text only: over the corpus (327 files) no finding appears or
   disappears, and four findings in three files change text, all in this RFC's
   fixtures (`state-instance-store*.sigil`).
