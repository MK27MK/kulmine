import { expect, mock, test } from 'claude-code/testing'

import type { ModuleFile, ProjectSetting, RowState, SessionAnswer, SetupStep } from '../../types'

const SURFACES = ['terminal', 'desktop'] as const
const NO_COMMENTS = { pages: 0, context: 0, glossary: 0, sessions: 0 }
const ROW: RowState = { nOfComments: NO_COMMENTS, answers: [], nextStep: null, settings: [] }
const PROJECT_STEP: SetupStep = {
  key: 'project', words: 'Prepare the project', screen: '', request: '/kulmine:config project', reason: '', nOfStepsLeft: 2,
}
const LINEAR_STEP: SetupStep = {
  key: 'linear', words: 'Connect Linear', screen: '/architecture#setup/linear', request: '', reason: '', nOfStepsLeft: 1,
}
const SECURITY_PART: SetupStep = {
  key: 'security', words: 'Write SECURITY.md', screen: '', request: '/kulmine:config security',
  reason: 'login.py deals with sign-ins, passwords or payments.', nOfStepsLeft: 0,
}

const SETTINGS: ProjectSetting[] = [
  { key: 'manual_steps', name: 'Steps', option: 'adaptive', options: [{ value: 'never', label: 'Never' }, { value: 'adaptive', label: 'Adaptive' }] },
  { key: 'work_place', name: 'Work on', option: 'branch', options: [{ value: 'branch', label: 'Branch' }, { value: 'main', label: 'Main' }] },
]

const ANSWERS: SessionAnswer[] = [
  { id: 'c1', quote: 'The tests pass.', comment: 'Which ones?', answer: 'The ones of the cart.' },
  { id: 'c2', quote: 'Done.', comment: 'Say what.', answer: 'A reply now names its result.' },
]
const REPLIES = ['First reply.', 'I look at the cart.', 'The cart takes a coupon.']

type Project = RowState | null | 'no python3'
type CommandEnd = { exitCode: number; stdout: string; stderr?: string }

// Stands for the engine: a project whose row script answers `project.row`, prints nothing (null, no repository) or can't
// run ('no python3'), a `kulmine` command that ends as `commandEnd`, and a prompt box that holds `draft` or, under an open
// dialog, takes no text (null). The transcript holds `REPLIES`, a turn's request streams the one at its index, and the user selected `selected`. After a click in a terminal the keyboard stays in the prompt box (`isPromptFocused`),
// where a pane takes it while the box is empty. The stand-in for the script leaves out the skipped steps.
const engine = async ($: any, on: any, row: Project, { draft = '' as string | null, commandEnd = { exitCode: 0, stdout: '' } as CommandEnd, laterStep = null as SetupStep | null, selected = '', isPromptFocused = false } = {}) => {
  const clock = mock.clock(on)
  const project = { row, disabledModules: [] as ModuleFile[] }
  const seen = { commands: [] as string[], draft, toasts: [] as string[], comments: [] as string[], openPane: '' }
  const skippedKeys = new Set<string>()
  on('session.start', (_: any, start: any) => ({ cwd: start.cwd }))
  on('session.surfaces', () => ({ value: ['desktop'] }))
  on('process.hookEnv', () => ({ value: { CLAUDE_CODE_SESSION_ID: 's1', CLAUDE_PLUGIN_DATA: '/data' } }))
  on('process.run', (_: any, command: any) => {
    if (project.row === 'no python3') throw new Error(project.row)
    const [, script, ...commandWords] = command.argv
    if (script.endsWith('/bin/kulmine')) {
      seen.commands.push(commandWords.join(' '))
      const [commandName, change, stepKey] = commandWords
      if (commandEnd.exitCode === 0 && commandName === 'settings' && project.row) {
        project.row = { ...project.row, settings: project.row.settings.map(setting => setting.key === change ? { ...setting, option: stepKey } : setting) }
      }
      if (commandEnd.exitCode === 0 && change === 'skip') skippedKeys.add(stepKey)
      if (commandEnd.exitCode === 0 && change === 'restore') skippedKeys.delete(stepKey)
      return { value: { stderr: '', ...commandEnd } }
    }
    if (script.endsWith('/app/session_comments.py')) {
      seen.comments.push([command.init.env.CLAUDE_CODE_SESSION_ID, ...commandWords, command.init.stdin].filter(Boolean).join(' '))
      if (commandEnd.exitCode === 0 && project.row && commandWords[0] === 'mark-read') {
        project.row = { ...project.row, answers: project.row.answers.filter(answer => answer.id !== commandWords[1]) }
      }
      return { value: { stderr: '', ...commandEnd } }
    }
    const nextStep = [project.row?.nextStep, laterStep].find(step => step && !skippedKeys.has(step.key)) ?? null
    const interfaceState = { disabledModules: project.disabledModules, row: project.row && { ...project.row, nextStep } }
    return { value: { exitCode: 0, stdout: JSON.stringify(interfaceState), stderr: '' } }
  })
  on('ui.selection', () => ({ value: selected ? { text: selected, requestId: 'r1' } : undefined }))
  on('ui.focus', { plugin: '*' }, (_: any, move: any) => {
    const holdsKeyboard = move.requestId === seen.openPane ? !seen.draft : !isPromptFocused
    return holdsKeyboard ? {} : { deny: 'the site holds no keyboard' }
  })
  on('ui.open', (_: any, pane: any) => { seen.openPane = pane.id; return { value: { isPlaced: true } } })
  on('ui.close', () => { seen.openPane = ''; return { value: undefined } })
  on('session.messages', () => ({
    value: ['Add a coupon', ...REPLIES].map((text, position) => ({ role: position ? 'assistant' : 'user', text, toolUses: [] })),
  }))
  on('turn.start', (_: any, turn: any) => ({ turnId: turn.turnId }))
  on('turn.complete', () => ({ text: '' }))
  on('turn.step', async function* (_: any, request: any) {
    const text = REPLIES[request.index] ?? ''
    yield { kind: 'text', index: 0, text }
    return { turnId: request.turnId, index: request.index, answer: text, toolUses: [], stopReason: 'end_turn', usage: null }
  })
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
    expect(seen.commands).toEqual(['open architecture#setup/linear --open'])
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

  test(`a pick in a menu changes the project's choice (${surface})`, async ($: any, on: any) => {
    const { seen } = await engine($, on, { ...ROW, settings: SETTINGS })
    const ui = await mount($, surface)
    const choices = async () => Promise.all(SETTINGS.map(async ({ key }) => {
      const { label, value } = (await ui.find({ key })).props
      return [label, value]
    }))
    expect(await choices()).toEqual([['Steps', 'adaptive'], ['Work on', 'branch']])
    await ui.select({ key: 'work_place', value: 'main' })
    expect(await choices()).toEqual([['Steps', 'adaptive'], ['Work on', 'main']])
    expect(seen.commands).toEqual(['settings work_place main'])
    expect(seen.toasts).toEqual(['Work on: Main, from your next message'])
    await ui.unmount()
  })

  test(`a pick that can't be saved goes back and says why (${surface})`, async ($: any, on: any) => {
    const { seen } = await engine($, on, { ...ROW, settings: SETTINGS }, { commandEnd: { exitCode: 1, stdout: '', stderr: 'kulmine settings: no\n' } })
    const ui = await mount($, surface)
    await ui.select({ key: 'work_place', value: 'main' })
    expect((await ui.find({ key: 'work_place' })).props.value).toBe('branch')
    expect(seen.toasts).toEqual(['kulmine settings: no'])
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

}

for (const surface of SURFACES) {
  test(`a comment on an earlier reply is saved without a message to the agent (${surface})`, async ($: any, on: any) => {
    const { seen } = await engine($, on, ROW)
    const ui = await mount($, surface)
    await ui.press({ key: 'comment' })
    expect((await ui.find({ key: 'comment-field' })).text).toContain('On the reply: The cart takes a coupon.')
    for (const _ of REPLIES) await ui.press({ key: 'earlier-reply' })
    expect(seen.toasts).toEqual(['This is the first reply'])
    await ui.input({ key: 'comment-text', text: '  ' })
    expect(seen.comments).toEqual([])
    await ui.input({ key: 'comment-text', text: 'Too vague.' })
    expect(seen.comments).toEqual(['s1 add {"quote":"First reply.","text":"Too vague."}'])
    expect(await ui.find({ key: 'comment-field' })).toBeUndefined()
    expect(seen.draft).toBe('')
    await ui.unmount()
  })

  test(`a comment is on the selected passage (${surface})`, async ($: any, on: any) => {
    const { seen } = await engine($, on, ROW, { selected: 'takes a coupon' })
    const ui = await mount($, surface)
    await ui.press({ key: 'comment' })
    expect((await ui.find({ key: 'comment-field' })).text).toContain('On your selection: takes a coupon')
    await ui.input({ key: 'comment-text', text: 'One alone?' })
    await ui.press({ key: 'comment' })
    await ui.press({ key: 'earlier-reply' })
    await ui.input({ key: 'comment-text', text: 'Good.' })
    expect(seen.comments).toEqual([
      's1 add {"quote":"takes a coupon","text":"One alone?"}',
      's1 add {"quote":"The cart takes a coupon.","text":"Good."}',
    ])
    await ui.unmount()
  })

  test(`a comment that can't be saved stays in the field and says why (${surface})`, async ($: any, on: any) => {
    const { seen } = await engine($, on, ROW, { commandEnd: { exitCode: 1, stdout: '', stderr: 'kulmine: no space left\n' } })
    const ui = await mount($, surface)
    await ui.press({ key: 'comment' })
    await ui.input({ key: 'comment-text', text: 'Too vague.' })
    expect(seen.toasts).toEqual(['kulmine: no space left'])
    expect((await ui.find({ key: 'comment-text' })).props.value).toBe('Too vague.')
    await ui.press({ key: 'cancel-comment' })
    expect(await ui.find({ key: 'comment-field' })).toBeUndefined()
    await ui.unmount()
  })

  test(`the user reads the answers one at a time (${surface})`, async ($: any, on: any) => {
    const { seen } = await engine($, on, { ...ROW, answers: ANSWERS })
    const ui = await mount($, surface)
    expect(await labelOf(ui, 'read-answers')).toBe('Read 2 answers')
    expect(await ui.find({ key: 'answer' })).toBeUndefined()
    await ui.press({ key: 'read-answers' })
    const firstAnswer = (await ui.find({ key: 'answer' })).text
    for (const words of ['The tests pass.', 'Which ones?', 'The ones of the cart.']) expect(firstAnswer).toContain(words)
    await ui.press({ key: 'mark-read' })
    expect(await labelOf(ui, 'read-answers')).toBe('Read 1 answer')
    expect((await ui.find({ key: 'answer' })).text).toContain('A reply now names its result.')
    await ui.press({ key: 'mark-read' })
    expect(await ui.find({ key: 'read-answers' })).toBeUndefined()
    expect(await ui.find({ key: 'answer' })).toBeUndefined()
    expect(seen.comments).toEqual(['s1 mark-read c1', 's1 mark-read c2'])
    await ui.unmount()
  })
}

for (const draft of ['', 'Now the footer']) {
  test(`after a click in a terminal the field is in a pane (prompt box: "${draft}")`, async ($: any, on: any) => {
    const { seen } = await engine($, on, ROW, { isPromptFocused: true, draft })
    const ui = await mount($, 'terminal')
    await ui.press({ key: 'comment' })
    expect(await ui.find({ key: 'comment-field' })).toBeUndefined()
    expect(seen.toasts).toEqual(draft ? ['Click the field to write your comment'] : [])
    const pane = await $.ui.mount({
      plugin: 'kulmine', component: 'Pane', surface: 'terminal', requestId: seen.openPane,
      props: { title: 'Comment', isFocused: true, bodyColumns: 60, placement: 'dock', scroll: { offset: 0, bodyRows: 20 }, view: {} },
    })
    await pane.input({ key: 'comment-text', text: 'Which coupon?' })
    expect(seen.comments).toEqual(['s1 add {"quote":"The cart takes a coupon.","text":"Which coupon?"}'])
    expect([seen.openPane, seen.draft]).toEqual(['', draft])
    await pane.unmount()
    await ui.unmount()
  })
}

test('a comment skips the texts the chat hides, while the turn runs and after it', async ($: any, on: any) => {
  const { seen } = await engine($, on, ROW)
  const ui = await mount($, 'desktop')
  const commentedReply = async () => {
    await ui.press({ key: 'comment' })
    return (await ui.find({ key: 'comment-field' })).text
  }
  await $.turn.start({ turnId: 'turn', text: 'go' })
  for (const index of [1, 2]) {
    for await (const _ of $.turn.step({ turnId: 'turn', index, model: 'opus', messageCount: 1 })) void _
  }
  expect(await commentedReply()).toContain('First reply.')
  await $.turn.complete({ turnId: 'turn', reason: 'answer', answer: REPLIES[2], durationMs: 1 })
  expect(await commentedReply()).toContain('The cart takes a coupon.')
  await ui.press({ key: 'earlier-reply' })
  expect((await ui.find({ key: 'comment-field' })).text).toContain('First reply.')
  expect(seen.toasts).toEqual([])
  await ui.unmount()
})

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

test('a module the project disables leaves an open session with the next refresh, and comes back', async ($: any, on: any) => {
  const { clock, project } = await engine($, on, { ...withComments({ pages: 1 }), nextStep: LINEAR_STEP })
  const ui = await mount($, 'desktop')
  const shownKeys = async () => {
    const keys = ['open-app', 'next-step', 'answer-comments', 'comment']
    const buttons = await Promise.all(keys.map(key => ui.find({ key })))
    return keys.filter((_, position) => buttons[position])
  }
  const disable = async (...files: ModuleFile[]) => {
    project.disabledModules = files
    await clock.advance(20_000)
  }
  await disable('hooks/row/show_row.tsx')
  expect(await shownKeys()).toEqual(['comment'])
  await disable('hooks/row/comment_on_reply.tsx')
  expect(await shownKeys()).toEqual(['open-app', 'next-step', 'answer-comments'])
  await disable()
  expect(await shownKeys()).toEqual(['open-app', 'next-step', 'answer-comments', 'comment'])
  await ui.unmount()
})

test('the chat shows every text while the project has the module that hides them disabled', async ($: any, on: any) => {
  on('ui.render', { component: 'AssistantMessage' }, ($: any, reply: any) => {
    const { Text } = $.ui.resolve(reply)
    return <Text>{reply.props.text}</Text>
  })
  const { clock, project } = await engine($, on, ROW)
  await $.turn.start({ turnId: 'turn', text: 'go' })
  for (const index of [1, 2]) {
    for await (const _ of $.turn.step({ turnId: 'turn', index, model: 'opus', messageCount: 1 })) void _
  }
  await $.turn.complete({ turnId: 'turn', reason: 'answer', answer: REPLIES[2], durationMs: 1 })
  const textBetweenTools = await $.ui.mount({
    plugin: 'kulmine', component: 'AssistantMessage', surface: 'desktop', requestId: 'm1', props: { text: REPLIES[1], isFirstOfReply: true },
  })
  const isShown = async () => (await textBetweenTools.findAll({ type: 'Text' })).length > 0
  expect(await isShown()).toBe(false)
  project.disabledModules = ['hooks/chat/hide_text_between_tools.tsx']
  await clock.advance(20_000)
  expect(await isShown()).toBe(true)
  project.disabledModules = []
  await clock.advance(20_000)
  expect(await isShown()).toBe(false)
  await textBetweenTools.unmount()
})

test('a phone gets no button for an app it cannot reach', async ($: any, on: any) => {
  const { clock, project, seen } = await engine($, on, { ...ROW, nextStep: LINEAR_STEP })
  const ui = await mount($, 'mobile')
  expect(await ui.find({ key: 'open-app' })).toBeUndefined()
  expect(await ui.find({ key: 'next-step' })).toBeUndefined()
  project.row = { ...ROW, nextStep: PROJECT_STEP }
  await clock.advance(20_000)
  expect(await labelOf(ui, 'next-step')).toBe('Prepare the project')
  expect(seen.commands).toEqual([])
  await ui.unmount()
})

test('a press on the row draws the row again and no reply of the chat', async ($: any, on: any) => {
  let nOfReplyDraws = 0
  on('ui.render', { component: 'AssistantMessage' }, ($: any, renderEvent: any) => {
    nOfReplyDraws += 1
    const { Text } = $.ui.resolve(renderEvent)
    return <Text>{renderEvent.props.text}</Text>
  })
  await engine($, on, { ...ROW, nextStep: PROJECT_STEP })
  const reply = await $.ui.mount({
    plugin: 'kulmine', component: 'AssistantMessage', surface: 'desktop', requestId: 'r1', props: { text: 'Done.' },
  })
  const row = await mount($, 'desktop')
  await row.press({ key: 'skip-step' })
  expect(await textOf(row)).toContain('Skipped: Prepare the project')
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
