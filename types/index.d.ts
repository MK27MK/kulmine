export type MessageIds = string[]

declare module 'claude-code' {
  interface PluginState {
    'kulmine': { isTurnRunning: boolean; turnText: string; turnMessages: MessageIds; hiddenMessages: MessageIds; wasSentBack: boolean; isVerificationOff: boolean }
  }
}
