# RFC 0006 — Addressed events

- **Status:** Accepted 2026-12-22 (implemented)
- **Date:** 2026-12-21
- **Spec:** language.md "State machines (and lifecycle)" ("One machine per
  record") · the `unique(field)` bullet under "Recognised invariants" · the
  behavioural rules paragraph under "Checks"
- **Tools:** `rules/trace.py` (`begins_another`, `TraceFacts.per_key`,
  `machine_notes`; SGC203 and the trace half of SGC205). The simulator, lint,
  views and export are unchanged.

## Problem

A state machine on a record is one machine per record: one per order, per
delivery, per run. An event is a name. Four trial designs
(category-theory-evals `evals/toy-2026-12-21` and `-round2`, each `notes.md`)
said the two do not meet:

| Trial | Said | Wrote |
|---|---|---|
| 5B | "the delivery machine is per record, but Sigil events are broadcast: every state needs a self-loop listing the other events it ignores … a keyed event (`<ok>` for this delivery_id) would remove it" | 47 ignored triggers on 7 lines of `state {Delivery}`; `{Delivery} @inv ordered(request_id)` |
| 9B | "events are global names in Sigil, with no per-instance addressing", so that "`<Approved>` reaches only its own run" | 33 ignored triggers; `{Run} @inv ordered(id)` |
| 2A | "the item lifecycle is a per-replica view" | 8 ignored triggers, all of them events that begin an item |
| 2B | an item machine with a transition for every event in every state | 22 ignored triggers, 15 of them events that begin a record |

## What scouting found

1. **Aiming an event at one machine is there.** `<Paid> -> {Order}` narrows the
   event to that owner's machine (RFC 0002). None of the four trials has two
   machines that name one trigger, so none of their lists comes from an event
   reaching a second machine. (Five corpus documents do share a trigger between
   machines; two narrow it.)
2. **A run is already one record's story.** The simulator keeps one instance of
   each machine and gives it every event the run raises. No event of some other
   record is ever delivered: nothing is broadcast across instances, because there
   are none. So "this event carries the key of the instance it is for" is what a
   run assumes of every event already. An event has no arguments of its own to
   carry a key in (a payload is a call's), and stating one on it would change
   nothing a run shows.
3. **What the lists are made of.** With every self-loop removed, 5B reports seven
   `event-ignored` findings and 9B six (`--budget 1 --overlaps off`). They come
   from three places:
   - *Alternatives raised in one run.* 5B writes `[Dispatcher] ~> <attempt>`,
     `~> <parked>`, `~> <suppressed>` one after another, with no condition, so one
     run raises all three for the one delivery, and `<parked>` meets it in
     `Sending`. 9B does the same with `<Approved>` and `<Rejected>`. No key
     answers this: one record is being sent events it would never get together.
     What answers it is there: raise the event in the arm that decides it, or
     guard the raise (`[Dispatcher] ?> {Delivery}.state = Pending ~> <parked>`,
     RFC 0005).
   - *Late and stray events for the same record* (an approval after the wait
     expired). That is the question the rule exists to ask, and the self-loop is
     its answer.
   - *The event that begins a record, raised again.* 5B's `<planned>` is raised
     by two entries; the second meets the delivery in `Sending` and in
     `Delivered`. This is the one place where the other-record reading is the
     true one: a record begins once, so a second `<planned>` is a second
     delivery. The language already reads it so at `$` (there the `+`
     transitions apply and "a new record begins"), but not while the record the
     run follows is still live.
4. **The measure.** Over the corpus (324 documents, 70 with a machine), self-loops
   ignore 275 triggers in 30 documents; 85 of them (31%) are a trigger that also
   begins the record. With the self-loops removed, 41 `event-ignored` findings
   show at `--budget 1`, 12 of them (29%) an event that begins a record meeting
   it mid-life: 5B 2 of 7, 9B 0 of 6, 2A 1 of 1, 2B 2 of 2, 3A, 3B, 4A, 4B and 8B
   one each.
5. **The words for "one of many" are there.** `@inv unique(field)` (RFC 0004)
   names a field of a record that no two records share. On a record that owns a
   machine it says what was missing: there are many, told apart by that field,
   so each has a machine of its own. Nothing read it there. `ordered(key)`, which
   5B and 9B reached for, does not say it: 2A's `ordered(stamp)` orders by a
   field that identifies nothing.

So the premise holds in part. Events are not broadcast to other records, and a
key on an event would not shorten the lists by much. What a design could not
say is that the record is one of many, so that the event which begins one is
not dropped by another.

## Design

No glyph, arrow, modifier or `@inv` head is added.

- **A record that states `@inv unique(field)` has one machine per record.** The
  claim goes on the owner's own line or after its block's `}`; `unique:field`
  and `unique(a, b)` read the same. Only a data owner (`state {Order}`) is read
  this way. A component's machine is its modes, and `unique` on a store is about
  the items it holds.

  ```
  [Shop] ~> <Placed>
  {Order} @inv unique(order_id)
  state {Order} {
    +     -<Placed>->  Open
    Open  -<Paid>->    Settled
  }
  ```
- **A run follows one of them.** Every event in the run is that record's, as
  before, except one kind: an event that begins a record (a trigger of a `+`
  transition) arriving when the record is already begun and not ended, in a
  state with no transition for it. That event begins another record. It is not
  an event this one dropped, and it takes no part in this one's order.
- **Everything else is as before.** A state that has a transition for the event
  takes it (write `Open -<Placed>-> Open` to say a repeat for the same record is
  seen and ignored). At `$` the `+` transitions apply, as they did. An event
  that begins nothing is the record's own, wherever it arrives.

## What reads it

- **`event-ignored` (SGC203).** Does not report such an arrival.
  `tests/fixtures/checks/trace-203-another-record.sigil` is the flagged fixture
  with the one line added.
- **`ordering-unstated` (SGC205), trace half.** Such an arrival is left out of
  the pairs whose order is compared. Without this, another record's start
  reaching the run's record just before or after it ends would read as an order
  the machine depends on.
- **Unchanged:** the static half of SGC205, `guarded-event-dropped` (SGC140,
  whose guard is about this record's state), `duplicate-delivery` (SGC112: a
  redelivered event is still asked about where the delivery repeats),
  `inv-key-unknown` (a near miss of a field is reported as for any `unique`),
  lint, views and export.
- **The simulator is unchanged**, and so is what `sigil view --sim` shows: its
  one `{Order}` stays where it is when a second `<Placed>` arrives. It keeps one
  instance of each machine; the check now reads that as one record among many
  when the design says so. Running a second instance would need to know which
  later events are the second record's, and a run has no key values to tell.
- **`#%` kinds:** no rule is added, so no kind needs a new switch. The reading
  applies wherever SGC203 and SGC205 run.

On the trials, with the one line added and the self-loops removed: 5B goes from
seven findings to five, 2A and 2B to none, 9B stays at six.

## Compatibility

- A document with no `unique(field)` on a record that owns a machine reads as
  before. No corpus document has one (the seven that write `unique` write it on
  a store or a call), and the check and lint output of all 324 is the same
  before and after.
- A document that has one loses `event-ignored` and `ordering-unstated`
  findings only, and only for an event that begins the record.
- No finding's text changed with the reading itself. Since open question 3 was
  settled, the fix of an `event-ignored` finding on a record's start event names
  `unique(field)`.

## Open questions for the owner

Accepted 2026-12-22 as implemented. A question not marked resolved below is left
for a later change.

1. **Is `unique(field)` the right statement, or should it have its own word?**
   It says the fact (records are told apart by this field), and reusing it adds
   nothing to learn. A head of its own (`keyed(field)`) would be more visible in
   a state block, and could go on an event. Scouting found nothing for it to do
   on an event (finding 2).
2. **A repeat for the same record.** A second `<Placed>` with the same key is a
   duplicate, and under this reading `event-ignored` no longer asks about it;
   `duplicate-delivery` asks where the delivery is at-least-once. Is that enough,
   or should a record with `unique(field)` and a start event from a retried call
   be asked for `dedup(field)`?
3. **Should the finding offer the answer?** `event-ignored` on a start event of
   a record could add "or `{Order} @inv unique(field)` if this begins another
   record" to its fix. It was left out because it changes the text existing
   documents get.
   **Resolved 2026-12-22: it does.** `ignored_hit` adds "or `{Order} @inv
   unique(field)` if this begins another record (there are many, told apart by
   that field)" to the fix when the machine's owner is a record and the dropped
   event is one `begins_another` reads: a trigger of a `+` transition, met after
   the record began and before it ended. A component's machine, an event that
   begins nothing, and a drop at `$` (whose fix already offers the `+`
   transition) get the text they had. Only the fix text changes: over the corpus
   (327 files, `--budget 1 --overlaps off`) no finding appears or disappears, and
   one finding's text gains the clause (`tests/fixtures/checks/trace-203-flagged.sigil`).
4. **Should the run say it?** `sigil view --sim` still narrates the arrival as
   dropped. The state-start replay is marked in the run and narrated
   (`sim.replayed`); this could be marked the same way. That touches the
   simulator's events, so it was left alone.
5. **Alternatives raised together.** Most of what the trials listed comes from
   one run raising events that are alternatives (finding 3). A hint on a
   component that raises, with no condition, two events that leave one state of
   one machine to different states would point at the cause. It is a new rule
   and needs its own measure.
6. **More than one instance in a run.** An overlap run (`Entry@t`) is two
   episodes, often two records, delivered to one instance. Giving each episode
   that raises a start event its own instance would remove more, but an episode
   is not a record (5B's `<due>` comes from the scheduler's entry and is for a
   delivery another entry began), and it changes how existing documents run.
7. **A component with many instances.** `[Worker]×N` with a machine is N
   machines too. RFC 0007 reads `×N` for stores; nothing reads it for a
   component's own machine.
