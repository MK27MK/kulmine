import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register, RenderInput, Timer } from 'claude-code'

import type { CommentPlace, InterfaceState, RowState } from '../../types'
import { addToPrompt } from './add_to_prompt'
import { COMMENT_PANE, closeField, drawCommentButton, drawCommentField } from './comment_on_reply'
import { drawSettings } from './choose_setting'
import { isModuleDisabled, takeDisabledModules } from './disabled_modules'
import { drawStep, endUndo } from './propose_step'
import { drawAnswer, drawAnswersButton } from './read_answers'
import { openApp } from './run_kulmine'

// kulmine's row above the prompt, in every project under git: a button that opens the web app, the next step of the setup, a
// button that comments on a reply of the agent, one that asks the agent to answer the user's comments, one that shows the
// answers, and a menu for each choice of the project on the agent's work. The field for a comment and an answer open under the row. It has the look of
// the web app: black, white and grey, one main button, the secondary text muted. The project may disable this module and keep the
// comments of `comment_on_reply.tsx`, or the other way round: the row then has the controls of the one that is on.

// The content of the row, from `row_state.py`. Null where there is no row, and where the script can't run. A write draws the row
// again, and nothing else.
const rowState = atom({ plugin: 'kulmine', key: 'rowState' } as const, null as RowState | null)

// How often the session looks for new comments and for a finished step: the user acts in the browser, and no event tells the
// session.
const REFRESH_MS = 20_000
// The width under which the row leaves out the words a shape already says, in character cells: about 560 pixels.
const NARROW_COLUMNS = 72

const NAME_BY_PLACE: Record<CommentPlace, string> = {
  pages: "this project's kulmine pages",
  context: 'the Context and Architecture screens',
  glossary: 'the glossary',
  sessions: "this project's sessions",
}

// The two peaks and the lake of `assets/logo.svg` as a line drawing in the row's black and white, legible at the height of a
// word. The window gives an image its light or dark mode and none of its colors.
const LOGO = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="16" height="16">
<style>path{fill:none;stroke:#141414;stroke-width:1.5;stroke-linecap:round;stroke-linejoin:round}
@media (prefers-color-scheme:dark){path{stroke:#ebebeb}}</style>
<path d="m2.5 17 6-10.5 4 7M10 17l7-12 4.5 12M4 20.5h16"/></svg>`

async function readInterfaceState($: EngineInterface): Promise<InterfaceState | null> {
  try {
    const { stdout } = await $.process.run(
      ['python3', `${$.plugin.root}/hooks/run_hook.py`, 'row/row_state.py'],
      { env: await $.process.hookEnv() },
    )
    return JSON.parse(stdout)
  } catch {
    return null
  }
}

let nOfRefreshes = 0
let refreshTimer: Timer | null = null

async function refreshRow($: EngineInterface) {
  nOfRefreshes += 1
  const refreshNumber = nOfRefreshes
  const interfaceState = await readInterfaceState($)
  // A refresh that started later, such as the one after a press of a button, has newer data.
  if (refreshNumber !== nOfRefreshes) return
  if (interfaceState) await takeDisabledModules($, interfaceState.disabledModules)
  const newRowState = interfaceState?.row ?? null
  if (JSON.stringify(newRowState) === JSON.stringify(await read($, rowState))) return
  await update($, rowState, () => newRowState).catch(() => undefined)
}

// Reads the row's content now and every `REFRESH_MS`, as long as the session draws somewhere.
export function keepRowFresh($: EngineInterface) {
  void endUndo($)
  void closeField($)
  void refreshRow($)
  refreshTimer?.cancel()
  refreshTimer = $.clock.every(REFRESH_MS, async () => {
    if ((await $.session.surfaces()).length) await refreshRow($)
  })
}

function drawOpenButton($: EngineInterface, renderEvent: RenderInput<'AbovePrompt'>) {
  // The app runs on this computer alone, out of a phone's reach.
  if (renderEvent.surface === 'mobile') return false
  if (renderEvent.surface !== 'desktop') {
    const { Button } = $.ui.resolve(renderEvent)
    return <Button key="open-app" hotkey="o" label="Open kulmine" onPress={() => openApp($)} />
  }
  const { Box, Button, Svg, Text } = $.ui.resolve(renderEvent)
  return (
    <Button key="open-app" plain label="Open kulmine" onPress={() => openApp($)}>
      <Box flexDirection="row" alignItems="center" gap="xs">
        <Svg source={LOGO} alt="" width={16} height={16} />
        <Text>Open kulmine</Text>
      </Box>
    </Button>
  )
}

export const register: Register = on => {
  on('ui.render', { component: 'Pane', requestId: COMMENT_PANE }, async ($, renderEvent, next) => {
    return (await drawCommentField($, renderEvent, () => refreshRow($))) || next(renderEvent)
  })

  on('ui.render', { component: 'AbovePrompt' }, async ($, renderEvent, next) => {
    const shownState = await read($, rowState)
    if (renderEvent.props.hasSurvey || !shownState) return next(renderEvent)

    const { nOfComments: nOfCommentsByPlace, answers = [], nextStep, settings = [] } = shownState
    const { Box, Button } = $.ui.resolve(renderEvent)
    const isNarrow = renderEvent.props.bodyColumns < NARROW_COLUMNS
    const refresh = () => refreshRow($)
    const places = (Object.keys(NAME_BY_PLACE) as CommentPlace[]).filter(place => nOfCommentsByPlace[place])
    const nOfComments = places.reduce((sum, place) => sum + nOfCommentsByPlace[place], 0)
    const isRowOn = !(await isModuleDisabled($, 'hooks/row/show_row.tsx'))
    const isCommentOn = !(await isModuleDisabled($, 'hooks/row/comment_on_reply.tsx'))
    const requestForAnswers = `Answer the comments I left on ${places.map(place => NAME_BY_PLACE[place]).join(' and on ')}.`

    // A narrow window takes the controls to a second line.
    const row = (
      <Box key="kulmine-row" flexWrap="wrap" alignItems="center" columnGap={1}>
        {isRowOn && drawOpenButton($, renderEvent)}
        {isRowOn && (await drawStep($, renderEvent, nextStep, isNarrow, refresh))}
        {isCommentOn && drawCommentButton($, renderEvent)}
        {isRowOn && nOfComments > 0 && (
          <Button
            key="answer-comments"
            hotkey="c"
            label={nOfComments === 1 ? 'Answer 1 comment' : `Answer ${nOfComments} comments`}
            onPress={() => addToPrompt($, requestForAnswers)}
          />
        )}
        {drawAnswersButton($, renderEvent, answers)}
        {isRowOn && drawSettings($, renderEvent, settings, refresh)}
      </Box>
    )
    const commentField = isCommentOn && (await drawCommentField($, renderEvent, refresh))
    const answer = await drawAnswer($, renderEvent, answers, refresh)
    if (!commentField && !answer) return row
    return (
      <Box flexDirection="column">
        {row}
        {answer}
        {commentField}
      </Box>
    )
  })
}
