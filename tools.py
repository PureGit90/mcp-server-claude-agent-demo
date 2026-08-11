"""
tools.py -- Pure business logic for the three MCP tools.

Kept separate from mcp_server.py on purpose: this module has zero dependency on
the `mcp` SDK, so both the MCP server (mcp_server.py) and the Streamlit UI
(app.py) can call the exact same functions. That's also what makes the
functions testable with a plain `python -c` smoke test with no server running.

Every function that would normally hit a live system (a CRM/Sheet API or the
Anthropic API) has a `_mock_*()` fallback that returns realistic sample data
when no credentials are configured, so the whole thing is explorable with zero
setup.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from pathlib import Path
from typing import Any

DATA_DIR = Path(__file__).parent / "sample_data"
CONTACTS_FILE = DATA_DIR / "crm_contacts.json"
ACTION_LOG_FILE = DATA_DIR / "action_log.jsonl"

# ---------------------------------------------------------------------------
# Tool 1: lookup_crm_contact -- data lookup tool
# ---------------------------------------------------------------------------


def _mock_crm_lookup(email: str) -> dict[str, Any]:
    """Deterministic mock CRM record. Same email always returns the same
    record, so demos are reproducible without a real CRM connection."""
    seed = int(hashlib.sha256(email.lower().encode()).hexdigest(), 16)
    owners = ["Dana Ruiz", "Marcus Chen", "Priya Anand", "unassigned"]
    stages = ["new lead", "contacted", "demo scheduled", "proposal sent", "won", "stale"]
    companies = ["Northwind Traders", "Bluepeak Logistics", "Solace Media", "Aster Supply Co."]
    first_names = ["Jordan", "Casey", "Riley", "Morgan", "Taylor"]

    return {
        "email": email,
        "name": f"{first_names[seed % len(first_names)]} {email.split('@')[0].split('.')[0].title()}",
        "company": companies[seed % len(companies)],
        "owner": owners[seed % len(owners)],
        "deal_stage": stages[seed % len(stages)],
        "last_contacted_days_ago": seed % 45,
        "source": "mock-crm (no CRM_API_KEY set)",
    }


def lookup_crm_contact(email: str) -> dict[str, Any]:
    """Look up a contact by email.

    Real deployment: this would call the client's actual CRM or Sheets API
    (HubSpot, Airtable, Google Sheets) using CRM_API_KEY / CRM_BASE_URL.
    Demo deployment: reads output/demos/.../sample_data/crm_contacts.json if
    present (so a client can drop in their own sample export), otherwise
    falls back to a deterministic mock record.
    """
    if not email or "@" not in email:
        return {"error": "Provide a valid email address, e.g. jordan@acme.com"}

    email = email.strip().lower()

    if CONTACTS_FILE.exists():
        try:
            records = json.loads(CONTACTS_FILE.read_text())
            for record in records:
                if record.get("email", "").lower() == email:
                    result = dict(record)
                    result["source"] = "sample_data/crm_contacts.json"
                    return result
        except (json.JSONDecodeError, OSError):
            pass  # fall through to mock

    if os.environ.get("CRM_API_KEY"):
        # Placeholder for a real integration. Left explicit rather than
        # silently mocking so a real API key visibly does nothing until
        # this branch is wired up to an actual CRM.
        return {
            "note": "CRM_API_KEY is set but no live CRM integration is wired up in this demo. "
            "Falling back to mock data.",
            **_mock_crm_lookup(email),
        }

    return _mock_crm_lookup(email)


# ---------------------------------------------------------------------------
# Tool 2: log_crm_action -- action tool (writes, not just reads)
# ---------------------------------------------------------------------------


def log_crm_action(contact_email: str, action: str, notes: str = "") -> dict[str, Any]:
    """Record an action taken on a contact (call made, email sent, deal
    stage changed, etc.) as a durable log entry.

    This one is not mocked, it genuinely appends a row to
    sample_data/action_log.jsonl on disk -- a real, working action tool
    with a real side effect, using local disk as a stand-in for the
    client's CRM/Sheet write endpoint. Swapping the write target for a
    live CRM API call is a small change since the entry shape stays the
    same.
    """
    if not contact_email or "@" not in contact_email:
        return {"error": "Provide a valid contact email address."}
    if not action:
        return {"error": "Provide an action, e.g. 'called', 'emailed', 'stage_change'."}

    DATA_DIR.mkdir(exist_ok=True)
    entry = {
        "log_id": hashlib.sha1(f"{contact_email}{action}{time.time()}".encode()).hexdigest()[:10],
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "contact_email": contact_email.strip().lower(),
        "action": action.strip(),
        "notes": notes.strip(),
    }

    with ACTION_LOG_FILE.open("a") as f:
        f.write(json.dumps(entry) + "\n")

    return {"status": "logged", **entry}


def get_recent_actions(limit: int = 10) -> list[dict[str, Any]]:
    """Read back the most recent logged actions. Used by the Streamlit UI
    to show that log_crm_action actually persisted something."""
    if not ACTION_LOG_FILE.exists():
        return []
    lines = ACTION_LOG_FILE.read_text().strip().splitlines()
    entries = [json.loads(line) for line in lines if line.strip()]
    return list(reversed(entries))[:limit]


# ---------------------------------------------------------------------------
# Tool 3: audit_prompt_cost -- structured status tool
# ---------------------------------------------------------------------------

# Per-million-token pricing, USD. Kept as a local constant table rather than
# an API call so cost estimates work offline; update if list prices change.
_MODEL_PRICING_PER_MTOK = {
    "claude-opus-4-1": {"input": 15.00, "output": 75.00},
    "claude-sonnet-4-5": {"input": 3.00, "output": 15.00},
    "claude-haiku-4-5": {"input": 1.00, "output": 5.00},
}

_DEFAULT_MODEL = "claude-sonnet-4-5"
_LONG_PROMPT_TOKEN_THRESHOLD = 800
_ASSUMED_OUTPUT_TOKENS = 300  # typical short structured reply, for cost projection


def _mock_token_estimate(text: str) -> int:
    """~4 chars/token is the standard rough heuristic for English text when
    no real tokenizer is available. Good enough for a cost order-of-magnitude
    estimate, not exact."""
    return max(1, round(len(text) / 4))


def _live_token_count(text: str, model: str) -> int | None:
    """Try the real Anthropic token-counting endpoint. Returns None (and lets
    the caller fall back to the mock estimate) if no API key is configured or
    the call fails for any reason -- this demo must never crash just because
    a live API isn't reachable."""
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return None
    try:
        import anthropic

        client = anthropic.Anthropic()
        result = client.messages.count_tokens(
            model=model,
            messages=[{"role": "user", "content": text}],
        )
        return result.input_tokens
    except Exception:
        return None


def audit_prompt_cost(prompt_text: str, model: str = _DEFAULT_MODEL) -> dict[str, Any]:
    """Estimate token count and per-call cost for a prompt, and flag prompts
    that are long enough to be worth rewriting as code instead of a bigger
    system prompt.

    This tool exists because the client's post explicitly asks for someone
    who audits prompt chains for token waste and API cost, and knows "when
    to write code instead of a longer system prompt" -- this is that check,
    made callable.
    """
    if not prompt_text or not prompt_text.strip():
        return {"error": "Provide prompt_text to audit."}

    model = model if model in _MODEL_PRICING_PER_MTOK else _DEFAULT_MODEL
    pricing = _MODEL_PRICING_PER_MTOK[model]

    live_tokens = _live_token_count(prompt_text, model)
    input_tokens = live_tokens if live_tokens is not None else _mock_token_estimate(prompt_text)
    source = "live: anthropic.messages.count_tokens" if live_tokens is not None else "mock: ~4 chars/token heuristic (set ANTHROPIC_API_KEY for exact count)"

    est_input_cost = round(input_tokens / 1_000_000 * pricing["input"], 5)
    est_output_cost = round(_ASSUMED_OUTPUT_TOKENS / 1_000_000 * pricing["output"], 5)
    est_total_cost = round(est_input_cost + est_output_cost, 5)

    repeated_instruction_markers = len(re.findall(r"\b(always|never|make sure|remember to|do not forget)\b", prompt_text, re.IGNORECASE))

    flags = []
    if input_tokens > _LONG_PROMPT_TOKEN_THRESHOLD:
        flags.append(
            f"Prompt is {input_tokens} input tokens, over the {_LONG_PROMPT_TOKEN_THRESHOLD}-token "
            "review threshold. At scale this is a strong candidate for moving logic into code "
            "(a tool call or a deterministic function) instead of restating rules in every prompt."
        )
    if repeated_instruction_markers >= 3:
        flags.append(
            f"Found {repeated_instruction_markers} imperative reminder phrases "
            "('always', 'never', 'make sure', ...). Repeated reminders usually mean the "
            "model is being asked to enforce a rule that a code-level check would enforce for free."
        )
    if not flags:
        flags.append("No obvious waste patterns detected at this length.")

    return {
        "model": model,
        "input_tokens": input_tokens,
        "token_count_source": source,
        "assumed_output_tokens": _ASSUMED_OUTPUT_TOKENS,
        "estimated_input_cost_usd": est_input_cost,
        "estimated_output_cost_usd": est_output_cost,
        "estimated_total_cost_usd": est_total_cost,
        "cost_per_1000_calls_usd": round(est_total_cost * 1000, 2),
        "flags": flags,
    }
