"""
mcp_server.py -- Minimal working MCP server exposing three tools to any
MCP-compatible Claude agent (Claude Desktop, Claude Code, or a custom agent
built on the Claude API).

Built with the official `mcp` Python SDK (FastMCP high-level API) over
stdio transport, the same transport Claude Desktop and Claude Code use to
launch local MCP servers.

Run directly:
    python mcp_server.py

Register with Claude Desktop (macOS example, claude_desktop_config.json):
    {
      "mcpServers": {
        "crm-agent-tools": {
          "command": "python",
          "args": ["/absolute/path/to/mcp_server.py"]
        }
      }
    }

Register with Claude Code:
    claude mcp add crm-agent-tools -- python /absolute/path/to/mcp_server.py

All three tools are thin wrappers around tools.py, which has zero MCP
dependency and can be smoke-tested on its own:
    python -c "from tools import lookup_crm_contact; print(lookup_crm_contact('a@b.com'))"
"""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

import tools

mcp = FastMCP(
    name="crm-agent-tools",
    instructions=(
        "Tools for a CRM-connected Claude agent: look up a contact, log an "
        "action taken on that contact, and audit a prompt's token cost "
        "before it ships. Use audit_prompt_cost on any system prompt or "
        "agent instruction block before deploying it to catch token waste "
        "early."
    ),
)


@mcp.tool()
def lookup_crm_contact(email: str) -> dict:
    """Look up a CRM contact by email address.

    Returns the contact's name, company, deal owner, deal stage, and how
    long since they were last contacted. Falls back to realistic mock data
    when no live CRM connection is configured.

    Args:
        email: The contact's email address, e.g. "jordan@acme.com".
    """
    return tools.lookup_crm_contact(email)


@mcp.tool()
def log_crm_action(contact_email: str, action: str, notes: str = "") -> dict:
    """Log an action taken on a CRM contact (call, email, stage change, etc).

    Writes a durable, timestamped log entry. This is a real write, not a
    simulated one, backed by a local append-only log in this demo in place
    of a live CRM write endpoint.

    Args:
        contact_email: Email address of the contact the action relates to.
        action: Short label for what happened, e.g. "called", "emailed",
            "stage_change:proposal_sent".
        notes: Optional free-text detail about the action.
    """
    return tools.log_crm_action(contact_email, action, notes)


@mcp.tool()
def audit_prompt_cost(prompt_text: str, model: str = "claude-sonnet-4-5") -> dict:
    """Audit a prompt (system prompt, tool instructions, or user message)
    for token count and estimated per-call API cost, and flag patterns that
    usually mean tokens are being wasted (over-long prompts, repeated
    imperative reminders that a code-level check would enforce for free).

    Args:
        prompt_text: The prompt text to audit.
        model: One of "claude-opus-4-1", "claude-sonnet-4-5",
            "claude-haiku-4-5". Defaults to claude-sonnet-4-5.
    """
    return tools.audit_prompt_cost(prompt_text, model)


if __name__ == "__main__":
    mcp.run(transport="stdio")
