import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

// A row above the prompt with a switch that turns kulmine's verification off for this session and back on. The switch
// is a file, `$CLAUDE_PLUGIN_DATA/verify/off/<session>`: while it exists, `require_verification.py` is silent, so a turn
// that changed code ends without `kulmine:verifier`. The row draws in the look of kulmine's web app: monochrome, the
// muted text beside the label, the switch filled with the text color while it is on.

// True while verification is off for this session, mirroring the switch file.
const isOff = atom({ plugin: 'kulmine', key: 'isVerificationOff' } as const, false)

// The switch file of this session, using the naming scheme of `require_verification.py`.
const switchPath = async ($: EngineInterface) => {
  const environment = await $.process.hookEnv()
  const session = (environment.CLAUDE_CODE_SESSION_ID ?? '').replace(/[^\w-]/g, '_')
  return `${environment.CLAUDE_PLUGIN_DATA}/verify/off/${session}`
}

const hasSwitchFile = async ($: EngineInterface) => {
  try {
    await $.fs.stat(await switchPath($))
    return true
  } catch {
    return false
  }
}

const setOff = async ($: EngineInterface, isTurningOff: boolean) => {
  const switchFilePath = await switchPath($)
  if (isTurningOff) await $.fs.write(switchFilePath, '')
  else await $.fs.remove(switchFilePath).catch(() => undefined)
  await update($, isOff, () => isTurningOff)
  $.ui.toast(isTurningOff ? 'Verification off for this session' : 'Verification on')
}

export const register: Register = on => {
  // A resumed session or a reloaded module keeps the switch it had: the first drawing reads the file. Read here and
  // not at `session.start`, which another module of the plugin hooks already.
  let hasReadSwitchFile = false

  on('ui.render', { component: 'AbovePrompt' }, async ($, renderEvent, next) => {
    if (renderEvent.props.hasSurvey) return next(renderEvent)
    if (!hasReadSwitchFile) {
      hasReadSwitchFile = true
      const isFileThere = await hasSwitchFile($)
      await update($, isOff, () => isFileThere).catch(() => undefined)
    }
    const isVerificationOff = await read($, isOff)
    const isOn = !isVerificationOff
    const { Box, Button, Text } = $.ui.resolve(renderEvent)
    const toggle = () => setOff($, isOn)
    const detail = isOn
      ? 'a separate agent uses every code change before the turn ends'
      : 'off for this session: code changes end the turn unchecked'

    if (renderEvent.surface === 'terminal') {
      return (
        <Box gap={1}>
          <Text bold>Verification</Text>
          <Text dimColor wrap="truncate-end">{detail}</Text>
          <Box flexGrow={1} />
          <Button key="verification-toggle" hotkey="v" label={isOn ? 'On' : 'Off'} onPress={toggle} />
        </Box>
      )
    }

    return (
      <Box key="verification-row" alignItems="center" gap="sm" paddingX="xs">
        <Text bold>Verification</Text>
        <Text color="inactive" wrap="truncate-end">{detail}</Text>
        <Box flexGrow={1} />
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
