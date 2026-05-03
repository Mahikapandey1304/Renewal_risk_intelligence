"""
Streamlit demo app — Renewal Risk Intelligence Dashboard.

Run with:
    streamlit run app.py
"""

import streamlit as st
import pandas as pd
from pipeline import run_pipeline, clear_cache

# ---------------------------------------------------------------------------
# Page config
# ---------------------------------------------------------------------------

st.set_page_config(
    page_title="Renewal Risk Intelligence",
    page_icon=None,
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# Global CSS — white + cyan palette, no emojis, clean typography
# ---------------------------------------------------------------------------

st.markdown(
    """
    <style>
    /* ── Global reset ── */
    html, body, [class*="css"] {
        font-family: 'Inter', 'Segoe UI', sans-serif;
        color: #1a1a2e;
    }
    .stApp,
    [data-testid="stAppViewContainer"],
    [data-testid="stMain"],
    [data-testid="block-container"],
    .main, .block-container {
        background-color: #ffffff !important;
    }
    /* force all non-sidebar text to dark */
    [data-testid="stMain"] p,
    [data-testid="stMain"] span,
    [data-testid="stMain"] label,
    [data-testid="stMain"] div {
        color: #1a1a2e;
    }

    /* ── Sidebar ── */
    section[data-testid="stSidebar"] {
        background: linear-gradient(180deg, #0a0f2c 0%, #0d1b4b 100%);
    }
    section[data-testid="stSidebar"] * {
        color: #e0f7fa !important;
    }
    section[data-testid="stSidebar"] .stButton > button {
        background: #00bcd4;
        color: #0a0f2c;
        border: none;
        border-radius: 6px;
        font-weight: 700;
        width: 100%;
        padding: 8px 0;
    }
    section[data-testid="stSidebar"] .stButton > button:hover {
        background: #00e5ff;
    }
    section[data-testid="stSidebar"] hr {
        border-color: rgba(255,255,255,0.15) !important;
    }

    /* ── Main header ── */
    .page-header {
        padding: 28px 0 8px 0;
        border-bottom: 3px solid #00bcd4;
        margin-bottom: 24px;
    }
    .page-header h1 {
        font-size: 2.1rem;
        font-weight: 800;
        letter-spacing: -0.5px;
        color: #0a0f2c;
        margin: 0;
    }
    .page-header p {
        color: #546e7a;
        margin: 4px 0 0 0;
        font-size: 0.95rem;
    }

    /* ── KPI cards ── */
    .kpi-row { display: flex; gap: 16px; margin-bottom: 24px; }
    .kpi-card {
        flex: 1;
        background: #ffffff;
        border-radius: 12px;
        padding: 18px 20px;
        border: 1px solid #e0e0e0;
        box-shadow: 0 1px 4px rgba(0,0,0,0.06);
    }
    .kpi-card .kpi-label {
        font-size: 0.75rem;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.08em;
        color: #78909c;
        margin-bottom: 4px;
    }
    .kpi-card .kpi-value {
        font-size: 1.85rem;
        font-weight: 800;
        color: #0a0f2c;
        line-height: 1;
    }
    .kpi-card .kpi-sub {
        font-size: 0.78rem;
        color: #546e7a;
        margin-top: 4px;
    }
    .kpi-card.danger .kpi-value { color: #e53935; }
    .kpi-card.warn   .kpi-value { color: #f57c00; }
    .kpi-card.safe   .kpi-value { color: #00897b; }
    .kpi-card.cyan   .kpi-value { color: #0097a7; }

    /* ── Tier badge pills ── */
    .badge {
        display: inline-block;
        padding: 3px 12px;
        border-radius: 20px;
        font-size: 0.75rem;
        font-weight: 700;
        letter-spacing: 0.06em;
        text-transform: uppercase;
    }
    .badge-high   { background: #ffebee; color: #c62828; border: 1px solid #ef9a9a; }
    .badge-medium { background: #fff3e0; color: #e65100; border: 1px solid #ffcc80; }
    .badge-low    { background: #e0f2f1; color: #00695c; border: 1px solid #80cbc4; }

    /* ── Section headers ── */
    .section-title {
        font-size: 0.75rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.1em;
        color: #00bcd4;
        border-bottom: 1px solid #e0f7fa;
        padding-bottom: 6px;
        margin: 20px 0 12px 0;
    }

    /* ── Signal cards ── */
    .signal-card {
        background: #ffffff;
        border: 1px solid #e0e0e0;
        border-radius: 10px;
        padding: 16px 18px;
        margin-bottom: 10px;
        box-shadow: 0 1px 3px rgba(0,0,0,0.05);
    }
    .signal-card.alert {
        border-left: 4px solid #e53935;
        background: #fff8f8;
    }
    .signal-card.warn {
        border-left: 4px solid #f57c00;
        background: #fffaf5;
    }
    .signal-card.good {
        border-left: 4px solid #00897b;
        background: #f0faf9;
    }
    .signal-card.info {
        border-left: 4px solid #00bcd4;
        background: #f0fbff;
    }

    /* ── Score bar ── */
    .score-bar-wrap { background: #eceff1; border-radius: 6px; height: 10px; margin: 4px 0 12px 0; }
    .score-bar-fill { height: 10px; border-radius: 6px; }

    /* ── Insight cards ── */
    .insight-card {
        background: #ffffff;
        border: 1px solid #e0e0e0;
        border-radius: 12px;
        padding: 20px 22px;
        margin-bottom: 16px;
        box-shadow: 0 1px 4px rgba(0,0,0,0.06);
    }
    .insight-card.critical { border-left: 5px solid #c62828; }
    .insight-card.high     { border-left: 5px solid #f57c00; }
    .insight-card.medium   { border-left: 5px solid #0097a7; }
    .insight-card .insight-title {
        font-size: 1rem;
        font-weight: 700;
        color: #0a0f2c;
        margin-bottom: 8px;
    }
    .insight-card .insight-sev {
        font-size: 0.7rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.08em;
        padding: 2px 8px;
        border-radius: 4px;
        display: inline-block;
        margin-bottom: 10px;
    }
    .sev-critical { background: #ffebee; color: #c62828; }
    .sev-high     { background: #fff3e0; color: #e65100; }
    .sev-medium   { background: #e0f7fa; color: #00695c; }

    /* ── Tabs ── */
    .stTabs [data-baseweb="tab-list"] {
        gap: 4px;
        border-bottom: 2px solid #e0e0e0;
    }
    .stTabs [data-baseweb="tab"] {
        font-weight: 600;
        font-size: 0.85rem;
        color: #546e7a;
        padding: 10px 18px;
        border-radius: 6px 6px 0 0;
    }
    .stTabs [aria-selected="true"] {
        color: #0097a7 !important;
        border-bottom: 3px solid #00bcd4 !important;
        background: #f0fbff !important;
    }

    /* ── Dataframe ── */
    [data-testid="stDataFrame"] { border-radius: 10px; overflow: hidden; }

    /* ── Quote block ── */
    .quote {
        background: #f0fbff;
        border-left: 3px solid #00bcd4;
        padding: 10px 16px;
        border-radius: 0 8px 8px 0;
        font-style: italic;
        color: #37474f;
        margin: 8px 0;
    }

    /* ── Hide streamlit branding ── */
    #MainMenu { visibility: hidden; }
    footer    { visibility: hidden; }
    </style>
    """,
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

TIER_COLORS = {
    "High":   "#e53935",
    "Medium": "#f57c00",
    "Low":    "#00897b",
}
URGENCY_COLORS = {
    "immediate":    "#c62828",
    "this_week":    "#f57c00",
    "this_quarter": "#0097a7",
}
URGENCY_LABELS = {
    "immediate":    "IMMEDIATE",
    "this_week":    "THIS WEEK",
    "this_quarter": "THIS QUARTER",
}


def tier_badge_html(tier: str) -> str:
    cls = {"High": "badge-high", "Medium": "badge-medium", "Low": "badge-low"}.get(tier, "badge-low")
    return f'<span class="badge {cls}">{tier}</span>'


def color_tier_cell(val):
    """pandas Styler .map() compatible — uses map not applymap."""
    c = TIER_COLORS.get(val, "#1a1a2e")
    return f"color: {c}; font-weight: 700;"


# ---------------------------------------------------------------------------
# Load data
# ---------------------------------------------------------------------------

@st.cache_data(show_spinner="Running Renewal Risk pipeline — calling GPT-4o, please wait...")
def load_data():
    return run_pipeline()


# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------

with st.sidebar:
    st.markdown(
        '<div style="font-size:1.1rem;font-weight:800;letter-spacing:0.04em;'
        'color:#00e5ff;padding:16px 0 4px 0;">RENEWAL RISK ENGINE</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div style="font-size:0.72rem;color:#90caf9;margin-bottom:20px;">'
        'Powered by GPT-4o</div>',
        unsafe_allow_html=True,
    )

    if st.button("Refresh — Re-run LLM Pipeline"):
        clear_cache()
        st.cache_data.clear()
        st.rerun()

    st.markdown("<hr/>", unsafe_allow_html=True)
    st.markdown(
        '<div style="font-size:0.72rem;font-weight:700;text-transform:uppercase;'
        'letter-spacing:0.1em;color:#80deea;margin-bottom:8px;">Filters</div>',
        unsafe_allow_html=True,
    )

    tier_filter = st.multiselect(
        "Risk Tier",
        options=["High", "Medium", "Low"],
        default=["High", "Medium", "Low"],
    )

    st.markdown("<hr/>", unsafe_allow_html=True)
    st.markdown(
        '<div style="font-size:0.78rem;line-height:1.8;color:#b2ebf2;">'
        '<b>Date:</b> May 3, 2026<br>'
        '<b>Window:</b> 90 days<br>'
        '<b>Model:</b> GPT-4o<br>'
        '<b>Accounts:</b> 120 total'
        '</div>',
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# Page header
# ---------------------------------------------------------------------------

st.markdown(
    '<div class="page-header">'
    '<h1>RENEWAL RISK INTELLIGENCE</h1>'
    '<p>Identifies at-risk renewals in the next 90 days using usage trends, support signals, NPS, and CSM notes.</p>'
    '</div>',
    unsafe_allow_html=True,
)

try:
    df, insights = load_data()
except EnvironmentError as e:
    st.error(f"Configuration error: {e}")
    st.info("Create a .env file in the project root with OPENAI_API_KEY=sk-...")
    st.stop()

filtered = df[df["risk_tier"].isin(tier_filter)].copy() if tier_filter else df.copy()

# ---------------------------------------------------------------------------
# Tabs
# ---------------------------------------------------------------------------

tab_list, tab_detail, tab_insights = st.tabs(
    ["Risk List", "Account Detail", "Non-Obvious Insights"]
)

# ---------------------------------------------------------------------------
# Tab 1 — Risk List
# ---------------------------------------------------------------------------

with tab_list:
    total     = len(df)
    high_count = int((df["risk_tier"] == "High").sum())
    med_count  = int((df["risk_tier"] == "Medium").sum())
    low_count  = int((df["risk_tier"] == "Low").sum())
    high_arr   = int(df[df["risk_tier"] == "High"]["arr"].sum())
    total_arr  = int(df["arr"].sum())

    st.markdown(
        f"""
        <div class="kpi-row">
          <div class="kpi-card cyan">
            <div class="kpi-label">Renewing in 90 Days</div>
            <div class="kpi-value">{total}</div>
            <div class="kpi-sub">Total ARR: ${total_arr:,}</div>
          </div>
          <div class="kpi-card danger">
            <div class="kpi-label">High Risk</div>
            <div class="kpi-value">{high_count}</div>
            <div class="kpi-sub">${high_arr:,} ARR exposed</div>
          </div>
          <div class="kpi-card warn">
            <div class="kpi-label">Medium Risk</div>
            <div class="kpi-value">{med_count}</div>
            <div class="kpi-sub">Needs monitoring</div>
          </div>
          <div class="kpi-card safe">
            <div class="kpi-label">Low Risk</div>
            <div class="kpi-value">{low_count}</div>
            <div class="kpi-sub">On track</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Build display table
    display_cols = [
        "account_name", "account_id", "arr", "contract_end_date",
        "days_to_renewal", "risk_tier", "risk_score",
        "usage_trend_ratio", "p1_ticket_count", "open_escalated_count",
        "nps_score", "sdk_version", "sdk_deprecated",
    ]
    display_df = filtered[display_cols].copy()
    display_df["contract_end_date"] = display_df["contract_end_date"].dt.strftime("%Y-%m-%d")
    display_df["arr"]               = display_df["arr"].apply(lambda x: f"${x:,}")
    display_df["usage_trend_ratio"] = display_df["usage_trend_ratio"].apply(lambda x: f"{x:.2f}x")
    display_df["risk_score"]        = display_df["risk_score"].apply(lambda x: f"{x:.0f}")
    display_df.columns = [
        "Account", "ID", "ARR", "Renewal Date", "Days",
        "Tier", "Score", "Usage Trend", "P1 Tickets", "Open/Esc",
        "NPS", "SDK", "Deprecated",
    ]

    # Use .map() — applymap was removed in pandas 2.1+
    styled = display_df.style.map(color_tier_cell, subset=["Tier"])
    st.dataframe(styled, width='stretch', hide_index=True)

    csv_data = filtered.drop(columns=["csm_signals", "explanation"], errors="ignore")
    st.download_button(
        "Download CSV Report",
        csv_data.to_csv(index=False).encode(),
        file_name="renewal_risk_report.csv",
        mime="text/csv",
    )


# ---------------------------------------------------------------------------
# Tab 2 — Account Detail
# ---------------------------------------------------------------------------

with tab_detail:
    high_accounts = df[df["risk_tier"] == "High"]["account_name"].tolist()
    all_accounts  = df["account_name"].tolist()
    default_acct  = high_accounts[0] if high_accounts else all_accounts[0]

    selected_name = st.selectbox(
        "Select account",
        options=all_accounts,
        index=all_accounts.index(default_acct),
    )

    row       = df[df["account_name"] == selected_name].iloc[0]
    tier      = row["risk_tier"]
    tc        = TIER_COLORS.get(tier, "#1a1a2e")
    signals   = row.get("csm_signals") or {}
    exp       = row.get("explanation") or {}
    days      = row.get("days_to_renewal", 0)
    days_str  = f"{int(days)}d OVERDUE" if isinstance(days, (int, float)) and days < 0 else f"{int(days)} days"

    # ── Account header card ──
    st.markdown(
        f"""
        <div class="signal-card" style="border-left:5px solid {tc}; margin-bottom:20px;">
          <div style="display:flex; align-items:center; gap:14px; flex-wrap:wrap;">
            <div>
              <div style="font-size:1.35rem;font-weight:800;color:#0a0f2c;">{row['account_name']}</div>
              <div style="font-size:0.8rem;color:#78909c;">
                ID: {row['account_id']} &nbsp;|&nbsp; {row['plan_tier']} Plan &nbsp;|&nbsp;
                {row['industry']} &nbsp;|&nbsp; {row['region']} &nbsp;|&nbsp; CSM: {row['csm_name']}
              </div>
            </div>
            <div style="margin-left:auto; text-align:right;">
              {tier_badge_html(tier)}
            </div>
          </div>
          <div style="display:flex; gap:32px; margin-top:16px; flex-wrap:wrap;">
            <div><div style="font-size:0.7rem;color:#78909c;text-transform:uppercase;font-weight:600;">ARR</div>
                 <div style="font-size:1.4rem;font-weight:800;color:#0a0f2c;">${row['arr']:,}</div></div>
            <div><div style="font-size:0.7rem;color:#78909c;text-transform:uppercase;font-weight:600;">Risk Score</div>
                 <div style="font-size:1.4rem;font-weight:800;color:{tc};">{row['risk_score']:.0f}<span style="font-size:0.85rem;color:#78909c;">/100</span></div></div>
            <div><div style="font-size:0.7rem;color:#78909c;text-transform:uppercase;font-weight:600;">Days to Renewal</div>
                 <div style="font-size:1.4rem;font-weight:800;color:{'#c62828' if isinstance(days,(int,float)) and days < 14 else '#0a0f2c'};">{days_str}</div></div>
            <div><div style="font-size:0.7rem;color:#78909c;text-transform:uppercase;font-weight:600;">NPS</div>
                 <div style="font-size:1.4rem;font-weight:800;color:#0a0f2c;">{row.get('nps_score','—')}<span style="font-size:0.85rem;color:#78909c;">/10</span></div></div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # ── GPT-4o Assessment (prominent) ──
    if exp and exp.get("risk_summary"):
        urgency    = exp.get("urgency", "this_quarter")
        urg_color  = URGENCY_COLORS.get(urgency, "#0097a7")
        urg_label  = URGENCY_LABELS.get(urgency, urgency.upper())
        top_sigs   = exp.get("top_signals", [])
        rec_action = exp.get("recommended_action", "")

        st.markdown('<div class="section-title">GPT-4O RISK ASSESSMENT</div>', unsafe_allow_html=True)
        st.markdown(
            f"""
            <div class="signal-card info" style="border-left:4px solid {urg_color};">
              <div style="margin-bottom:10px;">
                <span style="background:{urg_color};color:#fff;font-size:0.7rem;font-weight:700;
                  letter-spacing:0.08em;text-transform:uppercase;padding:3px 10px;border-radius:4px;">
                  {urg_label}
                </span>
              </div>
              <div style="font-size:0.95rem;color:#1a1a2e;line-height:1.6;margin-bottom:12px;">
                {exp['risk_summary']}
              </div>
              {''.join(f'<div style="font-size:0.85rem;color:#37474f;margin:3px 0;">&#8250; {s}</div>' for s in top_sigs)}
              <div style="margin-top:14px;padding:10px 14px;background:#e0f7fa;border-radius:8px;
                font-size:0.88rem;color:#004d40;font-weight:600;">
                Recommended Action: {rec_action}
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    # ── Score breakdown + signals ──
    col_a, col_b = st.columns(2)

    with col_a:
        st.markdown('<div class="section-title">RISK SCORE BREAKDOWN</div>', unsafe_allow_html=True)
        components = [
            ("Usage Decline",    row.get("score_usage", 0),   0.25),
            ("Support Health",   row.get("score_support", 0), 0.20),
            ("NPS",              row.get("score_nps", 0),     0.15),
            ("CSM Qualitative",  row.get("score_csm", 0),     0.25),
            ("SDK Deprecation",  row.get("score_sdk", 0),     0.15),
        ]
        for label, raw, weight in components:
            weighted = raw * weight
            bar_color = "#e53935" if raw >= 70 else ("#f57c00" if raw >= 40 else "#00897b")
            st.markdown(
                f"""
                <div style="margin-bottom:10px;">
                  <div style="display:flex;justify-content:space-between;font-size:0.8rem;margin-bottom:3px;">
                    <span style="color:#37474f;font-weight:600;">{label} <span style="color:#90a4ae;">({int(weight*100)}%)</span></span>
                    <span style="font-weight:700;color:{bar_color};">{raw:.0f}/100 &rarr; {weighted:.1f}pts</span>
                  </div>
                  <div class="score-bar-wrap">
                    <div class="score-bar-fill" style="width:{min(raw,100):.0f}%;background:{bar_color};"></div>
                  </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        st.markdown('<div class="section-title">USAGE & SDK</div>', unsafe_allow_html=True)
        sdk_ver = row.get("sdk_version", "N/A")
        sdk_dep = row.get("sdk_deprecated", False)
        trend   = row.get("usage_trend_ratio", 1.0)
        trend_color = "#e53935" if trend < 0.7 else ("#f57c00" if trend < 0.9 else "#00897b")
        st.markdown(
            f"""
            <div class="signal-card {'alert' if sdk_dep else 'info'}">
              <div style="font-size:0.82rem;line-height:2;">
                <div><b>Usage trend (last 3 vs first 3 months):</b>
                  <span style="color:{trend_color};font-weight:700;">{trend:.2f}x</span></div>
                <div><b>Active users (latest month):</b> {row.get('latest_active_users','N/A')}</div>
                <div><b>SDK version:</b> {sdk_ver}</div>
                {'<div style="color:#c62828;font-weight:700;margin-top:6px;">SDK v3.x SUNSET PASSED — running unpatched code in production (as of April 30, 2026)</div>' if sdk_dep else ''}
                {'<div style="color:#f57c00;font-weight:600;margin-top:4px;">Known locale fallback bug — patched in v4.2.3</div>' if row.get('sdk_locale_bug') else ''}
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.markdown('<div class="section-title">SUPPORT HEALTH</div>', unsafe_allow_html=True)
        p1_count  = int(row.get("p1_ticket_count", 0))
        p1_open   = int(row.get("p1_open_count", 0))
        open_esc  = int(row.get("open_escalated_count", 0))
        avg_res   = row.get("avg_p1_resolution_hours")
        supp_cls  = "alert" if p1_open > 0 else ("warn" if p1_count > 2 else "good")
        st.markdown(
            f"""
            <div class="signal-card {supp_cls}">
              <div style="font-size:0.82rem;line-height:2;">
                <div><b>P1 tickets (last 120 days):</b> {p1_count}</div>
                <div><b>Open / Escalated P1s:</b> <span style="{'color:#c62828;font-weight:700;' if p1_open>0 else ''}">{p1_open}</span></div>
                <div><b>Total open / escalated:</b> {open_esc}</div>
                {'<div><b>Avg P1 resolution:</b> ' + f'{avg_res:.1f}h</div>' if avg_res is not None else ''}
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with col_b:
        st.markdown('<div class="section-title">NPS SIGNAL</div>', unsafe_allow_html=True)
        nps_score  = row.get("nps_score")
        nps_tier_v = row.get("nps_tier", "passive")
        verbatim   = row.get("verbatim_comment_translated") or row.get("verbatim_comment", "")
        nps_color  = "#e53935" if nps_tier_v == "detractor" else ("#78909c" if nps_tier_v == "passive" else "#00897b")
        nps_score_str = f"{float(nps_score):.0f}" if nps_score is not None else "—"
        nps_card_cls  = "alert" if nps_tier_v == "detractor" else "info"
        verbatim_html = f'<div class="quote">{verbatim}</div>' if verbatim else ""
        st.markdown(
            f"""
            <div class="signal-card {nps_card_cls}">
              <div style="font-size:0.82rem;line-height:2;">
                <div><b>Score:</b>
                  <span style="color:{nps_color};font-weight:700;font-size:1.1rem;">{nps_score_str}</span>
                  /10 — <span style="text-transform:uppercase;font-weight:600;color:{nps_color};">{nps_tier_v}</span>
                </div>
              </div>
              {verbatim_html}
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.markdown('<div class="section-title">CSM SIGNALS</div>', unsafe_allow_html=True)
        if signals:
            bool_signals = [
                ("Competitor Mentioned",       signals.get("competitor_mentioned", False),       "alert"),
                ("Exec Escalation",            signals.get("exec_escalation", False),            "alert"),
                ("Champion at Risk",           signals.get("champion_at_risk", False),           "alert"),
                ("Budget Cut",                 signals.get("budget_cut", False),                 "warn"),
                ("Missed QBR",                 signals.get("missed_qbr", False),                 "warn"),
                ("Legal / Compliance Blocker", signals.get("legal_or_compliance_blocker", False),"warn"),
                ("Downgrade Risk",             signals.get("downgrade_risk", False),             "warn"),
                ("Expansion Signal",           signals.get("expansion_signal", False),           "good"),
            ]
            for label, val, cls in bool_signals:
                if val:
                    dot_color = "#e53935" if cls == "alert" else ("#f57c00" if cls == "warn" else "#00897b")
                    st.markdown(
                        f'<div class="signal-card {cls}" style="padding:10px 14px;margin-bottom:6px;">'
                        f'<span style="color:{dot_color};font-weight:700;font-size:0.82rem;">{label}</span>'
                        f'</div>',
                        unsafe_allow_html=True,
                    )

            comps = signals.get("competitor_names", [])
            if comps:
                st.markdown(
                    f'<div style="font-size:0.8rem;color:#546e7a;margin:4px 0 10px 2px;">'
                    f'Competitors: <b>{", ".join(comps)}</b></div>',
                    unsafe_allow_html=True,
                )

            churn_verbatim = signals.get("churn_verbatim", "")
            if churn_verbatim:
                st.markdown(
                    f'<div class="signal-card alert" style="margin-top:8px;">'
                    f'<div style="font-size:0.72rem;font-weight:700;text-transform:uppercase;'
                    f'letter-spacing:0.08em;color:#c62828;margin-bottom:6px;">Most Alarming Quote</div>'
                    f'<div class="quote" style="border-color:#e53935;">{churn_verbatim}</div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )
        else:
            st.markdown(
                '<div style="color:#90a4ae;font-size:0.85rem;">No CSM notes matched for this account.</div>',
                unsafe_allow_html=True,
            )

        # Raw CSM notes
        raw_note = signals.get("raw_note", "") if signals else ""
        if raw_note:
            with st.expander("View Raw CSM Notes"):
                st.text(raw_note[:1000] + ("..." if len(raw_note) > 1000 else ""))


# ---------------------------------------------------------------------------
# Tab 3 — Non-Obvious Insights
# ---------------------------------------------------------------------------

with tab_insights:
    st.markdown(
        '<div class="section-title">NON-OBVIOUS PORTFOLIO INSIGHTS</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div style="font-size:0.85rem;color:#546e7a;margin-bottom:20px;">'
        'Patterns identified by analyzing all at-risk accounts together — '
        'the kind of signal a rule-based system would miss.'
        '</div>',
        unsafe_allow_html=True,
    )

    if not insights:
        st.info("No insights generated. Run the pipeline with at least one at-risk account.")
    else:
        sev_label_map = {"critical": "CRITICAL", "high": "HIGH", "medium": "MEDIUM"}
        for ins in insights:
            sev       = ins.get("severity", "medium")
            sev_class = f"sev-{sev}"
            ins_class = sev
            affected  = ins.get("affected_accounts", [])
            st.markdown(
                f"""
                <div class="insight-card {ins_class}">
                  <div class="insight-title">{ins.get('title','')}</div>
                  <span class="insight-sev {sev_class}">{sev_label_map.get(sev, sev)}</span>
                  <div style="font-size:0.88rem;color:#37474f;line-height:1.65;margin-bottom:12px;">
                    {ins.get('description','')}
                  </div>
                  {f'<div style="font-size:0.78rem;color:#546e7a;"><b>Affected accounts:</b> {", ".join(affected)}</div>' if affected else ''}
                </div>
                """,
                unsafe_allow_html=True,
            )
