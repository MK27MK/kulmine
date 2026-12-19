export type Rejected = string[]
export type MessageByBlock = Record<string, string>

declare module 'claude-code' {
  interface PluginState {
    'kulmine': { hiddenReplies: Rejected; acceptedReplies: Rejected; turnRunning: boolean; turnText: string; firstMessageByBlock: MessageByBlock }
  }
}
