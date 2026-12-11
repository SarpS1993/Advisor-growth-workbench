"""
===============================================================================
PLAIN-ENGLISH LOGIC GUIDE — Shared Data Shapes (models.py)
===============================================================================
WHAT THIS FILE DOES:
  Think of this file as the strict "form templates" used across the entire app.
  Every customer profile, compliance verdict, AI brief, and audit log entry MUST
  match these exact fields and types (powered by Pydantic).

DOES IT USE AI?
  NO — 100% deterministic data validation.

WHY THIS MATTERS IN BANKING GOVERNANCE:
  Strict typed contracts prevent silent schema bugs between systems (e.g., text
  accidentally passed where a euro balance is expected, or a missing approval
  status slipping through).

SECTIONS IN THIS FILE:
  - SECTION 1: Layer 1 Customer, Holdings, Flows & CRM Data Shapes
  - SECTION 2: Layer 2 Deterministic Compliance Verdict Shape
  - SECTION 3: Layer 3 & Layer 4 Brief, Queue, Human Approval & Audit Shapes
===============================================================================
"""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


# =============================================================================
# SECTION 1: LAYER 1 CUSTOMER, HOLDINGS, FLOWS & CRM DATA SHAPES
# Defines the cleaned building blocks combined into one Customer 360 record.
# =============================================================================


class ProductSpec(BaseModel):
    """One row from our added MiFID II Product & Suitability Matrix CSV."""

    product_code: str
    commercial_name: str
    legacy_csv_product: str
    channel_type: Literal["Digital", "Advisory"]
    eligible_segments: list[str]
    allowed_risk_profiles: list[str]
    min_investable_eur: float
    requires_entity_risk_profile: bool
    annual_service_fee_bps: int
    avg_fund_ter_bps: int
    kid_reference: str
    approved_disclaimer: str


class HoldingRecord(BaseModel):
    """One investment account from holdings_snapshot.csv (preserves Raw + Adjusted)."""

    account_id: str
    customer_id: str
    raw_customer_ref: str
    legacy_product: str
    commercial_product: str
    as_of_date: str
    raw_market_value_eur: float
    quarantined_cents_outlier: bool = False
    adjusted_market_value_eur: float
    reconciled_by_human: bool = False
    reconciled_by: str | None = None
    reconciled_note: str | None = None
    currency: str = "EUR"


class QuarterlyPerformance(BaseModel):
    """Latest quarterly return vs. benchmark from portfolio_performance_quarterly.csv."""

    account_id: str
    quarter: str
    portfolio_return_pct: float
    benchmark_name: str
    benchmark_return_pct: float
    excess_return_pct: float
    volatility_pct: float
    max_drawdown_pct: float


class AppointmentRecord(BaseModel):
    """One advisor appointment with both raw CRM text and firewall-sanitized text."""

    appointment_id: str
    customer_id: str
    advisor_id: str
    date: str
    outcome: str
    raw_note: str
    sanitized_note: str
    outcome_note_mismatch: bool = False
    injection_detected: bool = False
    injection_patterns_matched: list[str] = Field(default_factory=list)


class FlowSummary(BaseModel):
    """YTD cash inflows/outflows (Jan-Nov 2026) and September outflow-shock flags."""

    ytd_gross_inflow_eur: float = 0.0
    ytd_outflow_eur: float = 0.0
    ytd_net_flow_eur: float = 0.0
    sept_2026_outflow_eur: float = 0.0
    had_sept_outflow_shock: bool = False
    silent_after_sept_shock: bool = False
    active_months_count: int = 0
    last_active_month: str | None = None


class DigitalFunnelSummary(BaseModel):
    """Cleaned digital onboarding progression across iOS, Android, and Web."""

    app_user_id: str | None = None
    furthest_stage: str | None = None
    platforms_used: list[str] = Field(default_factory=list)
    dropped_at_web_risk_questionnaire: bool = False
    dropped_web_unrecovered: bool = False  # Dropped on Web AND never finished on Mobile / not yet investor
    had_first_deposit_event: bool = False
    first_deposit_missing_in_holdings: bool = False
    web_dropoff_date: str | None = None
    last_onboarding_event_date: str | None = None
    onboarding_dropoff_status: Literal[
        "NONE",
        "WEB_UNRECOVERED",
        "WEB_DROPOFF_STALLED_POST_MOBILE",
        "WEB_DROPOFF_DEPOSIT_SYNC_GAP",
        "MOBILE_STALLED",
        "WEB_DROPOFF_CONVERTED",
    ] = "NONE"


class CampaignContactRecord(BaseModel):
    """One historical marketing campaign touch with channel, GDPR breach, and targeting audit."""

    campaign_id: str
    campaign_name: str
    channel: str
    intended_audience: str
    contact_date: str
    response: str
    is_consent_breach: bool = False
    is_off_target: bool = False


class CampaignTouchSummary(BaseModel):
    """Historical marketing touches, 90-day contact frequency, and compliance flags."""

    total_contacts: int = 0
    contacts_last_90d: int = 0
    last_contact_date: str | None = None
    last_campaign_id: str | None = None
    last_response: str | None = None
    had_historical_consent_breach: bool = False
    had_historical_off_target_touch: bool = False
    touches: list[CampaignContactRecord] = Field(default_factory=list)


class Customer360(BaseModel):
    """Unified, cleaned view of one ING customer across all 9+2 data sources."""

    customer_id: str
    raw_segment: str
    segment: str
    is_affluent_eligible: bool
    age_band: str
    region: str
    customer_since: str
    raw_risk_profile: str
    risk_profile_date: str | None
    risk_profile_status: Literal["VALID", "MISSING", "EXPIRED", "STALE"]
    risk_profile_age_days: int | None
    marketing_consent: Literal["Y", "N"]
    primary_channel: str
    savings_balance_eur: float
    is_investor: bool
    holdings: list[HoldingRecord] = Field(default_factory=list)
    raw_aum_eur: float = 0.0
    adjusted_aum_eur: float = 0.0
    has_quarantined_holding: bool = False
    total_wealth_eur: float = 0.0
    flows: FlowSummary = Field(default_factory=FlowSummary)
    latest_performance: list[QuarterlyPerformance] = Field(default_factory=list)
    digital: DigitalFunnelSummary = Field(default_factory=DigitalFunnelSummary)
    campaigns: CampaignTouchSummary = Field(default_factory=CampaignTouchSummary)
    appointments: list[AppointmentRecord] = Field(default_factory=list)
    assigned_advisor_id: str | None = None
    non_investor_unhappy_flag: bool = False


# =============================================================================
# SECTION 2: LAYER 2 DETERMINISTIC COMPLIANCE VERDICT SHAPE
# Exact machine-readable output of our banking rules (MiFID II, GDPR, BV, Security).
# =============================================================================


class PolicyVerdict(BaseModel):
    """Deterministic Layer 2 compliance decision (zero AI involvement)."""

    policy_version: str
    customer_id: str
    suitability_status: Literal["VALID", "BLOCKED_MISSING_RP", "BLOCKED_EXPIRED_RP", "BLOCKED_STALE_RP"]
    can_make_personalized_product_suggestion: bool
    bv_entity_profile_required: bool
    allowed_channels: list[str]
    blocked_channels: list[str]
    channel_rationale: str
    eligible_products: list[ProductSpec] = Field(default_factory=list)
    prohibited_product_codes: list[str] = Field(default_factory=list)
    service_tier: Literal["ADVISORY_PRIORITY", "DIGITAL_DEFLECT", "COMPLIANCE_HOLD"]
    deflection_reason: Literal["CRYPTO_NOT_OFFERED", "BOX3_TAX_REFERRAL", "NON_AFFLUENT_DIGITAL_HANDOFF"] | None = None
    prompt_injection_quarantined: bool = False
    quarantine_details: list[str] = Field(default_factory=list)
    data_warnings: list[str] = Field(default_factory=list)
    compliance_reasons: list[str] = Field(default_factory=list)


# =============================================================================
# SECTION 3: LAYER 3 & LAYER 4 BRIEF, QUEUE, HUMAN APPROVAL & AUDIT SHAPES
# Structures for the prioritized queue, AI brief, advisor sign-off, and SHA-256 log.
# =============================================================================


class QueueItem(BaseModel):
    """One scannable row in the Advisor Priority Queue."""

    customer_id: str
    raw_segment: str = ""
    segment: str
    is_affluent_eligible: bool = False
    service_tier: str
    priority_score: int
    priority_band: Literal["HIGH", "MEDIUM", "LOW", "DEFLECT"]
    primary_theme: str
    signals: list[str]
    assigned_advisor_id: str | None
    savings_balance_eur: float
    adjusted_aum_eur: float
    raw_aum_eur: float
    has_quarantined_holding: bool
    suitability_status: str
    marketing_consent: str
    prompt_injection_quarantined: bool
    dropped_at_web_risk_questionnaire: bool = False
    onboarding_dropoff_status: str = "NONE"
    approval_status: Literal["PENDING", "APPROVED", "EDITED_AND_APPROVED", "REJECTED"] = "PENDING"


class AdvisorBrief(BaseModel):
    """Layer 3 synthesized pre-call brief & draft message (strictly post-validated)."""

    customer_id: str
    generated_at_utc: str
    generation_mode: Literal["DETERMINISTIC_GROUNDED", "LIVE_LLM_VALIDATED", "SAFE_FALLBACK"]
    llm_provider: str = "deterministic-local"
    prompt_version: str
    executive_summary: str
    commercial_opportunity: str
    performance_context: str
    talking_points: list[str]
    recommended_action: str
    recommended_channel: str
    recommended_product_codes: list[str] = Field(default_factory=list)
    draft_message_subject: str
    draft_message_body: str
    mandatory_disclaimer: str
    sources_cited: list[str]
    post_llm_validation_passed: bool = True
    validation_notes: list[str] = Field(default_factory=list)
    requires_human_approval: bool = True


class ApprovalRequest(BaseModel):
    """Human approver's decision submitted from the Workbench UI or REST API."""

    customer_id: str
    approver_id: str
    decision: Literal["APPROVED", "EDITED_AND_APPROVED", "REJECTED"]
    edited_subject: str | None = None
    edited_body: str | None = None
    reviewer_notes: str = ""


class AuditEvent(BaseModel):
    """One immutable compliance audit log entry persisted to JSONL with SHA-256 hash."""

    event_id: str
    timestamp_utc: str
    customer_id: str
    policy_version: str
    prompt_version: str
    approver_id: str
    decision: Literal[
        "APPROVED",
        "EDITED_AND_APPROVED",
        "REJECTED",
        "SECURITY_QUARANTINE",
        "DISPATCH_BLOCKED",
        "DISPATCH_PERMITTED",
        "BALANCE_RECONCILED",
    ]
    suitability_status: str
    allowed_channels: list[str]
    prompt_injection_quarantined: bool
    reviewer_notes: str = ""
    edit_diff_summary: str = ""
    approved_subject: str = ""
    approved_body: str = ""
    payload_sha256: str
    as_of_date: str = date(2026, 11, 30).isoformat()
