import type { EngineInterface } from 'claude-code'

// Adds a request to the user's draft in the prompt box, for them to send. A second press adds nothing.
export async function addToPrompt($: EngineInterface, request: string) {
  const { text: draft } = await $.prompt.read()
  if (draft.includes(request)) return
  const { isFilled } = await $.prompt.fill({ text: draft.trim() ? `\n\n${request}` : request, mode: 'append' })
  if (!isFilled) $.ui.toast('The prompt box took no text. Close any open dialog, then press again')
}
