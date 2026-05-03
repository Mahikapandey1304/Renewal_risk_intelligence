"""
LLM pipeline module.

Handles all GPT-4o calls:
  1. Translate non-English NPS comments
  2. Extract structured signals from CSM notes
  3. Generate plain-English risk explanations per account
  4. Generate non-obvious cross-account insights
"""

import json
import os
import re
from typing import Any

from dotenv import load_dotenv
from openai import OpenAI

from .prompts import (
    CSM_EXTRACTION_SYSTEM,
    CSM_EXTRACTION_USER,
    NPS_TRANSLATION_SYSTEM,
    NPS_TRANSLATION_USER,
    EXPLANATION_SYSTEM,
    EXPLANATION_USER,
    INSIGHTS_SYSTEM,
    INSIGHTS_USER,
)

load_dotenv()

_client: OpenAI | None = None

MODEL = "gpt-4o"


def get_client() -> OpenAI:
    global _client
    if _client is None:
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise EnvironmentError(
                "OPENAI_API_KEY not set. Create a .env file with your key."
            )
        _client = OpenAI(api_key=api_key)
    return _client


def _chat_json(system: str, user: str, temperature: float = 0.2) -> dict | list:
    """Single GPT-4o call expecting JSON back."""
    resp = get_client().chat.completions.create(
        model=MODEL,
        response_format={"type": "json_object"},
        temperature=temperature,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    )
    return json.loads(resp.choices[0].message.content)


def _chat_text(system: str, user: str, temperature: float = 0.1) -> str:
    """Single GPT-4o call expecting plain text back."""
    resp = get_client().chat.completions.create(
        model=MODEL,
        temperature=temperature,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    )
    return resp.choices[0].message.content.strip()


# ---------------------------------------------------------------------------
# 1. NPS Translation
# ---------------------------------------------------------------------------

# Simple heuristic: detect non-ASCII-dominant strings
_ASCII_RE = re.compile(r"[^\x00-\x7F]")


def _looks_non_english(text: str) -> bool:
    if not text:
        return False
    non_ascii = len(_ASCII_RE.findall(text))
    # If >10% non-ASCII chars, treat as non-English
    return non_ascii / max(len(text), 1) > 0.10


def translate_nps_comments(nps_rows: list[dict]) -> list[dict]:
    """
    Takes list of {account_id, verbatim_comment} dicts.
    Returns same list with a new key 'verbatim_comment_translated'.
    Non-English comments are translated; English ones pass through.
    """
    results = []
    for row in nps_rows:
        comment = row.get("verbatim_comment", "") or ""
        if _looks_non_english(comment):
            translated = _chat_text(
                NPS_TRANSLATION_SYSTEM,
                NPS_TRANSLATION_USER.format(text=comment),
            )
        else:
            translated = comment
        results.append({**row, "verbatim_comment_translated": translated})
    return results


# ---------------------------------------------------------------------------
# 2. CSM Note Signal Extraction
# ---------------------------------------------------------------------------

_DEFAULT_CSM_SIGNALS: dict[str, Any] = {
    "competitor_mentioned": False,
    "competitor_names": [],
    "exec_escalation": False,
    "champion_at_risk": False,
    "missed_qbr": False,
    "budget_cut": False,
    "legal_or_compliance_blocker": False,
    "downgrade_risk": False,
    "expansion_signal": False,
    "churn_verbatim": "",
}


def extract_csm_signals(csm_notes: list[dict]) -> list[dict]:
    """
    Takes parsed CSM note blocks (from ingest.parse_csm_notes).
    Returns same list with an added 'signals' dict per note.
    Accounts without a resolved account_id are skipped gracefully.
    """
    results = []
    for note in csm_notes:
        if not note.get("raw_note"):
            results.append({**note, "signals": _DEFAULT_CSM_SIGNALS.copy()})
            continue

        user_msg = CSM_EXTRACTION_USER.format(
            account_name=note.get("account_name", "Unknown"),
            account_id=note.get("account_id", "Unknown"),
            raw_note=note["raw_note"],
        )
        try:
            signals = _chat_json(CSM_EXTRACTION_SYSTEM, user_msg)
            # Ensure all expected keys present
            merged = {**_DEFAULT_CSM_SIGNALS.copy(), **signals}
        except Exception:
            merged = _DEFAULT_CSM_SIGNALS.copy()

        results.append({**note, "signals": merged})
    return results


def merge_csm_signals_by_account(notes_with_signals: list[dict]) -> dict[int, dict]:
    """
    Merges multiple note blocks for the same account with OR logic for booleans
    and concatenation for text fields.
    Returns {account_id: merged_signals}.
    """
    merged: dict[int, dict] = {}
    for note in notes_with_signals:
        acct_id = note.get("account_id")
        if acct_id is None:
            continue
        signals = note.get("signals", _DEFAULT_CSM_SIGNALS.copy())
        raw_note = note.get("raw_note", "")

        if acct_id not in merged:
            merged[acct_id] = {**signals, "raw_note": raw_note}
        else:
            existing = merged[acct_id]
            # OR-merge booleans
            for k in ["competitor_mentioned", "exec_escalation", "champion_at_risk",
                      "missed_qbr", "budget_cut", "legal_or_compliance_blocker",
                      "downgrade_risk", "expansion_signal"]:
                existing[k] = existing.get(k, False) or signals.get(k, False)
            # Extend lists
            existing["competitor_names"] = list(
                set(existing.get("competitor_names", []) + signals.get("competitor_names", []))
            )
            # Keep most alarming verbatim (longest)
            if len(signals.get("churn_verbatim", "")) > len(existing.get("churn_verbatim", "")):
                existing["churn_verbatim"] = signals["churn_verbatim"]
            # Append raw notes
            existing["raw_note"] = existing.get("raw_note", "") + "\n\n---\n\n" + raw_note

    return merged


# ---------------------------------------------------------------------------
# 3. Risk Explanation Generation
# ---------------------------------------------------------------------------

_DEFAULT_EXPLANATION = {
    "risk_summary": "Insufficient data to generate explanation.",
    "top_signals": [],
    "recommended_action": "Review account manually.",
    "urgency": "this_quarter",
}


def generate_explanation(account_row: dict) -> dict:
    """
    Takes a flat dict of all features for one account (including csm_signals
    and translated NPS comment) and returns LLM-generated explanation dict.
    """
    # Flatten CSM signals into the row for formatting
    signals = account_row.get("csm_signals", _DEFAULT_CSM_SIGNALS)

    avg_res = account_row.get("avg_p1_resolution_hours")
    avg_res_str = f"{avg_res:.1f}h" if avg_res is not None else "N/A"

    user_msg = EXPLANATION_USER.format(
        today="May 3, 2026",
        account_name=account_row.get("account_name", ""),
        account_id=account_row.get("account_id", ""),
        arr=int(account_row.get("arr", 0)),
        plan_tier=account_row.get("plan_tier", ""),
        industry=account_row.get("industry", ""),
        region=account_row.get("region", ""),
        csm_name=account_row.get("csm_name", ""),
        days_to_renewal=account_row.get("days_to_renewal", ""),
        usage_trend_ratio=float(account_row.get("usage_trend_ratio", 1.0)),
        latest_active_users=account_row.get("latest_active_users", "N/A"),
        sdk_version=account_row.get("sdk_version", "unknown"),
        sdk_deprecated=account_row.get("sdk_deprecated", False),
        sdk_locale_bug=account_row.get("sdk_locale_bug", False),
        p1_ticket_count=account_row.get("p1_ticket_count", 0),
        p1_open_count=account_row.get("p1_open_count", 0),
        open_escalated_count=account_row.get("open_escalated_count", 0),
        avg_p1_resolution_hours=avg_res_str,
        nps_score=account_row.get("nps_score", "N/A"),
        nps_tier=account_row.get("nps_tier", "unknown"),
        verbatim_comment_translated=account_row.get("verbatim_comment_translated", ""),
        competitor_mentioned=signals.get("competitor_mentioned", False),
        competitor_names=", ".join(signals.get("competitor_names", [])) or "none",
        exec_escalation=signals.get("exec_escalation", False),
        champion_at_risk=signals.get("champion_at_risk", False),
        missed_qbr=signals.get("missed_qbr", False),
        budget_cut=signals.get("budget_cut", False),
        legal_or_compliance_blocker=signals.get("legal_or_compliance_blocker", False),
        downgrade_risk=signals.get("downgrade_risk", False),
        expansion_signal=signals.get("expansion_signal", False),
        churn_verbatim=signals.get("churn_verbatim", ""),
        raw_note=account_row.get("raw_note", "No CSM notes available."),
    )
    try:
        result = _chat_json(EXPLANATION_SYSTEM, user_msg)
        return {**_DEFAULT_EXPLANATION, **result}
    except Exception:
        return _DEFAULT_EXPLANATION.copy()


# ---------------------------------------------------------------------------
# 4. Cross-account Non-obvious Insights
# ---------------------------------------------------------------------------

def generate_portfolio_insights(at_risk_accounts: list[dict], today: str = "May 3, 2026") -> list[dict]:
    """
    Takes a list of scored account dicts and returns a list of insight dicts.
    """
    # Build a concise summary for the prompt
    lines = []
    for acc in at_risk_accounts:
        signals = acc.get("csm_signals", {})
        lines.append(
            f"- {acc['account_name']} (ID:{acc['account_id']}, ARR:${acc['arr']:,}, "
            f"Tier:{acc.get('risk_tier','?')}, Score:{acc.get('risk_score',0):.0f}, "
            f"SDK:{acc.get('sdk_version','?')}, SDK_deprecated:{acc.get('sdk_deprecated',False)}, "
            f"Usage_trend:{acc.get('usage_trend_ratio',1.0):.2f}x, "
            f"NPS:{acc.get('nps_score','?')}({acc.get('nps_tier','?')}), "
            f"P1s:{acc.get('p1_ticket_count',0)}, OpenEsc:{acc.get('open_escalated_count',0)}, "
            f"Competitor:{signals.get('competitor_mentioned',False)}, "
            f"ExecEsc:{signals.get('exec_escalation',False)}, "
            f"Champion@risk:{signals.get('champion_at_risk',False)}, "
            f"Budget_cut:{signals.get('budget_cut',False)}, "
            f"Compliance:{signals.get('legal_or_compliance_blocker',False)}, "
            f"Downgrade:{signals.get('downgrade_risk',False)}, "
            f"Days_to_renewal:{acc.get('days_to_renewal','?')}, "
            f"NPS_comment:\"{acc.get('verbatim_comment_translated','')}\")"
        )
    accounts_summary = "\n".join(lines)

    user_msg = INSIGHTS_USER.format(today=today, accounts_summary=accounts_summary)
    try:
        result = _chat_json(INSIGHTS_SYSTEM, user_msg, temperature=0.4)
        return result.get("insights", [])
    except Exception:
        return []
