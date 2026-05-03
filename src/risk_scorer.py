"""
Risk scoring module.

Takes the feature matrix + LLM signals and produces a composite risk_score
(0-100) and tier (High / Medium / Low) for each account.
"""

import pandas as pd
import numpy as np

# ---------------------------------------------------------------------------
# Scoring weights (must sum to 1.0)
# ---------------------------------------------------------------------------

WEIGHTS = {
    "usage_decline":     0.25,
    "support_health":    0.20,
    "nps":               0.15,
    "csm_qualitative":   0.25,
    "sdk_deprecation":   0.15,
}

TIER_THRESHOLDS = {
    "High":   65,
    "Medium": 40,
    "Low":    0,
}


# ---------------------------------------------------------------------------
# Individual component scorers (each returns 0-100, higher = riskier)
# ---------------------------------------------------------------------------

def _usage_decline_score(row: pd.Series) -> float:
    """
    Maps usage_trend_ratio to a risk score.
    ratio=1.0 → 0 risk, ratio=0.0 → 100 risk
    """
    ratio = float(row.get("usage_trend_ratio", 1.0))
    # Steep decline below 0.7 is high risk; growth (>1) is low risk
    if ratio >= 1.0:
        return 0.0
    if ratio <= 0.3:
        return 100.0
    # Linear between 0.3 and 1.0
    return round((1.0 - ratio) / 0.7 * 100, 1)


def _support_health_score(row: pd.Series) -> float:
    """
    Considers P1 count, open/escalated tickets, unresolved P1s.
    """
    score = 0.0
    p1_count = int(row.get("p1_ticket_count", 0))
    open_esc = int(row.get("open_escalated_count", 0))
    has_unresolved_p1 = bool(row.get("has_unresolved_p1", False))
    avg_res = row.get("avg_p1_resolution_hours")

    # P1 count contribution (caps at 50 for 5+ P1s)
    score += min(p1_count * 10, 50)

    # Open/escalated tickets
    score += min(open_esc * 8, 30)

    # Unresolved P1 penalty
    if has_unresolved_p1:
        score += 20

    # Slow resolution penalty (>72h average)
    if avg_res is not None and avg_res > 72:
        score += 10

    return min(score, 100.0)


def _nps_score_to_risk(row: pd.Series) -> float:
    """Maps NPS score (0-10) to risk (0-100). Detractors are highest risk."""
    score = float(row.get("nps_score", 7.0))
    if pd.isna(score):
        return 30.0  # neutral unknown
    # NPS 10 → 0 risk, NPS 0 → 100 risk
    return round((10 - score) / 10 * 100, 1)


def _csm_qualitative_score(row: pd.Series) -> float:
    """
    Converts extracted CSM signals to a risk score.
    Expansion signals reduce risk.
    """
    signals = row.get("csm_signals", {})
    if not signals:
        return 0.0

    score = 0.0

    # High-impact negative signals
    if signals.get("exec_escalation"):         score += 25
    if signals.get("competitor_mentioned"):    score += 20
    if signals.get("champion_at_risk"):        score += 20
    if signals.get("budget_cut"):              score += 15
    if signals.get("legal_or_compliance_blocker"): score += 20
    if signals.get("missed_qbr"):              score += 10
    if signals.get("downgrade_risk"):          score += 10
    if signals.get("churn_verbatim"):          score += 15  # verbatim churn signal

    # Positive signals reduce risk
    if signals.get("expansion_signal"):        score -= 20

    return max(min(score, 100.0), 0.0)


def _sdk_deprecation_score(row: pd.Series) -> float:
    """
    SDK v3.x past sunset = critical. Locale bug = moderate.
    """
    score = 0.0
    if row.get("sdk_deprecated", False):
        score += 80  # already past sunset — serious
    if row.get("sdk_locale_bug", False):
        score += 30
    return min(score, 100.0)


# ---------------------------------------------------------------------------
# Composite scorer
# ---------------------------------------------------------------------------

def compute_risk_score(row: pd.Series) -> float:
    components = {
        "usage_decline":     _usage_decline_score(row),
        "support_health":    _support_health_score(row),
        "nps":               _nps_score_to_risk(row),
        "csm_qualitative":   _csm_qualitative_score(row),
        "sdk_deprecation":   _sdk_deprecation_score(row),
    }
    composite = sum(WEIGHTS[k] * v for k, v in components.items())
    return round(composite, 1)


def assign_tier(score: float) -> str:
    if score >= TIER_THRESHOLDS["High"]:
        return "High"
    if score >= TIER_THRESHOLDS["Medium"]:
        return "Medium"
    return "Low"


# ---------------------------------------------------------------------------
# Score entire feature matrix
# ---------------------------------------------------------------------------

def score_accounts(
    feature_matrix: pd.DataFrame,
    csm_signals_by_account: dict[int, dict],
) -> pd.DataFrame:
    """
    Attaches risk_score, risk_tier, and component scores to the feature matrix.
    Returns sorted DataFrame (High first, then by ARR desc).
    """
    df = feature_matrix.copy()

    # Attach CSM signals as a column of dicts
    df["csm_signals"] = df["account_id"].map(
        lambda aid: csm_signals_by_account.get(aid, {})
    )
    df["raw_note"] = df["account_id"].map(
        lambda aid: csm_signals_by_account.get(aid, {}).get("raw_note", "")
    )

    # Compute components
    df["score_usage"]   = df.apply(_usage_decline_score, axis=1)
    df["score_support"] = df.apply(_support_health_score, axis=1)
    df["score_nps"]     = df.apply(_nps_score_to_risk, axis=1)
    df["score_csm"]     = df.apply(_csm_qualitative_score, axis=1)
    df["score_sdk"]     = df.apply(_sdk_deprecation_score, axis=1)

    df["risk_score"] = df.apply(compute_risk_score, axis=1)
    df["risk_tier"]  = df["risk_score"].apply(assign_tier)

    # Sort: tier order then ARR descending
    tier_order = {"High": 0, "Medium": 1, "Low": 2}
    df["_tier_rank"] = df["risk_tier"].map(tier_order)
    df = df.sort_values(["_tier_rank", "arr"], ascending=[True, False])
    df = df.drop(columns=["_tier_rank"]).reset_index(drop=True)

    return df
