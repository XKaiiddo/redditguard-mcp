# Use RedditGuard in your custom agent

RedditGuard is a standard **MCP server** (stdio JSON-RPC). Any agent that
speaks MCP can use all 118 tools. The server also sends **built-in agent
instructions** on connect, plus 4 ready prompts and an agent-rules resource —
so even a fresh custom agent behaves safely from the first message.

## Option 1 — OpenCode agent
1. Add the MCP server to `opencode.json` (see README).
2. Copy `agents/opencode-reddit-agent.md` to `.opencode/agent/reddit.md`
   (project) or `~/.config/opencode/agent/reddit.md` (global).
3. Call it with `@reddit` in OpenCode.

## Option 2 — Claude Code subagent
1. Add the MCP server to `.mcp.json` (see `examples/claude-code.json`).
2. Copy `agents/claude-code-reddit-agent.md` to `.claude/agents/reddit-guard.md`.
3. Ask Claude to use the `reddit-guard` agent for Reddit tasks.

## Option 3 — Your own Python agent (any framework)
See `examples/custom_agent_python.py` — zero-dependency MCP client.
`rg.tools` gives JSON schemas for your LLM; `rg.call_tool(name, args)` runs them.
Works inside LangChain, CrewAI, AutoGen, or a hand-written loop.

## Option 4 — Any other MCP client
Cursor, Windsurf, Cline, Continue, Zed… use the generic config in the README
and paste `agents/reddit-agent.md` as the system prompt.

## What your agent gets automatically
- `instructions` in the MCP handshake — the 8 golden safety rules
- Prompts: `safe_post`, `karma_growth`, `research`, `daily_check`
- Resource: `redditguard://agent-rules`
- Code-level gates: no post without user confirm, high-risk blocked,
  votes/comments/settings need per-action user confirmation
