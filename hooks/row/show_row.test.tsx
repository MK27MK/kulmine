import { expect, mock, test } from 'claude-code/testing'

import type { RowState } from '../../types'

const SURFACES = ['terminal', 'desktop'] as const
const SWITCH_FILE = '/data/verify/off/s1'
const SKILL_REQUEST = 'Write the verify skill.'
const NO_COMMENTS = { pages: 0, context: 0, glossary: 0 }
const VERIFIED = { choice: 'auto', hasSkill: true, isSwitchedOff: false } as const
const ROW: RowState = { verification: VERIFIED, nOfComments: NO_COMMENTS }

type Project = RowState | null | 'no python3'
type AppRun = { exitCode: number; stdout: string }

// Stands for the engine: a project whose row script answers `project.row`, prints nothing (null, no repository) or can't
// run ('no python3'), an app command that ends as `appRun`, and a prompt box that holds `draft` or, under an open
// dialog, takes no text (null). The stand-in for the script reads the switch file too.
const engine = async ($: any, on: any, row: Project, { draft = '' as string | null, appRun = { exitCode: 0, stdout: '' } as AppRun } = {}) => {
  const clock = mock.clock(on)
  const isSwitchedOff = row !== null && row !== 'no python3' && row.verification?.isSwitchedOff
  const project = { row }
  const seen = { nOfAppRuns: 0, switchFile: isSwitchedOff ? SWITCH_FILE : null, draft, toasts: [] as string[] }
  on('session.start', (_: any, start: any) => ({ cwd: start.cwd }))
  on('session.surfaces', () => ({ value: ['desktop'] }))
  on('process.hookEnv', () => ({ value: { CLAUDE_CODE_SESSION_ID: 's1', CLAUDE_PLUGIN_DATA: '/data' } }))
  on('process.run', (_: any, command: any) => {
    if (project.row === 'no python3') throw new Error(project.row)
    if (command.argv.at(-1) === '--open') {
      seen.nOfAppRuns += 1
      return { value: { ...appRun, stderr: '' } }
    }
    const verification = project.row?.verification && { ...project.row.verification, isSwitchedOff: seen.switchFile !== null }
    return { value: { exitCode: 0, stdout: project.row ? JSON.stringify({ ...project.row, verification }) : '', stderr: '' } }
  })
  on('fs.write', (_: any, file: any) => { seen.switchFile = file.path; return { value: undefined } })
  on('fs.remove', () => { seen.switchFile = null; return { value: undefined } })
  on('fs.read', (_: any, file: any) => ({ value: file.path.endsWith('/hooks/verify/skill_request.md') ? `${SKILL_REQUEST}\n` : '' }))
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

const mount = ($: any, surface: string) =>
  $.ui.mount({ plugin: 'kulmine', surface, component: 'AbovePrompt', props: { hasSurvey: false, isWorking: false } })

const labelOf = async (ui: any, key: string) => (await ui.find({ key }))?.props.label

const withComments = (nOfComments: Partial<RowState['nOfComments']>): RowState =>
  ({ ...ROW, nOfComments: { ...NO_COMMENTS, ...nOfComments } })

for (const surface of SURFACES) {
  test(`a press opens the web app (${surface})`, async ($: any, on: any) => {
    const { seen } = await engine($, on, ROW)
    const ui = await mount($, surface)
    await ui.press({ key: 'open-app' })
    expect(seen.nOfAppRuns).toBe(1)
    expect(seen.toasts).toEqual([])
    await ui.unmount()
  })

  test(`an app that does not start says why (${surface})`, async ($: any, on: any) => {
    const reason = "Could not start kulmine's web app: this machine refused a port"
    const { seen } = await engine($, on, ROW, { appRun: { exitCode: 1, stdout: `${reason}\n` } })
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

  test(`a press asks for the missing verify skill in the prompt box (${surface})`, async ($: any, on: any) => {
    const { seen } = await engine($, on, { ...ROW, verification: { ...VERIFIED, hasSkill: false } })
    const ui = await mount($, surface)
    await ui.press({ key: 'verify-skill-request' })
    await ui.press({ key: 'verify-skill-request' })
    expect(seen.draft).toBe(SKILL_REQUEST)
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
    const { seen } = await engine($, on, { ...ROW, verification: { ...VERIFIED, hasSkill: false, isSwitchedOff: true } })
    const ui = await mount($, surface)
    expect(await labelOf(ui, 'verification-toggle')).toContain('Off for this session')
    expect(await ui.find({ key: 'verify-skill-request' })).toBeUndefined()
    await ui.press({ key: 'verification-toggle' })
    expect(seen.switchFile).toBe(null)
    expect(await labelOf(ui, 'verification-toggle')).toContain('When needed')
    await ui.press({ key: 'verification-toggle' })
    expect(seen.switchFile).toBe(SWITCH_FILE)
    expect(await labelOf(ui, 'verification-toggle')).toContain('Off for this session')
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
  await engine($, on, ROW)
  const ui = await mount($, 'mobile')
  expect(await ui.find({ key: 'open-app' })).toBeUndefined()
  expect(await labelOf(ui, 'verification-toggle')).toContain('When needed')
  await ui.unmount()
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
  expect(await labelOf(row, 'verification-toggle')).toContain('Off for this session')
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
