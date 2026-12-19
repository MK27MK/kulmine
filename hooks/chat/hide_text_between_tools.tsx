import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

import type { MessageIds } from '../../types'

// The chat shows one message per turn: the final reply, the one a Stop hook let through or the last one when the turn
// was interrupted or failed. Every other message of the turn (a reply a Stop hook sent back, text written between tool
// calls) stays hidden, while the turn runs and after it, by its message id.

// True while the main session's turn runs, until its final reply.
const isTurnRunning = atom({ plugin: 'kulmine', key: 'isTurnRunning' } as const, false)

// The text the model has streamed in the running turn: a block hides while the turn runs only when it is part of this
// text, so the replies of earlier turns stay on screen.
const turnText = atom({ plugin: 'kulmine', key: 'turnText' } as const, '')

// The ids of the messages drawn in the running turn, in the order they were first drawn: the last one is the final
// reply.
const turnMessages = atom({ plugin: 'kulmine', key: 'turnMessages' } as const, [] as MessageIds)

// The ids of the messages of finished turns other than their final reply.
const hiddenMessages = atom({ plugin: 'kulmine', key: 'hiddenMessages' } as const, [] as MessageIds)

// True after a Stop hook sent the reply back: the turn that completes next only hands over to the rewrite, so its last
// message is no final reply.
const wasSentBack = atom({ plugin: 'kulmine', key: 'wasSentBack' } as const, false)

const normalize = (text: string) => text.replace(/\s+/g, ' ').trim()

// The turn's last message is its final reply: hide the others, and start the next turn empty.
const endTurn = async ($: EngineInterface, finalReplyCommand: string) => {
  if (finalReplyCommand.trim()) $.process.run(['bash', '-c', finalReplyCommand]).catch(() => undefined)
  const messageIds = await read($, turnMessages)
  const earlierMessageIds = messageIds.slice(0, -1)
  if (earlierMessageIds.length) {
    await update($, hiddenMessages, hidden => [...hidden, ...earlierMessageIds].slice(-2000)).catch(() => undefined)
  }
  await update($, turnMessages, () => []).catch(() => undefined)
  await update($, turnText, () => '').catch(() => undefined)
  await update($, isTurnRunning, () => false).catch(() => undefined)
  await update($, wasSentBack, () => false).catch(() => undefined)
}

export const register: Register = (on, options) => {
  const finalReplyCommand = typeof options.finalReplyCommand === 'string' ? options.finalReplyCommand : ''
  // A session that starts or resumes is idle, even if its last turn crashed before it ended.
  on('session.start', async ($, event, next) => {
    await update($, isTurnRunning, () => false).catch(() => undefined)
    return next(event)
  })

  on('turn.start', async ($, event, next) => {
    const turnIdentity = await next(event)
    if (event.agentId === undefined) await update($, isTurnRunning, () => true).catch(() => undefined)
    return turnIdentity
  })

  // The main turn's text goes into `turnText` as it streams.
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
    return streamPosition.value
  })

  // A Stop hook that lets the reply through makes it final; one that sends it back keeps the turn running.
  on('classic.Stop', async ($, e, next) => {
    const decision = await next(e)
    if (decision.block) await update($, wasSentBack, () => true).catch(() => undefined)
    else await endTurn($, finalReplyCommand)
    return decision
  })

  // An interrupted or failed turn ends without a Stop hook letting its reply through: its last message is final.
  on('turn.complete', async ($, e, next) => {
    const answer = await next(e)
    if (e.agentId === undefined && (await read($, isTurnRunning)) && !(await read($, wasSentBack))) {
      await endTurn($, finalReplyCommand)
    }
    return answer
  })

  on('ui.render', { component: 'AssistantMessage' }, async ($, e, next) => {
    const messageText = normalize(e.props.text)
    if (!messageText) return next(e)
    const { Box } = $.ui.resolve(e)
    if ((await read($, hiddenMessages)).includes(e.requestId)) return <Box />
    if ((await read($, isTurnRunning)) && normalize(await read($, turnText)).includes(messageText)) {
      const messageIds = await read($, turnMessages)
      if (!messageIds.includes(e.requestId)) {
        await update($, turnMessages, drawn => [...drawn, e.requestId]).catch(() => undefined)
      }
      return <Box />
    }
    return next(e)
  })
}
