import { atom, read, update } from 'claude-code'
import type { EngineInterface, RenderInput } from 'claude-code'

import type { CommentDraft } from '../../types'
import { readShownReplies } from '../chat/hide_text_between_tools'
import { runSessionComments } from './run_kulmine'

// The user's comment on a reply of the agent, written in kulmine's row above the prompt (`show_row.tsx`): it sends no message
// and leaves the running turn alone. It is about the text the user selected, or else about the last reply, and a button goes
// back to the earlier ones.

const commentDraft = atom({ plugin: 'kulmine', key: 'commentDraft' } as const, null as CommentDraft | null)
const FIELD = 'comment-text'
// Two lines tell the user that a comment may be longer than one.
const FIELD_SIZE = { rows: 2 }
const PANE_SIZE = { rows: 4 }

export const COMMENT_PANE = 'kulmine-comment'

// Without the keyboard in the field, the user's words would land in the prompt box and reach the agent as a message.
async function focusField($: EngineInterface, { requestId, surface }: RenderInput<'AbovePrompt'>) {
  const rowFocus = await $.ui.focus({ requestId, key: FIELD }).catch(() => ({ deny: 'failed' }))
  if (!rowFocus.deny) return
  // In a terminal a click leaves the keyboard to the prompt, and only a pane may take it from there.
  if (surface === 'terminal') {
    await update($, commentDraft, draft => draft && { ...draft, isInPane: true })
    await $.ui.open({ id: COMMENT_PANE, title: 'Comment', focus: true, closeOnEscape: true, ...PANE_SIZE })
    const paneFocus = await $.ui.focus({ requestId: COMMENT_PANE, key: FIELD }).catch(() => ({ deny: 'failed' }))
    if (!paneFocus.deny) return
  }
  $.ui.toast('Click the field to write your comment')
}

async function openField($: EngineInterface, renderEvent: RenderInput<'AbovePrompt'>) {
  const selection = await $.ui.selection().catch(() => undefined)
  const passage = selection?.text.trim() ?? ''
  const quote = passage || (await readShownReplies($))[0]
  if (!quote) {
    $.ui.toast('The agent has not replied in this session yet')
    return
  }
  await update($, commentDraft, () => ({ quote, isPassage: passage !== '', isInPane: false, text: '' }))
  await focusField($, renderEvent)
}

export async function closeField($: EngineInterface) {
  await update($, commentDraft, () => null).catch(() => undefined)
  await $.ui.close({ id: COMMENT_PANE }).catch(() => undefined)
}

// From a passage to the last reply, and from a reply to the one before it.
async function showEarlierReply($: EngineInterface, { quote, isPassage }: CommentDraft) {
  const replies = await readShownReplies($)
  const earlierReply = replies[isPassage ? 0 : replies.indexOf(quote) + 1]
  if (!earlierReply) {
    $.ui.toast('This is the first reply')
    return
  }
  await update($, commentDraft, draft => draft && { ...draft, quote: earlierReply, isPassage: false })
}

async function saveComment($: EngineInterface, { quote }: CommentDraft, text: string, refreshRow: () => Promise<void>) {
  if (!text.trim()) return
  if (!(await runSessionComments($, ['add'], JSON.stringify({ quote, text })))) {
    await update($, commentDraft, draft => draft && { ...draft, text })
    return
  }
  await closeField($)
  $.ui.toast('Comment saved. It waits for the agent’s answer')
  await refreshRow()
}

export function drawCommentButton($: EngineInterface, renderEvent: RenderInput<'AbovePrompt'>) {
  const { Button } = $.ui.resolve(renderEvent)
  return <Button key="comment" hotkey="m" label="Comment" onPress={() => openField($, renderEvent)} />
}

// The field, under the row or in the pane, or false where the user writes no comment.
export async function drawCommentField(
  $: EngineInterface,
  renderEvent: RenderInput<'AbovePrompt'> | RenderInput<'Pane'>,
  refreshRow: () => Promise<void>,
) {
  const draft = await read($, commentDraft)
  if (!draft || draft.isInPane !== (renderEvent.component === 'Pane')) return false
  const { Box, Button, Input, Text } = $.ui.resolve(renderEvent)
  return (
    <Box key="comment-field" flexDirection="column">
      <Text color="inactive" wrap="truncate-end">
        {`On ${draft.isPassage ? 'your selection' : 'the reply'}: ${draft.quote.replace(/\s+/g, ' ')}`}
      </Text>
      <Input
        key={FIELD}
        placeholder="Comment on the agent's work"
        submitLabel="save"
        {...FIELD_SIZE}
        autoFocus
        {...(draft.text ? { value: draft.text } : {})}
        onSubmit={text => saveComment($, draft, text, refreshRow)}
      />
      <Box columnGap={1}>
        <Button
          key="earlier-reply"
          hotkey="e"
          label={draft.isPassage ? 'Whole last reply' : 'Earlier reply'}
          onPress={() => showEarlierReply($, draft)}
        />
        <Button key="cancel-comment" hotkey="x" label="Cancel" onPress={() => closeField($)} />
      </Box>
    </Box>
  )
}
