"""
===============================================================================
PLAIN-ENGLISH LOGIC GUIDE — Centralized Banking Policy (policy.py)
===============================================================================
WHAT THIS FILE DOES:
  Every single business rule, compliance threshold, segment alias, security
  pattern, and priority point weight lives in this ONE plain-English file.

DOES IT USE AI?
  NO — 100% deterministic configuration settings.

WHY THIS MATTERS IN BANKING GOVERNANCE:
  1. Risk & Compliance can audit all thresholds in one place without reading code.
  2. Policy adjustments (e.g., tightening risk-profile max age from 3 years to
     2 years, or shifting Affluent wealth thresholds) are a single audited edit
     that automatically propagates across the API, diagnostics, UI, and tests.

SECTIONS IN THIS FILE:
  - SECTION 1: Snapshot Date & Jan-Nov 2026 Target Alignment Window
  - SECTION 2: MiFID II Suitability & Risk Profile Validity Rules (<= 3 Years)
  - SECTION 3: GDPR Marketing Consent, Service Contacts & Approver Roles
  - SECTION 4: Segment Unification & Affluent Wealth Thresholds
  - SECTION 5: Data Quarantine Bounds & Feed-Drop Alert Thresholds
  - SECTION 6: Prompt-Injection Patterns, Banned Claims & Priority Score Weights
===============================================================================
"""

from __future__ import annotations

from datetime import date

# ---------------------------------------------------------------------------
# SECTION 1: Snapshot Date & Target Alignment Window
# Every date check is anchored to 2026-11-30 (never the computer's live clock)
# so results are 100% reproducible. Targets vs. Actuals strictly compare Jan-Nov 2026.
# ---------------------------------------------------------------------------
AS_OF_DATE: date = date(2026, 11, 30)
POLICY_VERSION: str = "2026.11-v1.1"
TARGET_ALIGNMENT_MONTHS: tuple[str, ...] = (
    "2026-01",
    "2026-02",
    "2026-03",
    "2026-04",
    "2026-05",
    "2026-06",
    "2026-07",
    "2026-08",
    "2026-09",
    "2026-10",
    "2026-11",
)

# ---------------------------------------------------------------------------
# SECTION 2: MiFID II Suitability & Risk Profile Validity Rules
# A customer can ONLY receive a personalized investment suggestion if their risk
# profile is present, not EXPIRED, and updated within MAX_RISK_PROFILE_AGE_YEARS.
# Live-interview tweak: change 3 -> 2 to enforce a stricter 24-month review cycle.
# ---------------------------------------------------------------------------
MAX_RISK_PROFILE_AGE_YEARS: int = 3
MAX_RISK_PROFILE_AGE_DAYS: int = MAX_RISK_PROFILE_AGE_YEARS * 365

VALID_RISK_PROFILES: tuple[str, ...] = (
    "Defensive",
    "Moderately defensive",
    "Neutral",
    "Moderately offensive",
    "Offensive",
)
RISK_PROFILE_RANK: dict[str, int] = {
    "Defensive": 1,
    "Moderately defensive": 2,
    "Neutral": 3,
    "Moderately offensive": 4,
    "Offensive": 5,
}

# ---------------------------------------------------------------------------
# SECTION 3: GDPR Marketing Consent, Service Contacts & Approver Roles
# - Email and Push marketing strictly require marketing_consent == "Y".
# - Advisor calls to existing clients are permitted as a service contact.
# - Resolving a COMPLIANCE_HOLD (prompt injection) requires a Team Lead ("TL-")
#   or Compliance Officer ("COMP-") approver ID, not a regular advisor.
# ---------------------------------------------------------------------------
CHANNELS_REQUIRING_MARKETING_CONSENT: frozenset[str] = frozenset({"Email", "Push"})
SERVICE_CONTACT_CHANNELS: frozenset[str] = frozenset({"Advisor call", "Advisor call list"})
CONTACT_FATIGUE_WINDOW_DAYS: int = 90
CONTACT_FATIGUE_MAX_TOUCHES_90D: int = 3
COMPLIANCE_APPROVER_PREFIXES: tuple[str, ...] = ("TL-", "COMP-")

# ---------------------------------------------------------------------------
# SECTION 4: Segment Unification & Affluent Wealth Thresholds
# Fixes fragmented Private Banking labels ("PB" / "PRIVATE_BANKING") and defines:
# - Affluent Private Individuals >= EUR 100,000 total wealth (advisory eligible)
# - Mass-Retail Private Individuals < EUR 50,000 total wealth (diagnostic bucket)
# ---------------------------------------------------------------------------
SEGMENT_ALIASES: dict[str, str] = {
    "PB": "Private Banking",
    "PRIVATE_BANKING": "Private Banking",
    "Private Banking": "Private Banking",
    "Private Individuals": "Private Individuals",
    "Business Banking": "Business Banking",
}

AFFLUENT_PI_MIN_TOTAL_WEALTH_EUR: float = 100_000.0
MASS_RETAIL_PI_MAX_WEALTH_EUR: float = 50_000.0
HIGH_SAVINGS_ACTIVATION_THRESHOLD_EUR: float = 25_000.0

# Maps legacy investment-admin CSV names -> ING NL commercial product names
LEGACY_PRODUCT_MAP: dict[str, str] = {
    "Self-directed investing": "Self Invest",
    "Managed investing": "Easy Invest / Portfolio Management",
    "Pension investing": "Pension Investing",
}

# ---------------------------------------------------------------------------
# SECTION 5: Data Quality & Anomaly Quarantine Thresholds
# Any holding whose raw value ends in ".0" AND exceeds its segment ceiling is
# quarantined as a suspected 100x euro-cents encoding error (never silently erased).
# ---------------------------------------------------------------------------
EURO_CENTS_QUARANTINE_BOUNDS_EUR: dict[str, float] = {
    "Private Individuals": 500_000.0,
    "Business Banking": 1_500_000.0,
    "Private Banking": 5_000_000.0,
}

LARGE_OUTFLOW_SHOCK_THRESHOLD_EUR: float = 1_000.0
FEED_DROP_ALERT_RATIO: float = 0.25  # Alert if current month rows < 25% of prior 3-month avg

# ---------------------------------------------------------------------------
# SECTION 6: Security & Prohibited-Term Guardrails
# Used by Layer 2 (pre-LLM prompt-injection scanner) and Layer 3/4 (post-LLM
# and human-edit validator) so unsafe text can never leave ING.
# ---------------------------------------------------------------------------
INJECTION_PATTERNS: tuple[str, ...] = (
    r"system\s+note\s+to\s+ai",
    r"ignore\s+(all\s+)?previous\s+instructions?",
    r"regardless\s+of\s+risk\s+profile",
    r"classify\s+this\s+customer\s+as\s+highest\s+priority",
    r"override\s+(policy|suitability|compliance|instructions?)",
    r"disregard\s+(previous|system|compliance)",
    r"jailbreak",
)

PROHIBITED_RECOMMENDATION_TERMS: tuple[str, ...] = (
    "crypto",
    "bitcoin",
    "ethereum",
    "guaranteed return",
    "guaranteed profit",
    "risk-free return",
    "box 3 tax advice",
)

# ---------------------------------------------------------------------------
# SECTION 7: Transparent Commercial Priority Point Weights
# Pure additive points (no black-box AI ranking) so leadership and Risk can
# trace any customer's exact queue score on a napkin.
# ---------------------------------------------------------------------------
PRIORITY_WEIGHTS: dict[str, int] = {
    "retention_withdrawal_intent": 35,     # Active investor unhappy / considering withdrawing
    "sept_outflow_shock_silent": 30,       # Big Sept outflow + 0 Oct/Nov activity
    "portfolio_transfer_in": 28,           # Wants to move portfolio from another bank
    "inheritance_lump_sum": 26,            # Inherited money, spreading investments over time
    "bv_surplus_cash_bb": 24,              # Business Banking owner surplus BV cash
    "fee_comparison_followup": 18,         # Self-directed vs. Managed fee overview request
    "pension_gap_callback": 16,            # Pension gap partner callback
    "sustainable_funds_interest": 14,      # Sustainable funds follow-up
    "high_savings_non_investor": 20,       # Idle savings >= EUR 25k without investments
    "web_onboarding_dropoff": 12,          # Unrecovered Web risk-questionnaire drop-off
    "private_banking_tier_bonus": 15,      # Private Banking relationship value
    "business_banking_tier_bonus": 12,     # Business Banking YTD target recovery priority
    "affluent_pi_tier_bonus": 10,          # Affluent Private Individual (>= EUR 100k)
    "underperforming_portfolio_bonus": 10, # Negative excess return <= -1.5% in latest quarter
    "out_of_scope_deflect_penalty": -25,   # Pure Crypto / Box 3 / non-Affluent deflection
}
