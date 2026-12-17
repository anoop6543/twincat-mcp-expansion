# Cursor MCP Configuration

Two things to wire into Cursor: the upstream MCP server (for live XAE/ADS work)
and this repo's docs/rules (so the agent follows the guardrails).

## 1. Project rules

`.cursor/rules/twincat-expansion.mdc` in this repo carries the safety tiers,
read-only-first rule, test-first workflow, and no-employer-IP rule. Open the
repo folder in Cursor and the rules apply automatically. Keep them updated in
the same commit as any guardrail change.

## 2. MCP server registration

Follow the upstream README at the repo root for the exact install command for
your platform; it is the source of truth and changes between releases. The
shape of the Cursor entry (`.cursor/mcp.json` in the project, or Cursor
Settings → MCP) is:

```json
{
  "mcpServers": {
    "twincat": {
      "command": "<command from upstream README>",
      "args": ["<args from upstream README>"],
      "env": {
        "TWINCAT_MCP_GRANT_SECRET": "<from your password manager, never committed>"
      }
    }
  }
}
```

Rules:

- **Read-only profile first.** If the server offers profiles, start with the
  smallest (core/read-only). Widen only for a named task, then narrow again.
- **Secrets via env or secure entry**, never in committed config. `.cursor/mcp.json`
  with real values stays out of git (check `.gitignore` before committing).
- **Explicit context.** Upstream operations require explicit solution/PLC/target
  context. Always name the bench target; never let a default point at a real
  controller.
- **Grants stay scoped and short.** One operation, one target, short expiry.
  `CONFIRM` prompts are a feature; do not automate around them.

## 3. Smoke test in Cursor

1. Ask Cursor to run `twincat_search` for build/ADS operations and describe one.
2. Run `system.doctor` / `project.index` (expansion) against the sample machine
   in `expansion/examples/sample-machine/`.
3. Run `analysis.impact` on a scratch change to `ST_MotorConfig` — expect RED.
4. Only then point anything at your real bench project, read-only.
