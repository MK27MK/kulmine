import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

import type { Rejected } from '../../types'

// Normalized texts of the replies a Stop hook blocked and sent back to the model.
const rejected = atom({ plugin: 'kulmine', key: 'hiddenReplies' } as const, [] as Rejected)

// Normalized texts of the final replies every Stop hook let through: always shown, even when an earlier rejected
// reply contains them (a rewrite often keeps one sentence of the text it replaces).
const accepted = atom({ plugin: 'kulmine', key: 'acceptedReplies' } as const, [] as Rejected)

// True while the main session's turn runs: a reply drawn then may still be sent back by the Stop judge, so it stays
// hidden until a Stop hook lets it through or the turn ends. The user reads only the reply that passed, at the cost
// of watching it stream.
const turnRunning = atom({ plugin: 'kulmine', key: 'turnRunning' } as const, false)

const normalize = (text: string) => text.replace(/\s+/g, ' ').trim()

const remember = ($: EngineInterface, text: string) =>
  update($, rejected, list => [...list.slice(-199), normalize(text)]).catch(() => undefined)

const keep = ($: EngineInterface, text: string) =>
  update($, accepted, list => [...list.slice(-199), normalize(text)]).catch(() => undefined)

const setTurnRunning = ($: EngineInterface, isRunning: boolean) =>
  update($, turnRunning, () => isRunning).catch(() => undefined)

// A block is one paragraph or list of a reply: it belongs to a reply when the reply's text contains it.
const isPartOf = (block: string, replies: Rejected) => replies.some(reply => reply === block || reply.includes(block))

export const register: Register = on => {
  on('turn.start', async ($, e, next) => {
    const turnIdentity = await next(e)
    if (e.agentId === undefined) await setTurnRunning($, true)
    return turnIdentity
  })

  // The turn has ended, answered, interrupted or failed: its last reply is final, accepted by the judge or not.
  on('turn.complete', async ($, e, next) => {
    const answer = await next(e)
    if (e.agentId === undefined) {
      if (answer.text?.trim()) await keep($, answer.text)
      await setTurnRunning($, false)
    }
    return answer
  })

  // Text written between tool calls: the step asks for tools, so it is an intermediate reply.
  on('turn.step', async function* ($, e, next) {
    const step = yield* next(e)
    if (step.answer.trim() && step.toolUses.length > 0) await remember($, step.answer)
    return step
  })

  // The reply a Stop hook sent back, or the one it let through.
  on('classic.Stop', async ($, e, next) => {
    const decision = await next(e)
    const text = e.last_assistant_message
    if (text) await (decision.block ? remember($, text) : keep($, text))
    return decision
  })

  on('ui.render', { component: 'AssistantMessage' }, async ($, e, next) => {
    const block = normalize(e.props.text)
    if (!block) return next(e)
    if (isPartOf(block, await read($, accepted))) return next(e)
    if ((await read($, turnRunning)) || isPartOf(block, await read($, rejected))) {
      const { Box } = $.ui.resolve(e)
      return <Box />
    }
    return next(e)
  })
}
