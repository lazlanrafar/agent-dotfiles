export type SessionTokens = {
  requests: number
  input: number
  cached: number
  created: number
  output: number
}

export type Expanded = { mcp: boolean; skills: boolean; agents: boolean }

declare module 'claude-code' {
  interface PluginState {
    'context-pane': {
      tick: Shaped<number>
      tokens: Shaped<SessionTokens>
      expanded: Shaped<Expanded>
    }
  }
}
