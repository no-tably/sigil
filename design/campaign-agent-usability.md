# Campaign: agent usability — refine in place, a viewer that shows itself, cmux

Date: 2026-12-15. Base: sigil `main` @ b5efcfe (slices `--focus`/`--slices`, compact graph
`--boxes`, tree `--wires`, hc detection, SKILL.md "Where am I?" table and the four 0.7.1
bug fixes are merged).

**Goal.** An agent should do three things without help: refine one sigil document in
place until it is exported; show the design so the user can read it with no keys; and
find the multiplexer it is in, cmux included. It should never fork the design into
per-part files or validate it with toy code before export.

**Method.** Five read-only scouts and one critic.
- **cmux:** vendor docs and CLI contract.
- **layout:** `ViewState.frame` measured for 4 files × 4 views × 5 pane sizes, plus `frames draw` and a live hc view.
- **usage:** 33 pi sessions; 4,866 tool calls; 287 `sigil check` and 37 `sigil_view` calls; the statesmon and pi-sidequest repos.
- **rules:** SKILL.md, language.md, docs/tools.md, examples.md and the check, lint and export message strings, each tested on scratch files.
- **growth:** daemo.sigil, pipeline.sigil and widget.sigil measured; experiments on copies.

The critic checked 47 cited targets verbatim against b5efcfe, corrected six citations, resolved seven conflicts between scouts and added four items. This file applies those corrections: merged findings, fixed line numbers, and lowered or raised priorities. Nothing the critic refuted is kept. Line numbers are b5efcfe's. pi-sidequest has uncommitted edits to `design/widget.sigil`, so its line numbers may move.

**Sources.**
- **Code:** `skills/sigil/SKILL.md`, `language.md`, `examples.md`, `docs/tools.md`, `README.md`, `CHANGELOG.md`; `sigil/present/{app,frames}.py`, `sigil/present/views/{tree,graph}.py`, `sigil/analyse/{check.py,rules/trace.py,lint/}`, `sigil/publish/exporter.py`, `sigil/model/{slice,structure}.py`, `sigil/core/{parse,comments}.py`; `plugin/claude/hooks/{logic.ts,sigil.tsx}`, `plugin/claude/types/index.d.ts`, `plugin/pi/extensions/sigil/index.ts`, and their tests.
- **Downstream:** `/home/exedev/workspace/AGENTS.md`, `statesmon/{AGENTS.md,daemo.sigil,design/}` and `pi-sidequest/{AGENTS.md,design/,campaigns/}`.
- **pi sessions:** under `~/.pi/agent/sessions/--home-exedev-workspace-{statesmon,pi-sidequest}--/`. They are cited as `<session timestamp> L<line>`.
- **cmux:** manaflow-ai/cmux `README.md`, `docs/cli-contract.md`, cmux.com/docs/{api,ssh,agent-integrations/claude-code-teams}.md, and the cmux-skills `cmux-cli/SKILL.md`.

**Data limits.**
- statesmon and pi-sidequest have only pi sessions, not Claude Code sessions.
- cmux cannot run on this Linux VM: the app is macOS-only, so it is reached only through `cmux ssh`. Every cmux reply format below marked UNVERIFIED comes from conflicting docs and was not observed.

## What the evidence says

1. **The forking came from our own wording.** From Dec 9 to Dec 10, the statesmon agent wrote 10 per-feature sketches, now in `statesmon/design/history/`: core-agent, durable-decision, external-wake, git-wake-plug, local-wake-service, operator-control, tls-wake-pilot, unit-job, unit-wake and wake-webhook. It also wrote 5 campaign-DAG `.sigil` files and code "gates" for each. Each step of its reasoning matches a SKILL phrase:
   - "test-driven" (SKILL.md:270-271)
   - "acceptance tests" (:266)
   - "can each unit be used and tested alone?" (:320)
   - "measured, if you tried it on a copy" (:286-287)
   - "Multi-file systems … mark the copies" (:587-588)
   - "binding" (language.md:1096)

   No line says to keep one file, refine it in place and build from the export. The user had to correct this (2026-12-13T10-27-47 L98): "statesmon.sigil should be the live sketch … the spec should come before the implementation".
2. **Promotion is undefined, so agents invent gates.** "once holes are resolved" (SKILL.md:246) and "when authoring concludes" (language.md:1102) are the only criteria. The agent added runtime proofs, a separate sketch per part and ever larger `--budget` values. SGC090's "Is what it ran enough evidence?" (trace.py:1254-1255, check.py:866-867) invites the last of these, although the budget hint never blocks (check.py:864 is `"hint"`).
3. **Files fill with prose.** daemo.sigil grew to 1103 lines, 699 of them comments (63%):
   - comment runs of up to 78 lines;
   - two sections with 0 nodes (:254, :501);
   - campaign IDs inside the spec;
   - 0 `# see:` links;
   - a top unit with 185 members.

   Lint says OK. SKILL.md:213-216's "under a third" is not enforced.
4. **The viewer rarely appeared.** 29 of 37 `sigil_view` calls returned "widget is waiting" and 4 returned "no multiplexer". Most of these happened because pi still loads the 0.7.1 install, which cannot detect hc (critic). When a view did open, the layout made the user work:
   - the footer took 15 of 24 rows;
   - `auto` chose pan by aspect ratio when wrap fit;
   - every drawing hugged the left edge;
   - `z` did nothing in wrap;
   - resize kept a stale origin.

   Every agent-launched hc view starts headless at 200×120 and is resized on the user's first attach, so the stale origin hits all of them.
5. **cmux inside `cmux claude-teams` is detected as tmux.** That mode sets a synthetic `TMUX`/`TMUX_PANE` and puts a tmux shim on PATH. Today `detectMux` (logic.ts:40) would send `tmux split-window` through the shim, and for a tab, `tmux new-window`, which the shim turns into a whole new cmux workspace.

## Principles: how an agent operates on a sigil design

These are the rules the campaign writes into SKILL.md. Their exact text is in C1–C5 and D1–D3.

1. **One live design, refined in place.** One system is one file. Every change, experiments included, goes into that file and is judged by lint, `--sim all`, `check` and the user's answers. Do not create per-part, per-milestone or "focused" spec files, parallel drafts, or early extractions. Superseded material is deleted, and git keeps it.
2. **The ladder: craft → sketch → spec → export, judged only by sigil's tools and the user.**
   - **craft → sketch:** parts placed, lint clean, no `cut` row, unknowns written as holes or `# unverified:`, and the user agrees on the shape.
   - **sketch → spec:** no holes, `check --mode spec --export` clean apart from declared or acknowledged findings, the `--sim all` rows as expected, and the user says the design is final. This is the same test as the export gate.
   - Nothing else gates promotion: no code, prototypes, per-part sketches or larger budgets.
   - A spec is final and binds the builder. It does not claim the system exists or works.
3. **Code comes after export.** Runtime evidence (crash tests, conformance tests) is written against the exported components. If the code shows the design is wrong, change the design and re-export.
4. **Write outside facts down; do not prove them first.** Declare the claim in notation (`@inv`, `@timeout`, a `!>` route) and mark it `# unverified: <fact> — probe: <how>`. Run a probe only when its answer would change the wiring, and keep it bounded: a docs lookup or one call, in scratch. Never hold a document back while waiting for a probe.
5. **Slices are for focus, not files.** `--slices`, `--focus` and `--slices --json` line ranges narrow what you read and show. Lint, check and sim stay whole-document. A part that needs room becomes a `[Part] := { … }` unit in the same file.
6. **Units per owner and a short top level.** The top level holds actors, units and one contract section. A `---` section that owns parts becomes `[Section] := { … }`.
7. **Prose budget.**
   - Comments explain wiring and stay under a third of the lines. No comment run is longer than about 12 lines.
   - A limit, size, retention or format rule becomes notation; failing that, it goes to a linked doc (`# see: path#anchor`).
   - Campaign, ticket and approval history never goes in the design.
   - Lint reports these (SGL196).
8. **A tool bug is reported, not worked around.** Make a repro of 10 lines or fewer in scratch, tell the user and keep refining. Never reshape, fork, patch the installed tool, or export a stripped copy. Acknowledge a bug only with the user's consent and a `sigil bug:` reason.
9. **Show the user according to the environment.** Use the viewer tool first, with `asked: true` when the user asked to see the design. Otherwise use the "Where am I?" row (hc, herdr, cmux, tmux, zellij, none) and keep one named view per project, retargeting its control file. The default view fits the pane and centres the drawing, so the user needs no keys to read it.

## Workstreams

Priorities: **P0** blocks the user's stated asks, **P1** should land in this campaign, **P2** is polish or downstream follow-up. Item ids are new; the source finding ids are listed under each item as *from:*.

### A. mux (cmux, detection order, viewer hosts)

- [x] **A1 cmux-detect** · tags mux, plugin · **P0**
  *from:* cmux-claude-teams-fake-tmux, cmux-host-env-liveness, fix-cmux-order
  - **Problem.** `cmux claude-teams` "Sets TMUX and TMUX_PANE to simulate tmux" and "Prepends the shim directory to PATH" (cmux.com/docs/agent-integrations/claude-code-teams.md:17-21). logic.ts:40 `if (env.tmux) return 'tmux'` has no cmux check, so the split goes through the shim (logic.ts:340), and `placement tab` runs `tmux new-window`, which creates a new cmux workspace (logic.ts:357). The hosts never read `CMUX_*`: sigil.tsx:104-112 and pi index.ts:308-313. The vendor's own detection test is both ids set plus `[ -S "$SOCK" ]` with `SOCK=${CMUX_SOCKET_PATH:-/tmp/cmux.sock}` (cmux.com/docs/api.md). `CMUX_SOCKET` is a deprecated alias (cli-contract.md:53).
  - **Change.**
    - Add `cmux`, `cmuxWorkspace`, `cmuxSocket` and `cmuxTeams` to `MuxEnv`.
    - The hosts pass `cmuxSocket` only while that path is a socket, using the same stat test as `HC_TERMINAL_SOCKET`, so a stale variable falls through.
    - Order: hc, herdr, **cmux**, tmux, zellij.
    - cmux beats a `TMUX` unless `TMUX` is set and `CMUX_CLAUDE_TEAMS_CMUX_BIN` is unset. That case is a real tmux started inside cmux, which is nearer.
    - If the teams signal proves unreliable, cmux always beats `TMUX`.
    - Over the `cmux ssh` relay the socket may not be a file (UNVERIFIED). In that case accept `cmux ping` exit 0, probed once per session.
    - Add `'cmux'` to the `Mux` type.
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | plugin/claude/hooks/logic.ts:29-32 | "`herdr` HERDR_ENV, `tmux` TMUX, `zellij` ZELLIJ." / `export type MuxEnv = { hc?; hcSocket?; herdr?; tmux?; zellij? }` | add "`cmux` CMUX_SURFACE_ID with CMUX_WORKSPACE_ID and a live CMUX_SOCKET_PATH; `cmuxTeams` CMUX_CLAUDE_TEAMS_CMUX_BIN" and the four fields | hosts need to pass the cmux signals |
    | plugin/claude/hooks/logic.ts:34-36 | "Herdr Core (hc: …), herdr, tmux, zellij; else null." | "Herdr Core (hc), herdr, cmux (both CMUX_* ids and a live socket), tmux, zellij; else null. An inner multiplexer sets its own variable and inherits the outer one's, so the nearer one is listed first, except TMUX, which cmux claude-teams fakes." | states the order and the reason for it |
    | plugin/claude/hooks/logic.ts:39 (insert after) | — | `if (env.cmux && env.cmuxWorkspace && env.cmuxSocket && !(env.tmux && !env.cmuxTeams)) return 'cmux'` | detects cmux before the faked TMUX |
    | plugin/claude/hooks/sigil.tsx:104-105 | "The multiplexer's variables; HC_TERMINAL_SOCKET only while its file is there" | "…; HC_TERMINAL_SOCKET and CMUX_SOCKET_PATH (else CMUX_SOCKET, else /tmp/cmux.sock) only while their file is a socket (a stale variable falls through to the next multiplexer)" | liveness, as for hc |
    | plugin/claude/hooks/sigil.tsx:109-112, plugin/pi/extensions/sigil/index.ts:310-313 | muxEnv/env() read HC_*, HERDR_ENV, TMUX, ZELLIJ | also `cmux: CMUX_SURFACE_ID, cmuxWorkspace: CMUX_WORKSPACE_ID, cmuxSocket: <socket-checked path>, cmuxTeams: CMUX_CLAUDE_TEAMS_CMUX_BIN` (pi uses isSocket, index.ts:68-75) | both hosts |
    | plugin/claude/types/index.d.ts:61, plugin/pi/extensions/sigil/index.ts:42 | `type Mux = 'hc' \| 'herdr' \| 'tmux' \| 'zellij'` | `… \| 'cmux'` | the new value |
  - **Acceptance.**
    - `detectMux({cmux:'u1',cmuxWorkspace:'w1',cmuxSocket:'/tmp/cmux.sock',tmux:'/tmp/shim,1,0',cmuxTeams:'/x/cmux'}) === 'cmux'`.
    - Without a socket it gives `null`.
    - With hc set it gives `'hc'`; with `herdr:'1'` it gives `'herdr'`.
    - With the ids set and the socket path naming a regular file, `/sigil-pane display` falls through.
  - **Depends on:** nothing. A2, A3, A4 and A6 build on it.

- [x] **A2 cmux-open-reuse-argv** · tags mux, plugin · **P1**
  *from:* cmux-open-reuse-argv
  - **Problem.** No argv exists for cmux.
  - **Contract** (cli-contract.md:164, :665-690): `new-split … --command <text>` types the text into an interactive shell with one Enter, and "the shell remains after the command exits".
  - **Reply format is UNVERIFIED.** It is documented three ways: "OK", "OK surface:N pane:N workspace:N" and "OK surface=surface:5 pane=pane:3".
  - **Reuse already works** through the `.alive` heartbeat: sigil.tsx:322, isAlive :390-393.
  - **Change.**
    - **splitArgv:** `['cmux','new-split','right','--workspace',W,'--surface',S,'--command','exec '+shellQuote(follow)]`. Add `--focus false` only if `cmux new-split --help` lists it.
    - **tabArgv:** `['cmux','new-surface','--workspace',W,'--pane',P,'--type','terminal','--focus','false','--command','exec '+…]`, with P the caller's pane. Never take the focused pane, for the same reason as the herdr rule at SKILL.md:138.
    - **Reply parsing:** a new `cmuxSurfaceOf(stdout)` accepts JSON or a `surface[:=]` token.
    - **Readiness:** no readiness wait is needed, unlike herdr at logic.ts:484-488.
    - **Agent's verbs:** read with `cmux read-screen --surface S --lines 80`; focus with `cmux focus-panel --panel S`, only when asked; close with `cmux close-surface --surface S`.
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | plugin/claude/hooks/logic.ts:329 | "herdr runs a pane's command as typed" | "herdr and cmux type a pane's command into its shell" | cmux behaves the same way |
    | plugin/claude/hooks/logic.ts:337-343 | splitArgv: hc, herdr, tmux, zellij branches | add the cmux branch above | opens the split |
    | plugin/claude/hooks/logic.ts:348-361 | tabArgv comment and branches name herdr tab / tmux window / zellij tab | add "a cmux tab (new-surface in the caller's pane, unfocused)" and its branch | tab placement |
    | plugin/claude/hooks/sigil.tsx:337-345, plugin/pi/extensions/sigil/index.ts:649-658 | record `opened.pane` for herdr/tmux/zellij | also for cmux, via `cmuxSurfaceOf` | reuse and close |
  - **Acceptance.**
    - With the fake, the first view runs exactly `cmux new-split right --workspace W --surface S --command 'exec python3 …/sigil frames follow …/control.json'`.
    - A second call while `.alive` is fresh only rewrites the control file.
    - The reply says "Opened a cmux split running sigil view live".
  - **Depends on:** A1.

- [x] **A3 cmux-fake-tests** · tags mux, check, plugin · **P1**
  *from:* cmux-fake-tests
  - **Problem.**
    - No test covers cmux.
    - drive.mjs:43-44 clears `HC_*`, `HERDR_*`, `TMUX` and `ZELLIJ` but no `CMUX_*`, so running the suite inside cmux would misdetect.
  - **Change.**
    - **logic.test.ts:** cases for A1's acceptance, plus `splitArgv`/`tabArgv('cmux',…)` and `cmuxSurfaceOf` for the three reply shapes. Update the :208 expectation for `noMuxText`.
    - **sigil.test.ts:** `describe('multiplex display in cmux')` with `TMUX` still set. It expects no `argv[0]==='tmux'`.
    - **drive.mjs:43:** also clear `CMUX_WORKSPACE_ID`, `CMUX_SURFACE_ID`, `CMUX_SOCKET_PATH`, `CMUX_SOCKET`, `CMUX_CLAUDE_TEAMS_CMUX_BIN` and `TMUX_PANE`. Add steps "cmux display", "cmux opens", "cmux reused" and "cmux stale socket" after the hc block (~:207).
    - **tests/test_pi_extension.py:** a `FAKE_CMUX` shell script that logs argv and answers `ping` and `new-split`, plus a bound `cmux.sock`, as is done for hc at :188-230. Assert at :387-410.
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | plugin/claude/tests/logic.test.ts:208 | "… no Herdr Core (hc), herdr, tmux or zellij session was found; x." | "… no Herdr Core (hc), herdr, cmux, tmux or zellij session was found; x." | follows A6's message |
    | plugin/pi/tests/drive.mjs:43 | clears 'HC_TERMINAL_ID','HC_TERMINAL_SOCKET','HERDR_ENV','HERDR_PANE_ID','TMUX','ZELLIJ' | also the six CMUX_*/TMUX_PANE names | the suite stays deterministic inside cmux |
  - **Acceptance.** The plugin tests and `python3 -m unittest tests.test_pi_extension` pass, with the same results when `CMUX_*` is exported in the outer shell.
  - **Depends on:** A1, A2.

- [x] **A4 where-am-i-cmux-row** · tags skill-text, mux · **P1**
  *from:* cmux-skill-where-am-i-row, fix-cmux-order, herdr-hc-cmux (second half)
  - **Problem.**
    - The table rows are hc :132, herdr :133, tmux :134, zellij :135 and none :136. There is no cmux row.
    - Agents opened duplicate view terminals: daemo-sigil, daemo-sigil-view and sigil-statesmon (2026-12-13T10-27-47 L372/L382, 2026-12-14T08-25-58 L112).
  - **Change.** Add a cmux row between herdr and tmux; the critic corrected the usage scout's "between tmux and zellij". Add a fake-TMUX warning, and a "never a second view" clause.
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | skills/sigil/SKILL.md:71 | "(a pane or widget, or a herdr / tmux / zellij split)" | "(a pane or widget, or a herdr / cmux / tmux / zellij split)" | names cmux |
    | skills/sigil/SKILL.md:95 | "a split in herdr, tmux or zellij" | "a split in herdr, cmux, tmux or zellij" | names cmux |
    | skills/sigil/SKILL.md:133/134 (insert between) | — | `\| CMUX_WORKSPACE_ID and CMUX_SURFACE_ID set, and \`cmux ping\` exits 0 \| cmux (manaflow-ai, macOS; via \`cmux ssh\` on a remote host) \| \`cmux new-split right --surface "$CMUX_SURFACE_ID" --command "exec $FOLLOW"\` (note the surface ref it prints, S) \| the split to the right; read it with \`cmux read-screen --surface S --lines 80\`; focus it (\`cmux focus-panel --panel S\`) only if asked \|` | same order as detectMux |
    | skills/sigil/SKILL.md:139 (bullet after) | — | "- Inside cmux, never decide by `TMUX` alone: `cmux claude-teams` sets a fake `TMUX` and puts a `tmux` shim on PATH, so `which tmux` proves nothing. The cmux row comes first." | the misdetection trap |
    | skills/sigil/SKILL.md:142-144 | "keep one named view per topic or project (`sigil-statesmon`) and reuse it" | "… and reuse it; never open a second view for the same project: retarget its control file" | the duplicate terminals |
  - **Acceptance.**
    - The table rows read hc, herdr, cmux, tmux, zellij, none.
    - `grep -n cmux skills/sigil/SKILL.md` shows the row, the bullet and the two prose mentions.
  - **Depends on:** A1 (the order must match).

- [ ] **A5 nearest-multiplexer-rule** · tags mux, docs, skill-text · **P1** · repo workspace + sigil
  *from:* nearest-ancestor-contradiction
  - **Problem.** The docs and code disagree about a tmux started inside hc:
    - workspace AGENTS.md:59: "If you started tmux inside an hc terminal yourself, tmux is the nearer one: use it."
    - logic.ts:38, with logic.test.ts:22-25: hc wins over any `TMUX`.
  - **Change.** State one rule in all three places.
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | /home/exedev/workspace/AGENTS.md:46-57 | numbered list hc, herdr, tmux, zellij | insert "3. **cmux** (manaflow-ai, macOS; not installed on this VM, reachable only via `cmux ssh`)" and renumber | matches detectMux |
    | /home/exedev/workspace/AGENTS.md:59 | "If you started tmux inside an hc terminal yourself, tmux is the nearer one: use it." | "If you started tmux inside an hc or cmux terminal yourself, tmux is nearer: run the view there by hand. The viewer tool's `display auto` still picks hc/cmux, because inside them TMUX is usually leaked or (cmux claude-teams) faked." | removes the contradiction |
    | skills/sigil/SKILL.md:118-119 | "Check the rows in order; the first that holds is where you are" | "… is where you are. A TMUX you see inside hc or cmux is leaked or faked unless you started that tmux yourself; then use tmux by hand." | gives the nesting rule |
    | plugin/claude/hooks/logic.ts:34-36 | (see A1) | (A1's text) | one wording |
  - **Acceptance.** AGENTS.md, SKILL.md and the detectMux comment state the same order and the same nesting rule.
  - **Depends on:** A1.

- [x] **A6 cmux-in-every-list** · tags docs, plugin, mux · **P2**
  *from:* cmux-user-facing-strings
  - **Problem.** Every "herdr / tmux / zellij" list in replies, flags, manifests and docs leaves cmux out.
  - **Change.** Insert cmux in detection order at each site. Tab lists gain "a cmux tab (new-surface in the session's pane)".
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | plugin/claude/hooks/logic.ts:427 | "no Herdr Core (hc), herdr, tmux or zellij session was found; " | "no Herdr Core (hc), herdr, cmux, tmux or zellij session was found; " | reply text |
    | plugin/pi/extensions/sigil/index.ts:700 | "(an hc terminal, or a herdr / tmux / zellij split, …)" | "(an hc terminal, or a herdr / cmux / tmux / zellij split, …)" | tool description |
    | plugin/pi/extensions/sigil/index.ts:712 | "or tab (a tab of its own: herdr tab, tmux window, zellij tab)" | "… herdr tab, cmux tab, tmux window, zellij tab)" | tool description |
    | plugin/claude/.claude-plugin/plugin.json:8 | "auto: multiplex inside a multiplexer (hc, herdr, tmux, zellij)" | "(hc, herdr, cmux, tmux, zellij)" | manifest |
    | plugin/claude/.claude-plugin/plugin.json:30 | "(herdr tab, tmux window, zellij tab)" | "(herdr tab, cmux tab, tmux window, zellij tab)" | manifest |
    | plugin/claude/README.md:38 | "a herdr tab in the session's workspace, a tmux window, a zellij tab" | "…, a cmux tab in the session's pane, a tmux window, a zellij tab" | readme |
    | plugin/pi/README.md:30 | "a herdr tab, a tmux window, a zellij tab" | "a herdr tab, a cmux tab, a tmux window, a zellij tab" | readme |
    | build.py:448 | "widget above the editor or in a herdr / tmux / zellij split" | "… herdr / cmux / tmux / zellij split" | built manifest |
    | README.md:165, :207, :227 | "herdr / tmux / zellij" lists | add cmux | docs |
    | README.md:173 | "then `HERDR_ENV`, `TMUX` and `ZELLIJ`" | "then `HERDR_ENV`, `CMUX_*`, `TMUX` and `ZELLIJ`" | docs |
    | docs/tools.md:995-997 | "herdr (`HERDR_ENV`), tmux (`TMUX`), zellij (`ZELLIJ`)" | "herdr (`HERDR_ENV`), cmux (`CMUX_WORKSPACE_ID` and `CMUX_SURFACE_ID` with a live `CMUX_SOCKET_PATH`, ahead of a `TMUX` that cmux claude-teams fakes), tmux (`TMUX`), zellij (`ZELLIJ`)" | docs |
    | docs/tools.md:971, :985-988, :1056-1063, :1117-1118 | split/tab lists without cmux | add cmux in order | docs |
    | CHANGELOG.md:5 (Unreleased) | — | "**The viewer finds cmux.** Inside cmux (both `CMUX_*` ids and a live socket) `multiplex` opens `cmux new-split right`; it is checked before `TMUX`, which `cmux claude-teams` fakes." | release note |
  - **Acceptance.** `grep -rn 'herdr, tmux or zellij\|herdr / tmux / zellij\|tmux window, zellij tab' --include=*.md --include=*.ts --include=*.tsx --include=*.json --include=*.py .`, with site/ excluded, finds no line without cmux.
  - **Depends on:** A1, A2.

- [x] **A7 which-cmux** · tags mux, docs · **P2**
  *from:* cmux-which-one
  - **Problem.** "cmux" names several tools:
    - manaflow-ai's macOS app, which is the one supported here;
    - manaflow-ai's Rust "cmux TUI", which has a different CLI;
    - coder/cmux, now Xum, which is not a multiplexer.
  - **Change.** Say which cmux is meant and how it shows up on a Linux host.
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | docs/tools.md:998 (after) | — | "cmux here means manaflow-ai/cmux (the Ghostty-based macOS terminal). Its Rust 'cmux TUI' has a different CLI and is not detected. coder/cmux (now Xum) is not a multiplexer. On a Linux host, cmux shows up only through `cmux ssh`, whose relay runs cmux commands on the user's Mac." | readers know which one is meant |
  - **Acceptance.** `grep -n 'cmux TUI' docs/tools.md` finds the note.
  - **Depends on:** none.

- [x] **A8 cmux-reload-reuse** · tags mux, plugin · **P2**
  *from:* cmux-reload-reuse-gap
  - **Problem.** After a plugin reload, hc finds its view by name (`hc get NAME`, sigil.tsx:351-363). tmux, zellij, herdr and cmux depend on held state (sigil.tsx:321-322), so a reload opens a second split. cmux surfaces have no stable name we can query; whether titles are listed is UNVERIFIED.
  - **Change.** Phase 1: accept the duplicate, as tmux does, and document it. Phase 2, only once verified: `rename-tab` plus a `list-pane-surfaces` lookup.
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | docs/tools.md:989-990 | "An open view is reused only while the multiplexer and the placement are the same" | "… are the same. After a reload only Herdr Core finds its view again (by name); herdr, cmux, tmux and zellij open a new one." | records the decision |
  - **Acceptance.** The docs state the behaviour and a test pins it.
  - **Depends on:** A2.

- [x] **A9 viewer-asked** · tags viewer-ux, plugin, mux · **P1**
  *from:* viewer-waiting-gate, corrected by fix-waiting-gate-cause
  - **Problem.**
    - The 144-column "unasked" gate exists in both hosts: pi index.ts:578-581; Claude sigil.tsx:245-267, with "The sigil pane is waiting: a pane the person did not ask for opens from ${UNASKED_COLUMNS} columns".
    - Only the person's `/sigil-pane` counts as asked. The user asked at 2026-12-09T00-30-04 L5 and the view still waited (L10).
    - With a multiplexer detected, auto already opens a split (index.ts:695). The critic dropped that half of the usage scout's proposal, so the gap is outside a multiplexer.
  - **Change.** Add a tool parameter `asked` (boolean, "true when the user asked to see the design this turn") and pass it as `isAsked` in both hosts. When an asked widget opens narrow, it starts in wrap with `--boxes auto`, centred (B3).
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | plugin/pi/extensions/sigil/index.ts:688-695 | tool schema without `asked`; `isAsked` only from `/sigil-pane` | add `asked` and pass it through | the user's request counts as asked |
    | plugin/claude/hooks/sigil.tsx:245-267 | `isAsked` only from the person's command | the same | both hosts |
    | skills/sigil/SKILL.md:97-99 | "If the reply says the viewer is waiting (the terminal is narrower than 144 columns), tell the user they can open it with `/sigil-pane` in Claude Code or pi." | "When the user asked to see the design, pass `asked: true`: it opens at any width. Otherwise, if the reply says the viewer is waiting, tell the user `/sigil-pane` opens it." | the agent can open it |
  - **Acceptance.**
    - Outside a multiplexer, `asked: true` at 75 columns opens the widget or pane in both hosts, and the reply does not say "waiting".
    - After G1, `sigil_view` inside hc opens an hc terminal.
  - **Depends on:** G1 (reinstall) removes most failures first.

### B. layout (responsive, centred default)

The policy for every view and host:
- **Chrome budget:** the drawing gets at least `max(rows−3, ⌈2/3·rows⌉)` rows.
- **`auto`:** natural if it fits; else wrap when the wrapped drawing fits across and is at most 1.5× the natural height; else pan.
- **Position:** centred across and anchored at the top; pan opens on the entry.
- **Re-homing:** resize and `o`/`f` re-home unless the user has panned.
- **Keys:** `z` centres across; `g` returns home.

- [x] **B1 footer-chrome-budget** · tags layout, viewer-ux · **P0**
  *from:* footer-chrome-eats-pane, fix-lint-panel-line
  - **Problem.**
    - `_footer_rows` (app.py:2434-2503) always stacks the legend rule, the view legend (3–4 rows in the tree), `keys_legend` (app.py:460, 3–5 rows) and up to `LINT_ROWS=8` rows of lint (app.py:1816).
    - Measured drawing height (vh): widget tree 60×20 vh=2; 80×24 vh=10, with the footer taking 15 of 24 rows; flow 80×24 vh=12.
    - vh feeds `pick_layout` (app.py:2620-2621), so a cramped footer biases auto towards pan.
  - **Change.**
    - Default footer: one legend-rule row and one hint row, `? keys · l lint: OK|2E 3W`.
    - `?` (unbound today) toggles the full legend and keys.
    - Lint collapses to a count until `l`.
    - Chrome is capped at `max(3, rows//3)`.
    - Layout is decided on the budgeted vh.
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | sigil/present/app.py:121 (critic: not :128) | "`l  lint panel   r  reload`" | "`l  lint panel (collapsed to a count by default)   ?  keys and legend   r  reload`" | the new default and key |
    | sigil/present/app.py:127-141 (Keys block) | no `?` | add "`?  keys and legend`" | help |
    | docs/tools.md:760-779 (key table), :770 | no `?` row; `l` lint panel | add `?` row; "`l` lint panel (a one-line count by default)" | docs |
    | skills/sigil/SKILL.md:64 | key list without `?` | add "`?` keys and legend" | skill |
  - **Acceptance.**
    - At 80×24 every view has vh ≥ 18; at 60×20 vh ≥ 14; at 144×40 vh ≥ 34.
    - A test in tests/test_view_app_pan.py asserts `vh >= rows - 3 - (1 if lint errors)`.
  - **Depends on:** none. B2 uses its vh.

- [x] **B2 auto-pick-by-overflow** · tags layout, viewer-ux, docs · **P0**
  *from:* auto-pick-ignores-wrap-cost
  - **Problem.** `pick_layout` (app.py:369-377) compares aspect ratios and never composes the wrapped drawing.
    - pipeline flow at 144×40 is 164×222 natural and 144×223 wrapped, but auto picks pan.
    - Graph cases, all picked as pan: pipeline 220×447 vs 140×466; daemo 171×373 vs 99×425 at 100×30.
    - `frames.placing` (frames.py:301-311) also composes without `rows=`, so the host and the live view can choose differently.
    - The docs promise "whichever overflows less".
  - **Change.**
    - New signature: `pick_layout(natural=(w,h), wrapped=(w,h), cols, rows)`.
      - Natural fits across → wrap.
      - Wrapped fits across and its height ≤ `max(natural_h·1.5, rows)` → wrap.
      - Otherwise pan.
    - `placing_for` (app.py:2159-2168) and `frames.placing` both use it. `frames.placing` passes `rows=`.
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | sigil/present/app.py:69-72 | "auto (the default) picks whichever overflows less" | "auto (the default) fits the pane: the natural drawing when it fits, else the drawing rearranged to the width when that fits across and grows at most half again as tall, else pan." | says what the code does |
    | docs/tools.md:627-630 | "auto, the default, picks whichever overflows less: wrap when … pan when it is already much taller than the window and only a little too wide" | same sentence as app.py | docs |
    | docs/tools.md:1051-1052 | "auto picks whichever overflows less (the viewer's pick_layout …)" | "auto fits the pane as the live view does (natural, else wrapped if it fits across without growing much taller, else pan)" | host docs |
    | sigil/cli.py:388-390 | "auto (default: whichever overflows less; --once: wrap)" | "auto (default: fit the width when the rearranged drawing fits across without growing much taller, else pan; --once: wrap)" | `--help` |
    | sigil/present/frames.py:20-23 | "auto picks as the live view does for a --width × --height pane" | unchanged; it becomes true | — |
  - **Acceptance.**
    - Every measured case where wrap fits and the wrapped height ≤ 1.5× natural gives auto=wrap.
    - `frames draw --width 200 --height 60` on the pipeline graph gives layout=wrap.
    - tests/test_view_app_pan.py:121-125 is rewritten for the new signature.
  - **Depends on:** B1, for vh.

- [x] **B3 centre-across-top-anchor** · tags layout, viewer-ux, docs · **P0**
  *from:* centre-horizontally-top-anchor, docs-wrap-top-left-promise
  - **Problem.**
    - `home_origin` returns 0 (app.py:1835-1839), and cure's clamped viewport pins x at 0 while the drawing fits. All 80 measured frames had lead=0.
    - Blank right margins: slices tree at 200×60 leaves 153 columns free; daemo flow leaves 94.
    - tests/test_view_app_pan.py:43-45 pins this behaviour.
  - **Change.**
    - In `ViewState.frame` (app.py:2612-2634), lead = `max((cols−W)//2, 0)` on x, in both wrap and pan. Draw through `viewport(body, sx−lead, …)`; `viewport()` at app.py:2666 already supports a negative origin.
    - y stays anchored at the top.
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | sigil/present/app.py:1835-1839 | "a drawing that fits keeps the window's far side free rather than a blank lead-in" | "Where a drawing opens: horizontally centred when narrower than the window, else at its start; always at its top row." | new policy |
    | sigil/present/app.py:153-156 | "Wrapped … it shows the drawing rearranged to the pane's width … from the top-left, and scrolled down when it is taller" | "Wrapped, it shows the drawing rearranged to the pane's width, centred across and from its top row, scrolled down when taller; panned, it opens on the design's entry and pans freely …" | help |
    | sigil/present/app.py:2614-2616 | frame() docstring "from the top-left" | "centred across, from the top" | docstring |
    | docs/tools.md:624 | — | add "A drawing narrower than the window is centred across it, top-aligned." | docs |
    | skills/sigil/SKILL.md:64 | "o layout (auto / wrap: fit the width, grow down / pan: natural, pan across …)" | append "; by default the view fits the pane and centres the drawing, so the user needs no keys to see it" | agents can rely on it |
  - **Acceptance.**
    - Every measured frame whose drawing W < cols has `|lead − (cols−W)//2| ≤ 1`, and its first row is drawing row 0.
    - `grep -n 'top-left' sigil/present/app.py` finds no layout promise.
  - **Depends on:** none. B5, B6 and B8 build on it.

- [x] **B4 resize-rehome** · tags layout, mux, viewer-ux · **P0** (raised by the critic)
  *from:* resize-rehome, hc-headless-first-attach
  - **Problem.**
    - `frame()` (app.py:2628) reuses `sx`/`sy` and clamps them. Measured: a pan → wrap → pan resize loses x (12 → 0 → 0) and keeps y=10 as a raw row in a rearranged drawing.
    - Every agent-launched hc view is first drawn headless at 200×120 (`hc --skill`:144-147; `hc get sigil-statesmon/sigil-ledger` both report cols 200, rows 120; `hcRunArgv` logic.ts:373-375 passes no size), then resized on attach.
    - `o` keeps the origin (app.py:2324-2328, comment "keeps the origin").
    - **Critic's correction:** a view switch (app.py:2248) and `set_focus` (app.py:2009) already re-home.
  - **Change.**
    - Track `self._panned`: set it on pan keys, mouse and wheel (`key()` app.py:2309-2322, `mouse()`); clear it on home.
    - In `frame()`, when (cols, vh) or placing changed and the user has not panned, re-home. When the user has panned, keep the anchor as a fraction (sy/H).
    - `o`/`f` re-home unless the user has panned.
    - Optional: pass the caller's size once `hc run` gains `--size`.
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | sigil/present/app.py:150-160 | "handles the signals (resize …)" and nothing about origin | add "A resize re-fits and re-centres the drawing unless you have panned it." | sets the expectation |
    | sigil/present/app.py:2324 | comment "keeps the origin" | "re-homes unless you have panned" | `o`/`f` behaviour |
  - **Acceptance.**
    - A test runs `frame(200,120)` then `frame(90,30)` with no pan and gets origin == home at 90×30. With a pan in between, the relative position is kept.
    - In hc, attaching from a 100-column client shows the drawing centred and fitted with no keypress.
  - **Depends on:** B3.

- [x] **B5 z-centres-across** · tags layout, viewer-ux, docs · **P1**
  *from:* z-centre-noop-in-wrap
  - **Problem.**
    - `placed()` (app.py:1855-1862) clamps `centre_origin`, so `z` is a no-op in wrap (origin (0,0) before and after).
    - In pan, `z` moves sy to the middle of a tall drawing (tests/test_view_app_pan.py:192-198).
  - **Change.** `z` centres across and keeps the row. `g` goes home: centred across, first row, at the entry.
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | sigil/present/app.py:134 | "`z  re-centre`" | "`z  centre across`" | says what it does |
    | docs/tools.md:776 | "`z g` \| centre · home" | "`z g` \| centre across · home (the entry, top)" | docs |
    | skills/sigil/SKILL.md:64 | "z centre, g home" | "z centre across, g home (back to the start)" | skill |
  - **Acceptance.** In pan with W > cols, `z` changes sx and keeps sy; `test_home_and_centre` is updated.
  - **Depends on:** B3.

- [x] **B6 pan-home-at-entry** · tags layout, viewer-ux · **P1**
  *from:* pan-home-at-entry
  - **Problem.**
    - Sections are centred within the widest one (graph.py:2441-2453, flow.py:2009), so pan column 0 is blank.
    - In the pipeline graph at 144×40, (GameMaster) sits at column 109 and the loop frame is cut off.
  - **Change.** Add a `home_x(body, cols, vh)` helper. In pan, home is x centred on the first rows' content span, at y=0. The same helper feeds the host's `home_x` (B8).
  - **Lines to change.** None; no help text changes beyond B3's.
  - **Acceptance.**
    - The pipeline graph and flow in pan at 80×24, 100×30 and 144×40 show `(GameMaster)` whole in the first frame.
    - The daemo graph shows `(Provisioner)` in the same way.
  - **Depends on:** B3.

- [x] **B7 tree-auto-wires-ladder** · tags layout, viewer-ux, docs · **P1**
  *from:* tree-auto-wires-stops-at-bundle
  - **Problem.**
    - `choose()` (tree.py:355-385) tries only bundle and then fold.
    - Trees that stay too wide: widget 106 columns wide at 80; pipeline 172; daemo 127 at 100.
    - So auto falls back to 2-D pan.
  - **Change.** The ladder becomes all → bundle → fold → quiet → off, stopping at the first that fits.
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | sigil/present/app.py:60-62, sigil/cli.py:353-354 | "auto (the default): bundle when the gutter passes 10 columns or the drawing does not fit, else all" | "auto (the default): all, else the first of bundle, folded plugs, quiet, off that fits the width" | new ladder |
    | docs/tools.md:615-616 | same as above | same | docs |
    | README.md:123 | "a dense tree bundles its lanes into trunks (--wires), each by itself when it would not fit" | "a dense tree bundles, then quiets its lanes, as far as it takes to fit (--wires)" | docs |
  - **Acceptance.** The widget tree at 80 and 100 columns and the daemo tree at 100 wrap within the pane, and the status bar shows `wires auto→quiet` or `auto→off`.
  - **Depends on:** none.

- [x] **B8 host-pane-centre** · tags layout, plugin, viewer-ux · **P1**
  *from:* host-pane-centre-and-start
  - **Problem.**
    - In the Claude Code mod pane, sigil.tsx:555 puts the drawing in a column Box with no alignment, so it sits at the left.
    - `panX` starts at 0 (sigil.tsx:253, :466), and `panTo` clamps to [0, w] (logic.ts:325-327).
    - The pi widget behaves the same.
  - **Change.**
    - When not panned, the host centres the drawing, either with `alignItems="center"` or by left-padding.
    - The initial `panX` is the `home_x` that `frames draw` now returns in its JSON (Python half, WP2).
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | docs/tools.md:947-949 | — | add "A drawing narrower than the pane is centred; panned, it opens on the design's entry." | docs |
  - **Acceptance.**
    - A 40-wide drawing in a 100-wide pane renders with 30 leading cells.
    - The `frames draw` JSON has `home_x`.
    - `frames draw` and `ViewState` pick the same layout.
  - **Depends on:** B2, B3, B6.

- [x] **B9 graph-compose-docstring** · tags docs, layout · **P2**
  *from:* graph-compose-doc-duplicate-step
  - **Problem.** The compose docstring lists step (b) twice; the code runs a, a2, b, c (graph.py:2283-2300).
  - **Change.** Rewrite the docstring to list each step once, in the code's order.
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | sigil/present/views/graph.py:2145-2156 | "(a) … (b) every section laid out again to fit … (a2) … (b) … (c)" | "(a) chips lettered; (a2) boxes auto: one-row boxes; (b) every section laid out again to fit (layout's wrap), with compact boxes under auto; (c) a row still too wide leaves a hint" | matches `_compose` |
  - **Acceptance.** Each step is listed once.
  - **Depends on:** none.

### C. refine-loop and craft-gates

- [x] **C1 one-live-design** · tags refine-loop, craft-gates, skill-text, doc-growth · **P0**
  *from:* refine-in-place-rule, craft-work-in-place, unverified-outside-facts, refine-no-fork, test-driven-wording, merged-one-live-design
  - **Problem.** No line in SKILL.md, language.md, examples.md or docs/tools.md says one file, refined in place, with no prototypes; a grep for prototype, extract or separate file finds nothing. Several lines point the other way (see "What the evidence says" §1). Agent quotes:
    - 2026-12-09T00-30-04 L343: "Each campaign should end with a runnable slice, a failure test that proves its guarantee, and a Sigil model that matches what actually shipped".
    - 2026-12-09T11-18-17 L173: "Give it a small, separate Sigil sketch and an offline acceptance test".
    - 2026-12-10T04-37-00: "I'll put the proposed controls in a separate Sigil sketch".
  - **Change.** One block after SKILL.md:247 replaces the three overlapping insertions the scouts proposed. Each line it touches gets one replacement.
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | skills/sigil/SKILL.md:247 (insert after) | — | "**One live design.** The design is one file, refined in place until it is exported. Every change, experiments included, is made in that file and judged by lint, `--sim all`, `check` and the user's answers. Do not fork it into per-part, per-milestone or 'focused' spec files, keep a parallel draft, or extract a part to promote early. Do not write code, prototypes or toy implementations to validate a craft or sketch. A guarantee the simulator cannot show (durability across a crash, exactly-once delivery, a provider's limit) is declared on the part that owns it (`@inv`, `@timeout`, a `!>` route) and marked `# unverified: <fact> — probe: <how>`. That mark never blocks promotion; it becomes a conformance test for whoever builds the export. Run a probe only when its answer would change the wiring, and keep it bounded (a docs lookup or one call, in the scratch directory); then write `# verified: … (how)` or change the design. Superseded material is deleted; git keeps it." | the missing counter-rule; records outside facts without blocking (works today: the `@inv` clears SGC004 and lint stays clean, tested by the rules scout) |
    | skills/sigil/SKILL.md:244 | "expand one component per turn" | "expand one component per turn, in the same file" | closes the per-component-file reading |
    | skills/sigil/SKILL.md:254 | "test-drive it before replying" | "test-drive it with sigil's tools before replying (no code)" | "test" read as code tests |
    | skills/sigil/SKILL.md:266 | "are the design's acceptance tests" | "are the design's acceptance rows (scenarios in `--sim all`, not code tests)" | same |
    | skills/sigil/SKILL.md:270-271 | "Once a feature is in and test-driven, take the design through **refine**" | "Once a feature is in and simulated (steps 1–5 above), take the design through **refine**" | same |
    | skills/sigil/SKILL.md:286-287 | "what it costs (measured, if you tried it on a copy)" | "what it costs (measured on this file: make the change, take the readings — `--focus SLICE --sim all`, `--structure` — and `git restore` it if the user declines)" | removes the fork invitation |
    | skills/sigil/SKILL.md:320 | "can each unit be used and tested alone?" | "could each unit be built and tested alone once exported? (read from its calls; not a reason to build it now)" | same |
    | skills/sigil/SKILL.md:357-359 | delegated run, no word on files | append "Never create a new design file or prototype in a delegated run." | sub-agents forked too |
    | skills/sigil/SKILL.md:587-588 | "Multi-file systems: declare shared stores and shapes once; until an include exists, mark the copies `# shared: other.sigil` and diff them in CI." | "One system, one design file. A second file only for a separately shipped system the user names; mark the shared stores and shapes there `# shared: other.sigil` (`lint --deep` compares them, see D7). Never split one system to keep it small: use units and slices." | a pitfall the agent read as permission |
    | language.md:1102 (append) | — | "An outside fact the design relies on but nobody has checked is declared as the design's claim and marked `# unverified: …`; it does not block promotion." | the reference doc agrees |
  - **Acceptance.**
    - `grep -c 'One live design' skills/sigil/SKILL.md` is 1.
    - `on a copy`, `test-driven`, `tested alone` and `Multi-file systems` are gone.
    - **Replay test.** Give a fresh agent the 2026-12-09T00-30-04 L169 prompt ("whats next in the steps?") on statesmon.sigil@9d27919. It proposes an edit to statesmon.sigil, not a new `.sigil` file or a prototype.
  - **Depends on:** none. D7 later changes the parenthesis at :587-588.

- [x] **C2 promotion-ladder** · tags refine-loop, craft-gates, skill-text, docs · **P0**
  *from:* promotion-ladder, refine-stop-then-promote
  - **Problem.**
    - The only promotion criteria are "once holes are resolved" (SKILL.md:246) and "when authoring concludes" (language.md:1102).
    - SKILL.md:271-272 asks only that errors be resolved, but the export gate also blocks on warnings (docs/tools.md:225-229).
    - Refine's Stop step (:295) never hands off to promotion.
    - The agent invented gates: "Bind only what passes. Promote the verified slice of unit-wake.sigil" (2026-12-09T11-18-17).
  - **Change.** Add a Promotion block, make the criteria the export gate, and make Stop hand off to it.
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | skills/sigil/SKILL.md:246 | "propose promotion to `#!sketch` / `#!spec` once holes are resolved." | "propose promotion as soon as the criteria under **Promotion** hold." | one source |
    | skills/sigil/SKILL.md:271-272 | "run `… check FILE --mode spec` and resolve every error" | "run `… check FILE --mode spec --export` and resolve every error and warning (declare or acknowledge them; see **check**)" | matches the gate |
    | skills/sigil/SKILL.md:273 (insert after) | — | "**Promotion: when to move up the ladder.** Promotion applies to the whole document, in place, judged only by sigil's tools and the user's word; never extract a part to promote it alone. craft → sketch: every top-level part placed and its kind confirmed; lint clean; `--sim all` has no `cut` row; each open unknown is a hole or an `# unverified:` line; the user agrees the shape is right. sketch → spec: no holes; `sigil check FILE --mode spec --export` leaves no error or warning that is not declared or acknowledged (`export FILE --out DIR --dry-run` lists them all, see C6); every `--sim all` row matches the expected outcomes; the user says the design is final. Nothing else gates promotion: no code, tests, prototype or separate sketch of a part, no larger `--budget`. If you think something more is needed, ask the user rather than adding a gate." | defined exit criteria |
    | skills/sigil/SKILL.md:295 | "5. **Stop** when a full round finds nothing the user wants to change." | "… Then check the **Promotion** criteria and propose the next mode; do not start another round, a prototype or a split to look for more." | ends the loop |
    | language.md:1102 | "`#!craft` documents should normally be promoted to `#!spec` or `#!sketch` when authoring concludes" | "A document moves craft → sketch → spec in place, as one file. It becomes a sketch when its shape is agreed and lint is clean, and a spec when it has no holes, passes `sigil check --mode spec --export`, and its author calls it final (the export gate). Craft is a process mode, not a resting state." | reference agrees |
  - **Acceptance.**
    - `grep -n 'Promotion: when to move up the ladder'` finds the block with both lists and "Nothing else gates promotion".
    - No remaining text says only "resolve every error".
  - **Depends on:** C1. Its preview command needs C6, and the text can name `--dry-run` once C6 lands.

- [x] **C3 spec-means-decided** · tags craft-gates, skill-text, docs · **P0**
  *from:* spec-means-decided-not-verified, refine-in-place-rule (item 6)
  - **Problem.** "binding" reads as "verified":
    - language.md:1096: "binding — every element is a constraint".
    - SKILL.md:31: "`#!spec` (binding, no holes)".
    - The agent's reading: "The broader statesmon.sigil stays in #!sketch so legacy and draft paths don't inherit guarantees they haven't met" (2026-12-09T00-30-04).
  - **Change.** Say that a spec is final and binds the builder, and that runtime testing comes after export.
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | language.md:1096 | "#!spec       # binding — every element is a constraint, holes are errors" | "#!spec       # final — binds whoever builds it; complete and decided, holes are errors; not a claim that the system exists or was tested" | meaning |
    | skills/sigil/SKILL.md:31 | "`#!spec` (binding, no holes)" | "`#!spec` (final: binds the builder, no holes; says what to build, not that it works)" | meaning |
    | skills/sigil/SKILL.md:445-447 | after "It is your test harness: run it to find out what the design does, not only to show the user." | add "Its runs and `sigil check` are the validation a design needs before promotion and export: they show it is complete and consistent. Whether code meets it is tested after export, against the export, by whoever builds it (the manifest's components are the acceptance targets); that testing never gates promotion." | where runtime evidence belongs |
    | skills/sigil/SKILL.md:556-558 | "Building against the export happens outside sigil" | "… outside sigil; that is where runtime evidence such as crash tests and conformance matrices belongs, written against the exported components. Implementation starts from an export: if code shows the design wrong, change the design first, then re-export." | the order |
  - **Acceptance.** language.md Modes and SKILL.md:31 both say a spec is not a claim that the system was built or tested.
  - **Depends on:** none.

- [x] **C4 budget-hint-not-a-gate** · tags check, craft-gates, skill-text · **P0**
  *from:* sgc090-budget-not-a-gate, fix-budget-conflict, check-budget-guessing (wording part)
  - **Problem.**
    - 138 of 287 checks used a hand-picked `--budget`, with 24 values from 300 to 190,000. 8 checks timed out and 41 sweeps went to background terminals.
    - SGC090 asks "Is what it ran enough evidence?" (trace.py:1254-1255; check.py:866-867). The rule is a `"hint"` (check.py:864) and never blocks; info passes the gate (docs/tools.md:225-227).
    - pi-sidequest/AGENTS.md:53-55 and :74 have turned `--budget 1800` into a required step.
  - **Change.** Reword the messages and SKILL text so that the budget hint plainly does not block.
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | sigil/analyse/rules/trace.py:1254-1255 | "The exploration budget left … unrun. Is what it ran enough evidence?" | "The exploration budget left {short_unrun(ex)} unrun. This does not block the export gate. Raise --budget only to look for a specific race." | stops the escalation |
    | sigil/analyse/check.py:866-867 | "The simulator did not explore all of this. Is what it ran enough evidence?" | "The simulator did not explore all of this. A cut run blocks a spec; an unrun budget does not." | same |
    | skills/sigil/SKILL.md:291-292 | "Once per round: `check FILE --mode spec`, which runs every overlap run and takes much longer." | "… takes much longer, at the default budget. If it takes more than a minute, run it in a named background terminal (see **Where am I?**) and keep working. An SGC090 budget hint (info) does not block; raise `--budget` only to chase one race the user asks about, never as a promotion gate. A cut run (warn in spec) does block: raise the limit on the `#%` line." | the gate |
    | skills/sigil/SKILL.md:57 | check row without `--budget` | add "`[--budget N]` (an unrun budget is info, never a gate)" | agents grep `--help` for it 17 times |
  - **Acceptance.**
    - `grep -rn 'enough evidence' sigil/` is empty.
    - The tests that assert SGC090 text are updated.
  - **Depends on:** none. The pi-sidequest lines are in G5.

- [x] **C5 tool-bug-and-acks** · tags check, skill-text, refine-loop · **P1**
  *from:* tool-bug-path, tool-bug-timebox, acks-silence-tool, merged-tool-bug-acks
  - **Problem.**
    - SKILL.md:426-427 says "report it, do not `# accepts:` it" and gives no way to carry on.
    - About 20 turns went into bisecting, then the installed flow.py was patched and a deadline-stripped copy exported (pi-sidequest 2026-12-12T04-15-51 L120-136; 2026-12-12T09-12-42 L397-643).
    - pipeline.sigil:115 acknowledges a finding as an "attribution artifact of the viewer", and that acknowledgement is still active.
    - 10 document-wide acknowledgements, which absorb 128 findings, were written without asking the user (2026-12-12T04-15-51 L138-140).
  - **Change.** One rule, replacing the scouts' three conflicting versions; the separate Pitfalls bullet is dropped.
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | skills/sigil/SKILL.md:426-427 | "a finding caused by the tool misreading the document is a sigil bug — report it, do not `# accepts:` it." | "A finding caused by the tool misreading the document is a sigil bug. Cut a repro of 10 lines or fewer in the scratch directory, tell the user the rule, line and repro, and keep refining. Do not reshape or fork the design, patch the installed tool, or export a stripped copy. If the bug blocks the export gate, ask the user; only with their consent acknowledge it with `sigil bug:` and the repro in the reason (`ack-unused` flags it once the fix lands). A document-wide acknowledgement needs the user's own answer to that rule's question, and its reason must be about the design, not the implementation ('the code does it in one commit' means declare `@inv atomic(…)`). After upgrading sigil, re-run check and delete any acknowledgement whose reason blames the tool." | a path to continue; stops silent acks |
    | language.md:1268 (after the acknowledge bullet) | — | "A finding the tool gets wrong is a sigil bug: acknowledge it only with the author's consent and a `sigil bug:` reason." | reference agrees |
  - **Acceptance.**
    - SKILL.md has one tool-bug rule, containing `sigil bug:` and "only with their consent".
    - "report it, do not" is gone.
  - **Depends on:** none.

- [x] **C6 readiness-preview** · tags export, check, craft-gates · **P1**
  *from:* readiness-preview-without-copy
  - **Problem.**
    - `export --dry-run` on a sketch prints only the mode line (exporter.py:167-168).
    - `check --mode spec --export` omits SGL010 holes, because they fire only under `#!spec` (lint/lines.py:72-81). The critic re-ran this.
    - So the only way to see what blocks a spec is a `#!spec` copy, which is what refine-1.md:547 made.
  - **Change.** On a non-spec document, `exporter.ready()` lists the mode line first, then lint run as if the document were `#!spec`, then `check --mode spec --export`. `--dry-run` becomes the promotion preview and still writes nothing.
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | sigil/publish/exporter.py:167-168 | returns only "mode: the document is `#!{mode}`; only a `#!spec` document exports" | that line first, then every other blocker | no copy needed |
    | docs/tools.md:225-229 | (the gate) | add "On a sketch or craft document it lists the mode line and everything else that would block, so `--dry-run` previews promotion." | docs |
    | skills/sigil/SKILL.md:72 | export row | add "`--dry-run` on a sketch previews what blocks promotion" | skill |
  - **Acceptance.** On the scratch sketch, the dry run prints the mode line, SGL010, SGC201 and SGC111, exits 2 and writes nothing. A test covers this.
  - **Depends on:** none. C2's text points at it.

- [x] **C7 presentation-needs-no-gate** · tags craft-gates, refine-loop · **P1**
  *from:* presentation-through-spec-gate
  - **Problem.** widget.sigil has 17 commits of colours, badges and padding, and each ran the full gate. One session ran 5 gates (2026-12-15T01-19-06 L239–L469). SKILL.md:213-215 already says rendering policy belongs in a linked doc.
  - **Change.** Say that a change with no new wiring needs no spec check.
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | skills/sigil/SKILL.md:288-294 (refine step 4) | — | add "A change that adds or removes no part, flow, state, route or payload field needs no spec check." | proportionate gate |
  - **Acceptance.** The text is present.
  - **Depends on:** none. The pi-sidequest side is in G5.

- [x] **C8 budget-keys** · tags check, export · **P2** (lowered from P0 by the critic)
  *from:* check-budget-guessing (tool part)
  - **Problem.**
    - `#% budget=5000` → `SGL096: limit 'budget': unknown`.
    - `export` takes `--limit NAME=N` but not `--budget`. The critic's qualifier is that `--limit` exists.
    - SGC090 names no N, and its "left unrun" count grows with the budget: 14,255 at the default, 25,817 at 20,000.
  - **Change.**
    - (a) Accept `budget=N` on the `#%` line.
    - (b) `export` reads it.
    - (c) SGC090 names an N that covers what it counted, or says the sweep is unbounded and suggests `--overlaps listed`; the reported total does not grow with the budget.
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | sigil/analyse/rules/trace.py:1236-1242 | "run with a larger budget (--budget N)" | "run with `--budget N` where N = {covering}, or set `#% budget=N`" | a concrete number |
    | language.md:1136-1150 | limit keys without budget | add `budget` | the document's own value |
  - **Acceptance.**
    - `#% budget=2000` lints clean.
    - `check --json` shows `limit_sources` budget=document.
  - **Depends on:** C4.

- [x] **C9 craft-example-promotion-turn** · tags docs, craft-gates · **P2**
  *from:* craft-example-promotion-turn
  - **Problem.** The worked craft example stops before any promotion turn.
  - **Change.** Add a final turn that runs the promotion checks and changes the mode line in place.
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | examples.md:401 | "**... (session continues until user promotes to `#!sketch` or `#!spec`)**" | a final turn: the agent runs lint, `--sim all` and `export FILE --out DIR --dry-run`, reports "no holes, no cut rows, 0 errors/warnings; one `# unverified:` note on [SMS] rate limit", proposes "promote to `#!spec`?", the user agrees, and the mode line changes in place | shows the ladder |
  - **Acceptance.** Example I ends with that promotion turn.
  - **Depends on:** C2, C6.

### D. doc-growth and notation

- [x] **D1 growing-one-document** · tags doc-growth, skill-text, refine-loop · **P0**
  *from:* growth-recipe-skill, focus-edit-in-place, slices-json-line-range (skill part)
  - **Problem.**
    - SKILL.md:167-175 says only: run `--structure`/`--slices` and discuss one slice at a time.
    - daemo.sigil has 18 sections but only 4 units, and its top unit has 185 members.
    - The rule that a section owning parts is a unit sits in compress step 5 (SKILL.md:192-197), not in the growth guidance.
  - **Change.** Replace the Large documents paragraph with a recipe for growing one document.
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | skills/sigil/SKILL.md:167-175 | "**Large documents.** Past ~300 lines or ~60 nodes: run `view --structure` and `view --slices`. Discuss one slice at a time…" | "**Growing one document.** A design stays one document per exportable system; grow it in place. (1) Top level: actors, the units, and one `--- Contract ---` section of shared stores and shapes; `--structure` should show the top under ~10 components. (2) Each owner is a unit: a `--- section ---` that owns parts becomes `[Section] := { … }` (a section is only a label; slices see it, tree/`--structure`/check do not). (3) Work on one slice: `view --slices`, then `--focus NAME` with `--sim`/`--checks`; say which slice is open. Edit a slice in the file itself: read only its lines (`--slices --json` gives `line`..`end`), change them, then run whole-document lint, `--sim` and check. `--focus` narrows what you look at, not what you change. Never copy a slice into its own file. (4) Prose budget: see below. (5) Past ~300 lines or ~60 nodes, run `--structure` and `--slices` every round and fold sections into units before adding features." + the existing sentences about stubs and the tree | the recipe the user asked for |
  - **Acceptance.**
    - SKILL.md has "Growing one document", naming the top-level budget, units per owner, the contract section, focus slices and "Never copy a slice into its own file".
  - **Depends on:** C1. D5 provides `end`.

- [x] **D2 reply-shows-changes** · tags doc-growth, skill-text · **P1**
  *from:* reemit-whole-doc-scales-badly
  - **Problem.**
    - SKILL.md:245: "re-emit the whole document after every substantive change".
    - examples.md:404: "Every turn re-emits the full current document".
    - daemo.sigil is 1103 lines.
  - **Change.** Show the whole document in replies only while it is short; after that, show what changed.
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | skills/sigil/SKILL.md:245 | "re-emit the whole document after every substantive change" | "rewrite the file after every substantive change. In the reply, show the whole document only while it is short (under ~60 lines); after that, show the changed lines or the slice you changed (the live view shows the rest)" | scales |
    | examples.md:404 | "Every turn re-emits the full current document. The user never has to scroll back." | "Every turn rewrites the design file; while it is short the reply re-emits it in full, after that only what changed." | same |
  - **Acceptance.** No line requires re-emitting the full document regardless of size.
  - **Depends on:** none.

- [x] **D3 prose-budget (SGL196)** · tags doc-growth, lint, skill-text · **P1**
  *from:* prose-pileup, prose-budget-unenforced, prose-budget-lint, fix-lint-code-numbers
  - **Problem.**
    - daemo.sigil: 699 of 1103 lines are comments; 26 comment runs are ≥10 lines (78 at :95, 64 at :913, 63 at :740, 47 at :36, 43 at :804); 0-node sections at :254 and :501; campaign IDs at :220, 628, 708, 804-805.
    - widget.sigil: 62% comments.
    - `sigil lint` reports OK. SGL195 is the highest code in use.
  - **Change.** Add a lint info rule, SGL196 `prose-heavy`, in `#!spec` and `#!craft`. It fires:
    - once per document when comment-only lines exceed 1/3 of the non-blank lines;
    - once per comment run over 12 lines;
    - once per section that draws 0 nodes.

    Its fix text: "move normative detail to a linked doc (`# see: path#anchor`) or turn it into `@inv`/`@timeout`/`^N`". The exit code is unchanged. Optionally `view --structure` prints the comment share.
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | skills/sigil/SKILL.md:213-216 | "Keep the prose budget… normative specs (limits, layout rules, rendering policies) go in a linked doc, `# see: path#anchor`. Aim for under a third of the lines as comments" | "Keep the prose budget: comments explain the wiring. A comment that states a limit, size, retention, format or field rule is normative: turn it into notation first (`@inv limit(…)`, `@timeout`, `^N`, a data shape `{X} := {…}`, a state block, a `?>` guard), else move it to a linked doc (`# see: docs/x.md#anchor`). Keep comments under a third of the lines and no comment run over ~12 lines (lint SGL196). No campaign, ticket, milestone or approval history in the design: that goes in the campaign log. A section whose `--slices` row shows 0 nodes is prose: move it out." | enforceable and specific |
    | language.md:1391 ("Descriptions") | — | document SGL196 | reference |
  - **Acceptance.**
    - `sigil lint statesmon/daemo.sigil` gives a document-level info and run-level infos at :36, :95, :740, :804 and :913.
    - pipeline.sigil (28% comments) gets only run-level infos.
  - **Depends on:** none. D4 makes `# see:` real.

- [x] **D4 see-link** · tags notation, lint, export, doc-growth · **P1**
  *from:* see-link-recognised
  - **Problem.** SKILL.md:214 recommends `# see: path#anchor`, but neither language.md nor the code knows it.
  - **Change.**
    - Lint warns when the path, relative to the document, does not exist.
    - Views list the link under the node's note.
    - Export copies it into the component's `.md` as "See".
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | language.md:1391-1437 | — | "A comment `# see: PATH[#anchor]` links normative detail kept outside the design: lint warns when PATH (relative to the document) does not exist; views list it under the node's note; export copies it into the component's .md as 'See'." | defines it |
    | skills/sigil/SKILL.md:213-214 | "go in a linked doc, `# see: path#anchor`" | "… `# see: path#anchor` (lint checks the path exists)" | skill |
  - **Acceptance.**
    - `# see: missing.md` warns.
    - A link to an existing file shows up in the export `.md` and in `--notes markers`.
  - **Depends on:** none.

- [x] **D5 slices-line-range** · tags doc-growth, refine-loop, viewer-ux · **P1**
  *from:* slices-json-line-range (critic)
  - **Problem.**
    - `--slices --json` rows carry `line` and `size` but no end line and no comment count. `candidates()` in slice.py:198-233 builds only Candidate(kind, name, line, size, aliases).
    - So an agent cannot read just one slice of a 1,100-line file.
  - **Change.**
    - Add `end` and `comments` to each Candidate and to the text and JSON output.
    - The text row reads `:17-83  16 nodes  41% prose`.
  - **Lines to change.** None beyond D1's SKILL text.
  - **Acceptance.** The daemo `--slices --json` rows carry `end` and `comments`, and "Local report rules" shows 0 nodes and a high prose share.
  - **Depends on:** none.

- [x] **D6 shape-homes-at-its-level** · tags notation, check, downstream · **P1**
  *from:* shape-homes-at-its-level
  - **Problem.**
    - pipeline.sigil:368 has a top-level `{TaskSlice} := {…}`, but `--structure` homes `{TaskSlice}` in Dispatcher.
    - That creates the Agent ↔ Narrator unit-cycle acknowledged at :115.
    - Adding a bare `{TaskSlice}` line at the top level removes the cycle (tested on a copy).
  - **Change.** A data shape lives at the level where its `{X} := { … }` is written.
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | language.md:1363 | "When the level also writes the part's own expansion header … the part moves only into a unit that declares it" | add "A data shape `{X} := { … }` written at a level declares `{X}` there: the data lives where its shape is written, and units that produce or carry it depend on that level." | home rule |
  - **Acceptance.**
    - Unmodified pipeline.sigil `--structure` shows no cycle.
    - The :115 acknowledgement reports ack-unused.
  - **Depends on:** none.

- [x] **D7 shared-contract-check** · tags notation, doc-growth, lint, docs · **P1**
  *from:* cross-file-shared-contract
  - **Problem.**
    - pi-sidequest defines 8 identical shapes and 7 stores twice. Their comments have already drifted: AgentSpec's ctx note appears only in pipeline.
    - statesmon-v1.sigil's "included by reference" is prose only.
    - SKILL's `# shared:` marker is used by no file.
  - **Change.** Option C, a checked shared contract. Lint `--deep` reads the named sibling file and compares same-named shapes, stores and events, warning on drift or a missing name. No semantics are imported. `include`/`import` is deferred.
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | language.md:1935 | "**No module/import system** — use `:=` expansions and section headers for scoping." | "**No module/import system** — one document is one system; scope inside it with `:=` units. Two documents that share a contract mark it `# shared: OTHER.sigil` above the shared declarations; `lint --deep` checks each named shape, store and event against OTHER and warns on drift (see 'Shared contracts')." + a short "Shared contracts" section | checked, not prose |
    | skills/sigil/SKILL.md:587-588 | (C1's text) "(`lint --deep` compares them, see D7)" | "(`lint --deep` compares them and warns on drift)" | once it lands |
    | rfcs/0003-composition-checks.catalog.md:2598 | "One document per run until there is an import story." | append "Shared contracts (`# shared:`) are the cross-document story; an import stays deferred." | keeps the RFC current |
  - **Acceptance.**
    - With `# shared: widget.sigil`, editing a `{Settings}` field in one file makes `lint --deep` warn in the other.
    - Identical copies lint clean.
  - **Depends on:** C1.

- [x] **D8 limits-not-promises** · tags lint, docs, notation · **P2**
  *from:* limits-not-promises
  - **Problem.** pipeline.sigil:2 sets `iterations=2`, which is the default and does nothing, but reads as if loops run twice.
  - **Change.**
    - A lint info when a `#%` limit equals its default.
    - The view summary shows the simulator caps.
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | language.md:1137 | "A word `name=N` on the same line is a simulator limit, not a kind word" | "… not a kind word and not a fact about the system (`iterations=2` does not say a loop runs twice; it says how far the simulator reads)" | meaning |
  - **Acceptance.** `sigil lint pipeline.sigil` notes that `iterations=2` is the default.
  - **Depends on:** none.

- [x] **D9 slice-nested-section-alias** · tags doc-growth, viewer-ux · **P2**
  *from:* slice-nested-section-alias (critic; open since last round)
  - **Problem.**
    - `--slices` reports "section L3: Dispatcher … :212 2 nodes", while `[Dispatcher]` has 31.
    - L4 shows 1 node while `[Party]` has 7.
    - slice.py:205-212 reads only the top graph.
  - **Change.** Collect units from every level whose definition line falls in the section. Alias the section to the unit when it holds only that one.
  - **Lines to change.** None.
  - **Acceptance.**
    - `section L3: Dispatcher … = [Dispatcher]` shows about 31 nodes, and L4 shows `= [Party]`.
    - `--focus L3` draws the Dispatcher unit.
  - **Depends on:** D5 (same file).

### E. lint, check, views

- [x] **E1 spaced-shape-parse-bug** · tags lint, notation · **P0**
  *from:* shape-two-glyph-fields-parse
  - **Problem.**
    - `{S} := { a, b: {X}, c: {Y} }` gives SGL100 error and SGL152 warn; the unspaced form passes.
    - SKILL.md:206 teaches the spaced form.
    - The bug blocks pi-sidequest's `{AgentStatus}` shape.
    - Message sites: lint/payloads.py:49 and lint/hardening.py:168. Parse: core/parse.py:949 `_shape`.
  - **Change.** Read a `{X} := { … }` body as a shape whatever the whitespace. Add a regression test.
  - **Lines to change.** None; the doc is already correct.
  - **Acceptance.** `printf '#!spec\n{X} := { a }\n{Y} := { a }\n{S} := { a, b: {X}, c: {Y} }\n[A] -> [B] : f({S})\n' | sigil lint -` prints `sigil: OK`.
  - **Depends on:** none. G7 needs it.

- [x] **E2 large-unit-counts-components** · tags check, doc-growth · **P1**
  *from:* large-unit-counts-components
  - **Problem.**
    - structure.py:258-262 counts every member.
    - pipeline's top unit is 44 members, of which 5 are components. widget's is 38, with 1 component.
    - Both files acknowledge large-unit document-wide (pipeline.sigil:27, widget.sigil:12).
  - **Change.** Count components only, and have `--structure` print a per-kind breakdown.
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | language.md:1246-1247 | "a unit with more than 9 built members (actors not counted)" | "a unit with more than 9 components (actors, data shapes, events and stores not counted: they are the unit's contract, not its parts)" | the rule measures complexity |
    | skills/sigil/SKILL.md:319 | complexity row | add "(components only)" | skill |
  - **Acceptance.**
    - pipeline.sigil:27 reports ack-unused.
    - daemo still fires, for its 75 top-level components.
    - `--structure` prints "5 components · 26 shapes · 5 events · 8 stores".
  - **Depends on:** none.

- [x] **E3 prose-definition (SGL197)** · tags lint, notation · **P1**
  *from:* free-text-def-lint, lint-alias-plain-words
  - **Problem.**
    - These pass lint: daemo.sigil:411, :587 and :984, and statesmon's campaign DAGs (e.g. `external-wakes.sigil:5-8`, "[Baseline] := WK-00 …").
    - SKILL.md:197 and :586 say this form draws nothing.
  - **Change.** Warn on a definition whose one-line right-hand side is bare words: "this names [X] but draws nothing — write `# [X]: …` above its first line".
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | skills/sigil/SKILL.md:586 | "`[X] := free text` is not a definition (it draws nothing); write `# [X]: …`" | append " (lint SGL197). A task plan is not a design: keep campaign DAGs in the campaign markdown." | enforced; stops plan-as-sigil |
    | language.md:448 | definitions table | note SGL197 | reference |
  - **Acceptance.**
    - daemo.sigil warns at :411, :587 and :984.
    - `retry := @after(…)` and `[Cache] := {Summary} store` stay clean.
  - **Depends on:** none.

- [x] **E4 error-route-dead-end (SGL198)** · tags lint, check, notation · **P1**
  *from:* lint-error-route-dead-end
  - **Problem.**
    - 14 of daemo's 15 `!>` targets have no flows of their own, e.g. :284 `!> [NotAdmitted]`.
    - statesmon-v1 and portable route to `[Rejected]`, `[NoCommit]` and similar.
    - SKILL.md:572-574 forbids this, but nothing enforces it.
  - **Change.** Report a `!>` target `[X]` that has no outgoing flow, no expansion and no state block: info in `#!craft`, warn in `#!spec`.
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | skills/sigil/SKILL.md:572-574 | "never name an outcome as a component (`!> [Rejected]`)" | append " (lint SGL198)" | enforced |
    | language.md:68 | `!>` description | note SGL198 | reference |
  - **Acceptance.**
    - daemo gets 14 findings, statesmon-v1 2 and portable 2.
    - pipeline and widget get none.
  - **Depends on:** none.

- [x] **E5 tree-section-banners** · tags layout, viewer-ux · **P1**
  *from:* tree-section-banners-defs
  - **Problem.** `_tree_banners` (tree.py:758-777) uses each node's first mention and emits a rule only when `k > cur`. Only 8 of daemo's 16 non-empty sections get a rule.
  - **Change.**
    - Place banners by `Graph.defs`.
    - Repeat a returning section as "(cont.)".
    - List 0-node sections on one muted row.
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | sigil/present/views/tree.py:758 | "a section divider before the first top-level unit of each `--- section ---`" | "a section divider wherever the section (where its rows are defined, Graph.defs) changes; no section is dropped" | docstring |
  - **Acceptance.** daemo `--once --tree` shows all 16 section rules plus a prose-only line. Goldens are updated.
  - **Depends on:** none.

- [x] **E6 sim-list-gap** · tags viewer-ux · **P2**
  *from:* sim-list-overflow
  - **Problem.** app.py:1225 sets pad = min(max, 32) + 2, so a scenario name of 34 or more cells runs into its label.
  - **Change.** Always leave at least two spaces between name and label.
  - **Lines to change.** None.
  - **Acceptance.** A 40-character scenario name is followed by two or more spaces.
  - **Depends on:** none.

- [x] **E7 graph-legend-once** · tags viewer-ux · **P2**
  *from:* graph-legend-once
  - **Problem.** `--once` (app.py:1773) prints no `graph_legend`.
  - **Change.** Print the legend in `--once` output and add `--no-legend`.
  - **Lines to change.** In SKILL.md:62-66, the graph row mentions the legend.
  - **Acceptance.** `view widget.sigil --once --graph` prints an "arrows …" row, and `--no-legend` removes it.
  - **Depends on:** none.

- [x] **E8 summary-shapes-apart** · tags viewer-ux · **P2**
  *from:* summary-shapes-apart
  - **Problem.** app.py:1782-1784 prints "24 expansions" for widget, though 23 of them are shapes.
  - **Change.** Count shapes separately, e.g. "1 unit, 23 shapes", in the app and in the slicer summary.
  - **Lines to change.** None in docs.
  - **Acceptance.** The widget summary reads "1 unit, 23 shapes". Goldens are updated.
  - **Depends on:** none.

- [x] **E9 loop-glyph** · tags viewer-ux, notation, docs · **P2**
  *from:* loop-glyph-double-meaning
  - **Problem.** `↺` means a self-call, a loop frame (kit.py:1381) and a loop iteration (app.py:239).
  - **Change.** Keep `↺` for self-calls only. Loop frames drop the glyph, and the ruler marks iterations as `i2`.
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | sigil/present/app.py:239, docs/tools.md:721, skills/sigil/SKILL.md:62 | "`↺2` where a loop's next iteration starts" | "`i2` where a loop's next iteration starts" | one meaning per glyph |
  - **Acceptance.** `↺` appears only for self-calls. Goldens are updated.
  - **Depends on:** none.

- [x] **E10 accepts-in-views** · tags viewer-ux, check · **P2**
  *from:* accepts-in-views
  - **Problem.**
    - Document-wide `# accepts:` lines show up inside the ¶ document note.
    - `--checks` rows name the rule without saying what it asks.
  - **Change.**
    - The note builder skips `_ACK_RE` lines (comments.py:181).
    - `--checks` rows add the rule's one-line ask.
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | language.md:1398 | "a header comment followed by a blank line describes the top system" | append "(an acknowledgement line is never part of a description)" | matches export |
  - **Acceptance.** widget's ¶ note ends at "…SagaRunner contract."
  - **Depends on:** none.

- [x] **E11 export-renamed-from** · tags export, docs · **P2**
  *from:* export-replace-ux
  - **Problem.** `--replace` (exporter.py:197-208) also lets a live spec clobber another spec's folder, which pi-sidequest AGENTS.md:111-112 records happening.
  - **Change.** Add `--renamed-from OLD.sigil`, which must equal the manifest's `spec`. Keep `--replace` as a deprecated alias for one release.
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | docs/tools.md:259-260 | "`--replace` lets the export replace another spec's in DIR: for a spec file that was renamed" | "`--renamed-from OLD.sigil` re-exports a renamed spec into its old folder (the manifest must name OLD); the delta reports the rename" | narrow |
    | skills/sigil/SKILL.md:72 | "`--replace` for a renamed spec" | "`--renamed-from OLD` for a renamed spec" | skill |
  - **Acceptance.** Exporting b.sigil into a.sigil's folder is refused without a flag and with `--renamed-from c.sigil`. It is accepted with `--renamed-from a.sigil` once a.sigil is gone.
  - **Depends on:** none.

### F. docs and skill text (no other home)

- [x] **F1 installed-version-note** · tags skill-text, docs, plugin · **P1**
  *from:* installed-version-skew (sigil part)
  - **Problem.**
    - `view --slices` was rejected by the 0.7.1 install (statesmon 2026-12-15T06-06-35 L20).
    - An agent guessed a wrong path (L16).
    - daemo.sigil, exported under 0.7.1, now fails check with SGC103 at :1022.
  - **Change.** Tell agents how to spot an old install, and add an upgrade note to the changelog.
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | skills/sigil/SKILL.md:48-52 (Tools) | — | "Use the `sigil` that ships with this skill; `sigil --version` names it. A flag this file names that your sigil rejects means an old install: say so and use `--once`/`--help`; do not guess paths." | stops path guessing |
    | CHANGELOG.md:5 (Unreleased) | — | "Upgrading: SGC103 now walks placed branches, so a spec exported under 0.7.1 may gain errors; re-check before re-export." + entries for B1–B4 (centred, fitted default; `?`; resize re-homes) and SGL196–198 | release notes |
  - **Acceptance.** The text is present.
  - **Depends on:** the items it lists.

- [x] **F2 tools-md-ceiling** · tags docs · **P2**
  *from:* tools-md-ceiling-stale
  - **Problem.** docs/tools.md says limits have no ceiling, but language.md and program.py:97-99 set one.
  - **Change.** State the ceiling in tools.md.
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | docs/tools.md:208 | "There is no ceiling." | "A document's limit has a ceiling (`frames` and `activations` 1,000,000; see language.md \"System kind\"). A value above it warns (SGL096) and the run takes the ceiling. `--limit` is yours and may go higher." | agrees with language.md |
  - **Acceptance.** `grep -n 'There is no ceiling' docs/tools.md` finds nothing.
  - **Depends on:** none.

- [x] **F3 operating-loop-card** · tags skill-text, docs, refine-loop · **P2**
  *from:* skill-operating-card
  - **Problem.** Agents read the full 596-line SKILL.md 42 times, language.md 31 times and `--help` 17 times. One agent re-read SKILL.md:238-538 right after the user's correction (2026-12-13T10-27-47 L99).
  - **Change.** Add a short operating loop near the top of SKILL.md.
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | skills/sigil/SKILL.md:16 (insert after) | — | "## Operating loop" with 8 lines or fewer: "One live file, refined in place. Each change: lint --deep, --sim all, compare. Each round: check --mode spec, in the background if slow; the budget hint never blocks. Ask the user each finding's question; declare or acknowledge, never reshape. Comments under a third; link normative detail. Promote when the **Promotion** criteria hold; export when the user says final; build only from the export. Show the design with the viewer tool (`asked: true`) or the Where-am-I row." Each rule links to its section. | cheaper orientation |
  - **Acceptance.** The section is within the first 30 lines and links each rule.
  - **Depends on:** C1–C5, A9.

### G. downstream (statesmon, pi-sidequest, workspace, install)

**Out of scope (user, 2026-12-15).** statesmon and pi-sidequest are handled by their own agents. Their sessions and files are evidence of how agents read sigil's instructions, and this campaign does not edit them. G2–G10 stay as notes for those agents. G1, the reinstall, changes what running agents load, so it waits until the user asks. The workspace `AGENTS.md` rows (A5) are in scope.

- [ ] **G1 reinstall-pi-plugin** · tags plugin, docs, mux · **P1, done first** · repo workspace
  *from:* reinstall-pi-plugin, installed-version-skew
  - **Problem.**
    - `~/.pi/agent/settings.json` loads `sigil-pi-0.7.1`, which has no hc detection.
    - That caused most of the 29 "waiting" replies and the 4 "no multiplexer" replies (critic).
  - **Change.** From the sigil repo:
    1. Install cure at the lock's commit if it is missing.
    2. Run `./build.py --target pi --version 0.7.2-dev`, then `./build.py --check`.
    3. `cp -R dist/pi ~/.local/share/sigil/sigil-pi-0.7.2-dev`.
    4. Run `pi install` on that path and remove the 0.7.1 package entry.
    5. Restart the live `sigil-*` terminals (G11).

    Do this once now and again after the campaign merges. Optionally add `./build.py --install-pi DIR`.
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | /home/exedev/workspace/AGENTS.md:92-94 | "Until the sigil plugin installed under ~/.local/share/sigil is rebuilt … reports \"no multiplexer\"" | delete. Replace with "After rebuilding the sigil pi package, restart live `sigil-*` terminals from the new install." | stale once reinstalled |
    | ~/.pi/agent/settings.json:4 | "../../.local/share/sigil/sigil-pi-0.7.1" | "../../.local/share/sigil/sigil-pi-0.7.2-dev" | load the new build |
  - **Acceptance.**
    - In pi inside hc, `/sigil-pane display` says "(hc detected)".
    - The installed SKILL.md matches `dist/pi`.
  - **Depends on:** none to start. The second run depends on the whole campaign.

- [ ] **G2 statesmon-agents-rules** · tags downstream, craft-gates, refine-loop, mux · **P0** · repo statesmon
  *from:* statesmon-agents-impl-first, daemo-prose-and-history (AGENTS part), fix-statesmon-agents-10-merge, statesmon-agents-hc
  - **Problem.**
    - :10 and :12 tie Sigil edits to shipped behaviour: implement first, then reconcile.
    - The agent wrote them itself on Dec 9 (426195e).
    - :9 still describes a herdr-tab flow.
  - **Change.** Rewrite :9, :10 and :12 so the design comes first and the view follows "Where am I?".
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | statesmon/AGENTS.md:9 | "Prefer a dedicated Herdr `sigil` tab when inside Herdr, then a tmux/zellij view; use Pi Sigil `display multiplex` and `placement tab`." | "Follow the Sigil skill's **Where am I?** order: in Herdr Core (`HC_TERMINAL_ID` set) the viewer tool (`sigil_view`, display multiplex) starts one background terminal `sigil-<id>` — tell the user `hc attach NAME`; without the tool keep one `sigil-statesmon` terminal running `sigil frames follow CONTROL` and retarget its control file. In herdr use a split or tab, then cmux, tmux, zellij. Set `focus` to the slice under discussion." | hc-first, one view |
    | statesmon/AGENTS.md:10 (third sentence) | "Do not interpret a clean simulation as proof of runtime durability." | "A clean simulation is not proof of runtime durability: declare such guarantees in `daemo.sigil` (`@inv`, failure routes, `# unverified:` notes) and test them against the export after promotion; they never gate promoting `daemo.sigil`, and are never prototyped before it." (keep the first two sentences) | removes the self-made gate |
    | statesmon/AGENTS.md:12 | "Update `RESIN.md`, the affected Sigil contracts, and the relevant offline tests in the same change as new behavior." | "New behavior starts as an approved, exported change to `daemo.sigil`; then implement it with its conformance tests and update `RESIN.md`. Never change behavior first and reconcile the Sigil afterwards." | spec before implementation |
  - **Acceptance.**
    - `grep -n 'same change as new behavior' statesmon/AGENTS.md` is empty.
    - :9 names hc first and `hc attach`.
  - **Depends on:** C1–C3 (vocabulary). It can land with them.

- [ ] **G3 daemo-restructure** · tags downstream, doc-growth · **P2** · repo statesmon
  *from:* statesmon-daemo-restructure, daemo-prose-and-history, prose-pileup (statesmon part)
  - **Problem.** See D3, E3 and E4. In addition, the check error `:1022 SGC103 timeout-budget-inverted` blocks re-export.
  - **Change.** With the user's approval, one slice at a time:
    - Wrap each owning section in a unit.
    - Move :95-172, :254-268, :501-532, :740-802, :804-846 and :913-975 to linked docs (RESIN.md anchors).
    - Drop the PORT/LOCAL IDs at :220, 628, 708 and 804-805.
    - Turn :411, :587 and :984 into `# [X]:` comments.
    - Route the dead-end `!>` targets.
    - Fix :1022.
    - Decide with the user whether `design/history/*.sigil` stays or goes, since git keeps it.
  - **Lines to change.** Design content only, no rule lines.
  - **Acceptance.**
    - Top unit under ~15 components.
    - Comments under a third.
    - `grep -cE '(PORT|LOCAL)-[0-9]' daemo.sigil` is 0.
    - check has 0 errors, and SGL196–198 are clean.
  - **Depends on:** D3, D4, E3, E4, D5, G1.

- [ ] **G4 statesmon-compat-shared** · tags downstream, doc-growth · **P2** · repo statesmon
  *from:* statesmon-compat-reference
  - **Problem.**
    - statesmon-v1.sigil:4-5 calls portable.sigil "included by reference", in prose only.
    - `[PortableSurface]` is not defined in portable.sigil.
    - 6 shared record names have no shape in either file.
  - **Change.**
    - Put `# shared: portable.sigil` above the reused declarations.
    - Name the surface in portable.sigil.
    - Add shapes for the shared records, or `# see:` links to them.
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | statesmon/design/compat/statesmon-v1.sigil:4-5 | "portable.sigil remains binding and is included by reference, not copied or widened." | "# shared: portable.sigil" above the reused declarations, and the sentence reduced to "portable.sigil is the other side of this contract." | checked |
  - **Acceptance.** `lint --deep` on statesmon-v1.sigil reports no drift.
  - **Depends on:** D7.

- [ ] **G5 pi-sidequest-agents-rules** · tags downstream, craft-gates, check · **P1** · repo pi-sidequest
  *from:* presentation-through-spec-gate, fix-budget-conflict (downstream), check-budget-guessing (downstream), viewer-waiting-gate (downstream)
  - **Problem.** The repo's AGENTS.md:
    - sends presentation tweaks through the full gate;
    - requires a `--budget 1800` sweep;
    - hard-codes the 144-column workaround.
  - **Change.** Rewrite those lines once C4, C7 and A9 have landed.
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | pi-sidequest/AGENTS.md:27 | "For a genuine feature, update the Sigil blueprint before writing implementation code." | "For a wiring change (a new or removed part, flow, store, event, state, failure route or payload field), update the Sigil blueprint before writing implementation code. Presentation policy (colours, badges, spacing, glyphs, wording) goes in `design/ledger-style.md`, linked from the owning part with `# see:`, and needs no spec/export gate." | proportionate gate |
    | pi-sidequest/AGENTS.md:53-55 | "clean except for the default-budget informational SGC090; use the separate widget check with `--budget 1800` for the full overlap sweep" | "clean except for the default-budget SGC090 hint, which does not block" | not a gate |
    | pi-sidequest/AGENTS.md:73-74 | "`--budget 1800`" "(minutes)" | drop the line | same |
    | pi-sidequest/AGENTS.md:75 | "# live viewer needs >=144 cols: in pi use /sigil-pane" | delete | A9 and G1 fix it |
  - **Acceptance.**
    - :27 names "wiring change" and ledger-style.md.
    - No `--budget 1800` remains.
  - **Depends on:** C4, C7, A9, G1.

- [ ] **G6 sidequest-drop-patch** · tags downstream · **P1** · repo pi-sidequest
  *from:* sidequest-drop-patch
  - **Problem.** The 0.7.1 SGC103 patch is fixed upstream: CHANGELOG.md:79-84, and on main `check design/pipeline.sigil` exits 0 with 127 acknowledged.
  - **Change.** `git rm tooling/sigil-0.7.1-decide-duration.patch`.
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | pi-sidequest/AGENTS.md:101-106 | "1. **SGC103 crash on placed field-branches — patched locally.** … **Re-apply it …**" | delete and renumber | fixed |
  - **Acceptance.** With the reinstalled sigil, `check --mode spec --export` exits 0.
  - **Depends on:** G1.

- [ ] **G7 sidequest-record-shapes** · tags downstream · **P2** · repo pi-sidequest
  *from:* sidequest-record-shapes
  - **Problem.**
    - AGENTS.md:107-108 claims the fields are kept in comments, but no such comments exist; the fields live only in src/types.ts:59-64.
    - The upstream fix is in CHANGELOG.md:85-90.
  - **Change.** Add `{Quest}`, `{Task}` and `{AgentStatus}` shapes in the Shapes section (pipeline.sigil:349-385).
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | pi-sidequest/AGENTS.md:107-108 | "2. A glyph with both a `:=` shape and a `state` machine gets an anonymous `states` owner — … keep fields in **comments**; preserve this on edits." | delete | fixed upstream; untrue |
  - **Acceptance.**
    - Lint is clean.
    - `--slices` still lists the three state machines.
  - **Depends on:** E1, G1.

- [ ] **G8 sidequest-taskslice-and-acks** · tags downstream, check · **P2** · repo pi-sidequest
  *from:* sidequest-taskslice-ack, acks-silence-tool (downstream)
  - **Problem.**
    - pipeline.sigil:115 acknowledges a tool artifact.
    - The 10 document-wide acknowledgements at :18-27 were never put to the user.
    - AGENTS.md:109-111 and :126-128 call the cycle a "phantom" and an "attribution artifact".
  - **Change.**
    - Home `{TaskSlice}` at the top level: through D6, or now with a bare line.
    - Remove the :115 acknowledgement.
    - Put each document-wide acknowledgement's question to the user (C5).
    - Re-export.
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | pi-sidequest/design/pipeline.sigil:115 | "# accepts: unit-cycle — attribution artifact of the viewer's call-nesting; the components are acyclic" | delete (after D6), or a design reason if the user keeps a cycle | C5's rule |
    | pi-sidequest/AGENTS.md:109-111 | "3. `--structure` reports a **phantom `unit-cycle`** …" | delete | fixed |
    | pi-sidequest/AGENTS.md:126-128 | "carries the known attribution artifact (Dispatcher \"inside\" Narrator etc.)" | delete the sentence | fixed |
  - **Acceptance.**
    - `--structure` shows no cycles.
    - `grep -n 'artifact of the viewer\|phantom' pi-sidequest` is empty.
  - **Depends on:** D6, C5.

- [ ] **G9 sidequest-shared-and-paths** · tags downstream, docs, plugin · **P2** · repo pi-sidequest
  *from:* sidequest-shared-markers-path
  - **Problem.**
    - The shared contract is marked only in section titles (pipeline.sigil:331, widget.sigil:259).
    - AGENTS.md:68 and :84 pin the 0.7.1 path.
    - The large-unit acknowledgements exist only because shapes are counted.
  - **Change.**
    - Add `# shared:` markers above the shared sections.
    - Re-point the paths at the new install or a version-free symlink `~/.local/share/sigil/current`.
    - Delete the large-unit acknowledgements once E2 lands.
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | pi-sidequest/AGENTS.md:68 | "SIGIL=/home/exedev/.local/share/sigil/sigil-pi-0.7.1/skills/sigil/scripts/bin/sigil" | "SIGIL=/home/exedev/.local/share/sigil/current/skills/sigil/scripts/bin/sigil" | survives upgrades |
    | pi-sidequest/AGENTS.md:84 | the 0.7.1 SKILL.md path | the `current/` path | same |
    | pi-sidequest/design/pipeline.sigil:27, widget.sigil:12 | "# accepts: large-unit — …" | delete | E2 |
  - **Acceptance.**
    - No `0.7.1` remains in AGENTS.md.
    - `lint --deep` compares the shared sections.
  - **Depends on:** D7, E2, G1.

- [ ] **G10 sidequest-ledger-terminal** · tags downstream, mux · **P2** · repo workspace/pi-sidequest
  *from:* sidequest-ledger-terminal (critic)
  - **Problem.**
    - `hc get sigil-ledger` shows a plain 0.7.1 `sigil view design/widget.sigil --tree` with `notify:true`.
    - `sigil-statesmon` runs 0.7.1 `frames follow`.
  - **Change.** Restart both from the new install, as `hc run --bg --no-notify --name sigil-ledger -- python3 $SIGIL frames follow CONTROL` with the control file set to `{"argv":["/home/exedev/workspace/pi-sidequest/design/widget.sigil","--tree"]}`.
  - **Lines to change.**

    | file:line | current text | new text | why |
    |---|---|---|---|
    | pi-sidequest/campaigns/dag-continuity-and-recipe-studio.md:40 | "The Widget blueprint is live in `sigil-ledger` (Tree view)." | "… live in `sigil-ledger` (`frames follow`, Tree view; retarget its control file)." | one retargetable view |
  - **Acceptance.** The argv contains `frames follow` and no `0.7.1`, and notify is false.
  - **Depends on:** G1.

## Execution plan

### Work packages

Each package has one owner for its files, so packages can run in parallel with little overlap. SKILL.md, language.md, examples.md, docs/tools.md, README.md and CHANGELOG.md are edited only by **WP-DOCS**. The other packages hand it the table rows above and do not touch those files. Each package keeps the docstrings and help strings inside its own code files.

| package | items | files |
|---|---|---|
| WP-MUX | A1, A2, A3, A6 (code and manifest rows), A8 (test), A9 (code), B8 (host half) | plugin/claude/hooks/{logic.ts,sigil.tsx}, plugin/claude/types/index.d.ts, plugin/claude/tests/*, plugin/claude/.claude-plugin/plugin.json, plugin/claude/README.md, plugin/pi/extensions/sigil/index.ts, plugin/pi/tests/drive.mjs, plugin/pi/README.md, tests/test_pi_extension.py, build.py:448 |
| WP-LAYOUT | B1–B7, B8 (Python half: `home_x` in `frames draw`), B9, E6, E7, E8, E9 (code) | sigil/present/app.py, sigil/present/frames.py, sigil/present/views/{tree,graph,flow,run}.py, sigil/present/kit.py, sigil/cli.py (view help only), tests/test_view_app_pan.py, tests/golden/*, tools/golden.py inputs |
| WP-CHECK | C4 (messages), C6, C8, E11 | sigil/analyse/rules/trace.py, sigil/analyse/check.py, sigil/publish/exporter.py, sigil/cli.py (export flags only), tests/test_check_trace*.py, tests/test_check_export.py, tests/test_export*.py |
| WP-LINT | E1, E2, E3, E4, D3 (rule), D4, D5, D6, D7, D8 (lint), D9, E5 (banners use `Graph.defs`), E10 (comments) | sigil/core/{lex,parse,comments}.py, sigil/analyse/lint/*, sigil/analyse/rules/structure.py, sigil/model/{structure,slice,systems}.py, sigil/model/sim/program.py, sigil/publish/exporter.py (`# see:` field only, after WP-CHECK), tests/test_lint_*.py, tests/test_check_structure.py, tests/test_core*.py |
| WP-DOCS | A4, A5 (SKILL part), A6 (doc rows), A7, A8 (doc), A9 (SKILL row), B1/B2/B3/B5/B7/B8 doc rows, C1, C2, C3, C5, C7, C9, D1, D2, D3 (text), D4/D6/D7/D8 (language rows), E2/E3/E4/E7/E9/E10/E11 doc rows, F1, F2, F3 | skills/sigil/SKILL.md, language.md, examples.md, docs/tools.md, README.md, CHANGELOG.md, rfcs/0003-composition-checks.catalog.md |
| WP-DOWNSTREAM | G1–G10, A5 (workspace AGENTS.md) | /home/exedev/workspace/AGENTS.md, ~/.pi/agent/settings.json, ~/.local/share/sigil/*, statesmon/{AGENTS.md,daemo.sigil,design/compat/*}, pi-sidequest/{AGENTS.md,design/*.sigil,tooling/*,campaigns/dag-continuity-and-recipe-studio.md}, live hc terminals |

**Shared files.** Two files are touched by more than one package:
- `sigil/cli.py`: WP-LAYOUT edits only the view help and WP-CHECK only the export flags.
- `exporter.py`: WP-LINT's `# see:` field lands after WP-CHECK.

Both are small, separate regions; rebase rather than lock.

**E5 and B7** both touch tree.py, and both are in WP-LAYOUT (E5's banner code uses `Graph.defs` only).

### Order

0. **Now, before the campaign:** G1, the pi reinstall from main. It restores hc detection for every live session, and nothing in the campaign depends on it.
1. **Parallel:** WP-MUX, WP-LAYOUT, WP-CHECK, WP-LINT, and the text-only P0 part of WP-DOCS (C1, C2, C3, C5, D1, D2), which has no code dependency.
2. **Docs follow-up:** WP-DOCS finishes the rows that name new behaviour (A4/A6/A9 rows, B rows, C4 SKILL rows, C6 preview, D3/D4/D7 and E-rule codes, F1 CHANGELOG, F3) after the matching code package is green. Then it runs `tools/regen_docs.py`.
3. **Merge order:** WP-LINT, WP-CHECK, WP-LAYOUT, WP-MUX, WP-DOCS. Each merges into an integration branch and is gated, then everything goes to `main` together.
4. **Downstream:** G1 is repeated from the merged main, then G5, G6, G10, G2, G7, G8, G9, and finally G3/G4 with the user, one slice at a time.

### Gate (every package, and again on the integration branch)

- `python3 -m unittest discover tests -v`, with cure installed at the lock's commit.
- Goldens:
  - `tools/golden.py --check --diff`;
  - when a package changes drawings on purpose (WP-LAYOUT, E5, E7, E8, E9), run `tools/golden.py --update` and read each diff before committing.
- Docs:
  - `tools/regen_docs.py --check`;
  - WP-DOCS and WP-LAYOUT run `tools/regen_docs.py` first.
- Plugin tests:
  - `claude plugin test plugin/claude`, for logic.test.ts and sigil.test.ts;
  - `python3 -m unittest tests.test_pi_extension tests.test_claude_mod tests.test_plugin_pane`;
  - with `CMUX_*` and `TMUX` exported in the outer shell, the results are unchanged.
- Type-check the pi extension and the shared logic: `cd plugin/pi && bun install --frozen-lockfile && bun run typecheck` (tsc).
- Build: `python3 build.py --target all --out dist && python3 build.py --check --out dist`, plus CI's packaged-tool smoke commands.
- **Measures** (not tests, recorded in the merge note):
  - the layout scout's `measure.py` and `cmp.py` rerun for B1–B3;
  - `sigil lint statesmon/daemo.sigil` showing SGL196–198;
  - the C1 replay prompt on statesmon.sigil@9d27919.
- `git diff --check`. No `.sigil` in any downstream repo changes without the user's approval.

## Decisions (2026-12-15)

1. **`asked` (A9):** `asked: true` opens at any width; without it the 144-column gate stays. (default)
2. **cmux over tmux (A1):** cmux wins when its IDs and socket are live, unless `TMUX` is set and `CMUX_CLAUDE_TEAMS_CMUX_BIN` is absent (a real nested tmux is nearer). (default)
3. **cmux after a reload (A8):** accept a second split, as with tmux, zellij and herdr. (default)
4. **Footer (B1):** one legend row plus a lint count; the full keys and legend behind `?`. (user)
5. **Cross-file (D7):** a checked `# shared: FILE` contract; "No module/import system" stays. (user)
6. **Lint severity (D3, E4):** SGL196 is info; SGL198 warns in `#!spec`. (user)
7. **statesmon and pi-sidequest (G2–G10):** not touched; see G. (user)
8. **Version (G1):** when the user asks, install as `0.7.2-dev`. (default)

## Open questions for the user (answered above)

1. **The `asked` parameter (A9).** Should the viewer tool's `asked: true` open the widget or pane at any width, or should a narrow terminal still decline with a note? The alternative is to lower the 144-column gate for every call.
2. **cmux over a real tmux (A1).** When `TMUX` is set inside cmux, should we trust `CMUX_CLAUDE_TEAMS_CMUX_BIN` to tell a faked tmux from a real nested one, or should cmux always win? The vendor docs do not confirm that variable reaches the agent.
3. **cmux after a reload (A8).** Accept a second split after a plugin reload, as tmux, zellij and herdr do, or wait for a verified `list-pane-surfaces` title lookup?
4. **Footer default (B1).** Collapse the legend and keys behind `?` and lint to a count, or keep one legend row visible by default?
5. **Cross-file systems (D7).** Use a checked `# shared: FILE` contract and keep "No module/import system", or start the design of a declarations-only `#use`?
6. **New lint severity (D3, E4).** Should SGL196 prose-heavy stay info in `#!spec`, so it never blocks the export gate? Should SGL198 be a warning in `#!spec`, which would block daemo's re-export until its 14 routes are fixed?
7. **statesmon history (G3).** Delete `design/history/*.sigil` and the campaign DAG `.sigil` files in favour of git history, or keep them archived?
8. **daemo restructure (G3).** Restructure daemo.sigil in this campaign, slice by slice with approval, or leave it to the next statesmon session under the new rules?
9. **Version name (G1).** Install as `0.7.2-dev` with a `current` symlink, or cut a real 0.7.2 release when this campaign merges?

## Results (2026-12-15)

**Merged** (into `camp/integrate`, then fast-forwarded to `main`): WP-LINT (41a8f13, fix-up 53c28d5), WP-CHECK (9c9c0ec, fix-up 7539ee4), WP-LAYOUT (306b057, fix-up ff69a13), WP-MUX (b0458bd, fix c5c32b4) and WP-DOCS (dd4cffb), which merges the four code branches. Done: A1–A4, A6–A9, B1–B9, C1–C9, D1–D9, E1–E11, F1–F3.

**Gate on the integration branch:** full unittest OK (3321 tests, 83 skipped); `tools/golden.py --check` 1188 drawings match; `tools/regen_docs.py --check` 0 stale; `claude plugin test plugin/claude` 90 pass; `tests.test_pi_extension tests.test_claude_mod` OK (25 skipped: `pi` not on PATH), `tests.test_plugin_pane` OK; the same plugin results with `CMUX_WORKSPACE_ID`, `CMUX_SURFACE_ID`, `TMUX` and `TMUX_PANE` exported in the outer shell; pi extension type-checks (tsc 5.9, @types/node 22); `build.py --target all` then `--check` OK; `git diff --check` clean.

**Measures.**
- `sigil lint statesmon/daemo.sigil` (read only): 22 SGL196, 3 SGL197, 14 SGL198 — the 14 dead-end routes the evidence counted.
- The layout scout's `measure.py`/`cmp.py` were scratch scripts and are not in the repo, so B1–B3 were not re-measured; the goldens and `test_view_app_pan` carry the fitted, centred default instead.
- The C1 replay prompt on statesmon.sigil@9d27919 was not run (it needs a live agent session).

**Left, and why.**
- A5 is half done: SKILL.md and the detectMux comment state the nesting rule; the workspace `AGENTS.md` row and wording belong to WP-DOWNSTREAM.
- G1–G10 are out of scope (decision 7): statesmon and pi-sidequest are not touched, and the pi reinstall (G1, as `0.7.2-dev`) waits for the user's yes.
- cmux reply formats stay UNVERIFIED: cmux cannot run on this VM, so the tests use a fake cmux.
