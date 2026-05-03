# Renewal Risk Intelligence Engine

A working prototype that identifies at-risk renewals from multi-modal account signals, scores them, and explains *why* — built with Python + GPT-4o + Streamlit.

---

## Setup & Run (Step-by-Step)

Follow these steps exactly to get the project running from scratch.

### Prerequisites

- **Python 3.10 or higher** — check with `python --version`
- **An OpenAI API key** with access to `gpt-4o`
- **Git** (optional, only needed to clone)

---

### Step 1 — Get the project files

If you downloaded the ZIP, unzip it and open a terminal inside the project folder:

```
renewal_intelligence_takehome/
├── accounts.csv
├── usage_metrics.csv
├── support_tickets.csv
├── csm_notes.txt
├── nps_responses.csv
├── changelog.md
├── app.py
├── main.py
├── pipeline.py
├── requirements.txt
├── src/
│   ├── ingest.py
│   ├── features.py
│   ├── llm_pipeline.py
│   ├── prompts.py
│   └── risk_scorer.py
└── .streamlit/
    └── config.toml
```

---

### Step 2 — Create a virtual environment

**macOS / Linux:**
```bash
python3 -m venv venv
source venv/bin/activate
```

**Windows (PowerShell):**
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

**Windows (Command Prompt):**
```cmd
python -m venv venv
venv\Scripts\activate.bat
```

You should see `(venv)` at the start of your terminal prompt after activation.

---

### Step 3 — Install dependencies

With the virtual environment active:

```bash
pip install -r requirements.txt
```

This installs: `pandas`, `openai`, `streamlit`, `rapidfuzz`, `python-dotenv`, `rich`.

---

### Step 4 — Add your OpenAI API key

Copy the example env file and add your key:

**macOS / Linux:**
```bash
cp .env.example .env
```

**Windows (PowerShell):**
```powershell
Copy-Item .env.example .env
```

Then open `.env` in any text editor and replace the placeholder:

```
OPENAI_API_KEY=sk-your-actual-key-here
```

> The app uses `python-dotenv` to load this automatically. Never commit `.env` to version control.

---

### Step 5 — Run the Streamlit dashboard (recommended)

```bash
streamlit run app.py
```

Then open **http://localhost:8501** in your browser.

> **First run:** The pipeline makes GPT-4o API calls (CSM extraction, NPS translation, per-account explanations, portfolio insights). This takes ~1–2 minutes and costs roughly $0.10–0.20.  
> **Subsequent runs:** Results are cached to `.pipeline_cache.pkl` — loads instantly.

---

### Step 6 (alternative) — Use the CLI

If you prefer the terminal over the browser:

```bash
# Show all 35 accounts renewing in the next 90 days
python main.py

# Drill into a specific account by ID
python main.py --account 1007

# Filter results by risk tier
python main.py --tier High

# Show portfolio-level insights only
python main.py --insights

# Force a full re-run (clears the cache, re-calls GPT-4o)
python main.py --refresh
```

---

### Clearing the cache

To force GPT-4o to re-process all data (e.g. after changing prompts):

```bash
# Via CLI flag
python main.py --refresh

# Or delete manually
rm .pipeline_cache.pkl          # macOS / Linux
del .pipeline_cache.pkl         # Windows
```

Or click **"Refresh — Re-run LLM Pipeline"** in the Streamlit sidebar.

---

---

## Architecture

```
┌──────────────────────────────────────────────────────────────┐
│                      Data Sources                            │
│  accounts.csv  usage_metrics.csv  support_tickets.csv        │
│  csm_notes.txt  nps_responses.csv  changelog.md              │
└───────────────────────────┬──────────────────────────────────┘
                            │
                    ┌───────▼────────┐
                    │  src/ingest.py │  Load, parse, fuzzy-match
                    └───────┬────────┘  account names → IDs
                            │
                    ┌───────▼─────────┐
                    │ src/features.py │  Deterministic feature
                    └───────┬─────────┘  engineering per account
                            │
              ┌─────────────▼───────────────┐
              │     src/llm_pipeline.py      │  GPT-4o calls:
              │  + src/prompts.py            │  • Translate NPS
              └─────────────┬───────────────┘  • Extract CSM signals
                            │                  • Explain per account
                    ┌───────▼──────────┐       • Portfolio insights
                    │src/risk_scorer.py│  Weighted composite score
                    └───────┬──────────┘  + tier assignment
                            │
               ┌────────────┴────────────┐
               ▼                         ▼
           main.py                    app.py
         (Rich CLI)             (Streamlit dashboard)
```

### Module responsibilities

| Module | Role |
|---|---|
| `src/ingest.py` | Load CSVs, parse CSM notes (split on `---`, fuzzy-match names → IDs via rapidfuzz), extract changelog deprecation rules |
| `src/features.py` | Filter 90-day renewal window; compute usage trend ratio, support health scores, NPS classification, SDK deprecation flags |
| `src/prompts.py` | Prompt templates for all GPT-4o calls (kept separate for easy iteration) |
| `src/llm_pipeline.py` | All GPT-4o calls: NPS translation, CSM signal extraction (JSON mode), per-account risk explanations, portfolio insights |
| `src/risk_scorer.py` | Weighted composite scoring (0–100), tier assignment, sorting |
| `pipeline.py` | Orchestrator — runs the full pipeline end-to-end with disk caching |
| `main.py` | Rich CLI with summary table + per-account drill-down |
| `app.py` | Streamlit app with risk table, account detail panel, insights tab |

### Risk Score Formula

| Signal Component | Weight | How Measured |
|---|---|---|
| Usage Decline | 25% | `avg(last 3mo api_calls) / avg(first 3mo api_calls)` — ratio < 0.7 = steep decline |
| Support Health | 20% | P1 ticket count + open/escalated tickets + unresolved P1 penalty |
| NPS | 15% | Raw NPS score (0 → 100 risk, 10 → 0 risk) |
| CSM Qualitative | 25% | GPT-4o extracted: exec escalation, competitor mention, champion at risk, etc. |
| SDK Deprecation | 15% | v3.x past April 30 sunset = +80; locale bug = +30 |

Tiers: **High** ≥ 65 · **Medium** 40–64 · **Low** < 40

### How LLMs are used (not as a gimmick)

1. **CSM note signal extraction** — The CSM notes are deliberately messy: inconsistent dates, misspelled names, informal language, missing account IDs. GPT-4o extracts structured JSON (`competitor_mentioned`, `exec_escalation`, `champion_at_risk`, etc.) that feeds directly into the risk score formula. A regex approach would miss subtle signals like "she used to be our biggest champion" or "CRO was cc'd on the last email."

2. **NPS translation** — Three accounts submitted NPS comments in Spanish, French, and Mandarin. Without translation, these are silently ignored by any rule-based system. GPT-4o translates them before scoring, ensuring e.g. account 1017's Mandarin complaint about CSM responsiveness is captured.

3. **Per-account explanations** — For every High and Medium risk account, GPT-4o receives the full signal picture and writes a plain-English explanation + recommended action. This is the output a BizOps analyst actually needs before picking up the phone.

4. **Portfolio-level insights** — A final GPT-4o call across all at-risk accounts surfaces cross-account patterns that no per-account rule could find (see "Non-obvious insights" below).

---

## Non-obvious Insights Surfaced

1. **SDK v3.x sunset already passed** — Accounts 1000, 1001, 1002, and 1003 are running on SDK v3.x, which passed the April 30, 2026 security-patch sunset. These accounts are *now* running unpatched code in production. The risk is no longer "pending" — it's live. A simple system would still flag it as a future deprecation warning.

2. **Silent churn pattern** — Meridian Health (1003) has an NPS of 8, which looks healthy. But their usage has cratered and the CSM noted they've built a custom middleware layer to move content to a homegrown solution. The NPS reflects satisfaction with the *support team*, not intent to stay. A purely NPS-based signal would miss this entirely.

3. **Non-English NPS ignored** — Pacific Rim Trading (1017) submitted their NPS comment in Mandarin. The translated text reveals they complained about CSM responsiveness and that they've "requested a new CSM multiple times without response." The CSM notes separately note the same request. This double signal — untranslated complaint + CSM note — is the kind of compound risk a simple system silently drops.

4. **Budget-cut contagion** — BrightPath Solutions (1001) had a 20% SaaS budget cut company-wide. This is worth cross-referencing with other accounts in similar industry/size segments to see if broader macro pressures are compressing the renewal pipeline.

---

## Data Quality Notes

The raw data has intentional inconsistencies:

- **Name mismatches in CSM notes:** "BritePath Solutions" (→ 1001), "Pinacle Media" (→ 1004), "Thunderbolt Moters" (→ 1056). Resolved via rapidfuzz partial ratio matching (threshold 72).
- **Account 1099 in CSM notes** is referenced as "Harbourside Dining" but is "Oakridge Retail" in `accounts.csv`. The note is matched by Emily W.'s reference context and proximity, not name.
- **Non-English NPS comments** (Spanish 1013, French 1014/1016, Mandarin 1017) are translated before scoring.
- **Missing NPS entries** for some accounts — treated as neutral (score 7, tier "passive").
- **Resolution time NaN** for open tickets — excluded from average calculation.

---

## Tradeoffs Made

- **Disk cache over vector DB** — For a 120-account dataset, a pickle cache is simpler and fast enough. In production this would be a proper store (Postgres + Redis) with incremental updates.
- **Sequential LLM calls for explanations** — Each at-risk account gets its own GPT-4o call. This is parallelizable (asyncio + `asyncio.gather`) but adds complexity not justified for a prototype.
- **Static `as_of` date** — Pinned to May 3, 2026 (the assignment date) so the 90-day window is deterministic. In production this would use `datetime.date.today()`.
- **No re-ranking after explanation** — The LLM explanation is post-hoc; it doesn't feed back into the score. In production you'd want a second-pass scoring step that can adjust the tier based on LLM confidence.
- **Fuzzy matching threshold 72** — Aggressive enough to catch typos/abbreviations but may over-match on short names. In production you'd validate matches interactively or against a CRM golden record.

## What I'd change for production

- **Stream from CRM (Salesforce/HubSpot)** instead of CSVs — pull live account + contract data
- **Scheduled pipeline** (Airflow / Prefect) that runs nightly and diffs against previous scores
- **Alert routing** — post to Slack / email when an account moves from Medium → High
- **Feedback loop** — let CSMs flag AI assessments as wrong; fine-tune prompts or scoring weights
- **Multi-turn explanation** — let account teams ask follow-up questions about a specific account in a chat interface
- **Async LLM calls** — parallelize all per-account explanation calls; 10x speedup
- **Structured logging + observability** — log every LLM call, input tokens, latency, cost per run
- **Auth + multi-user** — Streamlit Cloud + Auth0 so each CSM sees only their own accounts
