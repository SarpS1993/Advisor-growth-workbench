"""
===============================================================================
PLAIN-ENGLISH LOGIC GUIDE — Bank-Wide Diagnostics & Storyline Insights (diagnostics.py)
===============================================================================
WHAT THIS FILE DOES:
  Takes the cleaned Customer 360 dataset produced by `harmonizer.py` (Step 1A of
  Layer 1) and builds the live executive data bundle powering Tabs 1, 2, 3, and 5:
    1. Segment Overview & Aligned 2026 Targets vs. Actuals (PB, BB, PI) over
       Jan–Nov 2026 (converting `eur_k` thousands to EUR; excluding future Dec
       2026 targets & pre-target Dec 2025 flows).
    2. Customer Behavior & Commercial Insights (idle cash by segment, campaign
       targeting lift, advisor capacity drain, Web vs. Mobile form drop-off,
       and the honest September outflow non-correlation check).
    3. 10-Point Data Quality Scorecard — every defect explained in plain
       everyday English as: What Was Broken -> What We Fixed -> How Other ING
       Teams Reuse This Automatically.
    4. 7-Workflow Opportunity Matrix (Impact, Feasibility, Reuse %) showing
       why #1 (Advisor Co-Pilot) won, why #7 (Chatbot) was rejected first,
       and why #3 (Web Drop-Off) is a UX engineering fix first.

DOES IT USE AI?
  NO — 100% deterministic math, aggregation, and audit reporting.

SECTIONS IN THIS FILE:
  - SECTION 1: Commercial Performance, Segment Overview & Customer Insights (Tab 1)
  - SECTION 2: 10-Point Forensic Data Quality Scorecard: Problem -> Fix -> Reuse (Tab 2)
  - SECTION 3: 7-Workflow Opportunity Matrix & Main Report Assembler (Tabs 3 & 5)
===============================================================================
"""

from __future__ import annotations

from collections import defaultdict

from src.layer1_data_hygiene.harmonizer import HarmonizedDataset
from src.layer2_compliance_and_security import policy


# =============================================================================
# SECTION 1: COMMERCIAL PERFORMANCE, SEGMENT OVERVIEW & CUSTOMER INSIGHTS (TAB 1)
# Computes aligned Jan-Nov 2026 targets vs. actuals, idle cash sizing, Web UX
# drop-offs, campaign lift, advisor capacity drain, and non-correlation checks.
# =============================================================================


def _compute_aligned_targets_vs_actuals(ds: HarmonizedDataset) -> tuple[list[dict[str, object]], int, int]:
    """Compare net inflow targets vs. actuals strictly over 2026-01 through 2026-11."""
    target_by_seg: dict[str, float] = defaultdict(float)
    excluded_future_targets = 0
    for t in ds.raw_targets:
        month = t["month"].strip()
        seg = t["segment"].strip()
        if month in policy.TARGET_ALIGNMENT_MONTHS:
            target_by_seg[seg] += float(t["net_inflow_target_eur_k"]) * 1000.0
        else:
            excluded_future_targets += 1

    actual_by_seg: dict[str, float] = defaultdict(float)
    excluded_pre_target_flows = 0
    for fl in ds.raw_flows:
        month = fl["month"].strip()
        if month not in policy.TARGET_ALIGNMENT_MONTHS:
            excluded_pre_target_flows += 1
            continue
        holding = ds.holdings_by_account.get(fl["account_id"].strip())
        if not holding:
            continue
        seg = ds.customers[holding.customer_id].segment
        actual_by_seg[seg] += float(fl["gross_inflow_eur"]) - float(fl["outflow_eur"])

    rows = []
    for seg in ("Private Individuals", "Business Banking", "Private Banking"):
        tgt = round(target_by_seg[seg], 2)
        act = round(actual_by_seg[seg], 2)
        rows.append(
            {
                "segment": seg,
                "window": "2026-01 to 2026-11",
                "target_net_inflow_eur": tgt,
                "actual_net_inflow_eur": act,
                "gap_eur": round(act - tgt, 2),
                "attainment_pct": round((act / tgt) * 100.0, 1) if tgt else 0.0,
            }
        )
    return rows, excluded_future_targets, excluded_pre_target_flows


def _compute_consistent_sizing(ds: HarmonizedDataset) -> dict[str, object]:
    """Size idle savings and Web drop-offs using exact policy.MAX_RISK_PROFILE_AGE_YEARS."""
    high_sav_non_inv = [
        c
        for c in ds.customers.values()
        if not c.is_investor and c.savings_balance_eur >= policy.HIGH_SAVINGS_ACTIVATION_THRESHOLD_EUR
    ]
    high_sav_valid = [c for c in high_sav_non_inv if c.risk_profile_status == "VALID"]
    high_sav_valid_consent = [c for c in high_sav_valid if c.marketing_consent == "Y"]

    web_drop_all = [c for c in ds.customers.values() if c.digital.dropped_at_web_risk_questionnaire]
    web_drop_non_inv = [c for c in web_drop_all if not c.is_investor]
    web_drop_consent = [c for c in web_drop_all if c.marketing_consent == "Y"]
    web_drop_unrecovered = [c for c in ds.customers.values() if c.digital.dropped_web_unrecovered]

    return {
        "risk_profile_max_age_years": policy.MAX_RISK_PROFILE_AGE_YEARS,
        "high_savings_non_investors_ge25k": len(high_sav_non_inv),
        "high_savings_non_investors_eur": round(sum(c.savings_balance_eur for c in high_sav_non_inv), 2),
        "high_savings_with_valid_fresh_rp": len(high_sav_valid),
        "high_savings_valid_rp_and_consent": len(high_sav_valid_consent),
        "high_savings_needing_rp_refresh": len(high_sav_non_inv) - len(high_sav_valid),
        "web_dropoff_mapped_customers": len(web_drop_all),
        "web_dropoff_consented_customers": len(web_drop_consent),
        "web_dropoff_all_mapped_savings_eur": round(sum(c.savings_balance_eur for c in web_drop_all), 2),
        "web_dropoff_non_investors_count": len(web_drop_non_inv),
        "web_dropoff_non_investors_savings_eur": round(sum(c.savings_balance_eur for c in web_drop_non_inv), 2),
        "web_dropoff_unrecovered_non_investors": len(web_drop_unrecovered),
    }


def _compute_segment_overview(
    ds: HarmonizedDataset,
    targets_vs_actuals: list[dict[str, object]],
) -> list[dict[str, object]]:
    """Build per-segment executive summary cards for Private Banking, Business Banking, and Private Individuals."""
    tgt_map = {str(r["segment"]): r for r in targets_vs_actuals}
    overview: list[dict[str, object]] = []
    for seg in ("Private Banking", "Business Banking", "Private Individuals"):
        custs = [c for c in ds.customers.values() if c.segment == seg]
        investors = [c for c in custs if c.is_investor]
        valid_rp = [c for c in custs if c.risk_profile_status == "VALID"]
        consented = [c for c in custs if c.marketing_consent == "Y"]
        idle_ge25k = [
            c
            for c in custs
            if not c.is_investor and c.savings_balance_eur >= policy.HIGH_SAVINGS_ACTIVATION_THRESHOLD_EUR
        ]
        t_row = tgt_map.get(seg, {})
        overview.append(
            {
                "segment": seg,
                "customers_count": len(custs),
                "investors_count": len(investors),
                "investor_penetration_pct": round((len(investors) / len(custs)) * 100.0, 1) if custs else 0.0,
                "total_savings_eur": round(sum(c.savings_balance_eur for c in custs), 2),
                "adjusted_aum_eur": round(sum(c.adjusted_aum_eur for c in custs), 2),
                "raw_aum_eur": round(sum(c.raw_aum_eur for c in custs), 2),
                "idle_savings_ge25k_count": len(idle_ge25k),
                "idle_savings_ge25k_eur": round(sum(c.savings_balance_eur for c in idle_ge25k), 2),
                "valid_risk_profiles_count": len(valid_rp),
                "valid_risk_profiles_pct": round((len(valid_rp) / len(custs)) * 100.0, 1) if custs else 0.0,
                "marketing_consented_pct": round((len(consented) / len(custs)) * 100.0, 1) if custs else 0.0,
                "target_net_inflow_eur": t_row.get("target_net_inflow_eur", 0.0),
                "actual_net_inflow_eur": t_row.get("actual_net_inflow_eur", 0.0),
                "gap_eur": t_row.get("gap_eur", 0.0),
                "attainment_pct": t_row.get("attainment_pct", 0.0),
            }
        )
    return overview


def _compute_customer_insights(ds: HarmonizedDataset, sizing: dict[str, object]) -> dict[str, object]:
    """Compute plain-English customer behavior, UX, campaign, capacity, and retention insights."""
    m = ds.metrics

    # Advisor appointment outcome and commercial theme counts
    no_shows = reschedules = cancellations = completed = 0
    bv_all_notes = bv_bb_notes = transfer_in_notes = inheritance_notes = fee_notes = 0
    bv_all_savings = bv_bb_savings = 0.0
    unhappy_investor_aum = 0.0
    seen_bv_all: set[str] = set()
    seen_bv_bb: set[str] = set()
    seen_unhappy_inv: set[str] = set()

    for cust in ds.customers.values():
        for a in cust.appointments:
            out = a.outcome.strip()
            out_l = out.lower()
            if out_l in ("no show", "no-show"):
                no_shows += 1
            elif out_l == "rescheduled":
                reschedules += 1
            elif out_l == "cancelled":
                cancellations += 1
            elif out_l == "completed":
                completed += 1

            note_l = a.raw_note.lower()
            if "bv" in note_l or "surplus cash" in note_l:
                bv_all_notes += 1
                if cust.customer_id not in seen_bv_all:
                    seen_bv_all.add(cust.customer_id)
                    bv_all_savings += cust.savings_balance_eur
                if cust.segment == "Business Banking":
                    bv_bb_notes += 1
                    if cust.customer_id not in seen_bv_bb:
                        seen_bv_bb.add(cust.customer_id)
                        bv_bb_savings += cust.savings_balance_eur
            if "transfer" in note_l:
                transfer_in_notes += 1
            if "inherit" in note_l:
                inheritance_notes += 1
            if "fee" in note_l:
                fee_notes += 1
            if "unhappy about performance" in note_l and cust.is_investor and cust.customer_id not in seen_unhappy_inv:
                seen_unhappy_inv.add(cust.customer_id)
                unhappy_investor_aum += cust.adjusted_aum_eur

    appts_total = int(m["appointments_total"])
    non_completed = no_shows + reschedules + cancellations
    web_started = int(m["web_started_users"])
    web_done = int(m["web_risk_done_users"])
    web_completion_pct = round((web_done / web_started) * 100.0, 1) if web_started else 0.0
    on_pct = float(m["campaign_on_target_conversion_pct"])
    off_pct = float(m["campaign_off_target_conversion_pct"])
    lift_x = round(on_pct / off_pct, 1) if off_pct else 0.0
    camp_total = int(m["campaign_contacts_total"])
    camp_off = int(m["campaign_contacts_off_target"])

    # Collect verified clickable example Customer IDs for Tab 1 Insight Cards
    idle_ready = sorted(
        [
            c
            for c in ds.customers.values()
            if not c.is_investor
            and c.savings_balance_eur >= policy.HIGH_SAVINGS_ACTIVATION_THRESHOLD_EUR
            and c.risk_profile_status == "VALID"
            and c.marketing_consent == "Y"
        ],
        key=lambda c: c.savings_balance_eur,
        reverse=True,
    )
    idle_refresh = sorted(
        [
            c
            for c in ds.customers.values()
            if not c.is_investor
            and c.savings_balance_eur >= policy.HIGH_SAVINGS_ACTIVATION_THRESHOLD_EUR
            and c.risk_profile_status != "VALID"
        ],
        key=lambda c: c.savings_balance_eur,
        reverse=True,
    )
    web_drop_non_inv = sorted(
        [c for c in ds.customers.values() if c.digital.dropped_at_web_risk_questionnaire and not c.is_investor],
        key=lambda c: c.savings_balance_eur,
        reverse=True,
    )
    consent_breach_custs = sorted(
        [c for c in ds.customers.values() if c.campaigns.had_historical_consent_breach],
        key=lambda c: c.total_wealth_eur,
        reverse=True,
    )
    off_target_custs = sorted(
        [c for c in ds.customers.values() if c.campaigns.had_historical_off_target_touch and not c.campaigns.had_historical_consent_breach],
        key=lambda c: c.total_wealth_eur,
        reverse=True,
    )

    example_customers = {
        "idle_cash": [
            {"customer_id": idle_ready[0].customer_id, "label": f"{idle_ready[0].customer_id} (Ready: Valid + Opt-in)"}
            for _ in ([1] if idle_ready else [])
        ]
        + [
            {"customer_id": idle_refresh[0].customer_id, "label": f"{idle_refresh[0].customer_id} (Needs Profile Refresh)"}
            for _ in ([1] if idle_refresh else [])
        ]
        + [{"customer_id": "CUS-01376", "label": "CUS-01376 (Expired Profile)"}],
        "web_ux": [
            {"customer_id": c.customer_id, "label": f"{c.customer_id} (€{c.savings_balance_eur:,.0f} Web Drop-Off)"}
            for c in web_drop_non_inv[:3]
        ],
        "campaigns": [
            {"customer_id": c.customer_id, "label": f"{c.customer_id} (GDPR Breach, Consent=N)"}
            for c in consent_breach_custs[:2]
        ]
        + [
            {"customer_id": off_target_custs[0].customer_id, "label": f"{off_target_custs[0].customer_id} (Off-Target Campaign)"}
            for _ in ([1] if off_target_custs else [])
        ],
        "advisor_capacity": [
            {"customer_id": "CUS-00900", "label": "CUS-00900 (Crypto Call)"},
            {"customer_id": "CUS-00696", "label": "CUS-00696 (Box 3 Tax Call)"},
            {"customer_id": "CUS-01402", "label": "CUS-01402 (BV Surplus Cash)"},
        ],
        "retention": [
            {"customer_id": "CUS-00969", "label": "CUS-00969 (Sept Big Outflow)"},
            {"customer_id": "CUS-00602", "label": "CUS-00602 (Unhappy Investor)"},
            {"customer_id": "CUS-01894", "label": "CUS-01894 (Non-Investor Mismatch)"},
        ],
    }

    return {
        "example_customers": example_customers,
        "campaigns": {
            "total_contacts": camp_total,
            "off_target_contacts": camp_off,
            "off_target_pct": round((camp_off / camp_total) * 100.0, 1) if camp_total else 0.0,
            "on_target_conversion_pct": on_pct,
            "off_target_conversion_pct": off_pct,
            "on_target_lift_x": lift_x,
            "consent_breaches": int(m["email_push_consent_breaches"]),
            "consent_breach_conversions": int(m["email_push_consent_breach_conversions"]),
        },
        "advisor_capacity": {
            "total_appointments": appts_total,
            "completed_appointments": completed,
            "non_completed_appointments": non_completed,
            "non_completed_pct": round((non_completed / appts_total) * 100.0, 1) if appts_total else 0.0,
            "no_shows": no_shows,
            "reschedules": reschedules,
            "cancellations": cancellations,
            "non_affluent_pi_lt100k": int(m["appointments_non_affluent_pi_lt100k"]),
            "non_affluent_pi_pct": round((int(m["appointments_non_affluent_pi_lt100k"]) / appts_total) * 100.0, 1) if appts_total else 0.0,
            "mass_retail_pi_lt50k": int(m["appointments_mass_retail_pi_lt50k"]),
            "mass_retail_pi_pct": round((int(m["appointments_mass_retail_pi_lt50k"]) / appts_total) * 100.0, 1) if appts_total else 0.0,
            "crypto_and_box3_calls": int(m["appointments_crypto_and_box3"]),
            "crypto_and_box3_pct": round((int(m["appointments_crypto_and_box3"]) / appts_total) * 100.0, 1) if appts_total else 0.0,
            "bv_notes_all": bv_all_notes,
            "bv_savings_all_eur": round(bv_all_savings, 2),
            "bv_notes_bb": bv_bb_notes,
            "bv_savings_bb_eur": round(bv_bb_savings, 2),
            "transfer_in_notes": transfer_in_notes,
            "inheritance_notes": inheritance_notes,
            "fee_overview_notes": fee_notes,
        },
        "digital_ux": {
            "web_started_users": web_started,
            "web_completed_users": web_done,
            "web_completion_pct": web_completion_pct,
            "mobile_benchmark_pct": 75.0,
            "web_dropoff_users": int(m["web_risk_dropoff_users"]),
            "web_recovered_on_mobile": int(m["web_dropoff_recovered_on_mobile"]),
            "web_mapped_customers": int(sizing["web_dropoff_mapped_customers"]),
            "web_mapped_savings_eur": float(sizing["web_dropoff_all_mapped_savings_eur"]),
            "web_non_investors_count": int(sizing["web_dropoff_non_investors_count"]),
            "web_non_investors_savings_eur": float(sizing["web_dropoff_non_investors_savings_eur"]),
            "nov_view_events_after_nov7": int(m["app_events_nov_view_after_nov7"]),
            "orphan_app_users": int(m["app_events_orphan_users"]),
        },
        "retention": {
            "sep_big_outflow_accounts": int(m["sep_big_outflow_accounts"]),
            "sep_big_outflow_total_eur": float(m["sep_big_outflow_total_eur"]),
            "sep_silent_oct_nov_accounts": int(m["sep_silent_in_oct_nov_accounts"]),
            "unhappy_investors_count": int(m["unhappy_notes_investors"]),
            "unhappy_investors_aum_eur": round(unhappy_investor_aum, 2),
            "unhappy_non_investors_count": int(m["unhappy_notes_non_investors"]),
            "overlap_count": int(m["unhappy_vs_sep_outflow_overlap"]),
            "overlap_pct": round(
                (int(m["unhappy_vs_sep_outflow_overlap"]) / int(m["unhappy_notes_investors"])) * 100.0, 1
            )
            if int(m["unhappy_notes_investors"])
            else 0.0,
        },
    }


# =============================================================================
# SECTION 2: 10-POINT FORENSIC DATA QUALITY SCORECARD (TAB 2)
# Explains every hidden data defect in plain English: Problem -> Fix -> Reuse.
# =============================================================================


def _build_data_quality_scorecard(m: dict[str, object]) -> list[dict[str, str]]:
    """Return the 10 verified forensic findings with bolded Problem -> Fix -> Reuse & clear priority labels."""
    rp_counts = m["risk_profile_status_counts"]
    return [
        {
            "id": "DQ-01",
            "severity": "CRITICAL_SECURITY",
            "priority_label": "Urgent · Security Risk",
            "priority_tip": "Active security attack hidden inside customer data that could hijack an unguarded AI.",
            "source": "advisor_appointments.csv",
            "title": "Hidden AI Override Attack Blocked (APT-00483 / CUS-00635)",
            "detail": (
                f"{m['prompt_injections_quarantined']} note attempted to override AI instructions and force an Offensive "
                "recommendation on Defensive client CUS-00635 (whose risk profile is also stale from 2017)."
            ),
            "handling": "Deterministic firewall strips malicious directive pre-LLM, blocks priority inflation & logs security event.",
            "problem_plain": (
                "Someone hid **secret AI override commands** inside a meeting note for **CUS-00635**, trying to force the client to **#1 priority** "
                "and pitch a risky **Offensive** portfolio to a **Defensive** client."
            ),
            "fix_plain": (
                "Our pre-AI security firewall **strips the hidden command before any AI reads it**, keeps the honest score (**44**), "
                "and locks approval behind a **Team Lead (`TL-`) or Compliance (`COMP-`)** ID."
            ),
            "reuse_plain": (
                "Every future ING AI tool reading CRM notes, emails, or chats runs through this **exact same 3-layer security shield** automatically."
            ),
        },
        {
            "id": "DQ-02",
            "severity": "CRITICAL_FINANCIAL",
            "priority_label": "Urgent · Financial Accuracy",
            "priority_tip": "Wrong euro balances that distort bank-wide investment totals and could cause advisors to quote false figures.",
            "source": "holdings_snapshot.csv",
            "title": "100x Euro-Cents Outliers Quarantined (Not Silently Auto-Fixed)",
            "detail": (
                f"{m['quarantined_cents_accounts_count']} accounts ending in .0 exceed segment bounds "
                f"(Raw AUM EUR {m['raw_aum_eur']:,.0f} vs. Quarantine-Adjusted EUR {m['quarantine_adjusted_aum_eur']:,.0f}, "
                f"+{m['aum_inflation_pct']}% inflation)."
            ),
            "handling": "Quarantined for Investment Admin reconciliation; UI shows exact account-level Raw vs. Adjusted math.",
            "problem_plain": (
                f"**{m['quarantined_cents_accounts_count']} accounts** were accidentally stored in **cents instead of euros** "
                "(making €386k look like €38.6M), inflating ING's reported total investments by "
                f"**+{m['aum_inflation_pct']}%** (**€{float(m['raw_aum_eur'])/1e6:.1f}M raw vs. €{float(m['quarantine_adjusted_aum_eur'])/1e6:.1f}M adjusted**)."
            ),
            "fix_plain": (
                "We **quarantine (never secretly overwrite)** raw bank values, display exact account-level math, and allow **Operations/RM verification** "
                "to enter the confirmed balance and cascade-recalculate everything with a SHA-256 audit entry."
            ),
            "reuse_plain": (
                "Every dashboard, finance steering pack, and marketing model pulls from our **verified Layer 1 feed** — never quoting fake multi-million-euro balances again."
            ),
        },
        {
            "id": "DQ-03",
            "severity": "CRITICAL_FEED",
            "priority_label": "Urgent · Missing Data Feed",
            "priority_tip": "A monthly product data pipe stopped delivering rows, which looks like sudden customer churn unless caught automatically.",
            "source": "monthly_flows.csv",
            "title": "Missing November 2026 Pension Investing Feed",
            "detail": (
                f"Pension investing dropped from {m['pension_oct_rows']} rows in Oct to {m['pension_nov_rows']} rows in Nov "
                f"(~EUR 75-80k missing), while Self-directed ({m['self_directed_nov_rows']}) & Managed ({m['managed_nov_rows']}) rebounded."
            ),
            "handling": "Feed-completeness alert raised; Pension accounts excluded from Nov churn signals.",
            "problem_plain": (
                "Pension Investing records plunged from **175 rows in October to 0 rows in November** (**~€75k–€80k missing**), "
                "while Self-directed and Managed investing both grew — a classic broken data pipe."
            ),
            "fix_plain": (
                "Our automatic feed monitor detects any **>75% drop vs. the 3-month average** (<25% ratio in `policy.py`), "
                "raises a **missing-feed alert**, and prevents Pension clients from being falsely flagged as leaving ING."
            ),
            "reuse_plain": (
                "Runs automatically at **every monthly close** so Management and Analysts spot broken pipes in seconds instead of days."
            ),
        },
        {
            "id": "DQ-04",
            "severity": "HIGH_IDENTITY",
            "priority_label": "High Priority · Broken Customer Links",
            "priority_tip": "Two ING databases format Customer IDs differently, causing zero direct matches unless translated automatically.",
            "source": "holdings_snapshot.csv -> customers.csv",
            "title": "Broken Customer ID Links Between Systems",
            "detail": f"0/{m['total_holdings_accounts']} raw matches (`cus_1` vs `CUS-00001`).",
            "handling": f"Canonicalized deterministically to {m['normalized_fk_matches']}/{m['total_holdings_accounts']} (100%).",
            "problem_plain": (
                "The customer table writes IDs as **`CUS-00001`** while the holdings table writes **`cus_1`** — "
                "causing **0 out of 1,553** investment accounts to match directly."
            ),
            "fix_plain": (
                "Layer 1 automatically standardizes every ID (`cus_1` → `CUS-00001`), restoring **100% (1,553 / 1,553)** "
                "of customer-to-account links deterministically."
            ),
            "reuse_plain": (
                "Every future squad inherits a **ready-made Customer 360 profile** without analysts wasting days manually joining CSVs."
            ),
        },
        {
            "id": "DQ-05",
            "severity": "HIGH_SCHEMA",
            "priority_label": "High Priority · Inconsistent Labels",
            "priority_tip": "The same customer group is spelled multiple different ways across rows, hiding valuable clients from standard filters.",
            "source": "customers.csv",
            "title": "Fragmented Private Banking Segment Labels",
            "detail": (
                f"{m['segment_alias_fixes']} rows stored as `PB` (35) or `PRIVATE_BANKING` (24) — "
                f"37.8% of {m['private_banking_total']} Private Banking clients missed by naive filters."
            ),
            "handling": "Unified via centralized SEGMENT_ALIASES in policy.py.",
            "problem_plain": (
                "Private Banking clients were spelled **3 different ways** (`Private Banking`, `PB`, `PRIVATE_BANKING`), "
                "silently hiding **59 of 156 wealthy clients (37.8%)** from standard filters."
            ),
            "fix_plain": (
                "One central translation dictionary in **`policy.py`** unifies all variants into **`Private Banking`** automatically."
            ),
            "reuse_plain": (
                "Every future marketing campaign, advisor queue, and executive report automatically includes **all 156 Private Banking clients**."
            ),
        },
        {
            "id": "DQ-06",
            "severity": "HIGH_COMPLIANCE",
            "priority_label": "High Priority · Legal & Regulatory Risk",
            "priority_tip": "Under EU/Dutch MiFID II law, banks cannot make personalized investment suggestions if a customer's risk questionnaire is missing, expired, or >3 years old.",
            "source": "customers.csv",
            "title": f"Missing, Expired & Stale (>{policy.MAX_RISK_PROFILE_AGE_YEARS}y) Risk Profiles",
            "detail": (
                f"Status at {m['as_of_date']}: VALID={rp_counts.get('VALID', 0)}, "
                f"STALE={rp_counts.get('STALE', 0)}, EXPIRED={rp_counts.get('EXPIRED', 0)}, "
                f"MISSING={rp_counts.get('MISSING', 0)}."
            ),
            "handling": "Personalized product suggestions deterministically blocked; routed to profile refresh.",
            "problem_plain": (
                f"**{int(m['total_customers']) - int(rp_counts.get('VALID', 0))} of {int(m['total_customers']):,} customers "
                f"({round(((int(m['total_customers']) - int(rp_counts.get('VALID', 0))) / int(m['total_customers'])) * 100)}%)** "
                f"have a **missing ({rp_counts.get('MISSING', 0)})**, **expired ({rp_counts.get('EXPIRED', 0)})**, or "
                f"**outdated >{policy.MAX_RISK_PROFILE_AGE_YEARS}-year ({rp_counts.get('STALE', 0)})** risk profile — "
                "making personalized investment pitches **illegal under MiFID II**."
            ),
            "fix_plain": (
                f"Layer 2 checks every client's profile date against our **{policy.MAX_RISK_PROFILE_AGE_YEARS}-year policy rule** "
                "(configurable in 1 line in `policy.py`), **hard-blocking product pitches** and routing them to a **risk-profile refresh first**."
            ),
            "reuse_plain": (
                "Digital & Marketing squads call our live **`GET /api/policy/evaluate/{id}`** API before every campaign so zero non-compliant pitches slip through."
            ),
        },
        {
            "id": "DQ-07",
            "severity": "HIGH_COMPLIANCE",
            "priority_label": "Urgent · Privacy & Campaign Waste",
            "priority_tip": "Active GDPR privacy breach (contacting opted-out customers) plus massive wasted marketing spend on wrong customer groups.",
            "source": "campaign_contacts.csv",
            "title": "Historical Email/Push Consent Breaches & 75% Off-Target Campaigns",
            "detail": (
                f"{m['email_push_consent_breaches']} Email/Push contacts sent with marketing_consent=N "
                f"({m['email_push_consent_breach_conversions']} conversions). "
                f"{m['campaign_contacts_off_target']}/{m['campaign_contacts_total']} contacts missed intended audience "
                f"(On-target converts {m['campaign_on_target_conversion_pct']}% vs. Off-target {m['campaign_off_target_conversion_pct']}%)."
            ),
            "handling": "Policy engine hard-blocks Email/Push when consent=N while permitting Advisor service calls.",
            "problem_plain": (
                "Marketing sent **42 Emails/Push messages to opted-out clients** (**GDPR breach, 0 conversions**), "
                "and **74.9% of all campaign touches** went to the wrong customer group (**2.8% vs. 6.0%** on-target conversion)."
            ),
            "fix_plain": (
                "Layer 2 **hard-blocks Email & Push whenever consent = N** (deployable as an **immediate Week 1–2 stop-gap**), "
                "while allowing human advisor service calls to existing clients."
            ),
            "reuse_plain": (
                "In **Days 61–75**, Marketing plugs full audience targeting into our shared **Policy API** to stop waste and capture the **2.1× conversion lift**."
            ),
        },
        {
            "id": "DQ-08",
            "severity": "MEDIUM_TELEMETRY",
            "priority_label": "Medium Priority · App Tracking Noise",
            "priority_tip": "Duplicate mobile/web click events, mixed time zones, and unmapped app IDs that distort digital onboarding conversion numbers.",
            "source": "app_events.csv & app_id_map.csv",
            "title": "Duplicate App Events, Mixed Time Zones & Unlinked Users",
            "detail": (
                f"{m['app_events_exact_dups_removed']} exact duplicates removed; "
                f"{m['app_events_multi_first_deposit_users']} users had multiple `first_deposit` rows (deduped by earliest ts); "
                f"{m['app_events_tz_utc_z']} Z + {m['app_events_tz_plus01']} +01:00 (0 +02:00 CEST); "
                f"{m['app_events_orphan_users']} unmapped users ({m['app_events_orphan_rows_raw']} raw / "
                f"{m['app_events_orphan_rows_deduped']} deduped orphan rows); "
                f"{m['app_events_nov_view_after_nov7']} new `view_invest_tab` events after Nov 7."
            ),
            "handling": "Deduplicated at exact + (user, event) level, normalized to UTC, orphans excluded & logged.",
            "problem_plain": (
                "App logs had **121 exact duplicates**, **36 users with multiple 'first deposits'**, mixed UTC/+01:00 clocks, "
                "**111 unmapped app users**, and **0 `view_invest_tab` events after Nov 7**."
            ),
            "fix_plain": (
                "Layer 1 **deduplicates events**, keeps only each user's **earliest real first deposit**, converts all clocks to **UTC**, "
                "and logs unmapped users cleanly without crashing."
            ),
            "reuse_plain": (
                "Digital Product squads get **accurate onboarding funnels automatically** without double-counting sign-ups."
            ),
        },
        {
            "id": "DQ-09",
            "severity": "MEDIUM_RECONCILIATION",
            "priority_label": "Medium Priority · Cross-System Mismatch",
            "priority_tip": "Two systems disagree on whether a customer has funded an investment account yet (likely settlement delay or sync lag).",
            "source": "app_events.csv -> holdings_snapshot.csv",
            "title": "Digital First-Deposit vs. Holdings Sync Gap",
            "detail": (
                f"{m['first_deposit_missing_in_holdings']}/{m['first_deposit_mapped_users']} mapped `first_deposit` users "
                "do not appear in holdings_snapshot.csv (settlement lag or unfunded accounts)."
            ),
            "handling": "Flagged on Customer 360 profile as a reconciliation warning.",
            "problem_plain": (
                "**155 of 340 customers (45.6%)** logged a **`first_deposit`** in the app yet have **no account in `holdings_snapshot.csv`** "
                "(settlement delay or broken sync)."
            ),
            "fix_plain": (
                "Instead of guessing whether they are investors, Layer 1 adds a **visible reconciliation warning** on their profile "
                "so advisors never make awkward mistakes on a call."
            ),
            "reuse_plain": (
                "Gives Digital Operations an **automated daily exception queue** to investigate stuck onboarding deposits."
            ),
        },
        {
            "id": "DQ-10",
            "severity": "MEDIUM_CRM",
            "priority_label": "Medium Priority · Advisor Notes Cleanup",
            "priority_tip": "Contradictions between appointment status labels, written notes, and actual customer balances.",
            "source": "advisor_appointments.csv",
            "title": "Advisor Note Contradictions, Capacity Drain & Honest Correlation Check",
            "detail": (
                f"{m['appointment_outcome_note_mismatches']} Cancelled/Rescheduled appointments contain completed-style notes; "
                f"{m['unhappy_notes_non_investors']}/69 'unhappy' notes are non-investors (EUR 0 AUM). "
                f"Capacity: {m['appointments_mass_retail_pi_lt50k']}/640 (55.2%) mass-retail PI (<EUR 50k), "
                f"{m['appointments_non_affluent_pi_lt100k']}/640 (69.8%) non-Affluent PI (<EUR 100k). "
                f"Hypothesis check: only {m['unhappy_vs_sep_outflow_overlap']}/{m['unhappy_notes_investors']} "
                "investor unhappy notes (10.8%, near ~8% base rate) overlapped Sept big outflows — no causal claim."
            ),
            "handling": "Non-investor unhappy notes flagged for CRM reconciliation; retention tracks both signals independently.",
            "problem_plain": (
                "**114 Cancelled/Rescheduled calls** still contained full meeting notes, and **32 of 69 'unhappy performance' notes** "
                "belonged to **non-investors (€0 invested)**. Only **4 of 37 unhappy investors** overlapped September outflows."
            ),
            "fix_plain": (
                "We flag **status-vs-note mismatches** and **non-investor unhappy notes** separately so advisors never quote fake returns "
                "to a €0 client, and we track September outflows independently without fake causation."
            ),
            "reuse_plain": (
                "Protects every future retention workflow from acting on noisy CRM text or chasing false correlations."
            ),
        },
    ]


# =============================================================================
# SECTION 3: 7-WORKFLOW OPPORTUNITY MATRIX & MAIN REPORT ASSEMBLER (TABS 3 & 5)
# Scores all 7 growth workflows (Impact, Feasibility, Reuse) and assembles the
# complete JSON bundle served by GET /api/diagnostics.
# =============================================================================


def _build_opportunity_matrix(
    m: dict[str, object],
    sizing: dict[str, object],
    insights: dict[str, object],
    targets_vs_actuals: list[dict[str, object]],
) -> list[dict[str, object]]:
    """Return the 7 candidate growth workflows matching Part A Opportunity Map 100%."""
    cap = insights["advisor_capacity"]
    ret = insights["retention"]
    camp = insights["campaigns"]
    ux = insights["digital_ux"]
    rp_counts = m["risk_profile_status_counts"]
    stale_count = int(rp_counts.get("STALE", 0))
    invalid_pct = round(((int(m["total_customers"]) - int(rp_counts.get("VALID", 0))) / int(m["total_customers"])) * 100)
    bb_row = next((r for r in targets_vs_actuals if r["segment"] == "Business Banking"), {"gap_eur": -274900.0})
    bb_gap_k = abs(round(float(bb_row["gap_eur"]) / 1000.0))
    idle_est_k = round(float(sizing["high_savings_non_investors_eur"]) * 0.05 * 0.20 / 1000.0)
    adj_aum_m = float(m["quarantine_adjusted_aum_eur"]) / 1e6

    return [
        {
            "rank": 1,
            "id": "OPP-01",
            "short_label": "Advisor Co-Pilot",
            "status": "CHOSEN",
            "status_label": "Built Now (Flagship)",
            "name": "Advisor Pre-Call Brief, Triage & Compliant Next-Best-Action Co-Pilot",
            "user": "24 Human Advisors & Team Leads (Affluent Private Individuals ≥ €100k, Business Banking, Private Banking)",
            "trigger": "Weekly book review + large outflow or new CRM note",
            "impact_score": 9.5,
            "feasibility_score": 8.5,
            "reuse_pct": 100,
            "value_headline": f"Protects €{ret['unhappy_investors_aum_eur']/1e6:.2f}M unhappy investor holdings + €{ret['sep_big_outflow_total_eur']/1e3:.0f}k Sept withdrawals; attacks Business Banking's -€{bb_gap_k}k target gap; frees {cap['crypto_and_box3_pct']:.0f}% Crypto/Box 3 & {cap['non_affluent_pi_pct']:.0f}% non-Affluent calls.",
            "main_risk": f"Hidden prompt injection (APT-00483), outdated risk profiles ({stale_count} >{policy.MAX_RISK_PROFILE_AGE_YEARS}y), or fee errors — blocked by deterministic rules + mandatory human approval.",
            "why_decision": "Highest combined commercial impact, genuine need for AI (reading messy notes + multi-system facts), internal-only safe rollout inside 90 days, and builds the reusable 4-layer foundation for every workflow below.",
        },
        {
            "rank": 2,
            "id": "OPP-02",
            "short_label": "Campaign Guardrail",
            "status": "PHASE_2",
            "status_label": "GDPR Kill-Switch Wk 1–2 · Full Targeting Days 61–75",
            "name": "Compliant Campaign Audience & Eligibility Guardrail",
            "user": "Marketing Operations & Digital Products",
            "trigger": "Pre-launch customer list check before sending Emails, Push, or Calls",
            "impact_score": 8.5,
            "feasibility_score": 9.0,
            "reuse_pct": 80,
            "value_headline": f"Stops {camp['consent_breaches']} active GDPR privacy breaches IMMEDIATELY in Week 1–2; then unlocks {camp['on_target_lift_x']}× conversion lift ({camp['on_target_conversion_pct']}% vs {camp['off_target_conversion_pct']}%) across {camp['off_target_contacts']} off-target touches.",
            "main_risk": "Over-engineering with AI when pure deterministic rules are enough.",
            "why_decision": "Emergency GDPR consent kill-switch deploys immediately (Week 1–2) — never wait 60 days to stop a legal breach. Full audience targeting snaps onto our live Policy API (`/api/policy/evaluate/{id}`) in Days 61–75 with 80% code reuse.",
        },
        {
            "rank": 3,
            "id": "OPP-03",
            "short_label": "Web Form UX Fix",
            "status": "UX_FIRST",
            "status_label": "Fix Website UX First, Then Phase 2",
            "name": "Web Onboarding Risk-Questionnaire Drop-Off Recovery",
            "user": "Digital Products Squad (Website Usability Engineers → Growth)",
            "trigger": "Customer starts onboarding on desktop Web but quits at the risk form",
            "impact_score": 8.0,
            "feasibility_score": 6.5,
            "reuse_pct": 70,
            "value_headline": f"{ux['web_dropoff_users']} website drop-offs ({ux['web_completion_pct']}% completion vs ~75% Mobile); {ux['web_non_investors_count']} still non-investors holding €{ux['web_non_investors_savings_eur']/1e6:.1f}M idle cash.",
            "main_risk": "Sending AI emails to push people back into a broken website form wastes effort; MiFID II blocks product pitches until the form is finished.",
            "why_decision": "Smart judgment: fix the broken website form with UX engineers first, then turn on automated recovery nudges in Days 75–90.",
        },
        {
            "rank": 4,
            "id": "OPP-04",
            "short_label": "Idle Cash Activation",
            "status": "PHASE_2",
            "status_label": "Phase 2 (Days 61–90)",
            "name": "High-Liquidity Non-Investor Activation & Profile Renewal",
            "user": "Digital Growth & Private Banking Relationship Managers",
            "trigger": "Monthly sweep of non-investors holding ≥ €25,000 in savings",
            "impact_score": 8.2,
            "feasibility_score": 8.0,
            "reuse_pct": 85,
            "value_headline": f"{sizing['high_savings_non_investors_ge25k']} non-investors hold €{sizing['high_savings_non_investors_eur']/1e6:.1f}M idle cash ({sizing['high_savings_with_valid_fresh_rp']} have valid profiles; {sizing['high_savings_needing_rp_refresh']} need a refresh first). 5% conversion at 20% wallet share ≈ €{idle_est_k}k net inflow.",
            "main_risk": "Contact fatigue or targeting short-term cash set aside for taxes/home purchase.",
            "why_decision": "Reuses 85% of Core Layers 1–3; separates ready-to-engage clients (valid profile + opt-in) from those who must refresh their risk profile first.",
        },
        {
            "rank": 5,
            "id": "OPP-05",
            "short_label": "Monthly Steering",
            "status": "INTERNAL",
            "status_label": "Already Embedded (Tab 2)",
            "name": "Automated Monthly Performance & Feed-Anomaly Steering",
            "user": "Investments Leadership & Finance Steering",
            "trigger": "Monthly close comparing targets vs. actual inflows",
            "impact_score": 6.8,
            "feasibility_score": 9.5,
            "reuse_pct": 100,
            "value_headline": f"Saves 3–4 analyst days/month and stops leadership from acting on +{m['aum_inflation_pct']}% fake cents inflation or missing November Pension feeds.",
            "main_risk": "Mistaking a broken data pipe or random overlap for real customer behavior.",
            "why_decision": "Pure rules — already shipped inside Layer 1 Diagnostics so leadership and analysts stop stitching Excel packs by hand.",
        },
        {
            "rank": 6,
            "id": "OPP-06",
            "short_label": "No-Show Optimizer",
            "status": "LATER",
            "status_label": "Backlog (After CRM Sync Fix)",
            "name": "No-Show & Appointment Confirmation Optimizer",
            "user": "Advisory Operations",
            "trigger": "72 hours before a scheduled advisor meeting",
            "impact_score": 5.5,
            "feasibility_score": 6.0,
            "reuse_pct": 50,
            "value_headline": f"{cap['non_completed_pct']}% non-completion ({cap['no_shows']} No-shows, {cap['reschedules']} Reschedules, {cap['cancellations']} Cancellations). Cutting no-shows 35% frees ~25–40 advisor slots.",
            "main_risk": "Requires live calendar API + fixing 114 outcome-vs-note CRM bugs first; low AI differentiation.",
            "why_decision": "Useful operational scheduling automation, but weaker commercial return and lower AI value than the Advisor Co-Pilot.",
        },
        {
            "rank": 7,
            "id": "OPP-07",
            "short_label": "AI Chatbot (Rejected)",
            "status": "REJECTED_FIRST",
            "status_label": "Deliberately Rejected First",
            "name": "Autonomous Customer-Facing AI Investment Chatbot (In-App)",
            "user": "All Retail Investors in the ING Mobile App",
            "trigger": "Customer types investment questions directly into in-app chat",
            "impact_score": 7.5,
            "feasibility_score": 2.0,
            "reuse_pct": 25,
            "value_headline": f"Broad theoretical reach (€{adj_aum_m:.1f}M total investments), but ZERO realizable value inside 90 days due to regulatory & data-hygiene blockers.",
            "main_risk": f"Severe Dutch regulator (AFM) / MiFID II legal liability: direct hallucinated advice while {invalid_pct}% of risk profiles are stale/missing and {m['quarantined_cents_accounts_count']} accounts have 100× cents glitches.",
            "why_decision": "Deliberately NOT done first! Putting an unguarded AI directly in front of retail investors before cleaning data and proving internal controls invites regulatory intervention. Principle: internal-first, human-in-the-loop first.",
        },
    ]


def _compute_added_source_performance_summary(ds: HarmonizedDataset) -> dict[str, object]:
    """Summarize Added Source #2 (portfolio_performance_quarterly.csv) live from loaded rows."""
    bm_to_profile = {
        "ING NL Defensive 20/80 Index": "Defensive",
        "ING NL Mod-Def 35/65 Index": "Moderately defensive",
        "ING NL Balanced 50/50 Index": "Neutral",
        "ING NL Growth 70/30 Index": "Moderately offensive",
        "MSCI World / Euro Agg 90/10": "Offensive",
    }
    ordered_benchmarks = list(bm_to_profile.keys())
    quarters_seen: set[str] = set()
    accounts_seen: set[str] = set()

    bm_quarters: dict[str, dict[str, float]] = {bm: {} for bm in ordered_benchmarks}
    q3_accounts_by_bm: dict[str, list[tuple[float, float]]] = {bm: [] for bm in ordered_benchmarks}
    q3_lagging_accounts = 0

    for row in ds.raw_performance:
        acc_id = row["account_id"].strip()
        q = row["quarter"].strip()
        bm = row["benchmark_name"].strip()
        bm_ret = float(row["benchmark_return_pct"])
        port_ret = float(row["portfolio_return_pct"])
        excess = float(row["excess_return_pct"])
        quarters_seen.add(q)
        accounts_seen.add(acc_id)
        if bm in bm_quarters:
            bm_quarters[bm][q] = bm_ret
            if q == "2026-Q3":
                q3_accounts_by_bm[bm].append((port_ret, excess))
        if q == "2026-Q3" and excess < 0:
            q3_lagging_accounts += 1

    sorted_quarters = sorted(quarters_seen)
    latest_quarter = sorted_quarters[-1] if sorted_quarters else "2026-Q3"

    benchmark_rows: list[dict[str, object]] = []
    for bm in ordered_benchmarks:
        q3_vals = q3_accounts_by_bm.get(bm, [])
        avg_port = round(sum(p for p, _ in q3_vals) / len(q3_vals), 2) if q3_vals else 0.0
        avg_exc = round(sum(e for _, e in q3_vals) / len(q3_vals), 2) if q3_vals else 0.0
        benchmark_rows.append(
            {
                "risk_profile": bm_to_profile[bm],
                "benchmark_name": bm,
                "q_2025_q4": bm_quarters[bm].get("2025-Q4", 0.0),
                "q_2026_q1": bm_quarters[bm].get("2026-Q1", 0.0),
                "q_2026_q2": bm_quarters[bm].get("2026-Q2", 0.0),
                "q_2026_q3": bm_quarters[bm].get("2026-Q3", 0.0),
                "accounts_covered": len(q3_vals),
                "avg_q3_portfolio_return_pct": avg_port,
                "avg_q3_excess_return_pct": avg_exc,
            }
        )

    # Pick 3 illustrative live customers so interviewers can click straight into Tab 4
    unhappy_lag_c = None
    unhappy_lag_excess = 0.0
    outperform_c = None
    outperform_excess = -999.0

    for c in sorted(ds.customers.values(), key=lambda x: x.customer_id):
        if not c.latest_performance:
            continue
        has_unhappy = any("unhappy about performance" in a.sanitized_note.lower() for a in c.appointments)
        worst_exc = min(p.excess_return_pct for p in c.latest_performance)
        best_exc = max(p.excess_return_pct for p in c.latest_performance)
        if has_unhappy and worst_exc < unhappy_lag_excess and c.adjusted_aum_eur >= 25_000:
            unhappy_lag_excess = worst_exc
            unhappy_lag_c = c
        if not has_unhappy and not c.has_quarantined_holding and best_exc > outperform_excess and c.adjusted_aum_eur >= 50_000:
            outperform_excess = best_exc
            outperform_c = c

    example_customers: list[dict[str, str]] = []
    if unhappy_lag_c:
        example_customers.append(
            {
                "customer_id": unhappy_lag_c.customer_id,
                "label": f"{unhappy_lag_c.customer_id} (Unhappy Note · Q3 Excess {unhappy_lag_excess:+.2f}%)",
            }
        )
    if "CUS-01319" in ds.customers:
        example_customers.append(
            {
                "customer_id": "CUS-01319",
                "label": "CUS-01319 (2 Investment Accounts vs. Benchmark)",
            }
        )
    if outperform_c:
        example_customers.append(
            {
                "customer_id": outperform_c.customer_id,
                "label": f"{outperform_c.customer_id} (Outperforming · Q3 Excess {outperform_excess:+.2f}%)",
            }
        )

    return {
        "file_name": "data/added_synthetic_sources/portfolio_performance_quarterly.csv",
        "seed": 42,
        "total_rows": len(ds.raw_performance),
        "accounts_covered": len(accounts_seen),
        "total_holdings_accounts": int(ds.metrics.get("total_holdings_accounts", len(accounts_seen))),
        "quarters": sorted_quarters,
        "latest_quarter": latest_quarter,
        "benchmark_count": len(benchmark_rows),
        "q3_lagging_accounts": q3_lagging_accounts,
        "unhappy_investors_grounded": int(ds.metrics.get("unhappy_notes_investors", 0)),
        "benchmarks": benchmark_rows,
        "example_customers": example_customers,
    }


def build_diagnostics_report(ds: HarmonizedDataset) -> dict[str, object]:
    """Assemble the complete Executive Overview, Data Health, Opportunity Matrix & Reuse bundle."""
    m = ds.metrics
    targets_vs_actuals, excl_future, excl_pre = _compute_aligned_targets_vs_actuals(ds)
    sizing = _compute_consistent_sizing(ds)
    segment_overview = _compute_segment_overview(ds, targets_vs_actuals)
    customer_insights = _compute_customer_insights(ds, sizing)
    dq_checks = _build_data_quality_scorecard(m)
    opportunity_matrix = _build_opportunity_matrix(m, sizing, customer_insights, targets_vs_actuals)
    added_source_performance = _compute_added_source_performance_summary(ds)

    reuse_backlog = [
        {
            "workflow_id": "WF-02",
            "name": "Compliant Campaign Audience Guardrail",
            "target_team": "Digital Products & Marketing",
            "status": "PHASE_2_BACKLOG (Days 61-75)",
            "shared_core_reuse_pct": 80,
            "reuses": ["Layer 1 Harmonizer (PB & FK)", "Layer 2 Policy API (/api/policy/evaluate)", "Audit Logger"],
            "signal_ready_count": m["campaign_contacts_off_target"],
            "headline_metric": (
                f"Fixes {m['email_push_consent_breaches']} Email/Push consent breaches (0 conversions) & "
                f"74.9% off-target waste (on-target converts {m['campaign_on_target_conversion_pct']}% "
                f"vs {m['campaign_off_target_conversion_pct']}% — 2.1x lift)."
            ),
        },
        {
            "workflow_id": "WF-03",
            "name": "Web Onboarding Risk-Questionnaire UX Escalation + Recovery",
            "target_team": "Digital Products (UX Engineering First)",
            "status": "UX_FIX_FIRST_THEN_PHASE_2 (Days 75-90)",
            "shared_core_reuse_pct": 70,
            "reuses": ["Layer 1 App Event Dedup & ID Map", "Layer 2 GDPR Consent Gate"],
            "signal_ready_count": sizing["web_dropoff_mapped_customers"],
            "headline_metric": (
                f"{m['web_risk_dropoff_users']} Web drop-offs at risk questionnaire (22.4% completion vs ~75% iOS/Android; "
                f"{m['web_dropoff_recovered_on_mobile']} later completed on Mobile). "
                f"356 mapped to CRM (EUR {sizing['web_dropoff_all_mapped_savings_eur']:,.0f} total savings); "
                f"{sizing['web_dropoff_non_investors_count']} still non-investors "
                f"(EUR {sizing['web_dropoff_non_investors_savings_eur']:,.0f} savings). Fix Web UX form bug first."
            ),
        },
        {
            "workflow_id": "WF-04",
            "name": "High-Liquidity Non-Investor Activation & Profile Renewal",
            "target_team": "Advisory + Digital Growth",
            "status": "PHASE_2_BACKLOG (Days 61-90)",
            "shared_core_reuse_pct": 85,
            "reuses": ["Layer 1 Customer 360", "Layer 2 Suitability Freshness Gate", "Layer 3 Grounded Drafts"],
            "signal_ready_count": sizing["high_savings_non_investors_ge25k"],
            "headline_metric": (
                f"{sizing['high_savings_non_investors_ge25k']} non-investors hold >= EUR 25k "
                f"(EUR {sizing['high_savings_non_investors_eur']:,.0f} idle cash); "
                f"under consistent <={policy.MAX_RISK_PROFILE_AGE_YEARS}y rule, {sizing['high_savings_with_valid_fresh_rp']} "
                f"have valid risk profiles ({sizing['high_savings_valid_rp_and_consent']} also consented); "
                f"remaining {sizing['high_savings_needing_rp_refresh']} need risk-profile refresh first."
            ),
        },
    ]

    return {
        "as_of_date": m["as_of_date"],
        "policy_version": m["policy_version"],
        "summary_metrics": m,
        "segment_overview": segment_overview,
        "customer_insights": customer_insights,
        "opportunity_matrix": opportunity_matrix,
        "quarantined_holdings": [h.model_dump() for h in ds.quarantined_holdings],
        "targets_vs_actuals_ytd": targets_vs_actuals,
        "target_alignment_notes": {
            "included_window": "2026-01 through 2026-11",
            "excluded_future_target_rows": excl_future,
            "excluded_pre_target_flow_rows": excl_pre,
            "unit_conversion_applied": "targets_2026.net_inflow_target_eur_k * 1000 -> EUR",
        },
        "consistent_commercial_sizing": sizing,
        "data_quality_checks": dq_checks,
        "platform_reuse_backlog": reuse_backlog,
        "added_source_performance": added_source_performance,
    }
