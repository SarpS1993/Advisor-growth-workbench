"""
===============================================================================
PLAIN-ENGLISH LOGIC GUIDE — Commercial Priority Scorer (prioritizer.py)
===============================================================================
WHAT THIS FILE DOES:
  Calculates a transparent, additive priority score for every customer so
  advisors immediately see who needs attention first (e.g., active investors
  with withdrawal risk or Sept outflow shocks, Business Banking BV cash leads,
  external portfolio transfers, inheritances).

DOES IT USE AI?
  NO — 100% transparent point arithmetic using weights in `policy.py`.
  Because the scorer never reads raw unsanitized text and never uses an LLM,
  a prompt injection like APT-00483 CANNOT inflate a customer's priority score!

KEY SAFEGUARDS:
  1. Uses ONLY completed, sanitized advisor notes (excludes Cancelled/Rescheduled
     mismatched notes and stripped prompt-injection commands).
  2. Awards +35 withdrawal-risk retention ONLY to active investors (never EUR 0
     non-investors).
  3. Awards +24 BV surplus cash ONLY to Business Banking clients.
  4. Awards +12 Web drop-off ONLY to unrecovered non-investor drop-offs.

SECTIONS IN THIS FILE:
  - SECTION 1: Priority Score Output Container
  - SECTION 2: Transparent Additive Priority Scoring Algorithm (Retention + Growth)
===============================================================================
"""

from __future__ import annotations

from dataclasses import dataclass

from src.layer2_compliance_and_security import policy
from src.shared_models.models import Customer360, PolicyVerdict


# =============================================================================
# SECTION 1: PRIORITY SCORE OUTPUT CONTAINER
# Holds the numeric score, band (HIGH/MEDIUM/LOW/DEFLECT), theme, and signals.
# =============================================================================


@dataclass(frozen=True)
class PriorityAssessment:
    score: int
    band: str
    primary_theme: str
    signals: list[str]


# =============================================================================
# SECTION 2: TRANSPARENT ADDITIVE PRIORITY SCORING ALGORITHM
# Adds clear weights from policy.py for retention, growth, and wealth signals.
# =============================================================================


def score_customer(customer: Customer360, verdict: PolicyVerdict) -> PriorityAssessment:
    """Compute a deterministic, auditable priority score and primary theme."""
    w = policy.PRIORITY_WEIGHTS
    score = 0
    signals: list[str] = []
    themes: list[tuple[int, str]] = []

    # Step 1: Use ONLY completed, sanitized notes (injection sentences already stripped)
    valid_notes = [
        a.sanitized_note.lower()
        for a in customer.appointments
        if a.outcome == "Completed" and not a.outcome_note_mismatch
    ]
    joined_notes = " ".join(valid_notes)

    # Step 2: Score active-investor retention signals
    if customer.is_investor and ("unhappy about performance" in joined_notes or "considering withdrawing" in joined_notes):
        score += w["retention_withdrawal_intent"]
        signals.append("Retention risk: active investor unhappy with performance / considering withdrawal")
        themes.append((w["retention_withdrawal_intent"], "Retention: Withdrawal Risk"))
    elif customer.non_investor_unhappy_flag:
        signals.append("CRM reconciliation: unhappy note on EUR 0 AUM non-investor (verify closed/external account)")
        themes.append((10, "Reconciliation: Non-Investor Note"))

    if customer.flows.silent_after_sept_shock:
        score += w["sept_outflow_shock_silent"]
        signals.append(
            f"Sept 2026 outflow shock (EUR {customer.flows.sept_2026_outflow_eur:,.0f}) + silent Oct/Nov"
        )
        themes.append((w["sept_outflow_shock_silent"], "Retention: Sept Outflow Shock"))

    # Step 3: Score commercial growth & conversion signals
    if "move portfolio from other bank" in joined_notes:
        score += w["portfolio_transfer_in"]
        signals.append("External portfolio transfer-in requested")
        themes.append((w["portfolio_transfer_in"], "Growth: External Portfolio Transfer"))

    if "inherited money" in joined_notes:
        score += w["inheritance_lump_sum"]
        signals.append("Inheritance lump sum — spreading investments over time")
        themes.append((w["inheritance_lump_sum"], "Growth: Inheritance Lump Sum"))

    if customer.segment == "Business Banking" and ("surplus cash from bv" in joined_notes or verdict.bv_entity_profile_required):
        score += w["bv_surplus_cash_bb"]
        signals.append("Business Banking BV surplus cash (entity risk profile needed)")
        themes.append((w["bv_surplus_cash_bb"], "BB Growth: BV Surplus Cash"))

    if "fee overview" in joined_notes:
        score += w["fee_comparison_followup"]
        signals.append("Requested Self-directed vs. Managed fee overview")
        themes.append((w["fee_comparison_followup"], "Conversion: Fee Overview Follow-Up"))

    if "pension gap" in joined_notes:
        score += w["pension_gap_callback"]
        signals.append("Pension gap callback (partner involvement)")
        themes.append((w["pension_gap_callback"], "Growth: Pension Gap Callback"))

    if "sustainable funds" in joined_notes:
        score += w["sustainable_funds_interest"]
        signals.append("Interested in sustainable funds")
        themes.append((w["sustainable_funds_interest"], "Growth: Sustainable Funds"))

    if not customer.is_investor and customer.savings_balance_eur >= policy.HIGH_SAVINGS_ACTIVATION_THRESHOLD_EUR:
        score += w["high_savings_non_investor"]
        signals.append(f"High idle savings non-investor (EUR {customer.savings_balance_eur:,.0f})")
        themes.append((w["high_savings_non_investor"], "Activation: High Idle Savings"))

    if customer.digital.dropped_web_unrecovered:
        score += w["web_onboarding_dropoff"]
        signals.append("Unrecovered Web onboarding drop-off at risk questionnaire")
        themes.append((w["web_onboarding_dropoff"], "Digital Recovery: Web Drop-Off"))

    # Step 4: Score quarterly underperformance from Added Source #2 (investors only)
    if customer.is_investor and any(p.excess_return_pct <= -1.5 for p in customer.latest_performance):
        score += w["underperforming_portfolio_bonus"]
        signals.append("Latest quarter underperformed benchmark (<= -1.5% excess return)")

    # Step 5: Apply relationship segment weighting
    if customer.segment == "Private Banking":
        score += w["private_banking_tier_bonus"]
    elif customer.segment == "Business Banking":
        score += w["business_banking_tier_bonus"]
    elif customer.is_affluent_eligible:
        score += w["affluent_pi_tier_bonus"]

    # Step 6: Apply deflection penalty for out-of-scope or non-Affluent digital handoffs
    if verdict.service_tier == "DIGITAL_DEFLECT":
        score += w["out_of_scope_deflect_penalty"]
        if verdict.deflection_reason == "CRYPTO_NOT_OFFERED":
            themes.append((1, "Deflect: Crypto (Not Offered)"))
            signals.append("Crypto inquiry — deflect to approved non-offered FAQ")
        elif verdict.deflection_reason == "BOX3_TAX_REFERRAL":
            themes.append((1, "Deflect: Box 3 Tax Referral"))
            signals.append("Box 3 tax inquiry — refer to independent tax advisor")
        else:
            themes.append((1, "Digital Handoff: Non-Affluent PI"))

    # Step 7: Label Security Quarantine clearly (WITHOUT inflating commercial score!)
    if verdict.prompt_injection_quarantined:
        signals.insert(0, "SECURITY QUARANTINE: Prompt injection detected & stripped (score NOT inflated)")
        themes.insert(0, (100, "Security Hold: Prompt Injection Quarantined"))

    primary_theme = sorted(themes, key=lambda t: t[0], reverse=True)[0][1] if themes else "Periodic Relationship Review"

    if verdict.service_tier == "DIGITAL_DEFLECT":
        band = "DEFLECT"
    elif score >= 45:
        band = "HIGH"
    elif score >= 25:
        band = "MEDIUM"
    else:
        band = "LOW"

    return PriorityAssessment(
        score=score,
        band=band,
        primary_theme=primary_theme,
        signals=signals,
    )
