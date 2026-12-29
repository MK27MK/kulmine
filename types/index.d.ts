export type MessageIds = string[]
export type Replies = string[][]
export type Verification = { choice: 'auto' | 'always' | 'off'; isSwitchedOff: boolean }
export type CommentPlace = 'pages' | 'context' | 'glossary' | 'sessions'
// A step of the setup. The user carries it out on `screen`, a screen of the web app, or sends `request` to the agent: the other
// one is empty. A part the project shows a `reason` for comes once no step is left.
export type SetupStep = { key: string; words: string; screen: string; request: string; reason: string; nOfStepsLeft: number }
// The agent's answer to a comment of the user on a session, with that comment and the quoted text.
export type SessionAnswer = { id: string; quote: string; comment: string; answer: string }
// The comment the user is writing on `quote`: a passage they selected, or else a whole reply. The field is under the row, or in
// a pane. `text` stays empty until a save fails, which puts the user's words back in the field.
export type CommentDraft = { quote: string; isPassage: boolean; isInPane: boolean; text: string }
export type RowState = {
  verification: Verification; nOfComments: Record<CommentPlace, number>; answers: SessionAnswer[]
  nextStep: SetupStep | null
}

declare module 'claude-code' {
  interface PluginState {
    'kulmine': {
      isTurnRunning: boolean; turnReplies: Replies; hiddenReplies: string[]; hiddenMessages: MessageIds
      wasSentBack: boolean; rowState: RowState | null; skippedStep: SetupStep | null
      commentDraft: CommentDraft | null; isReadingAnswers: boolean
    }
  }
}
