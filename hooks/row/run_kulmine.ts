import type { EngineInterface } from 'claude-code'

// Runs a `kulmine` command in the folder of the session and returns whether it worked. A failure shows its reason in a toast.
export async function runKulmine($: EngineInterface, commandWords: string[]): Promise<boolean> {
  try {
    const { exitCode, stdout, stderr } = await $.process.run(['python3', `${$.plugin.root}/bin/kulmine`, ...commandWords])
    if (exitCode === 0) return true
    $.ui.toast((stdout.trim() || stderr.trim()).split('\n').at(-1) || `kulmine ${commandWords[0]} failed`)
  } catch (error) {
    $.ui.toast(`kulmine ${commandWords[0]} failed: ${error instanceof Error ? error.message : error}`)
  }
  return false
}

// Opens the web app in the user's browser, on `screen` or on its home page. The command starts the app when it is not running.
export async function openApp($: EngineInterface, screen = '') {
  await runKulmine($, ['open', ...(screen ? [screen.replace(/^\//, '')] : []), '--open'])
}
