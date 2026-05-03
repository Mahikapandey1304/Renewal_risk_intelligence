"""
Feature engineering module.

Computes deterministic, per-account signal features for every account
renewing within the specified window (default: 90 days from today).
"""

from datetime import date, timedelta

import pandas as pd

from .ingest import sdk_is_deprecated, sdk_has_locale_bug


TODAY = date(2026, 5, 3)  # pinned to assignment date


# ---------------------------------------------------------------------------
# Renewal window filter
# ---------------------------------------------------------------------------

def filter_renewing_accounts(
    accounts: pd.DataFrame,
    window_days: int = 90,
    as_of: date | None = None,
) -> pd.DataFrame:
    if as_of is None:
        as_of = TODAY
    cutoff = as_of + timedelta(days=window_days)
    # Include accounts whose contract ended recently (up to 30 days ago) —
    # they're overdue and almost certainly still relevant.
    start = as_of - timedelta(days=30)
    mask = (accounts["contract_end_date"].dt.date >= start) & \
           (accounts["contract_end_date"].dt.date <= cutoff)
    return accounts[mask].copy()


# ---------------------------------------------------------------------------
# Usage trend features
# ---------------------------------------------------------------------------

def compute_usage_features(
    usage: pd.DataFrame,
    as_of: date | None = None,
) -> pd.DataFrame:
    """
    For each account return:
      - usage_trend_ratio   : avg(last 3 months api_calls) / avg(first 3 months api_calls)
      - latest_active_users : active_users in the most recent month
      - avg_api_calls_recent: average api_calls over last 3 months
      - sdk_version         : most recent SDK version seen
      - usage_months_count  : number of months of data available
    """
    if as_of is None:
        as_of = TODAY

    as_of_ts = pd.Timestamp(as_of)
    usage = usage[usage["month"] <= as_of_ts].copy()
    usage = usage.sort_values(["account_id", "month"])

    rows = []
    for acct_id, grp in usage.groupby("account_id"):
        grp = grp.sort_values("month")
        n = len(grp)
        if n == 0:
            continue

        # Split into first half / last half (or first 3 / last 3 if ≥6 months)
        if n >= 6:
            early = grp.iloc[:3]["api_calls"].mean()
            recent = grp.iloc[-3:]["api_calls"].mean()
        elif n >= 2:
            mid = n // 2
            early = grp.iloc[:mid]["api_calls"].mean()
            recent = grp.iloc[mid:]["api_calls"].mean()
        else:
            early = grp.iloc[0]["api_calls"]
            recent = early

        trend_ratio = recent / early if early > 0 else 1.0

        # Active users trend
        early_users = grp.iloc[:max(1, n // 2)]["active_users"].mean() if n >= 2 else grp.iloc[0]["active_users"]
        recent_users = grp.iloc[-min(3, n):]["active_users"].mean()
        user_trend = recent_users / early_users if early_users > 0 else 1.0

        rows.append(
            {
                "account_id": acct_id,
                "usage_trend_ratio": round(trend_ratio, 3),
                "user_trend_ratio": round(user_trend, 3),
                "avg_api_calls_recent": round(recent, 1),
                "latest_active_users": int(grp.iloc[-1]["active_users"]),
                "sdk_version": grp.iloc[-1]["sdk_version"],
                "usage_months_count": n,
            }
        )

    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Support health features
# ---------------------------------------------------------------------------

def compute_support_features(
    tickets: pd.DataFrame,
    as_of: date | None = None,
    lookback_days: int = 120,
) -> pd.DataFrame:
    """
    For each account return:
      - p1_ticket_count         : P1 tickets in lookback window
      - p1_open_count           : P1 tickets currently Open/Escalated
      - open_escalated_count    : all Open or Escalated tickets
      - avg_p1_resolution_hours : avg resolution time for resolved P1s
      - has_unresolved_p1       : boolean
      - total_ticket_count      : total tickets in window
    """
    if as_of is None:
        as_of = TODAY

    cutoff = pd.Timestamp(as_of - timedelta(days=lookback_days))
    recent = tickets[tickets["created_date"] >= cutoff].copy()

    rows = []
    for acct_id, grp in recent.groupby("account_id"):
        p1 = grp[grp["priority"] == "P1"]
        open_esc = grp[grp["status"].isin(["Open", "Escalated"])]
        p1_open = p1[p1["status"].isin(["Open", "Escalated"])]
        p1_resolved = p1[p1["status"] == "Resolved"]

        avg_res = (
            p1_resolved["resolution_time_hours"].dropna().mean()
            if not p1_resolved.empty
            else None
        )

        rows.append(
            {
                "account_id": acct_id,
                "p1_ticket_count": len(p1),
                "p1_open_count": len(p1_open),
                "open_escalated_count": len(open_esc),
                "avg_p1_resolution_hours": round(avg_res, 1) if avg_res is not None else None,
                "has_unresolved_p1": len(p1_open) > 0,
                "total_ticket_count": len(grp),
            }
        )

    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# NPS features
# ---------------------------------------------------------------------------

def classify_nps(score: float | None) -> str:
    if score is None:
        return "unknown"
    if score <= 6:
        return "detractor"
    if score <= 8:
        return "passive"
    return "promoter"


def compute_nps_features(nps: pd.DataFrame) -> pd.DataFrame:
    """
    Returns per-account NPS score and tier.
    For accounts with multiple responses, uses the most recent (last row).
    """
    latest = nps.drop_duplicates("account_id", keep="last").copy()
    latest["nps_tier"] = latest["score"].apply(classify_nps)
    return latest.rename(columns={"score": "nps_score"})[
        ["account_id", "nps_score", "nps_tier", "verbatim_comment"]
    ]


# ---------------------------------------------------------------------------
# SDK / deprecation features
# ---------------------------------------------------------------------------

def compute_sdk_features(
    usage_features: pd.DataFrame,
    changelog: dict,
    as_of: date | None = None,
) -> pd.DataFrame:
    """
    Adds boolean deprecation risk flags to the usage features frame.
    """
    if as_of is None:
        as_of = TODAY

    def _dep(row):
        return sdk_is_deprecated(row["sdk_version"], changelog, as_of)

    def _locale(row):
        return sdk_has_locale_bug(row["sdk_version"], changelog)

    df = usage_features.copy()
    df["sdk_deprecated"] = df.apply(_dep, axis=1)
    df["sdk_locale_bug"] = df.apply(_locale, axis=1)
    return df


# ---------------------------------------------------------------------------
# Master feature join
# ---------------------------------------------------------------------------

def build_feature_matrix(
    accounts: pd.DataFrame,
    usage: pd.DataFrame,
    tickets: pd.DataFrame,
    nps: pd.DataFrame,
    changelog: dict,
    window_days: int = 90,
    as_of: date | None = None,
) -> pd.DataFrame:
    """
    Returns one row per account renewing within window_days, with all
    deterministic features joined.
    """
    if as_of is None:
        as_of = TODAY

    renewing = filter_renewing_accounts(accounts, window_days, as_of)

    usage_feats = compute_usage_features(usage, as_of)
    usage_feats = compute_sdk_features(usage_feats, changelog, as_of)
    support_feats = compute_support_features(tickets, as_of)
    nps_feats = compute_nps_features(nps)

    df = renewing.merge(usage_feats, on="account_id", how="left")
    df = df.merge(support_feats, on="account_id", how="left")
    df = df.merge(nps_feats, on="account_id", how="left")

    # Fill missing numeric features with neutral defaults
    df["usage_trend_ratio"] = df["usage_trend_ratio"].fillna(1.0)
    df["user_trend_ratio"] = df["user_trend_ratio"].fillna(1.0)
    df["p1_ticket_count"] = df["p1_ticket_count"].fillna(0).astype(int)
    df["p1_open_count"] = df["p1_open_count"].fillna(0).astype(int)
    df["open_escalated_count"] = df["open_escalated_count"].fillna(0).astype(int)
    df["has_unresolved_p1"] = df["has_unresolved_p1"].fillna(False)
    df["total_ticket_count"] = df["total_ticket_count"].fillna(0).astype(int)
    df["nps_score"] = df["nps_score"].fillna(7.0)  # neutral default
    df["nps_tier"] = df["nps_tier"].fillna("passive")
    df["verbatim_comment"] = df["verbatim_comment"].fillna("")
    df["sdk_deprecated"] = df["sdk_deprecated"].fillna(False)
    df["sdk_locale_bug"] = df["sdk_locale_bug"].fillna(False)
    df["sdk_version"] = df["sdk_version"].fillna("unknown")

    # Days to renewal (negative = already past due)
    df["days_to_renewal"] = (
        df["contract_end_date"].dt.date.apply(lambda d: (d - as_of).days)
    )

    return df
