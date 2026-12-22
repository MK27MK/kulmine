import { expect, test } from 'claude-code/testing'

const SENT_BACK = 'A long report with **every** detail.'
const FINAL = 'Done.'
const SURFACES = ['terminal', 'desktop'] as const

// Stands for the engine: a model that streams the queued replies, and a Stop hook that sends back the queued reasons.
const engine = (on: any, replies: string[], stopReasons: (string | undefined)[]) => {
  on('session.start', (_: any, e: any) => ({ cwd: e.cwd }))
  on('turn.start', (_: any, e: any) => ({ turnId: e.turnId }))
  on('turn.complete', () => ({ text: '' }))
  on('turn.step', async function* (_: any, e: any) {
    const answer = replies.shift() ?? ''
    const middle = Math.ceil(answer.length / 2)
    yield { kind: 'text', index: 0, text: answer.slice(0, middle) }
    yield { kind: 'text', index: 0, text: answer.slice(middle) }
    return { turnId: e.turnId, index: e.index, answer, toolUses: [], stopReason: 'end_turn', usage: null }
  })
  on('classic.Stop', () => {
    const block = stopReasons.shift()
    return block ? { block } : {}
  })
  on('ui.render', ($: any, e: any) => {
    const { Text } = $.ui.resolve(e)
    return <Text>{e.props.text}</Text>
  })
}

const step = async ($: any, index: number) => {
  const stream = $.turn.step({ turnId: 'turn', index, model: 'opus', messageCount: 1 })
  for await (const _ of stream) void _
}

const isShown = async ($: any, surface: string, requestId: string, text: string) => {
  const ui = await $.ui.mount({
    plugin: 'kulmine', component: 'AssistantMessage', surface, requestId, props: { text, isFirstOfReply: true },
  })
  const drawn = await ui.findAll({ type: 'Text' })
  await ui.unmount()
  return drawn.length > 0
}

for (const surface of SURFACES) {
  for (const isDrawnDuringTurn of [true, false]) {
    test(`a reply sent back stays hidden (${surface}, drawn during the turn: ${isDrawnDuringTurn})`, async ($: any, on: any) => {
      engine(on, [SENT_BACK, FINAL], ['too long', undefined])
      await $.turn.start({ turnId: 'turn', text: 'go' })
      await step($, 0)
      if (isDrawnDuringTurn) expect(await isShown($, surface, 'first', SENT_BACK)).toBe(false)
      await $.classic.Stop({ stop_hook_active: false })
      await step($, 1)
      await $.classic.Stop({ stop_hook_active: true })

      expect(await isShown($, surface, 'first', SENT_BACK)).toBe(false)
      expect(await isShown($, surface, 'second', FINAL)).toBe(true)
    })
  }
}

test('a reply resent unchanged shows once', async ($: any, on: any) => {
  engine(on, [FINAL, FINAL], ['again', undefined])
  await $.turn.start({ turnId: 'turn', text: 'go' })
  await step($, 0)
  await isShown($, 'desktop', 'first', FINAL)
  await $.classic.Stop({ stop_hook_active: false })
  await step($, 1)
  await isShown($, 'desktop', 'second', FINAL)
  await $.classic.Stop({ stop_hook_active: true })

  expect(await isShown($, 'desktop', 'first', FINAL)).toBe(false)
  expect(await isShown($, 'desktop', 'second', FINAL)).toBe(true)
})

test('an interrupted rewrite shows what was written last', async ($: any, on: any) => {
  engine(on, [SENT_BACK, FINAL], ['too long'])
  await $.turn.start({ turnId: 'turn', text: 'go' })
  await step($, 0)
  await $.classic.Stop({ stop_hook_active: false })
  await step($, 1)
  await $.turn.complete({ turnId: 'turn', reason: 'aborted', answer: FINAL, durationMs: 1 })

  expect(await isShown($, 'desktop', 'first', SENT_BACK)).toBe(false)
  expect(await isShown($, 'desktop', 'second', FINAL)).toBe(true)
})

test('a reply of an earlier turn stays on screen while a turn runs', async ($: any, on: any) => {
  engine(on, [FINAL], [])
  await $.turn.start({ turnId: 'turn', text: 'go' })
  await step($, 0)

  expect(await isShown($, 'desktop', 'old', 'An answer from last week.')).toBe(true)
})
