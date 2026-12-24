import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

// A row above the prompt for the project's verification: the changes it covers, a switch that turns it off for this
// session and back on, and, while the project has no verify skill, a button that puts the request for one in the prompt
// box. The switch is a file, `$CLAUDE_PLUGIN_DATA/verify/off/<session>`: while it exists, `require_verification.py` is
// silent, so a turn that changed code ends without `kulmine:verifier`. The row draws in the look of kulmine's web app:
// monochrome, the muted text beside the label, the switch filled with the text color while it is on.

type Verification = { choice: 'auto' | 'always'; hasSkill: boolean; isSwitchedOff: boolean }

// The row reads it while drawing, so a press of the switch, which counts here, draws the row again and nothing else.
const nOfSwitchPresses = atom({ plugin: 'kulmine', key: 'nOfSwitchPresses' } as const, 0)

const DETAIL_BY_CHOICE = {
  auto: 'a separate agent uses the changes that need it before the turn ends',
  always: 'a separate agent uses every code change before the turn ends',
}

// The project's verification, from the script that applies it. Null where nothing is verified: the project turned it
// off, the session is outside a repository, or the script can't run.
const readVerification = async ($: EngineInterface): Promise<Verification | null> => {
  try {
    const { stdout } = await $.process.run(
      ['python3', `${$.plugin.root}/hooks/run_hook.py`, 'verify/require_verification.py', 'row'],
      { env: await $.process.hookEnv() },
    )
    return stdout ? JSON.parse(stdout) : null
  } catch {
    return null
  }
}

// The switch file of this session, using the naming scheme of `require_verification.py`.
const switchPath = async ($: EngineInterface) => {
  const environment = await $.process.hookEnv()
  const session = (environment.CLAUDE_CODE_SESSION_ID ?? '').replace(/[^\w-]/g, '_')
  return `${environment.CLAUDE_PLUGIN_DATA}/verify/off/${session}`
}

const setOff = async ($: EngineInterface, isTurningOff: boolean) => {
  const switchFilePath = await switchPath($)
  if (isTurningOff) await $.fs.write(switchFilePath, '')
  else await $.fs.remove(switchFilePath).catch(() => undefined)
  $.ui.toast(isTurningOff ? 'Verification off for this session' : 'Verification on')
}

// Adds the request for the verify skill to the user's draft, for them to send.
const requestSkill = async ($: EngineInterface) => {
  const request = (await $.fs.read(`${$.plugin.root}/hooks/verify/skill_request.md`)).trim()
  const { text: draft } = await $.prompt.read()
  if (draft.includes(request)) return
  const { isFilled } = await $.prompt.fill({ text: draft.trim() ? `\n\n${request}` : request, mode: 'append' })
  if (!isFilled) $.ui.toast('The prompt box took no text. Close any open dialog, then press again')
}

export const register: Register = on => {
  // Read again as each turn starts and ends: the project's choice and its skills change while the session is open.
  let verification: Promise<Verification | null> | null = null
  let wasWorking = false

  on('ui.render', { component: 'AbovePrompt' }, async ($, renderEvent, next) => {
    const { hasSurvey, isWorking } = renderEvent.props
    if (hasSurvey) return next(renderEvent)
    await read($, nOfSwitchPresses)
    if (!verification || isWorking !== wasWorking) verification = readVerification($)
    wasWorking = isWorking
    const current = await verification
    if (!current) return next(renderEvent)

    const isOn = !current.isSwitchedOff
    const { Box, Button, Text } = $.ui.resolve(renderEvent)
    const toggle = async () => {
      await setOff($, isOn)
      verification = Promise.resolve({ ...current, isSwitchedOff: isOn })
      await update($, nOfSwitchPresses, presses => presses + 1)
    }
    const detail = isOn ? DETAIL_BY_CHOICE[current.choice] : 'off for this session: code changes end the turn unchecked'
    const skillButton = isOn && !current.hasSkill && (
      <Button key="verify-skill-request" hotkey="s" label="Create verify skill" onPress={() => requestSkill($)} />
    )

    // In a narrow window only the detail gives way.
    if (renderEvent.surface === 'terminal') {
      return (
        <Box gap={1}>
          <Box flexShrink={0}><Text bold>Verification</Text></Box>
          <Text dimColor wrap="truncate-end">{detail}</Text>
          <Box flexGrow={1} />
          <Box flexShrink={0} gap={1}>
            {skillButton}
            <Button key="verification-toggle" hotkey="v" label={isOn ? 'On' : 'Off'} onPress={toggle} />
          </Box>
        </Box>
      )
    }

    return (
      <Box key="verification-row" alignItems="center" gap="sm" paddingX="xs">
        <Text bold>Verification</Text>
        <Text color="inactive" wrap="truncate-end">{detail}</Text>
        <Box flexGrow={1} />
        {skillButton && <Box flexShrink={0}>{skillButton}</Box>}
        <Button key="verification-toggle" plain label={isOn ? 'Verification on' : 'Verification off'} onPress={toggle}>
          <Box flexDirection="row" alignItems="center" gap="xs">
            <Text color={isOn ? 'text' : 'inactive'}>{isOn ? 'On' : 'Off'}</Text>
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
  })
}
