import { describe, expect, mock, test } from 'claude-code/testing'
import type { On } from 'claude-code'
import type { MockClock } from 'claude-code/testing'

// The world beneath the mod: one file, `sigil frames` answering with a two-frame run
// (or a still drawing), and a pane the test seats or leaves waiting.

const FILE = '/w/shop.sigil'

function drawingOf(argv: readonly string[]): string {
  const isRun = argv.includes('--scenario')
  const row = [['[API]', 0]]
  return JSON.stringify({
    file: 'shop.sigil', view: argv[argv.indexOf('--view') + 1], width: null,
    styles: [['#8b7aad', null, true]], frames: isRun ? [[row], [row, row]] : [[row]], legend: [],
    summary: 'shop.sigil: 1 nodes, 0 edges · lint: OK', lint: [], scenarios: ['happy', 'API.charge:fails'],
    ...(isRun ? { scenario: 'happy', status: ['sim happy · start', 'sim happy · end · ok'], log: ['', 'done: ok'],
      say: ['', '[API] returns to (Shopper)'], trail: ['', '① (Shopper) -> [API]'],
      path: [[[['path   ', 0], ['① (Shopper) ▸-> [API]', 0]]], [[['path   ', 0], ['① (Shopper) -> [API]', 0]]]],
      outcome: 'ok' } : {}),
  })
}

/** `sigil frames` over a run of `frames` frames, answering with the window --from /
 * --count ask for (its own defaults: 0 and 120). */
function longRunOf(frames: number) {
  return (argv: readonly string[]): string => {
    if (!argv.includes('draw')) return ''
    const at = argv.indexOf('--from')
    const count = argv.includes('--count') ? Number(argv[argv.indexOf('--count') + 1]) : 120
    const last = frames - 1
    const asked = at < 0 ? 0 : argv[at + 1] === 'last' ? last - count + 1 : Number(argv[at + 1])
    const first = Math.max(0, Math.min(asked, last))
    const shown = Array.from({ length: Math.min(count, frames - first) }, (_, i) => first + i)
    return JSON.stringify({
      file: 'long.sigil', view: 'flow', width: null, styles: [['#8b7aad', null, true]],
      frames: shown.map(n => [[[`[N${n}]`, 0]]]), legend: [], summary: 'long.sigil', lint: [], scenarios: ['happy'],
      scenario: 'happy', status: shown.map(n => `sim happy · f${n}`), log: shown.map(() => ''), say: shown.map(() => ''),
      trail: shown.map(() => ''), outcome: 'ok', first, last,
    })
  }
}

type World = { runs: string[][]; writes: { path: string; text: string }[]; opens: number; focused: boolean[]; clock: MockClock }

function world(on: On, opts: { isPlaced: boolean; env?: Record<string, string>; stdout?: (argv: readonly string[]) => string | undefined;
                               delay?: (argv: readonly string[]) => number; exit?: (argv: readonly string[]) => number;
                               missing?: (path: string) => boolean }): World {
  mock.env(on, opts.env ?? {})
  const seen: World = { runs: [], writes: [], opens: 0, focused: [], clock: mock.clock(on, { now: 10_000 }) }
  on('session.start', ($, e) => ({ cwd: e.cwd }))
  on('session.cwd', () => ({ value: '/w' }))
  on('tool.register', ($, e) => ({ value: { tool: `mcp__sigil__${e.name}` } }))
  on('command.register', ($, e) => ({ value: { command: e.name } }))
  on('fs.exists', () => ({ value: true }))
  // a `.sock` path is a socket (stat's kind `other`), a `.alive` file a heartbeat just touched
  on('fs.stat', ($, e) => (opts.missing?.(e.path) ? { deny: 'ENOENT' } : { value: e.path.endsWith('.alive')
    ? { kind: 'file', size: 4, mtimeMs: 9_000, isLink: false }
    : e.path.endsWith('.sock') ? { kind: 'other', size: 0, mtimeMs: 1, isLink: false }
      : { kind: 'file', size: 10, mtimeMs: 1, isLink: false, realPath: FILE } }))
  on('fs.write', ($, e) => {
    seen.writes.push({ path: e.path, text: e.text })
    return { value: undefined }
  })
  on('process.run', async ($, e) => {
    seen.runs.push([...e.argv])
    // the control file, written whole and private (privateWriteArgv): kept as a write
    if (e.argv[0] === 'sh') seen.writes.push({ path: e.argv[4] ?? '', text: e.init?.stdin ?? '' })
    const ms = opts.delay?.(e.argv) ?? 0
    if (ms > 0) await seen.clock.sleep(ms)
    const made = e.argv[0] === 'mktemp' ? `${(e.argv[2] ?? '').replace(/X+$/, 'q1')}\n` : undefined
    const stdout = made ?? opts.stdout?.(e.argv) ?? (e.argv.includes('draw') ? drawingOf(e.argv) : e.argv[0] === 'tmux' ? '%7\n' : '')
    return { value: { exitCode: opts.exit?.(e.argv) ?? 0, stdout, stderr: '', isStdoutTruncated: false, isStderrTruncated: false } }
  })
  on('ui.open', ($, e) => {
    seen.opens++
    seen.focused.push(e.focus === true)
    return { value: opts.isPlaced ? { isPlaced: true } : { isPlaced: false, reason: 'unasked panes need 144 columns; the terminal is 120' } }
  })
  return seen
}

const START = { cwd: '/w', surface: 'terminal' as const, isInteractive: true }

describe('mod display', () => {
  test('the tool draws in the pane and answers with the summary', { options: { display: 'mod' } }, async ($, on) => {
    const seen = world(on, { isPlaced: true, env: { TMUX: 'x' } })
    await $.session.start(START)
    const { result } = await $.tool.call({ tool: 'mcp__sigil__view', file: 'shop.sigil', view: 'tree' })
    expect(String(result)).toContain('Shown in the sigil pane')
    expect(String(result)).toContain('lint: OK')
    const draw = seen.runs.find(argv => argv.includes('draw'))
    expect(draw?.slice(2, 7)).toEqual(['frames', 'draw', FILE, '--view', 'tree'])
    expect(seen.opens).toBe(1)
  })

  test('an unasked pane on a narrow terminal waits, and the reply names /sigil', { options: { display: 'mod' } }, async ($, on) => {
    world(on, { isPlaced: false })
    await $.session.start(START)
    const { result } = await $.tool.call({ tool: 'mcp__sigil__view', file: 'shop.sigil' })
    expect(String(result)).toContain('waiting')
    expect(String(result)).toContain('144')
    expect(String(result)).toContain('/sigil-pane')
  })

  test('the agent asked to show it (asked: true): the reply says Claude Code did not seat it, never "did not ask"', { options: { display: 'mod' } }, async ($, on) => {
    const seen = world(on, { isPlaced: false })
    await $.session.start(START)
    const { result } = await $.tool.call({ tool: 'mcp__sigil__view', file: 'shop.sigil', asked: true })
    expect(String(result)).toContain('The sigil pane is waiting: Claude Code did not seat it (unasked panes need 144 columns')
    expect(String(result)).not.toContain('did not ask')
    expect(String(result)).toContain('/sigil-pane')
    expect(seen.focused).toEqual([false])   // the agent's open never takes the keys
  })

  test('asked: true where Claude Code seats it: shown, and the flag is no part of the request', { options: { display: 'mod' } }, async ($, on) => {
    const seen = world(on, { isPlaced: true })
    await $.session.start(START)
    const { result } = await $.tool.call({ tool: 'mcp__sigil__view', file: 'shop.sigil', asked: true })
    expect(String(result)).toContain('Shown in the sigil pane')
    expect(seen.runs.find(argv => argv.includes('draw'))).not.toContain('--asked')
  })

  test('a run is shown at its last frame unless asked; flow passes through', { options: { display: 'mod' } }, async ($, on) => {
    const seen = world(on, { isPlaced: true })
    await $.session.start(START)
    const { result } = await $.tool.call({ tool: 'mcp__sigil__view', file: 'shop.sigil', view: 'flow', scenario: 'happy' })
    expect(String(result)).toContain('paused at sim happy · end · ok (frame 2 of 2)')
    expect(String(result)).toContain('outcome of the whole run: ok')
    expect(String(result)).toContain('now: [API] returns to (Shopper)')
    expect(String(result)).toContain('path: ① (Shopper) -> [API]')
    expect(String(result)).not.toContain('log: ')
    expect(seen.runs.at(-1)).toContain('flow')
    const back = await $.tool.call({ tool: 'mcp__sigil__view', frame: 0 })
    expect(String(back.result)).toContain('(frame 1 of 2)')
  })

  test('naming the shown file again (as written, not its real path) keeps its run', { options: { display: 'mod' } }, async ($, on) => {
    const seen = world(on, { isPlaced: true })
    await $.session.start(START)
    await $.tool.call({ tool: 'mcp__sigil__view', file: 'shop.sigil', scenario: 'happy' })
    const { result } = await $.tool.call({ tool: 'mcp__sigil__view', file: 'shop.sigil', view: 'tree' })
    expect(String(result)).toContain('paused at sim happy · end · ok')
    expect(seen.runs.at(-1)).toContain('--scenario')
  })

  test('/sigil-pane shows a file, and with no words reopens the pane', { options: { display: 'mod' } }, async ($, on) => {
    const seen = world(on, { isPlaced: true })
    await $.session.start(START)
    const run = { origin: { kind: 'composer' as const }, presentation: { isFullscreen: true, columns: 90 } }
    const shown = await $.command.run({ command: 'sigil-pane', args: 'shop.sigil tree depth all', ...run })
    expect(shown.text).toContain('Shown in the sigil pane')
    expect(seen.runs.at(-1)?.slice(5, 9)).toEqual(['--view', 'tree', '--depth', '99'])
    const again = await $.command.run({ command: 'sigil-pane', args: '', ...run })
    expect(again.text).toBe('Sigil pane opened.')
    expect(seen.opens).toBe(2)
    await $.tool.call({ tool: 'mcp__sigil__view', file: 'shop.sigil' })
    expect(seen.focused).toEqual([true, true, false])   // the person's opens take the keys, the agent's never
  })

  test('the pane draws theme-coloured cells on the terminal, text runs elsewhere', { options: { display: 'mod' } }, async ($, on) => {
    world(on, { isPlaced: true })
    await $.session.start(START)
    await $.tool.call({ tool: 'mcp__sigil__view', file: 'shop.sigil' })
    const props = { title: 'Sigil', isFocused: false, bodyColumns: 100, placement: 'dock' as const,
      scroll: { offset: 0, bodyRows: 40 }, view: {} }
    const term = await $.ui.mount({ plugin: 'sigil', surface: 'terminal', component: 'Pane', props, requestId: 'sigil' })
    const raster = await term.find({ type: 'Raster' })
    expect(raster?.props.columns).toBe(5)
    expect(await term.find({ type: 'Text', text: /shop\.sigil · flow · depth 1/ })).toBeDefined()   // flow: the default
    const desk = await $.ui.mount({ plugin: 'sigil', surface: 'desktop', component: 'Pane', props, requestId: 'sigil' })
    expect(await desk.find({ type: 'Text', text: '[API]' })).toBeDefined()
    expect(await desk.find({ key: 'view' })).toBeDefined()
    expect(await desk.find({ key: 'view-graph' })).toMatchObject({ props: { label: 'graph', hotkey: '1' } })
    expect(await desk.find({ key: 'view-flow' })).toMatchObject({ props: { label: '[flow]', hotkey: '3' } })
    expect(await desk.find({ key: 'view-run' })).toMatchObject({ props: { label: 'run', hotkey: '4' } })
    expect((await desk.findAll({ type: 'Box' })).some(box => box.props.height === 40)).toBe(true)   // docked: fills, info at the bottom
  })

  test('a drawing narrower than the pane is centred in it', { options: { display: 'mod' } }, async ($, on) => {
    const narrow = (argv: readonly string[]) => (argv.includes('draw')
      ? JSON.stringify({ ...JSON.parse(drawingOf(argv)), layout: 'wrap', frames: [[[['[API]' + '─'.repeat(35), 0]]]] })
      : '')
    world(on, { isPlaced: true, stdout: narrow })
    await $.session.start(START)
    await $.tool.call({ tool: 'mcp__sigil__view', file: 'shop.sigil' })
    const props = { title: 'Sigil', isFocused: false, bodyColumns: 100, placement: 'dock' as const,
      scroll: { offset: 0, bodyRows: 40 }, view: {} }
    for (const surface of ['terminal', 'desktop'] as const) {
      const pane = await $.ui.mount({ plugin: 'sigil', surface, component: 'Pane', props, requestId: 'sigil' })
      const boxes = await pane.findAll({ type: 'Box' })
      expect(boxes.filter(box => box.props.paddingLeft === 30)).toHaveLength(1)   // 40 wide in 100: 30 cells before it
    }
  })

  test('a wide character in the drawing is itself over its two cells: such rows are text, not a Raster', { options: { display: 'mod' } }, async ($, on) => {
    const wide = JSON.stringify({ file: 'cjk.sigil', view: 'flow', width: null, styles: [[null, null, false]],
      frames: [[[['(利\u0000用\u0000)', 0]]]], legend: [], summary: 'cjk.sigil', lint: [], scenarios: [] })
    world(on, { isPlaced: true, stdout: argv => (argv.includes('draw') ? wide : '') })
    await $.session.start(START)
    await $.tool.call({ tool: 'mcp__sigil__view', file: 'cjk.sigil' })
    const props = { title: 'Sigil', isFocused: false, bodyColumns: 100, placement: 'dock' as const,
      scroll: { offset: 0, bodyRows: 40 }, view: {} }
    const term = await $.ui.mount({ plugin: 'sigil', surface: 'terminal', component: 'Pane', props, requestId: 'sigil' })
    expect(await term.find({ type: 'Raster' })).toBeUndefined()
    expect(await term.find({ type: 'Text', text: '(利用)' })).toBeDefined()
  })

  test('a run in the pane carries its path and narration line, as the live view does', { options: { display: 'mod' } }, async ($, on) => {
    world(on, { isPlaced: true })
    await $.session.start(START)
    await $.tool.call({ tool: 'mcp__sigil__view', file: 'shop.sigil', view: 'flow', scenario: 'happy' })
    const props = { title: 'Sigil', isFocused: false, bodyColumns: 100, placement: 'dock' as const,
      scroll: { offset: 0, bodyRows: 40 }, view: {} }
    const pane = await $.ui.mount({ plugin: 'sigil', surface: 'desktop', component: 'Pane', props, requestId: 'sigil' })
    expect(await pane.find({ type: 'Text', text: '› [API] returns to (Shopper)' })).toBeDefined()
    expect(await pane.find({ type: 'Text', text: '① (Shopper) -> [API]' })).toBeDefined()
  })

  test('an older draw that finishes last never replaces the newer one', { options: { display: 'mod' } }, async ($, on) => {
    const seen = world(on, { isPlaced: true, delay: argv => (argv.includes('graph') ? 200 : 0) })
    await $.session.start(START)
    const first = $.tool.call({ tool: 'mcp__sigil__view', file: 'shop.sigil', view: 'graph' })
    await seen.clock.advance(20)
    const second = $.tool.call({ tool: 'mcp__sigil__view', view: 'tree' })
    await seen.clock.advance(300)
    const [graph, tree] = await Promise.all([first, second])
    expect(String(graph.result)).toContain('replaced this one')
    expect(String(tree.result)).toContain('Shown in the sigil pane')
    const props = { title: 'Sigil', isFocused: false, bodyColumns: 100, placement: 'dock' as const,
      scroll: { offset: 0, bodyRows: 40 }, view: {} }
    const desk = await $.ui.mount({ plugin: 'sigil', surface: 'desktop', component: 'Pane', props, requestId: 'sigil' })
    expect(await desk.find({ type: 'Text', text: /shop\.sigil · tree · depth 1/ })).toBeDefined()
  })

  test('a redraw for a new pane size that fails is not asked again and again', { options: { display: 'mod' } }, async ($, on) => {
    let draws = 0
    const seen = world(on, { isPlaced: true,
      stdout: argv => (argv.includes('draw') ? (draws++ === 0 ? drawingOf(argv) : JSON.stringify({ error: 'boom' })) : '') })
    await $.session.start(START)
    await $.tool.call({ tool: 'mcp__sigil__view', file: 'shop.sigil' })
    const props = { title: 'Sigil', isFocused: false, bodyColumns: 80, placement: 'dock' as const,
      scroll: { offset: 0, bodyRows: 40 }, view: {} }
    const desk = await $.ui.mount({ plugin: 'sigil', surface: 'desktop', component: 'Pane', props, requestId: 'sigil' })
    await seen.clock.advance(10)
    await seen.clock.advance(2000)
    expect(draws).toBe(2)                                   // the first, then one try at 80 columns
    expect(await desk.find({ type: 'Text', text: '✖ boom' })).toBeDefined()
  })

  test("a run's speed steps as the viewer's (- / + there, s / f here) and shows in the status", { options: { display: 'mod' } }, async ($, on) => {
    world(on, { isPlaced: true })
    await $.session.start(START)
    await $.tool.call({ tool: 'mcp__sigil__view', file: 'shop.sigil', scenario: 'happy' })
    const props = { title: 'Sigil', isFocused: true, bodyColumns: 100, placement: 'dock' as const,
      scroll: { offset: 0, bodyRows: 40 }, view: {} }
    const pane = await $.ui.mount({ plugin: 'sigil', surface: 'desktop', component: 'Pane', props, requestId: 'sigil' })
    expect(await pane.find({ type: 'Text', text: /❚❚ 2 frames\/s · sim happy/ })).toBeDefined()
    expect(await pane.find({ key: 'faster' })).toMatchObject({ props: { hotkey: 'f' } })
    await pane.press({ key: 'faster' })
    await pane.press({ key: 'faster' })
    expect(await pane.find({ type: 'Text', text: /❚❚ 8 frames\/s/ })).toBeDefined()
    for (let i = 0; i < 9; i++) await pane.press({ key: 'slower' })
    expect(await pane.find({ type: 'Text', text: /❚❚ ¼ frame\/s/ })).toBeDefined()
  })
})

describe('a long run', () => {
  test('the pane plays every frame, drawing the run a window at a time', { options: { display: 'mod' } }, async ($, on) => {
    const seen = world(on, { isPlaced: true, stdout: longRunOf(300) })
    await $.session.start(START)
    const { result } = await $.tool.call({ tool: 'mcp__sigil__view', file: 'long.sigil', scenario: 'happy' })
    expect(String(result)).toContain('(frame 300 of 300)')               // a new run: its last frame
    expect(seen.runs.at(-1)).toContain('last')                           // drawn in the window that ends it
    const props = { title: 'Sigil', isFocused: true, bodyColumns: 100, placement: 'dock' as const,
      scroll: { offset: 0, bodyRows: 40 }, view: {} }
    const pane = await $.ui.mount({ plugin: 'sigil', surface: 'desktop', component: 'Pane', props, requestId: 'sigil' })
    for (let i = 0; i < 4; i++) await pane.press({ key: 'faster' })    // 32 frames a second
    await pane.press({ key: 'play' })                                   // from its end: again from the start
    const shown: number[] = []
    for (let tick = 0; tick < 1000 && shown.at(-1) !== 300; tick++) {      // half a frame a look
      const status = await pane.find({ type: 'Text', text: /frame \d+\/300/ })
      const n = Number(/frame (\d+)\/300/.exec(String(status?.props?.text ?? status?.text ?? ''))?.[1])
      if (shown.at(-1) !== n) shown.push(n)
      await seen.clock.advance(16)
    }
    expect(shown[0]).toBe(1)
    expect(shown.at(-1)).toBe(300)
    expect(shown).toEqual(Array.from({ length: 300 }, (_, i) => i + 1))  // every frame, none skipped
    const windows = seen.runs.filter(r => r.includes('--from')).map(r => r[r.indexOf('--from') + 1])
    expect(windows.length).toBeGreaterThan(2)                            // asked for window by window
  })

  test('a playing run never waits at a window\'s end: the next window is drawn while it plays', { options: { display: 'mod' }, timeoutMs: 30000 }, async ($, on) => {
    // each draw takes 1.5 s of the clock: longer than the old 30 frames' notice at 32 frames a second
    const seen = world(on, { isPlaced: true, stdout: longRunOf(300), delay: argv => (argv.includes('--from') ? 1500 : 0) })
    await $.session.start(START)
    await $.tool.call({ tool: 'mcp__sigil__view', file: 'long.sigil', scenario: 'happy', frame: 0 })
    const props = { title: 'Sigil', isFocused: true, bodyColumns: 100, placement: 'dock' as const,
      scroll: { offset: 0, bodyRows: 40 }, view: {} }
    const pane = await $.ui.mount({ plugin: 'sigil', surface: 'desktop', component: 'Pane', props, requestId: 'sigil' })
    for (let i = 0; i < 4; i++) await pane.press({ key: 'faster' })    // 32 frames a second
    await pane.press({ key: 'play' })
    const looks = new Map<number, number>()                                  // frame → looks it stayed shown
    for (let tick = 0; tick < 2000 && !looks.has(300); tick++) {
      const status = await pane.find({ type: 'Text', text: /frame \d+\/300/ })
      const n = Number(/frame (\d+)\/300/.exec(String(status?.props?.text ?? status?.text ?? ''))?.[1])
      looks.set(n, (looks.get(n) ?? 0) + 1)
      await seen.clock.advance(16)
    }
    expect([...looks.keys()]).toEqual(Array.from({ length: 300 }, (_, i) => i + 1))   // every frame, in order
    expect(Math.max(...[...looks.entries()].filter(([n]) => n > 1).map(([, k]) => k))).toBeLessThan(5)  // none held
  })
})

describe('multiplex display', () => {
  test('unset inside tmux: a split runs sigil view live, nothing opens in Claude Code', async ($, on) => {
    const seen = world(on, { isPlaced: true, env: { TMUX: '/tmp/tmux-1/default,1,0', TMPDIR: '/t' } })
    await $.session.start(START)
    const { result } = await $.tool.call({ tool: 'mcp__sigil__view', file: 'shop.sigil', view: 'tree', depth: 'all' })
    expect(String(result)).toContain('tmux split')
    expect(String(result)).toContain('lint: OK')
    expect(seen.opens).toBe(0)
    const split = seen.runs.find(argv => argv[0] === 'tmux')
    expect(split?.slice(0, 8)).toEqual(['tmux', 'split-window', '-h', '-d', '-P', '-F', '#{pane_id}', '--'])
    expect(split?.slice(10, 12)).toEqual(['frames', 'follow'])
    expect(JSON.parse(seen.writes[0]?.text ?? '{}')).toEqual({ argv: [FILE, '--depth', 'all', '--tree'] })
    expect(seen.writes[0]?.path).toBe('/t/sigil-view-q1/control.json')
  })

  test('the control file lives in a private directory, written 0600 and whole', async ($, on) => {
    const seen = world(on, { isPlaced: true, env: { TMUX: 'x', TMPDIR: '/t/' } })
    await $.session.start(START)
    await $.tool.call({ tool: 'mcp__sigil__view', file: 'shop.sigil' })
    const made = seen.runs.findIndex(argv => argv[0] === 'mktemp')
    const wrote = seen.runs.findIndex(argv => argv[0] === 'sh')
    const split = seen.runs.findIndex(argv => argv[0] === 'tmux')
    expect(seen.runs[made]).toEqual(['mktemp', '-d', '/t/sigil-view-XXXXXXXXXX'])
    expect(seen.runs[wrote]).toEqual(['sh', '-c', 'umask 077 && cat > "$1.new" && mv -f "$1.new" "$1"', 'sh', '/t/sigil-view-q1/control.json'])
    expect(made < wrote && wrote < split).toBe(true)          // made, written, then the split follows it
    expect(seen.runs[split]?.at(-1)).toBe('/t/sigil-view-q1/control.json')
  })

  test('a split still up is driven through its control file', async ($, on) => {
    const seen = world(on, { isPlaced: true, env: { HERDR_ENV: '1', HERDR_PANE_ID: 'w1:p1' },
      stdout: argv => (argv[2] === 'split' ? '{"result":{"pane":{"pane_id":"w1:p2"}}}' : '') })
    await $.session.start(START)
    await $.tool.call({ tool: 'mcp__sigil__view', file: 'shop.sigil' })
    const herdr = () => seen.runs.filter(argv => argv[0] === 'herdr')
    expect(herdr().map(argv => argv.slice(0, 4))).toEqual([
      ['herdr', 'pane', 'split', 'w1:p1'], ['herdr', 'pane', 'wait-output', 'w1:p2'], ['herdr', 'pane', 'run', 'w1:p2']])
    const { result } = await $.tool.call({ tool: 'mcp__sigil__view', scenario: 'happy' })
    expect(String(result)).toContain('Shown in the herdr split')
    expect(herdr().length).toBe(3)   // split, wait, run: a reused split adds none
    expect(JSON.parse(seen.writes[1]?.text ?? '{}')).toEqual({ argv: [FILE, '--depth', '1', '--sim', 'happy', '--frame', 'last'] })
  })

  test('a view that is named is a flag for the live view, flow (the default) too; unnamed, it is left to its saved one', async ($, on) => {
    const seen = world(on, { isPlaced: true, env: { HERDR_ENV: '1', HERDR_PANE_ID: 'w1:p1' },
      stdout: argv => (argv[2] === 'split' ? '{"result":{"pane":{"pane_id":"w1:p2"}}}' : '') })
    await $.session.start(START)
    await $.tool.call({ tool: 'mcp__sigil__view', file: 'shop.sigil' })
    expect(JSON.parse(seen.writes[0]?.text ?? '{}')).toEqual({ argv: [FILE, '--depth', '1'] })
    await $.tool.call({ tool: 'mcp__sigil__view', view: 'flow' })       // the split still up, shown another view
    expect(JSON.parse(seen.writes[1]?.text ?? '{}')).toEqual({ argv: [FILE, '--depth', '1', '--flow'] })
    await $.tool.call({ tool: 'mcp__sigil__view', depth: 2 })           // left out: the one asked for before
    expect(JSON.parse(seen.writes[2]?.text ?? '{}')).toEqual({ argv: [FILE, '--depth', '2', '--flow'] })
  })

  test("the split's run starts at the frame asked, playing when asked", async ($, on) => {
    const seen = world(on, { isPlaced: true, env: { TMUX: 'x', TMPDIR: '/t' } })
    await $.session.start(START)
    const { result } = await $.tool.call({ tool: 'mcp__sigil__view', file: 'shop.sigil', scenario: 'happy', frame: 0, play: true })
    expect(JSON.parse(seen.writes[0]?.text ?? '{}').argv.slice(-5)).toEqual(['--sim', 'happy', '--frame', '0', '--play'])
    expect(String(result)).toContain('--frame 0 --play')
    expect(String(result)).toContain('playing sim happy · start (frame 1 of 2)')
    expect(String(result)).not.toContain('starts paused')
  })
})

describe('multiplex display in a tab', () => {
  test('herdr: a tab in this session\'s workspace, waited for, then run; the reply names the tab', { options: { placement: 'tab' } }, async ($, on) => {
    const seen = world(on, { isPlaced: true, env: { HERDR_ENV: '1', HERDR_PANE_ID: 'w1:p1' },
      stdout: argv => (argv[2] === 'get' ? '{"result":{"pane":{"pane_id":"w1:p1","workspace_id":"w1"}}}'
        : argv[1] === 'tab' ? '{"result":{"root_pane":{"pane_id":"w1:p9"},"tab":{"tab_id":"w1:tb"}}}' : '') })
    await $.session.start(START)
    const { result } = await $.tool.call({ tool: 'mcp__sigil__view', file: 'shop.sigil' })
    const herdr = seen.runs.filter(argv => argv[0] === 'herdr')
    expect(herdr.map(argv => argv.slice(0, 4))).toEqual([
      ['herdr', 'pane', 'get', 'w1:p1'], ['herdr', 'tab', 'create', '--workspace'],
      ['herdr', 'pane', 'wait-output', 'w1:p9'], ['herdr', 'pane', 'run', 'w1:p9']])
    expect(herdr[1]).toEqual(['herdr', 'tab', 'create', '--workspace', 'w1', '--cwd', '/w', '--label', 'sigil view', '--no-focus'])
    expect(herdr[3]?.[4]).toContain('frames follow')
    expect(String(result)).toContain('Opened a herdr tab running sigil view live')
    const again = await $.tool.call({ tool: 'mcp__sigil__view', view: 'tree' })
    expect(String(again.result)).toContain('Shown in the herdr tab')
    expect(seen.runs.filter(argv => argv[0] === 'herdr').length).toBe(4)   // a tab still up is reused
  })

  test('tmux: a window, left in the background', { options: { placement: 'tab' } }, async ($, on) => {
    const seen = world(on, { isPlaced: true, env: { TMUX: 'x', TMPDIR: '/t' } })
    await $.session.start(START)
    const { result } = await $.tool.call({ tool: 'mcp__sigil__view', file: 'shop.sigil' })
    const tab = seen.runs.find(argv => argv[0] === 'tmux')
    expect(tab?.slice(0, 11)).toEqual(['tmux', 'new-window', '-d', '-P', '-F', '#{pane_id}', '-n', 'sigil view', '-c', '/w', '--'])
    expect(tab?.slice(13, 15)).toEqual(['frames', 'follow'])
    expect(String(result)).toContain('Opened a tmux tab')
  })

  test('zellij: a tab whose layout runs the follow line', { options: { placement: 'tab' } }, async ($, on) => {
    const seen = world(on, { isPlaced: true, env: { ZELLIJ: '0', TMPDIR: '/t' } })
    await $.session.start(START)
    await $.tool.call({ tool: 'mcp__sigil__view', file: 'shop.sigil' })
    const tab = seen.runs.find(argv => argv[0] === 'zellij') ?? []
    const layout = tab[tab.length - 1] ?? ''
    expect(tab.slice(0, 8)).toEqual(['zellij', 'action', 'new-tab', '--name', 'sigil view', '--cwd', '/w', '--layout'])
    expect(layout).toMatch(/^\/t\/sigil-view-.*\.kdl$/)
    const written = seen.writes.find(w => w.path === layout)?.text ?? ''
    expect(written).toContain('"frames" "follow"')
    expect(written).toContain(`"${layout.replace(/\.kdl$/, '.json')}"`)
  })

  test('a split is still the default', async ($, on) => {
    const seen = world(on, { isPlaced: true, env: { TMUX: 'x', TMPDIR: '/t' } })
    await $.session.start(START)
    await $.tool.call({ tool: 'mcp__sigil__view', file: 'shop.sigil' })
    expect(seen.runs.find(argv => argv[0] === 'tmux')?.[1]).toBe('split-window')
  })
})

describe('multiplex display in Herdr Core (hc)', () => {
  const HC = { HC_TERMINAL_ID: 't5b', HC_TERMINAL_SOCKET: '/run/hc.sock', TMPDIR: '/t' }
  const hc = (seen: World) => seen.runs.filter(argv => argv[0] === 'hc')
  const live = (argv: readonly string[]) => JSON.stringify({ address: 't1a', name: 'sigil-t5b', state: 'live', argv })

  test('no terminal by its name: one is started in the background, named, and the reply says how to open it', async ($, on) => {
    const seen = world(on, { isPlaced: true, env: HC,
      exit: argv => (argv[0] === 'hc' && argv[1] === 'get' ? 3 : 0),
      stdout: argv => (argv[0] === 'hc' && argv[1] === 'run' ? '{"address":"t5q","name":"sigil-t5b","parent":"t5b","state":"live"}' : undefined) })
    await $.session.start(START)
    const { result } = await $.tool.call({ tool: 'mcp__sigil__view', file: 'shop.sigil', view: 'tree' })
    expect(seen.opens).toBe(0)
    expect(hc(seen)[0]).toEqual(['hc', 'get', 'sigil-t5b', '--json'])
    expect(hc(seen)[1]?.slice(0, 12)).toEqual(['hc', 'run', '--bg', '--no-notify', '--rm', '--name', 'sigil-t5b',
      '--cwd', '/w', '--label', 'sigil=view', '--'])
    expect(hc(seen)[1]?.slice(14)).toEqual(['frames', 'follow', '/t/sigil-view-q1/control.json'])
    expect(String(result)).toContain('Opened an hc terminal sigil-t5b (t5q) running sigil view live')
    expect(String(result)).toContain('`hc attach sigil-t5b`')
    expect(String(result)).toContain('lint: OK')
    const again = await $.tool.call({ tool: 'mcp__sigil__view', view: 'graph' })   // still up (.alive): rewritten only
    expect(String(again.result)).toContain('Shown in the hc terminal sigil-t5b')
    expect(hc(seen).length).toBe(2)
    expect(JSON.parse(seen.writes.at(-1)?.text ?? '{}')).toEqual({ argv: [FILE, '--depth', '1', '--graph'] })
  })

  test('a tab is the same terminal: hc has no tabs', { options: { placement: 'tab' } }, async ($, on) => {
    const seen = world(on, { isPlaced: true, env: HC, exit: argv => (argv[1] === 'get' ? 3 : 0) })
    await $.session.start(START)
    await $.tool.call({ tool: 'mcp__sigil__view', file: 'shop.sigil' })
    expect(hc(seen)[1]?.slice(0, 3)).toEqual(['hc', 'run', '--bg'])
  })

  test('a live view by that name (a reload forgot it) is reused through its own control file, never duplicated', async ($, on) => {
    const seen = world(on, { isPlaced: true, env: HC,
      stdout: argv => (argv[1] === 'get' ? live(['python3', '/s/bin/sigil', 'frames', 'follow', '/t/sigil-view-zz/control.json']) : undefined) })
    await $.session.start(START)
    const { result } = await $.tool.call({ tool: 'mcp__sigil__view', file: 'shop.sigil' })
    expect(hc(seen).map(argv => argv[1])).toEqual(['get'])
    expect(seen.runs.some(argv => argv[0] === 'mktemp')).toBe(false)
    expect(seen.writes[0]?.path).toBe('/t/sigil-view-zz/control.json')
    expect(String(result)).toContain('Shown in the hc terminal sigil-t5b')
  })

  test('a live terminal by that name running anything else is said, not taken over', async ($, on) => {
    const seen = world(on, { isPlaced: true, env: HC, stdout: argv => (argv[1] === 'get' ? live(['bash']) : undefined) })
    await $.session.start(START)
    const { result } = await $.tool.call({ tool: 'mcp__sigil__view', file: 'shop.sigil' })
    expect(String(result)).toContain('`hc kill sigil-t5b` frees the name')
    expect(hc(seen).length).toBe(1)
    expect(seen.writes).toEqual([])
  })

  test('display says hc is detected', { options: { display: 'auto' } }, async ($, on) => {
    world(on, { isPlaced: true, env: HC })
    await $.session.start(START)
    const run = { origin: { kind: 'composer' as const }, presentation: { isFullscreen: true, columns: 90 } }
    expect((await $.command.run({ command: 'sigil-pane', args: 'display', ...run })).text)
      .toBe('display: auto → multiplex (hc detected) · from /config sigil.display')
  })

  test('a stale HC_TERMINAL_SOCKET (the core is down) is not hc', async ($, on) => {
    const seen = world(on, { isPlaced: true, env: { ...HC, TMUX: 'x' }, missing: path => path === '/run/hc.sock' })
    await $.session.start(START)
    const { result } = await $.tool.call({ tool: 'mcp__sigil__view', file: 'shop.sigil' })
    expect(String(result)).toContain('tmux split')
    expect(hc(seen)).toEqual([])
  })

  test('display multiplex with none found names hc among those looked for', { options: { display: 'multiplex' } }, async ($, on) => {
    world(on, { isPlaced: true })
    await $.session.start(START)
    const { result } = await $.tool.call({ tool: 'mcp__sigil__view', file: 'shop.sigil' })
    expect(String(result)).toBe('sigil: display is multiplex, but no Herdr Core (hc), herdr, cmux, tmux or zellij session was found; '
      + '/sigil-pane display mod draws in the pane.')
  })
})

describe('multiplex display in cmux', () => {
  // cmux claude-teams: both ids, a live socket, and a fake TMUX (its tmux shim on PATH)
  const TEAMS = { CMUX_WORKSPACE_ID: 'workspace:1', CMUX_SURFACE_ID: 'surface:2', CMUX_SOCKET_PATH: '/tmp/cmux.sock',
    TMUX: '/tmp/shim,1,0', TMUX_PANE: '%1', CMUX_CLAUDE_TEAMS_CMUX_BIN: '/x/cmux', TMPDIR: '/t' }
  const cmux = (seen: World) => seen.runs.filter(argv => argv[0] === 'cmux')
  const run = { origin: { kind: 'composer' as const }, presentation: { isFullscreen: true, columns: 90 } }

  test('a split right of this surface, never through the tmux shim; reused while it is up', async ($, on) => {
    const seen = world(on, { isPlaced: true, env: TEAMS,
      stdout: argv => (argv[1] === 'new-split' ? 'OK surface:7 pane:3 workspace:1\n' : undefined) })
    await $.session.start(START)
    const { result } = await $.tool.call({ tool: 'mcp__sigil__view', file: 'shop.sigil', view: 'tree' })
    expect(seen.runs.some(argv => argv[0] === 'tmux')).toBe(false)
    expect(seen.opens).toBe(0)
    const [split] = cmux(seen)
    expect(split?.slice(0, 8)).toEqual(['cmux', 'new-split', 'right', '--workspace', 'workspace:1', '--surface', 'surface:2', '--command'])
    expect(split?.[8]).toMatch(/^exec python3 \S+\/sigil frames follow \/t\/sigil-view-q1\/control\.json$/)
    expect(split).toHaveLength(9)
    expect(String(result)).toContain('Opened a cmux split running sigil view live')
    expect(String(result)).toContain('lint: OK')
    const again = await $.tool.call({ tool: 'mcp__sigil__view', view: 'graph' })   // still up (.alive): rewritten only
    expect(String(again.result)).toContain('Shown in the cmux split')
    expect(cmux(seen)).toHaveLength(1)
    expect(JSON.parse(seen.writes.at(-1)?.text ?? '{}')).toEqual({ argv: [FILE, '--depth', '1', '--graph'] })
  })

  test('a bare OK names no surface: the split still opens', async ($, on) => {
    const seen = world(on, { isPlaced: true, env: TEAMS, stdout: argv => (argv[1] === 'new-split' ? 'OK\n' : undefined) })
    await $.session.start(START)
    const { result } = await $.tool.call({ tool: 'mcp__sigil__view', file: 'shop.sigil' })
    expect(String(result)).toContain('Opened a cmux split')
    expect(cmux(seen)).toHaveLength(1)
  })

  test("a tab: a new surface in this session's own pane, unfocused", { options: { placement: 'tab' } }, async ($, on) => {
    const seen = world(on, { isPlaced: true, env: TEAMS,
      stdout: argv => (argv[1] === 'identify'
        ? '{"focused":{"pane_ref":"pane:9","surface_ref":"surface:8"},"caller":{"workspace_ref":"workspace:1","pane_ref":"pane:3","surface_ref":"surface:2"}}'
        : argv[1] === 'new-surface' ? 'OK surface=surface:5 pane=pane:3' : undefined) })
    await $.session.start(START)
    const { result } = await $.tool.call({ tool: 'mcp__sigil__view', file: 'shop.sigil' })
    expect(cmux(seen).map(argv => argv[1])).toEqual(['identify', 'new-surface'])
    expect(cmux(seen)[1]?.slice(0, 11)).toEqual(['cmux', 'new-surface', '--workspace', 'workspace:1', '--pane', 'pane:3',
      '--type', 'terminal', '--focus', 'false', '--command'])
    expect(String(result)).toContain('Opened a cmux tab running sigil view live')
  })

  test('a tab where cmux identify names no pane is said, not opened in the focused one', { options: { placement: 'tab' } }, async ($, on) => {
    const seen = world(on, { isPlaced: true, env: TEAMS, exit: argv => (argv[1] === 'identify' ? 1 : 0) })
    await $.session.start(START)
    const { result } = await $.tool.call({ tool: 'mcp__sigil__view', file: 'shop.sigil' })
    expect(String(result)).toContain('cmux identify named no pane for this session')
    expect(String(result)).toContain('/sigil-pane placement split')
    expect(cmux(seen).map(argv => argv[1])).toEqual(['identify'])
  })

  test('a tab where identify names the focused pane but no caller pane is refused', { options: { placement: 'tab' } }, async ($, on) => {
    const seen = world(on, { isPlaced: true, env: TEAMS,
      stdout: argv => (argv[1] === 'identify' ? '{"focused":{"pane_ref":"pane:9"},"caller":{"surface_ref":"surface:2"}}' : undefined) })
    await $.session.start(START)
    const { result } = await $.tool.call({ tool: 'mcp__sigil__view', file: 'shop.sigil' })
    expect(String(result)).toContain('cmux identify named no pane for this session')
    expect(cmux(seen).map(argv => argv[1])).toEqual(['identify'])
  })

  test('a real tmux started inside cmux (no claude-teams) is nearer', { options: { display: 'auto' } }, async ($, on) => {
    const { CMUX_CLAUDE_TEAMS_CMUX_BIN: _teams, ...nested } = TEAMS
    world(on, { isPlaced: true, env: nested })
    await $.session.start(START)
    expect((await $.command.run({ command: 'sigil-pane', args: 'display', ...run })).text)
      .toBe('display: auto → multiplex (tmux detected) · from /config sigil.display')
  })

  test('display says cmux is detected', { options: { display: 'auto' } }, async ($, on) => {
    world(on, { isPlaced: true, env: TEAMS })
    await $.session.start(START)
    expect((await $.command.run({ command: 'sigil-pane', args: 'display', ...run })).text)
      .toBe('display: auto → multiplex (cmux detected) · from /config sigil.display')
  })

  test('a socket path naming a regular file is stale: it falls through, with no ping', { options: { display: 'auto' } }, async ($, on) => {
    const seen = world(on, { isPlaced: true, env: { ...TEAMS, CMUX_SOCKET_PATH: '/tmp/cmux.json' } })
    await $.session.start(START)
    expect((await $.command.run({ command: 'sigil-pane', args: 'display', ...run })).text)
      .toBe('display: auto → multiplex (tmux detected) · from /config sigil.display')
    expect(cmux(seen)).toEqual([])
  })

  test('no socket file at all (the cmux ssh relay): cmux if `cmux ping` answers, asked once', { options: { display: 'auto' } }, async ($, on) => {
    const seen = world(on, { isPlaced: true, env: TEAMS, missing: path => path === '/tmp/cmux.sock' })
    await $.session.start(START)
    expect((await $.command.run({ command: 'sigil-pane', args: 'display', ...run })).text)
      .toBe('display: auto → multiplex (cmux detected) · from /config sigil.display')
    await $.command.run({ command: 'sigil-pane', args: 'display', ...run })
    expect(cmux(seen)).toEqual([['cmux', 'ping']])
  })

  test('no socket file and no answer to `cmux ping`: not cmux', { options: { display: 'auto' } }, async ($, on) => {
    world(on, { isPlaced: true, env: TEAMS, missing: path => path === '/tmp/cmux.sock', exit: argv => (argv[1] === 'ping' ? 1 : 0) })
    await $.session.start(START)
    expect((await $.command.run({ command: 'sigil-pane', args: 'display', ...run })).text)
      .toBe('display: auto → multiplex (tmux detected) · from /config sigil.display')
  })

  test('CMUX_SOCKET, the deprecated alias, is read when CMUX_SOCKET_PATH is unset', { options: { display: 'auto' } }, async ($, on) => {
    const { CMUX_SOCKET_PATH: _path, ...rest } = TEAMS
    world(on, { isPlaced: true, env: { ...rest, CMUX_SOCKET: '/run/cmux.json' } })
    await $.session.start(START)
    expect((await $.command.run({ command: 'sigil-pane', args: 'display', ...run })).text)
      .toBe('display: auto → multiplex (tmux detected) · from /config sigil.display')   // a file there: stale
  })
})

describe('/sigil-pane placement', () => {
  const run = { origin: { kind: 'composer' as const }, presentation: { isFullscreen: true, columns: 90 } }

  test("it says the setting, and a value writes the plugin's own /config row", { options: { placement: 'split' } }, async ($, on) => {
    const seen = world(on, { isPlaced: true })
    const sets: { key: string; value: unknown }[] = []
    on('config.set', ($, e) => {
      sets.push({ key: e.key, value: e.value })
      return { value: e.value }
    })
    await $.session.start(START)
    expect((await $.command.run({ command: 'sigil-pane', args: 'placement', ...run })).text)
      .toBe('placement: split · from /config sigil.placement')
    const { text } = await $.command.run({ command: 'sigil-pane', args: 'placement tab', ...run })
    expect(sets).toEqual([{ key: 'sigil.placement', value: 'tab' }])
    expect(text).toBe('placement: tab · from /config sigil.placement\nThe next view in a multiplexer opens in a tab of its own.')
    const same = await $.command.run({ command: 'sigil-pane', args: 'placement split', ...run })
    expect(same.text).toContain('(unchanged)')
    const bad = await $.command.run({ command: 'sigil-pane', args: 'placement side', ...run })
    expect(bad.text).toBe('sigil: placement must be one of split, tab (got "side")')
    expect(seen.runs).toEqual([])
  })
})

describe('/sigil-pane layout', () => {
  const run = { origin: { kind: 'composer' as const }, presentation: { isFullscreen: true, columns: 90 } }

  test("it says the setting, and a value writes the plugin's own /config row", { options: { layout: 'wrap' } }, async ($, on) => {
    world(on, { isPlaced: true })
    const sets: { key: string; value: unknown }[] = []
    on('config.set', ($, e) => {
      sets.push({ key: e.key, value: e.value })
      return { value: e.value }
    })
    await $.session.start(START)
    expect((await $.command.run({ command: 'sigil-pane', args: 'layout', ...run })).text)
      .toBe('layout: wrap · from /config sigil.layout')
    const { text } = await $.command.run({ command: 'sigil-pane', args: 'layout pan', ...run })
    expect(sets).toEqual([{ key: 'sigil.layout', value: 'pan' }])
    expect(text).toContain('layout: pan · from /config sigil.layout')
    const bad = await $.command.run({ command: 'sigil-pane', args: 'layout side', ...run })
    expect(bad.text).toBe('sigil: layout must be one of wrap, pan (got "side")')
  })

  test('sigil frames is told the layout; a panned drawing wider than the pane pans with h and l', { options: { display: 'mod', layout: 'pan' } }, async ($, on) => {
    const wide = (argv: readonly string[]) => (argv.includes('draw')
      ? JSON.stringify({ ...JSON.parse(drawingOf(argv)), layout: 'pan', frames: [[[['[API]' + '─'.repeat(40) + '[DB]', 0]]]] })
      : '')
    const seen = world(on, { isPlaced: true, stdout: wide })
    await $.session.start(START)
    await $.tool.call({ tool: 'mcp__sigil__view', file: 'shop.sigil' })
    expect(seen.runs[0]).toContain('--layout')
    const props = { title: 'Sigil', isFocused: true, bodyColumns: 20, placement: 'dock' as const,
      scroll: { offset: 0, bodyRows: 40 }, view: {} }
    const desk = await $.ui.mount({ plugin: 'sigil', surface: 'desktop', component: 'Pane', props, requestId: 'sigil' })
    expect(await desk.find({ type: 'Text', text: /shop\.sigil · flow · depth 1 · pan/ })).toBeDefined()
    expect(await desk.find({ type: 'Text', text: '[API]' + '─'.repeat(15) })).toBeDefined()
    expect(await desk.find({ key: 'right' })).toMatchObject({ props: { hotkey: 'l' } })
    await desk.press({ key: 'right' })
    expect(await desk.find({ type: 'Text', text: '─'.repeat(20) })).toBeDefined()
    await desk.press({ key: 'left' })
    expect(await desk.find({ type: 'Text', text: '[API]' + '─'.repeat(15) })).toBeDefined()
    expect((await desk.findAll({ type: 'Box' })).some(box => typeof box.props.paddingLeft === 'number' && box.props.paddingLeft > 0)).toBe(false)   // panned: not centred
  })

  test('presses before the pane redraws all pan, each from where the last left it', { options: { display: 'mod', layout: 'pan' } }, async ($, on) => {
    const wide = (argv: readonly string[]) => (argv.includes('draw')
      ? JSON.stringify({ ...JSON.parse(drawingOf(argv)), layout: 'pan', frames: [[[['[API]' + '─'.repeat(40) + '[DB]', 0]]]] })
      : '')
    world(on, { isPlaced: true, stdout: wide })
    await $.session.start(START)
    await $.tool.call({ tool: 'mcp__sigil__view', file: 'shop.sigil' })
    const props = { title: 'Sigil', isFocused: true, bodyColumns: 20, placement: 'dock' as const,
      scroll: { offset: 0, bodyRows: 40 }, view: {} }
    const desk = await $.ui.mount({ plugin: 'sigil', surface: 'desktop', component: 'Pane', props, requestId: 'sigil' })
    await Promise.all([1, 2, 3].map(() => desk.press({ key: 'right' })))   // all on one render's buttons
    expect(await desk.find({ type: 'Text', text: '─'.repeat(16) + '[DB]' })).toBeDefined()   // 10, 20, 29: the right edge
  })

  test('a panned drawing opens at the home_x sigil frames gave, until the person pans it', { options: { display: 'mod', layout: 'pan' } }, async ($, on) => {
    const wide = (argv: readonly string[]) => (argv.includes('draw')
      ? JSON.stringify({ ...JSON.parse(drawingOf(argv)), layout: 'pan', home_x: 12,
        frames: [[[['[API]' + '─'.repeat(40) + '[Entry]', 0]]]] })
      : '')
    world(on, { isPlaced: true, stdout: wide })
    await $.session.start(START)
    await $.tool.call({ tool: 'mcp__sigil__view', file: 'shop.sigil' })
    const props = { title: 'Sigil', isFocused: true, bodyColumns: 20, placement: 'dock' as const,
      scroll: { offset: 0, bodyRows: 40 }, view: {} }
    const desk = await $.ui.mount({ plugin: 'sigil', surface: 'desktop', component: 'Pane', props, requestId: 'sigil' })
    expect(await desk.find({ type: 'Text', text: '─'.repeat(20) })).toBeDefined()        // from column 12
    await desk.press({ key: 'right' })
    await desk.press({ key: 'right' })
    expect(await desk.find({ type: 'Text', text: '─'.repeat(13) + '[Entry]' })).toBeDefined()   // 12, 22, 32: the right edge
    for (let i = 0; i < 4; i++) await desk.press({ key: 'left' })
    expect(await desk.find({ type: 'Text', text: '[API]' + '─'.repeat(15) })).toBeDefined()
    await $.tool.call({ tool: 'mcp__sigil__view', view: 'tree' })                         // a new request: home again
    expect(await desk.find({ type: 'Text', text: '─'.repeat(20) })).toBeDefined()
  })
})

describe('/sigil-pane display', () => {
  const run = { origin: { kind: 'composer' as const }, presentation: { isFullscreen: true, columns: 90 } }

  test('with no value it says the setting, its row and what auto is here', { options: { display: 'auto' } }, async ($, on) => {
    world(on, { isPlaced: true, env: { HERDR_ENV: '1' } })
    await $.session.start(START)
    const { text } = await $.command.run({ command: 'sigil-pane', args: 'display', ...run })
    expect(text).toBe('display: auto → multiplex (herdr detected) · from /config sigil.display')
  })

  test('a value set outright still says what auto would be', { options: { display: 'mod' } }, async ($, on) => {
    world(on, { isPlaced: true })
    await $.session.start(START)
    const { text } = await $.command.run({ command: 'sigil-pane', args: 'display', ...run })
    expect(text).toBe('display: mod · from /config sigil.display · auto here → mod (no multiplexer detected)')
  })

  test("a value writes the plugin's own /config row", { options: { display: 'auto' } }, async ($, on) => {
    const seen = world(on, { isPlaced: true, env: { TMUX: 'x' } })
    const sets: { key: string; value: unknown }[] = []
    on('config.set', ($, e) => {
      sets.push({ key: e.key, value: e.value })
      return { value: e.value }
    })
    await $.session.start(START)
    const { text } = await $.command.run({ command: 'sigil-pane', args: 'display mod', ...run })
    expect(sets).toEqual([{ key: 'sigil.display', value: 'mod' }])
    expect(text).toContain('display: mod · from /config sigil.display · auto here → multiplex (tmux detected)')
    expect(text).toContain('The next view draws in the sigil pane.')
    expect(seen.runs).toEqual([])   // nothing drawn, no file looked for
  })

  test('a refused change and a bad value are said, nothing written', { options: { display: 'auto' } }, async ($, on) => {
    world(on, { isPlaced: true })
    const sets: string[] = []
    on('config.set', ($, e) => {
      sets.push(String(e.value))
      return { deny: 'your organization sets it' }
    })
    await $.session.start(START)
    const denied = await $.command.run({ command: 'sigil-pane', args: 'display multiplex', ...run })
    expect(denied.text).toBe('sigil: display stays auto: your organization sets it')
    const bad = await $.command.run({ command: 'sigil-pane', args: 'display side', ...run })
    expect(bad.text).toBe('sigil: display must be one of mod, multiplex, auto (got "side")')
    const same = await $.command.run({ command: 'sigil-pane', args: 'display auto', ...run })
    expect(same.text).toContain('(unchanged)')
    expect(sets).toEqual(['multiplex'])
  })
})
