# The pi viewer extension

This folder holds the source of the viewer that the pi package carries. It does
what the Claude Code mod in [`../claude`](../claude/README.md) does, with pi's
extension API: a `sigil_view` tool for the agent, a `/sigil-pane` command for the
person, and a widget above the editor that redraws on every save. `build.py`
copies `extensions/sigil/index.ts` into the package, puts the mod's
`hooks/logic.ts` beside it (the requests, the `display`, `layout` and
`placement` rules and the split and tab commands are shared). It draws through the skill's `scripts/bin/sigil frames`
and runs `sigil view` in a split, both from the package the skill ships. The package's `package.json` names the extension under `pi.extensions`.
[`docs/tools.md`](../../docs/tools.md#the-pi-viewer) documents how it behaves.

```
extensions/sigil/index.ts   the tool, /sigil-pane, the widget, the file watch, playback, the split
tests/drive.mjs             drives the built extension for tests/test_pi_extension.py
```

The extension imports only `node:` builtins and `./logic.ts`, so it loads in any pi
with extensions. That holds whichever name pi's own packages go by, and
`build.py --check` enforces it. The tool's parameters are plain JSON Schema, not
TypeBox, for the same reason. The command is `/sigil-pane`, the same name as the
Claude Code mod's, and it follows the same
[viewer plugin contract](../../docs/tools.md#the-viewer-plugin-contract). pi has no
plugin settings, so `/sigil-pane display VALUE`, `/sigil-pane layout VALUE` and
`/sigil-pane placement VALUE` save to the shared `~/.config/sigil/viewer.json`
(under `$XDG_CONFIG_HOME` when set). The flag `--sigil-display` wins over
`SIGIL_DISPLAY`, which wins over the file (`--sigil-layout`, `SIGIL_LAYOUT` for
the layout; `--sigil-placement`, `SIGIL_PLACEMENT` for the placement); with none
set it's `auto` (`split` for the placement: `tab` opens `sigil view` in a tab of
its own — a herdr tab, a cmux tab, a tmux window, a zellij tab; in Herdr Core both are one
background `hc` terminal, opened with `hc attach NAME`).

## Develop

```sh
./build.py --target pi && pi -e dist/pi/extensions/sigil/index.ts   # try it
python3 -m unittest tests.test_pi_extension
cd plugin/pi && bun install --frozen-lockfile && bun run typecheck      # type-check, as CI does
```

`package.json` and `bun.lock` here are for development only: they pin the type
checker (TypeScript 5.9.3, `@types/node` 22.20.5) and name the `typecheck`
script. `build.py` never reads or ships them; it writes the published package's
own `package.json`. After changing a pin, run `bun install` and commit the new
`bun.lock`. `tsconfig.json` here type-checks the source in place. Its `rootDirs` let
`./logic.ts` resolve to `../claude/hooks/logic.ts`, as `build.py` lays it out, so
the logic the two plugins share is checked too. CI runs this check on every push.

The tests drive the built extension twice. The first run uses a stand-in API and
needs a node that runs `.ts` files itself (23.6 or newer). The second, which runs
when `pi` is on the PATH, loads the extension through that pi's own loader.
