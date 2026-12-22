# Sigil — Language Specification

This document defines the Sigil notation: glyphs, arrows, modifiers, payloads, control-flow blocks, modes, normal form, the formal grammar, the dialect mechanism, and what the language deliberately omits.

Sigil is a compact, non-executable notation for describing system designs — components, data, events, actors, stores, and the flows between them — as compressed symbolic blueprints. The language is consumed by the `sigil` skill (which provides operations like `compress`, `expand`, `compare`, `tighten`, `craft`, `lint`, `render`) and by any other tool that emits or reads Sigil documents.

This file is the **core language** (layer 0). A **dialect** may extend it with extra vocabulary and lint rules for a particular host (see "Dialects"); a document that uses only the vocabulary defined here is valid Sigil everywhere.

For worked prose↔Sigil examples covering the full range of the language, see `examples.md` alongside this file.

---

## Glyphs (entities)

| Glyph   | Kind                    | Example          |
| ------- | ----------------------- | ---------------- |
| `[X]`   | component               | `[AuthSvc]`      |
| `{X}`   | data / record type      | `{User}`         |
| `<X>`   | event / message         | `<OrderPlaced>`  |
| `(X)`   | actor / external system | `(Customer)`     |
| `|X|`   | store / persistence     | `|UserDB|`       |

A **component** `[X]` is anything with identity that does work or is built from
parts — a service, a module, a UI widget, a system, an entity in an
entity-component design. "Service" is one kind of component, not the definition.

**Broken glyphs.** A glyph left unclosed (`<B -> [C]`) or empty (`[]`, `<>`) places
no node, and an arrow into or out of it draws nothing; a glyph closed by the wrong
bracket (`[A}`) reads as its opening bracket's kind. Lint reports all three
(`SGL120`–`SGL122`).

**Hidden characters in names.** A name may not hold a control character (Unicode
category Cc: ESC, BEL, a tab inside brackets …) or a format character (Cf: a bidi
override or isolate, a zero-width space or joiner, a byte-order mark, a soft
hyphen). The first garbles the terminal the name is printed in; the second draws
nothing, so `[A]` and `[A` + U+200B + `]` look alike and are two nodes. Lint reports
one as an error (`SGL195`), an emoji's zero-width joiner included. A name here is a
glyph's (between its brackets) or any other word of a line's code: a state, a field,
a section title, a modifier's argument. Whitespace between words, a comment, a
string's text, a block string and a `#&` declaration's lines are not names, so an
emoji or a right-to-left mark in a comment is fine. Every tool that prints a name
prints it with such characters escaped (`[A​]`): drawings, runs, lint and check
lines, Mermaid; JSON outputs keep the name as written.

**Holes.** Any glyph can take `?` as its name to mean "unspecified of this kind": `[?]` `{?}` `<?>` `|?|` `(?)`.

**Wildcards / anonymous.** `_` in any position means "any" or "I don't care about identity here." Used in state blocks, branches, skeleton form, and pattern positions.

**Parametric.** Generics inside the glyph, in angle brackets: `[Cache<K,V>]`, `{List<T>}`, `<Msg<T>>`.

**Mutability.** Prefix `~` marks in-flux/mutable data. Unmarked is immutable-by-default:
- `{User}` immutable  `~{Session}` mutable  `~|Counter|` mutable store

## Arrows (verbs)

| Arrow          | Meaning                     |
| -------------- | --------------------------- |
| `->` or `→`    | sync call / request         |
| `~>`           | async / fire-and-forget     |
| `<->`          | bidirectional / RPC         |
| `<=>`          | two data shapes that convert both ways, nothing lost (see "Conversions") |
| `=>`           | returns / produces / yields |
| `!>`           | error / failure path        |
| `?>`           | conditional branch          |
| `*>`           | broadcast / fan-out         |

Arrows compose left-to-right. A **continuation line** (starting with an arrow) inherits only the *subject* of the previous line — not its modifiers. This lets you attach multiple outcomes to one subject without repetition.

A call's error route may also be written on the call's own line, after its payload or its return: `[A] -> [B] : run({X}) => {Y} !> <Fail>` and `[Worker] -> run({Job}) => <ok> !> <fail>` mean exactly what the same `!>` written on the line under the call means — the call's failure route, not part of its payload or a route from the returned glyph. Modifiers written after the route belong to the route, as they would on the line under. A `!>` inside a string or a bracket stays payload text, and with no payload and no return before it, `!>` routes the failure of the glyph before it: `[A] -> [B] !> <E>` is `[B]`'s route.

A bare `!>` (no call) into a component `[X]` that has no outgoing flow, no expansion, no `\-` subtree and no state machine is an outcome written as a component: lint SGL198 `error-route-dead-end`, warn in `#!spec`, info in sketch and craft. Route it to an event (`!> <Rejected>`) or a state. A `!>` that calls the component (`!> [Inventory] : release({Hold})`) is a compensation, not an outcome. (Implied edges, such as a `=> <E>` return emit, do not count as a flow out.)

Flows are written in source-to-sink order. There is no reverse arrow.

## Modifiers

| Token    | Meaning                       |
| -------- | ----------------------------- |
| `: {X}`  | typed payload (data)          |
| `: verb(args)` | internal operation invocation (the target runs it) |
| `: op <ns>.<verb>(args)` | external (host-provided) op-call |
| `: <value>` | value payload — a literal, a `${ref}`, a `{k: v}` map, a `[…]` list, or a `"""…"""` block-string (see "Payloads & values") |
| `.field` | field accessor                |
| `@loc`   | deployment / region / tier    |
| `×N` / `xN`  | cardinality / retries / fanout (ASCII alternative: `xN`) |
| `#`      | inline comment                |
| `!`      | critical / must-not-fail      |
| `?`      | optional / nullable           |
| `@inv e` | invariant (must hold)         |
| `@sla s` | non-functional constraint     |
| `@timeout(t)`, `@after(t)`, `@deadline(t)` | time constraints |
| `@fallback(x)` | call-resilience fallback (on error / timeout) |
| `@cap(...)` | capability requirement     |
| `@grants(...)` | capability issued       |
| `@requires(...)` | capability required   |
| `@owns X`, `@borrow X` | resource lifecycle |
| `@read(…)`, `@write(…)` | permission-graph access (principal lists on a store) |

**Payload vs operation.** After `:`, a glyphed entity (`{X}`, `<X>`) is data being passed; a bare identifier with parens (`charge(amount)`) is an internal operation invocation. If the operation yields something, follow with `=>`.

See **Payloads & values** below for the full payload vocabulary: value literals/refs, the external `op <ns>.<verb>(…)` reach, and the internal-vs-external boundary for op-calls.

A dialect may add modifiers of its own (see "Dialects"); the table above is the core set.

## Payloads & values

An edge payload (the thing after `:`) names *what flows*. A payload is one of:

1. a **structural** payload — a glyphed entity (`{X}`, `<X>`, …) or a bare
   **internal** op-call (`verb(args)`);
2. a **value** payload — a literal, a `${ref}`, a `[…]` list, or a `{k: v}` map
   literal;
3. an **external** op-call — `op <ns>.<verb>(args)`.

The grammar is **explicit, not inferred**: a value payload says *what* it carries
in its own syntax, and a consumer (a code generator, a validator, a renderer)
reads it deterministically with no shape-guessing. In the core language a value
payload needs no further annotation; a dialect may require one (for example, a
tag saying which concern the value serves).

```
<stop>  -> ~|running| : false          # a control value written to a mutable store
[Cfg]   -> ~|opts|    : {retries: 3}   # a map literal
[Svc]   -> (Client)   : "ack"          # a string value
```

### Value literals

The value vocabulary is a small, conventional, JSON-like type taxonomy: sigil does
not invent exotic literal kinds or operators of its own.

| Form            | Type        | Example                              |
| --------------- | ----------- | ------------------------------------ |
| `true` / `false`| bool        | `<stop> -> ~|running| : false`       |
| `3`, `-1`, `0`  | int         | `: 3`                                |
| `3.14`          | float       | `: 0.5`                              |
| `"…"`           | str         | `: "approved"`                       |
| `null`          | null        | `: null`                             |
| `[a, b, …]`     | list        | `: [1, 2, 3]`                        |
| `{k: v, …}`     | map         | `: {retries: 3, mode: "x"}`          |

Inside a `"…"` string everything is string text: `: "issue #5"` keeps its `#`
(no comment starts there), a brace (`: "{"`) opens or closes no block, and a `\-`
is no branch marker.

A `str` value also has a **multiline `"""…"""` block-string** form — the same
`str` type, spanning multiple lines (see "Multiline block-strings" below).

**Refs.** `${…}` is a reference resolved by the consumer (at generation, deploy or
run time — sigil does not say which) and is **type-preserving** (it resolves to the
referent's type): `${input}`, `${state.count}`, `${out.field}`. A ref may stand
alone as a payload (`: ${input}`) or be substituted into a surrounding string. The
path inside `${…}` is free-form: sigil names the referent, the consumer resolves it.
A ref is never a glyph: the braces of `${out.kids}` name no data entity, in a payload
or anywhere else on a line (`loop @each kid of ${out.kids} {`).

### `{…}` payload — entity glyph vs map literal

A `{…}` payload is a **map literal** (a value) **iff its body contains a
top-level `:`** (key/value pairs), e.g. `{retries: 3}` or `{ttl: 24h, mode:
"x"}`; **otherwise** it is a **data-entity glyph** (structural), e.g. `{User}`,
`~{Session}`. Every bare-identifier `{X}` payload is an entity. A body that has a
top-level `:` but is not pure key/value pairs is ambiguous and rejected (`SGL100`).

### `{a, b}` — a set (a value)

Braces around comma-separated names, `{pending, active}`, are a **set**: a value,
wherever it stands. That is the right side of `∈` in a `?>` guard, a `branch on`, a
loop's `@while` or `@until`, an `@inv`, or an argument among a payload's. A glyph
name never holds a comma, so a set is never a data glyph. It makes no node, no
drawing or `export --mermaid` diagram shows one, and `sigil highlight` colours it as
held text. A generic's comma stays inside its glyph (`{Cache<K,V>}` is one data
glyph), and `{A}, {B}` is two glyphs. Only braces make a set; other brackets read as
before. Braces right after `∈` or `∉` are a set whatever they hold, so a set of one
needs no comma: `{Order}.status ∈ {pending}` draws no `{pending}` node. So
`[Desk] ?> {Order}.status ∈ {pending, active} -> [Packer]` draws
`[Desk]`, `{Order}` and `[Packer]` and no node for the set, and
`[Desk] -> [Audit] : flag({Order}, {late, lost})` carries `{Order}` and a set.

A set at a flow's end (`[A] -> {B, C}`) is a lint error (`SGL190`) in every mode,
since the parser draws no edge to a value: write one flow per glyph
(`[A] -> {B}`, then `[A] -> {C}`).

### Multiline block-strings — `"""…"""` (sigil's one multiline construct)

A `str` literal has a **triple-quoted multiline form** `"""…"""` alongside the
single-line `"…"`. It is a **general `str`** — usable **wherever a single-line
`STR` is accepted**. Its typical use is to hold a long, static piece of text *in
the document* — a template, a system prompt, a policy blurb — rather than pointing
at it from outside:

```
~|sys| : """
You are a strict rubric grader.
Rate the draft 1–10 on clarity, correctness, concision.
Interpolations like ${rubric} are resolved by the consumer — not here.
Return only the integer.
"""
```

- **It is sigil's ONLY multiline construct.** Sigil is otherwise strictly
  line-oriented (one statement = one line). The block-string is the single,
  deliberate exception: a **tightly-scoped block-aware path** consumes from the
  opening `"""` to the closing `"""` as one logical token, then resumes per-line —
  it does **not** leak into the rest of the line-oriented model. An **unterminated
  `"""`** (no closing delimiter) is a **lint/parse error** (`SGL170`) — rejected,
  not silently swallowed.
- **`${…}` inside the block is not substituted by sigil.** Sigil carries the
  **template text** verbatim and **names** the `${…}` refs; the consumer
  assembles/substitutes. Inside the `"""…"""` body, `${…}` is ordinary template
  text to sigil ("sigil describes, the consumer assembles").
- **It means exactly what the single-line form means.** A block-string is a `str`
  value like any other; it only changes how the text is laid out in the source.

### Value operators

A value expression may use the closed operator set below — recognized only at the
**top level** of the value (inside a `${…}` ref, a `[…]`/`{…}` literal, or a
quoted string they are ordinary text):

| Operator    | Reads as    | Operands               |
| ----------- | ----------- | ---------------------- |
| `++`        | list concat | each a list            |
| `\|\|`      | map merge   | each a map (right wins on collision) |
| `+ - * /`   | arithmetic  | each a number          |

```
<tick> -> ~|history| : ${state.history} ++ [${out}]   # grow a list slot
~|total|             : ${state.count} + 1             # arithmetic
```

Sigil **describes** the value; it does not run it and does not type-check it.
The value's type-check, if any, happens **at the consumer** (for example when a
store write is realized; an external op's far side is the host's). If a payload
needs an operator this closed set does not have, that is a gap to surface in
prose — not a reason to invent syntax.

### Internal vs external wiring (the boundary)

Edges and op-calls fall in two classes; what a consumer validates differs:

- **Internal wiring** — the closed dispatch graph between the components a
  sigil document describes, plus store writes. This is **fully describable**
  (composition is sound, the actor set is closed, topology resolves).
- **External wiring** — an op that **reaches a peripheral system** (an HTTP
  API, a database, a tool server). It is written at the call site as
  `: op <ns>.<verb>(args)`, where `<ns>.<verb>` is a **dotted** name that
  resolves to a **host-provided operation** (e.g. `http.get`, `db.query`,
  `mcp.search`) and `args` are payloads (literals/refs/map-literals). The
  leading `op` keyword + the dotted namespace make the external reach **visible
  at the call site** — it is not inferred. Its far side is **host-provided** and
  treated as **opaque**. A consumer validates only that the op-call is
  **well-formed** (the op is named with a dotted ns, its param payloads resolve,
  it sits in a sound internal composition); it does **not** reach into or
  validate the external system. A malformed external op-call (no dotted name, or
  a part of it starting with no letter, as `op ns.9x()`) is rejected (`SGL102`),
  as a payload or as an arrow's target. A result bound back into state is type-checked at that
  bind, by the consumer.

By contrast, an **internal** dispatch stays a bare op-call `: verb(args)` (no
`op` keyword, no namespace) — it is structural.

The principle: sigil (and whatever consumes it) certifies the **wiring**, not the
**world**. An API/DB/tool reach is just another host-provided op.

### Calls — who runs an op, and what comes back

- **The target runs a payload op.** In `[API] -> [Payments] : charge(total)`,
  `[API]` calls and `[Payments]` runs `charge`. A `->` call waits until the op
  returns or fails; a `~>` call does not wait; `<->` is the call and its reply in
  one stroke.
- **`=> X` after an op is what the call returns** to the caller:
  `[Shop] -> |Catalog| : lookup(sku) => {Item}` hands `{Item}` back to `[Shop]`.
- **An op-call written as the target is a self-call:** `[Worker] -> run()` — the
  subject runs that op itself, no other glyph is involved, and
  `[Sched] -> plan({Seed}) => {Plan}` returns `{Plan}` to `[Sched]`. With `op`
  (`[Notifier] -> op mail.send(${report})`) the subject reaches a host-provided op
  whose far side is left unnamed (opaque, as above).
- **Each flow line is its own call.** Two lines with the same endpoints and arrow
  (`: reserve(…)` and `: write(…)` into one `|Index|`) are two calls, not one.
- **A dotted glyph name is one glyph.** `[Tree.walk]` names the `walk` role or
  operation of `Tree` by convention (like the `.read` / `.write` role names lint
  suggests for a glyph that plays two parts); it implies no edge to `[Tree]` —
  write that flow if it exists.

Viewers mark these on the payload chips (`p`): `↺ plan({Seed})` a self-call, `↻` a
recursive one, `↩ {Plan}` what a call returns, `⇱ http.get(…)` a host-provided op —
whose target is badged `(Web) ⇱`, opaque.

## Permission graph

A system of components communicating through **shared persistent state** is a
**permission graph**: a set of **entities** (the principals), a set of **stores**
(the shared channels), and the **read/write edges** between them. Sigil describes
this graph in general vocabulary — it does **not** name any consumer's notion of a
"swarm", "agent roster", or "ACL". A reader who knows nothing about a particular
runtime reads it as exactly what it is: *entities, shared stores, and who may read
or write each.* The SAME surface models a multi-agent system **and** an ordinary
service mesh (e.g. `[ServiceA]` writes an event log an `(Auditor)` reads).

A downstream tool MAY lower this graph to a concrete shape — N isolated sessions
over one shared store, a single store with per-principal projections, per-channel
access maps — but that lowering is the **consumer's**, not the surface's. Sigil
names the edges; the shape **emerges** from them.

### Principals are entities; channels are stores

- A **principal** is any modeled **entity** — a component `[Planner]`, an actor
  `(Customer)`, another component `[ServiceA]`. There is **no roster keyword**: the
  principal set is simply the entities that appear in read/write edges.
- A **channel** is a **store** `|name|` — shared persistent state. The store glyph
  is unchanged.

### Access modifiers — `@read(…)` / `@write(…)` (principal lists)

Access is expressed with two **`@`-modifiers** that join the existing capability
family (`@grants` / `@requires` / `@owns` / `@borrow`). They **anchor on the
store** (as `|PaymentDB| @requires(write, pci)` anchors access on the store) and
each carries a **`( )` comma-list** of the principal entities permitted that
access — exactly the paren-wrapped argument form every other modifier in the
family uses (`@cap(read, write)`, `@requires(write, pci)`):

| Modifier      | Meaning                                            |
| ------------- | -------------------------------------------------- |
| `@read( … )`  | the principals permitted to **read** the store |
| `@write( … )` | the principals permitted to **write** the store |

The argument is a **`( )` comma-list** — the modifier-family arg form — **not** a
`{ }` set (in sigil `{ }` is reserved for block bodies and value/predicate sets
like `{Order}.status ∈ {pending, active}`, never a modifier's arguments) and
**not** a `[ ]` list. Its members are **bare principal names** (the names of
declared entities), comma-separated; a one-member list needs no special form
(`@write(Boss)`). An empty list, a duplicated member, a member that is not a
bare name, or a name that does not resolve to a declared entity or generic role
is rejected (`SGL140`–`SGL143`):

```
[Boss]
[Worker]
[ServiceA]
[ServiceB]
(Auditor)
|Directives| @read(Worker)  @write(Boss)        # Boss writes; Worker reads
|Results|    @read(Boss)    @write(Worker)      # Worker writes; Boss reads
|EventLog|   @read(Auditor) @write(ServiceA, ServiceB)   # two writers, one reader
```

Read it as a graph edge: `@write(ServiceA, ServiceB)` is the in-edges of
`|EventLog|` (who may write it); `@read(Auditor)` is its out-edges (who may read
it). A store with **no** `@read` is readable by none-by-default at this surface
(the consumer decides whether absence means "deny" or "open"); the surface only
records the **declared** edges.

### Cardinality decides single-owner vs shared — no policy keyword

There is **no control-policy keyword.** The write cardinality alone fixes the
write discipline:

- **`@write(boss)`** — exactly **one** writer ⇒ a **strict single-owner** channel.
- **`@write(a, b, c)`** — **many** writers ⇒ a **shared** channel (the store's own
  resolution policy settles concurrent writes — see below).

If a clearer single-owner *spelling* is wanted, the existing **`@owns |store|`**
ownership modifier already says "this entity solely owns this store"; it is
equivalent to a single-member `@write( )` and may be used interchangeably. Prefer
the emergent cardinality rule; keep the vocabulary minimal.

**The store KIND supplies the shared-resolution policy (cardinality ⊕ store-kind
interlock).** Cardinality fixes *single-vs-shared* but **defers** how a *shared*
channel resolves concurrent writes. The **store kind** is exactly that deferred
policy:

- a **`*|…|` accumulator** (a stream / collection) ⇒ **merge / commute** — concurrent
  appends accrete;
- a **`~|…|` input** (a mutable scalar) ⇒ **last-writer-wins** — the latest write replaces.

So cardinality (single-vs-shared) and store kind (the shared resolution) **INTERLOCK** —
two halves of one design, not a conflict. The motivating case: the SAME writer-set (a
role, cardinality N) can write BOTH a `*|log|` accumulator (concurrent appends MERGE) and
a `~|turn|` input (last-writer-wins) — so the resolution can only come from the store
kind. A consumer reads the store kind for this resolution (it does **not** infer it
purely from cardinality).

### Topology emerges — no topology keyword

There is **no topology keyword.** Every familiar shape is just a configuration of
read/write edges:

- **flat / integrated** — every principal in both the `@read` and `@write` set of
  one shared store.
- **hierarchical** — a parent writes a *down* store children read (`@write(boss)`
  / `@read(worker)`); children write an *up* store only the parent reads.
- **isolated** — no shared stores (each principal touches only private state).
- **coordinated** — a coordinator reads every store and writes a per-principal
  directive store each principal reads.
- **freeform** — arbitrary read/write edges.

You do not enumerate the topology; you author the edges and the shape is whatever
they describe.

### Delegation — `@borrow`

When a principal **delegates** to a sub-principal, the delegate does not
re-declare the delegator's edges — it **`@borrow`s** them, reusing the existing
`@owns` / `@borrow` ownership-lending idiom. A borrowed access is **narrowable but
never wider** than the lender's: the **effective delegate permission is a subset
of the lender's** (`child ⊆ parent`). The forms:

```
[Worker] @borrow |Directives|             # borrows the lender's full access to |Directives|
[Worker] @borrow(read) |Shared|           # borrows ONLY read (narrows write away)
```

The narrowing argument is `read` or `write` (anything else is `SGL144`).
Delegation chains end at the top entity. No hierarchy keyword is introduced.

### Ranked roles — `@inv ranks(…)`

Where the principals are ordered (a viewer, an editor, an admin), the order is an
invariant, not a keyword: `@inv ranks(Viewer < Editor < Admin)`, lowest first.
It states that whoever is listed for a store, everyone ranked above may do the
same, and the check holds each `@read(…)` / `@write(…)` list to it (see
"Recognised invariants"). The lists stay the record of who may do what; the
order adds no access of its own.

```
|Docs| @read(Viewer, Editor, Admin) @write(Editor, Admin)
[Policy] @inv ranks(Viewer < Editor < Admin)
```

### Dynamic membership — generic roles

When the principal set is **not known at design time** (N workers created at
runtime), name a **role with cardinality** using the entity's existing
**`generics?`** — a `Worker` *role*, not enumerated `WorkerA` / `WorkerB`:

```
[Worker<N>]                                      # a role: N workers, count unknown at author time
[Coordinator]
|Tasks| @read(Worker) @write(Coordinator)        # the ROLE `Worker` reads the store
```

A `( )` list member that names a **generic role** (rather than a concrete entity)
stands for *every* current member of that role. The static `@read` / `@write`
edges are the **design-time skeleton**; **runtime add/remove of a concrete
member** is the consumer's concern (it lowers onto whatever dynamic-permission
primitive the target provides). Sigil **describes** the role surface; it does
**not** run the add/remove path.

### What this surface does and does not say

The permission graph is a set of **declarations**: the `@read(…)` / `@write(…)`
modifiers do not lower as values. A document with no `@read`/`@write` edges is
fully valid. A consumer interprets the graph — mapping each entity to a principal,
each store's read/write sets to its access map, each `@borrow` to inherited edges,
and each generic role to a dynamic principal class — but that is the consumer's
lowering, not part of this surface.

## Structure

| Token              | Meaning                      |
| ------------------ | ---------------------------- |
| `\|S\| @read(…) @write(…)` | permission-graph access edges (principal lists on a store) |
| `@borrow X`        | delegate (lend) access (child ⊆ parent) |
| `name := expr`     | named alias / expansion (not plain words: see below) |
| `name { ... }`     | scoped block                 |
| `--- Lk: Name ---` | layer section header         |
| `--- Name ---`     | topic section header         |
| `a / b`            | alternative (one-of)         |
| `a & b`            | **strict join** (both must succeed) |
| `a &? b`           | race / first-wins            |
| `#!spec`, `#!sketch`, `#!craft` | mode declaration (top of doc); a language version may follow (`#!spec 0.8`, see "Modes") |
| `#& name …`        | dialect declaration (line-leading; see "Dialects") |

`[X] := plain words` (two or more bare words, nothing else but an aside in parentheses at the end) is not a definition: it names `[X]` and draws nothing. The same holds whatever the head: `{X}`, a bare word, or a store or event, which `:=` never defines (`|PROV| := immutable JSON-LD store`). Lint SGL197 `prose-definition` (warn); write `# [X]: …` above its first line instead. A modifier-only (`retry := @after(…)`), glyph (`[Cache] := {Summary} store`) or one-word right-hand side is fine.

`&` is strict-join-by-default — bare `A & B` means "both A and B, wait for both, fail if either fails." For racing, use `&?`. For fire-and-forget parallelism, use `~>` multiple times or a `parallel @none` block.

Indentation has no semantic weight — use it for readability. (A dialect may define
an indentation-significant authoring style of its own; core Sigil never does.)

**Reading a document.** Every tool reads a document's text the same way:

- it is **UTF-8**. A file that is not is refused, naming the line of the first byte
  that isn't: `cannot read F: not UTF-8 (line N: …)`, exit 2, in every command (a
  live view keeps its last drawing and shows the message);
- a leading byte-order mark is dropped (editors hide it, and it would hide the
  `#!` mode line);
- a line ends only at `\n`, `\r\n` or `\r`, as an editor counts lines. A form feed,
  NEL (U+0085) or U+2028/U+2029 stays inside its line;
- a document larger than **64 MiB** is refused (`cannot read F: larger than 64 MiB`,
  exit 2).

---

## Control-flow blocks

Control flow lives in named blocks rather than overloading arrows.

**Modifiers after a block.** Any block — a named block, `state`, `loop`, `parallel`,
`branch`, an `@owns` scope, a `:= { … }` expansion — may carry modifiers after its
closing `}`. They apply to the block as a whole — a deadline over every member of a
join, an invariant over a loop — and an expansion's go to the entity it expands
(`} @inv write-only-primary`, Example 6).

```
#!sketch
parallel @all {
  [Checkout] -> [Payments] : charge({Order}) @timeout(2s)
  [Checkout] -> [Stock]    : reserve({Order}) @timeout(2s)
} @deadline(3s)

loop @while {Queue}.size > 0 {
  [Worker] -> |Queue| : take() => {Job}
} @inv terminates
```

### State machines (and lifecycle)

```
state {Name} {
  +         -<create>->    S1
  S1        -<trigger>->   S2
  S2        -<done>->      $
  _         -<cancel>->    Cancelled
}
```

- `+` — creation source (no predecessor)
- `$` — the end of a record. Nothing leaves it except in two ways: its own
  self-loop `$ -<T>-> $` (a late `T` is expected and ignored on purpose), and a
  `+ -<T>-> S` transition, which begins a **new** record in `S` (an order placed
  again is a new order). `_` does not reach `$`. Any other transition out of `$`
  is a lint error (`SGL092`).
- `_` — wildcard source (transitions from any state but `$`)
- **A trigger list `S -<A, B>-> T`** is the transitions `S -<A>-> T` and
  `S -<B>-> T` written on one line; every tool reads it as those lines. Use it to
  say in one line what a state ignores (`Settled -<pay, place>-> Settled`) or
  where several triggers lead (`Open -<cancel, expire>-> Cancelled`). A comment on
  the line covers the whole list; give a trigger a line of its own when it needs
  its own reason. Lint warns (`SGL090`) on an empty or repeated item.
- **A specific transition beats `_`.** When a state has its own transition for a
  trigger, that transition is taken and the wildcard's is not, whichever is written
  first.
- **A self-loop `S -<T>-> S` says "seen and ignored on purpose".** The machine stays
  in `S` when `T` arrives there; it is the one way to state that an event is
  deliberately ignored in a state (and, with the rule above, to keep a state out of a
  wildcard's reach).
- Inside a `state` block, bare names are states of its owner, `->` is a transition, and `<x>` between the dashes is the trigger.
- **Any glyph owns a state machine.** `state {Order} { … }` is a record's lifecycle;
  `state [Checkout] { … }` is a component's own modes (idle / busy / draining);
  `state |Queue| { … }` a store's. The machine belongs to — and in views nests under —
  its owner. A `state` block with no owner glyph (`state {`, `state Order {`) draws
  nothing; lint reports it (`SGL161`). A record may have both a shape and a
  lifecycle: `{Quest} := { id, state }` beside `state {Quest} { … }` keeps the
  fields as the shape and the machine as `{Quest}`'s own. An owner whose `:=`
  holds members (`[Checkout] := { [Cart] -> [Pay] }`) keeps them, and its machine
  nests beside them as a `states` part.
- Per-transition modifiers: `×N` (retry count), `@inv`, `@timeout`, etc. A
  condition written as a transition's `@inv` is its **guard**: the transition is
  taken only while the condition holds (see "Only in certain states" below). A
  `?> cond` after the target (`Open -<pay>-> Settled ?> {Order}.paid`) is not that
  guard and nothing reads it: lint reports an error (`SGL202`) and gives the line with the
  condition as its `@inv`.

Lifecycle is just a state machine with `+` and `$`. No separate keyword.

```
#!sketch
state {Order} {
  _         -<cancel>->  Cancelled
  +         -<place>->   Open
  Open      -<pay>->     Settled
  Settled   -<pay>->     Settled     # a repeated payment is ignored on purpose
  Settled   -<cancel>->  Settled     # beats `_`: a settled order is not cancelled
  Settled   -<ship>->    $
  $         -<pay>->     $           # a payment after shipping is ignored on purpose
}
```

Each self-loop above keeps its own line because each has its own reason. With one
reason, a list says it once: `Settled -<pay, cancel>-> Settled  # ignored once settled`.

**Events drive transitions by name.** A trigger names an event: when the document
has an event glyph of the same name (case-insensitive), that event **is** the
trigger — no extra wiring syntax. Flows say who raises the event; the state block
says what it does to its owner:

```
#!sketch
[Payments] ~> <Paid>
[Checkout] ~> <Placed>

state {Order} {
  +     -<Placed>->  Open
  Open  -<Paid>->    Settled
}
state [Checkout] {
  Idle  -<Placed>->  Busy
  Busy  -<Paid>->    Idle
}
```

Here `<Paid>` settles the order *and* frees the checkout. Viewers draw the link:
`sigil view` draws a dashed edge from `<Paid>` to each owner it drives (and lists the
transitions under "triggers"), `sigil view --tree` draws `<Paid>` where it lands — a lane
from whoever emits it (`›`) into each state it enters (`e` toggles both; `v` /
`--events land|nodes` switches either view between an event drawn where it lands and
an event drawn as a node of its own) — and Mermaid gets a dotted `triggers` edge.
`sigil view --sim` runs the machines: each event moves its owners' current state (`◉`). A trigger with no matching event is still valid — it
names a cause outside the document.

Every run begins each machine in its initial state, so a way out of a later state
(`Done -<Reopen>-> Open`) is walked only when some run gets there first. A scenario
part `Owner=State` begins that machine in State instead (`--sim Ticket=Done`; any
state its block names, never `+` or `$`), and plays the episode from its entry as
usual; it combines through `+` with listed names, `Entry@t` starts and field choices
(`Ticket.kind=urgent+Ticket=Done`). An unknown state is refused with the owner's
states listed.
The scenario list ends with one such run per state, other than the initial one, that
a transition leaves (`starts with {Ticket} in Done`), and the run's narration opens
with `{Ticket} starts in Done`.

**Narrowing: aim an event at one owner.** By default an event drives every machine
that names it as a trigger. When an event has explicit flows to state-machine
owners, only those owners' machines react to it:

```
#!sketch
[Payments] ~> <Paid>
<Paid> -> {Order}             # only the order's machine reacts to <Paid>

state {Order} {
  Open  -<Paid>->  Settled
}
state [Checkout] {
  Busy  -<Paid>->  Idle       # not driven by this <Paid>: the flow above narrows it
}
```

With no such flows, the event still drives every machine naming the trigger.

**One machine per record.** A record's machine is one of many: each order has its
own. A run follows one record, and every event in the run is that record's. Say
that the record is told apart by a field with `@inv unique(field)`, on the record's
own line or after the block's `}` ([RFC 0006](./rfcs/0006-addressed-events.md)):

```
#!sketch
[Shop] ~> <Placed>
{Order} @inv unique(order_id)

state {Order} {
  +     -<Placed>->  Open
  Open  -<Paid>->    Settled
}
```

An event that begins a record (`<Placed>`, a trigger of a `+` transition) and
arrives while the record the run follows is already begun then begins another
order. This one does not drop it, so no state has to list it as ignored, and
`event-ignored` and `ordering-unstated` leave it out. A state with a transition
for it still takes it (`Open -<Placed>-> Open` says a repeat for the same order
is seen and ignored), and any other event is the record's own wherever it
arrives. Only a record (`{X}`) is read this way: a component's machine is its
modes. `sigil view --sim` still runs one record. Where it applies, the
`event-ignored` finding offers it: on a start event of a record's machine met
mid-life, its fix ends "or `{Order} @inv unique(field)` if this begins another
record".

**Typo hint.** Matching ignores case. Lint `SGL091` (info) flags a trigger that
matches no event but is one edit away from one (two edits for names of five or more
characters): "trigger <Payed> matches no event; did you mean <Paid>?". A trigger
that is not close to any event gets no note, since machines may be driven from
outside the document.

**When to use `state` blocks.** Any time an entity, component, task, job, document, session, or record can be in one of several named modes — use a `state` block. Triggers: the words "state," "status," "phase," "lifecycle," "mode," or any enumeration like "live/disputed/retracted," "pending/running/done," "draft/published/archived." Do not model these as actor glyphs `(X)`, data glyphs `{X}`, or ad-hoc tags. The state block is the single canonical place lifecycle information lives.

**Referencing states inline.** To filter, predicate, or gate on an entity's current state from outside the state block, use the `.field` accessor: `{Fact}.state = live`, `{Order}.status ∈ {pending, active}`, `{Task}.phase != archived`. This works inside `@inv`, `branch on`, guard conditions, and loop terminators. A comparison after a `.field` (`=`, `!=`, `==`, `>=`, `<=`, `>`, `<`) reads as `∈` does: `?> {Fact}.state = live -> [E]` and `?> {Fact}.state ∈ {live} -> [E]` draw the same flow. Do not introduce new glyph shorthands for states — the state block defines them, the `.field` accessor references them.

**Only in certain states.** Three things say that something happens only in
certain states. None adds notation: each is the state block, the `.state` accessor
or a per-transition `@inv` ([RFC 0005](./rfcs/0005-state-guards.md)).

- *A transition taken only while a condition holds.* Write the condition as the
  transition's `@inv`. With no other transition for that trigger from that state,
  the trigger does nothing there while the condition does not hold. To say what it
  does otherwise, write the second transition with its own condition; the two are
  then a choice, and `sigil view --sim` and `sigil check` run both.

  ```
  #!sketch
  (Operator) ~> <Advance>
  state [Migration] {
    +          -<Advance>->  DualWrite
    DualWrite  -<Advance>->  NewReads   @inv {Diffs}.quiet
    DualWrite  -<Advance>->  DualWrite  @inv not {Diffs}.quiet    # stays until the diffs are quiet
  }
  ```

  A condition on a transition is not listed as an unchecked invariant: it says what
  the machine does, not a law a check could hold the design to. Two transitions
  from one state on one trigger with no condition on each stay ambiguous
  (`ambiguous-transition`).
- *A flow that runs only while a record is in a state.* Guard it on the owner's
  `.state`: `[Orders] ?> {Order}.state = Placed -> (Gateway) : charge({Order})`,
  `<LocalChange> ?> [Link].state != Offline -> [Sync]`. The forms are `= S`,
  `!= S`, `∈ {S, T}` and `∉ {S, T}`; a state's name is matched as a trigger's is,
  ignoring case.
- *An event raised only in certain states.* Guard the raise:
  `[Orders] ?> {Order}.state = Placed ~> <Paid>`.

The checks read these conditions against the machine the glyph owns, wherever they
are written (a `?>` guard, a transition's `@inv`, any other `@inv`, a loop's
condition). `guard-state-unknown` (SGC149) reports a condition that names a state
the machine does not have. `guarded-event-dropped` (SGC140) reports a guarded raise
of an event that drives the machine, when the guard lets through a state where no
transition takes that event; narrow the guard, or give that state a transition (a
self-loop to ignore the event on purpose). Both are advisory, and neither judges a
glyph that owns no machine, a field other than `.state`, or a value that is no
plain name. A run does not decide a `?>` by the machine's state: a guard is taken
or not as the scenario says, as every `?>` is.

A guard's data glyph is the condition, not a step of the path. The flow on from
it, on the guard's line, is the guard's caller's: in
`[Orders] ?> {Order}.state = Placed -> (Gateway) : charge({Order})` the call is
`[Orders]`'s. A run takes it as a step of `[Orders]`, only where the scenario
takes the guard; the checks judge it as the same call written with no guard (its
failure travels to `[Orders]`'s caller, a `!>` under the line guards the call);
the export writes it as the call `[Orders] -> (Gateway)`. `{Order}` runs nothing
of that line, so an event narrowed to it (`<expire> -> {Order}`) does not charge.
After a chain of guards (`[A] ?> {X}.f ?> {Y}.g -> [B]`) the flow is the first
source's and runs where every guard is taken. Only a data glyph is read so: a
component after `?>` is a hop (`[A] ?> [B] -> [C]` is `[A]` to `[B]`, then
`[B]` to `[C]`).

### Loops

```
loop @each x of {Xs}  { ... }    # for-each
loop @while cond      { ... }    # pre-check
loop @until cond      { ... }    # post-check
loop @times N         { ... }    # counted
```

The loop modifiers (`@each`/`@while`/`@until`/`@times`) are loop-only in the core
language: a bare `@each` with no `loop` host is rejected. (A dialect may give
`@each` a further host — see "Dialects".)

### Parallel execution

```
parallel @all  { ... }    # wait for all, fail if any fails
parallel @any  { ... }    # race, first wins, cancel rest
parallel @none { ... }    # fire-and-forget all
parallel @gather { ... }  # wait for all whatever fails, then fail once if any did
```

`@all` stops at the first failure and cancels the rest. `@gather` cuts nothing
short: every member runs to its end, and the block fails once, after the last, when
any of them failed. Use it where every failure is wanted (validation that reports
each problem, not the first). Its `!>` route goes after the closing `}`, as any
block's does.

Use `parallel` blocks when each branch has internal structure. For single-destination fan-out, inline `&` / `&?` is sufficient.

### Branching

Inline conditional: `?>`. Labeled branches:

```
branch on {Request}.kind {
  read  => [Reader]  -> |DB|
  write => [Writer]  -> |DB| -> |WAL|
  admin => [AdminSvc] @cap(admin)
  _     => <Rejected>               # default / fallthrough
}
```

A branch on a field (`branch on {X}.f { … }`, or a branch whose header names no
glyph) decides where it is written, in the order the lines are written:

- placed between two flows of one source, it runs after the flows above it and
  before the ones below it;
- otherwise it decides in the body of the part that has its subject: the source
  of the last flow written before it that gives the subject (carries `{X}` in its
  payload or op arguments, returns `{X}`, or flows into `{X}`) and reaches the
  branch's owner (its source or target is an arm's entry). It runs right after
  that flow, in that flow's episode, and is then no entry of its unit. With no
  such flow the branch is an entry of its unit, as before.

An arm's entry that has work of its own written before the branch stays an entry
of its unit. An arm's call is a call like any other: the callee runs its
expansion, its body and its branches in its own unit (so a failure there is
routed as anywhere else), then its own part of the arm; the arm's entry runs only
its part of the arm. This holds for `->`, `~>` and gates alike, in a run and in
the failure routes the checks read.

In `[Run] := { [Orch] -> [Plan] : next({Job}) => {Job}`, then `branch on
{Job}.mode { run => [Orch] -> [Builders] : assign({Job}) => {Done} … } }`, the
branch decides in `[Orch]` right after `[Plan]` returns `{Job}`, and the `run`
arm's call enters `[Builders]`'s own expansion like any call.

### Recursion

Self-arrows or self-referential aliases:

```
walk := [Node] -> walk(.children)
[Tree.walk] -> [Tree.walk] : child
```

A self-arrow (or an alias whose body calls its own name) is a recursive call. Sigil
does not describe the recursion's base case — that is the callee's internals (see
"What Sigil deliberately doesn't do"). A design **may** state a bound on it, as an
invariant on a node of the recursion: `@inv depth <= N` (how deep it can go) or
`@inv terminates` (it ends, without a number). Stating one is optional; recursion
without one is still valid.

```
#!sketch
[Doc.walk] -> [Doc.walk] : child
[Doc.walk] @inv depth <= 32
```

A stated bound does not change how a design is run: a consumer that runs it bounds
the depth itself (`sigil view --sim` stops at depth 3 and logs a base case).

---

## Streams, generators, backpressure

A stream is a sequence of elements over time: `*<X>` (events) or `*{X}` (data). The `*` prefix denotes multiplicity.

```
[Source]    => *<Event>              # generator
*<Event>    -> [Filter] => *<Event>  # stream transform
*<Event>    -> [Consumer]            # sink
```

**Backpressure and boundedness.** `^` is the cap/ceiling operator on streams. The `@policy` suffix attaches *to the bound* — it describes overflow behavior, not general stream semantics:

| Notation        | Meaning                                     |
| --------------- | ------------------------------------------- |
| `*<X>`          | unbounded stream                            |
| `*<X>^N`        | bounded at N, default policy (block/backpressure) |
| `*<X>^N@drop`   | bounded, drop oldest on overflow            |
| `*<X>^N@latest` | bounded, keep only latest on overflow       |
| `*<X>^N@err`    | bounded, raise on overflow                  |

`*<X>` (stream) is distinct from `*>` (broadcast fan-out) and `×N` (static cardinality). A stream is temporal; fan-out is topological; cardinality is quantity.

**Failures stop at the consumer.** A stream decouples its producer from its
consumers: nothing awaits an element once it is in the stream, so a consumer's
failure stops at that consumer and never fails the producer upstream (the same holds
behind a `~>` send). Route it where it happens. In Example 4 a failing `|Warehouse|`
fires the `!> |DLQ|` under the `*>` line, and `[Ingest]` goes on producing.

**Store kinds.** The same prefixes classify a **store**: a bare `|X|` or mutable
`~|X|` is a **scalar** store (one held value), and `*|X|` is a **stream** store (a
sequence that accumulates over time). The kind is what decides how concurrent
writes resolve (see "Permission graph → Cardinality decides single-owner vs
shared").

---

## Abstraction & zoom

`[X] := { ... }` defines an expansion for `X` that can be read separately. Top-level stays legible; zoom is opt-in.

```
--- L1: System ---
(Client) -> [Gateway] -> [Core] -> |DB|

--- L2: [Core] ---
[Core] := {
  [Router]   -> [Handler]×N
  [Handler] <-> |Cache|
  [Handler]  -> |DB|
  [Handler]  ~> <AuditEvt> -> |Log|
}

--- L3: [Handler] ---
[Handler] := {
  ingress := {Req} => {Ctx}
  process := {Ctx} => {Resp} / {Err}
  egress  := {Resp} -> (Client)
}
```

Any entity can be expanded later; an entity without an expansion is a leaf. Deeper sections go **below** shallower ones — general-to-specific top-down.

The levels describe one system, not two: above, `[Core] -> |DB|` is the summary of `[Handler] -> |DB|` inside `[Core] := { … }` — one write read at two levels (the simulator runs the detail, once). A glyph is the same entity at every level, so a node with no flows of its own where it is reached does what it does where its flows are written.

An expansion's member that reaches a part of an outer level is a dependency the outer level should state: `[App] -> [Data]` inside `[Core] := { … }` wants a link between `[Core]` and `[Data]` above (the check `expansion-escape`, SGC172, asks for it). The check reads membership, not mentions: a part declared inside a unit (a line of its own, a modifier line, a flow it starts, a tree) stays that unit's even when an outer level also reaches it, and a link stated between anything that encloses one end and anything that encloses the other connects them (`[Draw] -> [Core]` covers a member of Draw's `[Paint]` calling Core's `[Buffer]`). The price: a member that also acts at the top level (starts a flow there) is still read as its holder's.

### Data shapes

A data glyph's expansion is its **shape**: the names of its fields,
`{Doc} := { path, text, note?, {Meta} }`. Write the shape of data that other parts
read, so a change to it reaches them (see "Ready to export"; Example 7 below has a
whole document).

- A **field** is a bare name (`path`). Fields go on one line separated by commas, or
  one or more to a line; the two read the same. `{S} := {a, b: {X}}` and
  `{S} := { a, b: {X} }` are the same shape: the body is a shape whatever the
  whitespace. A one-line data definition whose right-hand side is one `{…}` group
  (optionally followed by `@` modifiers) is its shape, and a field line with several
  `name: {Glyph}` fields is never read as a flow payload.
- `?` after a name marks the field optional (`note?`).
- A data glyph names a **nested shape**: alone (`{Meta}`, a field named after it),
  or after a name (`tags: {Tag}`). Either may be optional (`tags?: {Tag}` or
  `{Meta}?`). A nested glyph with no shape of its own is still a field; its shape is
  just not written.
- A field is **never a node**, whichever way it is written: a shape is data about
  the data, not a part. A glyph a shape names only in its fields is drawn nowhere
  and exports as no component; write it in a flow, or give it a shape of its own,
  to make it one.
- A field may list its **cases**, the closed set of names it takes:
  `status: hit / miss` (two or more names, `/` between). The cases are names, as
  the field is. A `branch on {X}.status` is then held to them (below).
- There are **no types**, no defaults and no values: a shape says which fields the
  data has, and at most which names one of them takes, not what they hold. Say
  more in a comment.
- A flow written inside the shape is drawn as usual and adds no field. A line inside
  a control block in a shape is no field either.

A data expansion describes the data, not a unit of the design: an export makes no
system of it, and `{Doc}` stays a component. The shape declares `{Doc}` where it is
written: the data lives at that level (see "Ready to export"). Only a data expansion has fields: bare names in a service's expansion, or at
the top level, are dropped.

Lint checks the fields and where they are written:

- **SGL191** (warn): a bare name outside a data expansion. The parser drops it. A
  field belongs in its data's shape, and a part is a glyph.
- **SGL192** (error): a field written twice in one shape (`{ path, text, path? }`).
  The same name in two shapes is fine.
- **SGL193** (warn): a line in a shape that is neither fields nor a flow (`a b`,
  `x: y`, `rows: {Row} more`). The parser drops it.
- **SGL194** (warn): a `{X}.f` that names no field of X's shape, wherever it is
  written (a flow, a `?>` guard, a `branch on`, a loop's condition, an `@inv`).
  Every expansion of X counts together, a nested field is judged by its first
  name (`{Doc}.Meta.path` by `Meta`), and a glyph that owns a `state` block also
  reads `.state`. A glyph with no shape is not judged.

### Sums

A one-line data definition whose right-hand side is data glyphs with `/` between is
a **sum**: the data is one of those shapes.

```
#!sketch
{Placed}    := { order_id, lines }
{Cancelled} := { order_id, reason }
{Event}     := {Placed} / {Cancelled}
{Entry}     := { status: hit / miss, link? }

branch on {Event} {
  Placed    => [Orders] -> |Open| : add({Event})
  Cancelled => [Orders] -> |Open| : remove({Event})
}
```

A `branch on` a sum, or on a field that lists its cases, has an arm for each case
or a `_` arm for the rest. The check `branch-not-exhaustive` (SGC182, advisory)
names the cases no arm takes. A branch on anything else is not judged.

### Conversions

`{A} => {B}` between two data glyphs says an A can be turned into a B. It is a
statement about the two shapes, not work: it places no component, nothing has to
reach it, and who performs it is a call as before
(`[Api] -> [Codec] : toV2({OrderV1}) => {OrderV2}`). A conversion that can fail is
written on that call, with its `!>`.

```
#!sketch
{User}    := { id, email, name, {Prefs}? }
{UserRow} := { id, email, name, prefs_json?, updated_at }
{Card}    := { id, name }
{Kelvin}  := { degrees }
{Celsius} := { degrees }

{User}    => {UserRow} @inv lossless        # every User survives being stored
{User}    => {Card}    @inv drops(email, Prefs)
{Celsius} <=> {Kelvin}                      # the same information, both ways
```

| Written | Means |
| --- | --- |
| `{A} <=> {B}` | the same information; each converts to the other and both round trips return the original |
| `{A} => {B} @inv lossless` | nothing of A is lost in B: converting back returns the original. A fits inside B |
| `{A} => {B} @inv drops(f, …)` | one way: these fields of A are gone |
| `{A} => {B}` | a conversion that says nothing about what it keeps |

`<=>` joins two data glyphs only (lint SGL200, error, anywhere else: a call and its
reply is `<->`). Where both shapes are written, the checks compare their field
names:

- **`conversion-loss-unstated`** (SGC181, advisory): A has a field B does not, and
  the conversion says neither `lossless` nor `drops(…)` naming it. Write
  `drops(…)` for what is gone, `lossless` when B carries it under another name.
- `drops(f)` naming a field B still has is `inv-contradicted`; naming what is no
  field of A, or `lossless` / `drops(…)` on a line with no conversion, is
  `inv-dangling`.

`lossless` on a conversion written this way is taken as stated: with fields renamed
or split between the two shapes no comparison of names can refute it, so it still
wants its round-trip test in code.

A conversion may carry a body that says where the fields go that the two shapes do
not share by name:

```
#!sketch
{OrderV1} := { id, name, total, note? }
{OrderV2} := { id, given_name, family_name, amount, currency }

{OrderV1} => {OrderV2} {
  name  => given_name, family_name     # split
  total => amount                      # renamed
  _     => currency                    # no source: a default is needed
} @inv drops(note)
```

Each line is `fields => fields`: the fields of A on the left, the fields of B they
go to on the right, comma-separated, written as a shape writes them (a name, or a
glyph alone for a field named after it). Several on the left merge
(`first, last => full_name`). `_` on the left, as in a `branch on` arm, stands for
"nothing": the fields on the right have no source. A field of the same name in both
shapes needs no line, and a field that goes nowhere is `drops(…)`, not a line. The
body is names only and draws nothing: every view and the Mermaid export show the
conversion as they do without it. The conversion's modifiers go before the `{` or
after the `}`. `<=>` takes a body too. A line that is no mapping is lint
**SGL201** (error): nothing is read from it.

With a body the conversion has said where its fields go, so the checks hold it to
that (still only where both shapes are written):

- a field a line names on the left is not lost: `conversion-loss-unstated` asks only
  about the fields left over, and asks under `<=>` too;
- `lossless` is `inv-contradicted` when a field of A is not in B by name, is on the
  left of no line, and is in no `drops(…)`;
- **`conversion-unsourced-field`** (SGC183, hint): a field B requires (no `?`) that
  A does not have by name and no line has on its right. Name its source, write
  `_ => field` when there is none, or mark the field optional. A conversion with no
  body is not asked: a target that holds more than its source is the usual case.

---

## Composition trees

Flows say how things **talk**. A composition tree says what things are **made of**:
which parts a component contains, which components an entity carries, what it
spawns. The two are orthogonal and live in the same document — the tree is the
hierarchy, the flows are a DAG wired across it.

A tree hangs under a parent glyph. Each child line starts with a **branch marker**
`\-` followed by a **relation**, and indentation gives depth:

```
#!sketch
[Ship]
    \-& {Transform}
    \-& {Health}
    \-*-> [Bullet]
        \-& {Transform}
        \-& {Damage}
[Asteroid]
    \-& {Transform}
    \-{shattered}-? [Shard]

[Physics] -> {Transform}
{Damage}  -> [Combat] -> {Health}
```

### Relations

A branch carries exactly one relation, from this closed set:

| Relation | Reads as | Meaning | Example |
| --- | --- | --- | --- |
| `\->` | contains | a part owned by the parent (the default relation) | `[Cluster]` `\-> [Api]` |
| `\-&` | has | a component or mixin carried by the parent | `[Ship]` `\-& {Health}` |
| `\-?` | when | present only while a condition holds | `\-{shattered}-? [Shard]` |
| `\-$` | from data | children produced from data at run time (an unbounded or not-yet-known set) | `\-{rows}-$ [Row]` |
| `\-@` | attached | wired into the parent at run time rather than authored in place (a sidecar, a plugin) | `\-@ [Tracer]` |
| `\-!` | alerts when | a monitor, alarm or assertion on the parent, active while a condition holds | `\-{lagging}-! <LagAlarm>` |
| `\-=` | gathers | the children's results are reduced back into the parent (scatter/gather, fork-join) | `\-*-= [ShardQuery]` |
| `\-_` | one of | exactly one sibling in the `_` group is active at a time (active/standby, blue/green, a strategy) | `\-_ [PrimaryPsp]` |

Three prefixes refine a relation. Each ends in `-`, so the relation always follows
a dash:

- **`*-`** marks spawned *instances*, many and created at run time
  (`\-*-> [Bullet]` — the ship creates bullets). A bare `\-*` means "spawns" with the
  default relation. It combines with any relation: `\-*-= [ShardQuery]` spawns
  shard queries and gathers their results.
- **`(N)-`** is a **weight**: a relative share among siblings (traffic split,
  capacity, priority). `\-(3)-> [ZoneA]` next to `\-(1)-> [ZoneB]` is a 3:1 split.
  It is not a count.
- **`{cond}-`** names the condition or data source the branch depends on
  (`\-{shattered}-?`, `\-{rows}-$`, `\-{lagging}-!`). The name is a plain identifier
  (letters, digits, `_`, `-`); write `{lagging}-!`, not `{lag>5s}-!`.

`(N)-` and `{cond}-` are alternatives: a branch carries at most one of them, after
an optional `*-`. A count stays the ordinary cardinality token on the child's line
(`\-*-> [Bullet] ×N`). A child may carry flows on its own line
(`\-> [Router] -> [Handler]`); a child written on the parent's line
(`[Log] \-& {Scrollable}`) is an inline branch.

**Semantics.**

- The tree is structure, not traffic: branches add no flow edges. Wiring stays in
  ordinary flow lines, which may connect any nodes in the tree, at any depth.
- The same name under several parents is the **same kind** of thing composed into
  each of them (`{Transform}` on both the ship and the bullet). A flow that names
  it applies to every occurrence — exactly how a system in an entity-component-system
  design touches every entity that has the component. A qualified path narrows that
  (next section).
- A part exists **once per instance** of its parent. Under `[Phone]×N`, a
  `\-> |Local|` is one list on each phone, and a `\-> [Replica]` is one replica on
  each: N of them in all, without a `×N` of their own. A store written outside
  every tree exists once for the whole design, whatever the counts of the
  components that use it (see "One per instance" below).
- `X := { … }` and composition trees are complementary: `:=` zooms into how a
  component *works* (its internal flows); a composition tree states what it
  *consists of*. A document can use both; viewers nest expansions under their node.
- Branch markers are recognised only at the start of a line or right after a
  parent glyph (and after a line's leading branch) — `\-` inside prose, a comment,
  a string or a payload is just text, and lint judges only the markers the tree
  reads.

**Where it fits.** Entity-component-system designs (entities → components, prefabs →
spawned instances, systems wired to components), UI component trees, deployment
topology (region → cluster → service), fan-out/fan-in services, failover pairs,
organisational structure, document or scene graphs — anything that is both a
hierarchy and a network.

### One per instance

A count on a component (`[Phone]×N`, a generic role, a spawned `\-*-> [Bullet]`)
says there are many of it. The tree says what each one has. Write a store under the
component and every instance has its own; write it outside the tree and all of them
use the one.

```
#!sketch
[Phone]×N
    \-> [Replica]
    \-> |Local|                     # one list per phone
    \-> |Outbox|                    # one outbox per phone
[Replica] -> |Local|  : merge({Op})
[Replica] -> |Outbox| : append({Op})
[Replica] -> [Server] : sync({Batch}) => {Batch}
[Server]  -> |Master| : merge({Op})  # one master, reached by every phone
```

The checks that ask whether two writes can meet (`race`, `lost-update`) read it:

- **A part of a component that has instances runs once in each**, so what it calls
  outside its parent is called by all of them at once: `[Server]` above is asked how
  writes to `|Master|` are resolved.
- **The parent's count does not make an instance's own parts contend for the
  instance's own store.** N phones are N lists, so `[Replica]` is not asked about
  `|Local|` on that account.
- **What happens inside one instance is still judged.** Two arrivals that reach the
  same store on one phone, a part with a count of its own (`\-> [Worker]×3`), or
  many callers of one instance (`(Member)×N -> [Replica]`) are concurrent as
  before.
- **A writer from outside the parent reaches every instance's store** and is judged
  as before.

A finding says which of these it read. A store with a home is named with it
(`|Local| (one per [Phone])`), and a writer asked about only because it runs in
every instance says so: "it can run concurrently with itself (once in each
`[Phone]`)", or "(reached from `[Replica]`, once in each `[Phone]`)" for something
a part calls.

A store written under two different parents is one kind of store in each of them
(above); the checks then read it as they did before, as one store.

### Qualified paths

A bare name in a flow means **every occurrence** of it. To reach only some
occurrences, write a **path**: glyphs joined by `/` with no spaces around it.

```
#!sketch
[Ship]
    \-& {Transform}
    \-*-> [Bullet]
        \-& {Transform}

[Physics] -> {Transform}              # every Transform: the ship's and each bullet's
[Homing]  -> [Bullet]/{Transform}     # only the Transform directly under a Bullet
```

- Each `/` is a **direct parent → child step** in the tree.
- A path matches as a **suffix** of an occurrence's ancestor chain.
  `[Bullet]/{Transform}` matches a Transform directly under any Bullet, wherever that
  Bullet sits; `[Ship]/[Bullet]/{Transform}` is fully qualified.
- A path may be a flow's source or its destination.
- `/` with spaces around it keeps its old meaning, alternatives:
  `process := {Ctx} => {Resp} / {Err}`.

Lint `SGL112` (warning): a path that matches no occurrence in the document.

### Rendering composition

**Terminal.** `sigil view FILE --tree` draws the tree as an outline and each flow as a
lane beside it (`●` marks a lane's source, `◀` each target; a lane crossing another
row hops over it). A flow to a bare name taps every occurrence; a path flow taps only
the occurrences it matches. An opened `X := { … }` expansion's members hang off dotted
rails (`├┄┄ [Router]`), apart from a branch's solid `├──`; a run of `\-_` one-of
siblings is joined by a brace (`⎫ … ⎭`) after their labels. The default graph view
and the flow view (`--flow`, a call graph read left to right) show the flows alone.

**Mermaid.** `sigil export FILE --mermaid` draws composition by default:

- **Subgraphs** (the default). A parent with branches becomes a `subgraph`, and every
  occurrence is its own node, so the ship's `{Transform}` and the bullet's
  `{Transform}` are two boxes. A flow to a bare name fans out to every occurrence; a
  path flow reaches only the matching ones. A parent that also has a `:=` expansion
  keeps it as a nested "internals" subgraph.
- **`--composition edges`**: one node per name, with a dotted edge from parent to
  child labelled with the relation word (`contains`, `has`, `spawns`, `when`, …).
- **`--composition none`**: no composition, only flows.

A dialect may change the default (see "Dialects").

Lint: `SGL110` a malformed branch or an unknown relation; `SGL111` a branch with no
parent above it; `SGL112` a path that matches nothing. A dialect may add relations
(for example layout relations for a UI host).

---

## Invariants, capabilities, resource ownership

**Invariants** — claims that must hold at the point they appear:
```
|UserDB| @inv unique:email
[Payment] @inv idempotent(transaction_id)
{User}.age @inv >= 0
```

`@inv` takes a free expression, and any expression stays valid. **Recognised
invariants** are the short list of heads a checker can test against the wiring — one
form per risk. Where an existing modifier already says the same thing, write that
instead (last column).

| Invariant | States that | Prefer instead, when it fits |
| --- | --- | --- |
| `idempotent(key)` | a repeat (on `key`) has no further effect | — |
| `dedup(key)` | the channel drops duplicates | — |
| `atomic(x, …)` | these effects commit together | — |
| `ordered(key)` | arrivals keep their order (per key) | — |
| `serialised(\|S\|)` | writes to `S` are applied one at a time | `@owns \|S\|`, a single `@write(…)` |
| `cas(field)` | writes compare-and-set on a version | — |
| `immutable` | written once, never changed | — |
| `depth <= N` | a recursion goes at most `N` deep | — |
| `hops <= N` | a message cycle takes at most `N` hops | — |
| `terminates` | a loop or recursion ends | `@times N`, `@each`, a `?>` exit |
| `retention(t)` | stored items expire after `t` | — |
| `lock-order(\|A\| < \|B\|)` | stores are always acquired in this order | — |
| `layers(a > b > c)` | the order of `@loc` tiers (calls go downward) | — |
| `retry-budget(p)` | retries are capped at a share `p` of traffic | — |
| `limit(N)` | a data result is capped (a page size) | `^N` on a stream result |
| `concurrency <= N` | at most `N` spawned tasks at once | `×N` on the child, `^N` upstream |
| `consistent(model)`, `consistent(model, lag<t)` | the read model a reader accepts; with `lag<t`, the most a store may be behind what it copies | — |
| `pure` | the same input gives the same output and nothing else happens | — |
| `derived(\|S\|, …)` | everything in this store can be recomputed from the named stores | — |
| `commutative` | writes to this store give the same result in any order | — |
| `convergent` | any order, any number of repeats: replicas that saw the same writes agree | — |
| `unique(field, …)` | no two items share the field (or the combination) | — |
| `monotonic(field)` | the field only grows | — |
| `lossless` | a conversion loses nothing (see "Conversions") | `<=>`, when it holds both ways |
| `drops(field, …)` | a conversion forgets exactly these fields | — |
| `agrees([A], [B], …)` | the named components give the same answer for the same input | — |
| `inverse(a, b)` | `b` undoes `a`: two ops, or two events a machine moves on | `{A} <=> {B}`, for two shapes |
| `ranks(a < b < c)` | whoever may do a thing, everyone ranked above may too (lowest first) | `layers(…)`, for `@loc` tiers |

Other risks already have notation and get no `@inv` head: a bound (`^N`), a rate or
latency (`@sla`), ownership (`@owns`, `@write(…)`), a time bound (`@timeout`,
`@deadline`), a handled failure (`!>`, `@fallback`), an exit (`?>`), a terminal
state (`$`), a reply (`=>`), and "ignored on purpose" (the self-loop `S -<T>-> S`).
Anything else written after `@inv` (`sorted`, `>= 0`) is a claim for readers
that tools list as unchecked. The one exception is a condition on a transition
(`Open -<pay>-> Settled @inv {Bill}.full`), which is the transition's guard and is
not listed (see "Only in certain states").

**How stale a copy may be** (RFC 0008). `consistent(…)` on a store takes one more
argument, `lag<t` (or `lag<=t`): the store is at most `t` behind what it copies.
`|Totals| @inv consistent(eventual, lag<5s)` reads "totals are at most five seconds
behind"; `consistent(lag<5s)` alone says the same. It answers what
`consistent(eventual)` answers (`stale-read`, `stale-derived-read`), and the check
holds it against the times the design states on what fills the store
(`lag-bound-unmet`, advisory): a write into the store whose worst case is above the
bound (its attempts × its `@timeout`, plus the waits between them, cut to its
`@deadline`), and a writer whose `@sla` declares a percentile above it. A write
that states no `@timeout` or `@deadline` is not judged, and neither is a read, a
`!>` route into the store, or a bound written on a component or a call (taken as
stated). A bound that is no positive duration (`lag<soon`) is `inv-contradicted`.
`@sla` stays the latency of a call; `lag` is the age of data.

**What the last eleven state, and what reads them** (RFC 0004):

- `pure` goes on a component, or on one call. A call to a pure component has no
  effect: nothing has to undo it when a later step fails, and it may be retried
  with no key. The check holds a component's claim against its own work: a store
  write, a host `op` that is no read, an emitted event, a `~>` send, or a call to
  something that has one contradicts it (`inv-contradicted`).
- `derived(|S|, …)` goes on a store that is a copy or a view (a cache, a read
  model, a totals table). A write to it leaves nothing to undo when a later step
  fails: it can be rebuilt. The check asks that it name a source, that no actor
  writes it directly, and that every writer is reached by data from a source.
  A component that writes a source and then, in the same episode, reads the
  derived store that another component keeps may not see its own write
  (`stale-derived-read`, a hint). `@inv consistent(read-your-writes)` or
  `consistent(eventual)` on the derived store or the reader answers it. Nothing
  is asked when the reader keeps the store itself, calls its keeper before it
  reads, or no writer of the store is drawn.
- `commutative` and `convergent` go on a store with several writers, and answer
  the question `serialised`, `cas` and `ordered` answer, the other way: no order
  is needed. `convergent` also says a repeat is harmless, so it answers what
  `idempotent(key)` and `dedup(key)` answer, with no key, and it states how a
  machine's out-of-order arrivals resolve. A write that overwrites the store with
  a carried value (`: ${x}`) contradicts either; arithmetic over the store's own
  state (`${state.n} + 1`) contradicts `convergent`, since a repeat counts twice.
- `unique(field)` and `monotonic(field)` name a field of the items a store holds
  or of a record (`unique:field` reads the same). `unique` on a record that owns
  a machine says each record has a machine of its own (see "One machine per
  record"). `monotonic` on a machine's owner
  or its events states how out-of-order arrivals resolve: by a field that only
  grows.
- `agrees([A], [B], …)` names two or more components and may be written on any
  line (on one of them, or on what chooses between them). It states that they
  can stand in for each other: an old and a new implementation during a
  migration, a dry run and the real one, the plug-ins behind one role. A
  component is named by its glyph, or bare as in a `@write(…)` list. Stores and
  shapes are not compared this way: `derived(…)` says one store is computed from
  another, and `{A} <=> {B}` that two shapes hold the same. The check compares
  what is written: for an op both components are called with, the data glyphs
  they are called with, and the data glyphs they return. Where both write data
  and no shape on one side is one on the other, or related to it by a conversion,
  a sum or a field that holds it, the claim is contradicted
  (`inv-contradicted`); declaring the conversion (`{Old} => {New}`) answers it.
  Ops only one of them has, and data left unwritten, are not compared. A name
  that is no component the design draws, or fewer than two components, is
  `inv-dangling`. It answers no other rule: that two components agree is a
  property to test, and the claim marks the pair that needs the test.
- `inverse(a, b)` names what is done and then what undoes it, and may be written
  on any line. Two ops are named bare, as calls write them
  (`@inv inverse(apply, undo)`); two events by glyph or bare
  (`@inv inverse(<Advance>, <Retreat>)`). A name that is no op a call is written
  with and no event, a component, store or shape, or anything but two arguments
  is `inv-dangling`. Two ops are taken as stated: what an op undoes is its effect,
  which no call writes. Two events are read against each machine that names both:
  for every move `S -<a>-> T` between two named states, some `<b>` transition out
  of `T` returns to `S` or ends the machine. Where `<b>` leads elsewhere, or `T`
  drops it, the claim is contradicted (`inv-contradicted`); the transition
  `T -<b>-> S` answers it. Moves out of `+` or `_`, moves into `$` and self-loops
  are not judged. It answers no other rule: an undo that exists is not a route
  that calls it, so a step that can fail after an effect still needs its `!>`.
- `ranks(a < b < c)` orders roles, lowest first, and may be written on any line:
  whoever may do a thing, everyone ranked above may do it too. Several chains,
  comma-separated, give an order that is not a single line
  (`ranks(Viewer < Admin, Auditor < Admin)`). A role is a principal of the
  permission graph, named bare as a `@write(…)` list names it or by its glyph
  (`[Editor]`, `(Admin)`), or a case a field lists
  (`role: viewer / editor / admin`, for roles that are data). A name that is
  neither, a store, shape or event, or an order of fewer than two names is
  `inv-dangling`. For principals the check reads the stores' lists: where
  `@read(…)` or `@write(…)` names a principal, each one ranked above must have
  that access too, by the list, a `@borrow`, `@owns`, or a flow it draws; if not,
  the claim is contradicted (`inv-contradicted`), and adding the name to the list
  answers it. Reading and writing are judged apart. A name ranked above itself is
  contradicted too. Cases are ordered and taken as stated: no list names them. It
  answers no other rule.
- A key or field these heads and `idempotent`, `dedup`, `ordered`, `cas` name
  that is one edit away from a field of the data on its line, and is none of its
  fields, is reported as a likely typo (`inv-key-unknown`, a hint).

**SLAs and timing:**
```
[API] @sla(p99<100ms, avail>99.95%)
[Worker] -> run() @timeout(30s)
[Retry]  @after(exp-backoff, cap=1min)
```

**Call resilience — `@timeout` · `×N` · `@fallback`.** A call (an op invocation,
an external `op` reach, a request to an actor) describes its **error policy** with
three composable modifiers:

| Modifier        | Meaning on a call                                          |
| --------------- | ---------------------------------------------------------- |
| `@timeout(t)`   | bound one attempt — exceed `t` ⇒ the attempt is an error   |
| `×N`            | **retry count** — re-attempt up to `N` times on error      |
| `@fallback(x)`  | on **final** failure (retries exhausted / timeout), yield `x` instead of failing the call |

`@fallback`'s argument `x` is the recovery payload — a **value** (`@fallback("")`),
a **`${ref}`**, or an **op-call** (`@fallback(default())`). The three compose into
one policy and read left-to-right:

```
[Judge] -> [Scorer] : score({Draft})  @timeout(30s) ×3 @fallback(0)
#   one attempt ≤ 30s; up to 3 retries; on final failure yield 0 instead of erroring
[Svc] -> [Web] : op http.get(${url})  @timeout(5s) @fallback(${cache})
```

**Where `×N` sits decides what it means.** The same token is a retry count or a
cardinality, and its place says which:

- trailing a call's payload (`: charge({Order}) ×3`) — **retries** of that call;
- glued to a glyph (`[App]×3`, `(User)×N`) or on a node's own line — **cardinality**:
  that many instances, never a retry. An actor with a cardinality is that many
  concurrent callers; a plain `(User)` is one caller, whose requests come one after
  another;
- trailing a flow with no payload (`[Api] -> [Shard] ×4`) — read as cardinality of
  the destination; lint notes it (SGL187) and suggests the glued `[Shard]×4`.

A store that each instance has for itself is written under the component in a
composition tree ("One per instance"); a store written anywhere else is shared by
all of them.

```
#!sketch
(User)×N -> [Api] : submit({Form})
[Api] -> [Billing]×2 : charge({Order}) ×3 @timeout(2s)
#   many concurrent users; two billing instances; each charge retried up to 3 times
```

`@deadline(t)` bounds the **whole** call — every attempt and the waits between
them; past it the call has finally failed (and yields its `@fallback`, if any).

This is **distinct** from the `!>` error *path* (which routes a failure to
another flow) and `@after` (a backoff schedule): `@timeout`/`×N`/`@fallback`
declare the **per-call resilience policy**, which a consumer maps onto its
target's error-handling mechanism.

The two compose. A `!>` under a call that has a `@fallback` still fires when the
call finally fails — "notify, then yield": the route runs, then the call returns its
fallback instead of failing. So degrading and alerting needs no extra notation:

```
#!sketch
[Search] -> [Ranker] : rank({Hits})  @timeout(200ms) @fallback(${hits})
  !> <RankerDegraded>
```

A route under a call with no fallback still means "fail, and route the failure".

A `!>` under a fan-out or join line (`*> |A| & |B|`, `-> [A] & [B]`) guards each
awaited member: when one member fails, the route fires. A failure does not cross an
unawaited hop (a `~>` send, a stream): it stops at the receiver, which routes it
itself (see "Streams, generators, backpressure").

**Capabilities:**
```
[User]   -> |UserDB|   @cap(read)
[Admin]  -> |UserDB|   @cap(read,write)
[AuthSvc]              @grants(session)
|PaymentDB|            @requires(write,pci)
```

**Resource ownership** — block-scoped acquire/release:
```
[Handler] @owns |Conn| {
  [Handler] -> |Conn| : query => {Rows}
}   # |Conn| released at block exit
```

---

## Modes

```
#!spec       # final — binds whoever builds it; complete and decided, holes are errors;
             # not a claim that the system exists or was tested
#!sketch     # partial — holes allowed, defaults assumed
#!craft      # work-in-progress — collaborative authoring, holes expected,
             # agent actively surfaces gaps and proposes structure
```

Mode declaration goes on the first non-empty line of the document. A document moves craft → sketch → spec in place, as one file. It becomes a sketch when its shape is agreed and lint is clean, and a spec when it has no holes, passes `sigil check --mode spec --export`, and its author calls it final; its mode line then names the language version ("Language version", below) (the export gate; `sigil export FILE --out DIR --dry-run` on a sketch lists what still blocks it). Craft is a process mode, not a resting state. An outside fact the design relies on but nobody has checked is declared as the design's claim and marked `# unverified: …`; it does not block promotion.

### Language version

The mode line may name the version of this language the document is written for:
the mode word, a space, two numbers.

```
#!spec 0.8
```

The language version is the first two numbers of sigil's own version (`sigil
--version` `0.8.1` reads language `0.8`). A change to the language moves the second
number; a change to the tools alone moves the third and leaves every document
reading the same.

- **No version.** A sketch or craft document may leave it out. It is then read as
  the installed language and follows its updates: `sigil lint` and `sigil check`
  say so in one line beside their summary, which is no diagnostic and moves no exit
  code.
- **A spec names its version.** A `#!spec` with none is lint SGL004 (warn), which
  gives the line to write, and `sigil export` refuses it: the export's manifest
  records the language it was compiled against. Promoting a document to spec writes
  the version.
- **A document newer than the tool** is lint SGL006: a warning that names both
  versions and says to update sigil, an error in `#!spec` (so the export refuses
  it).
- **A document older than the tool** reads as it always did and gets no diagnostic,
  unless a language release between the two changed how existing documents read.
  Then it is lint SGL007 (warn): re-check it, re-export it and write the new
  version. The changelog of such a release says what to re-check.
- **A version that is not two numbers** (`#!spec 0.8.1`, `#!spec v1`) is lint SGL005
  (error). Any other text after the mode word or the version is SGL001, as before.

### System kind (`#%`)

The line right after the mode line may say what kind of system the document
describes. The kind decides which groups of composition checks apply, so a design
is not asked to answer risks its kind cannot have:

```
#!spec 0.8
#% daemon
```

A kind is three choices. Each has a default, and a document with no `#%` line
is all three defaults (every check applies, as before):

| Choice | Word | Means | Turns off |
| --- | --- | --- | --- |
| shape | `service` (default) | serves requests from outside, under load | — |
| | `library` | called in-process by its user's code; no main loop of its own; errors return to the caller | entry, traffic |
| | `daemon` | runs until stopped; waiting idle is its normal state | ending |
| | `job` | runs once to completion (a CLI, a batch, a pipeline) | traffic |
| reach | `networked` (default) | parts talk across processes or machines: calls can hang, repeat, or arrive out of order | — |
| | `in-process` | one process; calls are function calls | network |
| concurrency | `concurrent` (default) | inputs may overlap | — |
| | `deterministic` | one input at a time, in order; the same input gives the same run | concurrency (and no overlap runs) |

Write only the words that differ from the defaults (`#% library deterministic`). The
line goes after the mode line and before the first statement (comment lines between
are fine), and it is no comment: no node's note, no title. Lint reports an unknown
word or two words for one choice (`SGL093`, error), a `#%` line it does not read
(`SGL094`), and a race (`parallel @any`, `&?`) in a `deterministic` system
(`SGL095`). State the kind the system has; never write one to quiet a finding.

**Limits on the `#%` line.** A word `name=N` on the same line is a simulator
limit, not a kind word and not a fact about the system (`iterations=2` does not say
a loop runs twice; it says how far the simulator reads): `#% daemon frames=300000
activations=80000`, or `#% frames=300000` alone. Lint SGL097 (info) notes a limit
written at its default (`iterations=2`): it changes nothing. The names are the
simulator's (`hop`, `iterations`, `depth`, `spawn`, `spawns`, `visits`,
`activations`, `stack`, `frames`, `scenarios`, `overlaps`, `pair_overlaps`,
`window`, and `budget` — the runs one `sigil check` exploration may make: deviation
combinations, state starts, overlap runs; default 2048; it bounds no run; the same
as `sigil check --budget N`; see `--limit` under
`sigil view` in [`docs/tools.md`](./docs/tools.md)) and N is at least 1. A design
that needs longer runs than the defaults says so once, in the document, so every
tool that runs it agrees: `sigil check`, the export gate, `sigil view` (`--sim`,
`--run`, `--once` and live) and `sigil frames draw` (so a host's pane runs them
with no flag) start from the document's limits; `--structure` runs nothing and
reads none. The order is: the defaults (`frames` and `activations` grown to the
document's size), then the document's limits as written (never scaled), then
`--limit NAME=N`, which wins whether it raises or lowers one. `check --json` says
where each limit came from (`limit_sources`: `default`, `scaled`, `document` or
`flag`). Lint reports an unknown name, a value below 1, a word that is not
`NAME=N` and a name written twice (`SGL096`, error); a run ignores a bad limit and
takes the first of a doubled one, and a bad limit blocks the export (lint must be
clean). A document may set a limit only up to a ceiling, so that opening someone
else's file cannot exhaust memory or the stack: `hop`, `iterations`, `spawns`,
`visits`, `scenarios`, `overlaps` and `window` 1000, `pair_overlaps` 100, `depth`
and `spawn` 64, `stack` 128, `frames` and `activations` 1,000,000, `budget`
100,000. A value above
its ceiling is a warning (`SGL096`) and a run takes the ceiling; `--limit` is your
own and may go higher. Write the limits the design's runs need, as the kind, to say what is true;
a run that is still cut is reported (SGC090) as before.

Each composition check (below) belongs to one group:

| Group | Off for | Rules |
| --- | --- | --- |
| global | — | SGC001–004, 090, 113, 121, 122, 132, 137, 140–143, 148, 149, 151, 161, 162, 167, 171, 172, 174, 176, 177, 181, 182, 201–203, 301–304, 307, 308, 401, 402, and every dialect rule |
| network | `in-process` | SGC101–104, 111, 112, 114, 135, 165, 206, 306 |
| concurrency | `deterministic` | SGC123, 131, 133, 134, 136, 173, 204, 205 |
| traffic | `library`, `job` | SGC163, 166 |
| ending | `daemon` | SGC144, 147, 152, 153 |
| entry | `library` | SGC145, 146, 175 |

A group the kind turns off does not run, and is never silent: the check's summary
names its rules ("4 rule(s) off for `#% daemon`: SGC144 SGC147 SGC152 SGC153"),
`--json` lists them under `kind`, `--rules` shows each rule's group, and
`--all-rules` runs them anyway. An acknowledgement of a rule the kind turned off is
reported unused (`SGC003`): the kind says it once, for the whole document.


---

## Checks

Lint asks whether a document is well formed; the **composition checks**
(`sigil check`, rules `SGCnnn`, [RFC 0003](./rfcs/0003-composition-checks.md)) ask
whether it says how its risks are handled — an external call with no `@timeout`, a
retry on a write with no idempotency, two writers on one store, a failure with no
route, an event nothing handles, a state machine that can get stuck. A finding never
forbids a shape; it names a risk the document leaves undeclared. A design that
declares its risks passes, however unusual its shape.

**Modes decide severity; tiers cap it.** There is no strictness switch beyond the
mode line. Each rule has a tier, because some principles are judgement calls:

| Tier | `#!sketch` | `#!craft` | `#!spec` |
| --- | --- | --- | --- |
| **binding** | info, hidden | warn, asked as a question | **error** |
| **advisory** | info, hidden | warn, asked as a question | warn |
| **hint** | not emitted | info, asked as a question | info |

In `#!craft` each finding is the question a reviewer would ask ("`charge` is retried
×3. Is it idempotent, and on what key?"); in `#!spec` it is a statement followed by
the declarations that would satisfy it. A finding built on a guess (a payload read
as a write, a name-based pairing) drops one tier and says what it guessed; a finding
whose every witness needs two or more simultaneous failures caps at warn. A fragment
with no mode line is checked as `#!sketch`.

**Running them.** `sigil check FILE` prints the findings in lint's format
(`severity:line:SGCnnn: rule-name: message`), exit 0 / 1 / 2 like lint.
`--mode sketch|craft|spec` checks as another mode; `--all` also prints the hidden
findings; `--k N` sets how many failures one simulated run combines (default 1 in
sketch and craft, 2 in spec); `--json` prints one object with each rule's tier, why
it matters, how to satisfy it, and the witness scenario; `--rules` lists every rule
with its tier and group; `--all-rules` also runs the groups the `#%` kind turns off. `sigil lint FILE --deep` runs lint and the checks together and merges the
two reports into one list sorted by line, with the acknowledged findings last as
`accepted:` lines; its exit code is the worse of the two. Fix lint errors first: a
malformed line can explain a finding. `sigil view FILE --checks` (live key `c`) marks
the findings on the drawing in every view (graph, tree, flow).

**Three sources of rules.** *Structural* rules read the wiring (call policy, store
access, failure routes, state machines, cycles, bounds). *Behavioural* rules read the
simulator's runs of the design (`sigil view --sim`), exploring single and combined
failures, and runs where a later entry starts while an earlier one's episode is
still running (each start tick of that episode, within `--budget`; the witness is
named `Entry@t`): races on a store, joins that stall, events a machine drops, orders
a machine cannot absorb. Those overlap runs are the exhaustive pass before a spec is final, so they
run by default only in `#!spec`; `--overlaps off|listed|all|N` chooses them in any
mode (none, the listed `Entry@t` runs, every start tick, or every tick but at most N
runs). In `#!spec` the behavioural rules also walk the **state starts**, one run per
machine state with a way out, begun in that state (`Owner=State`, see "State
machines"), after the failure runs and before the overlap runs: they share
`--budget` (the overlap sweep's work cap is the overlap runs' own), and `--overlaps`
and a `deterministic` kind leave them on. A finding only such a run shows names it
as its witness (`dropped in the Ticket=Done run`). A state start replays the episode
that brought the machine there, so an event on a way from the machine's initial
state to the start state that arrives again (`<Opened>` meeting a `{Ticket}` begun in
`Done`) is that replay, not an event dropped (`event-ignored`, SGC203, skips it).
Nor is the event that begins a record, meeting one already begun, when the record
states `@inv unique(field)`: it begins another (see "One machine per record").
*Invariant* rules check the document's own `@inv` lines where
the head is a recognised one (see "Recognised invariants" under "Invariants,
capabilities, resource ownership"); any other `@inv` is listed as unchecked, never
failed. A dialect can add rules and `@inv` heads of its own (see "Dialects").

*Structure* rules read the design as units, the systems an export would make (each
expansion, each tree root, the top level), as `sigil view FILE --structure` lists
them: **SGC176 `unit-cycle`**, two sibling units (neither encloses the other) whose
flows depend on each other, is info in `#!craft` and a warning in `#!spec`, and is
acknowledged on the header of a unit in the cycle, never document-wide; **SGC177
`large-unit`**, a unit with more than 9 components (actors, data shapes, events and
stores not counted: they are the unit's contract, not its parts), is info only. A flow from a unit into one enclosing it is never a finding.

**Runs that never finished.** Every simulated run ends: one that would not is cut
at a limit (`frames` and `activations` per episode, which grow with the document's
size; `name=N` on the `#%` line sets one for the document, and `--limit NAME=N`
sets one for a single run, over the document's own). A recursion's base cases
count against `activations` too (a base case may take no tick): a run that reaches
more of them in one episode than its `activations` limit is cut there. A cut run is evidence the checks did not
finish reading, so **SGC090 `exploration-incomplete`** reports it, naming the limit
and the run. It is a hint, but a **warning in `#!spec`**: a spec whose runs were
cut does not pass the spec check or the export gate until the limit is raised (on
the `#%` line, or with `--limit`) or the cut is acknowledged on the line of the entry whose episode was cut. SGC090 also
says, as info that never blocks a spec or the export gate, when the budget
(`--budget`, `#% budget=N`) or the overlap sweep's work cap left runs unrun
(failure combinations, state starts or overlap runs). `sigil check --budget all`
runs everything instead: every combination up to `--k`, every state start, and
every start tick of every overlap window, with no work cap. It can take hours on
a large design: `--jobs N` makes the runs in N processes (default: one per CPU),
and `--checkpoint FILE` saves its progress so an interrupted run resumes where it
stopped. Neither changes the findings.

**A finding is resolved in one of two ways only:**

- **declare** the handling in notation the language already has — `@timeout(t)`,
  `@deadline(t)`, `×N` with `@after(…)`, `@fallback(x)`, a `!>` route, a recognised
  `@inv` (`idempotent(key)`, `atomic(…)`, `cas(field)`, `depth <= N`, `pure`,
  `derived(|S|)`, `commutative`, …),
  `@owns |S|`, `@read(…)` / `@write(…)`, a `^N` bound, an `@sla`, a `?>` exit, a
  terminal state `$`, a consumer for an event — whatever is true of the system;
- or **acknowledge** an accepted risk with a comment: `# accepts: rule-name — the
  reason` (one or more rule names, then `—`, `--` or ` - `, then the reason).

A finding the tool gets wrong is a sigil bug: acknowledge it only with the author's
consent and a `sigil bug:` reason.

```
#!sketch
[API] -> [Payments] : charge({Order}) ×3 @timeout(2s)   # accepts: retry-without-idempotency — charge is an upsert on order_id
```

An acknowledgement anchors by line: trailing the line, on the line(s) directly
above a statement, on or above a block's header or its `}` (the whole block),
trailing or above a `#& name …` declaration line (its block when it opens one,
else its line; see "Dialects"), or before the first statement and separated from
it by a blank line (the whole document). The reason is required; a trailing acknowledgement's reason may go on
over comment-only lines aligned under its `#`, as any trailing comment does (see
"Descriptions" under "Ready to export"). An acknowledged finding is listed as `accepted:`
with its reason and no longer counts toward the exit code. Three meta rules keep the
valve honest and cannot themselves be acknowledged: `ack-unknown-rule` (a mistyped
rule name; a warn even in `#!sketch`), `ack-without-reason` (the acknowledgement is
void) and `ack-unused` (it no longer matches a finding — delete it). An
acknowledgement that covered a finding in this check is never unused, however many
failures the finding's witness combines. A check that explores fewer failures than
`#!spec` (craft's `--k 1` against spec's 2) cannot see a finding only a deeper
witness shows, so there an acknowledgement of a behavioural rule that covers
nothing is an info hint naming the k ("… at k = 1; a witness of 2 deviations
(spec's k) may need it"), not an `ack-unused` warning: check at spec's k before
deleting it. Rule names are kebab case; people write the name, never the `SGCnnn`
id.

`#=` is **reserved** for a later decorated form of the same acknowledgement
(`#= retry-without-idempotency — upsert on order_id`). Until that form lands it
acknowledges nothing, lint notes any `#=` (SGL188), and a dialect may not claim it
as a comment marker.

**Never reshape the design to make a finding go away** — removing a call, a writer,
a retry or a branch, merging components or rerouting flows is a design change for
its author to choose, not a fix. Each finding names declarations, not rewirings.
examples.md "Example Q" shows a risky design and its declared twin; the full rule
catalog, with a flagged and a declared example for every rule, is
[rfcs/0003-composition-checks.catalog.md](./rfcs/0003-composition-checks.catalog.md).

---

## Ready to export

A `#!spec` document that is final and names its language version (`#!spec 0.8`) can
be exported as a build skeleton
(`sigil export SPEC --out DIR`, see [`docs/tools.md`](./docs/tools.md)): a folder per
**system**, a file per component, and a manifest whose hashes are the contract and
which records that language version. The
systems are read off the document; there is no syntax for them:

- every expansion `X := { … }` is a system named `X`, holding the nodes of its body.
  A nested expansion is a system of its own, and its parent depends on it. An alias
  body is no system, a data expansion `{X} := { … }` is the data's shape (see "Data
  shapes"), not a system, and a `state` machine is its owner's lifecycle, not a system;
- every composition-tree root (a glyph with `\-` branches) is a system holding its
  tree;
- every other node is in the **top** system, named after the file (`--name NAME`
  names it otherwise; no hash depends on that name, so renaming the spec moves none,
  unless the new name makes a service the top's face, below).

A top-level service named as the top (its name and the top's give one folder name:
`[Shop]` in `shop.sigil`, or as `--name` gives it) **is** the top: when it roots a
tree or owns an expansion, that tree or expansion is the top's face, not a second
system. Its members live at the top, and its comments are the top's description
(after the document's header). Any other kind named as the top (a store `|Shop|` in
`shop.sigil`) keeps a system of its own, and the top is keyed `NAME (top)`.

The node a system is named after (the expansion's owner, the tree's root) stands for
the system where it is written: a flow into `[Checkout]` at the top level is a flow
into the Checkout system. A component's **home** is the one system it lives in: of
the systems it is written in, the one that encloses all the others (declared at the
top level, on a line of its own or in a tree, and written in an expansion, it lives
at the top level).

A level that names a part only in its flows **declares** it nowhere: it reaches the
part, and is never its home when any other level declares it (a line of its own, a
tree, a modifier line), wherever that level is. `[Core] := { [Text] … }` beside
`[Buffer] := { [Cells] -> [Text] … }` homes `[Text]` in Core, and Buffer reaches it
there (and depends on Core). An access grant line, `|S| @read(P)`, is the store's
own line: it declares `|S|`. A mention **in passing** declares nothing either: a
block's subject (`branch on {X}.f {`, the subject a `loop` or `parallel` walks), a
branch arm's body (`ok => [A]`), a store a component borrows (`[P] @borrow(read)
|S|`) and a join's member are references, as a flow end is. A block's subject is
less still: it is a **read**. A branch decides on its subject and a loop walks it
(`branch on {X}.f`, `loop @each x of {Xs}`, `loop @while |Q|.nonempty`); neither
writes a part there, so a level that names a part only as a subject is none of
its systems, and a part that every level names only so is no component at all (no
page, no home, no dependency on it). It stays a node for the drawing and the
simulator. A part written anywhere else, or given a shape, is a component as
before, homed where it is written. A level that only refers
to a part also leaves it to the unit nested under it that writes it in any way:
`(Client) -> [Transport]` at the top level, with `[Transport]` written inside
`[Remote] := { … }`, leaves `[Transport]` in Remote, and a top-level flow between
parts of two units leaves each in its unit (the caller's system then depends on the
callee's through it). When the level also writes the part's own expansion header
(`[Buffer] := { … }` at the top), the part moves only into a unit that declares it;
a unit that only calls it calls out. The rule never leaves a part homeless: a part
declared nowhere and named in the flows of two sibling units (`{Order}` used at the
top level and in two units) lives in the outer level, as before. The rule never
moves an actor: `(Client)` stays where its entry line is written. A data shape
`{X} := { … }` written at a level declares `{X}` there: the data lives where its
shape is written, and units that produce or carry it depend on that level.

A system's **boundary** is the flows with exactly one end in it; its **interface**
is those flows, with their payloads and returns, and the shapes of the data they
carry or its face's tree holds (see "What the export records"). An interface is what
crosses a boundary, so a system nobody calls has an empty one, even when its tree
lists many members: write the flow that calls it (`[App] -> [Tab] : view({Board})`).
System A **depends on** B when a
flow leaves A for B, when B is nested in A, and when a flow of A carries data that
lives in B: a `{D}` named in a flow's payload, op arguments or return, when `{D}` is
a component with a home, makes both ends' systems depend on `{D}`'s system (not on
their own, nor on one enclosing them). Data named only in payloads has no home and
makes no dependency. Dependencies enter no hash.

A system's dependencies are its own flows' only; a nested system also uses what the
systems enclosing it depend on outside themselves, since its members make them up.
A re-export therefore marks a system whose body is unchanged for a second look
(`recheck`) when a system it depends on changed its interface, and also when a
system an enclosing system depends on, outside that enclosing system, did: the
delta names the changed system and the enclosing system it came through. The
manifest records each system's enclosing system (`parent`) so the delta can read
that from the manifests alone.

**Descriptions** are the document's `#` comments, read as the drawing reads its
notes:

- a comment on the lines right above a statement, with no blank line between,
  describes that statement's first node. At the top of the document this is easy to
  miss: a header comment with no blank line after it describes the first statement's
  node, not the document;
- a header comment followed by a blank line describes the top system (an
  acknowledgement line is never part of a description);
- a comment at the end of a line that draws flows describes those flows: each flow
  the line drew keeps it as its **note** (a chain or fan-out line gives every flow
  it drew the same note; a continuation line starting with an arrow has its own).
  `[Order_Book] -> [Match] : fill({Order})   # in price order` says how that flow
  behaves, not what `[Order_Book]` is. A comment at the end of a line that draws no
  flow (a declaration, a tree branch, a state transition) describes that line's
  first node, and so does one on a self-call line (`[A] -> [A] : retry()   # x`),
  whose loop the drawing puts on the node itself. A comment-only line right below
  either kind whose `#` sits in the same column continues it (as do more such
  lines); without that alignment it is a comment above the next statement. A
  `# accepts:` line never continues one and is never a note;
- a comment-only line right below a statement line that holds no comment and opens
  no block (no `{` last), indented deeper than that line's first column, is that
  line's trailing comment, and the lines below it with their `#` in the same column
  continue it. `[Web] -> [Api] : get({Id}) => {Page}`, then `  # read-only,` and
  `  # cached for a minute` under it, gives that flow the note "read-only, cached
  for a minute", exactly as a trailing comment would; it says nothing about the
  statement after. Under a continuation line (one starting with an arrow) it goes
  where a trailing comment on that line would. A comment at the statement's own column, one
  under a block opener, or one between a line and the continuation line below it,
  stays a comment above what follows. A `# accepts:` line never starts one;
- a comment above an expansion `X := {` describes both the node `X` and the
  system `X`; a comment set apart by blank lines elsewhere describes nothing;
- a comment on a data shape's field (`note?   # one line`, or on its own line
  right above the field) joins the data's description as "`note?`: one line". It
  moves the body hash of the data and of its home system, never an interface hash
  (fields enter interfaces by name only);
- a comment `# see: PATH[#anchor]` links normative detail kept outside the design:
  lint warns when PATH (relative to the document) does not exist (SGL199); views
  list it with the node's note; export copies it into the component's `.md` under
  "See" (and `system.json`'s `see`). Only a comment (or comment line) that starts
  with `see:` is a link; `see:` inside prose is not.

So in a spec that opens `# one storefront, one checkout`, a blank line,
`# the browser's door`, then `[Web] -> [Api] : get({Id}) => {Page}   # read-only`,
the top system's description is "one storefront, one checkout", `[Web]`'s is
"the browser's door", and the flow from `[Web]` to `[Api]` has the note
"read-only". Without the blank line, the two comments above `[Web]` run together
as one description of `[Web]`, and the top system has none.

A flow's note is listed with the flow (in `system.json`, and after the flow on the
pages of both its ends and of the system that lists it). It moves the body hash of
both ends and of every system listing the flow, never an interface hash: like any
comment, it is body only. The drawings already put it on the wire.

```
[Shop] -> [Billing] : charge({Order}) => {Receipt}   # crosses into Billing: a typed contract
[Billing] := {
  [Ledger] -> |Entries| : record({Order}) => {Ack}   # inside Billing
}
```

Two **readiness rules** (binding tier: errors in `#!spec`) run only when a check is
asked for export (`sigil check --export`, which `sigil export` runs as its gate), so no
other check output changes:

- **SGC401 `no-home`**: a component written in two systems, neither of which
  encloses the other (a member of two sibling expansions, or of two trees). Write it
  in one system and reach it from the others, or write it where one system encloses
  them all.
- **SGC402 `untyped-boundary`**: a flow that crosses a system boundary with no
  payload (`: verb({Data})`, or a data or event glyph at one end), or a synchronous
  call across one with no stated return (`=> {Result}`). The boundary is the contract
  a builder works to, so it says what crosses it. An async send (`~>`), a failure
  route (`!>`) or a conditional (`?>`) needs no return. A flow on from a guard's
  data subject is the guard's caller's: `[Orch] ?> {Job}.ready -> [Builders]`
  exports as the call `[Orch] -> [Builders]` (beside the `?>` edge itself), so it
  needs a payload and a return across a boundary like any call.

Both are resolved like any finding: declare it, or acknowledge it
(`# accepts: untyped-boundary — a status code only, no body`). An acknowledgement
on a component's lines is one of its requirements. One on a unit's header
(trailing the `X := {` line, on the line above it, or on its `}`) that names only
the unit's own rules (`unit-cycle`, `large-unit`) is the unit's: it is listed on
the unit's system (`accepts`, and its README's "Acknowledgements (on its header)")
and on its face's page, not on each member. Any other rule acknowledged on a
unit's header covers the members' lines, as on any block, so it is each covered
member's requirement. Exporting also needs
lint clean and no other error or warning left unacknowledged.

**What the export records.** Each system and each component has two hashes: an
**interface** hash (a system's boundary flows; a component's flows in and out, with
their modifiers) and a **body** hash (everything in it: for a component its kind,
home, description, interface, requirements, lifecycle and a dialect's attributes).
Line numbers, whitespace, statement order and the top system's name enter neither, so
reformatting, reordering or renaming the spec moves no hash (a name that makes a
service the top's face changes the systems themselves); a changed payload,
modifier, description or state does. Every component and every flow also carries
`lines`, the spec lines that write it, for jumping back to the source. A `#& name …`
declaration (see "Dialects") goes to the system whose scope holds it, the top system
for one at the top level or in an alias body, an expansion's system for one in its
body, as `{name, body, line}`, its body in that system's body hash; a dialect's own
node attributes (`Node.attrs`) go on their component as `attrs`; and the manifest
names the dialect the spec was read with (its name, and its version when it gives
one). The field-by-field schema is in [`docs/tools.md`](./docs/tools.md).

**Folders.** Each system's folder is a slug of its name: at most 100 bytes (a
longer one is cut and ends in a hash of the name, so two long names stay two
folders), and a Windows device name (`con`, `nul`, `com1` …) gets `-x`. A system
keeps the folder an earlier export gave it, so a new system whose slug clashes
takes the next free `-2`, `-3` and never moves an existing one; a folder that moves
anyway (the top renamed) is `moved` in the delta. The export never writes,
compares or deletes through a symbolic link inside its folder (it refuses, exit 2;
the folder itself may be one), and refuses a `manifest.json` whose systems share a
folder or that is nested too deep to read.

**Shapes in the interface.** An interface also covers the shapes of the data that
crosses it (see "Data shapes"), so a builder reading `{Doc}` hears when a field is
added:

- data a flow **carries** (a payload, op arguments, a return, a data glyph at one
  end) counts only when its shape is written;
- data a system's face **holds** (a `\-& {X}` branch anywhere in the tree under it)
  counts by name even with no shape written, and with its shape when there is one;
- a nested shape a field names counts too.

A component's interface covers the shapes its own flows carry, its own shape when
it is data, and the data its own `\-&` branches hold. Fields count by name and `?`:
their order, writing them on one line or many, and a comment on the shape move no
interface hash (the comment is body only), while adding, removing or renaming a field,
or adding or dropping a `?`, does. Each system's `system.json` lists the shapes its
interface covers. After a field is added to `{Doc}`, a re-export rebuilds every
system whose flows carry `{Doc}` or whose tree holds it (its body moved, and its
interface too when `{Doc}` crosses its boundary or its face holds it), and rechecks
the systems that depend on one whose interface moved.

---

## Growing a design

One system is one document, refined in place. Its prose stays the wiring's
commentary, and limits, sizes and formats become notation or a linked doc. Lint
reports a design that grows out of that shape:

- **SGL196 `prose-heavy`** (info, every mode, never blocks the export). It fires
  once per document when comment-only lines are more than a third of the non-blank
  lines, reported at the first non-blank line; once per run of more than 12
  consecutive comment-only lines, at the run's first line (a blank line ends a
  run); and once per `--- section ---` that draws 0 nodes, at its header.
  Acknowledgements (`# accepts:`), `# see:` links, `# shared:` markers, the mode
  line, `#%` and `#&` lines and block-string bodies are not prose. Its fix: move
  normative detail to a linked doc (`# see: path#anchor`) or turn it into notation
  (`@inv`, `@timeout`, `^N`, a data shape).
- **SGL197 `prose-definition`** (warn): `X := plain words` (any head, `|S|` and `<E>`
  included) names X and draws nothing (see "Structure").
- **SGL198 `error-route-dead-end`** (warn in `#!spec`, info in sketch and craft): a
  bare `!>` (no call) into a component with no flow out (see "Arrows").
- **SGL199 `see-link`** (warn): `# see: PATH[#anchor]` (own line or trailing) whose
  PATH, read relative to the document's folder, does not exist. URLs (`://`) are
  not checked. It runs only when lint has a file path (not `sigil lint -`);
  `sigil view FILE` (and `--once`, `frames`) lints with the file's folder too, so
  its lint summary matches `sigil lint FILE`.
- **SGL097** (info): a `#%` limit written at its default (see "System kind").

### Shared contracts

Two documents that are separately shipped systems may share a contract: the same
data shapes, stores and events, written in both. Mark them `# shared: OTHER.sigil`
above the shared declarations. The marker's scope runs from its line to the next
`--- section ---` header, or to the end of the document. Nothing is imported: each
document stays whole on its own. In scope, **SGL098 `shared-contract`** (warn,
`sigil lint --deep FILE` only, never stdin) checks against OTHER (read relative to
the document, with the same `--dialect`):

- each data shape `{X} := {…}`: OTHER writes one with the same fields in order
  (names, `?`, nested glyph);
- each store `|S|`: OTHER writes it, with the same `~` / `*` prefixes (taken from
  any mention);
- each event `<E>`: OTHER writes it.

Modifiers and comments are each document's own and are not compared. An unreadable
OTHER gives one warning on the marker line. Never split one system into two files
to keep it small: use units and slices.

---

## Sigil Normal Form (SNF)

Canonical ordering. Two documents in SNF can be diffed line-by-line for structural comparison.

**Document order:**
1. Mode declaration (`#!spec` / `#!sketch` / `#!craft`, with its language version when it names one)
2. Any dialect-defined document header blocks (see "Dialects"), in the order the dialect specifies
3. Alias cluster (role / type definitions)
4. Sections in strict **L1 → Lk** order (general → specific, depth increases down the file)

**Within each section:**
1. Standalone entity declarations
2. State / lifecycle blocks
3. Primary sync flow (topological: source → sink)
4. Async flows (`~>`)
5. Error paths (`!>`) (`!>` continuation lines stay directly under the flow they attach to)
6. Invariants, SLAs, capabilities (if not inline)

Always emit `compress` and `tighten` outputs in SNF.

---

## Skeleton form (for comparison)

Strip names to `_`, keep glyphs, arrows, and structure:

```
Original:  (User) -> [API] -> [Auth] -> |UserDB| => {Session}
Skeleton:  (_)    -> [_]   -> [_]    -> |_|      => {_}
```

Two documents with identical skeletons are structurally isomorphic.

---

## Dialects

Core Sigil is deliberately small and host-agnostic. A **dialect** is a named
extension of it for a particular host or toolchain — the vocabulary a specific
code generator, runtime, or UI surface needs to read a design without guessing.
A dialect **adds**; it never changes the meaning of core syntax:

- **Vocabulary.** New modifiers (e.g. tags that route a value to a particular
  concern), new statement or block keywords, new line-leading markers or glyph
  forms, and extra composition-tree relations (for example layout relations for a
  UI host).
- **Rules.** Extra lint rules, including rules that *tighten* core leniency (for
  example, "every value payload in this dialect must carry a concern tag").
- **Reading hooks.** One set, used by every tool, since a document is read once:
  line rewrites before the statement walk, length-preserving blanks of dialect-only
  text in a flow, and extra glyph or arrow syntax the tokenizer reads (a glyph it
  reads is a node in the model and an endpoint for lint alike). The hooks are
  listed in `docs/tools.md` ("Dialects").
- **Rule packs.** Extra composition checks for `sigil check` (see "Checks"), extra
  recognised `@inv` heads, and extra read verbs. A pack's rules use the dialect's
  own id prefix and never reuse a core rule's id or name, its heads never redefine
  a core head, and a dialect may not claim a comment marker the core reserves
  (`#=`).

**Dialect declarations: `#& name …`.** As `#!` marks the mode, `#&` at the start
of a line marks a declaration that belongs to a dialect: `#& header { address:
a/b }` (marker, space, the name the dialect gives it, then what it declares).
`#&header` with no space reads the same; the name runs up to a space, `~`, `{` or
the end of the line. Core reads every such line the same way, with or without a
dialect: a statement that draws nothing, never a comment, a note or part of a
flow. A `{ … }` block it opens (`{` or `~{`, on one line or many, ending where its
braces balance; a brace inside a `"…"` string is string text) is its body, which
no rule reads and the model does not draw. What the name means is the dialect's:
it lists the names it declares (the `DECLARATIONS` hook), and lint warns
(`SGL189`) on a `#&` name no loaded dialect declares. Like `#=` (see "Checks"),
the marker is reserved by the core; a `#&` after code on a line is erased like a
comment and makes no note. An acknowledgement trailing a `#&` line
(`#& name {   # accepts: rule — reason`) is read as one on the line above it is:
it covers the declaration (its block when it opens one, else its line) and is
judged like any other (`ack-unknown-rule`, `ack-without-reason`, `ack-unused`).
Any other comment trailing a `#&` line stays the dialect's text. `sigil export`
hands each declaration on, its body as written (a trailing acknowledgement
included, in the body hash), in the system whose scope holds it (see "Ready to
export").

The dialect's own document is the authority on its vocabulary; it names the core
sections it extends. A dialect's grammar is an **addendum** to the core formal
grammar below — it extends `stmt`, `entity`, `mod`, and `payload`, and adds its
own productions.

**Selecting a dialect.** Every `sigil` subcommand (lint, check, view, export and
its Mermaid) takes `--dialect NAME`, defaulting to the environment variable
`SIGIL_DIALECT`. A dialect is found by name next to the repository
(`../sigil-<name>/dialect.py`), in any directory on `SIGIL_DIALECT_PATH`
(`os.pathsep`-separated; a `sigil-<name>/dialect.py` or `<name>/dialect.py` inside
it), or by passing a path to the dialect module directly. A path is a spec that
holds a path separator or ends in `.py` (`./foo`, `foo/dialect.py`, `foo.py`); a
bare name (`foo`) is a name only and is never looked for in the working directory,
so `SIGIL_DIALECT=foo` never runs an untrusted checkout's `foo/dialect.py`. An
unknown name, or a path with no dialect file, is an error, not a silent fallback.

**The dialect API.** A dialect module imports the core's vocabulary from one
place, `sigil.core.vocab`: the modes, arrows (`ARROW_RE`), modifier sets
(`VALID_MODIFIERS`, `CALL_RESILIENCE_MODIFIERS`, `PERMISSION_MODIFIERS`,
`VALID_LOOP_MODS`, …), glyph patterns (`GLYPH_PATTERNS`, `ANY_GLYPH_RE`), the
lint records (`Diagnostic`, `LintResult`) and `strip_comment` (string-aware: a `#`
inside a `"…"` string starts no comment). These names are
stable; nothing else in the package is. A dialect's own command (a wrapper that
always selects it) calls `sigil.cli.main(argv, dialect=NAME)`.

**Without a dialect** the tools lint and render pure core Sigil. Dialect
vocabulary that appears in a core-only run gets no special treatment — it is
reported the way any unfamiliar token is (for example an unknown modifier is an
informational `SGL040` note), and no dialect rule runs. Core documents,
including the examples in this file and `examples.md`, lint clean with no dialect
selected. Core tools never depend on any dialect.

---

## Worked examples

The following are inline reference examples. For a longer collection of prose↔Sigil pairs, see `examples.md` in this directory.

### Example 1: Simple request-response
```
(User) <-> [API] <-> |DB| : {Result}
```

### Example 2: Auth with async audit
```
(User) -> [Auth] : {creds}
[Auth] -> |UserDB|
       => ~{Session}   # ttl 24h
       !> <Unauthorized>
[Auth] ~> <LoginEvent> -> |AuditLog|
```

### Example 3: Parallel checkout with strict join + compensation
```
(User) -> [API] : {Cart}

parallel @all {
  [API] -> [Inventory] : reserve => {Hold}
  [API] -> [Payment]   : charge  ×3 @after(exp-backoff, cap=1min)
  [API] -> [Fraud]     : score   @timeout(500ms)
}
       !> [Inventory] : release({Hold})
       !> (User)      : <CheckoutFailed>

[API] ~> <OrderPlaced> *> [Shipping] & [Email] & |Ledger|
[API] -> (User) : {Confirmation}
```

### Example 4: Stream pipeline with backpressure
```
[Ingest]       => *<Raw>^10k@drop
*<Raw>         -> [Parse]    => *<Parsed>^10k
*<Parsed>      -> [Enrich]   => *<Enriched>^10k  @sla(p99<50ms)
*<Enriched>    *> |Warehouse| & |RealtimeIdx|
               !> |DLQ|
```

### Example 5: State machine + worker loop
```
state {Job} {
  +         -<submit>->    Pending
  Pending   -<pick>->      Running
  Running   -<ok>->        Done
  Running   -<fail>->      Retryable
  Retryable -<retry>->     Pending     ×3
  Retryable -<exhaust>->   Dead
  Done      -<archive>->   $
  _         -<cancel>->    Cancelled
  Cancelled -<archive>->   $
}

loop @while |Q|.nonempty {
  [Worker] @owns |Conn| {
    [Worker] -> |Q| : pop => {Job}
    [Worker] -> run({Job}) => <ok> !> <fail>
    [Worker] ~> <metric> -> |Obs|
  }
}
```

### Example 6: Multi-level zoom
```
#!sketch

--- L1: System ---
(Client) -> [Edge] -> [Core] -> [Data]

--- L2: [Core] ---
[Core] := {
  [LB]  -> [App]×N
  [App] <-> [Cache]
  [App] -> [Data]
}

--- L3: [Data] ---
[Data] := {
  [Primary] ~> [Replica]×2
  [Primary] -> |OLTP|
  [Replica] -> |OLTP-RO|
} @inv write-only-primary
```

### Example 7: Data shapes and a set
```
#!sketch
--- Editor ---
(Writer) -> [Editor] : open({Path}) => {Doc}
[Editor] -> [Panel] : show({Doc}) => {Ack}
loop @while {Doc}.status ∈ {draft, editing} {
  [Editor] -> |Docs| : save({Doc}) => {Ack}
} @inv terminates

--- Shapes ---
{Doc} := { path, text, status, note?, {Meta} }   # names only, no types
{Meta} := {
  author
  tags?: {Tag}
}

--- Panel ---
[Panel]
    \-& {Doc}
    \-> [Tab]
```

`{Doc}` has five fields: `note` is optional and `Meta` names the nested shape
`{Meta}`, written one field to a line. `{Tag}` has no shape written. `{draft,
editing}` is a set, a value: it makes no node. Neither shape is a system when the
spec is exported. The Panel system, a tree that holds `{Doc}`, has an interface
covering `{Doc}`'s shape. A field added to `{Doc}` therefore moves Panel's interface
(and a re-export rebuilds Panel and the top system, whose flows carry `{Doc}`), and
the interfaces of `{Doc}` itself and of every part a flow carrying it touches:
`(Writer)`, `[Editor]`, `[Panel]` and `|Docs|`.

---

## Common pitfalls

1. **Using the wrong glyph.** Components (`[X]`), data (`{X}`), events (`<X>`), actors (`(X)`), stores (`|X|`) are all distinct. An order record is `{Order}`; a service that processes orders is `[OrderProcessor]`; the event that fires when an order is placed is `<OrderPlaced>`. Do not use `{Order}` for the service.

2. **Using actor glyphs `(X)` for states, tags, or attributes.** Parentheses denote external actors — users, third-party systems, things outside the bounds of the system being described. They do NOT denote lifecycle states, entity flags, or tags. Wrong: `(live) (disputed) (retracted)` to list states. Right: a `state {Entity} { ... }` block with named states and transitions. If a user writes states in parens during `craft`, correct the glyph kind immediately.

3. **Confusing `->` with `=>`.** `->` is a call/request (A invokes B). `=>` is a return/produces (A yields X). `[API] -> [DB] => {Rows}` means "API calls DB, which returns Rows."

4. **Forgetting arrow semantics.** `~>` is async; do not use `->` for fire-and-forget. `!>` is error path; do not mix it into the happy path. Error paths attach to the most recent flow as continuation lines, or go on the call's own line after its payload or return (`=> {R} !> <E>`).

5. **Mixing up `*` uses.** `*<X>` (stream), `*>` (broadcast), `×N` (cardinality) all use `*` or similar but mean different things. Streams are temporal, broadcast is topological, cardinality is a count.

6. **Using `&` without understanding it means strict join.** Bare `A & B` means both must succeed. For race/first-wins, use `&?`. For fire-and-forget, use `~>` twice or `parallel @none`.

7. **Overfitting L1.** The top level should be scannable in seconds. Do not pack implementation detail into L1 — that belongs in L2+ expansions via `:= { ... }`.

8. **Mode mismatch.** In spec mode, holes (`[?]`, `{?}`, etc.) are errors — do not use them. In sketch mode, they're encouraged to mark known gaps. Always include a mode line at the top.

9. **Forgetting the continuation rule.** When a line starts with an arrow, it inherits only the subject of the previous line. `[Auth] -> |UserDB|` followed by `       => {Session}` means `[Auth] => {Session}`, not `|UserDB| => {Session}`.

10. **Inventing details during expansion in spec mode.** If the Sigil doesn't specify something, spec-mode prose must say "unspecified." Do not fabricate defaults.

11. **Not producing SNF output.** When the user asks for `compress` or `tighten`, always emit in Sigil Normal Form: mode first, aliases clustered near top, sections L1→Lk, statements within sections ordered entity→state→sync→async→error→constraints.

12. **Encoding algorithms or data-structure internals.** Sigil describes the wiring between components, not their internals. If a user asks "how should `[Sorter]` sort?" the answer is not more Sigil — it's prose or code. Declare `[Sorter]` with its inputs/outputs and treat its internals as opaque. This boundary is what keeps Sigil language-agnostic.

13. **Mode declaration with trailing text.** The mode line is exactly `#!spec`, `#!sketch`, or `#!craft`, and after it at most the language version (`#!spec 0.8`) — no title, no name after it; the system's kind goes on its own `#%` line below it (see "System kind"). A document title belongs in a section header: `--- System Name ---`. Wrong: `#!spec agent-memory`. Right: `#!spec\n\n--- agent-memory ---`.

14. **Writing prose verbs inside flow lines.** Every connector between glyphs must be an arrow (`->`, `~>`, `=>`, `!>`, `?>`, `*>`, `<->`). Do not write English verbs like "excludes", "surfaces", "returns", "calls", "reads" as if they were operators. Wrong: `[MCP] excludes (superseded) ∪ (retracted)`. Right: model the filter as an invariant (`[MCP] @inv excludes({Entity}.state ∈ {superseded, retracted})`), a branch, or a comment — never inline prose posing as notation.

15. **Inventing keywords or modifiers.** The core spec defines the full core vocabulary: the five glyphs (with holes `?`, wildcard `_`, generics, the `~` mutability and `*` stream prefixes), the closed arrow set, the modifiers (`@inv`, `@sla`, `@cap`, `@owns`, `@borrow`, `@timeout`, `@after`, `@deadline`, `@fallback`, `@grants`, `@requires`, `@loc`, `!`, `?`, `.field`, `×N`), the **call-resilience** trio (`@timeout` · `×N` · `@fallback` — a call's error policy, see "Call resilience"), the **composition-tree** branches (`\-` with relation `>` `&` `?` `$` `@` `!` `=` `_`, the `*-` spawn, `(N)-` weight and `{cond}-` prefixes, and qualified paths `[A]/{B}` — see "Composition trees"), the **permission-graph access modifiers** `@read(…)` / `@write(…)` (principal lists on a store — see "Permission graph"), the payload forms (entity glyph, internal op-call, value literal / `${ref}` / map / list / set `{a, b}` / `"""…"""` block-string, the value operators `++` `||` `+ - * /`, and the external-op **`op`** keyword — see "Payloads & values"), the stream bound `^N@policy`, the structure tokens (`:=`, a data shape's field names `{X} := { a, b? }`, `name { … }`, section headers, `/`, `&`, `&?`), mode lines, and the control blocks (`state`, `loop`, `parallel`, `branch`). Do not invent new ones — no `composes:`, no `@notify`, no `@reacts`. **For the permission graph specifically, do NOT invent a `swarm`/`agents`/`acl` block, an `agents:` roster key, or a topology/control-policy keyword** (`flat`/`hierarchical`/`coordinated`/`single-owner`/`lww`): the topology and write-discipline **emerge** from the `@read(…)` / `@write(…)` edges and their cardinality (one writer ⇒ single-owner, many ⇒ shared), delegation is `@borrow`, and dynamic membership is a generic role. Local-component composition is `:= { ... }`. Async emission is `~>`. **Dialects extend this vocabulary** (see "Dialects"): a dialect's own document lists what it adds, and that vocabulary is valid only when the dialect is selected — do not use it in a core document, and do not invent vocabulary a dialect doesn't define either. If a concept genuinely lacks notation, demote it to an inline comment (`# ...`) rather than inventing syntax.

16. **Statement separators.** Sigil has no `;` — each statement is on its own line. Inline conditionals use `?>` or `branch on X { ... }`. Wrong: `Δhash -> re-render ; =hash -> reuse`. Right: a `branch on {Concept}.hash { … }` block with one arm per line (`changed => …`, `_ => …`), or two separate statements.

17. **Same glyph appearing twice in a linear flow.** When the same component plays two roles (e.g., `[MCP]` as read-hydrator and write-validator), a line like `|DB| -> [MCP] -> ... -> [MCP] -> |DB|` is ambiguous — the reader can't tell the two calls apart. Either (a) use role-qualified names (`[MCP.read]` / `[MCP.write]`) at L1, or (b) accept the ambiguity at L1 and disambiguate via `:= { ... }` expansion at L2. The second is usually cleaner.

18. **Referencing entity states inline with new syntax.** To filter on or predicate over an entity's current state, use the existing `.field` accessor: `{Fact}.state = live`, `{Order}.status ∈ {pending, active}`. Do NOT invent new glyph shorthands like `{Fact}#live` or `{Fact}@state=live`. The state itself is defined in a `state { ... }` block; predicates reference states via the standard accessor.

19. **Using flows for composition (or branches for calls).** "The ship has a health component" is structure: `[Ship]` with `\-& {Health}` beneath it — not `[Ship] -> {Health}`, which says the ship *calls* or *sends to* its health. Conversely a branch never carries traffic: to say a system updates a component, write the flow (`[Combat] -> {Health}`). The traffic-shaped relations are still structure: `\-*-= [ShardQuery]` says the search service is made of shard queries whose results it gathers, `\-(3)-> [ZoneA]` says zone A takes three shares, `\-_ [PrimaryPsp]` says one of the siblings is active — the calls themselves remain flows. To reach one occurrence of a repeated name, use a path (`[Bullet]/{Transform}`), not a renamed glyph.

---

## Formal grammar (compact)

The core grammar. A dialect's grammar addendum extends `stmt`, `entity`, `mod` and
`payload` and adds its own productions (see "Dialects").

```
doc         := mode? stmt*
mode        := ('#!spec' | '#!sketch' | '#!craft') (' ' version)?
version     := INT '.' INT              # the language version (see "Modes")
stmt        := entity | flow | alias | block | state-block
             | loop-block | parallel-block | branch-block
             | section | note | comp-tree

entity      := GLYPH (name | '?' | '_') generics? (':' type)? (mod)*
generics    := '<' name (',' name)* '>'

section     := '---' ('L' INT ':')? title '---'
note        := '#' char*                              # inline / whole-line comment
                                                      # `#=` is reserved (see "Checks")

flow        := src arrow dst (':' payload)? (mod)*
             | arrow dst ...              # continuation (inherits subject only)
src         := entity | path              # a bare name = every occurrence; a path = the
dst         := entity | path | op-target  # occurrences it matches
op-target   := int-op-call | ext-op-call  # a self-call: the subject runs the op itself
arrow       := '->' | '~>' | '<->' | '=>' | '!>' | '?>' | '*>' | '→'
             | '<=>'                      # between two data glyphs only (a conversion)

mod         := '@' name ('(' arg (',' arg)* ')')?     # @inv @sla @cap @grants @requires
                                                      # @owns @borrow @loc @timeout @after
                                                      # @deadline @fallback @read @write
             | ('×' | 'x') N | '!' | '?' | '.' name
             | fallback-mod | access-mod | borrow-mod

# Call resilience — `@timeout`/`×N`/`@fallback` form a call's error policy.
# `×N` trailing a call payload is a retry count; glued to a glyph (`[App]×3`),
# on a node, or trailing a payload-less flow it is cardinality.
# `@fallback(x)` is the recovery payload on final failure.
fallback-mod:= '@fallback' '(' (value | int-op-call | ext-op-call) ')'

# A payload is structural (an entity or internal op-call) or a value.
payload     := structural | value-payload
structural  := entity | int-op-call               # entity glyph or internal op-call
int-op-call := name '(' (arg (',' arg)*)? ')'      # bare verb — internal dispatch
value-payload := value | ext-op-call
ext-op-call := 'op' dotted-name '(' (arg (',' arg)*)? ')' # external, host-provided
dotted-name := name ('.' name)+                    # host-provided op ns.verb

value       := literal | ref | value op value
literal     := 'true' | 'false' | INT | FLOAT | STR | 'null'
             | '[' (value (',' value)*)? ']'        # list literal
             | '{' pair (',' pair)* '}'             # map literal (top-level ':')
pair        := name ':' value
ref         := '${' path '}'
op          := '++' | '||' | '+' | '-' | '*' | '/'  # closed; top-level only

# A STR literal is single-line `"…"` OR the multiline triple-quoted block form
# `"""…"""` — sigil's ONLY multiline construct (a tightly-scoped block-aware
# linter path; an unterminated `"""` → SGL170). `${…}` inside the block is NOT
# substituted by sigil — it carries the template text + names the refs; the
# consumer assembles.
STR         := '"' char* '"' | '"""' any* '"""'    # single-line | multiline block

# Disambiguation: a `{…}` payload is a MAP LITERAL iff its body has a top-level
# `:` (key/value pairs), e.g. `{retries: 3}`; otherwise it is the DATA-GLYPH
# `{X}` (entity). Every bare-identifier `{X}` stays an entity. Braces around a
# comma list, `{pending, active}`, are a SET (a value, never a node).
set         := '{' name (',' name)+ '}'

alias       := name ':=' (expr | '{' stmt* '}' (mod)*)
shape       := DATA ':=' '{' (fields | flow)* '}' (mod)*   # a data expansion: its fields
fields      := field (',' field)*
field       := name '?'? (':' DATA '?'?)? | DATA '?'?       # names only, no types
             | name '?'? ':' name ('/' name)+               # the field's closed cases
sum         := DATA ':=' DATA ('/' DATA)+ (mod)*            # one of these shapes
conversion  := DATA ('=>' | '<=>') DATA (mod)*              # @inv lossless / drops(…)
             | DATA ('=>' | '<=>') DATA (mod)* '{' mapping* '}' (mod)*
mapping     := ('_' | fname (',' fname)*) '=>' fname (',' fname)*   # where fields go;
fname       := name | DATA                                 # `_`: no source
block       := name '{' stmt* '}' (mod)*
# Any block's closing `}` may carry modifiers for the whole block
# (`} @deadline(3s)`, `} @inv terminates`); an expansion's go to its entity.

comp-tree   := entity (INLINE-BRANCH)? NL branch+     # children indented deeper than the parent
branch      := INDENT '\\-' spawn? (weight | cond)? rel entity (flow-tail)? NL branch*
             | INDENT '\\-*' entity NL branch*        # bare spawn, default relation
spawn       := '*-'
weight      := '(' INT ')-'                           # relative share among siblings, not a count
cond        := '{' name '}-'                          # name: [A-Za-z0-9_-]+
rel         := '>' | '&' | '?' | '$' | '@'             # contains · has · when · from data · attached
             | '!' | '=' | '_'                         # alerts when · gathers · one of
                                                      # a dialect may add relations
# Depth is indentation. A branch adds no flow edge; flows wire the tree separately.

path        := entity ('/' entity)+                   # no spaces around '/'; each step is a direct
                                                      # parent→child branch; matches as a suffix of an
                                                      # occurrence's ancestor chain (SGL112 if none)

state-block := 'state' entity '{' trans* '}' (mod)*   # any glyph owns the machine
trans       := (name | '+' | '_' | '$') '-<' triggers '>->' (name | '$') (mod)*
triggers    := name (',' name)*                      # a list: one transition per trigger
                                                      # `$` as a source: only `$ -<…>-> $`

loop-block     := 'loop' loopmod '{' stmt* '}' (mod)*
loopmod        := '@each' name 'of' expr | '@while' expr
                | '@until' expr | '@times' N

parallel-block := 'parallel' ('@all'|'@any'|'@none') '{' stmt* '}' (mod)*

branch-block   := 'branch' 'on' expr '{' arm* '}' (mod)*
arm            := (name | '_') '=>' flow

# Permission graph — access edges on a store, as `@`-modifiers carrying a `( )`
# comma-list of principal entity names (the modifier-family arg form: parens, not
# `{ }`). Topology / write-discipline EMERGE (no keyword).
access-mod  := ('@read'|'@write') '(' principal (',' principal)* ')'
principal   := name                                   # a declared entity OR a generic role name
access-kind := 'read' | 'write'                       # narrowing arg on @borrow only
borrow-mod  := '@borrow' ('(' access-kind ')')? (STORE | name)   # lend access down (child ⊆ parent)
# `@read`/`@write`/`@borrow` join the (mod)* family on an entity/store. `@write(x)`
# (one) ⇒ single-owner; many ⇒ shared. A `( )` list member naming a generic
# role stands for every current member of that role.

stream      := '*' entity ('^' N ('@' policy)?)?
policy      := 'block' | 'drop' | 'latest' | 'err'
```

GLYPH ∈ `{ [ ( { < | }`, matched by its closing counterpart.

---

## What Sigil deliberately doesn't do

- **No algorithm or data-structure notation.** Sigil describes wiring between components, not what happens *inside* one. A component `[QuickSort]` is a valid glyph; its recursion depth, partition strategy, or complexity bound is not Sigil's concern. If the user asks to encode an algorithm, direct them to prose or code — Sigil stays language-agnostic by keeping implementation internals opaque.
- **No execution semantics** (no runtime, no types beyond declaration). `sigil view --sim`
  walks a design's pathways for a reader — tokens along the flows, one scenario at a
  time (happy path, each failure route, branch arm, race, two entries overlapping) —
  but its choices (written order, entries one after another unless a scenario starts
  one at a tick, machines in their initial state unless a scenario begins one in
  another, bounded loops and recursion, the first member wins by default) are
  the viewer's reading, not part of the language.
- **No types for data *entities*: names only** — a `{X}` entity payload is named, not typed; a shape is written as the data's expansion, its field names only (`{X} := { id, rows?: {Row} }`, see "Data shapes"). (A payload *may* carry a concrete **value** — a literal/ref from the closed value vocabulary; see "Payloads & values". That is a value, not an entity schema.)
- **No absolute layout / visual coordinates** — Sigil is textual; placement is the renderer's concern. (A dialect may describe **relational** layout intent; none names coordinates or pixel sizes.)
- **No module/import system** — one document is one system; scope inside it with `:=` units. Two documents that share a contract mark it `# shared: OTHER.sigil` above the shared declarations; `lint --deep` checks each named shape, store and event against OTHER and warns on drift (see "Shared contracts").
- **No reverse arrow** — all flows written source-to-sink.

If you reach for one of these, the answer is usually "write prose" or "generate a diagram from the Sigil" — not extend Sigil.

---

## On the name

The language is called **Sigil** — always and globally. The name is the compressed form; treat it as a proper noun, not an acronym.

If pressed for an expanded meaning, Sigil unpacks to **S**ymbolic **I**ntent **G**lyph **I**ntermediate **L**anguage — the uncompressed intent of the name itself. This is a deliberate meta-reference: even the name obeys the compress/expand semantics of the language. Do not lead with this expansion in documentation or conversation — Sigil is the real name. The acronym is a footnote, available when someone asks what the name "stands for."
