---
name: "sigil"
description: "Sigil is a compact, non-executable notation for system designs — glyphs like [Component], {Data}, <Event>, (Actor), |Store| wired with arrows like ->, ~>, =>, !>. Use whenever the user wants to (1) compress a design or prose spec into Sigil; (2) expand Sigil into prose; (3) compare two designs structurally; (4) tighten or normalize hand-written Sigil; (5) craft and refine a design (\"help me design X\", or a craft-mode document); (6) lint or validate a .sigil document (bundled `sigil lint`), or check whether its design declares how its risks are handled (`sigil check`), or export a ready spec as a build skeleton (`sigil export`); (7) draw a Sigil document as a terminal graph (`sigil view`) or a Mermaid diagram (`sigil export --mermaid`); (8) mentions Sigil, glyphs, or writes bracket-and-arrow notation; (9) describes architectures, state machines, data flows, workflows or pipelines where a compact notation clarifies the design. Prefer Sigil over prose for architecture once it has been introduced."
license: "MIT"
---

# Sigil — system design shorthand

Sigil describes the *wiring* of a system — components, data, events, actors,
stores and the flows between them — in a form dense enough to fit on one screen
and precise enough to expand unambiguously back into prose. It is a notation,
not a program: nothing executes.

The authoritative spec is `references/language.md`; worked prose ↔ Sigil pairs
are in `references/examples.md`. Read the relevant section of the spec before
using any construct you are not sure of — do not invent syntax.

## Operating loop

- One live file per system, refined in place; code is built only from its export (**craft**).
- Each change: `lint FILE --deep`, `view FILE --sim all`, compare with the last table (**craft**).
- Each round: `check FILE --mode spec`, in the background if slow; the budget hint never blocks (**refine**).
- Ask the user each finding's question; declare or acknowledge, never reshape; report tool bugs (**check**).
- Comments under a third; limits and formats as notation or a `# see:` link (**compress** step 8).
- Shared behaviour is one wired unit, lifted at its second use; spikes are modeled or deleted (**craft**).
- Promote when the **Promotion** criteria hold; export when the user says final (**export**).
- Show the design with the viewer tool (`asked: true` if the user asked) or the **Where am I?** row.

## Quick reference

| Glyph | Kind | | Arrow | Meaning |
| --- | --- | --- | --- | --- |
| `[X]` | component (service, module, widget, system…) | | `->` | sync call / request |
| `{X}` | data / record | | `~>` | async / fire-and-forget |
| `<X>` | event / message | | `<->` | bidirectional |
| `(X)` | actor outside the system | | `=>` | returns / produces |
| `\|X\|` | store / persistence | | `!>` | error path |
| `[?]` `{?}` … | hole (unspecified) | | `?>` | conditional |
| `~{X}` | mutable | | `*>` | broadcast / fan-out |
| `*<X>` | stream | | `&` / `&?` | strict join / race |

Between two data shapes, `{A} => {B}` is a conversion and `{A} <=> {B}` one that
holds both ways (`@inv lossless` / `drops(f, …)` say what it keeps; a body
`{A} => {B} { old => new, _ => added }` says where renamed fields go); a field may list
its cases (`status: hit / miss`) and `{E} := {A} / {B}` is a sum; `parallel @gather`
runs every member and fails once. Laws go in recognised `@inv` words (`pure`,
`derived(|S|)`, `commutative`, `convergent`, `unique(f)`, `monotonic(f)`,
`agrees([A], [B])`, `inverse(a, b)`, `ranks(a < b)`, beside
`idempotent(key)` and the rest; how stale a copy may be is
`consistent(eventual, lag<5s)`): see language.md "Recognised invariants".
Something that happens only in certain states is a guard on the owner's state
(`[Orders] ?> {Order}.state = Placed -> …`) or a condition on the transition
(`DualWrite -<Advance>-> NewReads @inv {Diffs}.quiet`); the checks read both
against the machine.

Every document starts with a mode line — exactly `#!spec` (final: binds the
builder, no holes; says what to build, not that it works),
`#!sketch` (partial, holes allowed) or `#!craft` (work in progress), and after it
at most the language version (`#!spec 0.8`). Titles go in
section headers: `--- Checkout ---`. Modifiers (`@inv`, `@sla`, `@timeout`, `×N`,
`@cap`, …), control blocks (`state`, `loop`, `parallel`, `branch`), expansions
(`[X] := { … }`), payloads (`: {X}`, `: verb(args)`, `: op ns.verb(args)`, value literals) and Sigil Normal Form are all
defined in `references/language.md`.

```
#!sketch

--- Checkout ---
(User) -> [API] : {Cart}
[API] -> [Payment] : charge ×3 @timeout(2s)
       !> <PaymentFailed>
[API] ~> <OrderPlaced> -> |Ledger|
```

## Tools

One command, `python3 scripts/bin/sigil <lint|check|view|export>`, Python 3 standard
library only. Write the document to a file (e.g. `/tmp/doc.sigil`) first; `sigil lint`,
`sigil check` and `sigil export --mermaid` also accept `-` for stdin. Use the `sigil`
that ships with this skill; `sigil --version` names it. A flag this file names that
your sigil rejects means an old install: say so and use `--once`/`--help`; do not
guess paths.

| Task | Command | Result |
| --- | --- | --- |
| Validate | `python3 scripts/bin/sigil lint FILE` | one `severity:line:rule: message` per issue; exit 0 clean, 1 warnings, 2 errors |
| Check the design | `python3 scripts/bin/sigil check FILE [--mode sketch\|craft\|spec] [--k N] [--overlaps off\|listed\|all\|N] [--budget N\|all] [--jobs N] [--checkpoint FILE] [--export] [--json] [--all]` | composition findings, one `severity:line:SGCnnn: name: message` each (in craft the message is a question), then `accepted:line:SGCnnn: name: reason` per acknowledged one; `--json` adds each rule's why and the declaration that satisfies it; `--rules` lists the rules; `--overlaps` picks the overlap runs (default `all` in spec, `off` in sketch and craft; see **simulate**); `--budget N` (default 2048; an unrun budget is info, never a gate; a document may set `#% budget=N`); `--budget all` runs everything, for a deep check the user asks for (hours on a large spec: run it in a background terminal with `--checkpoint FILE`, which resumes it if stopped); `--jobs N` sets the worker processes (default one per CPU); `--export` adds the export readiness rules (see **export**); exit codes as lint |
| Both at once | `python3 scripts/bin/sigil lint FILE --deep` | lint diagnostics and check findings merged by line, acknowledged findings last; exits with the worse of the two codes |
| Draw in the terminal | `python3 scripts/bin/sigil view FILE --once --graph [--depth N\|all] [--payloads] [--mods] [--access] [--no-lint]` | box-drawing graph, its legend (the `arrows …` rows; `--no-legend` drops it) + lint summary; exit 1 on lint error; control blocks as titled frames, joins as bars, sections as dividers; `--mods` modifier chips, `--access` the permission graph (`r` / `w` / `b` heads, `1w` / `Nw` writer badges) |
| Show comments | `python3 scripts/bin/sigil view FILE --once --notes markers` (`--notes callouts` in `--tree`) | commented nodes tagged `#N`, notes listed (or drawn as margin boxes) |
| Call graph, left to right | `python3 scripts/bin/sigil view FILE --once [--payloads]` (the default view; `--flow` names it) | bare glyph labels in columns by call depth, a node's first callee on its row (`[API] ─┬─▶ [Payments]`, `├─✖ <Failed>`); one row per callee, so it reads like a call tree and is usually the shortest drawing; `--sim` / `--checks` work here too |
| One run as a timeline | `python3 scripts/bin/sigil view FILE --once --run [--sim SCENARIO] [--depth N] [--unroll N\|all] [--json]` | what did happen in one run (the happy one without `--sim`; every level unless `--depth` folds deeper lanes into their node's): a lane per participant, instance (`{Transform·2}`), recursion level (`↻2`) and activations at once (`∥2`), time left to right; `i2` over the ruler a loop's next iteration (`↺` is a self-call only; `↶` a state's self-transition); `█` working, `░` waiting, a call `╰──▶` at its send tick, retries `╰───✖╰───✖`, a reply `───↩`, `✕` failed, `◌` a spawn in flight, `{…×k more}` folded instances; a note per lane in plain words ("4 attempts, each fails"). `--json`: the timeline as data (lanes, spans with their waits, moves, marks) |
| Hierarchy + wiring | `python3 scripts/bin/sigil view FILE --once --tree [--compact] [--wires auto\|bundle\|quiet\|off\|all]` | composition tree as an outline, each flow as a lane (`●` source, `◀` targets) + legend; `--wires bundle` puts flows into one target (or out of one source) on one trunk, `quiet` also writes lanes into data and events after the source's label, `off` only counts them (`auto`: all, else the first of bundle, folded plugs, quiet, off that fits the width); `--compact` is the view's compact form: tree spacing, graph one-row boxes (`--boxes compact`; `--boxes auto` compacts a graph too wide or tall) |
| Live view for a human | `python3 scripts/bin/sigil view FILE` | full-screen view that redraws on every save (tell the user to run it in their own terminal); keys: `1` `2` `3` `4` graph / tree / flow / run, `t` the next view, `x` sim mode (in it: space play / pause, `,` `.` a frame, `<` `>` an event, `[` `]` scenario, `-` `+` speed, `w` follow), `n` notes (in the run view: run notes / the design's / none), `u` the run view's folding, `e` triggers, `v` events (where they land / as nodes), `s` spacing, `o` layout (wrap, the default: fit the width, grow down, centred / pan: natural, pan across; `--layout` to start in one; the user needs no keys to see it), `c` checks overlay, `d` depth, `p` payloads, `m` modifiers, `a` access, `b` the graph's boxes / the tree's wires, `/` pick a slice (type to filter, a digit or enter picks, `0` the whole design), `{` `}` the previous / next slice, `f` the slice off / on (the whole design, then the last slice; outside the picker), `?` keys and legend, `l` lint panel (a one-line count by default), arrows / `h` `j` `k` `L` or mouse drag / wheel pan, `z` centre across, `g` home (back to the start), `r` reload, `q` quit |
| Run every pathway | `python3 scripts/bin/sigil view FILE --sim all [--json]` | no drawing: per scenario `NAME outcome N frames label`, then indented facts — `states:` each machine's end state, `failed:` what failed (`↩ fallback`, `critical`), `routes:` failure routes taken, `ignored:` events a state had no transition for, `waiting:` nodes left blocked, `open:` joins left open, `bounds:` a base case, visit limit, spawn cap, loop at the cap or cut — then `N scenarios: a ok, b failed, c cut`; always exit 0. `--sim list`: the scenario names and labels |
| Walk one pathway | `python3 scripts/bin/sigil view FILE --once --tree --sim SCENARIO` | the run's last frame over the drawing (`✕` failed, `◉` a machine's state, wires taken vs never taken), then `sim NAME (label): ok\|failed\|cut · N frames` and the run in plain words, one `tNNN …` line per step (`[API] calls [Payments] with charge(total) — attempt 2 of 4`, `[API] routes the failure to <PaymentFailed>`); exit 2 for an unknown scenario, listing the known ones. `--sim SCENARIO --json` (no drawing): the run's facts, `steps` [{frame, tick, text}] and the raw `log` |
| Draw one slice | `python3 scripts/bin/sigil view FILE --once --focus NAME[,NAME]` (any view, with `--sim`, `--checks`, `--run`) | draw one slice: a section title or level (`L2`), a unit (`[Narrator]`, `{Quest}`), a glyph `+N` (it and its neighbours N hops out), `#A-B` lines; stubs `⋯` mark its boundary (a kept flow's far end); the summary says `slice "L2: Campaign" — 14 of 50 nodes, …`; the run is the whole design's; lint stays whole-document (`(1 in slice)`, the rest `(outside)`); a name that matches nothing exits 2 listing the slices |
| List the slices | `python3 scripts/bin/sigil view FILE --slices [--json]` | no drawing: each section, `:=` unit, state machine and composition tree, `KIND NAME  :LINE-END  N nodes  P% prose[  = [X]][  in [Owner]]`: the lines to read to edit it, its distinct nodes, its prose share; `= [X]` when a section's only part is one unit (`--focus` draws it); `in [Owner]` for a nested unit; `--json` rows add `end` and `comments` |
| Read the structure | `python3 scripts/bin/sigil view FILE --structure [--json]` | no drawing: per unit its members by kind (`5 components · 26 shapes · 5 events · 8 stores`; actors apart), flows, the units it calls and holds; then cycles between sibling units with their flows, *up* links, the edge (parts that call an actor), each part's reach out and in, pass-throughs, units over 9 components, parts with no home, writers per store; any mode, exit 0. See **refine** |
| Mark the findings | `python3 scripts/bin/sigil view FILE --once --checks [--tree]` | the check findings marked on the drawing, a checks legend, then each finding's question after lint |
| Show it to the user | the plugin's viewer tool — Claude Code: `view` (`mcp__sigil__view`); pi: `sigil_view` — with `file`, `view` graph\|tree\|flow\|run, `depth`, `scenario`, `frame` N\|last, `play`, `focus` (a slice; `""` the whole design), `asked` (`true` when the user asked to see it) | a live viewer the user watches (a pane or widget, or a herdr / cmux / tmux / zellij split) that redraws on every save; the reply gives the summary, lint and the run's step at that frame (`now:` the narration line, `path:` the hops so far, by branch), never the drawing. See **Showing the user** |
| Export a ready spec | `python3 scripts/bin/sigil export FILE --out DIR [--name NAME] [--dry-run] [--json] [--renamed-from OLD]` | a `#!spec` document that lints and checks clean (with `--export`) written as a build skeleton: a folder per system, a `.md` per component, `manifest.json` (per system: interface and body hash, components, each component's two hashes, depends_on; the dialect, when one is loaded); `--name` names the top system (default: the file's stem); every export writes `delta.json`, and a re-export prints the delta (`added` / `removed` / `rebuild` / `recheck` / `unchanged`); not ready → the blocking lines, exit 2, nothing written; one DIR per spec (a DIR holding another spec's export is refused; `--renamed-from OLD` for a renamed spec, OLD must be gone); `--dry-run` on a sketch or craft document previews what blocks promotion: the mode line, then lint and check as if it were `#!spec`. See **export** |
| Mermaid diagram | `python3 scripts/bin/sigil export FILE --mermaid [--depth N\|all] [--composition subgraphs\|edges\|none] [--spine]` | `flowchart TD` source, in any mode (no gate; for docs or review); present it in a fenced `mermaid` block. Composition trees draw as subgraphs by default; `--spine` draws a subgraph per system the export would make |
| Colour the source | `python3 scripts/bin/sigil highlight FILE [--json]` | the source in the theme's colours, for a person's terminal (a split, or `less -R`); `--json` each line's `[text, role, colour]` runs for a host to paint; `--stream` serves an editor (protocol in `--help`). Not for your replies: read the plain file |

`--depth 0` shows the top level only, `1` (default) opens direct `:=` expansions,
`all` everything. With a dialect (language.md "Dialects"), pass `--dialect NAME`
or set `SIGIL_DIALECT`.

### Showing the user

The user should see the design while you work on it together. There are three
ways to show it. Pick by where you are running:

- **The viewer tool**, in Claude Code (`view`) and pi (`sigil_view`). Use it if
  you have it: once on the file when the design work starts, and again to show
  something particular, such as a run (`scenario`, then `frame` or `play`; the
  user reads its path and narration line, the reply's `path:` and `now:`). It
  redraws on every save, so don't call it after each edit. It draws in a pane
  (Claude Code) or a widget (pi); in a multiplexer (**Where am I?** below) a split
  in herdr, cmux, tmux or zellij, and in Herdr Core a background terminal
  `sigil-<id>` nobody sees until they open it: pass on the reply's `hc attach NAME`.
  When the user asked to see the design, pass `asked: true`: in pi it opens at any
  width. Otherwise, or in Claude Code when the reply still says the viewer is
  waiting, tell the user `/sigil-pane` opens it (`/sigil-pane display
  mod|multiplex|auto` moves it; ctrl+x then Tab gives the pane the keys). If it
  says there is no UI, or the tool fails, use `--once`. On a large design, pass
  `focus` to show one slice (see **Growing one document**).
- **A live view you start yourself**, everywhere else (Codex, OpenCode, a shell
  with no viewer tool), or when the user prefers it. Find where you are with
  **Where am I?** below and start the view the way its row says. It redraws on
  every save, and its keys are in the table above. To show a run, add `--sim
  SCENARIO`, and `--frame N|last` or `--play` to start it at a frame or playing.
- **`--once`**, for you, or when the drawing belongs in your reply. It prints one
  drawing as text. Read it yourself to check the shape, or paste it into a code
  block when the user asked to see it here, or can't run a live view. It is also
  the way to see a run's frame yourself (`--sim NAME --frame N|last`): the
  viewer tool never returns the drawing.

#### Where am I?

Check the rows in order; the first that holds is where you are (the viewer
tool's `display auto` uses the same order). A `TMUX` you see inside hc or cmux is
leaked or faked unless you started that tmux yourself; then use tmux by hand. Run
the view through `sigil frames follow CONTROL`, so that you can point it at another
file, view, depth, run or slice (`"focus":"NAME"` beside `argv`) without opening a
second one:

```sh
D=$(mktemp -d "${TMPDIR:-/tmp}/sigil-view-XXXXXXXXXX"); CONTROL=$D/control.json   # once
# the arguments `sigil view` takes, without `view`; rewrite it whole to retarget the view
(umask 077; printf '%s' '{"argv":["/abs/path/design.sigil","--tree"]}' > "$CONTROL.new" && mv "$CONTROL.new" "$CONTROL")
FOLLOW="python3 scripts/bin/sigil frames follow $CONTROL"
```

| Check | Where | Start the view (reuse first) | Tell the user |
|---|---|---|---|
| `HC_TERMINAL_ID` set, `test -S "$HC_TERMINAL_SOCKET"`, `hc get "$HC_TERMINAL_ID"` exits 0 (`HERDR_ENV` is unset here) | Herdr Core (`hc`) | `hc get sigil-TOPIC --json` shows `"state":"live"`: rewrite the control file its `argv` ends with, nothing else. Else `hc run --bg --no-notify --rm --name sigil-TOPIC --cwd "$PWD" -- $FOLLOW` (hc has no splits; name: 1-32 of `a-z 0-9 - _`) | `hc attach sigil-TOPIC` opens it (`ctrl+\` detaches); you read it with `hc read --lines 0 sigil-TOPIC` |
| `HERDR_ENV=1` and `herdr pane get "$HERDR_PANE_ID"` exits 0 | herdr (the older multiplexer, binary `herdr`) | `herdr pane split "$HERDR_PANE_ID" --direction right --no-focus` (its JSON names the pane P), `herdr pane wait-output P --regex '\S'`, then `herdr pane run P "$FOLLOW"` | it is in the split to the right |
| `CMUX_WORKSPACE_ID` and `CMUX_SURFACE_ID` set, and `cmux ping` exits 0 | cmux (manaflow-ai, macOS; via `cmux ssh` on a remote host) | `cmux new-split right --workspace "$CMUX_WORKSPACE_ID" --surface "$CMUX_SURFACE_ID" --command "exec $FOLLOW"` (note the surface ref it prints, S) | the split to the right; read it with `cmux read-screen --surface S --lines 80`; focus it (`cmux focus-panel --panel S`) only if asked |
| `TMUX` set | tmux | `tmux split-window -h -d -- $FOLLOW` | the split to the right |
| `ZELLIJ` set | zellij | `zellij run --direction right --close-on-exit -- $FOLLOW` | the split to the right |
| none | no multiplexer | the viewer tool if you have one; else nothing | run `python3 scripts/bin/sigil view FILE` in a second terminal; you read `--once` |

- Never decide by a `herdr` command alone: `herdr pane current` succeeds outside
  herdr and names the user's focused pane, not yours.
- Inside cmux, never decide by `TMUX` alone: `cmux claude-teams` sets a fake `TMUX`
  and puts a `tmux` shim on PATH, so `which tmux` proves nothing. The cmux row comes
  first. A cmux tab: `cmux new-surface --workspace "$CMUX_WORKSPACE_ID" --pane P
  --type terminal --focus false --command "exec $FOLLOW"`, P your own pane (the
  `caller` part of `cmux identify --json`), never the focused one.
- `q` closes the view. While it is up, follow touches `CONTROL.alive` every
  second, so a fresh one means rewrite `CONTROL` rather than start another.
- Keep one view per project (in hc a named one, `sigil-statesmon`) and reuse it;
  never open a second view for the same project: retarget its control file. In
  hc, `--no-notify` keeps its exit from typing a note into you, and it ends with
  you unless started with `--outlive-parent`.

### Which view

Pick the view that answers the question at hand. Whenever you open or present a
view, tell the user in one sentence which one you picked and why — e.g. "The flow
view: it reads the checkout's request path and its failure route left to right."

| View | Reads best for | Weak at |
| --- | --- | --- |
| flow (default) | request paths, call chains, failure routes (`├─✖`), payloads (`--payloads`) and findings (`--checks`) on the wire; usually the shortest drawing, and it wraps into bands in a narrow pane. With a run: the route taken | many back-edges or state triggers tangle it |
| tree (`--tree`) | composition and ownership (`\-&` has, `\-*` spawns, `:=` internals — the other views draw a parts-only unit with no parts), state machines with their triggers in a few rows; the narrowest drawing of a small design. With a run: `◉` current states, wires taken | lanes multiply on large designs (past the pane's width they fold into numbered plugs, `●①` … `◀───①`) |
| graph (`--graph`) | overall topology: fan-in (several writers into one store), fan-out, where flows converge; state machines as state diagrams; control blocks as frames | the tallest drawing; in a narrow pane its layers wrap, so it grows taller still |
| run (`--run`) | presenting a simulation: order and timing, retries (`╰───✖` per attempt), spawned instances (`[Bullet·2]`), recursion levels (`↻2`), async hand-offs, fan-out, episodes, a plain-words note per lane; the happy run without `--sim` | shows only what ran — unreached parts are absent, so it is not a picture of the design |

To show a design, start with flow; switch to tree when the question is what owns
or contains what, or the pane is narrow, and to graph for the big picture of a
small design. To present a simulation, use run when the answer is *when*, *how
many times* or *which instance* (retries, spawns, recursion, waiting); use flow
(or tree for state machines) when it is *which route* the run took through the
design. On a large design, `--depth 0` first, then open one expansion at a time;
keep `--depth all` for small documents.

**Growing one document.** A design stays one document per exportable system;
grow it in place.
1. Top level: actors, the units, and one `--- Contract ---` section of shared
   stores and shapes; `--structure` should show the top under ~10 components.
2. Each owner is a unit: a `--- section ---` that owns parts becomes `[Section] :=
   { … }` (a section is only a label; slices see it, tree/`--structure`/check do not).
3. Work on one slice: `view --slices`, then `--focus NAME` with `--sim`/`--checks`
   (the viewer's `focus`); say which slice is open and what you changed ("Showing
   slice L2: Campaign — I moved [Dispatcher] under it"), and clear it (`focus: ""`)
   for the big picture. Edit a slice in the file itself: read only its lines
   (`--slices --json` gives `line`..`end`), change them, then run whole-document
   lint, `--sim` and check. `--focus` narrows what you look at, not what you
   change. Never copy a slice into its own file.
4. Prose budget: see **compress** step 8.
5. Past ~300 lines or ~60 nodes, run `--structure` and `--slices` every round and
   fold sections into units before adding features.

A slice homes a node where it is *defined* (`X := { … }`, `state X { … }`), else
where it is first declared (a bare declaration, a tree root or `\-` entry), else
where it is first written; its stubs `⋯` are the far ends of the flows that leave
it. The tree view reads ownership only from `:=` and `\-`; on a flat design it is
a section list with a lane per flow, so use flow, or slice first.

## Operations

### compress — prose → Sigil
1. List every noun and tag its kind (`[ ]`, `{ }`, `< >`, `( )`, `| |`). Actors are
   *outside* the system boundary; lifecycle states are never actors — they go in a
   `state {Entity} { … }` block.
2. List every verb and map it to an arrow. Verbs like "filters", "excludes",
   "reads" that are not connections become `@inv …`, comments, or explicit flows.
3. Qualifiers become modifiers from the spec's closed vocabulary only (`@loc`,
   `×N`, `@sla(…)`, `@inv …`, `@cap(…)`, `@timeout(t)`, …). If nothing fits, use a
   `# comment` — never an invented `@modifier`.
4. Iteration → `loop`, concurrency → `parallel`, labelled alternatives → `branch`.
   Modes of anything → a `state <owner> { … }` block (the owner may be any glyph:
   `state {Order}`, `state [Checkout]`); name each trigger after the event that
   causes it (`-<Paid>->` with a `<Paid>` event) and the tools wire them together.
5. Layer it: a scannable top level, then `[X] := { … }` expansions below.
   A `--- Section ---` header is a label, not a unit. Tree, `--structure` and
   check read only `X := { … }` and `\-` trees (slices read both). If a section
   owns parts (a shell, a stage, a panel group), write them inside `[Section] :=
   { … }` or as `\->` children of the owner, and keep the top level to the owners
   and actors. When something is *made of* parts (entities and components, UI trees, region →
   cluster → service), write a composition tree — the parent glyph, then indented
   `\-<rel>` branches (`\->` contains, `\-&` has, `\-*->` spawns, `\-{cond}-?` when,
   `\-$` from data, `\-@` attached, `\-{cond}-!` alerts when, `\-*-=` spawns and
   gathers, `\-_` one of; `\-(N)->` gives a sibling N shares, `×N` stays the count)
   — and keep the wiring in ordinary flows. A store under a parent with a count
   (`[Phone]×N` with `\-> |Local|`) is one per instance; a store outside every tree
   is one for all. A flow to a bare name reaches every
   occurrence; a path with no spaces (`[Bullet]/{Transform}`) reaches only the
   occurrences under that parent.
6. Write a shape for data that other parts read: `{Doc} := { path, text, note?,
   rows: {Row} }` (field names only, `?` optional, a glyph a nested shape; no types,
   so say more in a comment). A field change then reaches every part that sends,
   takes or holds `{Doc}` (its interface hash moves on export). Bare names belong
   only in a data expansion (lint SGL191 elsewhere). `{a, b}` is a set, a value
   (`∈ {open, closed}`), never a glyph: a flow to two glyphs is two flows (SGL190).
7. Mark genuine unknowns as holes (sketch/craft only).
8. Keep the prose budget: comments explain the wiring. A comment that states a
   limit, size, retention, format or field rule is normative: turn it into notation
   first (`@inv limit(…)`, `@timeout`, `^N`, a data shape `{X} := {…}`, a state
   block, a `?>` guard), else move it to a linked doc (`# see: docs/x.md#anchor`;
   lint checks the path exists, SGL199). Keep comments under a third of the lines
   and no comment run over ~12 lines (lint SGL196). No campaign, ticket, milestone
   or approval history in the design: that goes in the campaign log. A section
   whose `--slices` row shows 0 nodes is prose: move it out.
9. Emit in Sigil Normal Form, then run `python3 scripts/bin/sigil lint` and fix what it reports.

Output one code block; first line is the mode line (with the language version in
`#!spec`). No prose unless asked.

### expand — Sigil → prose
Walk statements in order; each flow becomes one sentence (source, verb from the
arrow, destination, qualifiers). Blocks become sections, expansions become
subsections, invariants/SLAs become bullet constraints. In `#!spec`, anything not
stated is "unspecified" — never invent defaults. In `#!sketch`, label every
filled-in default as "assumed".

### compare — two documents → structural diff
Align equivalent roles with aliases, reduce both to skeleton form (names → `_`,
keep glyph kinds, arrows, structure), diff the top level first, then deeper
layers. Report: identical shape, same shape with different details, or different
shape — then side-by-side skeletons and the meaningful differences.

### tighten — messy Sigil → Sigil Normal Form
Mode line first, its language version kept as written; aliases clustered at the top; sections shallow → deep; within a
section: declarations, state blocks, sync flow (source → sink), async flows, error
paths, constraints. Inline single-use aliases, chain flows where it stays
readable, list remaining holes under a `# TODO` comment. Always finish with
`python3 scripts/bin/sigil lint`.

### craft — design together, iteratively
Anchor a `#!craft` document on a one-line purpose. Start at the top level;
confirm each new noun's glyph kind with the user instead of assuming it; expand
one component per turn, in the same file; mark gaps as holes *and* say so;
rewrite the file after every substantive change. In the reply, show the whole
document only while it is short (under ~60 lines); after that, show the changed
lines or the slice you changed (the live view shows the rest). Offer a tighten
pass every few turns; propose promotion as soon as the criteria under
**Promotion** hold. Do not produce a finished-looking spec prematurely or drop
into algorithm internals. The user's live view (see **Showing the user**) redraws
on every save: show it once at the start, and read `--once` yourself before
replying.

**One live design.** The design is one file, refined in place until it is
exported. Every change, experiments included, is made in that file and judged by
lint, `--sim all`, `check` and the user's answers. Do not fork it into per-part,
per-milestone or 'focused' spec files, keep a parallel draft, or extract a part to
promote early. Do not write code, prototypes or toy implementations to validate a
craft or sketch. A guarantee the simulator cannot show (durability across a crash,
exactly-once delivery, a provider's limit) is declared on the part that owns it
(`@inv`, `@timeout`, a `!>` route) and marked `# unverified: <fact> — probe: <how>`.
That mark never blocks promotion; it becomes a conformance test for whoever builds
the export. Run a probe only when its answer would change the wiring, and keep it
bounded (a docs lookup or one call, in the scratch directory); then write
`# verified: … (how)` or change the design. Superseded material is deleted; git
keeps it.

**Less is more.** A half-formed idea needs the smallest design that could be it, not
one that covers every phrase the user said.
1. Draw the one path that must work first: the idea's point, end to end, including
   the part where its main unknown lives.
2. A "maybe" or "probably" is a question, not a demand. Ask it in the reply and draw
   nothing for it. A hole marks a gap in the path you drew, not a feature you left
   out.
3. Place each demand in the nearest thing already drawn before adding anything: an
   op on a component, a field or case on a shape, a state or transition on a
   machine, a row in a store. Add a component, store or event only when nothing
   drawn can own the demand without taking on a second concern; one concern per
   part comes before fewest parts.
4. When a demand resembles one already met, generalise the existing part and say
   what varies (data the call carries, a case, `×N`) instead of adding its sibling.
   Several inputs, outputs or variants of one thing are one part with a parameter.
5. Add no machinery for a demand nobody stated: no cache, queue, retry, saga,
   service or store "in case". A check finding is a question for the user, not a
   request for a new part. A value you had to invent (a timeout, a count) is marked
   as assumed.
6. After each round, try to remove one thing. If every row of `--sim all`, failures
   included, and the user's outcomes read the same without a part, delete it.
7. Tell the user in one line what you folded in or left out, so they can ask for it
   back.

**Lift, don't copy.** A behaviour two components share (a style, a frame, a row
format, a key binding, a layout rule) is one unit in the design, wired to every
component that uses it.
1. Before you build a behaviour into a component, read the design for units and
   components that already have it; extend an existing unit before adding one.
2. The second time a behaviour is wanted on another component (asked for, or seen
   in code), lift it; do not wait for a third. Model it in wiring only: the shared
   unit, a `->` edge from each user (`[Panel] -> [Style] : paint({Rows}, {Gap})`),
   and what differs as data the call carries. A comment never carries the
   behaviour (not a rule, a value or a "shared by" note); at most one short line of
   provenance, e.g. `# lifted to spec: row gap asked for on Recipe and Party`.
   Delete the per-component copies from the design, and delete or fix any comment
   the new wiring contradicts, in the same edit.
3. Show the user the lift as a slice (`view FILE --focus UNIT`, the shared unit
   and its users) and say in one line that you lifted a repeated pattern into the
   spec. On their approval, run the gate in order (lint, `--sim all`, `check FILE
   --mode spec --export`), then export (a `#!spec` design; in craft or sketch the
   lift waits for promotion). Only then implement the shared unit once and make
   each component call it. Never copy it, fork a component to vary it, or restyle
   one component by hand.
4. A change the user asks for on one component goes to the shared unit. Tell the
   user which components it reaches (those that call the unit, directly or through
   another unit, read from the design's edges) and whether you changed the unit or
   only wired a new user to it. If they want it on one only, make that a parameter,
   not a copy.

**Spikes come home.** Work done outside the design (a UI mock, a prototype, rounds
of visual tuning) is a spike. Before you call the task done, either model what it
settled into the design (lifted into shared units as above) and conform the code
to the re-export, or delete the spike. Behaviour in the code you touched that the
export does not name is drift: model it or remove it now. List drift elsewhere as
follow-ups; do not sweep it.

**Bootstrap the contract.** When you start a craft (a new `#!craft` document, or
the first design in a repo), propose this block for the repo's `AGENTS.md` (and
its `CLAUDE.md` if it has one, or `@AGENTS.md` there), naming the design file.
Propose it once; add it only with the user's yes; if they decline, do not ask
again in that repo. If the block is already there, keep its file name current when
the design moves or is renamed.

```markdown
## Design contract (re-read at every start and restart)
- `DESIGN.sigil` is the blueprint. Change it before the code; the code conforms to its export.
- Shared behaviour (style, frames, rows, keys, layout) lives once, as a shared unit in the
  sigil wired to every user (wiring, not comments). Lift it there, never per component; show
  the lift as a `--focus` slice and export only after the user approves. When you change a
  shared unit, tell the user every component it reaches, read from the sigil.
- Before reporting a task done: every behaviour in the code you touched is named in the sigil,
  and every spike (mock, prototype, visual tuning) is modeled or deleted; drift outside the
  task is listed, not fixed.
```

After each substantive change, test-drive it with sigil's tools before replying (no code):
1. `python3 scripts/bin/sigil lint FILE --deep` — lint plus the composition checks (see
   **check**); put the findings' questions to the user alongside your next step.
2. `python3 scripts/bin/sigil view FILE --sim all` — run every pathway (see **simulate**)
   and read the table against what the user said the system should do.
3. Drill into any surprising row with `--once --tree --sim NAME` and its log.
4. Turn what you found into a proposed design change or a question for the user —
   never a silent fix.
5. After the change, run `--sim all` again and compare it with the previous table:
   a row whose outcome, states, failures or routes changed without being meant to
   is a behaviour regression — say so.

The outcomes the user confirms ("a declined card cancels the order") are the
design's acceptance rows (scenarios in `--sim all`, not code tests): re-check them
on every run, and keep them in the document as plain comments if that helps
(`# expected: Payments:fails → {Order} Cancelled` — free text, no tool reads it).
Once a feature is in and simulated (steps 1–5 above), take the design through
**refine** before the next one. Once the spec is final and the user wants it
built, see **export**.

**Promotion: when to move up the ladder.** Promotion applies to the whole
document, in place, judged only by sigil's tools and the user's word; never
extract a part to promote it alone.
- craft → sketch: every top-level part placed and its kind confirmed; lint clean;
  `--sim all` has no `cut` row; each open unknown is a hole or an `# unverified:`
  line; the user agrees the shape is right.
- sketch → spec: no holes; `sigil check FILE --mode spec --export` leaves no error
  or warning that is not declared or acknowledged (see **check**; `export FILE
  --out DIR --dry-run` lists them all); every `--sim all` row matches the expected outcomes;
  the user says the design is final. Promoting to spec writes the language
  version on the mode line: `#!spec N.N`, the first two numbers of `sigil
  --version` (lint's SGL004 gives the exact line).

The language version says which release of the notation the document was written
and checked against, so a later release that reads something differently can say
so (lint SGL007: re-check and re-export) and an export records what it was compiled
against. A sketch or craft document without one is unversioned: it is read as the
installed language and follows its updates, and lint and check say so in one line
that is no finding.

Nothing else gates promotion: no code, tests, prototype or separate sketch of a
part, no larger `--budget`. If you think something more is needed, ask the user
rather than adding a gate.

### refine — work the design to its cleanest shape
Refining is a loop, run after every feature added in **craft**, until the design is
the simplest acyclic, composable structure that meets its goal. It is not tied to
any domain or language.
1. **Fix the limits first.** Run `--sim all` and raise `--limit frames=N` (and
   `activations=N`) until no row is `cut`, then write them on the `#%` line
   (`#% frames=N activations=N`, beside any kind words) so every command and every
   round runs at the same limits with no flag (`#%` keys are the simulator's caps,
   not facts about the system: `iterations=2` does not say a loop runs twice). A
   cut run measures nothing, and in spec mode it is a warning that blocks export.
2. **Read the design from each angle below.** Note what each reading shows.
3. **Propose each change** to the user: the change, the pass that found it, and what
   it costs (measured on this file: make the change, take the readings — `--focus
   SLICE --sim all`, `--structure` — and `git restore` it if the user declines).
   Apply only what the user takes.
4. **Re-measure.**
   - **After each change:** `lint FILE --deep`, `view FILE --sim all` and `view FILE
     --structure`, all at the same limits.
   - **Once per round:** `check FILE --mode spec`, which runs every overlap run and
     takes much longer, at the default budget. If it takes more than a minute, run
     it in a named background terminal (see **Where am I?**) and keep working. An
     SGC090 budget hint (info) does not block; raise `--budget` only to chase one
     race the user asks about, and `--budget all` only when the user asks for an
     exhaustive check, never as a promotion gate. A cut run (warn in spec)
     does block: raise the limit on the `#%` line. A change that adds or removes no
     part, flow, state, route or payload field needs no spec check.
   - Compare the happy run's frames, the failure rows and the structure summary
     with the last round.
5. **Stop** when a full round finds nothing the user wants to change. Then check
   the **Promotion** criteria and propose the next mode; do not start another
   round, a prototype or a split to look for more.

`python3 scripts/bin/sigil view FILE --structure [--json]` is the main reading for
several of the passes. For each unit (each `X := { … }`, tree root, and the top) it
lists its members by kind (actors apart), internal flows, the units it calls and
holds; then cycles between sibling units with the flows that make them, *up* links
(a unit's flows into one that encloses it: normal, not cycles), the *edge* (parts
that call an actor), each part's reach out and in, pass-throughs, units over 9
components (actors, shapes, events and stores not counted), parts with no home
(written in two units, neither enclosing the other) and writers per store.

| Pass | Ask | Read it with |
| --- | --- | --- |
| purpose | does every part serve the goal? | `--depth 0`; `check` *unreached*; the run view |
| names | one concern per name, the simplest true name, the right kind? | `--tree`; a name used twice is **one** entity (it merges silently); `--structure` parts with no home |
| dependencies | acyclic, and pointing toward the stable and pure? | `--structure` cycles and *up* links; `check` *unit-cycle*, *expansion-escape* |
| blast radius | if a part failed or were hostile, how far could it reach, and who can drive it? | `--structure` reach, edge and writers per store; each failure row's `failed:` line in `--sim all`; every outside sender drawn as an actor |
| complexity | the least structure that does the job? | `--structure` units over 9 (components only) and pass-throughs (`check` *large-unit*); modes split from their thing; a section that owns parts but is only a `---` label (see **compress** step 5) |
| composability | could each unit be built and tested on its own once exported? (read from its calls; not a reason to build it now) | `--structure` calls per unit; a call that only fetches configuration |
| efficiency | does the work per run fit the goal? | the happy run's frames, compared between versions only; `--run` waits; retries |
| behaviour | does it still do what the user said? | `--sim all` against the expected outcomes; `check --mode spec` (worth reading even on a sketch: it finds unhandled failures) |

The usual changes, in the design's own terms:
- **Break a cycle between siblings** by moving what both sides share down into a
  value both read, or into a unit both depend on. An *up* link that hurts (a layer
  using its parent's part) is fixed by making that part a sibling unit.
- **Pass configuration** (a clock, sizes, capabilities, a theme) in as data, not as a call.
- **Keep the edge small:** only the parts that touch the outside world talk to
  actors.
- **Wire narrowly, but within the home rules.** From an outer level, including an
  actor's entry line, point at the inner part it uses: a coarse edge to a whole unit
  pulls every failure behind it into the caller's runs. Between sibling units, call
  the unit itself. Naming a sibling's part makes that part homeless (*no-home*
  under `--export`).
- **Contain the blast radius:**
  - draw every trust boundary as an actor with what it sends (an entry at the top
    pointing at the part it reaches);
  - give each device or store one writer;
  - decode untrusted input into the design's own values, and never forward it raw;
  - put the powerful parts (spawning, loading code, writing, the network) at the
    edge, with the least reach;
  - make every failure end in a fallback or a named error its caller handles. No
    failure rows in `--sim all` means the design draws no failures: draw the ones
    the system handles.
- **Shrink:** fold a mode into its owner, merge two parts doing one concern, group
  a large unit into families, and delete a layer that isolates nothing.

**What to apply and what to propose:**
- **A refinement** is a structural change the user agrees to, made for a reason a
  pass gave. It is not a way to quiet a check finding (see **check**).
- **A notation fix that only restates what the document already says** (its
  comments call a send conditional, so it becomes `?>`) is applied. The findings it
  uncovers go to the user as questions.
- **A truer relation kind** (`\-_` one of, `\-*->` spawns) may raise new questions.
  Ask them; don't fall back to a vaguer kind.
- **With no user to ask** (a delegated run), apply only changes that make the design
  match what is already known: the code, the stated decisions, the comments. List
  the rest as proposals, each with its reason and measured cost. Never create a
  new design file or prototype in a delegated run.

**The system's kind.** Early in a craft session, ask the user once what kind of
system it is and write the answer on a `#%` line under the mode line (language.md
"System kind"): its shape (`service`, `library`, `daemon`, `job`), reach
(`networked`, `in-process`) and concurrency (`concurrent`, `deterministic`); write
only the words that differ from the first, the default. The kind turns off the rule
groups that cannot apply — a `library` is not asked who calls it, a `daemon` not
what ends it — and the check's summary names the rules it turned off. Never write
or change a kind to quiet a finding: it is a fact the user states. A finding the
kind does not cover, such as *saga-uncompensated* over pure parts, is still answered
by declaring or acknowledging it. **A design that uses a library** names the library's
parts as op calls (`: op cure.paint(view)`), not as components: a component would
be exported as something to build, and would merge with any part of the same name.
Acknowledge the op calls' missing timeouts document-wide, as in-process library
calls.

### lint — validate
Run `python3 scripts/bin/sigil lint FILE`. Report each diagnostic with a suggested fix
(the rule ID and message explain the problem; `references/language.md` has the
rule). Surface issues before rewriting — let the user decide. Fix lint errors
before reading check findings (`--deep` shows both): a malformed line can explain
a finding.

### check — does the design say how its risks are handled?
`sigil check` asks of a design what lint cannot: an external call with no
timeout, a retry on a write with no idempotency, two writers on one store, a failure
with no route, a race, an event nothing handles, an unbounded recursion. A finding
never forbids a shape; it names a risk the document leaves undeclared. Run it in
**craft** (findings are `warn` questions) and **spec** (findings of binding rules
are errors); in sketch they are hidden (`--all` shows them).
1. Run `python3 scripts/bin/sigil check FILE` (or `sigil lint FILE --deep`). Its
   summary names any rules the `#%` kind turned off; an acknowledgement of one of
   them is reported unused (SGC003): delete it, the kind says it once. For a rule's
   rationale and the declarations that satisfy it, use `--json` (`why`, `fix`).
2. Put each finding to the user **as its question** (craft prints it; in spec turn
   the statement into one), in the design's own terms, and let the user answer.
   A finding marked `(guessed: …)` rests on a guess about a name — say so.
   In spec mode a run the simulator cut at its limits is a warning
   (*exploration-incomplete*): raise the limit on the `#%` line (see **refine**
   step 1) before trusting the rest. A `#&` declaration whose dialect is not available leaves
   an SGL189 warning until it is; say so rather than removing the declaration.
   A behavioural finding names its witness run; one named `Entry@t` (`race: … in
   the Bob@0 run`) is two entries running at once — replay it with
   `sigil view FILE --once --run --sim Bob@0` and show the user where they meet.
   One named `Owner=State` (spec mode walks these too) began that machine in a
   later state: `--sim Ticket=Done` replays it. Ask what the state should do with
   the event, as for any dropped event.
3. Resolve it in one of two ways only:
   - **declare** the handling in the notation the spec already has — `@timeout(t)`,
     `@deadline(t)`, `×N` with `@after(…)`, `@fallback(x)`, a `!>` route, a
     recognised `@inv` (`idempotent(key)`, `atomic(…)`, `cas(field)`,
     `depth <= N`, …), `@owns |S|`, `@read(…)` / `@write(…)`, a `^N` bound, an
     `@sla`, a `?>` exit, a terminal state `$`, a consumer for an event, a
     self-loop that ignores an event on purpose (several at once as a trigger list,
     `Built -<Planned, Passed>-> Built`; after the end, `$ -<Passed>-> $`; for the event
     that begins a record arriving again, `{Order} @inv unique(order_id)`, which says
     it begins another order) — whatever
     the user's answer says is true of the system. `@cap(…)` is a capability
     requirement, not a bound: it resolves no finding;
   - or **acknowledge** it, when the user accepts the risk: a comment
     `# accepts: rule-name — the reason` trailing the line or on the line(s)
     directly above it; on or above a block's header or on its `}` to cover the
     block (a `#& name {` declaration's too, trailing or above it); or before the
     first statement, separated from it by a blank line, to cover the document.
     The reason is required; the finding is then listed as `accepted:` and no
     longer counts. An acknowledgement of `unit-cycle` or `large-unit` on a unit's
     header is the unit's in an export, not each member's.
   - A finding caused by the tool misreading the document is a sigil bug. Cut a
     repro of 10 lines or fewer in the scratch directory, tell the user the rule,
     line and repro, and keep refining. Do not reshape or fork the design, patch
     the installed tool, or export a stripped copy. If the bug blocks the export
     gate, ask the user; only with their consent acknowledge it with `sigil bug:`
     and the repro in the reason (`ack-unused` flags it once the fix lands). A
     document-wide acknowledgement needs the user's own answer to that rule's
     question, and its reason must be about the design, not the implementation
     ('the code does it in one commit' means declare `@inv atomic(…)`). After
     upgrading sigil, re-run check and delete any acknowledgement whose reason
     blames the tool.
4. **Never reshape the design to make a finding go away** — do not remove a call,
   a writer, a retry or a branch, merge components or reroute flows unless the user
   asks for that change. An unusual shape with its risks declared is a passing
   design; the check asks for explicitness, not for a different architecture.
   (A structural change proposed on a **refine** pass, with its reason, is not
   this: put it to the user, and apply it only if they take it.)
5. Fix the acknowledgement itself when check reports `ack-unknown-rule`,
   `ack-without-reason` or `ack-unused` (correct the name, add the reason, delete
   the stale line); these three cannot be acknowledged. In craft (k = 1) an
   acknowledgement of a behavioural rule that covers nothing is only an info hint
   naming the k: run `check --k 2` (spec's) before deleting it.

To show the user where the findings sit, draw them: `python3 scripts/bin/sigil view FILE
--once --checks` (or `c` in the live view).

### simulate — run the design while you build it
Sigil does not execute; `sigil view --sim` is the viewer's reading of a design — tokens
moving along its flows, deterministic, no values computed. It is your test harness:
run it to find out what the design does, not only to show the user. Its runs and
`sigil check` are the validation a design needs before promotion and export: they
show it is complete and consistent. Whether code meets it is tested after export,
against the export, by whoever builds it (the manifest's components are the
acceptance targets); that testing never gates promotion.
1. `python3 scripts/bin/sigil view FILE --sim all` runs every scenario. `happy` takes every
   default (calls succeed, `?>` skipped, the first member of a race / alternative /
   branch wins); each other row is one deviation — `Caller.verb:fails` / `:fallback`,
   `Src->Dst:fails`, `Node:fails`, `Src?>Dst`, `Src&?Member`, `Src/Member`,
   `header=arm`, `Owner.State-ev->Other`. The last rows are overlap runs, `Entry@t`:
   a later entry started at tick t while an earlier entry's episode still runs, at
   the moments it reaches something that episode is busy with. `--sim list` lists
   them all; `a+b` combines two for a single run (`Builder.claim:fallback+Author@25`).
   Then the state starts, `Owner=State`: that machine begun in a later state, so a
   way out of it is walked that a run from the initial state may never reach; any
   state the owner's block names runs by name and combines with `+`
   (`Ticket.kind=urgent+Ticket=Done`).
2. Judge each row against the intent: every failure ends somewhere intended (a
   `routes:` entry, a fallback, or a `failed` the user accepts — `failed` with no
   route is a failure nobody handles); machines end in the expected `states:`; a
   fan-out or `&` reaches everyone (no `open:` join, no `waiting:` node); `ignored:`
   events are ones the state should ignore; no `cut` and no `bounds:` the design
   should have stated — a base case, visit limit or spawn cap is a recursion, cycle
   or spawn the design leaves open, and a loop at the cap has no `@times`. To see
   past a bound, rerun with `--limit NAME=N` (e.g. `depth=6`); that explores
   further, it never fixes the design.
   Entries run one after another unless a scenario starts one at a tick, so a design
   with two or more entries (two actors, a job and a user) also needs the question
   "what if they happen at once?": read the `Entry@t` rows, try other ticks by name
   (`--once --sim Author@40`; the log leads each sentence with its episode, `ep2:`),
   and run `sigil check --mode spec` (or `--overlaps all`), which starts each later
   entry at every tick of an earlier one's episode and names the run where two
   entries race (two writers, an event landing in a state that exists only
   mid-episode). That sweep is the exhaustive pass, made once a round (see
   **refine** step 4); sketch and craft checks skip it (`--overlaps off`).
   `--overlaps listed` tries only the listed `Entry@t` runs, `--overlaps N` caps it.
3. A surprising row: `--once --tree --sim NAME` draws its last frame and prints the
   run in plain words, one `tNNN …` line per step; find where the run diverged from
   the intent, and quote those lines to the user (`--sim NAME --json` has them as
   `steps`, with the raw `log`).
4. Propose the Sigil change (or ask) in the design's own terms; once it is made,
   `--sim all` again and diff against the previous table. The simulator's own
   choices (bounds, written order, ticks, frame counts) are not the design's
   behaviour — don't present them as such; a frame count moving is not a regression.

The user can watch the same runs live (`x` in the live view; its keys are in the
table above): every view narrates the path of hops so far, the last few events and
what is happening now.

### export — hand a final spec to whoever builds it
`sigil export` writes a final spec as a build skeleton. Export only when the
user says the design is final: a `#!spec` document that lints clean and passes
`sigil check --export` (spec mode, overlap runs included) with no error or warning left
unacknowledged. The tool enforces that gate itself.
1. Run `python3 scripts/bin/sigil check FILE --export` first. Its two extra rules are about
   the export's shape: `no-home` (SGC401, a component written in two systems,
   neither enclosing the other) and `untyped-boundary` (SGC402, a flow across a
   system boundary with no payload, or a call across one with no `=> return`).
   Resolve them as any finding — ask the user, then declare or acknowledge; never
   reshape. Systems are each `X := { … }` expansion (a data expansion
   `{X} := { … }` is the data's shape, no system), each composition-tree root,
   and the top level (named after the file, or `--name NAME`); "Ready to export" in
   `references/language.md` has the rules. To make a root service the project
   itself, name the file after it (`[Shop]` in `shop.sigil`, or `--name shop`): its
   tree or expansion is then the top level, not a second system. Declare each part
   in one unit (a line of its own, a tree, a modifier line) and only name it in the
   flows of the others: a level that only reaches a part, or names it in passing (a
   `branch on {X}.f` subject, an arm, a borrow, a join), is never its home, so
   `no-home` asks only about parts declared in two sibling units. Data a flow
   carries counts as a dependency: a payload naming a homed `{D}` makes both ends
   depend on `{D}`'s system. An interface is what crosses a boundary: a system
   described only by its tree, that nobody calls and whose tree holds no data, has an
   empty one, so write the flow that calls it (`[App] -> [Tab] : view({Board})`) and
   the shapes of the data it holds or is sent. Descriptions come from the `#`
   comments, as "Descriptions" in `references/language.md` reads them: a header
   comment needs a blank line after it to describe the top system; a trailing
   comment on a line that draws flows is those flows' note; `# see:` links go under
   the component's "See", `# accepts:` lines under its Requirements.
2. `python3 scripts/bin/sigil export FILE --out DIR`. If it exits 2 it prints what blocks
   it (lint errors, findings, a non-spec mode line, a spec with no language
   version) and writes nothing; take those
   back to the user like any finding.
3. What the folder means: one folder per system, one `.md` per component (kind,
   description, interface, requirements, lifecycle, as the spec states them —
   no target-language types), `system.json` the same as data, `README.md` the
   index. **`manifest.json` is the contract**: per system its interface hash (the
   flows across its boundary, the shapes of the data they carry when one is written,
   and the data its tree holds), body hash (everything in it), components, each
   component's interface and body hash, depends_on (its own flows) and parent (the
   enclosing system); with a dialect loaded, the
   dialect's name and version. `system.json` adds each component's and flow's spec
   `lines`, the system's `#&` declarations and its `shapes`. No hash reads line numbers or the
   top system's name. The manifest is written last, so a folder without it is no
   finished export.
4. After the spec changes, export again into the same DIR (`--dry-run` first to
   preview). The delta (printed, and in `delta.json`; `--json` for data) is the work
   to redo: `rebuild` systems changed inside; `recheck` systems are unchanged but
   depend on one whose interface moved (`X (via Outer)` when through an enclosing
   system); `added` / `removed` are new or gone; `unchanged` need nothing.
   Reformatting or reordering changes no hash; adding a field to `{Doc}` rebuilds
   the systems that carry or hold it. Tell the user these lists.
5. Building against the export happens outside sigil; that is where runtime
   evidence such as crash tests and conformance matrices belongs, written against
   the exported components. Implementation starts from an export: if code shows the
   design wrong, change the design first, then re-export. `sigil export` writes the folder
   and stops. Don't run a build loop, track who builds what, or keep a ledger of
   it here; a builder's own files in a system folder are left alone on re-export.

### view / Mermaid — show the shape
For a quick look in the conversation, show `view FILE --once` in a plain code block,
in the view that fits (see **Which view**), saying which and why; a crowded one
(over ~40 nodes or 3 levels) a slice or a lower `--depth` at a time. For docs, present
`export FILE --mermaid` (`--spine`: the systems an export would make).

## Pitfalls

- Wrong glyph kind: `{Order}` is the record, `[OrderSvc]` the component,
  `<OrderPlaced>` the event.
- `->` calls, `=>` produces; `~>` is async; `!>` is only for failure paths.
  Route `!>` to an event `<Failed>` or to the component that handles it; never
  name an outcome as a component (`!> [Rejected]`) (lint SGL198).
  A call's route can go on its own line or after its payload or return on the call
  line (`[A] -> [B] : run({X}) => {Y} !> <Fail>`): both are the call's route. With
  no payload or return before it, `[A] -> [B] !> <E>` is `[B]`'s route instead.
- A line starting with an arrow continues the previous line's *subject*.
- `&` is a strict join; use `&?` for a race.
- "Has" / "made of" is a composition branch (`\-& {Health}`), not a flow; a branch
  never carries traffic.
- No `;` separators, no reverse arrows, no prose verbs between glyphs, no
  invented keywords or modifiers.
- One name is one entity everywhere in a document: a component named the same in
  two expansions is a single component, wired into both.
- `[X] := free text` is not a definition (it draws nothing); write `# [X]: …`
  (lint SGL197). A task plan is not a design: keep campaign DAGs in the campaign
  markdown.
- One system, one design file. A second file only for a separately shipped system
  the user names; mark the shared stores and shapes there `# shared: other.sigil`
  (`lint --deep` compares them and warns on drift). Never split one system to keep
  it small: use units and slices.
- A send that happens only sometimes is `?>`, not `~>`. Every plain send fires in
  the happy run, so a happy run where alternatives all fire is not the system's
  happy path (an order both built and pruned).
- Sigil models wiring, not algorithms or data-structure internals — keep a
  component's internals opaque and point to prose or code for them.
