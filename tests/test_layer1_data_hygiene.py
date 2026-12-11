"""
PLAIN-ENGLISH TEST GUIDE — Layer 1 Data Hygiene Checks (5 Tests)
Verifies all deterministic cleaning rules: 100x euro-cents quarantine (never
silently overwritten), FK & PB normalization, missing Nov Pension feed alert,
app-event dedup (121 exact + 36 multi-deposit), and Jan-Nov target alignment.

SECTIONS IN THIS FILE:
  - SECTION 1: Holdings 100x Quarantine, Customer ID Joins & Private Banking Aliases
  - SECTION 2: Monthly Feeds, App Event Hygiene & Aligned Targets vs. Actuals
"""

from __future__ import annotations

from pathlib import Path

from src.layer1_data_hygiene.diagnostics import build_diagnostics_report
from src.layer1_data_hygiene.harmonizer import load_and_harmonize

DATA_DIR = Path(__file__).resolve().parents[1] / "data"


# =============================================================================
# SECTION 1: HOLDINGS 100X QUARANTINE, CUSTOMER ID JOINS & PB SEGMENT ALIASES
# =============================================================================


def test_euro_cents_outliers_quarantined_not_silently_overwritten() -> None:
    ds = load_and_harmonize(DATA_DIR)
    m = ds.metrics

    assert m["quarantined_cents_accounts_count"] == 10
    assert "ACC-001049" in m["quarantined_cents_account_ids"]
    assert "ACC-000033" in m["quarantined_cents_account_ids"]
    # Both Raw and Quarantine-Adjusted AUM are preserved (never silently overwritten)
    assert 218_000_000 < float(m["raw_aum_eur"]) < 218_500_000
    assert 135_000_000 < float(m["quarantine_adjusted_aum_eur"]) < 136_000_000

    acc = ds.holdings_by_account["ACC-001049"]
    assert acc.quarantined_cents_outlier is True
    assert acc.raw_market_value_eur == 38_655_004.0
    assert acc.adjusted_market_value_eur == 386_550.04


def test_fk_and_private_banking_segment_normalization() -> None:
    ds = load_and_harmonize(DATA_DIR)
    m = ds.metrics

    assert m["exact_fk_matches_raw"] == 0
    assert m["normalized_fk_matches"] == 1553
    assert m["segment_alias_fixes"] == 59  # 35 'PB' + 24 'PRIVATE_BANKING'
    assert m["private_banking_total"] == 156


# =============================================================================
# SECTION 2: MONTHLY FEEDS, APP EVENT HYGIENE & ALIGNED TARGETS VS. ACTUALS
# =============================================================================


def test_missing_november_pension_feed_flagged_separately() -> None:
    ds = load_and_harmonize(DATA_DIR)
    m = ds.metrics

    assert m["pension_oct_rows"] == 175
    assert m["pension_nov_rows"] == 0
    assert m["pension_nov_feed_missing_alert"] is True
    # Self-directed & Managed rebounded in Nov (confirming issue is specifically Pension feed)
    assert m["self_directed_nov_rows"] == 366
    assert m["managed_nov_rows"] == 221


def test_app_events_dedup_multi_first_deposit_tz_and_orphans() -> None:
    ds = load_and_harmonize(DATA_DIR)
    m = ds.metrics

    assert m["app_events_exact_dups_removed"] == 121
    assert m["app_events_deduped"] == 6383
    assert m["app_events_multi_first_deposit_users"] == 36
    assert m["app_events_tz_utc_z"] == 5181
    assert m["app_events_tz_plus01"] == 1323
    assert m["app_events_tz_plus02"] == 0
    assert m["app_events_orphan_users"] == 111
    assert m["app_events_orphan_rows_raw"] == 529
    assert m["app_events_orphan_rows_deduped"] == 523
    assert m["app_events_nov_view_after_nov7"] == 0


def test_targets_strictly_aligned_and_non_correlation_verified() -> None:
    ds = load_and_harmonize(DATA_DIR)
    diag = build_diagnostics_report(ds)
    m = ds.metrics

    # Strict 2026-01..2026-11 alignment excludes 3 Dec-2026 target rows & 914 Dec-2025 flow rows
    assert diag["target_alignment_notes"]["excluded_future_target_rows"] == 3
    assert diag["target_alignment_notes"]["excluded_pre_target_flow_rows"] == 914

    # Verified Email/Push consent breaches had 0 conversions
    assert m["email_push_consent_breaches"] == 42
    assert m["email_push_consent_breach_conversions"] == 0

    # Verified non-correlation between unhappy investor notes (37) and Sept big-outflow accounts (92)
    assert m["unhappy_notes_investors"] == 37
    assert m["unhappy_vs_sep_outflow_overlap"] == 4

    # Lock exact advisor appointment outcomes & inheritance count (prevents hyphen/substring regressions!)
    cap = diag["customer_insights"]["advisor_capacity"]
    assert cap["no_shows"] == 72
    assert cap["non_completed_appointments"] == 186
    assert cap["non_completed_pct"] == 29.1
    assert cap["inheritance_notes"] == 60
