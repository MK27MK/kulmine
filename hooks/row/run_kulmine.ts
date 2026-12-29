import type { EngineInterface } from 'claude-code'

// Runs a script of kulmine in the folder of the session and returns whether it worked. A failure shows its reason in a toast,
// or that `name` failed when the script gives none.
async function runScript($: EngineInterface, name: string, script: string, words: string[], stdin = ''): Promise<boolean> {
  try {
    const { exitCode, stdout, stderr } = await $.process.run(
      ['python3', `${$.plugin.root}/${script}`, ...words],
      { env: await $.process.hookEnv(), stdin },
    )
    if (exitCode === 0) return true
    $.ui.toast((stdout.trim() || stderr.trim()).split('\n').at(-1) || `${name} failed`)
  } catch (error) {
    $.ui.toast(`${name} failed: ${error instanceof Error ? error.message : error}`)
  }
  return false
}

export async function runKulmine($: EngineInterface, commandWords: string[]): Promise<boolean> {
  return runScript($, `kulmine ${commandWords[0]}`, 'bin/kulmine', commandWords)
}

// Changes the user's comments on this session. The words of a comment go through the standard input, since every program on
// the computer can read the arguments of a command.
export async function runSessionComments($: EngineInterface, commandWords: string[], stdin = ''): Promise<boolean> {
  return runScript($, 'The comment', 'app/session_comments.py', commandWords, stdin)
}

// Opens the web app in the user's browser, on `screen` or on the Pages screen. The command starts the app when it is not running.
export async function openApp($: EngineInterface, screen = '') {
  await runKulmine($, ['open', ...(screen ? [screen.replace(/^\//, '')] : []), '--open'])
}
