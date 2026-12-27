import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register, Timer } from 'claude-code'

import type { CommentPlace, RowState } from '../../types'
import { drawVerification } from '../verify/toggle_verification'
import { addToPrompt } from './add_to_prompt'

// kulmine's row above the prompt, in every project under git: a button that opens the web app, one that asks the agent
// to answer the comments the user left there, and the project's verification. It draws in the look of the web app:
// monochrome, with the secondary text muted.

// The content of the row, from `row_state.py`. Null where there is no row: outside a repository, or where the script
// can't run. A write draws the row again, and nothing else.
const rowState = atom({ plugin: 'kulmine', key: 'rowState' } as const, null as RowState | null)

// How often the session looks for new comments: the user writes them in the browser, and no event tells the session.
const REFRESH_MS = 20_000

const NAME_BY_PLACE: Record<CommentPlace, string> = {
  pages: "this project's kulmine pages",
  context: 'the Context and Architecture screens',
  glossary: 'the glossary',
}

async function readRowState($: EngineInterface): Promise<RowState | null> {
  try {
    const { stdout } = await $.process.run(
      ['python3', `${$.plugin.root}/hooks/run_hook.py`, 'row/row_state.py'],
      { env: await $.process.hookEnv() },
    )
    return stdout ? JSON.parse(stdout) : null
  } catch {
    return null
  }
}

// Opens the web app in the user's browser. The command starts the app first when it is not running.
async function openApp($: EngineInterface) {
  try {
    const { exitCode, stdout, stderr } = await $.process.run(['python3', `${$.plugin.root}/bin/kulmine`, 'open', '--open'])
    if (exitCode !== 0) $.ui.toast((stdout.trim() || stderr.trim()).split('\n').at(-1) || 'kulmine failed to open')
  } catch (error) {
    $.ui.toast(`kulmine failed to open: ${error instanceof Error ? error.message : error}`)
  }
}

let nOfRefreshes = 0
let refreshTimer: Timer | null = null

async function refreshRow($: EngineInterface) {
  nOfRefreshes += 1
  const refreshNumber = nOfRefreshes
  const newRowState = await readRowState($)
  // A refresh that started later, such as the one after a press of the switch, has newer data.
  if (refreshNumber !== nOfRefreshes) return
  if (JSON.stringify(newRowState) === JSON.stringify(await read($, rowState))) return
  await update($, rowState, () => newRowState).catch(() => undefined)
}

// Reads the row's content now and then again and again, as long as the session draws somewhere.
export function keepRowFresh($: EngineInterface) {
  void refreshRow($)
  refreshTimer?.cancel()
  refreshTimer = $.clock.every(REFRESH_MS, async () => {
    if ((await $.session.surfaces()).length) await refreshRow($)
  })
}

export const register: Register = on => {
  on('ui.render', { component: 'AbovePrompt' }, async ($, renderEvent, next) => {
    const shownState = await read($, rowState)
    if (renderEvent.props.hasSurvey || !shownState) return next(renderEvent)

    const { verification, nOfComments: nOfCommentsByPlace } = shownState
    const { Box, Button } = $.ui.resolve(renderEvent)
    const places = (Object.keys(NAME_BY_PLACE) as CommentPlace[]).filter(place => nOfCommentsByPlace[place])
    const nOfComments = places.reduce((sum, place) => sum + nOfCommentsByPlace[place], 0)
    const request = `Answer the comments I left on ${places.map(place => NAME_BY_PLACE[place]).join(' and on ')}.`

    // A narrow window takes the controls to a second line. The app runs on this computer alone, out of a phone's reach.
    return (
      <Box key="kulmine-row" flexWrap="wrap" alignItems="center" columnGap={1}>
        {renderEvent.surface !== 'mobile' && (
          <Button key="open-app" hotkey="o" label="Open kulmine" onPress={() => openApp($)} />
        )}
        {nOfComments > 0 && (
          <Button
            key="answer-comments"
            hotkey="c"
            label={nOfComments === 1 ? 'Answer 1 comment' : `Answer ${nOfComments} comments`}
            onPress={() => addToPrompt($, request)}
          />
        )}
        <Box flexGrow={1} />
        {verification && drawVerification($, renderEvent, verification, () => refreshRow($))}
      </Box>
    )
  })
}
