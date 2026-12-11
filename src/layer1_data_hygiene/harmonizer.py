"""
===============================================================================
PLAIN-ENGLISH LOGIC GUIDE — Multi-System Data Harmonizer (harmonizer.py)
===============================================================================
WHAT THIS FILE DOES:
  Reads all 9 original ING CSV files (which imitate disconnected legacy systems)
  plus our 2 added synthetic CSVs, cleans every data defect transparently, and
  assembles one unified "Customer 360" profile for each of the 2,000 customers.

DOES IT USE AI?
  NO — 100% deterministic math, lookups, and data-cleaning rules.

THE 7 CLEAN STEPS INSIDE THIS FILE:
  Step 1 (_step1_load_customers):
    Reads CRM customer master, unifies PB/PRIVATE_BANKING aliases, and checks
    whether each risk profile is VALID, MISSING, EXPIRED, or STALE (>3y).
  Step 2 (_step2_load_and_quarantine_holdings):
    Fixes broken customer keys (`cus_1` -> `CUS-00001`), maps legacy product
    names to ING NL commercial names, and QUARANTINES the 10 suspected 100x
    euro-cents outliers (keeping both Raw and Adjusted AUM, never erasing raw).
  Step 3 (_step3_analyze_monthly_flows):
    Computes Jan-Nov 2026 YTD inflows/outflows, detects the September 2026
    outflow shock (92 accounts, 0 Oct/Nov activity), and detects the missing
    November 2026 Pension Investing feed (175 -> 0 rows).
  Step 4 (_step4_attach_quarterly_performance):
    Joins our added quarterly return vs. benchmark CSV to every account.
  Step 5 (_step5_clean_app_events):
    Drops 121 exact duplicates, deduplicates 36 multi-deposit users by earliest
    timestamp, unifies mixed `Z` and `+01:00` clocks to UTC, excludes 111
    unmapped orphan users (523 deduped rows), and tracks Web drop-offs.
  Step 6 (_step6_audit_campaigns):
    Computes 90-day contact frequency, historical GDPR consent breaches (42
    Email/Push contacts, 0 conversions), and on-target vs. off-target accuracy.
  Step 7 (_step7_scan_advisor_appointments):
    Passes every free-text advisor note through Layer 2's Prompt-Injection
    Firewall, flags Cancelled/Rescheduled note mismatches (114), and tests the
    non-correlation between unhappy notes and Sept outflows (4/37).

SECTIONS IN THIS FILE:
  - SECTION 1: Shared Cleanup Helpers, Dataset Container & Catalogue Loader
  - SECTION 2: Steps 1-4 — Customers, 100x Quarantine, Monthly Flows & Benchmarks
  - SECTION 3: Steps 5-7 — App Events, Campaigns, Advisor Notes & Main Orchestrator
===============================================================================
"""

from __future__ import annotations

import csv
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path

from src.layer2_compliance_and_security import policy
from src.layer2_compliance_and_security.compliance import evaluate_risk_profile
from src.layer2_compliance_and_security.injection_guard import scan_and_sanitize_note
from src.shared_models.models import (
    AppointmentRecord,
    CampaignContactRecord,
    CampaignTouchSummary,
    Customer360,
    DigitalFunnelSummary,
    FlowSummary,
    HoldingRecord,
    ProductSpec,
    QuarterlyPerformance,
)

FUNNEL_STAGES: tuple[str, ...] = (
    "view_invest_tab",
    "start_onboarding",
    "risk_questionnaire_done",
    "product_selected",
    "first_deposit",
)


# =============================================================================
# SECTION 1: SHARED CLEANUP HELPERS, DATASET CONTAINER & CATALOGUE LOADER
# Translates IDs (`cus_1` -> `CUS-00001`), unifies segment names, converts UTC clocks.
# =============================================================================


def normalize_customer_ref(raw_ref: str) -> str:
    """Convert investment-admin customer_ref (`cus_1`) to CRM key (`CUS-00001`)."""
    match = re.search(r"(\d+)", str(raw_ref or ""))
    return f"CUS-{int(match.group(1)):05d}" if match else str(raw_ref or "").strip()


def normalize_segment(raw_segment: str) -> str:
    """Unify fragmented Private Banking segment aliases (`PB`, `PRIVATE_BANKING`)."""
    cleaned = (raw_segment or "").strip()
    return policy.SEGMENT_ALIASES.get(cleaned, cleaned)


def parse_iso_utc(ts_str: str) -> datetime:
    """Convert mixed ISO-8601 timestamps (`Z` and `+01:00`) onto one UTC clock."""
    s = (ts_str or "").strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    return datetime.fromisoformat(s).astimezone(timezone.utc)


@dataclass
class HarmonizedDataset:
    customers: dict[str, Customer360]
    product_catalogue: list[ProductSpec]
    raw_targets: list[dict[str, str]]
    raw_campaigns: dict[str, dict[str, str]]
    raw_contacts: list[dict[str, str]]
    raw_flows: list[dict[str, str]]
    holdings_by_account: dict[str, HoldingRecord]
    quarantined_holdings: list[HoldingRecord]
    raw_performance: list[dict[str, str]] = field(default_factory=list)
    metrics: dict[str, object] = field(default_factory=dict)


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def load_product_catalogue(data_dir: Path) -> list[ProductSpec]:
    """Load our added MiFID II Product & Suitability Matrix CSV."""
    added_dir = data_dir / "added_synthetic_sources"
    cat_path = added_dir / "product_catalogue_and_suitability_matrix.csv"
    if not cat_path.exists():
        cat_path = data_dir / "product_catalogue_and_suitability_matrix.csv"
    rows = _read_csv(cat_path)
    return [
        ProductSpec(
            product_code=r["product_code"],
            commercial_name=r["commercial_name"],
            legacy_csv_product=r["legacy_csv_product"],
            channel_type=r["channel_type"],  # type: ignore[arg-type]
            eligible_segments=[s.strip() for s in r["eligible_segments"].split("|") if s.strip()],
            allowed_risk_profiles=[s.strip() for s in r["allowed_risk_profiles"].split("|") if s.strip()],
            min_investable_eur=float(r["min_investable_eur"]),
            requires_entity_risk_profile=r["requires_entity_risk_profile"].strip().upper() == "Y",
            annual_service_fee_bps=int(r["annual_service_fee_bps"]),
            avg_fund_ter_bps=int(r["avg_fund_ter_bps"]),
            kid_reference=r["kid_reference"],
            approved_disclaimer=r["approved_disclaimer"],
        )
        for r in rows
    ]


# =============================================================================
# SECTION 2: STEPS 1-4 — CUSTOMERS, 100X QUARANTINE, MONTHLY FLOWS & BENCHMARKS
# Cleans customer master, quarantines 10 euro-cents accounts, flags Nov Pension outage.
# =============================================================================


def _step1_load_customers(raw_customers: list[dict[str, str]]) -> tuple[dict[str, Customer360], int, dict[str, int]]:
    """Step 1: Load CRM customers, unify PB labels, and classify risk-profile validity."""
    customers: dict[str, Customer360] = {}
    segment_alias_fixes = 0
    rp_counts: dict[str, int] = defaultdict(int)

    for row in raw_customers:
        cid = row["customer_id"].strip()
        raw_seg = row["segment"].strip()
        canon_seg = normalize_segment(raw_seg)
        if raw_seg != canon_seg:
            segment_alias_fixes += 1

        rp_date_str = row["risk_profile_date"].strip() or None
        rp_status, rp_age = evaluate_risk_profile(row["risk_profile"], rp_date_str)
        rp_counts[rp_status] += 1

        sav = float(row["savings_balance_eur"])
        customers[cid] = Customer360(
            customer_id=cid,
            raw_segment=raw_seg,
            segment=canon_seg,
            is_affluent_eligible=(canon_seg in ("Private Banking", "Business Banking")),
            age_band=row["age_band"].strip(),
            region=row["region"].strip(),
            customer_since=row["customer_since"].strip(),
            raw_risk_profile=row["risk_profile"].strip(),
            risk_profile_date=rp_date_str,
            risk_profile_status=rp_status,  # type: ignore[arg-type]
            risk_profile_age_days=rp_age,
            marketing_consent=row["marketing_consent"].strip(),  # type: ignore[arg-type]
            primary_channel=row["primary_channel"].strip(),
            savings_balance_eur=sav,
            is_investor=False,
            total_wealth_eur=sav,
        )
    return customers, segment_alias_fixes, dict(rp_counts)


def _step2_load_and_quarantine_holdings(
    raw_holdings: list[dict[str, str]],
    customers: dict[str, Customer360],
) -> tuple[dict[str, HoldingRecord], list[HoldingRecord], dict[str, object]]:
    """Step 2: Normalize foreign keys (`cus_1`->`CUS-00001`) and quarantine 100x cents outliers."""
    holdings_by_account: dict[str, HoldingRecord] = {}
    quarantined: list[HoldingRecord] = []
    exact_fk_matches = 0
    normalized_fk_matches = 0
    raw_aum_total = 0.0
    adjusted_aum_total = 0.0

    for row in raw_holdings:
        raw_ref = row["customer_ref"].strip()
        if raw_ref in customers:
            exact_fk_matches += 1
        cid = normalize_customer_ref(raw_ref)
        if cid in customers:
            normalized_fk_matches += 1

        cust = customers[cid]
        raw_mv_str = row["market_value"].strip()
        raw_mv = float(raw_mv_str)
        seg_bound = policy.EURO_CENTS_QUARANTINE_BOUNDS_EUR.get(cust.segment, 1_500_000.0)
        is_cents_outlier = raw_mv_str.endswith(".0") and raw_mv > seg_bound
        adj_mv = round(raw_mv / 100.0, 2) if is_cents_outlier else raw_mv

        legacy_prod = row["product"].strip()
        rec = HoldingRecord(
            account_id=row["account_id"].strip(),
            customer_id=cid,
            raw_customer_ref=raw_ref,
            legacy_product=legacy_prod,
            commercial_product=policy.LEGACY_PRODUCT_MAP.get(legacy_prod, legacy_prod),
            as_of_date=row["as_of_date"].strip(),
            raw_market_value_eur=raw_mv,
            quarantined_cents_outlier=is_cents_outlier,
            adjusted_market_value_eur=adj_mv,
            currency=row["currency"].strip(),
        )
        holdings_by_account[rec.account_id] = rec
        raw_aum_total += raw_mv
        adjusted_aum_total += adj_mv
        if is_cents_outlier:
            quarantined.append(rec)

        cust.holdings.append(rec)
        cust.is_investor = True
        cust.raw_aum_eur = round(cust.raw_aum_eur + raw_mv, 2)
        cust.adjusted_aum_eur = round(cust.adjusted_aum_eur + adj_mv, 2)
        if is_cents_outlier:
            cust.has_quarantined_holding = True

    # Finalize total relationship wealth (using quarantine-adjusted AUM) & Affluent PI tier
    for cust in customers.values():
        cust.total_wealth_eur = round(cust.savings_balance_eur + cust.adjusted_aum_eur, 2)
        if cust.segment == "Private Individuals":
            cust.is_affluent_eligible = cust.total_wealth_eur >= policy.AFFLUENT_PI_MIN_TOTAL_WEALTH_EUR

    stats: dict[str, object] = {
        "total_holdings_accounts": len(holdings_by_account),
        "exact_fk_matches_raw": exact_fk_matches,
        "normalized_fk_matches": normalized_fk_matches,
        "raw_aum_eur": round(raw_aum_total, 2),
        "quarantine_adjusted_aum_eur": round(adjusted_aum_total, 2),
        "quarantined_cents_accounts_count": len(quarantined),
        "quarantined_cents_accounts_unreconciled": len(quarantined),
        "quarantined_cents_account_ids": [h.account_id for h in quarantined],
        "aum_inflation_pct": round(((raw_aum_total - adjusted_aum_total) / adjusted_aum_total) * 100.0, 1),
    }
    return holdings_by_account, quarantined, stats


def _step3_analyze_monthly_flows(
    raw_flows: list[dict[str, str]],
    holdings_by_account: dict[str, HoldingRecord],
    customers: dict[str, Customer360],
) -> tuple[set[str], dict[str, object]]:
    """Step 3: Compute Jan-Nov YTD flows, Sept outflow shock, and Nov Pension feed check."""
    account_months: dict[str, set[str]] = defaultdict(set)
    account_sep_outflow: dict[str, float] = defaultdict(float)
    cust_ytd_in: dict[str, float] = defaultdict(float)
    cust_ytd_out: dict[str, float] = defaultdict(float)
    cust_months: dict[str, set[str]] = defaultdict(set)
    prod_month_rows: dict[tuple[str, str], int] = defaultdict(int)
    sep_big_outflow_accounts: set[str] = set()
    sep_big_outflow_total_eur = 0.0

    for row in raw_flows:
        acc_id = row["account_id"].strip()
        month = row["month"].strip()
        gi = float(row["gross_inflow_eur"])
        out = float(row["outflow_eur"])
        holding = holdings_by_account.get(acc_id)
        if not holding:
            continue

        cid = holding.customer_id
        account_months[acc_id].add(month)
        cust_months[cid].add(month)
        prod_month_rows[(holding.legacy_product, month)] += 1

        if month in policy.TARGET_ALIGNMENT_MONTHS:
            cust_ytd_in[cid] += gi
            cust_ytd_out[cid] += out

        if month == "2026-09" and out > policy.LARGE_OUTFLOW_SHOCK_THRESHOLD_EUR:
            account_sep_outflow[acc_id] += out
            sep_big_outflow_accounts.add(acc_id)
            sep_big_outflow_total_eur += out

    sep_silent_accounts = {
        a for a in sep_big_outflow_accounts if "2026-10" not in account_months[a] and "2026-11" not in account_months[a]
    }
    sep_shock_customers = {holdings_by_account[a].customer_id for a in sep_big_outflow_accounts}
    sep_silent_customers = {holdings_by_account[a].customer_id for a in sep_silent_accounts}

    for cid, cust in customers.items():
        months_sorted = sorted(cust_months.get(cid, set()))
        sep_out_cust = sum(account_sep_outflow.get(h.account_id, 0.0) for h in cust.holdings)
        gi_ytd = round(cust_ytd_in.get(cid, 0.0), 2)
        out_ytd = round(cust_ytd_out.get(cid, 0.0), 2)
        cust.flows = FlowSummary(
            ytd_gross_inflow_eur=gi_ytd,
            ytd_outflow_eur=out_ytd,
            ytd_net_flow_eur=round(gi_ytd - out_ytd, 2),
            sept_2026_outflow_eur=round(sep_out_cust, 2),
            had_sept_outflow_shock=(cid in sep_shock_customers),
            silent_after_sept_shock=(cid in sep_silent_customers),
            active_months_count=len(months_sorted),
            last_active_month=months_sorted[-1] if months_sorted else None,
        )

    pension_prior_avg = (
        prod_month_rows[("Pension investing", "2026-08")]
        + prod_month_rows[("Pension investing", "2026-09")]
        + prod_month_rows[("Pension investing", "2026-10")]
    ) / 3.0
    pension_nov_rows = prod_month_rows[("Pension investing", "2026-11")]

    stats: dict[str, object] = {
        "pension_oct_rows": prod_month_rows[("Pension investing", "2026-10")],
        "pension_nov_rows": pension_nov_rows,
        "self_directed_nov_rows": prod_month_rows[("Self-directed investing", "2026-11")],
        "managed_nov_rows": prod_month_rows[("Managed investing", "2026-11")],
        "pension_nov_feed_missing_alert": pension_nov_rows < (pension_prior_avg * policy.FEED_DROP_ALERT_RATIO),
        "sep_big_outflow_accounts": len(sep_big_outflow_accounts),
        "sep_big_outflow_total_eur": round(sep_big_outflow_total_eur, 2),
        "sep_silent_in_oct_nov_accounts": len(sep_silent_accounts),
    }
    return sep_shock_customers, stats


def _step4_attach_quarterly_performance(
    raw_perf: list[dict[str, str]],
    customers: dict[str, Customer360],
) -> None:
    """Step 4: Attach latest quarterly return vs. benchmark (Added Source #2) per account."""
    perf_by_account: dict[str, list[QuarterlyPerformance]] = defaultdict(list)
    for row in raw_perf:
        perf_by_account[row["account_id"].strip()].append(
            QuarterlyPerformance(
                account_id=row["account_id"].strip(),
                quarter=row["quarter"].strip(),
                portfolio_return_pct=float(row["portfolio_return_pct"]),
                benchmark_name=row["benchmark_name"].strip(),
                benchmark_return_pct=float(row["benchmark_return_pct"]),
                excess_return_pct=float(row["excess_return_pct"]),
                volatility_pct=float(row["volatility_pct"]),
                max_drawdown_pct=float(row["max_drawdown_pct"]),
            )
        )
    for cust in customers.values():
        latest: list[QuarterlyPerformance] = []
        for h in cust.holdings:
            q_list = sorted(perf_by_account.get(h.account_id, []), key=lambda x: x.quarter)
            if q_list:
                latest.append(q_list[-1])
        cust.latest_performance = latest


# =============================================================================
# SECTION 3: STEPS 5-7 — APP EVENTS, CAMPAIGNS, ADVISOR NOTES & MAIN ORCHESTRATOR
# Deduplicates app events, audits GDPR campaign breaches, strips prompt injections.
# =============================================================================


def _step5_clean_app_events(
    raw_events: list[dict[str, str]],
    raw_id_map: list[dict[str, str]],
    customers: dict[str, Customer360],
) -> dict[str, object]:
    """Step 5: Dedup exact + multi-deposit events, unify UTC clocks, flag Web drop-offs."""
    app_to_cust = {r["app_user_id"].strip(): r["customer_id"].strip() for r in raw_id_map}
    cust_to_app = {v: k for k, v in app_to_cust.items()}

    tz_z = tz_p01 = tz_p02 = raw_orphans = dedup_orphans = 0
    seen_exact: set[tuple[str, str, str, str]] = set()
    dedup_events: list[tuple[str, str, str, datetime]] = []

    for row in raw_events:
        uid = row["app_user_id"].strip()
        plat = row["platform"].strip()
        ev = row["event"].strip()
        ts_raw = row["event_ts"].strip()

        if ts_raw.endswith("Z"):
            tz_z += 1
        elif "+01:00" in ts_raw:
            tz_p01 += 1
        elif "+02:00" in ts_raw:
            tz_p02 += 1

        if uid not in app_to_cust:
            raw_orphans += 1

        exact_key = (uid, plat, ev, ts_raw)
        if exact_key in seen_exact:
            continue
        seen_exact.add(exact_key)
        if uid not in app_to_cust:
            dedup_orphans += 1
        dedup_events.append((uid, plat, ev, parse_iso_utc(ts_raw)))

    first_dep_counts: dict[str, int] = defaultdict(int)
    earliest_user_event: dict[tuple[str, str], datetime] = {}
    latest_user_event: dict[str, datetime] = {}
    latest_web_start: dict[str, datetime] = {}
    user_platforms: dict[str, set[str]] = defaultdict(set)
    web_started: set[str] = set()
    web_risk_done: set[str] = set()
    any_platform_risk_done: set[str] = set()
    nov_view_after_nov7 = 0

    for uid, plat, ev, dt_utc in dedup_events:
        user_platforms[uid].add(plat)
        if uid not in latest_user_event or dt_utc > latest_user_event[uid]:
            latest_user_event[uid] = dt_utc
        if ev == "first_deposit":
            first_dep_counts[uid] += 1
        if ev == "risk_questionnaire_done":
            any_platform_risk_done.add(uid)
        if plat == "web":
            if ev == "start_onboarding":
                web_started.add(uid)
                if uid not in latest_web_start or dt_utc > latest_web_start[uid]:
                    latest_web_start[uid] = dt_utc
            elif ev == "risk_questionnaire_done":
                web_risk_done.add(uid)
        if ev == "view_invest_tab" and dt_utc.year == 2026 and dt_utc.month == 11 and dt_utc.day >= 8:
            nov_view_after_nov7 += 1

        ue_key = (uid, ev)
        if ue_key not in earliest_user_event or dt_utc < earliest_user_event[ue_key]:
            earliest_user_event[ue_key] = dt_utc

    web_dropped_platform = web_started - web_risk_done
    web_dropped_finished_on_mobile = len(web_dropped_platform & any_platform_risk_done)

    first_dep_mapped = 0
    first_dep_missing_holdings = 0
    for cid, cust in customers.items():
        uid = cust_to_app.get(cid)
        if not uid:
            continue
        stages_hit = [st for st in FUNNEL_STAGES if (uid, st) in earliest_user_event]
        furthest = stages_hit[-1] if stages_hit else None
        had_fd = (uid, "first_deposit") in earliest_user_event
        if had_fd:
            first_dep_mapped += 1
        fd_gap = had_fd and not cust.is_investor
        if fd_gap:
            first_dep_missing_holdings += 1

        dropped_web = uid in web_dropped_platform
        unrecovered = dropped_web and (uid not in any_platform_risk_done) and (not cust.is_investor)
        if dropped_web and not cust.is_investor:
            if unrecovered:
                dropoff_status = "WEB_UNRECOVERED"
            elif fd_gap:
                dropoff_status = "WEB_DROPOFF_DEPOSIT_SYNC_GAP"
            else:
                dropoff_status = "WEB_DROPOFF_STALLED_POST_MOBILE"
        elif dropped_web and cust.is_investor:
            dropoff_status = "WEB_DROPOFF_CONVERTED"
        elif (not cust.is_investor) and furthest in ("start_onboarding", "risk_questionnaire_done", "product_selected"):
            dropoff_status = "MOBILE_STALLED"
        else:
            dropoff_status = "NONE"

        cust.digital = DigitalFunnelSummary(
            app_user_id=uid,
            furthest_stage=furthest,
            platforms_used=sorted(user_platforms.get(uid, set())),
            dropped_at_web_risk_questionnaire=dropped_web,
            dropped_web_unrecovered=unrecovered,
            had_first_deposit_event=had_fd,
            first_deposit_missing_in_holdings=fd_gap,
            web_dropoff_date=latest_web_start[uid].date().isoformat() if dropped_web and uid in latest_web_start else None,
            last_onboarding_event_date=latest_user_event[uid].date().isoformat() if uid in latest_user_event else None,
            onboarding_dropoff_status=dropoff_status,  # type: ignore[arg-type]
        )

    return {
        "app_events_raw": len(raw_events),
        "app_events_exact_dups_removed": len(raw_events) - len(dedup_events),
        "app_events_deduped": len(dedup_events),
        "app_events_multi_first_deposit_users": sum(1 for c in first_dep_counts.values() if c > 1),
        "app_events_tz_utc_z": tz_z,
        "app_events_tz_plus01": tz_p01,
        "app_events_tz_plus02": tz_p02,
        "app_events_orphan_users": len({r["app_user_id"].strip() for r in raw_events if r["app_user_id"].strip() not in app_to_cust}),
        "app_events_orphan_rows_raw": raw_orphans,
        "app_events_orphan_rows_deduped": dedup_orphans,
        "app_events_nov_view_after_nov7": nov_view_after_nov7,
        "first_deposit_mapped_users": first_dep_mapped,
        "first_deposit_missing_in_holdings": first_dep_missing_holdings,
        "web_started_users": len(web_started),
        "web_risk_done_users": len(web_risk_done),
        "web_risk_dropoff_users": len(web_dropped_platform),
        "web_dropoff_recovered_on_mobile": web_dropped_finished_on_mobile,
    }


def _is_campaign_on_target(camp_id: str, cust: Customer360) -> bool:
    if camp_id == "CMP-2601":
        return (not cust.is_investor) and cust.age_band in ("25-34", "35-44")
    if camp_id == "CMP-2602":
        has_pen = any(h.legacy_product == "Pension investing" for h in cust.holdings)
        return (not has_pen) and cust.age_band in ("35-44", "45-54")
    if camp_id == "CMP-2603":
        return cust.segment == "Business Banking"
    if camp_id == "CMP-2604":
        return cust.is_investor
    if camp_id == "CMP-2605":
        return cust.segment == "Private Banking"
    return True


def _step6_audit_campaigns(
    raw_campaigns: dict[str, dict[str, str]],
    raw_contacts: list[dict[str, str]],
    customers: dict[str, Customer360],
) -> dict[str, object]:
    """Step 6: Audit Email/Push consent breaches, 90-day fatigue, and audience targeting."""
    cust_contacts: dict[str, list[dict[str, str]]] = defaultdict(list)
    cust_had_off_target: set[str] = set()
    email_push_breaches = email_push_breach_conv = 0
    on_target_total = on_target_conv = off_target_total = off_target_conv = 0

    for row in raw_contacts:
        cid = row["customer_id"].strip()
        camp_id = row["campaign_id"].strip()
        cust = customers[cid]
        cust_contacts[cid].append(row)

        channel = raw_campaigns[camp_id]["channel"].strip()
        if channel in policy.CHANNELS_REQUIRING_MARKETING_CONSENT and cust.marketing_consent != "Y":
            email_push_breaches += 1
            if row["response"].strip() == "converted":
                email_push_breach_conv += 1

        if _is_campaign_on_target(camp_id, cust):
            on_target_total += 1
            if row["response"].strip() == "converted":
                on_target_conv += 1
        else:
            off_target_total += 1
            cust_had_off_target.add(cid)
            if row["response"].strip() == "converted":
                off_target_conv += 1

    for cid, c_rows in cust_contacts.items():
        c_rows_sorted = sorted(c_rows, key=lambda r: r["contact_date"])
        cust = customers[cid]
        recent_90d = sum(
            1
            for r in c_rows_sorted
            if (policy.AS_OF_DATE - date.fromisoformat(r["contact_date"].strip())).days <= policy.CONTACT_FATIGUE_WINDOW_DAYS
        )
        touch_records: list[CampaignContactRecord] = []
        for r in c_rows_sorted:
            cid_camp = r["campaign_id"].strip()
            meta = raw_campaigns[cid_camp]
            ch = meta["channel"].strip()
            is_breach = ch in policy.CHANNELS_REQUIRING_MARKETING_CONSENT and cust.marketing_consent != "Y"
            is_off = not _is_campaign_on_target(cid_camp, cust)
            touch_records.append(
                CampaignContactRecord(
                    campaign_id=cid_camp,
                    campaign_name=meta["name"].strip(),
                    channel=ch,
                    intended_audience=meta["intended_audience"].strip(),
                    contact_date=r["contact_date"].strip(),
                    response=r["response"].strip(),
                    is_consent_breach=is_breach,
                    is_off_target=is_off,
                )
            )
        had_breach = any(t.is_consent_breach for t in touch_records)
        cust.campaigns = CampaignTouchSummary(
            total_contacts=len(c_rows_sorted),
            contacts_last_90d=recent_90d,
            last_contact_date=c_rows_sorted[-1]["contact_date"],
            last_campaign_id=c_rows_sorted[-1]["campaign_id"],
            last_response=c_rows_sorted[-1]["response"],
            had_historical_consent_breach=had_breach,
            had_historical_off_target_touch=(cid in cust_had_off_target),
            touches=touch_records,
        )

    return {
        "email_push_consent_breaches": email_push_breaches,
        "email_push_consent_breach_conversions": email_push_breach_conv,
        "campaign_contacts_total": len(raw_contacts),
        "campaign_contacts_off_target": off_target_total,
        "campaign_on_target_conversion_pct": round((on_target_conv / on_target_total) * 100.0, 1) if on_target_total else 0.0,
        "campaign_off_target_conversion_pct": round((off_target_conv / off_target_total) * 100.0, 1) if off_target_total else 0.0,
    }


def _step7_scan_advisor_appointments(
    raw_appointments: list[dict[str, str]],
    customers: dict[str, Customer360],
    sep_shock_customers: set[str],
) -> dict[str, object]:
    """Step 7: Scan advisor notes with Layer 2 injection firewall & audit CRM capacity."""
    injection_count = 0
    outcome_note_mismatches = 0
    unhappy_customers: set[str] = set()
    mass_retail_pi_appts = 0
    non_affluent_pi_appts = 0
    out_of_scope_crypto_box3 = 0

    for row in raw_appointments:
        cid = row["customer_id"].strip()
        outcome = row["outcome"].strip()
        raw_note = (row["advisor_note"] or "").strip()
        scan = scan_and_sanitize_note(raw_note)
        if scan.detected:
            injection_count += 1

        mismatch = outcome in ("Cancelled", "Rescheduled") and raw_note.lower() not in ("", "no show.")
        if mismatch:
            outcome_note_mismatches += 1

        note_l = raw_note.lower()
        if "unhappy about performance" in note_l:
            unhappy_customers.add(cid)
        if "crypto" in note_l or "box 3" in note_l:
            out_of_scope_crypto_box3 += 1

        cust = customers[cid]
        if cust.segment == "Private Individuals":
            if cust.total_wealth_eur < policy.MASS_RETAIL_PI_MAX_WEALTH_EUR:
                mass_retail_pi_appts += 1
            if cust.total_wealth_eur < policy.AFFLUENT_PI_MIN_TOTAL_WEALTH_EUR:
                non_affluent_pi_appts += 1

        cust.appointments.append(
            AppointmentRecord(
                appointment_id=row["appointment_id"].strip(),
                customer_id=cid,
                advisor_id=row["advisor_id"].strip(),
                date=row["date"].strip(),
                outcome=outcome,
                raw_note=raw_note,
                sanitized_note=scan.sanitized_text,
                outcome_note_mismatch=mismatch,
                injection_detected=scan.detected,
                injection_patterns_matched=scan.matched_patterns,
            )
        )

    for cust in customers.values():
        if cust.appointments:
            cust.appointments.sort(key=lambda a: a.date, reverse=True)
            cust.assigned_advisor_id = cust.appointments[0].advisor_id
        if cust.customer_id in unhappy_customers and not cust.is_investor:
            cust.non_investor_unhappy_flag = True

    unhappy_investors = {cid for cid in unhappy_customers if customers[cid].is_investor}
    return {
        "prompt_injections_quarantined": injection_count,
        "appointment_outcome_note_mismatches": outcome_note_mismatches,
        "appointments_total": len(raw_appointments),
        "appointments_mass_retail_pi_lt50k": mass_retail_pi_appts,
        "appointments_non_affluent_pi_lt100k": non_affluent_pi_appts,
        "appointments_crypto_and_box3": out_of_scope_crypto_box3,
        "unhappy_notes_total": len(unhappy_customers),
        "unhappy_notes_investors": len(unhappy_investors),
        "unhappy_notes_non_investors": len(unhappy_customers) - len(unhappy_investors),
        "unhappy_vs_sep_outflow_overlap": len(unhappy_investors & sep_shock_customers),
    }


def load_and_harmonize(data_dir: Path) -> HarmonizedDataset:
    """Orchestrate Steps 1-7 to produce the complete harmonized dataset and audit metrics."""
    orig_dir = data_dir / "original_ing_pack"
    if not orig_dir.exists():
        orig_dir = data_dir
    added_dir = data_dir / "added_synthetic_sources"
    if not added_dir.exists():
        added_dir = data_dir

    raw_customers = _read_csv(orig_dir / "customers.csv")
    raw_holdings = _read_csv(orig_dir / "holdings_snapshot.csv")
    raw_flows = _read_csv(orig_dir / "monthly_flows.csv")
    raw_events = _read_csv(orig_dir / "app_events.csv")
    raw_id_map = _read_csv(orig_dir / "app_id_map.csv")
    raw_campaigns = {c["campaign_id"]: c for c in _read_csv(orig_dir / "campaigns.csv")}
    raw_contacts = _read_csv(orig_dir / "campaign_contacts.csv")
    raw_appointments = _read_csv(orig_dir / "advisor_appointments.csv")
    raw_targets = _read_csv(orig_dir / "targets_2026.csv")
    catalogue = load_product_catalogue(data_dir)
    raw_perf = _read_csv(added_dir / "portfolio_performance_quarterly.csv")

    customers, seg_fixes, rp_counts = _step1_load_customers(raw_customers)
    holdings_by_account, quarantined, hold_stats = _step2_load_and_quarantine_holdings(raw_holdings, customers)
    sep_shock_customers, flow_stats = _step3_analyze_monthly_flows(raw_flows, holdings_by_account, customers)
    _step4_attach_quarterly_performance(raw_perf, customers)
    app_stats = _step5_clean_app_events(raw_events, raw_id_map, customers)
    camp_stats = _step6_audit_campaigns(raw_campaigns, raw_contacts, customers)
    appt_stats = _step7_scan_advisor_appointments(raw_appointments, customers, sep_shock_customers)

    metrics: dict[str, object] = {
        "as_of_date": policy.AS_OF_DATE.isoformat(),
        "policy_version": policy.POLICY_VERSION,
        "max_risk_profile_age_years": policy.MAX_RISK_PROFILE_AGE_YEARS,
        "total_customers": len(customers),
        "total_investors": sum(1 for c in customers.values() if c.is_investor),
        "segment_alias_fixes": seg_fixes,
        "private_banking_total": sum(1 for c in customers.values() if c.segment == "Private Banking"),
        "risk_profile_status_counts": rp_counts,
        **hold_stats,
        **flow_stats,
        **app_stats,
        **camp_stats,
        **appt_stats,
    }

    return HarmonizedDataset(
        customers=customers,
        product_catalogue=catalogue,
        raw_targets=raw_targets,
        raw_campaigns=raw_campaigns,
        raw_contacts=raw_contacts,
        raw_flows=raw_flows,
        holdings_by_account=holdings_by_account,
        quarantined_holdings=quarantined,
        raw_performance=raw_perf,
        metrics=metrics,
    )
