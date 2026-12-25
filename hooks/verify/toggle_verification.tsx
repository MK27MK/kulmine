import type { EngineInterface, RenderInput } from 'claude-code'

import type { Verification } from '../../types'
import { addToPrompt } from '../row/add_to_prompt'

// The verification in kulmine's row above the prompt (`row/show_row.tsx`): the project's choice, a switch that turns
// verification off for this session and back on, and, while the project has no verify skill, a button that puts the
// request for one in the prompt box. The switch is a file, `$CLAUDE_PLUGIN_DATA/verify/off/<session>`: while it exists,
// `require_verification.py` is silent, so a turn that changed code ends without `kulmine:verifier`.

// The options' names on the Settings screen.
const LABEL_BY_CHOICE = { auto: 'When needed', always: 'Always' }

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

async function toggleVerification($: EngineInterface, { choice, isSwitchedOff }: Verification) {
  const switchFilePath = await switchPath($)
  if (isSwitchedOff) await $.fs.remove(switchFilePath).catch(() => undefined)
  else await $.fs.write(switchFilePath, '')
  $.ui.toast(
    isSwitchedOff
      ? `Verification on: ${DETAIL_BY_CHOICE[choice]}`
      : 'Verification off for this session: code changes end the turn unchecked',
  )
}

async function requestSkill($: EngineInterface) {
  const skillRequest = await $.fs.read(`${$.plugin.root}/hooks/verify/skill_request.md`)
  await addToPrompt($, skillRequest.trim())
}

export function drawVerification(
  $: EngineInterface,
  renderEvent: RenderInput<'AbovePrompt'>,
  verification: Verification,
  refreshRow: () => Promise<void>,
) {
  const { Box, Button, Text } = $.ui.resolve(renderEvent)
  const isOn = !verification.isSwitchedOff
  const stateLabel = isOn ? LABEL_BY_CHOICE[verification.choice] : 'Off for this session'
  const toggle = async () => {
    await toggleVerification($, verification)
    await refreshRow()
  }
  const skillButton = isOn && !verification.hasSkill && (
    <Button key="verify-skill-request" hotkey="s" label="Create verify skill" onPress={() => requestSkill($)} />
  )

  if (renderEvent.surface === 'terminal') {
    return (
      <Box flexShrink={0} gap={1}>
        {skillButton}
        <Text bold>Verification</Text>
        <Button key="verification-toggle" hotkey="v" label={stateLabel} onPress={toggle} />
      </Box>
    )
  }

  return (
    <Box flexShrink={0} alignItems="center" gap="sm">
      {skillButton}
      <Button key="verification-toggle" plain label={`Verification: ${stateLabel}`} onPress={toggle}>
        <Box flexDirection="row" alignItems="center" gap="xs">
          <Text bold>Verification</Text>
          <Text color="inactive">{stateLabel}</Text>
          <Box
            width={2.6}
            height={1.2}
            padding={0.15}
            borderStyle="round"
            borderColor={isOn ? 'text' : 'promptBorder'}
            backgroundColor={isOn ? 'text' : 'promptBorder'}
            flexDirection="row"
            alignItems="center"
            justifyContent={isOn ? 'flex-end' : 'flex-start'}
          >
            <Box width={0.9} height={0.9} borderStyle="round" borderColor={isOn ? 'inverseText' : 'inactive'} backgroundColor={isOn ? 'inverseText' : 'inactive'} />
          </Box>
        </Box>
      </Button>
    </Box>
  )
}
