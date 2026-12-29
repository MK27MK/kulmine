import type { EngineInterface, RenderInput } from 'claude-code'

import type { Verification } from '../../types'
import { openApp } from '../row/run_kulmine'

// The verifier in kulmine's row above the prompt (`row/show_row.tsx`): the project's choice, and a switch that turns the
// verifier off in this session and back on. The switch is a file, `$CLAUDE_PLUGIN_DATA/verify/off/<session>`: while it exists,
// `require_verification.py` is silent, so a turn that changed code ends without `kulmine:verifier`.
// While the project's choice is off the switch can't turn the verifier on: every session shares that choice, so a press opens
// its place on the Settings screen.

// The options' names on the Settings screen.
const LABEL_BY_CHOICE = { auto: 'When needed', always: 'Always', off: 'Off' }

const DETAIL_BY_CHOICE = {
  auto: 'a separate agent uses the changes that need it before the turn ends',
  always: 'a separate agent uses every code change before the turn ends',
}

// The switch file of this session, using the naming scheme of `require_verification.py`.
async function switchPath($: EngineInterface) {
  const environment = await $.process.hookEnv()
  const session = (environment.CLAUDE_CODE_SESSION_ID ?? '').replace(/[^\w-]/g, '_')
  return `${environment.CLAUDE_PLUGIN_DATA}/verify/off/${session}`
}

async function toggleVerification($: EngineInterface, surface: string, { choice, isSwitchedOff }: Verification) {
  if (choice === 'off') {
    $.ui.toast("Verifier off in the whole project: see Settings in kulmine's app")
    // The app runs on this computer alone, out of a phone's reach.
    if (surface !== 'mobile') await openApp($, '/settings#verification')
    return
  }
  const switchFilePath = await switchPath($)
  if (isSwitchedOff) await $.fs.remove(switchFilePath).catch(() => undefined)
  else await $.fs.write(switchFilePath, '')
  $.ui.toast(
    isSwitchedOff
      ? `Verifier on: ${DETAIL_BY_CHOICE[choice]}`
      : 'Verifier off in this session: code changes end the turn unchecked',
  )
}

export function drawVerification(
  $: EngineInterface,
  renderEvent: RenderInput<'AbovePrompt'>,
  verification: Verification,
  isNarrow: boolean,
  refreshRow: () => Promise<void>,
) {
  const { Box, Button, Text } = $.ui.resolve(renderEvent)
  const { choice, isSwitchedOff } = verification
  const isOn = choice !== 'off' && !isSwitchedOff
  const stateLabel = choice !== 'off' && isSwitchedOff ? 'Off in this session' : LABEL_BY_CHOICE[choice]
  const toggle = async () => {
    await toggleVerification($, renderEvent.surface, verification)
    await refreshRow()
  }

  if (renderEvent.surface === 'terminal') {
    return (
      <Box flexShrink={0} gap={1}>
        <Text>Verifier</Text>
        <Button key="verification-toggle" hotkey="v" label={stateLabel} onPress={toggle} />
      </Box>
    )
  }

  // The switch shows the state by its shape, so a narrow window leaves the words to the label a screen reader reads.
  return (
    <Button key="verification-toggle" plain label={`Verifier: ${stateLabel}`} onPress={toggle}>
      <Box flexDirection="row" alignItems="center" gap="xs">
        <Text>Verifier</Text>
        {!isNarrow && <Text color="inactive">{stateLabel}</Text>}
        <Box
          width={2.6}
          height={1.2}
          padding={0.15}
          borderStyle="round"
          borderColor={isOn ? 'text' : 'inactive'}
          backgroundColor={isOn ? 'text' : 'transparent'}
          flexDirection="row"
          alignItems="center"
          justifyContent={isOn ? 'flex-end' : 'flex-start'}
        >
          <Box width={0.9} height={0.9} borderStyle="round" borderColor={isOn ? 'inverseText' : 'inactive'} backgroundColor={isOn ? 'inverseText' : 'inactive'} />
        </Box>
      </Box>
    </Button>
  )
}
