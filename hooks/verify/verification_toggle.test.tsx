import { expect, test } from 'claude-code/testing'

const SURFACES = ['terminal', 'desktop'] as const
const SWITCH_FILE = '/data/verify/off/s1'
const REQUEST = 'Write the verify skill.'
const ON = { choice: 'auto', hasSkill: true, isSwitchedOff: false }

type Verification = typeof ON

// Stands for the engine: a project whose hook script answers `verification`, prints nothing (null, verification is off
// there) or can't run ('no python3'), and a prompt box that holds `draft` or, under an open dialog, takes no text (null).
// Returns the commands the row ran, the switch file, the text of the prompt box and the toasts.
const engine = (on: any, verification: Verification | null | 'no python3', draft: string | null = '') => {
  const isSwitchedOff = verification !== null && verification !== 'no python3' && verification.isSwitchedOff
  const seen = {
    commands: [] as string[][], switchFile: isSwitchedOff ? SWITCH_FILE : null, draft, toasts: [] as string[],
  }
  on('process.hookEnv', () => ({ value: { CLAUDE_CODE_SESSION_ID: 's1', CLAUDE_PLUGIN_DATA: '/data' } }))
  on('process.run', (_: any, e: any) => {
    if (verification === 'no python3') throw new Error(verification)
    seen.commands.push(e.argv)
    return { value: { exitCode: 0, stdout: verification ? JSON.stringify(verification) : '', stderr: '' } }
  })
  on('fs.write', (_: any, e: any) => { seen.switchFile = e.path; return { value: undefined } })
  on('fs.remove', () => { seen.switchFile = null; return { value: undefined } })
  on('fs.read', (_: any, e: any) => ({ value: e.path.endsWith('/hooks/verify/skill_request.md') ? `${REQUEST}\n` : '' }))
  on('prompt.read', () => ({ value: { text: seen.draft ?? '', cursor: seen.draft?.length ?? 0 } }))
  on('prompt.fill', (_: any, e: any) => {
    if (seen.draft === null) return { isFilled: false }
    seen.draft = e.mode === 'append' ? seen.draft + e.text : e.text
    return { isFilled: true, text: seen.draft, cursor: seen.draft.length }
  })
  on('ui.toast', (_: any, toast: any) => { seen.toasts.push(toast.text); return { value: undefined } })
  return seen
}

const mount = ($: any, surface: string, isWorking = false) =>
  $.ui.mount({ plugin: 'kulmine', surface, component: 'AbovePrompt', props: { hasSurvey: false, isWorking } })

const shown = async (ui: any) => ({
  text: (await ui.findAll({ type: 'Text' })).map((text: any) => text.text).join(' '),
  switchLabel: (await ui.find({ key: 'verification-toggle' }))?.props.label,
  hasSkillButton: (await ui.find({ key: 'verify-skill-request' })) !== undefined,
})

for (const surface of SURFACES) {
  test(`the row says which changes the project verifies (${surface})`, async ($: any, on: any) => {
    engine(on, ON)
    const ui = await mount($, surface)
    expect((await shown(ui)).text).toContain('uses the changes that need it before the turn ends')
    await ui.unmount()
  })

  test(`the row of a project that verifies always names every change (${surface})`, async ($: any, on: any) => {
    engine(on, { ...ON, choice: 'always' })
    const ui = await mount($, surface)
    expect((await shown(ui)).text).toContain('uses every code change before the turn ends')
    await ui.unmount()
  })

  test(`a project that turned verification off has no row (${surface})`, async ($: any, on: any) => {
    engine(on, null)
    const ui = await mount($, surface)
    expect(await ui.find({ type: 'Button' })).toBeUndefined()
    await ui.unmount()
  })

  test(`a press asks for the missing verify skill in the prompt box (${surface})`, async ($: any, on: any) => {
    const seen = engine(on, { ...ON, hasSkill: false })
    const ui = await mount($, surface)
    await ui.press({ key: 'verify-skill-request' })
    expect(seen.draft).toBe(REQUEST)
    await ui.press({ key: 'verify-skill-request' })
    expect(seen.draft).toBe(REQUEST)
    await ui.unmount()
  })

  test(`the request for the skill follows the user's draft (${surface})`, async ($: any, on: any) => {
    const seen = engine(on, { ...ON, hasSkill: false }, 'Fix the cart')
    const ui = await mount($, surface)
    await ui.press({ key: 'verify-skill-request' })
    expect(seen.draft).toBe(`Fix the cart\n\n${REQUEST}`)
    await ui.unmount()
  })

  test(`a prompt box that takes no text is told (${surface})`, async ($: any, on: any) => {
    const seen = engine(on, { ...ON, hasSkill: false }, null)
    const ui = await mount($, surface)
    await ui.press({ key: 'verify-skill-request' })
    expect(seen.toasts).toEqual([expect.stringContaining('press again')])
    await ui.unmount()
  })

  test(`the skill is suggested only while it is missing and verification is on (${surface})`, async ($: any, on: any) => {
    engine(on, ON)
    const ui = await mount($, surface)
    expect((await shown(ui)).hasSkillButton).toBe(false)
    await ui.unmount()
  })

  test(`a resumed session keeps verification off until a press (${surface})`, async ($: any, on: any) => {
    const seen = engine(on, { ...ON, hasSkill: false, isSwitchedOff: true })
    const ui = await mount($, surface)
    expect((await shown(ui)).text).toContain('off for this session')
    expect((await shown(ui)).hasSkillButton).toBe(false)
    await ui.press({ key: 'verification-toggle' })
    expect(seen.switchFile).toBe(null)
    expect((await shown(ui)).text).toContain('uses the changes that need it')
    await ui.press({ key: 'verification-toggle' })
    expect(seen.switchFile).toBe(SWITCH_FILE)
    expect((await shown(ui)).text).toContain('off for this session')
    await ui.unmount()
  })
}

test('the row follows the project as each turn starts and ends', async ($: any, on: any) => {
  const verification = { ...ON, hasSkill: false }
  const seen = engine(on, verification)
  const hasSkillButton = async (isWorking: boolean) => {
    const ui = await mount($, 'desktop', isWorking)
    const { hasSkillButton } = await shown(ui)
    await ui.unmount()
    return hasSkillButton
  }
  expect(await hasSkillButton(false)).toBe(true)
  expect(await hasSkillButton(true)).toBe(true)
  verification.hasSkill = true
  expect(await hasSkillButton(true)).toBe(true)
  expect(await hasSkillButton(false)).toBe(false)
  expect(seen.commands.map(command => command.slice(-2))).toEqual(Array(3).fill(['verify/require_verification.py', 'row']))
})

test('a press of the switch draws the row again and no reply of the chat', async ($: any, on: any) => {
  engine(on, ON)
  let nOfReplyDraws = 0
  on('ui.render', { component: 'AssistantMessage' }, ($: any, renderEvent: any) => {
    nOfReplyDraws += 1
    const { Text } = $.ui.resolve(renderEvent)
    return <Text>{renderEvent.props.text}</Text>
  })
  const reply = await $.ui.mount({
    plugin: 'kulmine', component: 'AssistantMessage', surface: 'desktop', requestId: 'r1', props: { text: 'Done.' },
  })
  const row = await mount($, 'desktop')
  await row.press({ key: 'verification-toggle' })
  expect((await shown(row)).switchLabel).toBe('Verification off')
  expect((await reply.find({ type: 'Text' })).text).toBe('Done.')
  expect(nOfReplyDraws).toBe(1)
  await row.unmount()
  await reply.unmount()
})

test('no row where the script cannot run', async ($: any, on: any) => {
  engine(on, 'no python3')
  const ui = await mount($, 'desktop')
  expect(await ui.find({ type: 'Button' })).toBeUndefined()
  await ui.unmount()
})
