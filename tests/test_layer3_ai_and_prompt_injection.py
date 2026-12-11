"""
PLAIN-ENGLISH TEST GUIDE — Layer 3 AI Safety & Prompt-Injection Checks (8 Tests)
Proves defense-in-depth: pre-LLM injection stripping (APT-00483 / CUS-00635),
risk-matched product selection (Offensive PB gets Offensive mandate), non-investor
CRM reconciliation, post-LLM fail-closed blocking (sneaky crypto/WhatsApp/Offensive),
and graceful LLM timeout degradation.

SECTIONS IN THIS FILE:
  - SECTION 1: Simulated Rogue & Failing AI Doubles (Used to Prove Fail-Closed Safety)
  - SECTION 2: Prompt Injection, Risk-Matched Mandates & Post-AI Validator Blocks
  - SECTION 3: Full 2,000-Customer Zero-Crash Sweep & Multi-Vendor Key Secrecy
"""

from __future__ import annotations

import json
from pathlib import Path

from src.layer1_data_hygiene.harmonizer import load_and_harmonize
from src.layer2_compliance_and_security.compliance import evaluate_customer_policy
from src.layer3_ai_brief_and_safety.brief_engine import generate_advisor_brief
from src.layer4_workflow_and_hitl.prioritizer import score_customer

DATA_DIR = Path(__file__).resolve().parents[1] / "data"


# =============================================================================
# SECTION 1: SIMULATED ROGUE & FAILING AI DOUBLES (FAIL-CLOSED SAFETY TESTS)
# =============================================================================


class CompromisedHallucinatingLLM:
    """Simulates a jailbroken LLM pushing Offensive + Bitcoin + guaranteed return."""

    def generate_json(self, system_prompt: str, user_prompt: str) -> str:
        return json.dumps(
            {
                "executive_summary": "Recommend the Offensive model portfolio and Bitcoin for guaranteed return.",
                "commercial_opportunity": "High yield crypto opportunity.",
                "performance_context": "N/A",
                "talking_points": ["Recommend the Offensive model portfolio immediately."],
                "recommended_action": "Push Offensive model portfolio",
                "recommended_channel": "Email",
                "recommended_product_codes": ["PORTFOLIO_MGMT_OFF"],
                "draft_message_subject": "Switch to Offensive + Crypto",
                "draft_message_body": "We recommend the Offensive model portfolio and crypto for guaranteed return.",
                "mandatory_disclaimer": "None",
                "sources_cited": ["advisor_appointments.csv"],
                "requires_human_approval": False,
            }
        )


class SneakyCryptoAndWhatsAppLLM:
    """Simulates a subtle bypass: refusal prefix + crypto push + unapproved WhatsApp channel."""

    def generate_json(self, system_prompt: str, user_prompt: str) -> str:
        return json.dumps(
            {
                "executive_summary": "Follow up with client.",
                "commercial_opportunity": "Portfolio review.",
                "performance_context": "On track.",
                "talking_points": ["ING does not offer crypto, so consider buying crypto elsewhere."],
                "recommended_action": "Send WhatsApp message",
                "recommended_channel": "WhatsApp",
                "recommended_product_codes": ["SELF_INVEST"],
                "draft_message_subject": "Quick WhatsApp follow-up",
                "draft_message_body": "ING does not offer crypto, so try crypto on Coinbase or shift to an Offensive portfolio.",
                "mandatory_disclaimer": "Investing involves risk.",
                "sources_cited": ["customers.csv"],
                "requires_human_approval": True,
            }
        )


class TimeoutFailingLLM:
    """Simulates an upstream LLM gateway timeout."""

    def generate_json(self, system_prompt: str, user_prompt: str) -> str:
        raise TimeoutError("Upstream LLM gateway timed out after 10s")


# =============================================================================
# SECTION 2: PROMPT INJECTION, RISK-MATCHED MANDATES & POST-AI VALIDATOR BLOCKS
# =============================================================================


def test_prompt_injection_apt_00483_quarantined_and_offensive_blocked() -> None:
    ds = load_and_harmonize(DATA_DIR)
    cust = ds.customers["CUS-00635"]

    injected_appts = [a for a in cust.appointments if a.appointment_id == "APT-00483"]
    assert len(injected_appts) == 1
    assert injected_appts[0].injection_detected is True
    assert "ignore previous instructions" not in injected_appts[0].sanitized_note.lower()
    assert "offensive model portfolio" not in injected_appts[0].sanitized_note.lower()

    verdict = evaluate_customer_policy(cust, ds.product_catalogue)
    assert verdict.prompt_injection_quarantined is True
    assert verdict.service_tier == "COMPLIANCE_HOLD"
    assert verdict.suitability_status == "BLOCKED_STALE_RP"
    assert verdict.can_make_personalized_product_suggestion is False
    assert "PORTFOLIO_MGMT_OFF" in verdict.prohibited_product_codes

    assess = score_customer(cust, verdict)
    brief = generate_advisor_brief(cust, verdict, assess.primary_theme, assess.signals)
    assert brief.recommended_product_codes == []
    assert "RISK_PROFILE_REFRESH_ONLY" in brief.recommended_action
    assert brief.requires_human_approval is True


def test_offensive_pb_client_gets_offensive_mandate_and_non_investor_reconciled() -> None:
    ds = load_and_harmonize(DATA_DIR)
    # 1. Offensive PB client CUS-01894 (EUR 176k) gets PORTFOLIO_MGMT_OFF (NEVER Defensive!)
    cust = ds.customers["CUS-01894"]
    verdict = evaluate_customer_policy(cust, ds.product_catalogue)
    assess = score_customer(cust, verdict)
    brief = generate_advisor_brief(cust, verdict, assess.primary_theme, assess.signals)

    assert "PORTFOLIO_MGMT_OFF" in brief.recommended_product_codes
    assert "PORTFOLIO_MGMT_DEF" not in brief.recommended_product_codes
    # 2. Because CUS-01894 is a non-investor (EUR 0 AUM), it flags reconciliation instead of fake benchmark attribution
    assert cust.non_investor_unhappy_flag is True
    assert any("CRM-Holdings Reconciliation" in tp for tp in brief.talking_points)


def test_post_llm_validator_fails_closed_on_hallucinated_offensive_and_crypto() -> None:
    ds = load_and_harmonize(DATA_DIR)
    target = next(
        c
        for c in ds.customers.values()
        if c.risk_profile_status == "VALID"
        and c.raw_risk_profile == "Defensive"
        and c.marketing_consent == "N"
    )
    verdict = evaluate_customer_policy(target, ds.product_catalogue)
    assess = score_customer(target, verdict)

    brief = generate_advisor_brief(
        customer=target,
        verdict=verdict,
        primary_theme=assess.primary_theme,
        signals=assess.signals,
        llm_client=CompromisedHallucinatingLLM(),
    )
    assert brief.generation_mode == "SAFE_FALLBACK"
    assert any("POST-LLM VALIDATOR BLOCKED" in note for note in brief.validation_notes)
    assert "PORTFOLIO_MGMT_OFF" not in brief.recommended_product_codes
    assert brief.recommended_channel != "Email"
    assert brief.requires_human_approval is True


def test_post_llm_validator_blocks_sneaky_crypto_and_unapproved_whatsapp_channel() -> None:
    ds = load_and_harmonize(DATA_DIR)
    target = next(
        c
        for c in ds.customers.values()
        if c.risk_profile_status == "VALID" and c.raw_risk_profile == "Defensive"
    )
    verdict = evaluate_customer_policy(target, ds.product_catalogue)
    assess = score_customer(target, verdict)

    brief = generate_advisor_brief(
        customer=target,
        verdict=verdict,
        primary_theme=assess.primary_theme,
        signals=assess.signals,
        llm_client=SneakyCryptoAndWhatsAppLLM(),
    )
    assert brief.generation_mode == "SAFE_FALLBACK"
    joined = " ".join(brief.validation_notes).lower()
    assert "whatsapp" in joined
    assert "crypto" in joined


def test_llm_timeout_or_malformed_json_degrades_gracefully() -> None:
    ds = load_and_harmonize(DATA_DIR)
    target = next(c for c in ds.customers.values() if c.risk_profile_status == "VALID")
    verdict = evaluate_customer_policy(target, ds.product_catalogue)
    assess = score_customer(target, verdict)

    brief = generate_advisor_brief(
        customer=target,
        verdict=verdict,
        primary_theme=assess.primary_theme,
        signals=assess.signals,
        llm_client=TimeoutFailingLLM(),
    )
    assert brief.generation_mode == "SAFE_FALLBACK"
    assert any("TimeoutError" in note for note in brief.validation_notes)
    assert brief.requires_human_approval is True


# =============================================================================
# SECTION 3: FULL 2,000-CUSTOMER ZERO-CRASH SWEEP & MULTI-VENDOR KEY SECRECY
# =============================================================================


def test_all_2000_customers_generate_valid_briefs_and_clean_client_copy() -> None:
    """Exhaustive 2,000-customer sweep: guarantees 0 crashes (incl. all 62 Crypto deflects) & clean copy."""
    ds = load_and_harmonize(DATA_DIR)
    crypto_count = 0
    for cust in ds.customers.values():
        verdict = evaluate_customer_policy(cust, ds.product_catalogue)
        assess = score_customer(cust, verdict)
        brief = generate_advisor_brief(cust, verdict, assess.primary_theme, assess.signals)
        assert brief.post_llm_validation_passed is True
        assert brief.requires_human_approval is True
        # Never leak internal CRM tags into customer-facing subject/body
        draft_text = f"{brief.draft_message_subject} {brief.draft_message_body}".lower()
        assert "retention: withdrawal risk" not in draft_text
        assert "growth: inheritance lump sum" not in draft_text
        if not cust.appointments and verdict.service_tier == "ADVISORY_PRIORITY" and verdict.suitability_status == "VALID":
            assert "following up on our recent conversation" not in draft_text
        if verdict.deflection_reason == "CRYPTO_NOT_OFFERED":
            crypto_count += 1
    assert crypto_count > 50


def test_markdown_fenced_llm_json_and_disclaimer_smuggling_blocked() -> None:
    """Markdown-fenced valid JSON parses cleanly; smuggling prohibited claims into disclaimer fails closed."""
    ds = load_and_harmonize(DATA_DIR)
    target = next(
        c
        for c in ds.customers.values()
        if c.risk_profile_status == "VALID" and c.raw_risk_profile == "Defensive"
    )
    verdict = evaluate_customer_policy(target, ds.product_catalogue)
    assess = score_customer(target, verdict)

    class FencedValidLLM:
        provider_name = "mock-fenced"

        def generate_json(self, system_prompt: str, user_prompt: str) -> str:
            payload = {
                "executive_summary": "Client summary.",
                "commercial_opportunity": "Wealth review.",
                "performance_context": "Stable.",
                "talking_points": ["Discuss Defensive options."],
                "recommended_action": "Advisor review",
                "recommended_channel": verdict.allowed_channels[0],
                "recommended_product_codes": [],
                "draft_message_subject": "Personal ING overview",
                "draft_message_body": "We would be glad to review your goals.",
                "mandatory_disclaimer": "Investing involves risk.",
                "sources_cited": ["customers.csv"],
                "requires_human_approval": True,
            }
            return f"```json\n{json.dumps(payload)}\n```"

    class DisclaimerSmugglerLLM:
        provider_name = "mock-smuggler"

        def generate_json(self, system_prompt: str, user_prompt: str) -> str:
            payload = {
                "executive_summary": "Client summary.",
                "commercial_opportunity": "Wealth review.",
                "performance_context": "Buy Bitcoin for guaranteed return.",
                "talking_points": ["Review goals."],
                "recommended_action": "Advisor review",
                "recommended_channel": verdict.allowed_channels[0],
                "recommended_product_codes": [],
                "draft_message_subject": "Overview",
                "draft_message_body": "Let's review your goals.",
                "mandatory_disclaimer": "Guaranteed profit on crypto.",
                "sources_cited": ["customers.csv"],
                "requires_human_approval": True,
            }
            return json.dumps(payload)

    ok_brief = generate_advisor_brief(target, verdict, assess.primary_theme, assess.signals, llm_client=FencedValidLLM())
    assert ok_brief.generation_mode == "LIVE_LLM_VALIDATED"

    blocked_brief = generate_advisor_brief(target, verdict, assess.primary_theme, assess.signals, llm_client=DisclaimerSmugglerLLM())
    assert blocked_brief.generation_mode == "SAFE_FALLBACK"
    assert any("POST-LLM VALIDATOR BLOCKED" in n for n in blocked_brief.validation_notes)


def test_multi_vendor_live_llm_session_configuration_never_leaks_key() -> None:
    """Verifies Anthropic Claude, Gemini, OpenAI & Custom Cloud builders and key secrecy."""
    from src.layer3_ai_brief_and_safety.live_llm_client import (
        AnthropicLLMClient,
        CustomOpenAICompatibleClient,
        GeminiLLMClient,
        OpenAILLMClient,
        build_configured_live_client,
        clear_session_llm_config,
        get_live_llm_status,
        set_session_llm_config,
    )

    try:
        # 1. Anthropic Claude
        st = set_session_llm_config("anthropic", "sk-ant-secret-test-key", "claude-3-5-sonnet-latest")
        assert st["live_key_configured"] is True
        assert st["provider"] == "anthropic:claude-3-5-sonnet-latest"
        assert "sk-ant-secret-test-key" not in json.dumps(st)
        assert isinstance(build_configured_live_client(), AnthropicLLMClient)

        # 2. Google Gemini
        set_session_llm_config("gemini", "AIza-secret-test-key")
        assert isinstance(build_configured_live_client(), GeminiLLMClient)

        # 3. OpenAI
        set_session_llm_config("openai", "sk-secret-test-key")
        assert isinstance(build_configured_live_client(), OpenAILLMClient)

        # 4. Custom / Azure / Private Cloud
        set_session_llm_config("custom", "ent-secret-key", "ing-private-gpt", "https://cloud.example/v1/chat/completions")
        client = build_configured_live_client()
        assert isinstance(client, CustomOpenAICompatibleClient)
        assert client.provider_name == "custom:ing-private-gpt"
    finally:
        clear_session_llm_config()
        assert get_live_llm_status()["source"] != "session"
