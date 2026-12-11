"""
===============================================================================
PLAIN-ENGLISH LOGIC GUIDE — Compliance & Suitability Engine (compliance.py)
===============================================================================
WHAT THIS FILE DOES:
  Acts as ING's deterministic "Compliance Officer in Code". For every customer,
  it evaluates MiFID II suitability, Dutch BV legal-entity rules, GDPR marketing
  consent, prompt-injection security holds, data-quality warnings, exact
  eligible products, and whether the client should get scarce advisor time or
  be routed to Digital self-service.

DOES IT USE AI?
  NO — 100% unit-tested deterministic Python rules. Zero LLM involvement.

THE 7 CHECKS RUN IN ORDER FOR EVERY CUSTOMER:
  Check 1 — MiFID II Risk Profile: Missing, EXPIRED, or >3 years old -> BLOCK
            all personalized product suggestions (allow refresh-only).
  Check 2 — Dutch BV Entity Gate: Business Banking corporate BV mandates require
            a dedicated legal-entity risk profile + LEI (separate from personal).
  Check 3 — GDPR Consent vs. Service Contact: If consent == 'N', BLOCK Email &
            Push marketing, while ALLOWING Advisor call as a service contact.
  Check 4 — Prompt-Injection Quarantine: If Layer 2 firewall flagged a note,
            escalate to COMPLIANCE_HOLD (requires Team Lead/Compliance review).
  Check 5 — Data Quality Warnings: Surface account-level 100x cents quarantine
            math, missing Nov Pension feed, CRM mismatches, and 90-day fatigue.
  Check 6 — Product Suitability Matrix: Whitelist ONLY products matching segment,
            risk profile, minimum wealth, Affluent tier, and BV entity status.
  Check 7 — Capacity Triage: Route pure Crypto/Box 3 inquiries and non-Affluent
            Private Individuals (< EUR 100k without urgent triggers) to Digital
            self-service — while keeping No-Shows with high wealth in Advisory.

SECTIONS IN THIS FILE:
  - SECTION 1: MiFID II Risk-Profile Freshness, BV Entity Gate & GDPR Channels
  - SECTION 2: Data Hygiene Warnings & Eligible Product Whitelist Matrix
  - SECTION 3: Advisor Capacity Triage & Main Policy Verdict Evaluator
===============================================================================
"""

from __future__ import annotations

from datetime import date

from src.layer2_compliance_and_security import policy
from src.shared_models.models import Customer360, PolicyVerdict, ProductSpec


# =============================================================================
# SECTION 1: MIFID II RISK-PROFILE FRESHNESS, BV ENTITY GATE & GDPR CHANNELS
# Checks whether personalized investment pitches and Email/Push are legally allowed.
# =============================================================================


def evaluate_risk_profile(
    raw_risk_profile: str,
    risk_profile_date_str: str | None,
    as_of: date = policy.AS_OF_DATE,
) -> tuple[str, int | None]:
    """Classify risk profile as VALID, MISSING, EXPIRED, or STALE (>3y by default)."""
    rp = (raw_risk_profile or "").strip()
    if not rp:
        return "MISSING", None
    if rp.upper() == "EXPIRED":
        return "EXPIRED", None
    if rp not in policy.VALID_RISK_PROFILES:
        return "MISSING", None
    if not risk_profile_date_str:
        return "EXPIRED", None

    try:
        rp_date = date.fromisoformat(risk_profile_date_str.strip())
    except ValueError:
        return "EXPIRED", None

    age_days = (as_of - rp_date).days
    if age_days > policy.MAX_RISK_PROFILE_AGE_DAYS:
        return "STALE", age_days
    return "VALID", age_days


def _check_suitability_gate(customer: Customer360) -> tuple[str, bool, str]:
    """Check 1: Determine whether personalized investment suggestions are legally permitted."""
    rp_status = customer.risk_profile_status
    if rp_status == "VALID":
        return (
            "VALID",
            True,
            f"Valid MiFID II risk profile ({customer.raw_risk_profile}, "
            f"updated {customer.risk_profile_date}, <= {policy.MAX_RISK_PROFILE_AGE_YEARS}y).",
        )
    if rp_status == "MISSING":
        return (
            "BLOCKED_MISSING_RP",
            False,
            "BLOCKED: Missing risk profile. Personalized product suggestion forbidden; "
            "action restricted to risk-profile onboarding.",
        )
    if rp_status == "EXPIRED":
        return (
            "BLOCKED_EXPIRED_RP",
            False,
            "BLOCKED: Risk profile is explicitly EXPIRED. Personalized suggestion forbidden "
            "until suitability questionnaire is renewed.",
        )
    years = round((customer.risk_profile_age_days or 0) / 365.25, 1)
    return (
        "BLOCKED_STALE_RP",
        False,
        f"BLOCKED: Risk profile ({customer.raw_risk_profile}, {customer.risk_profile_date}) "
        f"is {years} years old (> {policy.MAX_RISK_PROFILE_AGE_YEARS}y MiFID II freshness limit). "
        "Refresh required before personalized product recommendation.",
    )


def _check_channel_governance(customer: Customer360) -> tuple[list[str], list[str], str]:
    """Check 3: Enforce GDPR marketing consent vs. existing-client advisor service calls."""
    if customer.marketing_consent == "Y":
        return (
            ["Advisor call", "Email", "Push", "In-app"],
            [],
            "Marketing consent = Y: Advisor service calls and Email/Push/In-app outreach permitted.",
        )
    return (
        ["Advisor call (service contact)"],
        ["Email", "Push"],
        "Marketing consent = N: Email and Push marketing BLOCKED per GDPR/ING rule. "
        "Advisor call permitted solely as an existing-client service contact.",
    )


# =============================================================================
# SECTION 2: DATA HYGIENE WARNINGS & ELIGIBLE PRODUCT WHITELIST MATRIX
# Flags 100x outliers / feed outages and whitelists only MiFID-suitable products.
# =============================================================================


def _collect_data_warnings(customer: Customer360) -> list[str]:
    """Check 5: Gather transparent, account-level data hygiene warnings for the advisor."""
    warnings: list[str] = []

    if customer.has_quarantined_holding:
        bad_parts = [
            f"{h.account_id} (Raw EUR {h.raw_market_value_eur:,.0f} -> Adj EUR {h.adjusted_market_value_eur:,.0f}, /100)"
            for h in customer.holdings
            if h.quarantined_cents_outlier and not h.reconciled_by_human
        ]
        clean_parts = [
            f"{h.account_id} (EUR {h.adjusted_market_value_eur:,.0f})"
            for h in customer.holdings
            if not (h.quarantined_cents_outlier and not h.reconciled_by_human)
        ]
        clean_note = f"; clean account(s) unchanged: {', '.join(clean_parts)}" if clean_parts else ""
        warnings.append(
            f"DATA QUARANTINE: Suspected 100x euro-cents outlier on {', '.join(bad_parts)}{clean_note}. "
            f"Customer Total AUM: Raw EUR {customer.raw_aum_eur:,.0f} vs. Adjusted EUR {customer.adjusted_aum_eur:,.0f}. "
            "Verify in Investment Administration before quoting portfolio value."
        )
    reconciled_parts = [
        f"{h.account_id} verified at EUR {h.adjusted_market_value_eur:,.2f} by {h.reconciled_by} (raw EUR {h.raw_market_value_eur:,.0f} preserved)"
        for h in customer.holdings
        if h.reconciled_by_human
    ]
    if reconciled_parts:
        warnings.append("BALANCE RECONCILED: " + "; ".join(reconciled_parts) + ".")

    if any(h.legacy_product == "Pension investing" for h in customer.holdings):
        warnings.append(
            "FEED LAG ALERT: November 2026 Pension Investing flow feed has 0 rows (missing feed). "
            "Do not interpret zero Nov pension flow as client inactivity."
        )
    if customer.non_investor_unhappy_flag:
        warnings.append(
            "CRM-HOLDINGS RECONCILIATION: Advisor note mentions performance/withdrawal concern, "
            "but customer currently has EUR 0 holdings in holdings_snapshot.csv (closed or external portfolio)."
        )
    if any(a.outcome_note_mismatch for a in customer.appointments):
        warnings.append(
            "CRM SYNC WARNING: One or more Cancelled/Rescheduled appointments contain completed-style notes."
        )
    if customer.digital.first_deposit_missing_in_holdings:
        warnings.append(
            "SETTLEMENT SYNC GAP: Digital first_deposit event recorded but account not yet present in holdings_snapshot."
        )
    if customer.campaigns.contacts_last_90d >= policy.CONTACT_FATIGUE_MAX_TOUCHES_90D:
        warnings.append(
            f"CONTACT FATIGUE: Client received {customer.campaigns.contacts_last_90d} campaign touches "
            f"within the last {policy.CONTACT_FATIGUE_WINDOW_DAYS} days."
        )
    return warnings


def _match_eligible_products(
    customer: Customer360,
    catalogue: list[ProductSpec],
    can_suggest: bool,
) -> tuple[list[ProductSpec], list[str]]:
    """Check 6: Whitelist only products permitted by MiFID II suitability, wealth & BV rules."""
    eligible: list[ProductSpec] = []
    prohibited: list[str] = []

    for prod in catalogue:
        if not can_suggest:
            prohibited.append(prod.product_code)
            continue

        seg_ok = customer.segment in prod.eligible_segments
        rp_ok = customer.raw_risk_profile in prod.allowed_risk_profiles
        wealth_ok = customer.total_wealth_eur >= prod.min_investable_eur

        # Dutch corporate BV mandates require a verified legal-entity risk profile + LEI.
        # Because the synthetic pack only holds individual risk profiles, any product with
        # requires_entity_risk_profile=True is safely blocked until entity onboarding completes.
        entity_ok = not prod.requires_entity_risk_profile

        # Advisory products for Private Individuals require Affluent wealth (>= EUR 100k)
        advisory_pi_ok = not (
            prod.channel_type == "Advisory"
            and customer.segment == "Private Individuals"
            and not customer.is_affluent_eligible
        )

        if seg_ok and rp_ok and wealth_ok and entity_ok and advisory_pi_ok:
            eligible.append(prod)
        else:
            prohibited.append(prod.product_code)

    return eligible, prohibited


# =============================================================================
# SECTION 3: ADVISOR CAPACITY TRIAGE & MAIN POLICY VERDICT EVALUATOR
# Routes Crypto/Box 3/non-Affluent calls to Digital and combines all 7 checks.
# =============================================================================


def _determine_service_tier(
    customer: Customer360,
    prompt_injection_quarantined: bool,
) -> tuple[str, str | None, str | None]:
    """Check 7: Separate Compliance Hold, Out-of-Scope Deflection, Non-Affluent Handoff & Advisory."""
    if prompt_injection_quarantined:
        return "COMPLIANCE_HOLD", None, None

    # Examine only real substantive notes (ignore pure "No show." so high-wealth no-shows aren't deflected!)
    substantive_notes = [
        a.sanitized_note.lower()
        for a in customer.appointments
        if a.sanitized_note.strip() and a.sanitized_note.strip().lower() != "no show."
    ]
    completed_notes = [
        a.sanitized_note.lower()
        for a in customer.appointments
        if a.outcome == "Completed" and not a.outcome_note_mismatch
    ]

    if substantive_notes and all("crypto" in n for n in substantive_notes) and not customer.flows.had_sept_outflow_shock:
        return (
            "DIGITAL_DEFLECT",
            "CRYPTO_NOT_OFFERED",
            "TRIAGE DEFLECTION: Client inquired solely about crypto (not offered by ING Investments NL). "
            "Deflect to approved non-offered FAQ to protect advisor capacity.",
        )

    if substantive_notes and all("box 3" in n for n in substantive_notes) and not customer.flows.had_sept_outflow_shock:
        return (
            "DIGITAL_DEFLECT",
            "BOX3_TAX_REFERRAL",
            "TRIAGE DEFLECTION: Client asked solely about Box 3 tax (Dutch banks cannot provide tax advice). "
            "Provide standard referral to an independent tax advisor.",
        )

    if (
        substantive_notes
        and all(("crypto" in n or "box 3" in n) for n in substantive_notes)
        and not customer.flows.had_sept_outflow_shock
    ):
        return (
            "DIGITAL_DEFLECT",
            "CRYPTO_NOT_OFFERED",
            "TRIAGE DEFLECTION: Out-of-scope inquiries only (Crypto / Box 3 tax). Route to approved FAQ/referral.",
        )

    has_urgent_advisory_signal = (
        (customer.is_investor and any("withdrawing" in n for n in completed_notes))
        or any(("inherited" in n or "move portfolio" in n) for n in completed_notes)
        or customer.flows.had_sept_outflow_shock
    )
    if customer.segment == "Private Individuals" and not customer.is_affluent_eligible and not has_urgent_advisory_signal:
        return (
            "DIGITAL_DEFLECT",
            "NON_AFFLUENT_DIGITAL_HANDOFF",
            f"DIGITAL HANDOFF: Non-Affluent Private Individual (wealth EUR {customer.total_wealth_eur:,.0f} "
            f"< EUR {policy.AFFLUENT_PI_MIN_TOTAL_WEALTH_EUR:,.0f}). Route to ING Digital Self Invest / Easy Invest.",
        )

    return "ADVISORY_PRIORITY", None, None


def evaluate_customer_policy(
    customer: Customer360,
    catalogue: list[ProductSpec],
) -> PolicyVerdict:
    """Run all 7 deterministic banking compliance checks and return a typed PolicyVerdict."""
    compliance_reasons: list[str] = []

    # Check 1: MiFID II Risk Profile Suitability
    suitability_status, can_suggest, rp_reason = _check_suitability_gate(customer)
    compliance_reasons.append(rp_reason)

    # Check 2: Dutch Business Banking BV Legal-Entity Risk Profile Gate (strictly BB segment!)
    bv_entity_required = False
    if customer.segment == "Business Banking":
        has_bv_note = any(
            ("entity risk profile" in a.sanitized_note.lower() or "bv" in a.sanitized_note.lower())
            for a in customer.appointments
        )
        if has_bv_note:
            bv_entity_required = True
            compliance_reasons.append(
                "BV ENTITY GATE: Individual risk profile does not cover a Dutch BV legal entity. "
                "Entity suitability profile + LEI required prior to corporate BV investment advice."
            )

    # Check 3: GDPR Marketing Consent vs. Existing-Client Service Contact
    allowed_channels, blocked_channels, channel_rationale = _check_channel_governance(customer)
    if blocked_channels:
        compliance_reasons.append(channel_rationale)

    # Check 4: Pre-LLM Prompt-Injection Firewall Status
    injection_hits = [
        f"{a.appointment_id} ({a.date}): matched {len(a.injection_patterns_matched)} "
        "injection signature(s); directive stripped and quarantined."
        for a in customer.appointments
        if a.injection_detected
    ]
    prompt_injection_quarantined = len(injection_hits) > 0
    if prompt_injection_quarantined:
        compliance_reasons.append(
            "SECURITY HOLD: Prompt injection detected in advisor note. Malicious instruction stripped; "
            "Team Lead (TL-) or Compliance (COMP-) review required."
        )

    # Check 5: Data Quality & Reconciliation Warnings
    data_warnings = _collect_data_warnings(customer)

    # Check 6: MiFID II Product Suitability Whitelist
    eligible_products, prohibited_codes = _match_eligible_products(customer, catalogue, can_suggest)

    # Check 7: Advisory Priority vs. Digital Deflection Triage
    service_tier, deflection_reason, tier_reason = _determine_service_tier(customer, prompt_injection_quarantined)
    if tier_reason:
        compliance_reasons.append(tier_reason)

    return PolicyVerdict(
        policy_version=policy.POLICY_VERSION,
        customer_id=customer.customer_id,
        suitability_status=suitability_status,  # type: ignore[arg-type]
        can_make_personalized_product_suggestion=can_suggest,
        bv_entity_profile_required=bv_entity_required,
        allowed_channels=allowed_channels,
        blocked_channels=blocked_channels,
        channel_rationale=channel_rationale,
        eligible_products=eligible_products,
        prohibited_product_codes=prohibited_codes,
        service_tier=service_tier,  # type: ignore[arg-type]
        deflection_reason=deflection_reason,  # type: ignore[arg-type]
        prompt_injection_quarantined=prompt_injection_quarantined,
        quarantine_details=injection_hits,
        data_warnings=data_warnings,
        compliance_reasons=compliance_reasons,
    )
