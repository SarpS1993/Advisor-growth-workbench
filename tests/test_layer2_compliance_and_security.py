"""
PLAIN-ENGLISH TEST GUIDE — Layer 2 Compliance & Security Checks (6 Tests)
Verifies deterministic MiFID II risk-profile gating (missing/expired/stale >3y),
GDPR consent vs. service-contact rules, Dutch BV corporate entity rules, and
accurate triage deflection (Crypto/Box 3 vs. Non-Affluent PI vs. No-Shows).

SECTIONS IN THIS FILE:
  - SECTION 1: MiFID II Suitability, GDPR Consent & Business Banking BV Gate
  - SECTION 2: Advisor Capacity Triage (Crypto/Box 3, No-Shows & Digital Handoff)
"""

from __future__ import annotations

from pathlib import Path

from src.layer1_data_hygiene.harmonizer import load_and_harmonize
from src.layer2_compliance_and_security.compliance import evaluate_customer_policy
from src.layer3_ai_brief_and_safety.brief_engine import generate_advisor_brief
from src.layer4_workflow_and_hitl.prioritizer import score_customer

DATA_DIR = Path(__file__).resolve().parents[1] / "data"


# =============================================================================
# SECTION 1: MIFID II SUITABILITY, GDPR CONSENT & BUSINESS BANKING BV GATE
# =============================================================================


def test_missing_expired_and_stale_risk_profiles_block_product_suggestions() -> None:
    ds = load_and_harmonize(DATA_DIR)

    missing_c = next(c for c in ds.customers.values() if c.risk_profile_status == "MISSING")
    expired_c = next(c for c in ds.customers.values() if c.risk_profile_status == "EXPIRED")
    stale_c = next(c for c in ds.customers.values() if c.risk_profile_status == "STALE")
    valid_c = next(c for c in ds.customers.values() if c.risk_profile_status == "VALID")

    for bad_cust, expected_status in (
        (missing_c, "BLOCKED_MISSING_RP"),
        (expired_c, "BLOCKED_EXPIRED_RP"),
        (stale_c, "BLOCKED_STALE_RP"),
    ):
        v = evaluate_customer_policy(bad_cust, ds.product_catalogue)
        assert v.suitability_status == expected_status
        assert v.can_make_personalized_product_suggestion is False
        assert v.eligible_products == []

    v_ok = evaluate_customer_policy(valid_c, ds.product_catalogue)
    assert v_ok.suitability_status == "VALID"
    assert v_ok.can_make_personalized_product_suggestion is True
    assert len(v_ok.eligible_products) > 0


def test_gdpr_consent_blocks_email_push_allows_advisor_service_call() -> None:
    ds = load_and_harmonize(DATA_DIR)

    no_consent = next(c for c in ds.customers.values() if c.marketing_consent == "N")
    has_consent = next(c for c in ds.customers.values() if c.marketing_consent == "Y")

    v_no = evaluate_customer_policy(no_consent, ds.product_catalogue)
    assert "Email" in v_no.blocked_channels
    assert "Push" in v_no.blocked_channels
    assert any("Advisor call" in ch for ch in v_no.allowed_channels)

    v_yes = evaluate_customer_policy(has_consent, ds.product_catalogue)
    assert "Email" in v_yes.allowed_channels
    assert "Push" in v_yes.allowed_channels
    assert v_yes.blocked_channels == []


def test_bv_entity_risk_profile_required_blocks_corporate_pitch_for_all_bb() -> None:
    ds = load_and_harmonize(DATA_DIR)
    # 1. BB client with explicit BV note -> bv_entity_profile_required=True & corporate product blocked
    bb_with_note = next(
        c
        for c in ds.customers.values()
        if c.segment == "Business Banking"
        and any("entity risk profile" in a.sanitized_note.lower() for a in c.appointments)
    )
    v_note = evaluate_customer_policy(bb_with_note, ds.product_catalogue)
    assert v_note.bv_entity_profile_required is True
    assert "BV_PORTFOLIO_MGMT" in v_note.prohibited_product_codes

    # 2. BB client WITHOUT BV note also cannot get BV_PORTFOLIO_MGMT without verified entity profile
    bb_no_note = next(
        c
        for c in ds.customers.values()
        if c.segment == "Business Banking" and c.risk_profile_status == "VALID" and not c.appointments
    )
    v_no_note = evaluate_customer_policy(bb_no_note, ds.product_catalogue)
    assert "BV_PORTFOLIO_MGMT" in v_no_note.prohibited_product_codes

    # 3. Private Individuals are NEVER mislabeled as BV corporate cash
    pi_cust = next(c for c in ds.customers.values() if c.segment == "Private Individuals")
    assert evaluate_customer_policy(pi_cust, ds.product_catalogue).bv_entity_profile_required is False


# =============================================================================
# SECTION 2: ADVISOR CAPACITY TRIAGE (CRYPTO/BOX 3, NO-SHOWS & DIGITAL HANDOFF)
# =============================================================================


def test_crypto_and_box3_out_of_scope_deflected_to_digital() -> None:
    ds = load_and_harmonize(DATA_DIR)
    crypto_only = next(
        c
        for c in ds.customers.values()
        if c.appointments
        and all("crypto" in a.sanitized_note.lower() for a in c.appointments)
        and not c.flows.had_sept_outflow_shock
    )
    verdict = evaluate_customer_policy(crypto_only, ds.product_catalogue)
    assert verdict.service_tier == "DIGITAL_DEFLECT"
    assert verdict.deflection_reason == "CRYPTO_NOT_OFFERED"


def test_high_wealth_no_show_is_not_deflected_as_crypto() -> None:
    """Pure No-Show Business Banking client CUS-00057 (~EUR 393k) stays in ADVISORY_PRIORITY."""
    ds = load_and_harmonize(DATA_DIR)
    cust = ds.customers["CUS-00057"]
    verdict = evaluate_customer_policy(cust, ds.product_catalogue)
    assert verdict.service_tier == "ADVISORY_PRIORITY"
    assert verdict.deflection_reason is None


def test_non_affluent_pi_gets_digital_handoff_never_unsolicited_crypto_text() -> None:
    """Ordinary non-Affluent PI clients get Digital Handoff with zero Crypto/Box 3 refusal copy."""
    ds = load_and_harmonize(DATA_DIR)
    cust = ds.customers["CUS-00003"]
    verdict = evaluate_customer_policy(cust, ds.product_catalogue)
    assert verdict.service_tier == "DIGITAL_DEFLECT"
    assert verdict.deflection_reason == "NON_AFFLUENT_DIGITAL_HANDOFF"

    assess = score_customer(cust, verdict)
    brief = generate_advisor_brief(cust, verdict, assess.primary_theme, assess.signals)
    assert brief.recommended_product_codes == []
    assert "crypto" not in brief.draft_message_body.lower()
    assert "box 3" not in brief.draft_message_body.lower()
