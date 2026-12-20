import type { Register } from 'claude-code'

import { register as registerHiddenText } from './chat/hide_text_between_tools'
import { register as registerVerificationToggle } from './verify/verification_toggle'

// kulmine's one hooks module: a plugin names at most one, so every module in the hook folders registers through it.
export const register: Register = (on, options) => {
  registerHiddenText(on, options)
  registerVerificationToggle(on, options)
}
