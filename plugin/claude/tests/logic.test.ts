import { describe, expect, test } from 'claude-code/testing'

import {
  WIDE_TAIL, WINDOW, WINDOW_BACK, aheadFrom, askedFrame, cellWidth, charCells, colourOf, cropRows, cutCells, displayReport, drawArgv, drawnFrame, followArgv, frameIndex,
  CMUX_IDENTIFY, CMUX_PING, cmuxCallerPane, cmuxOpenedSurface, cmuxSocketPath, detectMux, leadCells, panAt, hcBusyText, hcGetArgv, hcName, hcRunArgv, hcTerminalOf, hcWhere, noMuxText,
  herdrPaneGetArgv, herdrPaneOf, herdrReadyArgv, herdrWorkspaceOf, holds, layoutOf, layoutReport, nextView, nextSpeed, panTo, parseCommandArgs, parseDisplayArgs,
  drawnRuns, heldBy, holdsWide, sideTables, parseDrawing, parseLayoutArgs, parsePlacementArgs, parseRequest, pickDisplay, pickLayout, pickPlacement,
  placementOf, placementReport, playbackFor, playTick, rasterCells, replyText,
  resolveDisplay, runLines, shellQuote, slices, slot, speedText, splitArgv, splitStart, statusLine, tabArgv, viewArgv, windowFor,
  windowStart, zellijLayout, zellijLayoutPath, CONTROL_NAME, CONTROL_PREFIX, controlPath, privateDirArgv, privateWriteArgv,
} from '../hooks/logic'
import type { Drawing } from '../types'

describe('display', () => {
  test('unset: mod outside a multiplexer, multiplex inside one', () => {
    expect(resolveDisplay(undefined, {})).toBe('mod')
    expect(resolveDisplay('auto', {})).toBe('mod')
    expect(resolveDisplay(undefined, { herdr: '1' })).toBe('multiplex')
    expect(resolveDisplay('auto', { tmux: '/tmp/tmux-1/default,1,0' })).toBe('multiplex')
    expect(resolveDisplay(undefined, { zellij: '0' })).toBe('multiplex')
  })
  test('Herdr Core first: its terminal id and its socket, whatever HERDR_ENV or a leaked TMUX says', () => {
    const hc = { hc: 't5b', hcSocket: '/run/user/1000/herdr-core/default.sock' }
    expect(detectMux(hc)).toBe('hc')
    expect(detectMux({ ...hc, herdr: '1', tmux: 'x', zellij: '0' })).toBe('hc')
    expect(resolveDisplay(undefined, hc)).toBe('multiplex')
    expect(detectMux({ hc: 't5b' })).toBeNull()                    // no socket (the core is down): not hc
    expect(detectMux({ hc: 't5b', tmux: 'x' })).toBe('tmux')        // ... and the next one found wins
    expect(detectMux({ hcSocket: hc.hcSocket })).toBeNull()
    expect(detectMux({ herdr: '1', tmux: 'x' })).toBe('herdr')      // herdr, cmux, tmux, zellij: as before
    expect(displayReport('auto', 'the default', hc)).toBe('display: auto → multiplex (hc detected) · from the default')
  })
  test('cmux: both ids and a live socket, ahead of the TMUX cmux claude-teams fakes', () => {
    const cmux = { cmux: 'u1', cmuxWorkspace: 'w1', cmuxSocket: '/tmp/cmux.sock' }
    // claude-teams: a fake TMUX (its shim on PATH) and CMUX_CLAUDE_TEAMS_CMUX_BIN
    expect(detectMux({ ...cmux, tmux: '/tmp/shim,1,0', cmuxTeams: '/x/cmux' })).toBe('cmux')
    expect(detectMux(cmux)).toBe('cmux')
    expect(resolveDisplay(undefined, cmux)).toBe('multiplex')
    expect(displayReport('auto', 'X', cmux)).toBe('display: auto → multiplex (cmux detected) · from X')
    expect(detectMux({ cmux: 'u1', cmuxWorkspace: 'w1' })).toBeNull()                  // no live socket: not cmux
    expect(detectMux({ cmux: 'u1', cmuxWorkspace: 'w1', tmux: 'x', cmuxTeams: '/x/cmux' })).toBe('tmux')
    expect(detectMux({ cmux: 'u1', cmuxSocket: '/tmp/cmux.sock' })).toBeNull()         // both ids, or none
    expect(detectMux({ cmuxWorkspace: 'w1', cmuxSocket: '/tmp/cmux.sock' })).toBeNull()
    expect(detectMux({ ...cmux, tmux: '/tmp/tmux-1/default,1,0' })).toBe('tmux')       // a real tmux started inside cmux is nearer
    expect(detectMux({ ...cmux, hc: 't5b', hcSocket: '/run/hc.sock' })).toBe('hc')
    expect(detectMux({ ...cmux, herdr: '1' })).toBe('herdr')
    expect(detectMux({ ...cmux, zellij: '0' })).toBe('cmux')
    expect(cmuxSocketPath('/a.sock', '/b.sock')).toBe('/a.sock')
    expect(cmuxSocketPath(undefined, '/b.sock')).toBe('/b.sock')                       // CMUX_SOCKET: the deprecated alias
    expect(cmuxSocketPath('', undefined)).toBe('/tmp/cmux.sock')
    expect(CMUX_PING).toEqual(['cmux', 'ping'])
  })
  test('set: the setting wins over what is detected', () => {
    expect(resolveDisplay('mod', { tmux: 'x' })).toBe('mod')
    expect(resolveDisplay('multiplex', {})).toBe('multiplex')
  })
})

describe('the display command', () => {
  test('display and its value are words of their own, never a file', () => {
    expect(parseDisplayArgs('display')).toEqual({})
    expect(parseDisplayArgs(' display  multiplex ')).toEqual({ choice: 'multiplex' })
    expect(parseDisplayArgs('display side')).toEqual({ error: 'display must be one of mod, multiplex, auto (got "side")' })
    expect(parseDisplayArgs('display mod tree')).toEqual({ error: 'display takes one value: mod, multiplex, auto' })
    expect(parseDisplayArgs('shop.sigil tree')).toBeNull()
    expect(parseDisplayArgs('')).toBeNull()
    expect(parseCommandArgs('display')).toEqual({ display: '' })
    expect(parseCommandArgs('display auto')).toEqual({ display: 'auto' })
    expect(parseCommandArgs('a.sigil display tree')).toEqual({ file: 'a.sigil', display: '', view: 'tree' })
  })
  test('the first source holding a value wins; the reply says it and what auto is here', () => {
    expect(pickDisplay([['--sigil-display', undefined], ['SIGIL_DISPLAY', 'mod'], ['file', 'multiplex']], 'default'))
      .toEqual({ choice: 'mod', source: 'SIGIL_DISPLAY' })
    expect(pickDisplay([['flag', ''], ['env', undefined]], 'default')).toEqual({ choice: 'auto', source: 'default' })
    expect(pickDisplay([['flag', 'sideways']], 'default')).toEqual({ choice: 'auto', source: 'flag' })
    expect(displayReport('auto', 'X', { herdr: '1' })).toBe('display: auto → multiplex (herdr detected) · from X')
    expect(displayReport('mod', 'X', { zellij: '0' })).toBe('display: mod · from X · auto here → multiplex (zellij detected)')
    expect(displayReport('auto', 'X', {})).toBe('display: auto → mod (no multiplexer detected) · from X')
  })
})

describe('the layout command', () => {
  test('layout and its value are words of their own, never a file', () => {
    expect(parseLayoutArgs('layout')).toEqual({})
    expect(parseLayoutArgs(' layout  pan ')).toEqual({ choice: 'pan' })
    expect(parseLayoutArgs('layout side')).toEqual({ error: 'layout must be one of wrap, pan (got "side")' })
    expect(parseLayoutArgs('layout pan tree')).toEqual({ error: 'layout takes one value: wrap, pan' })
    expect(parseLayoutArgs('display mod')).toBeNull()
    expect(parseCommandArgs('a.sigil layout tree')).toEqual({ file: 'a.sigil', layout: '', view: 'tree' })
    expect(parseCommandArgs('layout wrap')).toEqual({ layout: 'wrap' })
  })
  test('anything but a layout (auto, the old default, too) is wrap', () => {
    expect(layoutOf('pan')).toBe('pan')
    expect(layoutOf(undefined)).toBe('wrap')
    expect(layoutOf('auto')).toBe('wrap')
    expect(layoutOf('sideways')).toBe('wrap')
    expect(pickLayout([['--sigil-layout', undefined], ['SIGIL_LAYOUT', 'pan']], 'default'))
      .toEqual({ choice: 'pan', source: 'SIGIL_LAYOUT' })
    expect(pickLayout([], 'default')).toEqual({ choice: 'wrap', source: 'default' })
    expect(layoutReport('wrap', 'X')).toBe('layout: wrap · from X')
  })
  test('sigil frames and sigil view are told the layout; wrap is their own default', () => {
    const req = { file: '/d/a.sigil', view: 'flow' as const, depth: 1 }
    expect(drawArgv('/s/bin/sigil', req, 80)).toEqual(['python3', '/s/bin/sigil', 'frames', 'draw', '/d/a.sigil', '--view', 'flow', '--depth', '1', '--width', '80'])
    expect(drawArgv('p.py', req, 80, { layout: 'pan' }).slice(-2)).toEqual(['--layout', 'pan'])
    expect(drawArgv('p.py', req, 80, { layout: 'wrap', height: 30 }).slice(-2)).toEqual(['--height', '30'])
    expect(drawArgv('p.py', req, 80)).not.toContain('--layout')
    expect(viewArgv(req, 'pan')).toEqual(['/d/a.sigil', '--depth', '1', '--layout', 'pan'])
    expect(viewArgv(req, 'wrap')).toEqual(['/d/a.sigil', '--depth', '1'])
  })
  test('a panned drawing is cropped to its window, kept within the drawing', () => {
    const rows = [[['abc', 0], ['defg', 1]], [['xy', 2]]] as [string, number][][]
    expect(cropRows(rows, 2, 3)).toEqual([[['c', 0], ['de', 1]], []])
    expect(cropRows(rows, 0, 10)).toEqual(rows)
    expect(panTo(0, 5, 7, 4)).toBe(3)
    expect(panTo(3, -5, 7, 4)).toBe(0)
    expect(panTo(0, 5, 3, 4)).toBe(0)
  })
  test('a drawing narrower than the pane is centred; a panned one opens at home_x', () => {
    expect(leadCells(40, 100)).toBe(30)
    expect(leadCells(41, 100)).toBe(29)
    expect(leadCells(100, 100)).toBe(0)
    expect(leadCells(140, 100)).toBe(0)
    const drawing = { home_x: 50 } as Drawing
    expect(panAt(null, drawing, 200, 80)).toBe(50)
    expect(panAt(null, drawing, 100, 80)).toBe(20)       // kept within the drawing
    expect(panAt(null, {} as Drawing, 200, 80)).toBe(0)  // an older sigil gives none
    expect(panAt(7, drawing, 200, 80)).toBe(7)           // where the person panned it
    expect(panAt(150, drawing, 200, 80)).toBe(120)
  })
})

describe('requests', () => {
  test('a file is needed the first time; fields left out keep their value', () => {
    expect(parseRequest({}, null)).toEqual({ error: 'name the Sigil file to show (file)' })
    const first = parseRequest({ file: 'a.sigil', view: 'tree', depth: 'all', scenario: 'happy' }, null)
    expect(first).toEqual({ request: { file: 'a.sigil', view: 'tree', viewAsked: true, depth: 99, scenario: 'happy' } })
    if ('error' in first) throw new Error('unexpected')
    const again = parseRequest({ frame: 3, play: true }, first.request)
    expect(again).toEqual({ request: first.request, frame: 3, play: true })
    expect(parseRequest({ scenario: '' }, first.request)).toEqual({ request: { file: 'a.sigil', view: 'tree', viewAsked: true, depth: 99 } })
    expect(parseRequest({ frame: 'last' }, first.request)).toEqual({ request: first.request, frame: -1 })
    expect(parseRequest({ frame: 150 }, first.request)).toMatchObject({ frame: 150 })      // a frame is no depth: never capped at 99
    expect(parseRequest(parseCommandArgs('frame 840'), first.request)).toMatchObject({ frame: 840 })
  })
  test('another file drops the run; bad values are named', () => {
    const shown = { file: 'a.sigil', view: 'graph' as const, depth: 1, scenario: 'happy' }
    expect(parseRequest({ file: 'b.sigil' }, shown)).toEqual({ request: { file: 'b.sigil', view: 'graph', depth: 1 } })
    expect(parseRequest({ file: 'a.sigil' }, null)).toEqual({ request: { file: 'a.sigil', view: 'flow', depth: 1 } })
    expect(parseRequest({ file: 'a.sigil', view: 'side' }, null)).toEqual({ error: 'view must be one of graph, tree, flow, run' })
    expect(parseRequest({ file: 'a.sigil', depth: -1 }, null)).toEqual({ error: 'depth must be a whole number or "all"' })
  })
  test('a focus is kept for the same file and cleared by "" or another file', () => {
    const first = parseRequest({ file: 'a.sigil', focus: ' L2 ' }, null)
    if ('error' in first) throw new Error('unexpected')
    expect(first.request.focus).toBe('L2')
    const again = parseRequest({ view: 'tree' }, first.request)
    if ('error' in again) throw new Error('unexpected')
    expect(again.request.focus).toBe('L2')
    expect(parseRequest({ focus: '' }, first.request)).toEqual({ request: { file: 'a.sigil', view: 'flow', depth: 1 } })
    expect(parseRequest({ file: 'b.sigil' }, first.request)).toEqual({ request: { file: 'b.sigil', view: 'flow', depth: 1 } })
  })
  test('/sigil focus words', () => {
    expect(parseCommandArgs('a.sigil focus L2,[Narrator] tree')).toEqual({ file: 'a.sigil', focus: 'L2,[Narrator]', view: 'tree' })
    expect(parseCommandArgs('focus all')).toEqual({ focus: '' })
    expect(parseCommandArgs('focus')).toEqual({ focus: '' })
  })
  test('/sigil words', () => {
    expect(parseCommandArgs('')).toEqual({})
    expect(parseCommandArgs('shop.sigil flow depth all sim API.charge:fails frame 2 play'))
      .toEqual({ file: 'shop.sigil', view: 'flow', depth: 'all', scenario: 'API.charge:fails', frame: '2', play: true })
  })
})

describe('commands', () => {
  test("sigil view's live flags: a view that was named is passed, flow (the default) too; one nobody named is left to the live view", () => {
    expect(viewArgv({ file: '/d/a.sigil', view: 'graph', viewAsked: true, depth: 99, scenario: 'happy' }))
      .toEqual(['/d/a.sigil', '--depth', 'all', '--graph', '--sim', 'happy'])
    expect(viewArgv({ file: '/d/a.sigil', view: 'flow', viewAsked: true, depth: 0 }))
      .toEqual(['/d/a.sigil', '--depth', '0', '--flow'])
    expect(viewArgv({ file: '/d/a.sigil', view: 'flow', depth: 0 })).toEqual(['/d/a.sigil', '--depth', '0'])
  })
  test('a request remembers that its view was named: by this call, or by one before it', () => {
    const first = parseRequest({ file: 'a.sigil' }, null)
    if ('error' in first) throw new Error(first.error)
    expect(first.request).toEqual({ file: 'a.sigil', view: 'flow', depth: 1 })
    const named = parseRequest({ view: 'flow' }, first.request)
    if ('error' in named) throw new Error(named.error)
    expect(named.request).toEqual({ file: 'a.sigil', view: 'flow', viewAsked: true, depth: 1 })
    const kept = parseRequest({ depth: 2 }, named.request)
    if ('error' in kept) throw new Error(kept.error)
    expect(kept.request).toEqual({ file: 'a.sigil', view: 'flow', viewAsked: true, depth: 2 })
    expect(viewArgv(kept.request)).toContain('--flow')
    expect(viewArgv(first.request).some(a => ['--graph', '--tree', '--flow', '--run'].includes(a))).toBe(false)
  })
  test('a focus is passed to the split and to frames draw', () => {
    expect(viewArgv({ file: '/d/a.sigil', view: 'flow', depth: 1, focus: 'L2' }))
      .toEqual(['/d/a.sigil', '--depth', '1', '--focus', 'L2'])
    expect(drawArgv('s', { file: '/d/a.sigil', view: 'tree', depth: 1, focus: '[Narrator]' }, 80))
      .toEqual(['python3', 's', 'frames', 'draw', '/d/a.sigil', '--view', 'tree', '--depth', '1', '--width', '80', '--focus', '[Narrator]'])
  })
  test('the reply names the slice drawn and the slices there are', () => {
    const names = Array.from({ length: 14 }, (_, k) => `S${k}`)
    const d = {
      file: 'a.sigil', view: 'flow', width: 80, styles: [], frames: [[]], legend: [], summary: 'sum', lint: ['w1'],
      scenarios: [], slices: names, slice: { name: 'L2: Campaign', spec: 'L2', nodes: 14, of: 50, edges: 9, stubs: 6 },
    } as unknown as Drawing
    const text = replyText(d, 0, false, 'here')
    expect(text).toContain('sum\nslice: L2: Campaign — 14 of 50 nodes (6 stubs)\nw1')
    expect(text).toContain('slices: S0, S1, S2, S3, S4, S5, S6, S7, S8, S9, S10, S11, …')
    expect(statusLine(d, { file: 'a.sigil', view: 'flow', depth: 1 }, 0, false)).toContain('· slice L2: Campaign')
  })
  test("the split starts a run as the pane shows a new one: the frame asked, else the last, the first when it plays", () => {
    const req = { file: '/d/a.sigil', view: 'graph' as const, viewAsked: true as const, depth: 1, scenario: 'happy' }
    expect(splitStart({ request: req })).toEqual({ frame: -1, play: false })
    expect(splitStart({ request: req, play: true })).toEqual({ frame: 0, play: true })
    expect(splitStart({ request: req, frame: 4, play: false })).toEqual({ frame: 4, play: false })
    expect(viewArgv(req, 'wrap', { frame: -1, play: false }).slice(-4)).toEqual(['--sim', 'happy', '--frame', 'last'])
    expect(viewArgv(req, 'wrap', { frame: 3, play: true }).slice(-3)).toEqual(['--frame', '3', '--play'])
    expect(viewArgv({ ...req, scenario: undefined }, 'wrap', { frame: 3, play: true })).toEqual(['/d/a.sigil', '--depth', '1', '--graph'])
  })
  test('a split per multiplexer', () => {
    const follow = followArgv('/s/bin/sigil', '/tmp/c.json')
    expect(follow).toEqual(['python3', '/s/bin/sigil', 'frames', 'follow', '/tmp/c.json'])
    expect(splitArgv('tmux', follow)).toEqual(['tmux', 'split-window', '-h', '-d', '-P', '-F', '#{pane_id}', '--', ...follow])
    expect(splitArgv('zellij', follow).slice(0, 3)).toEqual(['zellij', 'run', '--direction'])
    expect(splitArgv('herdr', follow, { herdrPane: 'w6:p1' })).toEqual(['herdr', 'pane', 'split', 'w6:p1', '--direction', 'right', '--no-focus'])
    expect(splitArgv('herdr', follow)).toEqual(['herdr', 'pane', 'split', '--current', '--direction', 'right', '--no-focus'])
    expect(splitArgv('cmux', follow, { cmuxWorkspace: 'W', cmuxSurface: 'S' })).toEqual(['cmux', 'new-split', 'right',
      '--workspace', 'W', '--surface', 'S', '--command', 'exec python3 /s/bin/sigil frames follow /tmp/c.json'])
    expect(splitArgv('cmux', followArgv('/a b/sigil', '/t/c.json'), { cmuxWorkspace: 'W', cmuxSurface: 'S' }).at(-1))
      .toBe(`exec python3 '/a b/sigil' frames follow /t/c.json`)
    expect(herdrPaneOf('{"result":{"pane":{"pane_id":"w6:p2"}}}')).toBe('w6:p2')
    expect(herdrPaneOf('nope')).toBeUndefined()
    expect(herdrReadyArgv('w6:p2')).toEqual(['herdr', 'pane', 'wait-output', 'w6:p2', '--regex', '\\S', '--source', 'visible'])
    expect(shellQuote(['python3', "/a b/it's.py"])).toBe(`python3 '/a b/it'\\''s.py'`)
  })
  test('hc: one named background terminal for either placement, found again by its name', () => {
    const follow = followArgv('/s/bin/sigil', '/t/sigil-view-ab/control.json')
    expect(hcName('t5b')).toBe('sigil-t5b')
    expect(hcName('T 5/b')).toBe('sigil-t-5-b')
    expect(hcName('x'.repeat(40))).toHaveLength(32)
    expect(hcRunArgv('sigil-t5b', '/w', follow)).toEqual(['hc', 'run', '--bg', '--no-notify', '--rm', '--name', 'sigil-t5b',
      '--cwd', '/w', '--label', 'sigil=view', '--', ...follow])
    expect(hcGetArgv('sigil-t5b')).toEqual(['hc', 'get', 'sigil-t5b', '--json'])
    const got = (argv: string[], state = 'live') => JSON.stringify({ address: 't1a', argv, state, name: 'sigil-t5b' })
    expect(hcTerminalOf(got(follow))).toEqual({ address: 't1a', isLive: true, control: '/t/sigil-view-ab/control.json' })
    expect(hcTerminalOf(got(follow, 'finished'))?.isLive).toBe(false)
    expect(hcTerminalOf(got(['bash']))).toEqual({ address: 't1a', isLive: true })             // not a view: not reused
    expect(hcTerminalOf(got(followArgv('/s', '/etc/control.json')))?.control).toBeUndefined()  // not a view's own directory
    expect(hcTerminalOf('{"address":"t5q","name":"sigil-t5b","parent":"t5b","state":"live"}')).toEqual({ address: 't5q', isLive: true })
    expect(hcTerminalOf('{"error":{"kind":"not_found"}}')).toBeUndefined()
    expect(hcTerminalOf('nope')).toBeUndefined()
    expect(hcWhere('sigil-t5b', ['/a.sigil', '--tree'], { address: 't5q' })).toBe(
      'Opened an hc terminal sigil-t5b (t5q) running sigil view live (it redraws on every save; q closes it); '
      + 'they open it with `hc attach sigil-t5b` (ctrl+\\ detaches; `hc read --lines 0 sigil-t5b` prints its screen): /a.sigil --tree.')
    expect(hcWhere('sigil-t5b', ['/a.sigil'])).toMatch(/^Shown in the hc terminal sigil-t5b running sigil view live; they open it with `hc attach sigil-t5b`/)
    expect(hcBusyText('sigil-t5b')).toContain('`hc kill sigil-t5b` frees the name')
    expect(noMuxText('x')).toBe('sigil: display is multiplex, but no Herdr Core (hc), herdr, cmux, tmux or zellij session was found; x.')
  })
  test('the control file: a private directory (mktemp -d, 0700), written 0600 and whole', () => {
    expect([CONTROL_PREFIX, CONTROL_NAME]).toEqual(['sigil-view-', 'control.json'])
    expect(privateDirArgv('/t/')).toEqual(['mktemp', '-d', '/t/sigil-view-XXXXXXXXXX'])
    expect(privateDirArgv('')).toEqual(['mktemp', '-d', '/tmp/sigil-view-XXXXXXXXXX'])
    expect(controlPath('/t/sigil-view-ab12\n')).toBe('/t/sigil-view-ab12/control.json')
    expect(privateWriteArgv('/t/d/control.json')).toEqual(
      ['sh', '-c', 'umask 077 && cat > "$1.new" && mv -f "$1.new" "$1"', 'sh', '/t/d/control.json'])
  })
  test('a tab per multiplexer, keeping this session in front where it can', () => {
    const follow = followArgv('/s/bin/sigil', '/tmp/c.json')
    const place = { cwd: '/w', workspace: 'w6', layout: '/tmp/c.kdl' }
    expect(tabArgv('tmux', follow, place)).toEqual(
      ['tmux', 'new-window', '-d', '-P', '-F', '#{pane_id}', '-n', 'sigil view', '-c', '/w', '--', ...follow])
    expect(tabArgv('zellij', follow, place)).toEqual(
      ['zellij', 'action', 'new-tab', '--name', 'sigil view', '--cwd', '/w', '--layout', '/tmp/c.kdl'])
    expect(tabArgv('herdr', follow, place)).toEqual(
      ['herdr', 'tab', 'create', '--workspace', 'w6', '--cwd', '/w', '--label', 'sigil view', '--no-focus'])
    expect(tabArgv('herdr', follow, { cwd: '/w', layout: '' })).not.toContain('--workspace')
    expect(zellijLayoutPath('/tmp/sigil-view-1.json')).toBe('/tmp/sigil-view-1.kdl')
    expect(zellijLayoutPath(controlPath('/t/sigil-view-a'))).toBe('/t/sigil-view-a/control.kdl')
    expect(zellijLayout(['python3', '/a "b"/sigil', 'frames'])).toBe(
      'layout {\n    pane name="sigil" command="python3" close_on_exit=true {\n        args "/a \\"b\\"/sigil" "frames"\n    }\n}\n')
    expect(herdrPaneGetArgv('w6:p1')).toEqual(['herdr', 'pane', 'get', 'w6:p1'])
    expect(herdrWorkspaceOf('{"result":{"pane":{"pane_id":"w6:p1","workspace_id":"w6"}}}')).toBe('w6')
    expect(herdrWorkspaceOf('nope')).toBeUndefined()
    expect(herdrPaneOf('{"result":{"root_pane":{"pane_id":"w6:pY"},"tab":{"tab_id":"w6:tK"}}}')).toBe('w6:pY')
    expect(tabArgv('cmux', follow, { ...place, workspace: 'W', pane: 'pane:3' })).toEqual(['cmux', 'new-surface',
      '--workspace', 'W', '--pane', 'pane:3', '--type', 'terminal', '--focus', 'false',
      '--command', 'exec python3 /s/bin/sigil frames follow /tmp/c.json'])
    expect(CMUX_IDENTIFY).toEqual(['cmux', 'identify', '--json'])
  })
  test("a new view's surface is read leniently from cmux's reply (its formats are unverified)", () => {
    // new-split's reply, as its docs give it three ways
    expect(cmuxOpenedSurface('OK\n')).toBeUndefined()
    expect(cmuxOpenedSurface('OK surface:7 pane:3 workspace:1\n')).toBe('surface:7')
    expect(cmuxOpenedSurface('OK surface=surface:5 pane=pane:3')).toBe('surface:5')
    // JSON: a ref, an id, a number, or an object holding one
    expect(cmuxOpenedSurface('{"ok":true,"result":{"surface_ref":"surface:9","pane_ref":"pane:2"}}')).toBe('surface:9')
    expect(cmuxOpenedSurface('{"surface_id":"6F1C-AB"}')).toBe('6F1C-AB')
    expect(cmuxOpenedSurface('{"surface":4}')).toBe('surface:4')
    expect(cmuxOpenedSurface('{"surface":{"id":"U1","ref":"surface:4"}}')).toBe('surface:4')
    // a reply that also names the caller: the new view's surface, never the session's own
    expect(cmuxOpenedSurface('{"caller":{"surface_ref":"surface:2"},"result":{"surface_ref":"surface:7"}}')).toBe('surface:7')
    expect(cmuxOpenedSurface('{"caller":{"surface_ref":"surface:2"},"surface_ref":"surface:7"}')).toBe('surface:7')
    expect(cmuxOpenedSurface('{"caller":{"surface_ref":"surface:2"}}')).toBeUndefined()
    expect(cmuxOpenedSurface('{"result":{"caller":{"surface_ref":"surface:2"}}}')).toBeUndefined()
  })
  test("identify: this session's own pane (`caller`), never the focused one", () => {
    expect(cmuxCallerPane('{"focused":{"pane_ref":"pane:9"},"caller":{"pane_ref":"pane:2","surface_ref":"surface:3"}}'))
      .toBe('pane:2')
    expect(cmuxCallerPane('{"result":{"focused":{"pane_ref":"pane:9"},"caller":{"pane_ref":"pane:2"}}}')).toBe('pane:2')
    expect(cmuxCallerPane('{"caller":{"pane":3}}')).toBe('pane:3')
    // a caller with no pane beside a focused pane, or no caller at all: none (CMUX_NO_PANE)
    expect(cmuxCallerPane('{"focused":{"pane_ref":"pane:9"},"caller":{"surface_ref":"surface:2"}}')).toBeUndefined()
    expect(cmuxCallerPane('{"focused":{"pane_ref":"pane:9"}}')).toBeUndefined()
    expect(cmuxCallerPane('{"pane_ref":"pane:9"}')).toBeUndefined()
    expect(cmuxCallerPane('OK pane:3')).toBeUndefined()
    expect(cmuxCallerPane('')).toBeUndefined()
  })
})

describe('the placement command', () => {
  test('placement and its value are words of their own; anything but tab is a split', () => {
    expect(parsePlacementArgs('placement')).toEqual({})
    expect(parsePlacementArgs(' placement tab ')).toEqual({ choice: 'tab' })
    expect(parsePlacementArgs('placement side')).toEqual({ error: 'placement must be one of split, tab (got "side")' })
    expect(parsePlacementArgs('placement tab tree')).toEqual({ error: 'placement takes one value: split, tab' })
    expect(parsePlacementArgs('layout pan')).toBeNull()
    expect(parseCommandArgs('a.sigil placement tree')).toEqual({ file: 'a.sigil', placement: '', view: 'tree' })
    expect(parseCommandArgs('placement tab')).toEqual({ placement: 'tab' })
    expect(placementOf('tab')).toBe('tab')
    expect(placementOf(undefined)).toBe('split')
    expect(placementOf('window')).toBe('split')
    expect(pickPlacement([['--sigil-placement', undefined], ['SIGIL_PLACEMENT', 'tab']], 'default'))
      .toEqual({ choice: 'tab', source: 'SIGIL_PLACEMENT' })
    expect(pickPlacement([], 'default')).toEqual({ choice: 'split', source: 'default' })
    expect(placementReport('tab', 'X')).toBe('placement: tab · from X')
  })
})

describe('cells', () => {
  test('a wide character takes two columns, a combining mark none', () => {
    expect([charCells('a'), charCells('界'), charCells('\u0301'), charCells('😀')]).toEqual([1, 2, 0, 2])
    expect(cellWidth('(利用者)')).toBe(8)
    expect(cutCells('a界b', 2)).toBe('a')
    expect(cutCells('a界b', 3)).toBe('a界')
  })
  test('a run in its colour, padded with the default', () => {
    expect(colourOf('#8b7aad')).toBe(0x8b7aad)
    expect(colourOf('#fff')).toBe(0xffffff)
    expect(colourOf(null)).toBe(0x01000000)
    expect(rasterCells([[['A', 0]]], [['#8b7aad', null, false]], 2)).toBe('QQAAAK16iwAAAAABIAAAAAAAAAEAAAAB')
    // a wide character's two cells: never a wide glyph in a Raster (its rows go as text): `?` and blank
    expect(rasterCells([[[`界${WIDE_TAIL}`, 0]]], [[null, null, false]], 2)).toBe('PwAAAAAAAAEAAAABIAAAAAAAAAEAAAAB')
  })
  test('a wide character is itself over two cells: the glyph, then WIDE_TAIL', () => {
    const T = WIDE_TAIL
    const text = (row: [string, number][], table: [number, string][] = [], from = 0, width = Infinity) =>
      drawnRuns(row, table, from, width).map(([t]) => t).join('')
    expect(text([[`a界${T}b`, 0]])).toBe('a界b')
    expect(text([[`a界${T}b`, 0]], [], 2)).toBe(' b')       // panned past the glyph: its tail a blank
    expect(text([[`a界${T}b`, 0]], [], 0, 2)).toBe('a ')    // cut before the tail: a blank, not half a glyph
    expect(text([['plain', 0]])).toBe('plain')
    expect(holdsWide([[['ab', 0]], [[`界${T}`, 1]]])).toBe(true)
    expect(holdsWide([[['ab', 0]]])).toBe(false)
    expect(holdsWide([[['ab', 0]]], [[[1, 'b\u0301']]])).toBe(true)   // a cluster: drawn as text
    const row = [['(', 0], [`利${T}用${T}`, 1], [')', 0]] as [string, number][]
    expect(text(row, [], 2, 4)).toBe(' 用)')
    expect(text(row, [], 0, 4)).toBe('(利 ')
    expect(drawnRuns(row, [], 2, 4)).toEqual([[' 用', 1], [')', 0]])
  })
  test('a cluster longer than one code point is drawn whole from the side table', () => {
    const T = WIDE_TAIL
    // cure's Wire: `cafe\u0301!` and a ZWJ family, each cluster's first code point on the row
    expect(drawnRuns([['cafe!', 0]], [[3, 'e\u0301']])).toEqual([['cafe\u0301!', 0]])
    const fam = '\u{1f468}\u200d\u{1f469}\u200d\u{1f467}'
    expect(drawnRuns([[`x\u{1f468}${T}y`, 0]], [[1, fam]])).toEqual([[`x${fam}y`, 0]])
    expect(drawnRuns([[`x\u{1f468}${T}y`, 0]], [[1, fam]], 2)).toEqual([[' y', 0]])
    const drawing = { frames: [[], []], styles: [], legend: [],
      clusters: { frames: [[], [[], [[3, 'e\u0301']]]], legend: [[[0, 'a\u0301']]] } } as unknown as Drawing
    expect(sideTables(drawing, 'frames', 1)).toEqual([[], [[3, 'e\u0301']]])
    expect(sideTables(drawing, 'frames', 0)).toEqual([])
    expect(sideTables(drawing, 'legend')).toEqual([[[0, 'a\u0301']]])
    expect(sideTables(drawing, 'path', 0)).toEqual([])
  })
  test('slices and frames', () => {
    expect(slices([1, 2, 3, 4, 5], 2)).toEqual([[1, 2], [3, 4], [5]])
    const drawing = { frames: [[], [], []], styles: [] } as unknown as Drawing
    expect(frameIndex(drawing, { at: 9, isPlaying: false })).toBe(2)
    expect(nextView('graph')).toBe('tree')
    expect(nextView('tree')).toBe('flow')
    expect(nextView('flow')).toBe('run')
    expect(nextView('run')).toBe('graph')
    expect(parseDrawing('{"error":"x: no such file"}')).toEqual({ error: 'x: no such file' })
    expect(parseDrawing('garbage')).toEqual({ error: 'sigil frames printed no drawing' })
  })
  test("speeds: the viewer's, clamped, written as its status bar writes them", () => {
    expect([0, 1, 2, 3, 7].map(speedText)).toEqual(['¼ frame/s', '½ frame/s', '1 frame/s', '2 frames/s', '32 frames/s'])
    expect(nextSpeed(3, 1)).toBe(4)
    expect(nextSpeed(7, 1)).toBe(7)
    expect(nextSpeed(0, -1)).toBe(0)
    const run = { file: 'a.sigil', view: 'flow', frames: [[], []], status: ['sim happy · start', 'sim happy · end · ok'] } as unknown as Drawing
    const req = { file: '/d/a.sigil', view: 'flow' as const, depth: 1 }
    expect(statusLine(run, req, 0, true)).toBe('a.sigil · flow · depth 1 · ▶ 2 frames/s · sim happy · start · frame 1/2')
    expect(statusLine(run, req, 1, false, 0)).toBe('a.sigil · flow · depth 1 · ❚❚ ¼ frame/s · sim happy · end · ok · frame 2/2')
  })
  test("a run drawn a window at a time: its frames are the run's own, asked by them, numbered by them", () => {
    const run = { file: 'a.sigil', view: 'flow', frames: [[], [], [], []], status: ['a', 'b', 'c', 'd'],
      first: 280, last: 838, summary: '', lint: [], scenarios: [] } as unknown as Drawing
    expect([0, 279, 280, 420, 838, 900, -1].map(f => drawnFrame(run, f))).toEqual([0, 279, 280, 420, 838, 838, 838])
    expect([279, 280, 283, 284].map(f => holds(run, f))).toEqual([false, true, true, false])
    expect([0, 281, 900].map(f => slot(run, f))).toEqual([0, 1, 3])
    const req = { file: '/d/a.sigil', view: 'flow' as const, depth: 1 }
    expect(statusLine(run, req, 281, false)).toMatch(/· b · frame 282\/839$/)
    expect(replyText(run, 281, false, 'here')).toContain('paused at b (frame 282 of 839)')
    expect(frameIndex(run, { at: 5000, isPlaying: false })).toBe(838)
    const whole = { frames: [[], []] } as unknown as Drawing                          // a still
    expect([0, 1, 5, -1].map(f => drawnFrame(whole, f))).toEqual([0, 1, 1, 1])
  })
  test('which window to draw: the one holding the frame, the next one ahead of a playing run', () => {
    expect([-1, 0, 3, 100].map(windowStart)).toEqual([-1, 0, 0, 100 - WINDOW_BACK])
    const frames = Array.from({ length: WINDOW }, () => [])
    const run = { frames, status: frames.map(() => 's'), first: 0, last: 1000 } as unknown as Drawing
    expect(windowFor(run, 10)).toBeNull()
    expect(windowFor(run, WINDOW - 1)).toBeNull()                              // held
    expect(windowFor(run, 500)).toBe(500 - WINDOW_BACK)                        // a step far off
    expect(windowFor({ frames: [[]] } as unknown as Drawing, 5)).toBeNull()      // a still
    // playing, the window after this one is drawn at once, a step back kept in it
    expect(aheadFrom(run, true)).toBe(WINDOW - WINDOW_BACK)
    expect(aheadFrom(run, false)).toBeNull()                                   // paused
    const end = { frames, status: frames.map(() => 's'), first: 1001 - WINDOW, last: 1000 } as unknown as Drawing
    expect(aheadFrom(end, true)).toBeNull()                                    // the window ends the run
    expect(aheadFrom({ frames: [[]] } as unknown as Drawing, true)).toBeNull()   // a still
    expect(drawArgv('p.py', { file: 'a', view: 'flow', depth: 1, scenario: 'happy' }, 80, { from: 92 }).slice(-4))
      .toEqual(['--from', '92', '--count', String(WINDOW)])
    expect(drawArgv('p.py', { file: 'a', view: 'flow', depth: 1, scenario: 'happy' }, 80, { from: -1 }))
      .toContain('last')
    expect(drawArgv('p.py', { file: 'a', view: 'flow', depth: 1 }, 80, { from: 92 })).not.toContain('--from')
  })
  test('a run plays on into the window drawn ahead, for the same request and size only', () => {
    const shown = { frames: [[], []], status: ['a', 'b'], first: 0, last: 9 } as unknown as Drawing
    const next = { frames: [[], [], []], status: ['b', 'c', 'd'], first: 1, last: 9 } as unknown as Drawing
    const ahead = { key: 'k', drawing: next }
    expect(heldBy(shown, ahead, 'k', 1)).toBe(shown)          // shown still holds it
    expect(heldBy(shown, ahead, 'k', 2)).toBe(next)           // played into the next window
    expect(heldBy(shown, ahead, 'other', 2)).toBe(shown)      // drawn for another request or size
    expect(heldBy(shown, null, 'k', 2)).toBe(shown)
    expect(heldBy(shown, ahead, 'k', 7)).toBe(shown)          // neither holds it: a redraw's job
    expect(playTick(heldBy(shown, ahead, 'k', 2), { at: 1, isPlaying: true })).toEqual({ at: 2, isPlaying: true })
  })
  test('a playing run plays every frame, waits at its window\'s end, stops at the last', () => {
    const run = { frames: [[], [], []], status: ['a', 'b', 'c'], first: 10, last: 20 } as unknown as Drawing
    expect(playTick(run, { at: 10, isPlaying: true })).toEqual({ at: 11, isPlaying: true })
    expect(playTick(run, { at: 12, isPlaying: true })).toEqual({ at: 12, isPlaying: true }) // 13 not drawn yet
    const end = { frames: [[], []], status: ['a', 'b'], first: 19, last: 20 } as unknown as Drawing
    expect(playTick(end, { at: 19, isPlaying: true })).toEqual({ at: 20, isPlaying: false })
  })
  test('where a request starts its run, before and after it is drawn', () => {
    const req = { file: 'a', view: 'flow' as const, depth: 1, scenario: 'happy' }
    const before = { at: 50, isPlaying: false }
    expect(askedFrame({ request: req }, before, true)).toBe(-1)                  // a new run: its last
    expect(askedFrame({ request: req, play: true }, before, true)).toBe(0)       // played: its first
    expect(askedFrame({ request: req }, before, false)).toBe(50)                 // the same run: where it was
    expect(askedFrame({ request: req, frame: 7 }, before, false)).toBe(7)
    const run = { frames: [[], []], status: ['a', 'b'], first: 499, last: 500 } as unknown as Drawing
    expect(playbackFor({ request: req }, run, before, true)).toEqual({ at: 500, isPlaying: false })
    expect(playbackFor({ request: req, play: true }, run, before, false)).toEqual({ at: 50, isPlaying: true })
    expect(playbackFor({ request: req, frame: 900 }, run, before, false)).toEqual({ at: 500, isPlaying: false })
  })
  test("a run's path and narration line; the log line from an older pane", () => {
    const row = [['path   ', 0], ['① (A) -> [B]', 1]]
    const run = { frames: [[], []], status: ['a', 'b'], log: ['', 'l'], say: ['', 's'], trail: ['', '① (A) ▸-> [B]'], path: [[], [row]] } as unknown as Drawing
    expect(runLines(run, 1)).toEqual({ trail: 'path   ① (A) ▸-> [B]', path: [row], now: '› s' })
    const old = { frames: [[]], status: ['a'], log: ['l'] } as unknown as Drawing
    expect(runLines(old, 0)).toEqual({ trail: 'path   ', path: null, now: '› l' })
    expect(runLines({ frames: [[]] } as unknown as Drawing, 0)).toBeNull()
  })
})
