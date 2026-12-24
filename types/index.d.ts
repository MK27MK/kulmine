export type MessageIds = string[]
export type Replies = string[][]

declare module 'claude-code' {
  interface PluginState {
    'kulmine': {
      isTurnRunning: boolean; turnReplies: Replies; hiddenReplies: string[]; hiddenMessages: MessageIds
      wasSentBack: boolean; nOfSwitchPresses: number
    }
  }
}
