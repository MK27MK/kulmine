import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

import type { MessageByBlock, Rejected } from '../../types'

// Normalized texts of the replies a Stop hook blocked and sent back to the model.
const rejected = atom({ plugin: 'kulmine', key: 'hiddenReplies' } as const, [] as Rejected)

// Normalized texts of the final replies every Stop hook let through: always shown, even when an earlier rejected
// reply contains them (a rewrite often keeps one sentence of the text it replaces).
const accepted = atom({ plugin: 'kulmine', key: 'acceptedReplies' } as const, [] as Rejected)

// True while the main session's turn runs: a reply drawn then may still be sent back by the Stop judge, so it stays
// hidden until a Stop hook lets it through or the turn ends. The user reads only the reply that passed, at the cost
// of watching it stream.
const turnRunning = atom({ plugin: 'kulmine', key: 'turnRunning' } as const, false)

// The text the model has streamed in the main session's running turn: a block hides while the turn runs only when it
// is part of this text, so the replies of earlier turns stay on screen, after a resume too.
const turnText = atom({ plugin: 'kulmine', key: 'turnText' } as const, '')

// For each block both rejected and accepted, the id of the first message drawn with it: the one message that shows it.
const firstMessageByBlock = atom({ plugin: 'kulmine', key: 'firstMessageByBlock' } as const, {} as MessageByBlock)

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
  // A session that starts or resumes has no turn running, even if the last one crashed before `turn.complete`.
  on('session.start', async ($, event, next) => {
    await setTurnRunning($, false)
    return next(event)
  })

  on('turn.start', async ($, e, next) => {
    const turnIdentity = await next(e)
    if (e.agentId === undefined) {
      await update($, turnText, () => '').catch(() => undefined)
      await setTurnRunning($, true)
    }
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

  // The main turn's text goes into `turnText` as it streams, so only this turn's blocks hide while it runs. Text
  // written between tool calls asks for tools: it is an intermediate reply and stays hidden for good.
  on('turn.step', async function* ($, e, next) {
    const stream = next(e)
    let streamPosition = await stream.next()
    while (!streamPosition.done) {
      const chunk = streamPosition.value
      if (e.agentId === undefined && chunk.kind === 'text') {
        await update($, turnText, streamed => streamed + chunk.text).catch(() => undefined)
      }
      yield chunk
      streamPosition = await stream.next()
    }
    const step = streamPosition.value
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
    const { Box } = $.ui.resolve(e)
    if (isPartOf(block, await read($, accepted))) {
      // A reply sent back and then resent word for word is accepted and rejected at once: the transcript holds it
      // twice, and only the first message drawn with that text shows it.
      if (!isPartOf(block, await read($, rejected))) return next(e)
      const messageByBlock = await read($, firstMessageByBlock)
      const firstRequestId = messageByBlock[block]
      if (firstRequestId === undefined) {
        await update($, firstMessageByBlock, requestIdByBlock => ({ ...requestIdByBlock, [block]: e.requestId }))
          .catch(() => undefined)
        return next(e)
      }
      return firstRequestId === e.requestId ? next(e) : <Box />
    }
    const isFromThisTurn = (await read($, turnRunning)) && normalize(await read($, turnText)).includes(block)
    if (isFromThisTurn || isPartOf(block, await read($, rejected))) return <Box />
    return next(e)
  })
}
