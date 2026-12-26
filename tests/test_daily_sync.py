"""
Unit tests for daily_sync.py's dependency-sensitive logic.
Run automatically on every PR into main (including Dependabot's version
bumps) — no network or Supabase access, so safe to run with repo secrets
present. Scope: only parse_ods() actually exercises the bumped
dependencies (pandas, odfpy); fetch_ods()/Supabase calls are deferred to
the live dev-environment smoke test (phase 2, once the dev Streamlit app
exists).
"""
import sys
import os
from io import BytesIO
from datetime import date

import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from daily_sync import parse_ods, is_workday, iso_week, HOLIDAYS_2026


def _build_fixture_ods(rows: list) -> bytes:
    """Writes a small in-memory .ods mirroring the real file's layout:
    a few leading junk rows, then a header row containing 'Application
    Number' and 'Decision', then data rows."""
    buf = BytesIO()
    pd.DataFrame(rows).to_excel(buf, engine="odf", header=False, index=False)
    buf.seek(0)
    return buf.read()


def test_parse_ods_happy_path():
    rows = [
        ["Irish Embassy New Delhi", None, None, None],
        ["Visa decisions made from 1 Jan 2026", None, None, None],
        [None, None, "Application Number", "Decision"],
        [None, None, "12345678", "Approved"],
        [None, None, "23456789", "Refused"],
        [None, None, "34567890", "Withdrawn"],
    ]
    result = parse_ods(_build_fixture_ods(rows))
    assert result is not None
    assert len(result) == 3
    assert set(result["Application Number"]) == {12345678, 23456789, 34567890}
    assert set(result["Decision"]) == {"Approved", "Refused", "Withdrawn"}


def test_parse_ods_normalizes_decision_text_variants():
    rows = [
        [None, None, "Application Number", "Decision"],
        [None, None, "45678901.0", "GRANTED"],   # trailing .0 + case variant
        [None, None, "56789012", "rejected"],
    ]
    result = parse_ods(_build_fixture_ods(rows))
    assert set(result["Application Number"]) == {45678901, 56789012}
    assert set(result["Decision"]) == {"Approved", "Refused"}


def test_parse_ods_filters_invalid_rows():
    rows = [
        [None, None, "Application Number", "Decision"],
        [None, None, "not-an-app-num", "Approved"],   # bad app number
        [None, None, "56789012", "Some Unknown Status"],  # unrecognized decision
        [None, None, "11112222", "Approved"],   # the one valid row
    ]
    result = parse_ods(_build_fixture_ods(rows))
    assert len(result) == 1
    assert result.iloc[0]["Application Number"] == 11112222


def test_is_workday_excludes_known_holiday():
    assert date(2026, 1, 1) in HOLIDAYS_2026
    assert is_workday(date(2026, 1, 1)) is False


def test_iso_week_format():
    assert iso_week(date(2026, 1, 5)) == "2026-W02"
