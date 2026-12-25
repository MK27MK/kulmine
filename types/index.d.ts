export type MessageIds = string[]
export type Replies = string[][]
export type Verification = { choice: 'auto' | 'always'; hasSkill: boolean; isSwitchedOff: boolean }
export type CommentPlace = 'pages' | 'context' | 'glossary'
export type RowState = { verification: Verification | null; nOfComments: Record<CommentPlace, number> }

declare module 'claude-code' {
  interface PluginState {
    'kulmine': {
      isTurnRunning: boolean; turnReplies: Replies; hiddenReplies: string[]; hiddenMessages: MessageIds
      wasSentBack: boolean; rowState: RowState | null
    }
  }
}
