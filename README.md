# sigil (pi package)

Sigil: a compact notation for system designs, with a linter, a checker, a terminal viewer and run simulator, and an export (build skeleton or Mermaid).

Install: `pi install ./` from this directory (add `-l` for project-local).
Provides the `sigil` skill, the prompts `/sigil-lint`, `/sigil-view`, and a viewer: the
agent's `sigil_view` tool and the `/sigil-pane` command show a design live, in a
widget above the editor or in a herdr / cmux / tmux / zellij split (in Herdr Core,
a background hc terminal: `hc attach NAME` opens it).
`/sigil-pane display auto|mod|multiplex` picks which (saved in
~/.config/sigil/viewer.json; `--sigil-display` or `SIGIL_DISPLAY` wins for a
session); auto takes the split inside a multiplexer. `/sigil-pane layout
auto|wrap|pan` says how a drawing wider than the widget fits (`--sigil-layout`,
`SIGIL_LAYOUT`). `/sigil-pane placement split|tab` says whether multiplex opens
a split or a tab (`--sigil-placement`, `SIGIL_PLACEMENT`).
