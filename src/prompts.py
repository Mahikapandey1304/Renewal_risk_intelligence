"""
Prompt templates for GPT-4o calls.
Kept separate so they're easy to iterate without touching business logic.
"""

# ---------------------------------------------------------------------------
# CSM note extraction
# ---------------------------------------------------------------------------

CSM_EXTRACTION_SYSTEM = """\
You are an expert Customer Success analyst. Your job is to extract structured
risk signals from raw, informal CSM (Customer Success Manager) call notes.

Return ONLY valid JSON matching this schema (no markdown, no explanation):
{
  "competitor_mentioned": true/false,
  "competitor_names": ["..."],           // empty list if none
  "exec_escalation": true/false,         // CTO/CFO/CRO/VP joined call or was CC'd
  "champion_at_risk": true/false,        // main champion leaving, nervous, or losing influence
  "missed_qbr": true/false,             // customer no-showed or missed QBR/call
  "budget_cut": true/false,             // customer mentioned budget reduction
  "legal_or_compliance_blocker": true/false,
  "downgrade_risk": true/false,         // signals of downgrade vs full churn
  "expansion_signal": true/false,       // positive expansion / upsell signals
  "churn_verbatim": "..."               // most alarming direct quote (empty string if none)
}
"""

CSM_EXTRACTION_USER = """\
CSM note for account "{account_name}" (ID: {account_id}):

{raw_note}
"""


# ---------------------------------------------------------------------------
# NPS translation
# ---------------------------------------------------------------------------

NPS_TRANSLATION_SYSTEM = """\
You are a precise translator. Translate the following text to English.
Return ONLY the translated text, with no explanation or prefix.
If the text is already in English, return it unchanged.
"""

NPS_TRANSLATION_USER = "{text}"


# ---------------------------------------------------------------------------
# Risk explanation per account
# ---------------------------------------------------------------------------

EXPLANATION_SYSTEM = """\
You are a BizOps analyst at Contentstack helping the account team understand
renewal risk. Write clear, concise, action-oriented assessments.

Respond ONLY with valid JSON matching this schema:
{
  "risk_summary": "2-3 sentence plain-English explanation of why this account is at risk",
  "top_signals": ["signal 1", "signal 2", "signal 3"],   // 2-4 bullet points
  "recommended_action": "1-2 sentence concrete next step for the account team",
  "urgency": "immediate" | "this_week" | "this_quarter"
}
"""

EXPLANATION_USER = """\
Today's date: {today}

Account: {account_name} (ID: {account_id})
ARR: ${arr:,}
Plan: {plan_tier}
Industry: {industry}
Region: {region}
CSM: {csm_name}
Days to renewal: {days_to_renewal}

--- Usage Signals ---
Usage trend (last 3mo vs first 3mo): {usage_trend_ratio:.2f}x  (1.0 = flat, <0.7 = steep decline)
Active users (latest month): {latest_active_users}
SDK version: {sdk_version}
SDK past sunset (April 30, 2026): {sdk_deprecated}
SDK has locale bug: {sdk_locale_bug}

--- Support Signals ---
P1 tickets (last 120 days): {p1_ticket_count}
Open/Escalated P1s: {p1_open_count}
Total open/escalated tickets: {open_escalated_count}
Avg P1 resolution time: {avg_p1_resolution_hours}

--- NPS ---
Score: {nps_score}/10  ({nps_tier})
Verbatim (translated): {verbatim_comment_translated}

--- CSM Signals ---
Competitor mentioned: {competitor_mentioned}  {competitor_names}
Exec escalation: {exec_escalation}
Champion at risk: {champion_at_risk}
Missed QBR: {missed_qbr}
Budget cut: {budget_cut}
Legal/Compliance blocker: {legal_or_compliance_blocker}
Downgrade risk: {downgrade_risk}
Expansion signal: {expansion_signal}
Most alarming quote: "{churn_verbatim}"

Raw CSM note: {raw_note}
"""


# ---------------------------------------------------------------------------
# Non-obvious cross-account insights
# ---------------------------------------------------------------------------

INSIGHTS_SYSTEM = """\
You are a senior BizOps strategist. Your job is to surface non-obvious,
pattern-level insights across a portfolio of at-risk renewals that a
simple rule-based system would completely miss.

Focus on:
- Hidden correlations (e.g., multiple accounts affected by the same product issue)
- Silent churn patterns (good NPS but declining usage)
- Ignored risk signals (e.g., untranslated comments, language barriers)
- Compound risks (e.g., SDK deprecation + unresolved P1 + competitor evaluation)
- Systemic issues (e.g., a CSM under pressure across multiple accounts)

Return ONLY valid JSON:
{
  "insights": [
    {
      "title": "short title",
      "description": "2-3 sentences explaining the pattern and why it matters",
      "affected_accounts": ["account names"],
      "severity": "critical" | "high" | "medium"
    }
  ]
}

Return 3-5 insights. Prioritise quality over quantity.
"""

INSIGHTS_USER = """\
Today: {today}

Here is a summary of all at-risk accounts renewing in the next 90 days:

{accounts_summary}

Changelog context (recent deprecations/breaking changes):
- SDK v3.x sunset: April 30, 2026 (already passed)
- Legacy editor removal: v4.4.0 (May 2026, imminent)
- Breaking response envelope change: v4.2.0
- Locale bug affected: SDK v4.0 and v4.1 — patched in v4.2.3
- Agent OS GA: v4.4.0 (May 2026)
"""
