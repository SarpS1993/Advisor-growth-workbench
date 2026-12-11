"""
===============================================================================
PLAIN-ENGLISH LOGIC GUIDE — Added Synthetic Data Generator
===============================================================================
WHAT THIS FILE DOES:
  Generates two missing, bank-grade CSV files using a fixed random seed (42)
  so the data is 100% reproducible every time:
    1. data/added_synthetic_sources/product_catalogue_and_suitability_matrix.csv
       -> Defines ING NL's commercial products, MiFID II allowed risk profiles,
          minimum wealth, BV legal-entity rules, fee bps, and approved disclaimers.
    2. data/added_synthetic_sources/portfolio_performance_quarterly.csv
       -> Adds quarterly portfolio return vs. benchmark (2025-Q4 to 2026-Q3)
          for every investment account so advisors have factual talking points
          for the 69 "unhappy about performance" notes.

DOES IT USE AI?
  NO — 100% deterministic Python script (`random.Random(42)`).

SECTIONS IN THIS FILE:
  - SECTION 1: ING NL Product & MiFID II Suitability Catalogue Table
  - SECTION 2: Product Catalogue CSV Writer (Added Source #1)
  - SECTION 3: Quarterly Portfolio Performance vs. Benchmark Generator (Added Source #2)
===============================================================================
"""

from __future__ import annotations

import csv
import random
import re
from pathlib import Path

ADDED_DIR = Path(__file__).resolve().parent
ORIGINAL_DIR = ADDED_DIR.parent / "original_ing_pack"

# =============================================================================
# SECTION 1: ING NL PRODUCT & MIFID II SUITABILITY CATALOGUE TABLE
# Defines all 10 commercial ING NL products, allowed risk profiles, fees & disclaimers.
# =============================================================================

PRODUCT_CATALOGUE_ROWS = [
    {
        "product_code": "SELF_INVEST",
        "commercial_name": "Self Invest",
        "legacy_csv_product": "Self-directed investing",
        "channel_type": "Digital",
        "eligible_segments": "Private Individuals|Business Banking|Private Banking",
        "allowed_risk_profiles": "Defensive|Moderately defensive|Neutral|Moderately offensive|Offensive",
        "min_investable_eur": 0,
        "requires_entity_risk_profile": "N",
        "annual_service_fee_bps": 24,
        "avg_fund_ter_bps": 18,
        "kid_reference": "ING-NL-KID-SELF-2026",
        "approved_disclaimer": "Execution-only service. Investing involves risk; you may lose part of your deposit. Review the Key Information Document (KID) before investing.",
    },
    {
        "product_code": "EASY_INVEST_DEF",
        "commercial_name": "Easy Invest (Defensive / Moderately Defensive)",
        "legacy_csv_product": "Managed investing",
        "channel_type": "Digital",
        "eligible_segments": "Private Individuals|Business Banking|Private Banking",
        "allowed_risk_profiles": "Defensive|Moderately defensive|Neutral|Moderately offensive|Offensive",
        "min_investable_eur": 0,
        "requires_entity_risk_profile": "N",
        "annual_service_fee_bps": 60,
        "avg_fund_ter_bps": 22,
        "kid_reference": "ING-NL-KID-EASY-DEF-2026",
        "approved_disclaimer": "Managed digital fund mandate (execution-only selection). Past performance does not guarantee future results; investing carries risk.",
    },
    {
        "product_code": "EASY_INVEST_NEU",
        "commercial_name": "Easy Invest (Neutral)",
        "legacy_csv_product": "Managed investing",
        "channel_type": "Digital",
        "eligible_segments": "Private Individuals|Business Banking|Private Banking",
        "allowed_risk_profiles": "Neutral|Moderately offensive|Offensive",
        "min_investable_eur": 0,
        "requires_entity_risk_profile": "N",
        "annual_service_fee_bps": 60,
        "avg_fund_ter_bps": 25,
        "kid_reference": "ING-NL-KID-EASY-NEU-2026",
        "approved_disclaimer": "Managed digital fund mandate. Suitable for Neutral risk profile or higher. Investing involves risk of capital loss.",
    },
    {
        "product_code": "EASY_INVEST_OFF",
        "commercial_name": "Easy Invest (Moderately Offensive / Offensive)",
        "legacy_csv_product": "Managed investing",
        "channel_type": "Digital",
        "eligible_segments": "Private Individuals|Business Banking|Private Banking",
        "allowed_risk_profiles": "Moderately offensive|Offensive",
        "min_investable_eur": 0,
        "requires_entity_risk_profile": "N",
        "annual_service_fee_bps": 60,
        "avg_fund_ter_bps": 28,
        "kid_reference": "ING-NL-KID-EASY-OFF-2026",
        "approved_disclaimer": "Higher equity allocation mandate. Suitable only for Moderately offensive or Offensive risk profiles. Capital is at risk.",
    },
    {
        "product_code": "PENSION_INVEST",
        "commercial_name": "Pension Investing",
        "legacy_csv_product": "Pension investing",
        "channel_type": "Digital",
        "eligible_segments": "Private Individuals|Business Banking|Private Banking",
        "allowed_risk_profiles": "Defensive|Moderately defensive|Neutral|Moderately offensive|Offensive",
        "min_investable_eur": 0,
        "requires_entity_risk_profile": "N",
        "annual_service_fee_bps": 40,
        "avg_fund_ter_bps": 20,
        "kid_reference": "ING-NL-KID-PENSION-2026",
        "approved_disclaimer": "Tax-advantaged Dutch annuity investing (lijfrente) subject to statutory jaarruimte limits. Consult a tax advisor for personal tax deductibility.",
    },
    {
        "product_code": "PORTFOLIO_MGMT_DEF",
        "commercial_name": "Portfolio Management (Defensive to Neutral)",
        "legacy_csv_product": "Managed investing",
        "channel_type": "Advisory",
        "eligible_segments": "Private Individuals|Business Banking|Private Banking",
        "allowed_risk_profiles": "Defensive|Moderately defensive|Neutral|Moderately offensive|Offensive",
        "min_investable_eur": 100000,
        "requires_entity_risk_profile": "N",
        "annual_service_fee_bps": 85,
        "avg_fund_ter_bps": 20,
        "kid_reference": "ING-NL-ADV-PM-DEF-2026",
        "approved_disclaimer": "Discretionary advisory portfolio management for Affluent & Private Banking clients (EUR 100k+ investable assets). Subject to valid MiFID II suitability assessment.",
    },
    {
        "product_code": "PORTFOLIO_MGMT_OFF",
        "commercial_name": "Portfolio Management (Offensive Model Portfolio)",
        "legacy_csv_product": "Managed investing",
        "channel_type": "Advisory",
        "eligible_segments": "Private Individuals|Business Banking|Private Banking",
        "allowed_risk_profiles": "Moderately offensive|Offensive",
        "min_investable_eur": 100000,
        "requires_entity_risk_profile": "N",
        "annual_service_fee_bps": 85,
        "avg_fund_ter_bps": 24,
        "kid_reference": "ING-NL-ADV-PM-OFF-2026",
        "approved_disclaimer": "High-equity advisory mandate. Strictly restricted to validated Moderately offensive or Offensive risk profiles. Capital is at risk.",
    },
    {
        "product_code": "BV_PORTFOLIO_MGMT",
        "commercial_name": "Business Portfolio Management (BV Surplus Cash)",
        "legacy_csv_product": "Managed investing",
        "channel_type": "Advisory",
        "eligible_segments": "Business Banking",
        "allowed_risk_profiles": "Defensive|Moderately defensive|Neutral|Moderately offensive",
        "min_investable_eur": 50000,
        "requires_entity_risk_profile": "Y",
        "annual_service_fee_bps": 75,
        "avg_fund_ter_bps": 20,
        "kid_reference": "ING-NL-ADV-BV-2026",
        "approved_disclaimer": "Corporate investment mandate for Dutch legal entities (BV). Requires completed entity suitability assessment and valid LEI prior to investment.",
    },
    {
        "product_code": "PRIVATE_MARKETS",
        "commercial_name": "Private Markets Mandate",
        "legacy_csv_product": "Managed investing",
        "channel_type": "Advisory",
        "eligible_segments": "Private Banking",
        "allowed_risk_profiles": "Moderately offensive|Offensive",
        "min_investable_eur": 250000,
        "requires_entity_risk_profile": "N",
        "annual_service_fee_bps": 110,
        "avg_fund_ter_bps": 45,
        "kid_reference": "ING-NL-PB-PMKTS-2026",
        "approved_disclaimer": "Illiquid alternative mandate restricted to Private Banking clients with long-term horizon and Offensive/Moderately offensive suitability.",
    },
    {
        "product_code": "CUSTOM_STRUCTURED",
        "commercial_name": "Custom Structured Products",
        "legacy_csv_product": "Managed investing",
        "channel_type": "Advisory",
        "eligible_segments": "Private Banking",
        "allowed_risk_profiles": "Neutral|Moderately offensive|Offensive",
        "min_investable_eur": 250000,
        "requires_entity_risk_profile": "N",
        "annual_service_fee_bps": 95,
        "avg_fund_ter_bps": 30,
        "kid_reference": "ING-NL-PB-STRUCT-2026",
        "approved_disclaimer": "Bespoke structured notes for Private Banking clients. Involves issuer credit risk and liquidity constraints; full appropriateness review required.",
    },
]


# =============================================================================
# SECTION 2: PRODUCT CATALOGUE CSV WRITER (ADDED SOURCE #1)
# Normalizes customer IDs and writes product_catalogue_and_suitability_matrix.csv.
# =============================================================================


def _normalize_customer_ref(ref: str) -> str:
    m = re.search(r"(\d+)", ref)
    return f"CUS-{int(m.group(1)):05d}" if m else ref


def generate_product_catalogue() -> Path:
    out_path = ADDED_DIR / "product_catalogue_and_suitability_matrix.csv"
    fieldnames = list(PRODUCT_CATALOGUE_ROWS[0].keys())
    with out_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(PRODUCT_CATALOGUE_ROWS)
    return out_path


# =============================================================================
# SECTION 3: QUARTERLY PORTFOLIO PERFORMANCE GENERATOR (ADDED SOURCE #2)
# Generates deterministic 2025-Q4..2026-Q3 returns vs. benchmark for all 1,553 accounts.
# =============================================================================


def generate_portfolio_performance() -> Path:
    rng = random.Random(42)

    # Load customers risk profiles
    cust_rp: dict[str, str] = {}
    with (ORIGINAL_DIR / "customers.csv").open("r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            cust_rp[row["customer_id"]] = row["risk_profile"]

    # Identify customers with "unhappy about performance" advisor notes
    unhappy_customers: set[str] = set()
    with (ORIGINAL_DIR / "advisor_appointments.csv").open("r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            if "unhappy about performance" in (row.get("advisor_note") or "").lower():
                unhappy_customers.add(row["customer_id"])

    # Quarterly benchmark returns (%) by risk profile bucket
    benchmarks = {
        "Defensive": ("ING NL Defensive 20/80 Index", {"2025-Q4": 1.1, "2026-Q1": 0.9, "2026-Q2": 0.4, "2026-Q3": 0.8}),
        "Moderately defensive": ("ING NL Mod-Def 35/65 Index", {"2025-Q4": 1.5, "2026-Q1": 1.2, "2026-Q2": 0.1, "2026-Q3": 1.1}),
        "Neutral": ("ING NL Balanced 50/50 Index", {"2025-Q4": 2.0, "2026-Q1": 1.6, "2026-Q2": -0.3, "2026-Q3": 1.4}),
        "Moderately offensive": ("ING NL Growth 70/30 Index", {"2025-Q4": 2.6, "2026-Q1": 2.1, "2026-Q2": -0.8, "2026-Q3": 1.8}),
        "Offensive": ("MSCI World / Euro Agg 90/10", {"2025-Q4": 3.2, "2026-Q1": 2.5, "2026-Q2": -1.4, "2026-Q3": 2.2}),
    }
    vol_base = {
        "Defensive": 4.2,
        "Moderately defensive": 6.5,
        "Neutral": 9.1,
        "Moderately offensive": 12.4,
        "Offensive": 15.8,
    }

    rows_out: list[dict[str, object]] = []
    quarters = ("2025-Q4", "2026-Q1", "2026-Q2", "2026-Q3")

    with (ORIGINAL_DIR / "holdings_snapshot.csv").open("r", encoding="utf-8-sig", newline="") as f:
        for h in csv.DictReader(f):
            acc_id = h["account_id"]
            cid = _normalize_customer_ref(h["customer_ref"])
            rp = cust_rp.get(cid, "Neutral")
            if rp not in benchmarks:
                rp = "Neutral"
            bm_name, bm_returns = benchmarks[rp]
            is_unhappy = cid in unhappy_customers
            is_self = h["product"] == "Self-directed investing"

            for q in quarters:
                bm_ret = bm_returns[q]
                # Self-directed accounts have higher dispersion vs benchmark than managed/pension
                sigma = 1.6 if is_self else 0.55
                alpha = rng.gauss(-0.08 if not is_self else -0.15, sigma)

                # Ground unhappy-performance notes in realistic Q2/Q3 drawdowns
                if is_unhappy and q in ("2026-Q2", "2026-Q3"):
                    alpha = -abs(rng.uniform(1.8, 4.6))

                port_ret = round(bm_ret + alpha, 2)
                excess = round(port_ret - bm_ret, 2)
                vol = round(max(2.0, vol_base[rp] + rng.gauss(0, 1.1) + (2.0 if is_self else 0.0)), 2)
                max_dd = round(-abs(min(0.0, port_ret) - rng.uniform(1.2, 4.5)), 2)

                rows_out.append(
                    {
                        "account_id": acc_id,
                        "quarter": q,
                        "portfolio_return_pct": port_ret,
                        "benchmark_name": bm_name,
                        "benchmark_return_pct": bm_ret,
                        "excess_return_pct": excess,
                        "volatility_pct": vol,
                        "max_drawdown_pct": max_dd,
                    }
                )

    out_path = ADDED_DIR / "portfolio_performance_quarterly.csv"
    fieldnames = list(rows_out[0].keys())
    with out_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows_out)
    return out_path


if __name__ == "__main__":
    p1 = generate_product_catalogue()
    p2 = generate_portfolio_performance()
    print(f"Generated {p1}")
    print(f"Generated {p2}")
