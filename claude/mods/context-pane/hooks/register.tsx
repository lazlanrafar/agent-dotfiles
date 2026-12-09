import { atom, read, update } from 'claude-code'
import type { Register, RenderChildren } from 'claude-code'

import type { Expanded, SessionTokens } from '../types'

const PANE = 'context-pane'
const REFRESH_MS = 4000
const WIDTH = 55
const MCP_ROWS = 8
const SKILL_ROWS = 8
const AGENT_ROWS = 8
// Narrow dock, and nothing painted under the body so the transcript's own
// background shows through.
const OPEN = {
  id: PANE,
  title: 'Context',
  columns: WIDTH,
  backgroundColor: 'transparent',
} as const

// Which lists the person has unfolded, by a press on their last row.
const expanded = atom(
  { plugin: 'context-pane', key: 'expanded' } as const,
  { mcp: false, skills: false, agents: false } as Expanded,
  { shape: 'expanded-1' },
)

// Bumped by a timer so the pane redraws on its own between events.
const tick = atom({ plugin: 'context-pane', key: 'tick' } as const, 0, {
  shape: 'tick-1',
})

const empty: SessionTokens = {
  requests: 0,
  input: 0,
  cached: 0,
  created: 0,
  output: 0,
}

// What the session's turns have actually been billed for, summed as they end.
const tokens = atom({ plugin: 'context-pane', key: 'tokens' } as const, empty, {
  shape: 'tokens-1',
})

const fmt = (n: number) =>
  n >= 1_000_000
    ? `${(n / 1_000_000).toFixed(n >= 10_000_000 ? 0 : 1)}M`
    : n >= 1000
      ? `${(n / 1000).toFixed(n >= 100_000 ? 0 : 1)}k`
      : `${n}`

const pct = (n: number) => (n >= 10 ? `${Math.round(n)}%` : `${n.toFixed(1)}%`)

const countdown = (iso: string | undefined, now: number) => {
  if (!iso) return ''
  const left = Math.round((Date.parse(iso) - now) / 60000)
  if (!Number.isFinite(left) || left <= 0) return 'now'
  const h = Math.floor(left / 60)
  if (h >= 24) return `${Math.floor(h / 24)}d${h % 24}h`

  return h ? `${h}h${String(left % 60).padStart(2, '0')}m` : `${left}m`
}

const loadColor = (used: number) =>
  used >= 85 ? 'error' : used >= 60 ? 'warning' : 'success'

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    // The command itself is a file under commands/, so it is listed from load
    // rather than from the first turn of a session.
    void $.ui.open(OPEN)
    $.clock.every(REFRESH_MS, () => update($, tick, n => n + 1))

    return next(e)
  })

  // One command both ways, so a single chord can be bound to it. The name is
  // matched loosely because a plugin's command may be listed namespaced.
  on('command.run', async ($, e, next) => {
    if (e.command !== PANE && !e.command.endsWith(`:${PANE}`)) return next(e)

    const isUp = (await $.ui.panes()).some(pane => pane.id === PANE)
    if (isUp) {
      await $.ui.close({ id: PANE })

      return { text: 'Context pane closed.' }
    }
    await $.ui.open(OPEN)

    return { text: 'Context pane opened.' }
  })

  on('turn.complete', async ($, e, next) => {
    const done = await next(e)
    const u = done.usage ?? e.usage
    if (u) {
      await update($, tokens, sum => ({
        requests: sum.requests + 1,
        input: sum.input + u.input_tokens,
        cached: sum.cached + u.cache_read_input_tokens,
        created: sum.created + u.cache_creation_input_tokens,
        output: sum.output + u.output_tokens,
      }))
    }

    return done
  })

  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    const { Box, Text, Button } = $.ui.resolve(e)
    await read($, tick) // redraw whenever the timer bumps it
    const spent = await read($, tokens)
    const open = await read($, expanded)
    const usage = await $.session.usage({ breakdown: 'summary' })
    const now = await $.clock.now()
    const b = usage.context.breakdown
    const [cwd, root, repo, HOME, running] = await Promise.all([
      $.session.cwd(),
      $.session.root(),
      $.session.repo(),
      $.env.get('HOME'),
      $.agent.list(),
    ])
    // A workspace root often holds several repositories side by side (geo-app,
    // geo-be, geo-cms). Each one's branch comes from .git/HEAD: no git process,
    // and a worktree's .git is a file naming the real git directory.
    const branchOf = async (dir: string): Promise<string | null> => {
      try {
        const marker = `${dir}/.git`
        if (!(await $.fs.exists(marker))) return null
        let gitDir = marker
        if ((await $.fs.stat(marker)).kind === 'file') {
          const pointer = /gitdir:\s*(.+)/.exec(await $.fs.read(marker))?.[1]?.trim()
          if (!pointer) return null
          gitDir = pointer.startsWith('/') ? pointer : `${dir}/${pointer}`
        }
        const head = (await $.fs.read(`${gitDir}/HEAD`)).trim()

        return /^ref:\s*refs\/heads\/(.+)$/.exec(head)?.[1] ?? head.slice(0, 7)
      } catch {
        return null
      }
    }

    const repos: { name: string; branch: string }[] = []
    const ownBranch = await branchOf(root)
    if (ownBranch) repos.push({ name: root.split('/').pop() || root, branch: ownBranch })
    try {
      for (const entry of await $.fs.list(root)) {
        if (entry.kind !== 'dir' || entry.name.startsWith('.')) continue
        const branch = await branchOf(`${root}/${entry.name}`)
        if (branch) repos.push({ name: entry.name, branch })
      }
    } catch {
      // an unreadable root just means no children to show
    }

    // e.viewport.columns is the whole surface; the pane's own body width is on
    // its record. Everything is laid out against that, and clipped, never
    // wrapped, if it turns out narrower.
    const content = Math.max(20, (e.props.bodyColumns ?? WIDTH) - 2)
    const home = (path: string) =>
      HOME && path.startsWith(HOME) ? `~${path.slice(HOME.length)}` : path
    const used = (b?.categories ?? []).filter(c => c.kind === 'used')
    const rest = (b?.categories ?? []).filter(c => c.kind !== 'used')
    const total = b?.rawMaxTokens ?? usage.context.window

    const clip = (children: RenderChildren) => (
      <Box flexDirection="row" overflow="hidden">
        {children}
      </Box>
    )

    const rule = (label: string) =>
      clip(
        <Box flexDirection="row">
          <Text dimColor>{'── '}</Text>
          <Text dimColor bold>
            {label}
          </Text>
          <Text dimColor>{` ${'─'.repeat(Math.max(0, content - label.length - 4))}`}</Text>
        </Box>,
      )

    const row = (
      label: string,
      count: number,
      share: number | undefined,
      color: string | undefined,
      dim: boolean,
    ) => (
      <Box flexDirection="row" justifyContent="space-between" overflow="hidden">
        <Text color={color} dimColor={dim} wrap="truncate-end">
          {label}
        </Text>
        <Box flexDirection="row">
          <Text dimColor={dim}>{fmt(count).padStart(7)}</Text>
          <Text dimColor>{share === undefined ? '      ' : pct(share).padStart(6)}</Text>
        </Box>
      </Box>
    )

    // One row per MCP server: how many of its tool schemas the context carries
    // and what they cost.
    const servers = new Map<string, { tools: number; tokens: number; loaded: number }>()
    for (const tool of b?.mcpTools ?? []) {
      const seen = servers.get(tool.serverName) ?? { tools: 0, tokens: 0, loaded: 0 }
      servers.set(tool.serverName, {
        tools: seen.tools + 1,
        tokens: seen.tokens + tool.tokens,
        loaded: seen.loaded + (tool.isLoaded ? 1 : 0),
      })
    }
    const mcp = [...servers.entries()].sort((a, c) => c[1].tokens - a[1].tokens)
    const skills = [...(b?.skills?.skillFrontmatter ?? [])].sort((a, c) => c.tokens - a.tokens)
    const types = [...(b?.agents ?? [])].sort((a, c) => c.tokens - a.tokens)
    // Agents this session actually started, live ones first.
    const order: Record<string, number> = { running: 0, waiting: 1, pending: 2, idle: 3 }
    const live = [...running].sort(
      (a, c) => (order[a.status] ?? 9) - (order[c.status] ?? 9),
    )
    const agentColor = (status: string) =>
      status === 'running' || status === 'waiting'
        ? 'success'
        : status === 'failed' || status === 'killed'
          ? 'error'
          : undefined

    // The last row of a capped list: press it to unfold, press it again to fold.
    const more = (list: 'mcp' | 'skills' | 'agents', hidden: number) => {
      if (hidden <= 0 && !open[list]) return null

      return (
        <Button
          key={`more-${list}`}
          plain
          dimColor
          onPress={() => update($, expanded, was => ({ ...was, [list]: !was[list] }))}
        >
          {open[list] ? 'show less' : `+${hidden} more`}
        </Button>
      )
    }

    const bar = content
    const cells = used.map(c => Math.round((bar * c.tokens) / total))

    return (
      <Box flexDirection="column" paddingX={1}>
        {rule('ENVIRONMENT')}
        <Box flexDirection="row" justifyContent="space-between" overflow="hidden">
          <Text wrap="truncate-end">{root.split('/').pop() || root}</Text>
          <Text dimColor wrap="truncate-end">{home(root)}</Text>
        </Box>
        {cwd !== root && (
          <Box flexDirection="row" justifyContent="space-between" overflow="hidden">
            <Text dimColor>cwd</Text>
            <Text dimColor wrap="truncate-end">{home(cwd)}</Text>
          </Box>
        )}
        {repos.map(one => (
          <Box flexDirection="row" justifyContent="space-between" overflow="hidden">
            <Text dimColor wrap="truncate-end">{`  ${one.name}`}</Text>
            <Text color="success" wrap="truncate-end">{one.branch}</Text>
          </Box>
        ))}
        {repos.length === 0 && repo && (
          <Box flexDirection="row" justifyContent="space-between" overflow="hidden">
            <Text dimColor>repo</Text>
            <Text dimColor wrap="truncate-end">
              {repo.name ?? repo.remote ?? home(repo.root)}
            </Text>
          </Box>
        )}
        <Text> </Text>

        <Box flexDirection="row" justifyContent="space-between">
          <Text bold>{`${pct(b?.percentage ?? usage.context.percent ?? 0)} used`}</Text>
          <Text dimColor>
            {`${fmt(b?.totalTokens ?? usage.context.tokens ?? 0)} / ${fmt(total)}`}
          </Text>
        </Box>
        {clip(
          <Box flexDirection="row">
            {used.map((c, i) => (
              <Text color={c.color}>{'\u2588'.repeat(Math.max(0, cells[i] ?? 0))}</Text>
            ))}
            <Text dimColor>
              {'\u2591'.repeat(Math.max(0, bar - cells.reduce((sum, n) => sum + n, 0)))}
            </Text>
          </Box>,
        )}
        <Text> </Text>

        {rule('BREAKDOWN')}
        {used.map(c => row(c.name, c.tokens, (100 * c.tokens) / total, c.color, false))}
        {rest.map(c =>
          row(
            c.name,
            c.tokens,
            c.kind === 'deferred' ? undefined : (100 * c.tokens) / total,
            undefined,
            true,
          ),
        )}
        <Text> </Text>

        {usage.rateLimits.length > 0 && rule('LIMITS')}
        {usage.rateLimits.map(limit => {
          const filled = Math.max(
            limit.percentUsed > 0 ? 1 : 0,
            Math.min(10, Math.round((10 * limit.percentUsed) / 100)),
          )
          const label =
            limit.kind === 'five_hour' ? '5h' : limit.kind === 'seven_day' ? '7d' : limit.kind

          return clip(
            <Box flexDirection="row">
              <Text dimColor>{label.slice(0, 5).padEnd(4)}</Text>
              <Text color={loadColor(limit.percentUsed)}>{'▰'.repeat(filled)}</Text>
              <Text dimColor>{'▱'.repeat(10 - filled)}</Text>
              <Text color={loadColor(limit.percentUsed)}>
                {pct(limit.percentUsed).padStart(6)}
              </Text>
              <Text dimColor>{`  ${countdown(limit.resetsAt, now)}`}</Text>
            </Box>,
          )
        })}
        <Text> </Text>

        {mcp.length > 0 && rule(`MCP ${mcp.length}`)}
        {(open.mcp ? mcp : mcp.slice(0, MCP_ROWS)).map(([name, stat]) => (
          <Box flexDirection="row" justifyContent="space-between" overflow="hidden">
            <Text wrap="truncate-end" dimColor={stat.loaded === 0}>
              {name}
            </Text>
            <Box flexDirection="row">
              <Text dimColor>{`${stat.loaded}/${stat.tools}`.padStart(7)}</Text>
              <Text dimColor>{fmt(stat.tokens).padStart(7)}</Text>
            </Box>
          </Box>
        ))}
        {more('mcp', mcp.length - MCP_ROWS)}
        {mcp.length > 0 && <Text> </Text>}

        {skills.length > 0 &&
          rule(`SKILLS ${b?.skills?.includedSkills ?? skills.length}/${b?.skills?.totalSkills ?? skills.length}`)}
        {(open.skills ? skills : skills.slice(0, SKILL_ROWS)).map(skill => (
          <Box flexDirection="row" justifyContent="space-between" overflow="hidden">
            <Text wrap="truncate-end">{skill.name}</Text>
            <Text dimColor>{fmt(skill.tokens).padStart(7)}</Text>
          </Box>
        ))}
        {more('skills', skills.length - SKILL_ROWS)}
        {skills.length > 0 && <Text> </Text>}

        {(live.length > 0 || types.length > 0) && rule(`AGENTS ${types.length}`)}
        {live.slice(0, AGENT_ROWS).map(agent => (
          <Box flexDirection="row" justifyContent="space-between" overflow="hidden">
            <Text color={agentColor(agent.status)} wrap="truncate-end">
              {agent.type}
            </Text>
            <Text dimColor wrap="truncate-end">{agent.status}</Text>
          </Box>
        ))}
        {live.length > 0 && types.length > 0 && <Text> </Text>}
        {(open.agents ? types : types.slice(0, AGENT_ROWS)).map(one => (
          <Box flexDirection="row" justifyContent="space-between" overflow="hidden">
            <Text dimColor wrap="truncate-end">{one.agentType}</Text>
            <Text dimColor>{fmt(one.tokens).padStart(7)}</Text>
          </Box>
        ))}
        {more('agents', types.length - AGENT_ROWS)}
        {(live.length > 0 || types.length > 0) && <Text> </Text>}

        <Box flexDirection="row" justifyContent="space-between" overflow="hidden">
          <Text dimColor wrap="truncate-end">{b?.model ?? ''}</Text>
          <Text dimColor>
            {`${spent.requests} req${usage.cost ? `  $${usage.cost.usd.toFixed(2)}` : ''}`}
          </Text>
        </Box>
      </Box>
    )
  })
}
