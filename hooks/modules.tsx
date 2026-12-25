import type { Register } from 'claude-code'

import { markIdle, register as registerHiddenText } from './chat/hide_text_between_tools'
import { keepRowFresh, register as registerRow } from './row/show_row'

// kulmine's one hooks module: a plugin names at most one, so every module in the hook folders registers through it. The
// engine refuses a second hook on the same event, so the hook on the session's start calls each module from here.
// It follows `$` across files only into a `function` declaration, the form of each function a module shares.
export const register: Register = (on, options) => {
  on('session.start', async ($, event, next) => {
    await markIdle($)
    keepRowFresh($)
    return next(event)
  })
  registerHiddenText(on, options)
  registerRow(on, options)
}
