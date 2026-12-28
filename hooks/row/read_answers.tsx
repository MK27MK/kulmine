import { atom, read, update } from 'claude-code'
import type { EngineInterface, RenderInput } from 'claude-code'

import type { SessionAnswer } from '../../types'
import { runSessionComments } from './run_kulmine'

// The agent's answers to the user's comments on the project's sessions, in kulmine's row above the prompt (`show_row.tsx`):
// one at a time, each until the user marks it as read. Any session of the project shows them, since the agent may answer in
// another one.

const isReadingAnswers = atom({ plugin: 'kulmine', key: 'isReadingAnswers' } as const, false)

async function markRead($: EngineInterface, { id }: SessionAnswer, isLast: boolean, refreshRow: () => Promise<void>) {
  if (!(await runSessionComments($, ['mark-read', id]))) return
  if (isLast) await update($, isReadingAnswers, () => false)
  await refreshRow()
}

export function drawAnswersButton($: EngineInterface, renderEvent: RenderInput<'AbovePrompt'>, answers: SessionAnswer[]) {
  if (!answers.length) return false
  const { Button } = $.ui.resolve(renderEvent)
  return (
    <Button
      key="read-answers"
      hotkey="a"
      label={answers.length === 1 ? 'Read 1 answer' : `Read ${answers.length} answers`}
      onPress={() => update($, isReadingAnswers, isReading => !isReading)}
    />
  )
}

// The oldest answer to read under the row, or false while the user reads none.
export async function drawAnswer(
  $: EngineInterface,
  renderEvent: RenderInput<'AbovePrompt'>,
  answers: SessionAnswer[],
  refreshRow: () => Promise<void>,
) {
  const answer = answers[0]
  if (!answer || !(await read($, isReadingAnswers))) return false
  const { Box, Button, Text } = $.ui.resolve(renderEvent)
  return (
    <Box key="answer" flexDirection="column">
      <Text color="inactive" wrap="truncate-end">{`On: ${answer.quote.replace(/\s+/g, ' ')}`}</Text>
      <Text>{`You: ${answer.comment}`}</Text>
      <Text>{`Agent: ${answer.answer}`}</Text>
      <Box>
        <Button key="mark-read" hotkey="d" label="Mark as read" onPress={() => markRead($, answer, answers.length === 1, refreshRow)} />
      </Box>
    </Box>
  )
}
