import { expect, mock, test } from 'claude-code/testing'

import type { RowState, SetupStep } from '../../types'

const SURFACES = ['terminal', 'desktop'] as const
const SWITCH_FILE = '/data/verify/off/s1'
const NO_COMMENTS = { pages: 0, context: 0, glossary: 0 }
const VERIFIED = { choice: 'auto', isSwitchedOff: false } as const
const ROW: RowState = { verification: VERIFIED, nOfComments: NO_COMMENTS, nextStep: null }
const PROJECT_STEP: SetupStep = {
  key: 'project', words: 'Prepare the project', screen: '', request: '/kulmine:config project', reason: '', nOfStepsLeft: 2,
}
const LINEAR_STEP: SetupStep = {
  key: 'linear', words: 'Connect Linear', screen: '/settings#linear', request: '', reason: '', nOfStepsLeft: 1,
}
const SECURITY_PART: SetupStep = {
  key: 'security', words: 'Write SECURITY.md', screen: '', request: '/kulmine:config security',
  reason: 'login.py deals with sign-ins, passwords or payments.', nOfStepsLeft: 0,
}

type Project = RowState | null | 'no python3'
type CommandEnd = { exitCode: number; stdout: string; stderr?: string }

// Stands for the engine: a project whose row script answers `project.row`, prints nothing (null, no repository) or can't
// run ('no python3'), a `kulmine` command that ends as `commandEnd`, and a prompt box that holds `draft` or, under an open
// dialog, takes no text (null). The stand-in for the script reads the switch file too, and leaves out the skipped steps.
const engine = async ($: any, on: any, row: Project, { draft = '' as string | null, commandEnd = { exitCode: 0, stdout: '' } as CommandEnd, laterStep = null as SetupStep | null } = {}) => {
  const clock = mock.clock(on)
  const isSwitchedOff = row !== null && row !== 'no python3' && row.verification?.isSwitchedOff
  const project = { row }
  const seen = { commands: [] as string[], switchFile: isSwitchedOff ? SWITCH_FILE : null, draft, toasts: [] as string[] }
  const skippedKeys = new Set<string>()
  on('session.start', (_: any, start: any) => ({ cwd: start.cwd }))
  on('session.surfaces', () => ({ value: ['desktop'] }))
  on('process.hookEnv', () => ({ value: { CLAUDE_CODE_SESSION_ID: 's1', CLAUDE_PLUGIN_DATA: '/data' } }))
  on('process.run', (_: any, command: any) => {
    if (project.row === 'no python3') throw new Error(project.row)
    const [, script, ...commandWords] = command.argv
    if (script.endsWith('/bin/kulmine')) {
      seen.commands.push(commandWords.join(' '))
      const [, change, stepKey] = commandWords
      if (commandEnd.exitCode === 0 && change === 'skip') skippedKeys.add(stepKey)
      if (commandEnd.exitCode === 0 && change === 'restore') skippedKeys.delete(stepKey)
      return { value: { stderr: '', ...commandEnd } }
    }
    const verification = project.row?.verification && { ...project.row.verification, isSwitchedOff: seen.switchFile !== null }
    const nextStep = [project.row?.nextStep, laterStep].find(step => step && !skippedKeys.has(step.key)) ?? null
    return { value: { exitCode: 0, stdout: project.row ? JSON.stringify({ ...project.row, verification, nextStep }) : '', stderr: '' } }
  })
  on('fs.write', (_: any, file: any) => { seen.switchFile = file.path; return { value: undefined } })
  on('fs.remove', () => { seen.switchFile = null; return { value: undefined } })
  on('prompt.read', () => ({ value: { text: seen.draft ?? '', cursor: seen.draft?.length ?? 0 } }))
  on('prompt.fill', (_: any, addition: any) => {
    if (seen.draft === null) return { isFilled: false }
    seen.draft = (addition.mode === 'append' ? seen.draft : '') + addition.text
    return { isFilled: true, text: seen.draft, cursor: seen.draft.length }
  })
  on('ui.toast', (_: any, toast: any) => { seen.toasts.push(toast.text); return { value: undefined } })
  await $.session.start({ source: 'startup', cwd: '/shop' })
  await clock.advance(0)
  return { clock, project, seen }
}

const mount = ($: any, surface: string, bodyColumns = 120) =>
  $.ui.mount({ plugin: 'kulmine', surface, component: 'AbovePrompt', props: { hasSurvey: false, isWorking: false, bodyColumns } })

const labelOf = async (ui: any, key: string) => (await ui.find({ key }))?.props.label

const textOf = async (ui: any) => (await ui.find({ key: 'kulmine-row' })).text

const withComments = (nOfComments: Partial<RowState['nOfComments']>): RowState =>
  ({ ...ROW, nOfComments: { ...NO_COMMENTS, ...nOfComments } })

for (const surface of SURFACES) {
  test(`a press opens the web app (${surface})`, async ($: any, on: any) => {
    const { seen } = await engine($, on, ROW)
    const ui = await mount($, surface)
    await ui.press({ key: 'open-app' })
    expect(seen.commands).toEqual(['open --open'])
    expect(seen.toasts).toEqual([])
    await ui.unmount()
  })

  test(`an app that does not start says why (${surface})`, async ($: any, on: any) => {
    const reason = "Could not start kulmine's web app: this machine refused a port"
    const { seen } = await engine($, on, ROW, { commandEnd: { exitCode: 1, stdout: `${reason}\n` } })
    const ui = await mount($, surface)
    await ui.press({ key: 'open-app' })
    expect(seen.toasts).toEqual([reason])
    await ui.unmount()
  })

  test(`a press puts the request to answer the waiting comments in the prompt box (${surface})`, async ($: any, on: any) => {
    const { seen } = await engine($, on, withComments({ pages: 2, glossary: 1 }), { draft: 'Fix the cart' })
    const ui = await mount($, surface)
    expect(await labelOf(ui, 'answer-comments')).toBe('Answer 3 comments')
    await ui.press({ key: 'answer-comments' })
    await ui.press({ key: 'answer-comments' })
    expect(seen.draft).toBe(
      "Fix the cart\n\nAnswer the comments I left on this project's kulmine pages and on the glossary.",
    )
    await ui.unmount()
  })

  test(`the row names the project's choice on verification (${surface})`, async ($: any, on: any) => {
    await engine($, on, { ...ROW, verification: { ...VERIFIED, choice: 'always' } })
    const ui = await mount($, surface)
    expect(await labelOf(ui, 'verification-toggle')).toContain('Always')
    await ui.unmount()
  })

  test(`a project without verification keeps the button that opens the app (${surface})`, async ($: any, on: any) => {
    await engine($, on, { ...ROW, verification: null })
    const ui = await mount($, surface)
    expect(await labelOf(ui, 'open-app')).toBe('Open kulmine')
    expect(await ui.find({ key: 'verification-toggle' })).toBeUndefined()
    await ui.unmount()
  })

  test(`a step for the agent puts its request in the prompt box (${surface})`, async ($: any, on: any) => {
    const { seen } = await engine($, on, { ...ROW, nextStep: PROJECT_STEP })
    const ui = await mount($, surface)
    const stepButton = await ui.find({ key: 'next-step' })
    expect(stepButton.props.label).toBe('Prepare the project')
    expect(stepButton.props.variant).toBe('primary')
    expect(await textOf(ui)).toContain('2 steps left')
    await ui.press({ key: 'next-step' })
    await ui.press({ key: 'next-step' })
    expect(seen.draft).toBe('/kulmine:config project')
    expect(seen.commands).toEqual([])
    await ui.unmount()
  })

  test(`a step for the user opens its screen of the web app (${surface})`, async ($: any, on: any) => {
    const { seen } = await engine($, on, { ...ROW, nextStep: LINEAR_STEP })
    const ui = await mount($, surface)
    expect(await textOf(ui)).toContain('1 step left')
    await ui.press({ key: 'next-step' })
    expect(seen.commands).toEqual(['open settings#linear --open'])
    expect(seen.draft).toBe('')
    await ui.unmount()
  })

  test(`a part the project needs comes with its reason until the user declines it (${surface})`, async ($: any, on: any) => {
    const { clock, seen } = await engine($, on, { ...ROW, nextStep: SECURITY_PART })
    const ui = await mount($, surface)
    expect(await textOf(ui)).toContain(SECURITY_PART.reason)
    expect(await textOf(ui)).not.toContain('left')
    await ui.press({ key: 'next-step' })
    expect(seen.draft).toBe('/kulmine:config security')
    await ui.press({ key: 'skip-step' })
    await clock.advance(10_000)
    expect(await ui.find({ key: 'next-step' })).toBeUndefined()
    expect(seen.commands).toEqual(['setup skip security'])
    await ui.unmount()
  })

  test(`a skipped step can come back until the next one takes its place (${surface})`, async ($: any, on: any) => {
    const { clock, seen } = await engine($, on, { ...ROW, nextStep: PROJECT_STEP }, { laterStep: LINEAR_STEP })
    const ui = await mount($, surface)
    expect(await labelOf(ui, 'skip-step')).toContain('Skip')
    await ui.press({ key: 'skip-step' })
    expect(await textOf(ui)).toContain('Skipped: Prepare the project')
    expect(await ui.find({ key: 'next-step' })).toBeUndefined()
    await ui.press({ key: 'undo-skip' })
    expect(await labelOf(ui, 'next-step')).toBe('Prepare the project')
    await ui.press({ key: 'skip-step' })
    await clock.advance(10_000)
    expect(await ui.find({ key: 'undo-skip' })).toBeUndefined()
    expect(await labelOf(ui, 'next-step')).toBe('Connect Linear')
    await ui.press({ key: 'skip-step' })
    await clock.advance(10_000)
    expect(await ui.find({ key: 'next-step' })).toBeUndefined()
    expect(await ui.find({ key: 'skip-step' })).toBeUndefined()
    expect(await textOf(ui)).not.toContain('left')
    expect(seen.commands).toEqual(['setup skip project', 'setup restore project', 'setup skip project', 'setup skip linear'])
    await ui.unmount()
  })

  test(`a step that can't be skipped stays and says why (${surface})`, async ($: any, on: any) => {
    const reason = 'kulmine setup: config.json is not valid JSON, so nothing was saved'
    const { seen } = await engine($, on, { ...ROW, nextStep: LINEAR_STEP }, { commandEnd: { exitCode: 1, stdout: '', stderr: `${reason}\n` } })
    const ui = await mount($, surface)
    await ui.press({ key: 'skip-step' })
    expect(seen.toasts).toEqual([reason])
    expect(await labelOf(ui, 'next-step')).toBe('Connect Linear')
    await ui.unmount()
  })

  test(`a prompt box that takes no text is told (${surface})`, async ($: any, on: any) => {
    const { seen } = await engine($, on, withComments({ pages: 1 }), { draft: null })
    const ui = await mount($, surface)
    expect(await labelOf(ui, 'answer-comments')).toBe('Answer 1 comment')
    await ui.press({ key: 'answer-comments' })
    expect(seen.toasts).toEqual([expect.stringContaining('press again')])
    await ui.unmount()
  })

  test(`a resumed session keeps verification off until a press (${surface})`, async ($: any, on: any) => {
    const { seen } = await engine($, on, { ...ROW, verification: { ...VERIFIED, isSwitchedOff: true } })
    const ui = await mount($, surface)
    expect(await labelOf(ui, 'verification-toggle')).toContain('Off in this session')
    await ui.press({ key: 'verification-toggle' })
    expect(seen.switchFile).toBe(null)
    expect(await labelOf(ui, 'verification-toggle')).toContain('When needed')
    await ui.press({ key: 'verification-toggle' })
    expect(seen.switchFile).toBe(SWITCH_FILE)
    expect(await labelOf(ui, 'verification-toggle')).toContain('Off in this session')
    await ui.unmount()
  })
}

test('the row follows the comments while the session is open', async ($: any, on: any) => {
  const { clock, project } = await engine($, on, ROW)
  const ui = await mount($, 'desktop')
  expect(await ui.find({ key: 'answer-comments' })).toBeUndefined()
  project.row = withComments({ context: 1 })
  await clock.advance(20_000)
  expect(await labelOf(ui, 'answer-comments')).toBe('Answer 1 comment')
  project.row = ROW
  await clock.advance(20_000)
  expect(await ui.find({ key: 'answer-comments' })).toBeUndefined()
  await ui.unmount()
})

test('a phone gets no button for an app it cannot reach', async ($: any, on: any) => {
  const { clock, project } = await engine($, on, { ...ROW, nextStep: LINEAR_STEP })
  const ui = await mount($, 'mobile')
  expect(await ui.find({ key: 'open-app' })).toBeUndefined()
  expect(await ui.find({ key: 'next-step' })).toBeUndefined()
  expect(await labelOf(ui, 'verification-toggle')).toContain('When needed')
  project.row = { ...ROW, nextStep: PROJECT_STEP }
  await clock.advance(20_000)
  expect(await labelOf(ui, 'next-step')).toBe('Prepare the project')
  await ui.unmount()
})

test('a narrow window hides the text beside the switch of the verifier', async ($: any, on: any) => {
  await engine($, on, ROW)
  const wideRow = await mount($, 'desktop', 120)
  expect(await textOf(wideRow)).toContain('When needed')
  await wideRow.unmount()
  const narrowRow = await mount($, 'desktop', 48)
  expect(await textOf(narrowRow)).not.toContain('When needed')
  expect(await labelOf(narrowRow, 'verification-toggle')).toBe('Verifier: When needed')
  await narrowRow.unmount()
})

test('a press of the switch draws the row again and no reply of the chat', async ($: any, on: any) => {
  let nOfReplyDraws = 0
  on('ui.render', { component: 'AssistantMessage' }, ($: any, renderEvent: any) => {
    nOfReplyDraws += 1
    const { Text } = $.ui.resolve(renderEvent)
    return <Text>{renderEvent.props.text}</Text>
  })
  await engine($, on, ROW)
  const reply = await $.ui.mount({
    plugin: 'kulmine', component: 'AssistantMessage', surface: 'desktop', requestId: 'r1', props: { text: 'Done.' },
  })
  const row = await mount($, 'desktop')
  await row.press({ key: 'verification-toggle' })
  expect(await labelOf(row, 'verification-toggle')).toContain('Off in this session')
  expect((await reply.find({ type: 'Text' })).text).toBe('Done.')
  expect(nOfReplyDraws).toBe(1)
  await row.unmount()
  await reply.unmount()
})

for (const row of [null, 'no python3'] as const) {
  test(`no row ${row === null ? 'outside a repository' : 'where the script cannot run'}`, async ($: any, on: any) => {
    await engine($, on, row)
    const ui = await mount($, 'desktop')
    expect(await ui.find({ type: 'Button' })).toBeUndefined()
    await ui.unmount()
  })
}
