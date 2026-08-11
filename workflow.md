# Workflow: MCP Server — CRM Agent Tools

## 5-Layer Architecture

```mermaid
graph LR
    A[Trigger:<br/>Claude agent decides<br/>a tool call is needed] --> B[Input:<br/>tool name + JSON args<br/>e.g. email, action, notes,<br/>prompt_text, model]
    B --> C[Processing:<br/>MCP server routes call<br/>to tools.py function<br/>lookup / log / audit]
    C --> D[Output:<br/>structured JSON result<br/>returned over stdio<br/>to the calling agent]
    D --> E[Verification:<br/>agent checks result fields<br/>e.g. status:logged,<br/>flags list, deal_stage]
```

## Per-Tool Detail

### `lookup_crm_contact`
1. **Trigger:** Agent needs contact context before replying or taking an action.
2. **Input:** `email` (string).
3. **Processing:** Check `sample_data/crm_contacts.json` for a match; fall back to a
   deterministic mock record if not found; note explicitly if `CRM_API_KEY` is set but no
   live integration is wired up yet.
4. **Output:** JSON with `name`, `company`, `owner`, `deal_stage`, `last_contacted_days_ago`,
   `source`.
5. **Verification:** Agent (or the Streamlit UI) checks `source` to know whether the result
   came from sample data or the mock fallback, and can branch its next action on `deal_stage`.

### `log_crm_action`
1. **Trigger:** Agent completes an action on a contact (call, email, stage change) and needs
   to record it.
2. **Input:** `contact_email`, `action`, optional `notes`.
3. **Processing:** Validate inputs, append a timestamped JSON line to
   `sample_data/action_log.jsonl`.
4. **Output:** JSON with `status: "logged"`, a generated `log_id`, and the recorded fields.
5. **Verification:** `get_recent_actions()` reads the log back; the Streamlit UI's "Recent
   logged actions" table is the human-visible proof the write actually happened.

### `audit_prompt_cost`
1. **Trigger:** A prompt (system prompt, tool instructions, or a user message) needs a
   cost/waste check before it ships or scales.
2. **Input:** `prompt_text`, `model` (defaults to `claude-sonnet-4-5`).
3. **Processing:** Get token count (live Anthropic API if `ANTHROPIC_API_KEY` is set,
   otherwise a chars/4 estimate), apply per-model pricing, scan for repeated imperative
   reminder phrases that usually signal a rule that belongs in code, not a prompt.
4. **Output:** JSON with `input_tokens`, `estimated_total_cost_usd`,
   `cost_per_1000_calls_usd`, and a `flags` list.
5. **Verification:** Flags list is empty/generic when nothing's wrong, populated with specific
   findings when the prompt is long or repetitive, that's the check passing or failing.
