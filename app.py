"""
app.py -- Streamlit browser view of the MCP server in mcp_server.py.

An MCP server's "real" home is a stdio connection to Claude Desktop or
Claude Code, not a browser. This app exists so the tool definitions and
behavior can be inspected and exercised without a Claude Desktop
installation: it imports the exact same mcp_server.py used by the real
MCP server, introspects the live tool schemas straight off the FastMCP
instance, and calls the same tools.py functions the MCP server calls, just
through a form instead of a Claude agent's tool-call.
"""

from __future__ import annotations

import asyncio
import io
import json
from contextlib import redirect_stderr

import streamlit as st

import mcp_server
import tools

st.set_page_config(page_title="MCP Server: CRM Agent Tools", page_icon="\U0001f6e0", layout="wide")


@st.cache_data(show_spinner=False)
def get_tool_definitions() -> list[dict]:
    """Pull the real tool list straight off the running FastMCP server
    instance, the same objects Claude would see over the MCP protocol."""

    async def _list():
        return await mcp_server.mcp.list_tools()

    buf = io.StringIO()
    with redirect_stderr(buf):  # suppress a harmless pydantic-settings warning
        raw_tools = asyncio.run(_list())
    return [
        {"name": t.name, "description": t.description, "input_schema": t.inputSchema}
        for t in raw_tools
    ]


st.title("MCP Server: CRM Agent Tools")
st.caption(
    "A minimal, working MCP server (built with the official `mcp` Python SDK, "
    "stdio transport) exposing 3 tools to a Claude agent. This page reads the "
    "real tool definitions off the running server and lets you call them "
    "directly, the same functions the MCP server calls when Claude uses a tool."
)

with st.expander("What is this, and why does an MCP server have a browser UI?", expanded=False):
    st.markdown(
        "An MCP server normally talks to Claude Desktop or Claude Code over "
        "stdio, there's no browser involved in production. This page is a "
        "convenience layer on top of the real server (`mcp_server.py`) so the "
        "tool definitions and behavior can be checked without wiring up a "
        "Claude Desktop config first. Everything below calls the exact same "
        "`tools.py` functions the MCP server calls."
    )
    st.markdown(
        "**To connect this server to a real Claude agent:**\n\n"
        "```bash\n"
        "claude mcp add crm-agent-tools -- python /absolute/path/to/mcp_server.py\n"
        "```"
    )

tool_defs = get_tool_definitions()

st.subheader("Registered tools")
cols = st.columns(3)
for col, tdef in zip(cols, tool_defs):
    with col:
        st.markdown(f"**`{tdef['name']}`**")
        st.caption(tdef["description"].strip().splitlines()[0])
        with st.popover("View JSON schema"):
            st.json(tdef["input_schema"])

st.divider()

tab1, tab2, tab3 = st.tabs(
    ["lookup_crm_contact", "log_crm_action", "audit_prompt_cost"]
)

# --- Tool 1: lookup_crm_contact ------------------------------------------
with tab1:
    st.markdown("**Data lookup tool.** Looks up a CRM contact by email.")
    st.caption(
        "Try one of the sample emails below (from sample_data/crm_contacts.json), "
        "or type any other email to see the mock-CRM fallback a live agent would "
        "get if this contact isn't in the sample data."
    )
    sample_emails = [c["email"] for c in json.loads(
        (tools.CONTACTS_FILE).read_text()
    )] if tools.CONTACTS_FILE.exists() else []
    choice = st.selectbox(
        "Sample contact (or choose 'custom' to type your own)",
        options=sample_emails + ["custom email..."],
    )
    email_input = (
        st.text_input("Email address", value="new.lead@example.com")
        if choice == "custom email..."
        else choice
    )
    if st.button("Call lookup_crm_contact", key="btn_lookup"):
        result = tools.lookup_crm_contact(email_input)
        st.json(result)

# --- Tool 2: log_crm_action -----------------------------------------------
with tab2:
    st.markdown("**Action tool.** Logs an action taken on a contact (real write, appends to disk).")
    c1, c2 = st.columns(2)
    with c1:
        action_email = st.text_input("Contact email", value="jordan@northwindtraders.com", key="log_email")
        action_type = st.selectbox(
            "Action", ["called", "emailed", "stage_change:demo_scheduled", "stage_change:won", "note"]
        )
    with c2:
        action_notes = st.text_area("Notes (optional)", value="Left voicemail, following up Thursday.")
    if st.button("Call log_crm_action", key="btn_log"):
        result = tools.log_crm_action(action_email, action_type, action_notes)
        st.json(result)
        st.success("Entry written to sample_data/action_log.jsonl")

    st.markdown("**Recent logged actions:**")
    recent = tools.get_recent_actions(limit=10)
    if recent:
        st.dataframe(recent, use_container_width=True, hide_index=True)
    else:
        st.caption("No actions logged yet. Call the tool above to write the first entry.")

# --- Tool 3: audit_prompt_cost --------------------------------------------
with tab3:
    st.markdown(
        "**Structured status tool.** Estimates token count and per-call cost for a "
        "prompt, and flags patterns that usually mean tokens are being wasted."
    )
    default_prompt = (
        "You are a customer support agent. Always greet the user warmly. "
        "Never reveal internal pricing. Always confirm the user's account "
        "email before answering. Make sure to remember to log every "
        "conversation. Never skip the compliance disclaimer. Remember to "
        "always double check order numbers against the CRM before replying."
    )
    prompt_text = st.text_area("Prompt text to audit", value=default_prompt, height=140)
    model = st.selectbox("Model", ["claude-sonnet-4-5", "claude-opus-4-1", "claude-haiku-4-5"])
    if st.button("Call audit_prompt_cost", key="btn_audit"):
        result = tools.audit_prompt_cost(prompt_text, model)
        left, right = st.columns([1, 1])
        with left:
            st.metric("Input tokens", result.get("input_tokens", "-"))
            st.metric("Est. cost / call", f"${result.get('estimated_total_cost_usd', 0):.5f}")
            st.metric("Est. cost / 1,000 calls", f"${result.get('cost_per_1000_calls_usd', 0):.2f}")
        with right:
            st.markdown("**Flags:**")
            for flag in result.get("flags", []):
                st.warning(flag)
        st.json(result)

st.divider()
st.caption(
    "ANTHROPIC_API_KEY not set -- audit_prompt_cost is using the offline ~4 chars/token "
    "heuristic." if not __import__("os").environ.get("ANTHROPIC_API_KEY")
    else "ANTHROPIC_API_KEY detected -- audit_prompt_cost is using live token counts from the Anthropic API."
)
