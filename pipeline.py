"""
Pipeline orchestrator — runs the full Renewal Risk Intelligence pipeline
and returns a scored DataFrame with LLM explanations attached.

Can be imported by both the CLI (main.py) and the Streamlit app (app.py).
Results are cached to disk so re-running the UI doesn't re-call the LLM.
"""

import json
import pickle
from pathlib import Path
from datetime import date

import pandas as pd

from src.ingest import (
    load_accounts,
    load_usage,
    load_tickets,
    load_nps,
    parse_csm_notes,
    parse_changelog,
)
from src.features import build_feature_matrix
from src.risk_scorer import score_accounts
from src.llm_pipeline import (
    translate_nps_comments,
    extract_csm_signals,
    merge_csm_signals_by_account,
    generate_explanation,
    generate_portfolio_insights,
)

CACHE_PATH = Path(__file__).parent / ".pipeline_cache.pkl"


def run_pipeline(
    window_days: int = 90,
    as_of: date = date(2026, 5, 3),
    force_rerun: bool = False,
) -> tuple[pd.DataFrame, list[dict]]:
    """
    Returns (scored_df, insights_list).

    scored_df columns include all features + risk_score + risk_tier +
    csm_signals + explanation dict + translated NPS comment.

    Caches to disk so subsequent loads (e.g., Streamlit refreshes) are instant.
    """
    if not force_rerun and CACHE_PATH.exists():
        with open(CACHE_PATH, "rb") as f:
            return pickle.load(f)

    print("Loading raw data...")
    accounts  = load_accounts()
    usage     = load_usage()
    tickets   = load_tickets()
    nps       = load_nps()
    changelog = parse_changelog()

    print("Building feature matrix...")
    feature_df = build_feature_matrix(
        accounts, usage, tickets, nps, changelog,
        window_days=window_days, as_of=as_of,
    )

    print("Parsing CSM notes...")
    csm_notes = parse_csm_notes(accounts)

    print(f"Extracting signals from {len(csm_notes)} CSM note blocks via GPT-4o...")
    csm_notes_with_signals = extract_csm_signals(csm_notes)
    csm_signals_by_account = merge_csm_signals_by_account(csm_notes_with_signals)

    print("Translating non-English NPS comments...")
    nps_rows = nps[["account_id", "verbatim_comment"]].to_dict("records")
    nps_translated = translate_nps_comments(nps_rows)
    nps_translation_map = {
        r["account_id"]: r["verbatim_comment_translated"] for r in nps_translated
    }

    print("Scoring accounts...")
    scored_df = score_accounts(feature_df, csm_signals_by_account)

    # Attach translated NPS comments
    scored_df["verbatim_comment_translated"] = scored_df["account_id"].map(
        lambda aid: nps_translation_map.get(aid, scored_df.loc[
            scored_df["account_id"] == aid, "verbatim_comment"
        ].values[0] if not scored_df.loc[scored_df["account_id"] == aid, "verbatim_comment"].empty else "")
    )

    # Generate explanations for at-risk accounts (High + Medium)
    at_risk_mask = scored_df["risk_tier"].isin(["High", "Medium"])
    print(f"Generating LLM explanations for {at_risk_mask.sum()} at-risk accounts...")

    explanations = {}
    for _, row in scored_df[at_risk_mask].iterrows():
        row_dict = row.to_dict()
        row_dict["verbatim_comment_translated"] = nps_translation_map.get(
            row["account_id"], row.get("verbatim_comment", "")
        )
        exp = generate_explanation(row_dict)
        explanations[row["account_id"]] = exp

    scored_df["explanation"] = scored_df["account_id"].map(
        lambda aid: explanations.get(aid, {})
    )

    # Generate portfolio-level insights
    at_risk_records = scored_df[at_risk_mask].to_dict("records")
    for rec in at_risk_records:
        rec["verbatim_comment_translated"] = nps_translation_map.get(
            rec["account_id"], rec.get("verbatim_comment", "")
        )
    print("Generating portfolio-level non-obvious insights...")
    insights = generate_portfolio_insights(at_risk_records)

    # Cache results
    result = (scored_df, insights)
    with open(CACHE_PATH, "wb") as f:
        pickle.dump(result, f)

    return result


def clear_cache():
    if CACHE_PATH.exists():
        CACHE_PATH.unlink()
        print("Cache cleared.")
