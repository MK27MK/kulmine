export type MessageIds = string[]
export type Replies = string[][]
export type Verification = { choice: 'auto' | 'always'; isSwitchedOff: boolean }
export type CommentPlace = 'pages' | 'context' | 'glossary'
// A step of the setup. The user carries it out on `screen`, a screen of the web app, or sends `request` to the agent: the other
// one is empty. A part the project shows a `reason` for comes once no step is left.
export type SetupStep = { key: string; words: string; screen: string; request: string; reason: string; nOfStepsLeft: number }
export type RowState = {
  verification: Verification | null; nOfComments: Record<CommentPlace, number>; nextStep: SetupStep | null
}

declare module 'claude-code' {
  interface PluginState {
    'kulmine': {
      isTurnRunning: boolean; turnReplies: Replies; hiddenReplies: string[]; hiddenMessages: MessageIds
      wasSentBack: boolean; rowState: RowState | null; skippedStep: SetupStep | null
    }
  }
}
