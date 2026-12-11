# Added Synthetic Data Sources — Contents, Field Descriptions & Rationale

Alongside the **9 untouched original ING CSVs** (`data/original_ing_pack/`), I created **2 deterministic synthetic CSVs** (`seed=42`, fully reproducible via `data/added_synthetic_sources/generate_added_sources.py`) to close two critical banking gaps discovered during the forensic audit. Zero ING internal data or real customer PII was used.

---

### Source 1: `data/added_synthetic_sources/product_catalogue_and_suitability_matrix.csv` (10 Rows)
**Why it was added:** The original pack contains only generic admin labels (`Self-directed investing`, `Managed investing`, `Pension investing`) with **zero MiFID II suitability rules, minimum wealth tiers, BV legal-entity prerequisites, annual fee schedules, or AFM disclaimers**. Without an authoritative product matrix, neither deterministic compliance (`Layer 2`) nor an advisor brief (`Layer 3`) can legally match products to risk profiles (e.g., blocking Offensive mandates on Defensive client `CUS-00635`) or answer the 61 advisor notes requesting fee comparisons without hallucinating fees.

| Field Name | Type / Example | Description & How the Prototype Uses It |
|---|---|---|
| `product_code` | String (`PORTFOLIO_MGMT_OFF`) | Canonical product identifier enforced by Layer 2 eligibility & Layer 3B output validator. |
| `commercial_name` | String (`Self Invest`, `Easy Invest`) | ING NL commercial product name surfaced in advisor briefs and client drafts. |
| `legacy_csv_product` | String (`Managed investing`) | Maps legacy `holdings_snapshot.csv` / `monthly_flows.csv` labels to commercial products. |
| `channel_type` | `Digital` / `Advisory` | Governs Digital deflection vs. Affluent/PB/BB Advisory eligibility. |
| `eligible_segments` | Pipe-delimited (`Private Banking`) | Restricts segment-specific mandates (e.g., `BV_PORTFOLIO_MGMT` to Business Banking). |
| `allowed_risk_profiles` | Pipe-delimited MiFID II tiers | Hard deterministic MiFID II suitability allowlist checked in `compliance.py`. |
| `min_investable_eur` | Integer (`0`, `50000`, `100000`, `250000`) | Minimum investable wealth threshold (`savings + adjusted_aum`). |
| `requires_entity_risk_profile` | `Y` / `N` | Enforces Dutch BV corporate legal-entity suitability + LEI gate before pitching. |
| `annual_service_fee_bps` | Integer (`24`–`110`) | Grounded annual ING service fee in basis points for accurate fee comparisons. |
| `avg_fund_ter_bps` | Integer (`18`–`45`) | Grounded average underlying fund TER in basis points. |
| `kid_reference` | String (`ING-NL-KID-SELF-2026`) | Mandatory Key Information Document (KID) reference cited in drafts. |
| `approved_disclaimer` | String | Compliance-approved AFM risk disclaimer attached automatically to outreach. |

---

### Source 2: `data/added_synthetic_sources/portfolio_performance_quarterly.csv` (6,212 Rows)
**Why it was added:** The original pack includes **69 advisor notes flagging clients unhappy about investment performance** (37 active investors holding €2.09M AUM), yet contains **zero return, benchmark, or drawdown data**. Sending an advisor into a retention call without objective attribution invites vague or non-compliant assurances. This dataset generates 4 quarterly snapshots (`2025-Q4` through `2026-Q3`) across all **1,553 investment accounts** against 5 risk-matched ING NL reference benchmarks (e.g., `ING NL Balanced 50/50 Index`). In production, this CSV swaps 1-to-1 for ING Investment Administration's live performance feed.

| Field Name | Type / Example | Description & How the Prototype Uses It |
|---|---|---|
| `account_id` | String (`ACC-000001`) | Joins 1-to-1 with cleaned `holdings_snapshot.csv` accounts (1,553 × 4 quarters = 6,212 rows). |
| `quarter` | String (`2025-Q4`–`2026-Q3`) | Calendar reporting quarter; `2026-Q3` is used for latest benchmark lag scoring. |
| `portfolio_return_pct` | Float (`1.70`) | Quarterly net portfolio return (%). |
| `benchmark_name` | String (`ING NL Growth 70/30 Index`) | Risk-matched reference benchmark aligned to the customer's MiFID II profile. |
| `benchmark_return_pct` | Float (`1.40`) | Quarterly return (%) of the risk-matched benchmark. |
| `excess_return_pct` | Float (`-1.85`) | `portfolio_return_pct - benchmark_return_pct`; triggers `+10` retention priority when `≤ -1.5%` for active investors (never cited for €0 non-investors). |
| `volatility_pct` | Float (`10.87`) | Annualized quarterly portfolio volatility (%) surfaced in pre-call context. |
| `max_drawdown_pct` | Float (`-3.43`) | Maximum peak-to-trough drawdown (%) during the quarter for objective retention discussions. |
