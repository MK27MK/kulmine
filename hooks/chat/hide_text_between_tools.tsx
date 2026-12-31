import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

import type { MessageIds, Replies } from '../../types'
import { isModuleDisabled } from '../row/disabled_modules'

// The chat shows one reply per turn: the final one, which a Stop hook let through or which came last when the turn was
// interrupted or failed. Every other text of the turn (a reply a Stop hook sent back, text written between tool calls)
// stays hidden, while the turn runs and after it. The final reply is the last one the model streamed, not the last one
// drawn: the app may draw a message only after the turn has ended. While the project has the module disabled, every text shows and
// the user's command stays still, and the module goes on recording, so the choice reaches the earlier turns both ways.

const THIS_MODULE = 'hooks/chat/hide_text_between_tools.tsx'

// True while the main session's turn runs, until its final reply.
const isTurnRunning = atom({ plugin: 'kulmine', key: 'isTurnRunning' } as const, false)

// The running turn's replies in the order the model streamed them, one per model request that wrote text, each a list of
// its text blocks.
const turnReplies = atom({ plugin: 'kulmine', key: 'turnReplies' } as const, [] as Replies)

// The fingerprints of the text blocks of finished turns other than their final reply. Kept with the transcript, so a
// resumed session still hides them.
const hiddenReplies = atom({ plugin: 'kulmine', key: 'hiddenReplies' } as const, [] as string[])

// The ids of the earlier copies of a final reply that was resent unchanged.
const hiddenMessages = atom({ plugin: 'kulmine', key: 'hiddenMessages' } as const, [] as MessageIds)

// True after a Stop hook sent the reply back: the turn that completes next only hands over to the rewrite, so its last
// message is no final reply.
const wasSentBack = atom({ plugin: 'kulmine', key: 'wasSentBack' } as const, false)

const MAX_HIDDEN = 2000
// How far back `readShownReplies` looks: a long session costs more to read.
const MAX_MESSAGES = 1000

// A complete block drawn while the turn runs. The list of them, in drawing order, tells apart two messages with the same
// text, when the agent resends a reply unchanged. It is a plain variable because the engine refuses state writes while
// drawing.
type DrawnReply = { messageId: string; block: string }

const normalize = (text: string) => text.replace(/\s+/g, ' ').trim()

// A short stand-in for a block's text (cyrb53, 53 bits), so the state stays small.
const fingerprint = (text: string) => {
  let high = 0xdeadbeef
  let low = 0x41c6ce57
  for (const character of normalize(text)) {
    const code = character.codePointAt(0) ?? 0
    high = Math.imul(high ^ code, 2654435761)
    low = Math.imul(low ^ code, 1597334677)
  }
  high = Math.imul(high ^ (high >>> 16), 2246822507) ^ Math.imul(low ^ (low >>> 13), 3266489909)
  low = Math.imul(low ^ (low >>> 16), 2246822507) ^ Math.imul(high ^ (high >>> 13), 3266489909)
  return (4294967296 * (2097151 & low) + (high >>> 0)).toString(36)
}

async function clearTurn($: EngineInterface) {
  await update($, turnReplies, () => []).catch(() => undefined)
  await update($, wasSentBack, () => false).catch(() => undefined)
}

// Also as a session starts or resumes: it is idle, even if its last turn crashed before it ended.
export async function markIdle($: EngineInterface) {
  await update($, isTurnRunning, () => false).catch(() => undefined)
  await clearTurn($)
}

// The last replies the chat shows, newest first, each once: a turn's own hidden texts stay out, also while it runs.
export async function readShownReplies($: EngineInterface): Promise<string[]> {
  const messages = await $.session.messages({ last: MAX_MESSAGES })
  if (!Array.isArray(messages)) return []
  const isDisabled = await isModuleDisabled($, THIS_MODULE)
  const hiddenBlocks = isDisabled ? [] : await read($, hiddenReplies)
  const runningBlocks = !isDisabled && (await read($, isTurnRunning)) ? (await read($, turnReplies)).flat().map(fingerprint) : []
  const shownReplies = messages
    .filter(({ role, text }) => role === 'assistant' && normalize(text))
    .map(({ text }) => text.trim())
    .filter(text => ![...hiddenBlocks, ...runningBlocks].includes(fingerprint(text)))
  return [...new Set(shownReplies.reverse())]
}

// The turn's last streamed reply is its final one: hide the others, and start the next turn empty.
const endTurn = async ($: EngineInterface, finalReplyCommand: string, drawn: DrawnReply[]) => {
  if (finalReplyCommand.trim() && !(await isModuleDisabled($, THIS_MODULE))) $.process.run(['bash', '-c', finalReplyCommand]).catch(() => undefined)
  const replies = (await read($, turnReplies)).map(blocks => blocks.map(fingerprint))
  const finalBlocks = replies.at(-1) ?? []
  const earlierBlocks = replies.slice(0, -1).flat().filter(block => !finalBlocks.includes(block))
  const earlierCopies = drawn
    .filter(({ block }, position) => finalBlocks.includes(block) && drawn.slice(position + 1).some(later => later.block === block))
    .map(({ messageId }) => messageId)
  if (replies.length) {
    await update(
      $,
      hiddenReplies,
      hidden => [...hidden.filter(block => !finalBlocks.includes(block)), ...earlierBlocks].slice(-MAX_HIDDEN),
      { lasts: 'transcript' },
    ).catch(() => undefined)
  }
  if (earlierCopies.length) {
    await update($, hiddenMessages, hidden => [...hidden, ...earlierCopies].slice(-MAX_HIDDEN), {
      lasts: 'transcript',
    }).catch(() => undefined)
  }
  drawn.length = 0
  await markIdle($)
}

export const register: Register = (on, options) => {
  const finalReplyCommand = typeof options.finalReplyCommand === 'string' ? options.finalReplyCommand : ''
  const drawnReplies: DrawnReply[] = []

  on('turn.start', async ($, event, next) => {
    const turnIdentity = await next(event)
    if (event.agentId === undefined) await update($, isTurnRunning, () => true).catch(() => undefined)
    return turnIdentity
  })

  // The main turn's text goes into `turnReplies` as it streams, block by block.
  on('turn.step', async function* ($, e, next) {
    const stream = next(e)
    const blocksByIndex = new Map<number, string>()
    let streamPosition = await stream.next()
    while (!streamPosition.done) {
      const chunk = streamPosition.value
      if (e.agentId === undefined && chunk.kind === 'text') {
        const isFirstText = blocksByIndex.size === 0
        blocksByIndex.set(chunk.index, (blocksByIndex.get(chunk.index) ?? '') + chunk.text)
        const blocks = [...blocksByIndex.values()]
        await update($, turnReplies, replies => [...(isFirstText ? replies : replies.slice(0, -1)), blocks]).catch(
          () => undefined,
        )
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
    else await endTurn($, finalReplyCommand, drawnReplies)
    return decision
  })

  // An interrupted or failed turn ends without a Stop hook letting its reply through: its last message is final.
  // A turn whose answer a Stop hook sent back goes on with the rewrite.
  on('turn.complete', async ($, e, next) => {
    const answer = await next(e)
    const isHandingOver = e.reason === 'answer' && (await read($, wasSentBack))
    if (e.agentId === undefined && (await read($, isTurnRunning)) && !isHandingOver) {
      await endTurn($, finalReplyCommand, drawnReplies)
    }
    return answer
  })

  on('ui.render', { component: 'AssistantMessage' }, async ($, e, next) => {
    const messageText = normalize(e.props.text)
    if (!messageText || (await isModuleDisabled($, THIS_MODULE))) return next(e)
    const { Box } = $.ui.resolve(e)
    if ((await read($, hiddenMessages)).includes(e.requestId)) return <Box />
    const block = fingerprint(messageText)
    if (await read($, isTurnRunning)) {
      const streamedBlocks = (await read($, turnReplies)).flat().map(normalize)
      if (streamedBlocks.includes(messageText)) {
        const isRecorded = drawnReplies.some(({ messageId }) => messageId === e.requestId)
        if (!isRecorded) drawnReplies.push({ messageId: e.requestId, block })
        return <Box />
      }
      // A block still streaming is drawn as the start of its text.
      if (streamedBlocks.some(streamed => streamed.startsWith(messageText))) return <Box />
    }
    if ((await read($, hiddenReplies)).includes(block)) return <Box />
    return next(e)
  })
}
