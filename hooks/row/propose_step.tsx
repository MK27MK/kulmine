import { atom, read, update } from 'claude-code'
import type { EngineInterface, RenderInput, Timer } from 'claude-code'

import type { SetupStep } from '../../types'
import { addToPrompt } from './add_to_prompt'
import { openApp, runKulmine } from './run_kulmine'

// The setup in kulmine's row above the prompt (`show_row.tsx`): the next step of `kulmine setup`, one at a time, until the user
// has taken or skipped every one, then a part the project shows a reason for.

// The step the user just skipped. It takes the place of the next one for `UNDO_MS`, so a double press skips one step alone.
const skippedStep = atom({ plugin: 'kulmine', key: 'skippedStep' } as const, null as SetupStep | null)
const UNDO_MS = 10_000
let undoTimer: Timer | null = null

export async function endUndo($: EngineInterface) {
  undoTimer?.cancel()
  await update($, skippedStep, () => null).catch(() => undefined)
}

async function takeStep($: EngineInterface, step: SetupStep) {
  if (step.request) await addToPrompt($, step.request)
  else await openApp($, step.screen)
}

async function skipStep($: EngineInterface, step: SetupStep, refreshRow: () => Promise<void>) {
  if (!(await runKulmine($, ['setup', 'skip', step.key]))) return
  await update($, skippedStep, () => step)
  undoTimer?.cancel()
  undoTimer = $.clock.after(UNDO_MS, () => endUndo($))
  await refreshRow()
}

async function restoreStep($: EngineInterface, step: SetupStep, refreshRow: () => Promise<void>) {
  if (!(await runKulmine($, ['setup', 'restore', step.key]))) return
  await refreshRow()
  await endUndo($)
}

export async function drawStep(
  $: EngineInterface,
  renderEvent: RenderInput<'AbovePrompt'>,
  nextStep: SetupStep | null,
  isNarrow: boolean,
  refreshRow: () => Promise<void>,
) {
  const { Box, Button, Text } = $.ui.resolve(renderEvent)
  const skipped = await read($, skippedStep)
  if (skipped) {
    return (
      <Box flexShrink={0} alignItems="center" columnGap={1}>
        <Text color="inactive">{`Skipped: ${skipped.words}${isNarrow ? '' : '. It stays in Settings'}`}</Text>
        <Button key="undo-skip" hotkey="u" label="Undo" onPress={() => restoreStep($, skipped, refreshRow)} />
      </Box>
    )
  }
  // The web app runs on this computer alone, out of a phone's reach.
  if (!nextStep || (nextStep.screen && renderEvent.surface === 'mobile')) return false

  const skip = () => skipStep($, nextStep, refreshRow)
  const stepsLeft = nextStep.nOfStepsLeft === 1 ? '1 step left' : `${nextStep.nOfStepsLeft} steps left`
  // A reason is a sentence: it shrinks and wraps in a narrow window.
  return (
    <Box flexShrink={nextStep.reason ? 1 : 0} alignItems="center" columnGap={1}>
      <Button key="next-step" variant="primary" hotkey="n" label={nextStep.words} onPress={() => takeStep($, nextStep)} />
      <Text color="inactive">{nextStep.reason || stepsLeft}</Text>
      {renderEvent.surface === 'terminal' ? (
        <Button key="skip-step" hotkey="s" label="Skip" onPress={skip} />
      ) : (
        <Button key="skip-step" plain label={`Skip: ${nextStep.words}`} onPress={skip}>
          <Text color="inactive">✕</Text>
        </Button>
      )}
    </Box>
  )
}
