# Changelog

Each release's notes, newest first. The same text is the GitHub release's description.

## 0.9.0 — 2026-12-22

Laws and conversions ([RFC 0004](./rfcs/0004-laws-and-conversions.md)): a design can
say that an operation has no effects, how concurrent writes combine, that one store is
computed from another, how two shapes of one thing relate, and that a set of cases is
closed, and the checks read it.

### Added

- **Eight recognised invariants.** `@inv pure` (a call to it has no effect: nothing
  to undo, safe to retry), `derived(|S|, …)` (a store that can be rebuilt),
  `commutative` and `convergent` (several writers need no order; `convergent` also
  absorbs repeats), `unique(field)`, `monotonic(field)`, and `lossless` /
  `drops(field, …)` on a conversion. Each is checked against the wiring where it can
  be: a `pure` component that writes, a `derived` store an actor writes, a
  `commutative` store overwritten with a carried value are `inv-contradicted`.
- **`@inv agrees([A], [B], …)`.** The named components give the same answer for the
  same input: an old and a new implementation, a dry run and the real one, the
  plug-ins behind one role. A name that is no component of the design is
  `inv-dangling`; an op both are called with, written with unrelated data on the two
  (no shared shape and no conversion between them), is `inv-contradicted`.
- **`@inv inverse(a, b)`.** `b` undoes `a`: two ops as calls write them
  (`inverse(apply, undo)`), or two events a machine moves on
  (`inverse(<Advance>, <Retreat>)`). A name that is no op and no event is
  `inv-dangling`; a machine move on the first event that the second does not take
  back is `inv-contradicted`.
- **`@inv ranks(a < b < c)`.** An order on roles, lowest first: whoever may do a
  thing, everyone ranked above may too. The names are principals of the permission
  graph or the cases of a field (`role: viewer / editor / admin`). A store whose
  `@read(…)` / `@write(…)` list names a principal and not one ranked above it is
  `inv-contradicted`; a name the design never writes is `inv-dangling`.
- **Conversions between shapes.** `{A} => {B}` between two data glyphs declares that
  an A can be turned into a B, and `{A} <=> {B}` that they hold the same
  information. `conversion-loss-unstated` (SGC181) asks about a field the target
  does not have.
- **Where a conversion's fields go.** A conversion may carry a body,
  `{OrderV1} => {OrderV2} { … }`, with one line per renamed, split, merged or
  defaulted field: `name => given_name, family_name`, `total => amount`,
  `_ => currency` (`_`: no source). A field a line names is not lost; `lossless` on
  a conversion with a body is `inv-contradicted` by a field that goes nowhere;
  `conversion-unsourced-field` (SGC183, a hint) asks about a required field of the
  target nothing fills. A line that is no mapping is lint SGL201.
- **Closed cases.** A field may list the names it takes (`status: hit / miss`), a
  one-line `{Event} := {Placed} / {Paid}` is a sum, and `branch-not-exhaustive`
  (SGC182) names the cases no arm of a `branch on` takes.
- **`parallel @gather`.** Every member runs to its end, and the block fails once if
  any did: for validation that reports every problem, not the first.
- **`inv-key-unknown`** (SGC307, a hint): a keyed invariant whose key is one edit
  away from a field of the data on its line.
- **`stale-derived-read`** (SGC137, a hint): a component writes a source of a
  `derived(…)` store and then reads that store, which another component keeps.
  `@inv consistent(read-your-writes)` or `consistent(eventual)` answers it.
- **How stale a copy may be** ([RFC 0008](./rfcs/0008-staleness-bounds.md), a draft).
  `@inv consistent(eventual, lag<5s)` on a store says it is at most five seconds
  behind what it copies. `lag-bound-unmet` (SGC308, advisory) reports a write into
  the store whose stated worst case, or a writer whose `@sla` percentile, is above
  the bound; a bound that is no duration is `inv-contradicted`.
- **Only in certain states** ([RFC 0005](./rfcs/0005-state-guards.md), a draft). No
  notation is added: a condition on a glyph's `.state` (`?> {Order}.state = Placed`)
  is now read against the machine that glyph owns. `guard-state-unknown` (SGC149,
  advisory) reports a condition on a state the machine does not have, and
  `guarded-event-dropped` (SGC140, advisory) a guarded raise of an event in a state
  where no transition takes it. A condition written as a transition's `@inv` is
  its guard, and is no longer listed by `inv-unchecked`.
- **SGL202** (error): a `?> cond` written after a transition's target
  (`Open -<pay>-> Settled ?> {Order}.paid`). Nothing reads it there, and it was
  dropped without a word. The message gives the line with the condition as the
  transition's `@inv`, the one spelling of a transition's guard (RFC 0005).
- **One store per instance** ([RFC 0007](./rfcs/0007-instance-stores.md), a draft). No
  notation is added: a store written under a component in a composition tree
  (`[Phone]×N` with `\-> |Local|` beneath it) exists once per instance of that
  component, and a store written outside every tree once for all. `race` (SGC204)
  and `lost-update` (SGC133) no longer count the parent's instances as contending
  for such a store, and a part of a component that has instances is now read as
  running once in each, so the shared store it reaches is asked about. The two
  findings say what they read: `|Local| (one per [Phone])` for a store with a
  home, and "once in each `[Phone]`" for a writer asked about only because it
  runs in every instance.
- **One machine per record** ([RFC 0006](./rfcs/0006-addressed-events.md), a draft). No
  notation is added: `@inv unique(field)` on a record that owns a state machine
  (`{Order} @inv unique(order_id)`) says each record has a machine of its own. The
  event that begins a record, arriving while the one a run follows is already
  begun, then begins another: `event-ignored` (SGC203) and `ordering-unstated`
  (SGC205) leave it out, and no state has to list it as ignored. An `event-ignored`
  finding on a record's start event met mid-life now offers it in its fix
  ("or `{Order} @inv unique(field)` if this begins another record").
- **A language version on the mode line** ([RFC 0009](./rfcs/0009-language-version.md)).
  `#!spec 0.8` (and `#!craft 0.8`, `#!sketch 0.8`) names the version of the notation
  a document is written for: the first two numbers of sigil's version. A change to
  the language moves the second number; a change to the tools alone moves the third.
  `sigil --version` prints both: `sigil 0.9.0 (language 0.9)`.
  A document newer than the installed sigil is lint SGL006 (warn; error in
  `#!spec`). An older one reads as before; when a language release changes how
  existing documents read, it is lint SGL007 (re-check and re-export). A version that
  is not two numbers is SGL005. An export's `manifest.json` records the spec's
  version as `"language"`, beside `"sigil"`.

### Upgrading

- A `#!spec` with no language version gains one lint warning (SGL004, which gives
  the line to write) and no longer exports: write `#!spec N.N`, the first two
  numbers of `sigil --version`, as its mode line. An earlier sigil reads that line
  as trailing text (SGL001), so update sigil wherever the document is read.
- A sketch or craft document with no version reads as before. `sigil lint` and
  `sigil check` add one line on stderr saying it is read as the installed language;
  no exit code changes.
- `manifest.json` gains `"language"` after `"sigil"`. No hash reads it and the
  delta ignores it, so nothing is marked to rebuild.

### Fixed

- **A branch on what a host operation returns ran as a run of its own.** After
  `[A] -> op host.probe() => {H}`, a `branch on {H}.down { … }` whose arms are
  `[A]`'s was simulated as a second episode, after everything else `[A]` does; in
  a loop it ran once, after the loop, not on each pass. The same held for an op the
  subject runs itself (`[A] -> plan() => {H}`). The simulator did not count such a
  call as one that returns the branch's subject, though `language.md` says a flow
  that returns `{X}` gives it. The branch now decides in `[A]`'s run right after
  the call, as it already did after a call to a store or a component, and the
  failure scenarios and the trace checks read it there. Views and the export read
  no order from it and are unchanged; so is every document with no such branch.
- **A guard on a call no longer puts the guard's subject on the path**
  ([RFC 0005](./rfcs/0005-state-guards.md), its open question 2). In
  `[Orders] ?> {Order}.state = Placed -> (Gateway) : charge(…)` the data glyph is
  the condition and the call is `[Orders]`'s. The export already read it so; now
  the simulator and the checks do too, from one definition
  (`core.graph.guard_chains`). A run takes the call as a step of `[Orders]`, only
  where the scenario takes the guard, and `{Order}` runs nothing of the line:
  taking one guard on `{Order}` used to run every flow written from `{Order}`
  on any line, and so did an event narrowed to it (`<expire> -> {Order}`). Gone
  with it: a `saga-uncompensated` hint naming `{Order}` as what can fail, a
  `poison-message` error on the way to the narrowed event, an
  `unhandled-failure` on a guarded call that has a `!>` under its line, and a
  scenario in which the guard itself "fails". The failure scenario is named for
  the caller (`Orders.charge:fails`, not `Order.charge:fails`). The guard is
  still a scenario choice: a run does not decide it from the machine's state.
  Views draw the two edges as before, and a document with no such guard reads
  exactly as it did.
- **`<=>` was silently read as `=>`.** The lexer dropped the `<`. It is now an
  arrow of its own, and lint reports it anywhere but between two data glyphs (SGL200).
- **A conversion between two shapes was reported as unreached work.** It declares
  what the data is; no entry has to start it.
- **A view the agent names always wins over the saved one.** The Claude Code mod and
  the pi extension pass a named view to the live view as a flag, flow included; a
  request that names no view still opens the live view as it was last left.
- **A slice no longer pushes keys out of the keys row.** Its name is cut to 24 cells
  there (the status bar says it whole), and keys that do not fit with their settings
  are written without them.
- **`f` turns the slice off and on.** `f` shows the whole design, then goes back to
  the slice it left. It replaces `F`, which only cleared and is no longer a key.
- **The tree view draws `{A} <=> {B}` with a head at both ends**, as the flow and
  graph views do.
- **`?` and `!` after a `name: …` field colour the same everywhere**: in `sigil
  highlight`, the live views and the editor grammars
  (`{Entry} := { status: hit / miss, link? }`). The vim grammar gains a `sigilHole`
  group.

## 0.8.1 — 2026-12-20

The live view's keys come from one registry and say what they do, the view
opens as it was last left, and the default layout always fits the window.

### Added

- **One place for every key.** `sigil/present/hotkeys.py` holds each key: what
  it is called, what it does and which views it works in. The view dispatches
  through it, and the keys row, the sim keys row, the slice picker's hint and
  `sigil view --help` (which never listed the keys before) are made from it.
  Tests hold `docs/tools.md` and the skill to it, so a key can't do one thing and
  say another.
- **The live view opens as it was last left.** Every setting a key changes is
  saved when it changes, in the viewer settings file the hosts already share
  (`~/.config/sigil/viewer.json`), keeping their keys. A flag the view is called
  with wins over it for that view. `--once` and `sigil frames draw` never read it.

### Changed

- **The layout always fits by default.** Layouts are `wrap` (the default: fit the
  width, centred, growing down) and `pan`, and `o` switches between them. `auto`,
  which sometimes opened a drawing panned, is gone from the viewer, `sigil frames
  draw` and both plugins; a saved or passed `auto` reads as `wrap`.
- **Keys work where the keys row lists them, and nowhere else.** The row listed
  the slice keys as one entry, `/ { } F slice:…`, which read as a chord: `/` then
  `F` typed `F` into the picker's filter. They are now `/ slice:…`, `{ } step` and
  `F all`, with `F` listed only while there is a slice to clear. In the picker,
  `0` (nothing typed) shows the whole design. `d` is listed in the run view, which
  it changes. `s` works only in the tree view, the one it spaces. `e`, `v`, `p`,
  `m` and `a` do nothing in the run view, which they never changed.

### Removed

- **`f`**, an unlisted key that flipped wrap and pan. `o` does that.

## 0.8.0 — 2026-12-20

Deep checks of large specs. `sigil check` makes and reads its runs several times
faster, with the same findings byte for byte, and keeps none of them, so memory
stays small however many it makes. `--budget all` runs everything (and replaces
hand-written sweep scripts), `--jobs` spreads the runs over the CPUs, and
`--checkpoint` lets a run of hours stop and resume. The default budget is now
2048 runs. The exploration's Python API changed (below).

### Added

- **`pi install git:github.com/no-tably/sigil@pi-v<version>`.** Each release's pi
  package is also one commit on the `pi` branch, tagged `pi-v<version>`, so pi
  installs it from git (`@pi` follows the latest). CI's `pi-branch` job commits it
  from the release's own `sigil-pi` archive with `tools/pi_branch.py`; 0.7.2 was
  published there by hand.
- **`sigil check --budget all`** runs everything: every combination up to `--k`,
  every state start, and every start tick of every overlap window, with no work
  cap. It is meant for a deep check of a large spec, which can take hours, and it
  replaces hand-written sweep scripts. `--json` prints `budget` and `window` as
  `"all"`.
- **`--jobs N|auto`** makes the exploration's runs in worker processes (default
  auto: one per CPU, one where `os.fork` is missing). The findings are the same
  whatever the number: runs come back in order.
- **`--checkpoint FILE`** saves the exploration's progress every 30 seconds and
  resumes from it when the same check (document, mode, bounds, version) runs
  again. The file is removed once the exploration ends.
- **`sim.Stepper`** makes a run a tick at a time. `late_start(B@t)` continues it,
  at tick t, as the run that starts entry B there, which makes the same ticks up
  to t. `sim.combination_levels` yields the combinations a level at a time, for a
  caller that makes the runs itself.

### Changed

- **The default exploration budget is 2048 runs** (was 256). Agents kept raising
  it by flag; the faster checks below pay for it.
- **`sigil check` reads its runs several times faster**, with the same findings
  byte for byte. A machine's moves are one lookup. Its reorderings are found only
  as far as SGC203 and SGC205 ask. A race compares clocks only for a pair it could
  still report. A store's declarations are read once. On a 74 KB spec the rules'
  share of a run fell from about 0.7 s to 15–40 ms.
- **The simulator makes a run about a third faster**, with the same runs: a run
  that keeps only its last frame (as `check` does) goes straight past the ticks
  where nothing happens, its records use slots, names in its log are made once
  per document, and an exploration runs with the garbage collector's first
  threshold raised (most of what a run drops is not in a cycle).
- **The exploration keeps no runs.** Each trace rule reports the first run that
  shows each finding, so as each run is made the rules' notes on it are folded
  into those first witnesses and the run is dropped. A combination run keeps
  what it met only when a further level grows from it, and only the choice
  points that growth reads; the overlap runs are planned as a sequence made as
  it is read, not a list of every deviation times every listed start. A 2048-run
  check of a 74 KB spec peaks at 46 MB (0.7.2: about 1 GB). An overlap run that
  differs from another only by when an entry starts is continued from that run's
  shared prefix in a forked copy, not made from tick 0.
- **Python API.** `rules.trace.run_new`, `Ran`, `Seen` and `first_witnesses` are
  removed, and `TraceFacts` no longer has `per_machine`, `deliveries` or
  `accesses`: the rules read `TraceFacts.fold`. `explore` takes `notes`, `keep`,
  `jobs` and `checkpoint`; `Explored` has a last field, `fold`, the first
  witnesses. `overlap_scenarios` returns an `OverlapPlan`, a sequence made as it
  is read. A script that built an `Explored` by hand to run the rules over its
  own runs should use `sigil check --budget all` instead.

## 0.7.2 — 2026-12-15

Agent usability. The skill now says to keep one design, refined in place, and to
lift behaviour that components share into one wired unit instead of copying it.
New design lint (SGL196–SGL199) keeps a growing document from turning into prose.
The viewer fits and centres the drawing in the pane with no keys pressed, and it
finds Herdr Core (`hc`) and cmux. Read **Upgrading** before re-exporting a spec.

### Upgrading

- SGC103 now walks placed branches, so a spec exported under 0.7.1 may gain
  errors: re-check before re-export.
- `sigil export --replace` is removed: use `--renamed-from OLD.sigil`.
- Python API: `check.default_budget()` and `rules.trace.BUDGET` are removed; use
  `sim.Limits().budget`.
- New lint warnings may appear on old documents: SGL197 (a definition in plain
  words), SGL198 (in `#!spec`, a bare `!>` into a dead-end component) and SGL199 (a
  `# see:` path that does not exist).

### Added

- **One live design, refined in place (the skill).** SKILL.md opens with an
  operating loop and says to keep one design file, refined in place until it is
  exported, with no per-part or "focused" copies, prototypes or toy code to
  validate it. An outside fact nobody has checked is declared as the design's
  claim and marked `# unverified: <fact> — probe: <how>`; it never blocks
  promotion. A **Promotion** block gives the ladder (craft → sketch → spec),
  judged only by sigil's tools and the user. A spec is final and binds the builder;
  it does not claim the system was built or tested, and runtime evidence is written
  after export, against the export. "Growing one document" replaces "Large
  documents": a short top level, units per owner, slices for focus (never files),
  a prose budget. A tool bug is reported with a repro, never worked around, and
  acknowledged only with the user's consent and a `sigil bug:` reason. The words
  that read as permission to fork ("test-driven", "acceptance tests", "tested
  alone", "measured, if you tried it on a copy", "Multi-file systems … mark the
  copies", `#!spec` "binding") are replaced.
- **Design lint.** SGL196 `prose-heavy` (info, every mode, never blocks): comments
  past a third of the lines, a comment run over 12 lines, a section that draws no
  node. SGL197 `prose-definition` (warn): `X := plain words` draws nothing, whatever
  the head (`|S|` and `<E>` too). SGL198 `error-route-dead-end` (warn in `#!spec`,
  info otherwise): a bare `!>` (no call) into a component with no flow out, expansion, subtree or machine. SGL199 `see-link`
  (warn): a `# see: PATH` that does not exist beside the file. SGL097 (info): a
  `#%` limit written at its default. The examples.md flat examples agent-memory and
  judge-loop no longer give SGC177, and examples 02, 12 and 13 are rewritten to lint
  clean.
- **`# see: PATH[#anchor]` links.** Only a comment (line) that starts with `see:`
  is a link. The export copies each link into the component's `.md` under
  "## See" and into `system.json` (`see`, omitted when empty; a component's hash
  changes only when it has such links). `sigil view FILE` lints with the file's
  folder, so its lint line matches `sigil lint FILE` for SGL199.
- **Shared contracts.** `# shared: OTHER.sigil` above declarations two separately
  shipped documents share; `sigil lint --deep` checks each data shape (same fields
  in order), store (same `~` / `*`) and event in scope against OTHER (SGL098, warn).
  Nothing is imported.
- **The promotion preview.** `sigil export` on a sketch or craft document lists the
  mode line, then everything that would block it as a spec (lint and check with the
  document read as `#!spec`); `--dry-run` previews promotion and writes nothing.
- **`budget` is a simulator limit**: `#% budget=N` (ceiling 100000),
  `--limit budget=N`; `check --json` `limit_sources` includes it.
- **`sigil view --no-legend`**: `--once` now prints the view's legend (the graph's
  `arrows …` rows included); `--no-legend` drops it.
- **`--slices` rows carry their lines and prose share**: `KIND NAME  :LINE-END  N
  nodes  P% prose[  = ALIAS][  in OWNER]`; JSON adds `end` and `comments`. A
  section's size counts distinct nodes at every level, and a section whose only
  part is one unit at any depth shows `= [Unit]` and focuses that unit.
- **The viewer finds cmux.** Inside cmux, `multiplex` opens `cmux new-split right`
  beside the session's own surface. cmux is detected when CMUX_WORKSPACE_ID and
  CMUX_SURFACE_ID are set and CMUX_SOCKET_PATH (else CMUX_SOCKET, else
  /tmp/cmux.sock) is a socket. When nothing at all is at that path (the `cmux ssh`
  relay), one `cmux ping` decides. It is checked after Herdr Core and herdr and
  before `TMUX`, which `cmux claude-teams` fakes. A `TMUX` with no
  CMUX_CLAUDE_TEAMS_CMUX_BIN is a real tmux started inside cmux, so tmux wins.
  `placement tab` opens a cmux tab (`cmux new-surface --type terminal --focus
  false`) in the session's own pane. That pane is the `caller` pane named by
  `cmux identify --json`, never the focused pane. If identify names no caller
  pane, the reply says so and suggests `/sigil-pane placement split`. The skill's
  **Where am I?** table has a cmux row, between herdr and tmux.
- **`asked: true`.** The viewer tool (Claude Code `view`, pi `sigil_view`) takes
  `asked`: true when the person asked to see the design this turn. In pi the widget
  then opens at any width. In Claude Code the engine decides whether a pane opened
  by a tool is seated; when it is not, the reply says "Claude Code did not seat it
  (…)" and names /sigil-pane.

- **Slices: draw one piece of a large design.** `sigil view FILE --focus SPEC`
  draws one slice in any view, with `--sim`, `--checks` and `--run`: a
  `--- section ---` by title, level (`L2`), prefix or substring; a unit
  (`[Narrator]`, `{Quest}`, a `\-` tree root) with its expansion, subtree and
  machine; a glyph and its neighbours (`[Worker]+2`); `#A-B` lines; several joined
  by commas. A node lives in the section where it is *defined* (`X := …`,
  `state X { … }`), else where it is first *declared* (a bare declaration such as
  `~|Focus| @write(…)`, a tree root or `\-` entry), and only then where it is
  first written, so a node an earlier section only calls is a stub there. Stubs, the far ends of the flows that leave the
  slice, are drawn muted and unfilled with ` ⋯`. The run is the whole design's
  (the run view folds the other lanes into `⋯ outside the slice (n)`); lint and
  the checks stay whole-document and say how many are in the slice. A spec that
  names nothing exits 2 and lists the slices. `sigil view FILE --slices [--json]`
  lists them (sections, units, state machines, trees; `= [X]` when a section is
  one unit). Live: `/` picks a slice, `{` `}` step through them, `F` clears; a
  save re-resolves it, and a renamed section falls back to the whole document
  with a footer line. `sigil frames draw --focus`, the follow control's
  `"focus"`, and the viewer tool's `focus` field (Claude Code and pi; its reply
  lists the slice names) do the same.
- **`Graph.defs`**: where each node is defined (its `:=` or `state` header line),
  for slices now and for section banners later.

### Changed

- **Compensations through an event.** SGC121 and SGC122 follow a `!>` into an
  event to the calls hung off it (`!> <Failed>` then `<Failed> -> [Inventory] :
  release(…)`): the compensation satisfies SGC121, and SGC122 asks whether it is
  retried, as it does for `!> [Inventory] : release(…)`.
- **SGL198** fires only on a bare `!> [X]`: a `!>` that calls the component is a
  compensation. Its fix names an event for the outcome, or the call.
- **SGL197** reads every `:=` head, stores and events included
  (`|PROV| := immutable JSON-LD store`), and a trailing aside in parentheses.
- **The skill: lift, don't copy.** Shared behaviour is one unit wired to every
  user, lifted at its second use, in wiring only, shown as a `--focus` slice and
  exported on approval; spikes are modeled or deleted before a task is done; a
  new craft proposes a design-contract block for the repo's AGENTS.md once.
- **The skill** says how to work on a large document (`--structure`, `--slices`,
  one slice at a time with `focus`, say which slice is open), that a `---`
  section is a label and parts a section owns go in `[Section] := { … }` or
  `\->` children (the tree view reads ownership only from those), a prose
  budget for comments, `!>` to an event or handler (never an outcome named as a
  component), `[X] := free text` is no definition, an acknowledgement's reason is
  about the design (a tool misreading is a bug to report), `#%` keys are
  simulator caps, and shared stores across files.
- The live view names Enter, Esc and Backspace keys (the slice picker reads them).
- **SGC090 never asks whether the exploration is enough evidence.** Each ask says
  whether it blocks. The budget fix starts "nothing needed to export", then names a
  covering `--budget N` (and `#% budget=N` within the document ceiling) or says
  none is known. With `--overlaps N`, the overlap runs past N are no longer counted
  as left unrun by the budget.
- **SGC177 `large-unit` counts components only** (actors, data shapes, events and
  stores are the unit's contract). `--structure` unit rows read `NAME  KIND ·
  5 components · 26 shapes · 5 events · 8 stores · N internal flows`; the section
  is "units over 9 components"; JSON units add `kinds`, and `large` rows are
  `{"unit", "components"}`.
- **A data shape lives where it is written**: `{X} := { … }` at a level declares
  `{X}` there, so units that carry it depend on that level (no phantom cycle).
- **Spaced shapes parse**: `{S} := { a, b: {X}, c: {Y} }` reads as the unspaced
  form does.
- **Acknowledgements are never part of a description**: document-wide
  `# accepts:` lines no longer show inside the document's ¶ note.
- **A finding anchored on a node's first line** now points at its declaration or
  tree entry when that comes first (SGC090's spawn ceiling on the `\-*` entry;
  unbounded-buffer on the store's declaration).
- **`docs/tools.md`** states the document's limit ceiling (it said there was
  none).

### View

- **The live view fits the pane, centred, with no keys.** Under the drawing: one
  legend row and a hint row with the lint count (`? keys · l lint: OK`); `?` shows
  the keys and the legend (`… N more` when the pane is short), `l` the lint panel;
  the chrome takes at most a third of the pane. `--layout auto` judges the wrapped
  drawing: wrap when it fits across and grows at most half again as tall, else pan.
  A drawing narrower than the window is centred across and top-aligned; panned, it
  opens on the design's entry, and a section's title stays readable while panned.
  A resize (an hc view's first attach) re-fits unless you panned; `o` / `f`
  re-home the same way. `z` centres across, `g` goes home.
- **Hosts centre too.** `sigil frames draw` returns `home_x`; the Claude Code pane
  and the pi widget centre a narrow drawing and open a panned one at `home_x`, and
  it stays where the person pans it until the next request. Its graph legend stays
  the compact-boxes row only.
- **Sections in every view follow the homes**: the tree rules each section once,
  closes a state machine with a plain rule when more of its section follows, and
  lists "sections without parts"; graph, flow and slices place declared nodes in
  their declaration's section.
- **One meaning per glyph**: loop frames lose `↺` (`╭╌ loop @while … ╌╮`), the run
  ruler marks a loop's next iteration `i2`, a state's self-transition is `↶` ("to
  itself"), and `↺` is a self-call only.
- The summary counts units and shapes apart (`1 unit, 23 shapes`), and `--sim
  list` keeps two spaces between a long name and its label.
- **Compact graph boxes.** `sigil view --graph --boxes compact` draws each box as
  one row: its label alone, the brackets carrying the shape a border would (`~` a
  mutable, `*` a stream, `‹N›` a role, a state `⟨Paid⟩`, a chip between `┆ ┆`). A
  self-call's stub hangs under the label and a join bar is one row. `--boxes auto`
  (the default) compacts a drawing too wide for its width before wrapping its
  layers, and live (or in a pane with a height) one too tall for the window;
  `full` never compacts. Compact boxes add a legend row under a `--once` drawing.
  `--compact` now means the view's compact form: the tree's spacing as before, and
  compact graph boxes; with `--flow` or `--run`, which are compact already, it says
  so on stderr.
- **Tree wire density.** `sigil view --tree --wires bundle` puts every flow of one
  kind and colour into one target (or out of one source) on one trunk lane: a `●`
  on each source row and one `◀` (or the reverse), never many to many; each call's
  chip stays on its own row and a run's token starts from its own source. `quiet`
  also writes the lanes into data and events after the source's label (`→ {Plan}
  › <Paid>`); `off` draws no gutter, only each row's counts (`→3 ◀2`). `--wires
  auto` (the default) draws all, else the first of bundle, folded plugs, quiet and
  off that fits the width; `all` is the old drawing.
- **Key `b`** cycles the graph's boxes (auto → compact → full) and the tree's wires
  (auto → bundle → quiet → off → all); the status bar says what is drawn
  (`boxes auto→compact`, `wires auto→bundle`).
- `sigil frames draw` takes `--boxes` and `--wires`; a graph with boxes auto fits
  its boxes to `--height` too.
- A tree lane whose far end is a slice's boundary stub (`--focus`) draws no vertical: its live row ends in a plug naming the stub
  (`→ [SagaRunner] ⋯`), and a stub row no lane is left on is not drawn.
- Goldens: the graphs wider than their width (`coverage`, `examples-14-judge-loop`,
  the `graph-width-60` drawings) now draw compact boxes; the dense trees
  (`coverage`, `examples-12-agent-memory`, `06-overlap --access`) draw trunks. New
  variants `graph-compact`, `tree-wires-bundle` and `tree-wires-quiet`.

### Fixes

The first six are problems an agent met using 0.7.1 on a real two-spec design
(pi-sidequest's `pipeline.sigil` and `widget.sigil`).

- **`sigil check` (and the export gate) no longer crash on a field branch
  under a bounded call.** SGC103's duration walk met the `Decide` item a
  `branch on {X}.f` written between two flows of one source places in that
  body, and read it as a block region (`AttributeError: 'Decide' object has no
  attribute 'block'`). A placed branch now takes its slowest arm, as the run
  takes one arm there, so a deadline shorter than that arm's work is still found.
- **A record with both a shape and a lifecycle keeps its machine.**
  `{Quest} := { id, state }` beside `state {Quest} { … }` hung the machine
  inside the shape's empty expansion as an anonymous `states` part, so checks
  and scenarios named it `states` (two such records collided). A `:=` that only
  gives a shape now leaves the machine as the record's own; an owner whose `:=`
  holds members still nests its machine beside them.
- **A data shape is not zoomed into a nested unit.** A `{D} := { … }` written in
  a section after `--- L3 ---` (a `--- Shapes ---` section takes the level
  before it) was placed inside the L2 expansion naming {D}, as a `--- Lk ---`
  expansion details its namesake, so that unit owned {D} and every unit {D}
  reached leaned on it. Shapes now stay where they are written.
- **A zoomed expansion's unit findings land on its header.** An `[X] := {`
  under `--- L3 ---` that details the [X] of an L2 expansion had no header line
  in the structure reading, so its `large-unit` / `unit-cycle` finding was said
  on the document's first statement and an acknowledgement on its own header
  read as unused (SGC003).
- **A structure cycle says when carried data makes it.** `sigil view
  --structure` and SGC176 list, for a flow that makes a dependency only by the
  `{D}` it carries (the receiver leans on {D}'s home), what it carries
  (`[Dispatcher] -> [Agent]  (line 228)  carries {TaskSlice}`; `"carries"` in
  `--json`), so such a cycle no longer reads as a phantom.
- **One export folder holds one spec's export.** Exporting a second spec into a
  folder holding another spec's export read as a re-export and removed the
  first one's systems. It is now refused (exit 2, nothing touched, a dry run
  too), naming both specs. A renamed spec file re-exported into its old folder
  takes `--renamed-from OLD.sigil`, refused while OLD.sigil still exists (its
  delta still reports the rename); `manifest.json` and `delta.json` are
  unchanged.
- **The viewer finds Herdr Core.** Inside Herdr Core (`hc`) neither `HERDR_ENV`
  nor `TMUX` is set, so the Claude Code mod and the pi extension said "no
  multiplexer" there and `display auto` drew in the pane or widget. Both now take
  `HC_TERMINAL_ID` with a live socket in `HC_TERMINAL_SOCKET` as Herdr Core, ahead
  of herdr, tmux and zellij (a stale socket falls through to them). hc has no
  splits or tabs, so `multiplex` starts one background terminal,
  `hc run --bg --no-notify --rm --name sigil-<terminal id> -- … frames follow
  CONTROL`, for either placement. Its exit types no note into the agent, and it
  ends with the agent's terminal. The reply tells the agent to pass on
  `hc attach NAME`, since nothing shows the terminal until the person opens it. A
  live terminal by that name that is already following a view's control file is
  reused, also after a reload. One running anything else is reported in the
  reply and left alone. `/sigil-pane display` says `(hc detected)`.
- **One pathway for a live view started by hand.** The skill's "Showing the
  user" has a **Where am I?** table: in order, how to tell Herdr Core, herdr,
  cmux, tmux, zellij or none apart, the command that starts (or reuses) the view in
  each, and what to tell the user. Every row runs `sigil frames follow CONTROL`,
  so the view can be pointed at another file, view or run without opening a
  second one. It also notes the herdr trap: `herdr pane current` succeeds outside
  herdr. The README, `docs/tools.md` and the plugin READMEs now link to the table
  instead of each listing "herdr, tmux or zellij".
- The pi extension's test driver also clears `HC_TERMINAL_*`, `HERDR_PANE_ID`,
  `CMUX_*` and `TMUX_PANE`, so its results no longer depend on the multiplexer the
  tests run in.
- In the Claude Code mod, Herdr Core's HC_TERMINAL_SOCKET must now be a socket,
  not just any file at that path (the same test as cmux's).
- The Claude Code pane's ◀ / ▶ pan from where the last press left the drawing, so
  presses before a redraw all count.

## 0.7.1 — 2026-11-05

A patch for the cure pin. cure's public history was rewritten after 0.7.0 (its
library files are unchanged), so sigil now pins cure's rewritten commit `ee48c99`,
whose `cure/` tree is byte for byte the one 0.7.0 drew with. Nothing sigil draws
or prints changed.

### Fixes

- **Pinning cure no longer needs anything from cure but its code and its spec.**
  `sigil/vendor/sync_cure.py` used to read the cure system hashes in
  `cure.systems.json` from an export folder kept in cure's repository, which the
  rewrite removed. It now works them out itself: it reads `cure.sigil` at the
  pinned commit and exports it with this checkout's sigil. cure, which sits
  upstream of sigil, carries no sigil hashes. At `ee48c99` every hash is the one
  0.7.0 locked.
- **The lock names `ee48c99`** (was `25d1f4f`). A 0.7.0 source checkout names a
  commit that is no longer on cure's main; GitHub may stop serving it, and then
  `store.py install` from that checkout fails. The 0.7.0 plugin archives carry
  their own cure and keep working. Upgrade a checkout to 0.7.1 to install cure.

## 0.7.0 — 2026-11-04

sigil's drawings now stand on cure, the terminal UI library sigil shares with
construct (it began as a port of sigil's own viewer). There is one cure, not a copy
per project: sigil's repository keeps only a lock naming cure's commit, a checkout
loads cure from a store shared with construct, and every plugin archive carries its
own copy. sigil keeps no second version of what cure does: cell widths, theme
parsing and row packing are cure's. Every golden drawing, `view --once`, `sigil
highlight` (ANSI and `--json`) and the `sigil frames draw` JSON for every example
are byte for byte as in 0.6.12, and the shipped themes read the same.

### Changed

- **The live view** (`sigil view` in a terminal) runs on cure's terminal, input,
  display, clock, viewport and file watch:
  - it repaints only the cells that changed, not the whole screen;
  - it draws in the colours the terminal says it shows: 24-bit when `COLORTERM`
    or `TERM` says so, else the nearest of 256 or 16 colours, and none at all when
    `NO_COLOR` is set (an empty `NO_COLOR` counts as unset). It used to send
    24-bit colour to every terminal. `--once`, `frames` and `highlight` are
    unchanged;
  - ctrl+z suspends it and `fg` brings it back, redrawn;
  - following a run makes the smallest move that brings the action into view (a
    span wider than the window no longer shifts it on every frame);
  - a save that keeps the file's size and modification time (an atomic rename) is
    seen too;
  - text a terminal pastes is read as the keys it holds;
  - `-` / `+` time the next frame from the key press, and changing the speed, the
    frame or the document keeps the next frame's time.
  SIGTERM and SIGHUP still exit 128+signal with the terminal restored.
- **One width rule, grapheme clusters, from the kit to every host.** A cluster
  takes one cell or a wide pair: an emoji ZWJ sequence, a flag, an emoji with its
  variation selector, a letter with its combining marks, a Hangul syllable written
  as jamo. sigil used to measure code point by code point, so such text could
  draw a cell or two wider than it shows. `sigil frames` sends a long cluster's
  first code point in its cell and the whole cluster in a side table (a
  `"clusters"` key, only when a drawing holds one; a host may ignore it). The
  Claude Code pane, pi and the page draw the cluster whole. No golden drawing
  changed.
- **Themes are read by cure's YAML grammar.** The shipped themes read exactly as
  before, but a theme of your own may now be refused or read differently:
  - a value starting with `#` must be quoted (`bg: '#0d1117'`); unquoted, it used
    to read as an empty value with a comment;
  - a plain value starting with `@` `` ` `` `|` `>` `!` `*` `&` `%` `[` or `{`
    must be quoted;
  - a key is letters, digits, `_` and `-`, quoted or not (`"!>": red` is an
    error);
  - a dotted key is a path: `ui.bar: x` sets `bar` under `ui`. A path given both
    a value and a map is an error, across `extends` too (a child's map over a
    parent's value used to replace it);
  - a control character (a lone carriage return, a form feed, an escape, NEL…)
    in a value or a comment is an error, and so is a `\t` escape in a
    double-quoted value; a tab may follow the colon;
  - error messages are cure's (`FILE:LINE: reason`).
  The page reads themes by the same grammar.
- **Inside the drawings:** `kit` takes its cell widths, stroke glyphs, colour
  maths and frame memo from cure; `frames` packs every row with cure's Wire (its
  own packer is gone); `themes` parses with cure (its own YAML reader is gone);
  `highlight` writes its colour escapes through cure's SGR. The canvas grid, the
  views' layouts, roles and the sim player's choices stay sigil's.

### Packaging

- **cure comes from one store.** `sigil/vendor/cure.lock` names cure's commit
  (25d1f4f) and its source, https://github.com/no-tably/cure.git, in cure's lock
  format. `sigil/vendor/supply/` holds cure's own loader and store, byte for byte.
  The cure tree is not in sigil's repository. From a checkout, sigil loads it from
  `$CURE_STORE/<commit>/cure` (default `~/.local/share/cure`), the store construct
  uses too. Install it once with:

  ```sh
  python3 sigil/vendor/supply/store.py install 25d1f4f3f1fba4a0fc5ebda01ef69a78facd055d \
      --from https://github.com/no-tably/cure.git
  ```

  A drawing command without it stops with that command in its message (`lint`,
  `check` and `export` don't need cure). A store folder holding another commit is
  refused, never used.
- **Every plugin archive carries its own cure**, copied from the store by
  `build.py`, so an installed plugin needs no store. `build.py --check` refuses a
  copy at another commit, or one whose files differ from the store's.
- `sigil/vendor/sync_cure.py REV [--from SOURCE] [--store DIR]` pins a new commit:
  it installs it into the store, copies cure's loader and store, and rewrites the
  lock and `cure.systems.json` (the hashes of the 17 cure systems sigil stands on,
  so a re-pin shows which ones moved). The goldens decide whether sigil takes it.
- CI and the page build install the lock's commit into the store before they run.
  The playground loads only cure's `core` and `draw`.
- Only `sigil/present` imports cure: `lint`, `check` and `export` never load it
  (`tests/test_spine.py`, `tests/test_vendor.py`). Still the Python 3 standard
  library only: cure is too.

### Known

- Commands start slower than in 0.6.12 (02-shop, median of 15 runs): `view --once`
  164 → 233 ms, `frames draw` 162 → 237 ms, `highlight` 90 → 129 ms, `themes` 54 →
  103 ms (loading cure's styles loads all of cure's core). `frames draw` of 02-shop's
  happy run takes 0.20 → 0.32 s.
- A drawing command that cannot find cure prints a Python traceback ending in the
  install command, not a one-line message.

## 0.6.12 — 2026-11-02

A comment on a flow line now describes the flow in the export, as the drawings
already showed it. Plus the leftovers from 0.6.11: a failed first export no longer
blocks the next one, and lint, the graph view, the run view and the export model
stay fast on very large input.

### Changed

- **A flow line's comment describes the flow.** In
  `[Order_Book] -> [Match] : fill({Order})   # in price order` the comment says how
  the flow behaves, but the export put it in `[Order_Book]`'s description. Now each
  flow the line drew keeps it as its `note`: in `system.json` (flow entries and each
  component's interface entries) and after the flow on the Markdown pages. A chain or
  fan-out line gives every flow it drew the same note; a continued trailing comment
  and a comment indented under a statement count too. A line that draws no flow (a
  declaration, a tree branch, a state transition) and a self-call line still
  describe their first node, and a comment above a statement is unchanged.
  **Hashes:** a note is in the body hash of both ends of its flow and of each system
  listing it, never in an interface hash: a re-export marks the systems whose
  flow-line comments moved `rebuild`, and no recheck spreads from it. In the bundled example
  `07-export`, the comment on `[Storefront] !> (Shopper)` moved from Storefront's
  description to that flow; the bodies of the top system, Shopper and Storefront
  moved, no interface did.
- **Mermaid:** a data shape with no body (or fields only) and an empty `[A] := { }`
  are drawn as their node, not as an empty subgraph.

### Fixes

- **A failed first export leaves nothing behind.** When `--out` was missing or empty
  and the write failed (or was interrupted), the half-written folder had no
  `manifest.json`, so every later export into it was refused until you emptied it by
  hand. Now the export removes exactly the files it wrote and the folders it made. A
  failed re-export keeps the earlier manifest, as before.
- **Linear on very large input.**
  - `lint` on one line holding a 150,000-edge chain: 42 s → 4.9 s. Lines with a
    modifier, `?` or `×2` on each of many edges scale the same way.
  - The graph view on a 4000-level expansion chain: 48 s → 6.4 s.
  - The run view on a 10,000-iteration loop: 179 s → 20 s (most of it is now the
    run itself).
  - The export model at 800 levels of nesting: 13 s → 0.5 s; a re-export at 500
    levels: 72 s → 1.5 s.
  No output changed.
- **`highlight --stream`** answers a request line longer than 128 MiB with an error
  (`{"id": null, "error": …}`) without reading it in full, and the session goes on.
- **The page's theme reader** has the same limits as sigil's (nesting depth, an
  `extends` chain, 1 MiB, UTF-8) and sets only the entries sigil's own theme reader
  accepts, so a malformed theme can't inject CSS.
- **Out of memory** is a one-line message (exit 2), not a Python traceback. Lower the
  run limits (`--limit`, or the `#%` line) for very large input.

### Docs

- language.md "Descriptions" and docs/tools.md (`note` in the flow schema) say how a
  flow line's comment is read; docs/tools.md says JSON outputs keep names raw on
  purpose (escape them for display); the page's skill cards name `sigil highlight`.

## 0.6.11 — 2026-10-31

A hardening release. A robustness probe fed sigil broken, hostile and very large
input (bad bytes, hidden characters, deep nesting, huge limits, symbolic links in an
export folder) and found 22 ways to get a traceback, exhaust memory, hang, or write
where it should not. Each one is fixed, with a test that failed before. A file
someone else wrote can now be opened in any command without that risk.

### New

- **SGL195** (error): a name holding a control character (ESC, BEL, a tab inside
  brackets …) or an invisible format character (a bidi override, a zero-width space
  or joiner, a byte-order mark, a soft hyphen; an emoji's zero-width joiner too). The
  first garbles the terminal the name is printed in; the second makes `[A]` and a
  look-alike two different nodes. A name is a glyph's or any other word of a line's
  code (a state, a field, a section title, a modifier's argument); comments, strings
  and `#&` declarations are free text and not judged. Every drawing, run, lint and
  check line and Mermaid export now prints such a character escaped (`[A\u200b]`)
  instead of sending it to the terminal.

### Fixes

- **One way to read a document.** Every command reads text as UTF-8 and nothing
  else: a file that is not says `cannot read F: not UTF-8 (line N: …)` and exits 2,
  where lint, the views, `--mermaid` and `frames draw` stopped with a traceback, and
  one bad byte saved during a live view closed it (it now keeps its last drawing and
  shows the message). A leading byte-order mark is dropped, so it no longer hides the
  `#!` mode line. Lines end only at `\n`, `\r\n` or `\r`, as editors count them,
  so line numbers agree with your editor. A document over 64 MiB is refused.
- **The export stays inside its folder.** It never writes, compares or deletes
  through a symbolic link inside `--out` (before, a linked file or system folder let
  it overwrite or delete files elsewhere); it refuses, exit 2. `--out` itself may
  still be a link.
- **A system keeps its folder.** A new system whose name slugs like an existing
  one's (`[SHOP!]` beside `[Shop]`) took `shop/` and pushed `[Shop]` to `shop-2/`,
  away from its builder's files, and the delta did not say. Now an existing system
  keeps its folder and the newcomer takes the next free `-2`, `-3`. A folder that
  does move (the top renamed) is reported: `moved` in `delta.json` and a `moved`
  line in the summary.
- **Folder names that every file system takes.** A long name (about 43 CJK
  characters was enough) made a folder name over 255 bytes and the export failed
  halfway. Folder names are now at most 100 bytes (a longer one ends in a hash of
  the name), and a Windows device name (`con`, `nul`, `com1` …) gets `-x`.
- **A bare `loop {`** (no header) exported with a traceback; it exports now, and
  SGC153 says "ends `loop`" rather than "loop loop".
- **Deep nesting.** About 1000 nested or chained expansions passed lint and then
  crashed `check` and `view --run`; they run now. A theme nested thousands deep, a
  `manifest.json` or a `highlight --stream` line nested too deep is an error, not a
  crash (a stream session goes on).
- **Limits a document may set.** `#% iterations=100000000 …` let a document make
  every run exhaust memory. A `#%` limit now has a ceiling (1000 for most,
  1,000,000 for `frames` and `activations`, 64 for `depth` and `spawn`, 128 for
  `stack`; the full list is in language.md); above it lint warns (SGL096) and a run
  takes the ceiling. `--limit` is yours and may still go higher.
- **Repeated self-calls.** `[A] -> [B] -> [B] -> … -> [C]` made recursion base cases
  without bound (1000 of them took 3.4 GB). Base cases now count against the
  `activations` limit, and a run past it is cut there (SGC090) like any other.
- **Very large drawings.** A graph, tree or flow drawing over 1,000,000 cells (a
  fan-in of thousands of wires) used gigabytes; the view now shows one "not drawn"
  row saying how large it would be and what to try instead.
- **Slow on long input.** A very long name took seconds to give an id, and many
  acknowledgements made `check` quadratic; both are linear now.
- **Themes.** A theme file must be a regular file (a FIFO hung the viewer) of at most
  1 MiB, nested at most 16 deep, with an `extends` chain of at most 16. `sigil themes`
  warns on stderr about a colour that is not `#rrggbb` / `#rgb` or a section or role
  the viewer does not use.
- **`frames draw --width 0`** (or negative) was a traceback; the width must be at
  least 1, as in `sigil view`.
- **`frames follow`** never writes its alive file or reads the control file through
  a symbolic link, and reads the very file it checked.
- **A bare dialect name is a name only.** `--dialect foo` or `SIGIL_DIALECT=foo` ran
  `./foo/dialect.py` when the working directory had one, so an untrusted checkout
  could run code. A name is now looked up by name only (`sigil-foo/` next to
  sigil's own folder, then `SIGIL_DIALECT_PATH`); write a path (`./foo`,
  `foo/dialect.py`) to load a file.

### Output changes on purpose

- SGC153's text for a bare `loop {`: "ends `loop`" (was "ends `loop loop`").
- `delta.json` gains `moved` {from, to} on a system whose folder moved, and the
  summary a `moved` line.
- New refusals, exit 2: a symbolic link where the export would write; a manifest
  whose systems share a folder or nested too deep; a document over 64 MiB; a theme
  that is not a regular file, over 1 MiB, nested over 16 deep or extending over 16
  themes; `frames draw --width` below 1.
- `cannot read F: not UTF-8 (line N: …)` in every command, where most gave a
  traceback.
- A form feed, NEL, U+2028 or U+2029 no longer ends a line (rare; line numbers after
  one move up).
- A leading byte-order mark is dropped (the mode line after it is read).
- A drawing over 1,000,000 cells is one "not drawn" row.
- `sigil themes` prints warnings on stderr (the JSON is unchanged).
- A bare dialect name no longer loads a folder of that name in the working directory.
- A run whose base cases outnumber its `activations` limit is cut there (SGC090).
- SGL096 is also a warning, for a `#%` limit above its ceiling.
- Names with control or format characters print escaped (and lint as SGL195).

### Left

- A first export that fails partway (a disk full, say) still leaves a folder with no
  manifest, which later exports refuse; empty it by hand.
- Very deep nesting (1000+ levels) no longer crashes but is still slow in the export
  model and the graph view.
- JSON outputs (`--json`, `frames draw`, `highlight --json`) keep names as written,
  hidden characters included; a host prints them its own way.
- The page's JavaScript theme parser does not enforce the new theme limits.
- `highlight --stream` has no cap on a line's length.

## 0.6.10 — 2026-10-30

Three gaps construct hit while writing its question gateway: a field the shape never
declared, a set of one, and a comparison the docs promised. Each cost it a workaround
or went unnoticed.

### New

- **SGL194** (warn): a `{X}.f` that names no field of X's shape. Once a data glyph
  declares its fields (`{Brief} := { title, note? }`), a `.f` written after it
  anywhere names one of them: in a flow, a `?>` guard, a `branch on`, a loop's
  condition or an `@inv`. `branch on {Brief}.gateway` with no `gateway` in the shape
  linted clean before. Every expansion of X counts together, `{Doc}.Meta.path` is
  judged by `Meta`, and a glyph that owns a `state` block also reads `.state`. A glyph
  with no shape is not judged.

### Fixes

- **A set of one needs no comma.** Braces right after `∈` or `∉` are a set whatever
  they hold, so `{Question}.state ∈ {Proposed}` is a one-member set, in a guard, a
  `branch on`, a loop's condition and an `@inv`. Before, `{Proposed}` read as a data
  glyph: lint passed, but drawings, `export --mermaid` and the export showed a
  `Proposed` part that is not in the design. The `{Proposed,}` workaround still reads
  the same and can go. `sigil highlight` and the editor grammars (TextMate, Sublime,
  Vim, Pygments) paint it as a set too. Braces anywhere else read as before.
- **A guard can compare a field.** `?> {Fact}.state = live -> [E]` was a lint error
  (SGL131, "`=` is not an arrow") although language.md shows that form. A comparison
  after a `.field` (`=`, `!=`, `==`, `>=`, `<=`, `>`, `<`) now reads as `∈` does and
  draws the same flow. `branch on`, `@while` and `@inv` already read it.

## 0.6.9 — 2026-10-29

Most of this release fixes what cure and construct hit while their specs caught up with
their code: each one cost them a workaround or an acknowledgement. A design can now
keep its simulator limits in the document, and an export says which sigil wrote it.

### New

- **Limits in the document.** A `name=N` word on the `#%` line is a simulator limit:
  `#% daemon frames=300000 activations=80000`, or `#% frames=300000` alone (the names
  are `--limit`'s; N at least 1). `sigil check`, the export gate, `sigil view`
  (`--sim`, `--run`, `--once`, live) and `sigil frames draw` all start from them, so a
  host's pane with no flag runs the design at the limits it needs. The defaults
  (grown to the document's size) come first, then the document's limits as written,
  then `--limit`, which now *sets* a limit over the document's own: a flag wins,
  whether it raises or lowers one. `check --json` gains `limit_sources` after
  `limits` (each limit's source: `default`, `scaled`, `document` or `flag`).
  SGC090's fix names both ways (`#% frames=N` in the document, or `--limit
  frames=N`).
- **`sigil --version`** prints `sigil X.Y.Z`. An export's `manifest.json` names the
  sigil that wrote it (`"sigil": "X.Y.Z"`, after `"sigil_export"`). No hash reads it
  and the delta ignores it, so a new sigil marks nothing to rebuild; a builder that
  wants to re-export on a new sigil compares it itself.

### Fixes

- **A branch in an expansion runs where it is written.** A field branch (`branch on
  {X}.f`) inside an expansion took over the expansion's entry, so flows written
  before it, and a call beside it, never ran; and an arm's call never entered the
  callee's own expansion. Now a branch between two flows of one source decides
  between them (as since 0.6.4); otherwise it decides in the part that has its
  subject, right after the last flow written before it that gives the subject
  (carries or returns `{X}`, or flows into it) and reaches the branch's arms, in that
  flow's episode. An arm's call is a call like any other: the callee runs its
  expansion, body and branches in its own unit, so a failure there is routed as
  anywhere else. The same holds for `->`, `~>` and gates, in a run and in the
  failure routes the checks read. A design whose arms call into an expansion now
  runs more of itself (construct's happy run: 9421 → 23066 frames), so watch its
  limits.
- **An acknowledgement that covered a finding is never stale.** `ack-unused`
  (SGC003) counted only findings with a one-failure witness, so an acknowledgement
  covering a cut or a stalled join that needs two failures was both accepted and
  called stale, a warning that blocked export in spec. Now any finding it covers
  counts. In craft (`--k 1`), an acknowledgement of a behavioural rule (SGC090,
  203–206, or a dialect rule whose findings carry a k) that covers nothing is an
  info hint naming the k instead of a warning, since spec's deeper runs may need it;
  a static rule's is still a warning.
- **An acknowledgement trailing a `#&` line is read.** `#& name {   # accepts: rule
  — reason` covers the declaration (its block, or its line when it opens none),
  exactly as one on the line above it, and is judged by `ack-unknown-rule`,
  `ack-without-reason` and `ack-unused`. The declaration's body stays as written
  (no hash moves); any other comment trailing a `#&` line stays the dialect's text.
- **Export readings.**
  - A branch's or loop's subject (`branch on {X}.f`, `loop @each x of {Xs}`,
    `loop @while |Q|.…`) is a read: a level that names a part only so is none of its
    systems, and a part every level names only so is no component (no page, no home,
    no dependency), so a subject no longer makes false unit cycles or a data page in
    the wrong unit. It stays a node in the drawings and the runs, and `large-unit`
    no longer counts it (a test fixture's top level: 13 → 12 members).
  - A flow on from a `?>` guard's data subject is the guard's caller's:
    `[Orch] ?> {Job}.ready -> [Builders]` exports as `[Orch] -> [Builders]` (the
    `?>` edge is still exported), not as a call from `{Job}`. Such a guarded call
    across a boundary with no payload or return is now `untyped-boundary` (SGC402).
  - A comment on a data shape's field (`note?   # one line`) joins the data's
    description ("`note?`: one line"). It moves the body hash of the data and of
    its home system, never an interface hash.
  - An acknowledgement of a unit's own finding (`unit-cycle`, `large-unit`) on an
    expansion's header (trailing it, on the line above, or on its `}`) is the
    unit's: `system.json` lists it under `accepts`, the system README under
    "Acknowledgements (on its header)", and the face's page carries it, instead of
    every member's requirements. Any other rule acknowledged on a unit's header
    still goes on each covered member. A re-export of a spec that writes one moves
    the members' and the unit's body hashes once.
- **Check uses far less memory.** Explored runs keep only the facts the trace rules
  read, so construct's spec at its limits takes 0.35 GB instead of 3.0 GB, with the
  same findings for the same runs (201 s against 192 s: with the branch fix above its
  runs now do the work they skipped before; the memory change alone made it 154 s).
- **`view --sim all` holds one run at a time.** The table keeps each run's facts, not
  its events, so a large spec's table no longer takes gigabytes (a construct draft:
  5.9 GB, now 0.36 GB), with the same output.

### New lint rule

- **SGL096** (error): a limit on the `#%` line the simulator refuses: an unknown
  name, a value below 1, a word that is not `NAME=N`, or a name written twice. A run
  ignores a bad one (and takes the first of a doubled one); a bad limit blocks
  export.

## 0.6.8 — 2026-10-28

- **A field is never a node.** In a data shape, `{Meta}`, `{Meta}?` and `rows: {Row}` all name a
  nested shape and draw nothing, whether the shape is written on one line or several. To make a
  glyph a part, write it in a flow or give it its own shape. `system.json` keeps a field glyph's
  name as written (`{Méta}`, `{Page<T>}` were mangled before).
- **Replayed events say so.** A run that starts a machine in a later state replays the events on
  its way there; `--sim all`, the log and the narration now say `replayed:` for those, as SGC203
  already counted them, instead of `ignored:`.
- **`check --json` lists the state starts** it ran (`"state_starts": {"ran": […], "left_out": N}`,
  only when there are any).
- construct's check is ~7% slower than in 0.6.4 because of the seven state-start runs 0.6.5 added
  (measured: no repeated work); unchanged.

## 0.6.7 — 2026-10-28

Data can say what it holds: a data glyph's expansion lists its field names, and an
export counts those shapes in the interface, so a field added reaches every part
that reads the data. Sets like `{pending, active}` are values everywhere, and a
command piped into `less` or `head` stops quietly.

### New

- **Data shapes.** `{Doc} := { path, text, note? }` names the fields of `{Doc}`:
  bare names, comma-separated or one or more to a line. `?` marks a field optional,
  and a data glyph names a nested shape (`rows: {Row}`, or `{Meta}` alone). Shapes
  hold names only, no types or values. A data expansion is the data's shape, not a
  system: an export gives it no folder, and `{Doc}` stays a component where it was.
  See "Data shapes" in language.md.

- **Interfaces cover shapes.** A system's interface hash now covers the shapes of
  the data its boundary flows carry and the data its face's tree holds (`\-& {X}`
  at any depth); a component's covers the shapes its flows carry, its own shape, and
  its own `\-&` data. Carried data counts only when its shape is written; held data
  counts by name even without one. Field order, one line or many, and comments move
  no interface hash; adding, removing or renaming a field, or a `?`, does. So after
  a field is added, a re-export rebuilds the systems that carry or hold the data and
  rechecks the systems that depend on them. `system.json` lists each system's and
  component's `shapes`.

- **What moves for an existing spec.** A spec with no shapes and no tree data
  exports the same hashes as before. A system whose tree holds data (a face with
  `\-& {X}` children) now has an interface: its interface and body hashes move once,
  so a re-export rebuilds it and rechecks the systems that depend on it. A data
  expansion `{X} := { … }` an earlier export made a system of is `removed`. A system
  described only by a tree, with no data held and no flow in or out, still has an
  empty interface: an interface is what crosses a boundary, so write the flow that
  calls it (`[App] -> [Tab] : view({Board})`).

### Fixes

- **A set is a value, never a glyph.** `{pending, active}` in a `?>` guard,
  `branch on`, `@while`, `@inv` or a payload was read as a data glyph named
  "pending, active", drawn as a node and as a Mermaid node. A glyph name now never
  holds a comma, so a set makes no node anywhere, and `sigil highlight` colours it
  as the editor grammars already did. `{Cache<K,V>}` stays one glyph, and `{A}, {B}`
  two.
- **A closed pipe ends quietly.** When the reader of a command's output leaves
  early (`sigil highlight FILE | less` quit before the end, `| head`), every
  command now stops with exit 1 and no `BrokenPipeError` traceback.

### New lint rules

- **SGL190** (error): a set as a flow's end (`[A] -> {B, C}`). Write one flow per
  glyph.
- **SGL191** (warn): a bare name outside a data expansion. It used to be dropped
  without a word; a field belongs in its data's shape.
- **SGL192** (error): a field written twice in one shape.
- **SGL193** (warn): a line in a shape that is neither fields nor a flow
  (`rows: {Row} more`). The parser drops it.

## 0.6.6 — 2026-10-27

Sigil colours its own source: a document read the way every other command reads it,
printed in the theme's colours, handed to a host as runs, or served to a live
editor. The editor grammars in `highlight/` are checked against it, and a dialect
can bring its own theme.

### New

- **Highlight a file in the terminal.** `sigil highlight FILE` (or `-` for stdin)
  prints the source in colour: each glyph, arrow, modifier, payload, comment,
  section header, mode line, `#%` kind line and `#&` declaration in the colour its
  role has in the theme, the same colours the drawings use. It reads each line as
  lint, check and the views do (a dialect's syntax too, with `--dialect`), so the
  colours say what sigil takes the text to be; half-typed text highlights as well.
  `--theme` picks the theme, and `NO_COLOR` prints the text plain.

- **Coloured runs for a host.** `sigil highlight FILE --json` prints each line as
  runs of `[text, role, colour]` (a role is a theme path such as
  `syntax.operator` or `kinds.service`) and the state each line ends in, for a host
  that paints the colours itself.

- **A live-editor stream.** `sigil highlight --stream` keeps running and answers
  JSON-lines requests on stdin: an editor sends the lines that changed with the
  state the line above ended in, and gets back their runs and end states, so after
  an edit it highlights only until an end state matches the one it held. A request
  can also switch the theme or the dialect (`{"dialect": NAME}`, `null` for core
  Sigil); a request that fails is answered with an error and changes nothing. The
  protocol is in `sigil highlight --help`.

- **Editor grammars that match.** The grammars in `highlight/` (TextMate for VS
  Code, sublime-syntax for Sublime and bat, vim, the Pygments lexer) are now checked against `sigil highlight`,
  character by character, over the Sigil blocks of language.md and examples.md,
  the site examples and design/sigil.sigil; every remaining difference is named
  and explained.

- **A dialect's own theme.** A dialect can name a colour theme (its `THEME`: a
  theme name, or a YAML file beside the dialect module). `view`, `frames draw` and
  `highlight` use it when the dialect is loaded, so its drawings and its source
  agree. The order is `--theme`, then `SIGIL_THEME`, then the dialect's `THEME`,
  else `sigil`; a `THEME` that cannot be loaded is an error, as a bad `--theme` is.

### Fixes in the editor grammars

- A call's name before its `(` (`charge({Order})`) and an op's verb (`db.put` in
  `op db.put(…)`) are coloured as a call's name (rose), as sigil colours them.
- The names in a `state` block, on one line or many, read as state names (cyan),
  and the one-line `state {S} { … }` is no longer taken for a data glyph.
- `#&` declarations read as sigil reads them: the mark, the name, the rest muted,
  and a `{ … }` body over several lines. The `#%` kind line has its mark and known
  words coloured, and a line-leading `#!` mode line holds its whole line (a comment
  after it included).
- Held text reads as sigil reads it: numbers with units (`30s`), `[${…}]` as a
  list, hyphenated words and calls whole, `^N` then `@policy`, a branch marker's
  `{cond}` and `(N)`, the `_` wildcard, a modifier alias after `×N`.
- A block's `{ }` and a map or list literal's brackets are punctuation, `{ … }`
  with a space is no data glyph, `.field` after a glyph is one name, and a section
  level's `:` belongs to the level.
- A trigger list `-<Paid, Declined>->` and a set `{pending, active}` split at their
  commas (each name its own, the comma punctuation; a set is no data glyph).

### For hosts and dialect authors

- `--json` and `--stream` share one shape (`"sigil_highlight": 1`, per line its
  runs and end carry `[quote, decl, decl_raw, state]`); see `sigil highlight
  --help` and docs/tools.md.
- `sigil frames draw` takes `--dialect` (and colours with that dialect's theme).
- A dialect module may define `THEME` (a theme name, or a YAML path read against
  the module's folder).
- `sigil.present.highlight` is the pure core of it: `lines(text, dialect)`,
  `line(raw, carry, lexicon)`, `edit(…)` (re-highlight after an edit until the
  carry matches) and `colour(role, theme)`.

## 0.6.5 — 2026-10-26

A run can begin a state machine in a later state, so the ways out of that state get
walked and checked; a comment written under a line belongs to that line; and a
re-export asks for a second look at the systems nested inside one whose outside
dependency changed.

### New

- **Begin a state machine in any state.** A scenario part `Owner=State` starts that
  machine in State and plays the episode from its entry as usual: `--sim
  Ticket=Done` walks what `Done` does with each event, which a run from the initial
  state might never reach. It combines with the other parts through `+` (listed
  names, `Entry@t`, field choices: `Ticket.kind=urgent+Ticket=Done`), and the run's
  narration opens with `{Ticket} starts in Done`. An unknown state is refused with
  the owner's states listed; `+` and `$` are no states to begin in.

- **The state starts are listed.** After the overlap runs, the scenario list
  (`--sim list`, `--sim all`, the plugin panes, the playground) holds one run per
  machine state, other than the initial one, that a transition leaves, labelled
  `starts with {Ticket} in Done`.

- **A spec check walks the state starts.** In `#!spec` the behavioural rules run
  them after the failure runs and before the overlap runs, within `--budget` (the
  overlap work cap stays the overlap runs' own), whatever `--overlaps` or the `#%`
  kind says. A finding only such a run shows names it as its witness (`<Nudge>`
  reaches `{Ticket}` while it is `Done` and is dropped in the `Ticket=Done` run),
  and the SGC090 hint counts any it left unrun. An event on the machine's way to
  its start state, arriving again, is the replay of how it got there, not an
  `event-ignored` drop. Sketch and craft checks are unchanged.

### Fixes

- **A comment indented under a line describes that line.** A comment-only line right
  below a statement line that holds no comment and opens no block, indented deeper
  than the statement, is that line's trailing comment (lines below it in the same
  column continue it), as if written at the end of the line. Before, it described
  the next statement instead, and the last statement of a block or file lost it.
  Under a continuation line it goes where that line's trailing comment would. A
  comment at the statement's own column, under a block opener, or between a line and
  its continuation is a comment above what follows, as before. Every view's notes
  and the export's descriptions read it the same way. *Moves:* the body hash of the
  components (and their systems) whose description changes.

- **A re-export rechecks the systems inside one whose outside dependency changed.**
  A nested system's members make up the systems enclosing it, so they use what
  those depend on. When a system an enclosing system depends on, outside that
  enclosing system, changes its interface, the nested system is now `recheck`
  (before: `unchanged`); `because` names the changed system and the new `via` the
  enclosing system it came through (`Store (via Outer)` in the summary). The
  manifest's systems gain `parent` so the delta reads the nesting from the
  manifests; an older manifest without it still compares. `depends_on` stays the
  system's own flows, and no hash moves.

## 0.6.4 — 2026-10-25

Fixes for what large real specs ran into: the export reads homes, the top and
dependencies the way a designer means them, an error route can sit on the call's
own line, and two checks stop flagging designs that are fine.

### Fixes

- **A one-line error route is the call's route.** `[A] -> [B] : run({X}) => {Y} !>
  <Fail>` and `[Worker] -> run({Job}) => <ok> !> <fail>` now mean what `!>` on the
  line under the call means. Before, the route was read as part of the payload (the
  run said "[B] returns {Y} !> <Fail>", and `<Fail>` was sent on every run as an
  entry of its own), or as a route from the returned glyph. Modifiers written after
  the route belong to the route, as on the line under. `[A] -> [B] !> <E>`, with no
  payload or return before the `!>`, is still `[B]`'s route. Lint, every view, the
  simulator and export all read the same graph.

- **A route inside a block is taken.** A call's `!>` inside a `loop` or an `@owns`
  scope now routes that call's failure in the simulator, and `unhandled-failure`
  (SGC201) reads it the same way, so language.md's worker-loop example no longer
  raises a false finding.

- **A field branch decides where it is written.** `branch on {X}.f { … }` between
  two flows of one source used to run after all of that source's flows (its arm
  fired after the record had reached its end). It now runs in the order written.

- **`expansion-escape` (SGC172) reads membership, not mentions.** A part declared
  inside a unit stays that unit's, however an outer level also reaches it, and a
  link stated between anything enclosing one end and anything enclosing the other
  connects them (`[Draw] -> [Core]` covers a member of Draw's unit calling a member
  of Core's). On one real spec this cleared 15 of 16 false findings. The trade-off:
  a member that also acts at the top level is still read as its holder's.

### Export reads differently

These change what `sigil export` writes for the shapes named; other specs export
exactly as before.

- **Homes: a level that only names a part never homes it when another declares it.**
  A part declared in one unit (`[Core] := { [Text] … }`) and named in another unit's
  flows (`[Buffer] := { [Cells] -> [Text] … }`) lives in Core, and Buffer depends on
  Core; before, SGC401 `no-home` blocked the export unless the naming unit was
  nested under the declaring one. Mentions in passing are references too: a block's
  subject (`branch on {X}.f`, a loop's or parallel's subject), an arm's body, a
  borrowed store and a join's member no longer count as a place a part is written
  (a `branch on {Contract}.fit` no longer made `{Contract}` homeless). A part
  declared nowhere still lives in the outer level (never homeless).
  *Moves:* the body hash of each moved component and of the systems it leaves and
  joins; their folders gain or lose its file.

- **A service named as the top is the top.** A top-level `[Shop]` in `shop.sigil`
  (or under `--name shop`) that roots a tree or owns an expansion is the top's face:
  one system, its members and comments the top's. Before, export wrote a `Shop`
  system and a `shop (top)` beside it, in two folders. A store or another kind named
  as the top keeps `NAME (top)`. This reverses 0.6.1's "`--name` renames no
  system": a `--name` that matches such a service makes it the top.
  *Moves:* the top system's hashes, every component of the face's system (now homed
  at the top), and the folders (one instead of two).

- **Data a flow carries is a dependency.** A `{D}` named in a flow's payload, op
  arguments or return, when `{D}` is a homed component, makes both ends' systems
  depend on `{D}`'s system (not their own, nor one enclosing them). Data named only
  in payloads makes none. `depends_on` (manifest, system.json, the index README) and
  `view --structure` gain these links (so `unit-cycle`, SGC176, can now see a cycle
  made through carried data); no hash reads dependencies, so no hash moves,
  but a re-export now reports such a system as `recheck` when that data's system's
  interface moves.

- **A one-line route** (above) changes the payload text of flows that wrote it, so
  their components' and systems' hashes move once.

## 0.6.3 — 2026-10-24

State machines say more in fewer lines, and the end state `$` means what the
checks already told you to write. A design can say what kind of system it is, and
the checks it cannot need step aside. The viewer uses the whole window.

### New

- **Trigger lists.** `S -<A, B>-> T` is `S -<A>-> T` and `S -<B>-> T` on one line,
  and every tool reads it as those lines. One line per state can now say everything
  that state ignores (`Built -<Planned, Assigned, Passed>-> Built`), or where several
  triggers lead (`Busy -<Paid, Declined>-> Idle`). Lint warns (SGL090) on an empty
  or repeated item.

- **System kinds.** A `#%` line under the mode line says what kind of system the
  design is: its shape (`service`, `library`, `daemon`, `job`), reach (`networked`,
  `in-process`) and concurrency (`concurrent`, `deterministic`). Each word turns off
  the group of checks its kind cannot need, so an agent is no longer pushed to
  restructure a design, or acknowledge rule after rule, for risks it cannot have:
  - `library` turns off entry (unreached, orphan event, undriven transition) and
    traffic (capacity, single point of failure); `job` turns off traffic;
  - `daemon` turns off ending (no-exit, wait-without-timeout, async cycle,
    unbounded loop);
  - `in-process` turns off network (timeouts, retries, duplicates, stale reads);
  - `deterministic` turns off concurrency (races, ordering, lost updates) and makes
    no overlap runs.

  Nothing is silent: the summary names every rule the kind turned off, `--json`
  lists them, `check --rules` shows each rule's group, and `check --all-rules` runs
  them anyway. An acknowledgement of a rule the kind turned off is reported unused.
  Lint checks the line (SGL093 an unknown or doubled word, SGL094 a `#%` line it
  does not read, SGL095 a race in a `deterministic` system). No `#%` line: the
  checks are as before.

### Fixes

- **`$` honours its own self-loops, and begins a new record through `+`.** An event
  that reaches a machine at `$` used to be dropped every time, so following the
  SGC203 hint, "the self-loop `$ -<E>-> $`", could never resolve the finding. Now:
  - `$ -<E>-> $` ignores a late `E` on purpose, and SGC203 is quiet;
  - an event with a `+ -<E>-> S` transition begins a new record in `S` (an order
    placed again is a new order);
  - `_` still never reaches `$`, and any other transition out of `$` is a lint
    error (SGL092).

  The SGC203 hint at `$` now names only these two fixes.
  The run narration says so: "{Order} ignores <pay> after its end, on purpose", and
  "{Order} begins again in Open on <place>: a new record".

- **The viewer uses the whole window.** A drawing narrower than the window used to
  open centred, leaving a wide blank margin on the left. It now opens at the
  top-left, and the graph and flow views lay their sections side by side when the
  window is wide enough: in order, down each column, the shortest layout that fits.
  At 200 columns a design that took 114 rows of flow view takes 59. A drawing that
  fits in one column, and the tree view (whose lanes run through every section),
  draw as before; `z` still centres.

## 0.6.2 — 2026-10-20

Sigil can now judge a design's structure, not only its flows. A new structure
reading and two new checks measure units, dependencies, reach and size. The skill
gains a refine loop that uses them after every feature. The checks no longer pass
on simulation runs that never finished.

### New

- **The refine step in the skill.** After each feature it adds with you, the agent
  reads the design from eight angles:
  - purpose and names;
  - dependencies;
  - blast radius (how far a failed or hostile part could reach, and who can drive it);
  - complexity, composability and efficiency;
  - behaviour.

  It proposes each structural change with its reason and measured cost, then
  re-measures, until a full round finds nothing you want changed. A refinement you
  agree to is kept apart from check findings, which are still resolved only by
  declaring or acknowledging them. A delegated run with no one to ask applies only
  what matches what is already known, and lists the rest as proposals.
- **`sigil view FILE --structure [--json]`** reads the design as units, with no
  drawing, in any mode. For each unit it shows:
  - its members (actors kept apart), its flows, and the units it calls and holds;
  - cycles between sibling units, with the flows that make them;
  - *up* links into an enclosing unit;
  - the edge: the parts that call an actor;
  - each part's reach, out and in;
  - pass-throughs;
  - units over 9 members;
  - parts with no home;
  - writers per store (counted from the flows, even without `@read`/`@write`).
- **New check rules:**
  - **SGC176 `unit-cycle`:** two sibling units that depend on each other. It is a
    warning in spec mode, which blocks export unless acknowledged on a unit's
    header.
  - **SGC177 `large-unit`:** more than 9 built members, actors not counted. Info only.
- **`sigil export … --limit NAME=N`** and **`sigil frames draw … --limit NAME=N`**
  take the simulator's limits, as `check` and `view` do.

### Changed

- **A run cut at the simulator's limits is now a spec-mode warning**
  (SGC090), so it blocks export unless acknowledged on its entry's line. Before, a
  large spec could pass `check --mode spec` and the export gate on runs that never
  finished.
- **The default `frames` and `activations` limits grow with the document**
  (128 and 20 × its nodes plus edges, never below 2000 and 500). Large designs
  finish their runs at default limits, small ones are unchanged, and a given
  `--limit` still wins. SGC090 and `check --json` show the limits the runs actually
  had.
- **The overlap sweep in spec mode stops at a work cap** (400 frames a run × the
  budget). A large spec's `sigil check` takes seconds again; one example went from
  about 7 minutes to 12 seconds. When the cap stops it, the hint says how many runs
  were left.
- **Where components live in the export:**
  - **An expansion** written at the top for a member of another unit nests under
    that unit. It is also run there by the simulator, and SGC172 no longer calls a
    wire to it an escape.
  - **An actor** creates no dependency between systems and is never *no-home*.
  - **A level that writes a part only as an end of its flows** refers into the unit
    that writes the part, and is no longer its home. Examples are an actor's entry
    line such as `(Client) -> [Transport]`, or a top-level flow into a part a unit
    writes. The part now lives in its unit, together with an expansion written at
    the top for it when the unit declares it. A part is never left homeless: one
    used by two sibling units stays at the level above, as before. **The first
    re-export after upgrading may mark such systems `rebuild`.**
- **A comment-only line aligned under a trailing comment continues that comment**,
  in notes, export descriptions and the views. Before, it described the next
  statement.
- **Overlap scenario labels** name the part that writes or reads (`as [Status]
  reads it`), not the episode's entry.
- **A cut run's log and narration** say which episode reached the limit and from
  which tick.

### Fixes

- **SGL030 (prose verb between glyphs)** reads the parsed tokens, so payload verbs
  such as `: calls(…)`, `sends(` and `reads(` are no longer flagged.
- **SGC090's loop-cap hint** reads the given `--limit iterations=N`.
- **Plain `sigil export --mermaid`** no longer fails on a dialect kind its
  `NODE_KINDS` doesn't list; it draws the core shape.
- **The viewer split's control file is private.** The Claude Code mod and pi create
  it in a 0700 directory with mode 0600. `sigil frames follow` refuses a control
  file, or its directory, that another user could write. The file names a `sigil
  view` command line, which can load a dialect's code.

## 0.6.1 — 2026-10-18

The export carries what a consumer needs to build and track work without reading
the spec again: hashes per component, the dialect's declarations and version, and
the spec lines behind every component and flow. The multiplex viewer can open in a
tab, and a check cut short by a simulator limit says which flag raises it. Nothing
else that the tools print changes.

### Export

- **Hashes per component.** Every component in `system.json` has
  `hashes: {interface, body}`: the interface covers its flows in and out with their
  modifiers, the body its whole form (kind, home, the other systems it is written
  in, description, interface, requirements, lifecycle, a dialect's attributes).
  Every system in `manifest.json` gains `component_hashes: {glyph: {interface,
  body}}`, in the order of its `components`. A component is the unit a builder works
  on, so it is the unit that goes stale.
- **`#&` declarations are exported.** Each system's `system.json` lists the
  `#& name …` declarations of its scope as `declarations: [{name, body, line}]`
  (top level and alias bodies on the top system, an expansion's body on that
  system), the body as written. The body is part of the system's body hash; no
  interface or component hash changes. A dialect's settings reach whoever builds
  without reading the spec.
- **`sigil export SPEC --out DIR --name NAME`** names the top system (default: the
  file's stem, as before); `--mermaid --spine` takes `--name` too. A blank name, or
  `--name` on plain `--mermaid` (which draws no top system), is refused. The top
  system's name no longer enters any hash, so renaming the spec moves none. This
  changes the top system's body hash of every existing export once (07-export's:
  `23efe2ea06bd3482` → `75979ceff2c70e06`); the other systems' hashes are unchanged.
- **The top yields a shared name.** A top named like one of the spec's systems
  (by `--name` or the stem) is keyed `NAME (top)`; the system keeps its name, key,
  folder and hashes. Before, the system was renamed `NAME (service)` and its body
  hash moved.
- **A renamed top is no change.** `manifest.json` records the top system's key as
  `top`. Re-exported under a new name (another `--name`, or a renamed spec without
  one), the top's key and folder follow the name, and `delta.json` says
  `renamed: {from, to}` (else `null`) and compares the top with its old entry: no
  system is added, removed or rechecked for the rename alone.
- **A dialect's glyphs keep their brackets.** A component of a dialect's node kind
  is written with its `NODE_KINDS` `open`/`close` (`[[Ledger]]`, not `Ledger`) in
  `components`, `component_hashes`, `glyph` and the flows' ends, so two kinds
  sharing a name stay two components.
- **`delta.json` on every export.** A first export writes one too, with
  `"from": null` and every system `added`, so a reader always finds one. Its shape
  and the delta's printed lines are unchanged.
- **The dialect is recorded.** With a dialect loaded, `manifest.json` gains
  `dialect: {name, version}` (between `spec_hash` and `systems`); `version` is the
  dialect module's `VERSION` as text, left out when it defines none. With no
  dialect the key is absent.
- **Source lines.** Every component and every flow in `system.json` (the system's
  interface, the flows inside it, each component's interface) carries `lines`, the
  1-based spec lines that write it. No hash reads them.
- **A dialect's node attributes.** What a dialect's tokenizer puts in `Node.attrs`
  is exported as the component's `attrs` (JSON-safe: a tuple as a list, a set as a
  sorted list, anything else as its text), and enters its body hash. Core glyphs
  carry none.
- **Only differing files are written.** Each export file is written only when its
  content differs, inside a changed system folder too (before, a changed system's
  folder was rewritten whole). A reformat that moves lines now rewrites the
  `system.json` files whose `lines` moved (with the index, the manifest and
  `delta.json`, as before) and no component file.

### Check

- **SGC090 names the flag.** When a run is cut by a simulator limit, or stops
  spawning or looping at one, the fix reads `run with a larger frames limit
  (--limit frames=N)` (depth, spawns, … likewise), where it said `run with larger
  limits` or `run with a larger spawns limit`; when
  a check runs out of runs it says `run with a larger budget (--budget N), or a
  smaller --k`. (`sigil check --limit NAME=N` itself has been there since 0.6.0;
  this release only names it in the fix, and `sigil --help` now lists it.)

### Viewer plugins

- **`placement`: `split` or `tab`.** A new plugin option says where the multiplex
  display opens `sigil view`: `split` (the default, a split to the right, as
  before) or `tab`, a tab of its own labelled `sigil view` that does not take the
  focus where the multiplexer allows (a herdr tab in the session's workspace, a
  tmux window, a zellij tab). `/sigil-pane placement [split|tab]` says or sets it
  (Claude Code: the `/config sigil.placement` row; pi: `viewer.json`, or
  `--sigil-placement` / `SIGIL_PLACEMENT` for one session). Multiplex replies name
  the placement (`Opened a herdr tab running sigil view live …`); for `split` they
  read as before. An open view is reused only while its placement matches.

### Docs

- `language.md` "Ready to export" says how descriptions are read: a header comment
  with no blank line after it describes the first statement's node, not the
  document. It also lists what the export records.
- `docs/tools.md` gives the full `manifest.json` and `system.json` schema and the
  `--name` flag, and `sigil/core/dialects.py` documents `VERSION`, `Node.attrs` as
  exported, and that `KNOWN_MODIFIERS` / `DEFERRED_MODIFIERS` entries are written
  with their `@` (`{"@at"}`).

## 0.6.0 — 2026-10-18

One command instead of seven scripts, Mermaid as an export with a new chart grouped
by system, the tools rebuilt as one package along the drawing of sigil in sigil
(`design/sigil.sigil`), and one reading of the text: lint and the parser now read a
document the same way. What the tools print is unchanged, apart from the messages
naming `sigil <command>`, the few lint and drawing changes under "One reading of
the text" and the fixes listed below.

### One command

- **`sigil <lint|check|view|export|frames|themes>`** replaces `lint.py`, `check.py`,
  `view.py`, `export.py`, `render.py`, `themes.py` and the Claude Code mod's
  `pane.py`. Run it as `bin/sigil` (Python 3 standard library only) or
  `python3 -m sigil`; the skill runs `scripts/bin/sigil`, and the plugin commands,
  the Claude Code mod and the pi extension call it too. Flags are
  the same as before:

  | 0.5 | 0.6 |
  | --- | --- |
  | `lint.py FILE [--deep]` | `sigil lint FILE [--deep]` |
  | `check.py FILE …` | `sigil check FILE …` |
  | `view.py FILE …` | `sigil view FILE …` |
  | `export.py SPEC --out DIR` | `sigil export SPEC --out DIR` |
  | `render.py FILE [--depth N] [--composition …]` | `sigil export FILE --mermaid [--depth N] [--composition …]` |
  | `plugin/claude/scripts/pane.py draw` / `follow` | `sigil frames draw` / `follow` |
  | `themes.py [NAME] [--list]` | `sigil themes [NAME] [--list]` |

  `sigil --help` lists them all, `sigil CMD --help` gives each one's flags, and
  `sigil export --help` shows both of its forms (the folder and `--mermaid`). Each
  subcommand loads only what it needs: `sigil lint` loads neither the checker, the
  simulator nor the views, and `sigil lint --deep` and the export gate read the
  document once for lint and check together.
- **Messages say `sigil <command>`.** Errors on stderr and usage lines begin with
  the subcommand (`sigil lint: …`, `sigil check: …`, `sigil view: …`,
  `sigil export: …`, the Mermaid chart's too) where 0.5 printed `lint.py: …`,
  `render.py: …` and so on, and an export's index `README.md` says it was written
  "by sigil export".
- **`sigil themes [NAME|PATH]`** prints a colour theme resolved, as JSON, and
  `sigil themes --list` lists the themes it finds.
- **Mermaid is an export.** `sigil export FILE --mermaid` prints the chart
  `render.py` printed, byte for byte, in any mode (no readiness gate: a sketch draws
  too, for review).
- **New: `--mermaid --spine`** groups the chart by the systems an export would make:
  a subgraph per expansion or composition tree, nested as the export nests them,
  each component in its home. It is the shape to look at before exporting a spec.

### One reading of the text

Lint and the parser used to read a document separately, and they disagreed on odd
input: lint could warn about something the drawing did not show, or the drawing
could show something no rule reported. Now one statement walk and one tokenizer
feed both, so lint reports what the drawing shows, and `sigil lint` reads a
document once. Where the two readings differed, the parser's was kept unless it
was plainly wrong. What changes:

- **Inside a `"…"` string, everything is string text.** A `#` there starts no
  comment for any rule (before, lint's line rules cut at any ` #`, so
  `: "a #" """…` could raise a false SGL170 and SGL151), and a brace there opens
  or closes no block (before, `: "}"` could end a loop or state block early, and
  `: "{"` could swallow the rest of a block or of the document).
- **A branch marker `\-` counts only where the tree reads one**: at the start of a
  line, after a parent glyph, or after a line's leading branch. Elsewhere (inside a
  string, a payload or prose) it is text, and SGL110 no longer fires on it. In the
  repository this changes one output: the grammar fragment in `language.md` loses
  two SGL110 errors.
- **A broken glyph places no node.** An unclosed or empty glyph (`[A] -> <B -> [C]`,
  `[]`) draws nothing, and nor does an arrow into or out of it; before, it drew a
  node named after the broken text (`B -`) or joined the arrow to the line above.
  A glyph closed by the wrong bracket (`[A}`) still reads as its opener's kind.
  Lint reports the same SGL120–SGL122 as before; Mermaid and `sigil check` lose the
  phantom nodes (and a check finding about one, such as an orphan event).
- **Modifier arguments in a block header name no node.** `loop @times(2) {` no
  longer draws an actor `(2)`, nor `@inv ordered(Physics, Steering)` an actor
  `Physics, Steering`, nor `@enum Mode { fast, slow }` a data node `fast, slow`.
- **A free modifier argument ends where the next part of the line begins**: an
  access list, a `^N` bound, the block's `{`, a trailing `×N` or `!`. With `--mods`,
  `~|Seats| @inv cas(version) @read(…) @write(…)` is labelled
  `@inv cas(version)`, no longer `@inv cas(version)     …`. Braces inside the
  argument stay (`@inv status in { open, closed }`).
- **A `${…}` ref names no data glyph**, outside a payload too:
  `[X] -> |tree| ${out.subtree}` and `loop @each kid of ${out.kids} {` no longer
  draw a phantom data node.
- **State blocks.** `state Order {` (no owner glyph) is now reported (SGL161, "no
  owner glyph") and draws nothing; before, its lines were drawn as stray flows. A
  machine's lines are judged once: SGL161 quotes the line it means
  (`` `A -<>-> B` has no trigger ``), a line the machine drops that writes a
  trigger (`A-<x>->B`) gains SGL090, and an owner-less machine is reported once, on
  its head.
- **Access lists split at commas outside strings** and quote a member as written:
  `@read(A, "B, C")` gives one SGL142 for `"B, C"` (before, two).
- **Block-strings.** A line that closes one `"""` block and opens another reads
  both; before, the parser missed the second and the flows after it.
- **A tree ended by a plain line is reported.** A plain glyph line at a branch's
  indent ends its composition tree, so a `\-` branch under it has no parent; the
  drawing always dropped it, and now SGL111 says so, with the rule in its message
  ("its parent is the nearest glyph line above at a shallower indent …").
- **A branch marker inside a `"""` block-string** no longer anchors SGC167; the
  finding sits on the real branch line.
- **A continuation under a malformed section header** (`--- L2: [X]` with no closing
  dashes) continues from the glyph that line drew, as the drawing does, so it no
  longer adds SGL130 next to the header's SGL184.
- **SGL153 is retired**: it compared the two readings of an event's arguments,
  which can no longer differ. Its id stays reserved.

### Fixes

- **No false cycle through the top system.** A flow into an expansion's owner (or a
  tree's root) is now a dependency on that system alone, not also on the system the
  owner is written in, so a design drawn as layers no longer exports every layer as
  depending on the top one.
- **SGC204's hint says where `@inv serialised(|S|)` goes**: on the store's own line
  (written on the write, it did nothing).
- **Lint's path and trigger rules (SGL112, SGL091) report the flow's own line**, read
  from the parsed document; a path also written earlier (in a comment, say) used to
  report that earlier line.
- A plain check leaves out an unused acknowledgement of an export readiness rule by
  the rule's id, no longer by the shape of the finding's scope.
- **The Claude Code plugin says which Claude Code it needs: 2.1.281 or later.**
  Older versions refuse to install it (`userConfig … Unrecognized key: "options"`
  before 2.1.260) or to load its viewer mod; 0.5.0 needed the same. `claude update`.
- **SGC205 reads a state machine's `} @inv ordered(…)` from its own closing `}`**; a
  machine closed on its last transition line no longer borrows a later block's.

### The package

The tools are one package, `sigil/`, with a subpackage per layer, each an expansion
of `design/sigil.sigil`: `core` (lex, tokens, statements, parse, graph, comments,
dialects, vocab), `model` (scene, the simulator `sim/` as program, engine,
scenarios and narration, the export model), `analyse` (lint by rule group, check
and its rule modules), `publish` (mermaid, spine, the exporter and its delta) and
`present` (the viewer app, the four views, kit, themes, frames), plus `cli`. A layer
imports only the layers above it (`core ← model ← analyse ← publish / present ←
cli`), and `tests/test_spine.py` checks every import. The lexical tables the
parser and the linter each kept a copy of live once, in `sigil/core/lex.py`; the
export model reads statement lines from the parser instead of searching the text.
`docs/tools.md` describes the layout.

The page's playground loads the same package into the browser (less the export
layer), and the plugin archives ship `sigil/` and `bin/sigil` in the skill's
`scripts/`.

### For dialect authors

A dialect imports the core's vocabulary from one public place, `sigil.core.vocab`
(`from sigil.core.vocab import strip_comment, ARROW_RE, GLYPH_PATTERNS,
ANY_GLYPH_RE, LintResult, VALID_MODIFIERS, CALL_RESILIENCE_MODIFIERS,
PERMISSION_MODIFIERS, VALID_LOOP_MODS`), not by loading `lint.py` by path. A
dialect's wrapper command calls `sigil.cli.main(argv, dialect=NAME)`; dialects are
still found by name next to the repository (`../sigil-<name>/dialect.py`) or on
`SIGIL_DIALECT_PATH`.

**One hook set.** A dialect hooks the one reading every tool shares, instead of a
`lint_*` and a `render_*` hook for the same job:

| 0.5 | 0.6 |
| --- | --- |
| `lint_prepasses()`, `render_prepasses()` | `prepasses()`: line rewrites before the walk, run by lint and the parser alike |
| `render_line_strips()` | `strips()`: now **length-preserving** (blank with spaces, never delete), applied to flow statements only, after a branch marker is read; a blank that depends on context goes in a prepass |
| `render_tokenizers()`, `lint_glyph_masks()`, `lint_principal_scanners()` | `tokenizers()` (the signature `render_tokenizers` had): a glyph it reads is a node, a lint endpoint, a definition head and a principal name alike |

A dialect that still defines a 0.5 hook fails to load, with an error naming the
hook that replaces it. A strip that changes a line's length, or a prepass that
changes the line count, is refused the same way: every command prints
`sigil <command>: …` naming the hook and exits 2 (before, a traceback or lines
that silently drifted). With a dialect's `COMMENT_MARKERS` (say `//`), a `#=` after
the marker is comment text (no SGL188), and an acknowledgement under the marker
exports its comment text. `lint_passes()`, `lint_payload_checks()` (whose `site` adds
`branch`, true on a composition-branch statement), `COMMENT_MARKERS` and the data
and check hooks keep their names. `strip_comment` in `sigil.core.vocab` is now
string-aware: a `#` inside a `"…"` string starts no comment. `docs/tools.md`
("Dialects") lists the hooks.

**`#& name …` is core syntax for a dialect's declarations**, as `#!` is for the
mode. Core reads a line-leading `#& name …` (or `#&name`, the same) as a
statement that draws nothing, never a comment, a note or a flow, and the
`{ … }` block it opens (`{` or `~{`, one line or many) as a body no rule reads,
with or without a dialect (before, core read such a block's lines as flows unless
the dialect's `DECLARATION_BLOCKS` matched it, and per-line lint rules still read
a matched block's body). A new hook, `DECLARATIONS`, lists the `#&` names a
dialect declares, and lint warns (SGL189) on a name no loaded dialect declares; a
dialect without the hook hears nothing. `sigil.core.vocab.declaration_name(line)`
reads the name. The viewer's title steps over the mode line and `#&`
declarations, and reads comments the dialect's way (its `COMMENT_MARKERS`): a
document whose opening comment comes after a declaration, or is written with the
dialect's marker, now gets a title.

## 0.5.0 — 2026-10-15

Runs whose entries happen at the same time, and checks that look for races between
them; and a finished spec exported as a build skeleton, with a manifest as the
contract and, on every re-export, the list of what changed.

### Runs that overlap

- **An entry can start at a tick of its own.** A run used to play its entries one
  after another, each starting once the one before it went quiet. Now a scenario can
  say `Author@25`: `(Author)`'s episode starts at tick 25 while the earlier ones are
  still running. It combines with any other scenario (`Builder.claim:fallback+Author@25`).
  Entries without a start tick keep the old rule. The run is still the same every
  time: running episodes take turns in a fixed order each tick.
- **A few overlap runs are listed for you.** After the failure scenarios,
  `--sim list` and `--sim all` add runs that start each later entry just as it would
  reach something an earlier entry is busy with (a store, a state machine, a node,
  an event): the moments a race could happen. At most 3 per pair of entries and 12
  in all (`--limit pair_overlaps=N`, `--limit overlaps=N`); their labels say what
  meets ("(Author) starts at t25, reaching |Export| as (Operator) reads it"). Any
  other `Entry@t` runs by name.
- **You can tell the episodes apart.** While more than one runs, each narrated
  sentence starts with its episode (`ep2: `). The graph, tree and flow views draw
  each token as its episode's number in that episode's colour, from a new theme
  section `run`. The run view marks where each episode starts on the ruler, in its
  colour, and lists the episodes under the drawing (`▸` on the running ones while
  it plays). `--run --json` lists each episode's start tick, entry and the episodes
  it began alongside, and `--sim Entry@t --json` lists the episodes too. A run with one episode at a time looks exactly as before.
- **A new example**, `overlap.sigil` (on the page and in `site/examples/`): an
  author exports while a builder is mid-build, and the stale notice lands between
  two of the builder's steps.

### Export a spec

- **A new tool, `export.py SPEC --out DIR`,** hands a final design to whoever builds
  it: a folder per system, a Markdown file per component (its kind, description,
  interface, requirements and lifecycle, as the spec writes them), each system's
  `system.json` with the same as data, an index `README.md`, and `manifest.json`, the
  contract. Systems need no new syntax: each `X := { … }` expansion, each
  composition-tree root, and the top level (named after the file).
- **Only a ready spec exports.** The document's mode line is `#!spec`, lint finds no
  error, and the checks (overlap runs included) leave no error or warning
  unacknowledged. Otherwise `export.py` prints what blocks it, exits 2 and writes
  nothing.
- **The manifest holds two hashes per system:** its interface (the flows that cross
  its boundary, with their payloads and returns) and its body (everything in it).
  Reformatting or reordering the spec changes neither; changing a payload, a
  modifier, a comment or a state does.
- **Exporting again says what changed.** `export.py` compares with the manifest
  already in the folder and lists each system as `added`, `removed`, `rebuild` (its
  body changed), `recheck` (unchanged, but a system it depends on changed its
  interface) or `unchanged`, in words, in `delta.json`, or as JSON (`--json`).
  Only changed files are rewritten, a builder's own files in a system folder stay,
  and `--dry-run` shows the delta without writing.
- **Two readiness rules,** run only with `check.py --export` (the export's gate), so
  every other check output is unchanged: SGC401 `no-home`, a component written in two
  systems neither of which encloses the other, and SGC402 `untyped-boundary`, a flow
  across a system boundary with no payload or a call across one with no stated
  return. `--rules` lists them.
- **A new example**, `export.sigil` (on the page and in `site/examples/`): a small
  shop that exports as five systems.

### Checks

- **Races between entries are found.** `check.py`'s behavioural rules now also try
  each later entry started at every tick of an earlier entry's episode, not only the
  listed few, so a race that shows a few ticks after the first contact is still
  found: two writers from two episodes, or an event landing in a state that exists
  only mid-episode. The finding's witness names the run (`… in the Bob@0 run`), which
  `--sim Bob@0` replays. These runs share `--budget` with the failure combinations
  (the listed overlap runs first, so a small budget still reaches every pair);
  `--limit window=N` sets how many start ticks one pair may try (64).
- **Overlap runs are the exhaustive check, so drafts skip them.** `check.py
  --overlaps off|listed|all|N` picks which overlap runs to make. The default is
  `all` for a `#!spec` document (the check before a spec is final) and `off` for
  sketch and craft, so a check while drafting stays as quick as before.

### Agent plugins and page

- The Claude Code and pi viewers list and play the overlap runs like any other, and
  the viewer tool's `scenario` field takes `Entry@t`.
- `export.py` ships in every plugin archive, and `/sigil-lint` says how to export
  once a spec is clean. The playground does not export.
- The playground groups the overlap runs under "overlaps" in its scenario menu. Its
  checks make at most 96 runs per exploration, so a large document stays quick in
  the browser; every bundled example finds what `check.py` finds.

## 0.4.4 — 2026-10-14

Fixes for what 0.4.3 left open. No new features.

### Viewer

- **The run view at `--depth`:** a loop inside an expansion folded into a node's lane
  now shows in that lane's note as well as in the narration ("loops 3× (inside)"), its
  iterations counted as the node's. `--run --json` marks those iterations
  `"inside": true`.
- **Changing the depth redraws at once.** Code that drives the viewer and sets its
  depth gets a drawing at the new depth straight away, as the `d` key always did; it
  no longer has to ask for a redraw itself.
- **The flow view** remembers which wrap each pattern of blank badges needed, so a
  playing run whose badges turn blank and back no longer repaints earlier wrap steps
  first. Every frame draws exactly as before, with fewer repaints.

### Notation tools

- An op verb holding an enclosing mark after a letter (such as U+20DD, a circle drawn
  around the letter) is one op-call in `lint.py`, `render.py` and the views, as
  combining marks already were. One shared set of test verbs now checks that
  `lint.py` and `render.py` read verbs alike (each keeps its own copy of the rule, so
  `lint.py` stays a standalone tool).
- **`lint.py` reports a malformed `op` call written as an arrow's target**, as it
  already did for one written as a payload: `[Api] -> op ns.9x({Job})` is SGL102 (each
  part of the dotted name must start with a letter). `render.py` and the views still
  draw it as written, one op-call, as they do every malformed op-call.

## 0.4.3 — 2026-10-14

Fixes for what 0.4.2 left open. No new features.

### Viewer

- **The run view at `--depth`:** a node busy on the work of an expansion folded into
  its lane now counts as busy, so that stretch is no longer squeezed into a `≈`
  column as if nothing happened. A loop inside a folded expansion is narrated as the
  drawn node's ("[Shop] loops (inside)"), not as a loop of the node itself.
- **The flow view** picks its wrap again when a run's badges change a frame's width
  or turn blank, so every frame of a playing run draws as it does on its own. A run
  that fits costs no more a frame than before.
- **One depth everywhere.** Setting the viewer's depth (from `--depth`, `d`, or code
  that drives the viewer) draws every view at that depth and tells the run the same
  depth, so a run's drawing and its narration never disagree.
- Two neighbouring stretches of one colour that come from different theme roles
  stay apart, so each keeps its own role when the drawing is repainted. What you see
  is unchanged.

### Notation tools

- An op verb written with a combining mark (a decomposed `ガ`, `カ` + U+3099) is one
  op-call in `lint.py`, `render.py` and the views, as the composed form already was.
- `render.py`'s Mermaid ids can no longer collide between an ASCII name spelt like an
  encoded character (`[u005229]`) and a non-ASCII one (`[利]`). Ids of other ASCII
  names are unchanged.

### Agent plugins and CI

- **CI type-checks the pi extension** and the logic it shares with the Claude Code
  mod on every push, now through bun with pinned TypeScript and `@types/node`
  (a dev-only `plugin/pi/package.json` and `bun.lock`, never shipped). Its first run
  found three fixes: pi's widget type now takes the plain text lines that RPC mode
  sends; the herdr wait command's first word can no longer read as undefined; and a
  Claude Code mod test whose filter the test kit ignored now checks the docked
  pane's height.
- The Claude Code plugin's README says why pane rows holding a wide character are
  drawn as text rather than repainted in place: the engine's `Raster` takes only
  one-column cells.

## 0.4.2 — 2026-10-10

Fixes for what 0.4.1 left open. No new features.

### Viewer

- **`--once` draws the frame you ask for.** `view.py --once --sim NAME --frame N|last`
  draws frame N in every view (the run view puts its playhead there) and says which
  frame it drew. Before, `--once` always drew the last frame.
- **The run view honours `--depth`.** Given `--depth`, an expansion's lanes fold into
  its node's lane, and a run's narration and path name only the nodes drawn, so at
  `--depth 0` they no longer talk about nodes you can't see. Without `--depth` the run
  view draws every level, as `--run --json` does; the graph, tree and flow views still
  open one level. A fold's own work (an emit inside an expansion) shows as one folded
  activation on its node's lane, not as extra runs of it. The ruler's `≈` marks and
  scale labels keep two blanks apart.
- **The graph view:** a fan-out's shared cells take its most severe member's look,
  wrapped or not, with or without a run, so an error wire reads red from its source; a
  plain crossing with no run and no `!>` keeps its owner's look. A wrapped, joined
  fan-out's join bar spans only its first row's branches and the trunk.
- **The flow view:** with `--payloads`, chipped wires back to one target share one
  return row (chips side by side, or stacked when they don't fit), and never cut an
  outer wire going back. With no run, a bundle's shared way takes its most severe
  member's look.
- **The tree view** picks its wrap again when a run's marks, badges or chips change a
  frame's width, instead of keeping the first frame's choice. A colour whose theme role
  changed is repainted even when its hex value is the same.

### Notation tools

- `render.py` gives non-ASCII names their own Mermaid ids, so names like `(利用者)` and
  `[転送器]` no longer collapse into one node.
- An op verb may start with any letter, so `検索({符号})` and `op 決済.請求(…)` are
  op-calls: `lint.py` accepts the external one, and the views draw both as op-calls
  (a self-call `↺`, a host op `⇱`).

### Checks

- `SGC132`, `SGC133`, static `SGC204` and every store scan count an outer flow and the
  expansion detail it summarises once, emit legs included.

### Agent plugins and page

- The Claude Code pane and pi widget draw wide characters as themselves over two cells,
  not `??`, with the same width rule as the views.
- A playing run in the pane or widget no longer pauses at a window boundary: the next
  window of frames is drawn ahead.
- The wide-character tables in the page and the Claude Code pane are generated from
  Python's `unicodedata` (`tools/wide_table.py`), so they agree with the views.

## 0.4.1 — 2026-10-09

Fixes and speed-ups for what 0.4.0 shipped. No new features.

### Viewer

- **Wide characters line up.** A CJK name takes two columns and a combining mark
  none, in every view, the Claude Code pane, the pi widget and the page. Before, a
  wide name pushed its row out of line, and a decomposed mark (as in が) could be drawn
  on its own. ASCII drawings are unchanged.
- **A playing run is much faster.** During a run the graph, tree and flow views lay
  the drawing out once and repaint only what changes (about 6–10× faster a frame on a
  500-flow chain). The pane, widget and playground do the same. The drawing is the same.
- **The graph view:** a fan-out wrapped onto lower rows passes them as one trunk, so the
  drawing is shorter and narrower. In a run the trunk takes the look of its busiest wire,
  so a failed call reads failed from its source down.
- **The tree view:** a lane reaches its ends only in the expansion its wire is written
  in. A store borrowed by two expansions gets a lane to each, and the gutter is
  narrower.
- **The flow view:** wires back from one source to one target share one return row
  instead of looping separately (the shortener's two replies to `(Visitor)`). A taken
  wire in that bundle is lit all the way along.
- **The run view:** `↺k`, episode and finding marks sit on a row of their own above the
  ruler, so they no longer hide its ticks. When loop marks crowd, only every 2nd, 5th,
  10th … is labelled.
- `view.py --help` explains every flag in plain words, lists the views in key order and
  names flow as the default.

### Simulation and checks

- At `--depth 0` a run's token on a folded detail rides the outer flow that summarises
  it (the shop's `[Shop] ~> <OrderPlaced>`), so the token no longer vanishes while
  the detail runs.
- Overlapping activations find their `∥` row by a heap instead of a scan, so long runs
  with many of them no longer slow down quadratically.
- `SGC131` counts an outer flow and the expansion detail it summarises as one writer, not
  two. A failure route (`!>`) still counts on its own.

### Agent plugins and page

- The Claude Code pane and pi widget play every frame of a long run, drawn a window at a
  time. Before, they showed at most 400 frames, evenly spread.
- The page's run section names the run playing in its command (`--sim not-found` while
  not-found plays). On a phone, the 3D planes stay above the section text.

## 0.4.0 — 2026-10-08

Two new views, a viewer inside your coding agent, drawings that fit the window, and
a simulator you can read.

### Viewer

- **Four views, flow first.** `view.py` now has four views on keys `1`–`4`
  (`t` steps to the next): graph, tree, flow and run. It opens in the **flow view**,
  a call graph read left to right: bare labels in columns by call depth, each payload
  on its wire. `--graph`, `--tree`, `--flow` and `--run` pick one.
- **The run view** (`--run`, key `4`) draws one simulated run as a timeline. Each
  participant gets a lane, and so does each instance and recursion level. Time runs
  left to right. A bar shows working or waiting, and each call is drawn at the tick it
  was sent. Retries show as repeated segments, spawns fork off their spawner, and
  loop iterations are marked `↺k` on the ruler. Activations that overlap on one lane
  get `∥k` sub-rows, and a check finding's number sits on the ruler at the tick its
  run shows it. Without `--sim` it draws the happy run. `--unroll` sets how many
  instances show before the rest fold. `--run --json` prints the timeline as data.
- **Every view fits the window.** Graph, tree and flow wrap to `--width` (or the
  pane) and grow downward instead of running off the right edge. No box or label is
  squashed. A graph layer that is too wide wraps onto the layers below. The tree
  folds lanes it has no room for into numbered plugs (`●①` … `◀───①`). The flow view
  cuts into bands joined by the same plugs. The summary, lint lines, legends and
  part titles wrap or cut to the width too. A drawing that still can't fit says how
  wide it is.
- **A layout preference.** `--layout wrap` (fit the width, grow down), `pan` (keep
  the natural layout and pan across) or `auto` (the default: whichever overflows
  less for the window's shape). Live, `o` cycles the three and `f` flips between wrap
  and pan.
- **Flow view details.** Control blocks (`loop`, `parallel`, branches) are drawn in
  frames under their part, and joins are marked just before their heads
  (`─&▶ ─&?▶ ─/▶`).
- **The graph view** keeps an edge label from sitting where it reads as the
  neighbouring head's.

### Simulation

- **Runs in plain words.** A run is narrated one step at a time ("[API] calls
  [Payments] with charge(total) — attempt 2 of 4"). The viewer shows the line now,
  the steps before it, and a `path` row of the hops taken so far, numbered by branch
  (`①` `②` …). `✖` marks a failed hop, `⊘` a cancelled one, and `▸` the hop now.
  `--once --sim NAME` prints the run in words, and `--sim NAME --json` prints its
  facts, steps and log.
- **Playback you can follow.** Speeds go from ¼ to 32 frames a second. `<` / `>` step
  by event, `,` / `.` by frame. The view follows the token, and `w` turns that off.
  `--frame N|last` and `--play` set where a live run starts.
- **A design's levels are read once.** An outer flow that summarises what its
  expansion already does no longer runs a second time: the shop's happy run lands
  `<OrderPlaced>` once, not twice. Only a detail that every run takes counts as
  summarised. Failure routes and optional `?>` branches don't.

### Agent plugins

- **A viewer in Claude Code.** The plugin adds a `view` tool for the agent and a
  `/sigil-pane` command for you. They show a document live in a pane inside Claude
  Code, or in a herdr / tmux / zellij split. The pane redraws on every save and can
  step or play a run at the viewer's speeds. `/sigil-pane display mod|multiplex|auto`
  picks where it draws, and `/sigil-pane layout wrap|pan|auto` how it fits. Both are
  kept in the plugin's `/config` row.
- **The same viewer in pi.** It has a `sigil_view` tool, `/sigil-pane`, a live widget
  above the editor and the same split. Settings live in
  `$XDG_CONFIG_HOME/sigil/viewer.json`, or `--sigil-display` / `--sigil-layout` and
  their environment variables. In RPC mode the widget is sent as text.
- Both draw exactly what `view.py` draws, and the agent's reply names the step now and
  the path. docs/tools.md describes the viewer plugin contract.
- **The skill** tells the agent how to show you a design (the viewer tool, a split, or
  `--once`) and which view fits it.

### Page and playground

- **The page opens with the problem and a URL shortener.** All four views play behind
  the editor as it types. Further down, a section per view brings its view forward.
  The run section plays the shortener's happy and not-found runs in the real run view.
- **The playground** has all four views, the run's path and narration, speed and step
  controls, and a polite live region that reads the narration aloud for screen
  readers.

### Fixes

- `check.py` no longer hits a RecursionError on a very long call chain.
- A store borrowed in one expansion, but a node only in a sibling expansion, gets its
  access edge.
- A run with no hops, an episode starting at a branch (a raw decision id leaked into
  the narration), and `--unroll 1` on a recursion no longer crash or misdraw.
- The run view, control-block frame titles, chip panels and the tree's payload list
  keep to `--width`.
- Plugin panes: an older redraw no longer overwrites a newer one, and a failed draw
  isn't retried in a loop. Run frames are numbered as the run numbers them (never
  capped at 99, never sampled). Naming the shown file again keeps its run.
- Legend lines no longer end in trailing blanks.

### Speed

- Banding a long flow, `check.py` on long chains, failure analysis, and drawing a run
  frame by frame (the plugin panes) now scale roughly linearly with the document. A
  600-node chain used to take over a minute to wrap. Output is unchanged.

## 0.3.3 — 2026-10-07

Fixes from the viewer-coverage review.

- **Borrowed stores are always drawn.** A `@borrow(...)` to a store that appears in no
  flow lost its access edge, because the store never became a node. It is now placed
  where the borrow is written, so its `b` / `ƀ` edge draws in both views. lint and check
  output is unchanged.
- **Mutable streams keep their stream shape.** A `~*` stream keeps the heavy `~` box and
  gains the stream mark after its label (`┃ ~*<Raw> ≋ ┃`); the graph legend reads
  `┒┃┛ ≋ stream`.
- **Paths on the source side are labelled.** A flow out of a qualified path
  (`[Bullet]/{Transform} -> [Render]`) carries `from [Bullet]/` beside its tail, or beside
  its head when the tail shares a trunk. Legend `│ from [A]/ out of path`.
- **Role box stubs join cleanly.** Self-call stubs under a role box's double side bend
  with `╟─●` / `╙─●` instead of a light `├` under a double line.
