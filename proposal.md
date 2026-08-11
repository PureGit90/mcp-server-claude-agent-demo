# Proposal: AI Automation Engineer, Claude Agents & MCP Server Integration

### 1. DEMO LINK

**Live demo: https://mcp-server-claude-agent-demo-5ijwe5q5bns22wavhacxqc.streamlit.app/**
Repo: https://github.com/PureGit90/mcp-server-claude-agent-demo
A working MCP server with 3 tools, plus a browser view so you can try each tool without
setting up Claude Desktop first.

### 2. HOOK

I built a small MCP server with the official `mcp` Python SDK, three tools a Claude agent
can call: look up a CRM contact, log an action back to the CRM, and audit a prompt for token
waste and cost before it ships.

### 3. DEMO REFERENCE

Here's what it does:
- `lookup_crm_contact(email)` returns a contact's company, deal owner, deal stage, and days
  since last contact, backed by sample data with a mock fallback for anything not in it.
- `log_crm_action(contact_email, action, notes)` writes a real timestamped log entry, not a
  simulated one, so you can see the write actually persist and read it back.
- `audit_prompt_cost(prompt_text, model)` estimates token count and per-call cost, and flags
  prompts padded with repeated "always/never/make sure" reminders, the kind of thing that
  usually belongs in code instead of a longer system prompt. That one maps directly to the
  prompt-chain auditing and cost optimization piece in your post.
- The browser view pulls the tool schemas straight off the running server (not hand-typed
  copies) so what you see is what Claude would actually see over MCP.

### 4. ARCHITECTURE BREAKDOWN

Here's how the full solution works:

**Trigger:** Claude agent decides a tool call is needed (or, in the demo, you click a button)
**Input:** Tool name plus JSON args, an email, an action + notes, or a prompt to audit
**Processing:** The MCP server routes the call to a plain Python function, no framework
magic, easy to read and extend
**Output:** Structured JSON back to the caller over stdio
**Verification:** The agent (or you, in the UI) checks the result fields, deal stage, log
status, or the flags list from the cost audit

```mermaid
graph LR
    A[Trigger: agent needs a tool] --> B[Input: tool name + JSON args]
    B --> C[Processing: MCP server routes to Python function]
    C --> D[Output: structured JSON over stdio]
    D --> E[Verification: caller checks result fields]
```

### 5. TECH STACK & TIMELINE

**Stack:** Python, the official `mcp` SDK (FastMCP, stdio transport), Anthropic API for live
token counts when a key is present, Streamlit for the browser view.
**Timeline:** This is a $20 fixed job, scoped as a fast, focused deliverable, not a multi-week
build. What's here is ready to hand off now.
**What you get:**
- A working MCP server you can register with Claude Desktop or Claude Code today
- Documented tool schemas and a workflow diagram
- Source you can extend with your own tools without restructuring anything

### 6. PRICING + PHASE 2

**Phase 1 (this project):** $20, as posted, delivering the working MCP server above.

**Phase 2 (expansion opportunity):**
Once you've seen this running against your actual CRM or Sheet, natural next steps:
- Swap the sample-data lookup for a live HubSpot/Airtable/Sheets connection
- Add a prompt-chain audit pass across your existing agent's full system prompt, not just a
  single string
- Wire the log tool to Slack or email so actions surface where your team already looks
