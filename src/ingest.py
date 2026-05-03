"""
Data ingestion module.

Loads all raw data sources, reconciles account name inconsistencies via
fuzzy matching, parses the CSM notes into structured blocks, and extracts
deprecation rules from the changelog.
"""

import re
from pathlib import Path
from datetime import datetime, date

import pandas as pd
from rapidfuzz import process, fuzz

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
DATA_DIR = Path(__file__).parent.parent

ACCOUNTS_PATH       = DATA_DIR / "accounts.csv"
USAGE_PATH          = DATA_DIR / "usage_metrics.csv"
TICKETS_PATH        = DATA_DIR / "support_tickets.csv"
NPS_PATH            = DATA_DIR / "nps_responses.csv"
CSM_NOTES_PATH      = DATA_DIR / "csm_notes.txt"
CHANGELOG_PATH      = DATA_DIR / "changelog.md"


# ---------------------------------------------------------------------------
# CSV loaders
# ---------------------------------------------------------------------------

def load_accounts() -> pd.DataFrame:
    df = pd.read_csv(ACCOUNTS_PATH)
    df["contract_end_date"] = pd.to_datetime(df["contract_end_date"])
    return df


def load_usage() -> pd.DataFrame:
    df = pd.read_csv(USAGE_PATH)
    df["month"] = pd.to_datetime(df["month"])
    return df


def load_tickets() -> pd.DataFrame:
    df = pd.read_csv(TICKETS_PATH)
    df["created_date"] = pd.to_datetime(df["created_date"])
    return df


def load_nps() -> pd.DataFrame:
    df = pd.read_csv(NPS_PATH)
    df["verbatim_comment"] = df["verbatim_comment"].fillna("")
    return df


# ---------------------------------------------------------------------------
# CSM notes parser
# ---------------------------------------------------------------------------

# Normalise various date formats to a single string
_DATE_PATTERNS = [
    r"\d{4}-\d{2}-\d{2}",          # 2026-03-20
    r"\w+\s+\d{1,2}\s*[-–]\s*\w+", # March 22 - TerraFirma
    r"\d{1,2}/\d{1,2}",            # 4/5
    r"\w+\s+\d{1,2}",              # Apr 1
    r"march\s+\d{1,2}",            # march 25
]
_DATE_RE = re.compile(
    r"^(" + "|".join(_DATE_PATTERNS) + r")",
    re.IGNORECASE,
)

# Pull an explicit account ID like (#1007) or (acct 1009) or (1011)
_ACCT_ID_RE = re.compile(r"(?:acct\s*|#)(\d{4})", re.IGNORECASE)
# Also match bare 4-digit IDs after the date prefix
_BARE_ID_RE = re.compile(r"\b(1\d{3})\b")


def _extract_raw_note_blocks(text: str) -> list[str]:
    """Split on '---' separator and strip blank leading/trailing blocks."""
    blocks = [b.strip() for b in text.split("---")]
    return [b for b in blocks if b]


def _resolve_account_id(
    first_line: str,
    full_block: str,
    name_to_id: dict[str, int],
) -> int | None:
    """
    Try to find an account_id in a note block:
    1. Explicit acct/# pattern
    2. Bare 4-digit ID
    3. Fuzzy account name match
    """
    # 1. explicit
    m = _ACCT_ID_RE.search(first_line) or _ACCT_ID_RE.search(full_block[:120])
    if m:
        return int(m.group(1))

    # 2. bare 4-digit in first line
    m = _BARE_ID_RE.search(first_line)
    if m:
        candidate = int(m.group(1))
        if candidate in name_to_id.values():
            return candidate

    # 3. fuzzy name match in first 120 chars
    snippet = re.sub(r"\d{4}-\d{2}-\d{2}|acct\s*\d+|#\d+|\d{1,2}/\d{1,2}", "", full_block[:120])
    result = process.extractOne(
        snippet,
        list(name_to_id.keys()),
        scorer=fuzz.partial_ratio,
        score_cutoff=72,
    )
    if result:
        return name_to_id[result[0]]

    return None


def parse_csm_notes(accounts: pd.DataFrame) -> list[dict]:
    """
    Returns a list of dicts:
      {account_id, account_name, raw_note, date_str}
    Blocks with no resolvable account are returned with account_id=None.
    """
    text = CSM_NOTES_PATH.read_text(encoding="utf-8")
    blocks = _extract_raw_note_blocks(text)

    # Build lookup: lowercase name → id
    name_to_id: dict[str, int] = {
        row["account_name"].lower(): row["account_id"]
        for _, row in accounts.iterrows()
    }
    id_to_name: dict[int, str] = dict(
        zip(accounts["account_id"], accounts["account_name"])
    )

    results = []
    for block in blocks:
        first_line = block.splitlines()[0]
        acct_id = _resolve_account_id(first_line, block, name_to_id)
        results.append(
            {
                "account_id": acct_id,
                "account_name": id_to_name.get(acct_id, "Unknown") if acct_id else "Unknown",
                "raw_note": block,
                "date_str": first_line[:30],
            }
        )
    return results


# ---------------------------------------------------------------------------
# Changelog parser — extract deprecation / breaking-change metadata
# ---------------------------------------------------------------------------

def parse_changelog() -> dict:
    """
    Returns a dict with key deprecation/risk facts extracted from the changelog.
    Used downstream to flag accounts running deprecated SDK versions.
    """
    text = CHANGELOG_PATH.read_text(encoding="utf-8")

    # SDK v3.x sunset
    sdk3_sunset = None
    m = re.search(r"REST Content Delivery API v2.*?sunset date.*?(\w+ \d+, \d{4})", text, re.IGNORECASE | re.DOTALL)
    if m:
        try:
            sdk3_sunset = datetime.strptime(m.group(1), "%B %d, %Y").date()
        except ValueError:
            pass
    # Fallback: known from file
    if not sdk3_sunset:
        sdk3_sunset = date(2026, 4, 30)

    # Legacy editor removal
    legacy_editor_version = "v4.4.0"  # May 2026 per changelog

    # Breaking change: response envelope changed in v4.2.0
    breaking_envelope_version = "v4.2.0"

    # Webhook payload v2 default since v4.2.0
    webhook_v2_default_version = "v4.2.0"

    # Locale fix for SDK v4.0 and v4.1 — patched in v4.2.3
    locale_fix_version = "v4.2.3"

    # Safari rich text crash fixed in v4.3.1
    safari_fix_version = "v4.3.1"

    return {
        "sdk3_sunset_date": sdk3_sunset,          # date
        "legacy_editor_removal": legacy_editor_version,
        "breaking_envelope_since": breaking_envelope_version,
        "locale_bug_affected_sdks": ["v4.0.0", "v4.1.0"],
        "locale_bug_fixed_in": locale_fix_version,
        "safari_crash_fixed_in": safari_fix_version,
        "agent_os_ga_version": "v4.4.0",
    }


# ---------------------------------------------------------------------------
# SDK risk helper
# ---------------------------------------------------------------------------

_SDK_MAJOR_RE = re.compile(r"v(\d+)\.")


def sdk_is_deprecated(sdk_version: str, changelog: dict, as_of: date | None = None) -> bool:
    """
    Returns True if the SDK version is past the v3.x sunset date.
    """
    if as_of is None:
        as_of = date.today()
    m = _SDK_MAJOR_RE.match(sdk_version)
    if m and int(m.group(1)) <= 3:
        return as_of >= changelog["sdk3_sunset_date"]
    return False


def sdk_has_locale_bug(sdk_version: str, changelog: dict) -> bool:
    return sdk_version in changelog["locale_bug_affected_sdks"]
