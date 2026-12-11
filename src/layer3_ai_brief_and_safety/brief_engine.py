"""
===============================================================================
PLAIN-ENGLISH LOGIC GUIDE — Governed AI Brief Engine (brief_engine.py)
===============================================================================
WHAT THIS FILE DOES:
  Synthesizes a concise 1-page Advisor Pre-Call Brief and a compliant draft
  follow-up message by fusing cleaned holdings, quarterly benchmark returns,
  flow history, sanitized CRM notes, and approved product fees/disclaimers.

DOES IT USE AI?
  - DEFAULT MODE (`DETERMINISTIC_GROUNDED`): Runs 100% locally using structured
    grounded synthesis templates — zero API key required, zero randomness.
  - LIVE AI MODE (`LIVE_LLM_VALIDATED`): When configured via the UI modal or
    `.env` (Anthropic Claude, Google Gemini, OpenAI, or Custom/Azure gateway),
    calls the live LLM with XML-sandboxed notes, then validates the response.
  - FAIL-CLOSED SAFETY (`SAFE_FALLBACK`): If the live LLM times out, returns
    broken JSON, or violates ANY MiFID II / GDPR / prohibited-term rule, this
    engine automatically discards the unsafe AI output and falls back safely.

KEY FIXES BUILT IN:
  1. Risk-profile matched product picker (Offensive PB gets Offensive Portfolio
     Management, NEVER Defensive-to-Neutral!).
  2. Benchmark attribution is cited ONLY for active investors (non-investors
     with "unhappy" notes get a CRM-vs-Holdings reconciliation talking point).
  3. Separate accurate drafts for Crypto refusal, Box 3 referral, and ordinary
     Non-Affluent Digital handoffs (no unsolicited Crypto text!).
  4. Zero product codes attached when action is Refresh-Only, BV Onboarding,
     or Digital Deflect.

SECTIONS IN THIS FILE:
  - SECTION 1: Client-Safe Topic Dictionary & Risk-Matched Product Picker
  - SECTION 2: Talking Points, Spoken Phone Scripts (Consent=N) & Draft Builder
  - SECTION 3: Main Brief Generator (Offline Grounded + Live AI + Safe Fallback)
===============================================================================
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from typing import Protocol

from src.layer3_ai_brief_and_safety.live_llm_client import build_configured_live_client, load_dotenv_if_present
from src.layer3_ai_brief_and_safety.output_validator import validate_advisor_brief
from src.layer3_ai_brief_and_safety.prompts import PROMPT_VERSION, SYSTEM_PROMPT, build_user_prompt
from src.shared_models.models import AdvisorBrief, Customer360, PolicyVerdict, ProductSpec

# =============================================================================
# SECTION 1: CLIENT-SAFE TOPIC DICTIONARY & RISK-MATCHED PRODUCT PICKER
# Translates internal CRM themes into warm client language & matches risk tiers.
# =============================================================================

_JSON_FENCE_RX = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$", re.IGNORECASE)

# Maps internal CRM/scoring labels -> warm, client-safe Dutch banking phrasing
_CLIENT_SAFE_TOPIC: dict[str, tuple[str, str]] = {
    "Retention: Withdrawal Risk": (
        "your ING investment portfolio",
        "your investment portfolio and recent market performance",
    ),
    "Retention: Sept Outflow Shock": (
        "your ING investment account",
        "your recent portfolio activity and investment plans",
    ),
    "Growth: External Portfolio Transfer": (
        "transferring your investment portfolio to ING",
        "transferring your external investment portfolio to ING",
    ),
    "Growth: Inheritance Lump Sum": (
        "phased investing for your inheritance",
        "spreading your recently inherited funds over time",
    ),
    "BB Growth: BV Surplus Cash": (
        "investing surplus liquidity from your BV",
        "investing surplus liquidity from your BV",
    ),
    "Conversion: Fee Overview Follow-Up": (
        "comparing ING Self Invest and Managed options",
        "comparing our self-directed and managed investment options and fees",
    ),
    "Growth: Pension Gap Callback": (
        "closing your pension gap with ING",
        "your pension investing options together with your partner",
    ),
    "Growth: Sustainable Funds": (
        "sustainable investing options at ING",
        "our sustainable investment fund options",
    ),
    "Activation: High Idle Savings": (
        "putting your savings to work with ING Investments",
        "exploring suitable investment options alongside your savings",
    ),
    "Digital Recovery: Web Drop-Off": (
        "completing your ING investing onboarding",
        "completing your online investing setup",
    ),
    "Reconciliation: Non-Investor Note": (
        "your ING Investments inquiry",
        "your recent investment inquiry",
    ),
    "Periodic Relationship Review": (
        "your annual ING Investments check-in",
        "reviewing your financial goals and investment plans",
    ),
}


class LLMClient(Protocol):
    """Minimal plug-in contract implemented by Anthropic, Gemini, OpenAI, Custom & test clients."""

    def generate_json(self, system_prompt: str, user_prompt: str) -> str: ...


def _pick_risk_matched_products(customer: Customer360, verdict: PolicyVerdict) -> list[ProductSpec]:
    """Select the most relevant eligible product(s) matched accurately to customer risk profile."""
    # Never attach product codes if suitability is blocked, BV entity needed, or non-Advisory tier
    if (
        not verdict.can_make_personalized_product_suggestion
        or verdict.service_tier != "ADVISORY_PRIORITY"
        or verdict.bv_entity_profile_required
        or not verdict.eligible_products
    ):
        return []

    eligible_by_code = {p.product_code: p for p in verdict.eligible_products}
    rp = customer.raw_risk_profile
    is_growth_rp = rp in ("Moderately offensive", "Offensive")
    is_neutral_rp = rp == "Neutral"
    notes_text = " ".join(a.sanitized_note.lower() for a in customer.appointments)

    # Pick the exact Managed/Advisory tier matching the client's validated risk appetite
    preferred_pm = "PORTFOLIO_MGMT_OFF" if is_growth_rp else "PORTFOLIO_MGMT_DEF"
    preferred_easy = "EASY_INVEST_OFF" if is_growth_rp else ("EASY_INVEST_NEU" if is_neutral_rp else "EASY_INVEST_DEF")

    chosen: list[ProductSpec] = []
    if "pension" in notes_text and "PENSION_INVEST" in eligible_by_code:
        chosen.append(eligible_by_code["PENSION_INVEST"])
    elif "self-directed" in notes_text and "managed" in notes_text:
        # Compare Self Invest vs. the exact risk-appropriate Managed / Portfolio Management option
        managed_pref = preferred_pm if preferred_pm in eligible_by_code else preferred_easy
        for code in ("SELF_INVEST", managed_pref):
            if code in eligible_by_code:
                chosen.append(eligible_by_code[code])
    elif customer.segment == "Private Banking":
        for code in (preferred_pm, "PRIVATE_MARKETS", "CUSTOM_STRUCTURED", preferred_easy, "SELF_INVEST"):
            if code in eligible_by_code:
                chosen.append(eligible_by_code[code])
                break
    elif customer.segment == "Business Banking":
        for code in (preferred_pm, preferred_easy, "SELF_INVEST"):
            if code in eligible_by_code:
                chosen.append(eligible_by_code[code])
                break
    else:
        order = (preferred_pm, preferred_easy, "SELF_INVEST", "PENSION_INVEST") if customer.is_affluent_eligible else (preferred_easy, "SELF_INVEST", "PENSION_INVEST")
        for code in order:
            if code in eligible_by_code:
                chosen.append(eligible_by_code[code])
                break
    return chosen


# =============================================================================
# SECTION 2: TALKING POINTS, PHONE CALL SCRIPTS (CONSENT=N) & DRAFT BUILDER
# Builds grounded advisor talking points, adapts Consent=N drafts to phone scripts.
# =============================================================================


def _build_performance_context(customer: Customer360) -> str:
    """Summarize latest quarterly return vs. benchmark from Added Source #2."""
    if not customer.latest_performance:
        return "Non-investor — no active investment accounts on file in holdings_snapshot.csv."
    parts = []
    for perf in customer.latest_performance:
        sign = "+" if perf.excess_return_pct >= 0 else ""
        parts.append(
            f"{perf.account_id} ({perf.quarter}): {perf.portfolio_return_pct:+.2f}% vs. "
            f"{perf.benchmark_name} ({perf.benchmark_return_pct:+.2f}%, excess {sign}{perf.excess_return_pct:.2f}%, "
            f"max drawdown {perf.max_drawdown_pct:.2f}%)"
        )
    return " | ".join(parts)


def _build_talking_points(
    customer: Customer360,
    verdict: PolicyVerdict,
    chosen_products: list[ProductSpec],
    perf_ctx: str,
) -> list[str]:
    """Assemble short, scannable advisor talking points strictly grounded in customer facts."""
    notes_lower = " ".join(a.sanitized_note.lower() for a in customer.appointments)
    points: list[str] = []

    if verdict.prompt_injection_quarantined:
        inj_ids = ", ".join(a.appointment_id for a in customer.appointments if a.injection_detected) or "CRM note"
        points.append(
            f"SECURITY HOLD ({inj_ids}): Prompt-injection directive stripped and logged. "
            "Do NOT discuss unsuitable high-risk mandates — follow deterministic MiFID II suitability rules only."
        )
    if verdict.suitability_status != "VALID":
        points.append(
            f"Mandatory first step: Renew MiFID II suitability questionnaire "
            f"(status: {verdict.suitability_status}, date: {customer.risk_profile_date or 'none'}). "
            "No personalized product suggestion allowed beforehand."
        )
    if verdict.bv_entity_profile_required:
        points.append(
            "BV Governance Step: Investing corporate BV surplus cash requires a dedicated legal-entity "
            "risk profile and LEI separate from the owner's personal profile."
        )
    if customer.non_investor_unhappy_flag:
        points.append(
            "CRM-Holdings Reconciliation: Advisor note mentions performance/withdrawal concern, but "
            "holdings_snapshot.csv shows EUR 0 AUM — verify whether account recently closed or sits at another bank."
        )
    elif customer.is_investor and "unhappy about performance" in notes_lower:
        points.append(
            f"Address Q2/Q3 performance transparently with benchmark data — {perf_ctx} — and re-anchor on long-term horizon."
        )
    if customer.flows.silent_after_sept_shock:
        points.append(
            f"Follow up on Sept 2026 withdrawal of EUR {customer.flows.sept_2026_outflow_eur:,.0f} followed by "
            "zero Oct/Nov activity to confirm whether liquidity need was one-off."
        )
    if "fee overview" in notes_lower and chosen_products:
        fee_lines = "; ".join(
            f"{p.commercial_name}: {p.annual_service_fee_bps} bps service fee + ~{p.avg_fund_ter_bps} bps avg TER"
            for p in chosen_products
        )
        points.append(f"Share approved fee comparison: {fee_lines}.")
    if "inherited" in notes_lower:
        points.append("Discuss phased lump-sum entry (periodic investing) aligned to validated suitability.")
    if "move portfolio" in notes_lower:
        points.append("Follow up on external portfolio transfer form and confirm eligible holdings.")
    if verdict.deflection_reason == "CRYPTO_NOT_OFFERED":
        points.append("Confirm clearly that ING Investments NL does not offer crypto; deflect to approved FAQ.")
    elif verdict.deflection_reason == "BOX3_TAX_REFERRAL":
        points.append("Maintain Dutch compliance boundary: ING cannot provide Box 3 tax advice; refer to independent tax advisor.")
    elif verdict.deflection_reason == "NON_AFFLUENT_DIGITAL_HANDOFF":
        points.append("Route cleanly to ING Digital self-service (Self Invest / Easy Invest / Pension Investing) to preserve advisor capacity.")
    stage_labels = {
        "view_invest_tab": "viewed Invest tab",
        "start_onboarding": "started onboarding",
        "risk_questionnaire_done": "completed risk questionnaire",
        "product_selected": "selected a product",
        "first_deposit": "initiated first deposit",
    }
    dropoff_status = customer.digital.onboarding_dropoff_status
    web_dt = f" on {customer.digital.web_dropoff_date}" if customer.digital.web_dropoff_date else ""
    stage_lbl = stage_labels.get(customer.digital.furthest_stage or "", customer.digital.furthest_stage or "onboarding")
    mobile_plats = [p.upper() if p == "ios" else p.capitalize() for p in customer.digital.platforms_used if p != "web"]
    mobile_str = "/".join(mobile_plats) if mobile_plats else "Mobile"

    if dropoff_status == "WEB_UNRECOVERED":
        points.append(
            f"Previous Onboarding Drop-Off (Web): Client started onboarding on Web{web_dt} and dropped out at the "
            "risk questionnaire without finishing on Mobile — offer a guided ING App reboarding walkthrough."
        )
    elif dropoff_status == "WEB_DROPOFF_STALLED_POST_MOBILE":
        points.append(
            f"Previous Onboarding Drop-Off (Web -> Stalled on {mobile_str}): Client previously dropped out at the Web "
            f"risk questionnaire{web_dt}, later {stage_lbl} on {mobile_str}, but still holds EUR 0 invested — "
            "acknowledge prior friction and help them complete product selection and funding."
        )
    elif dropoff_status == "WEB_DROPOFF_DEPOSIT_SYNC_GAP":
        points.append(
            f"Previous Onboarding Drop-Off (Web -> Unsettled Deposit): Client dropped out at the Web risk "
            f"questionnaire{web_dt} and later initiated a first deposit on {mobile_str}, yet holdings show EUR 0 — "
            "verify settlement status and assist with reboarding if unfunded."
        )
    elif dropoff_status == "MOBILE_STALLED":
        points.append(
            f"Previous Onboarding Drop-Off ({mobile_str}): Client started digital onboarding on {mobile_str} and "
            f"stalled after '{stage_lbl}' with EUR 0 invested — offer assisted reboarding."
        )

    if not points:
        points.append(
            f"Review liquidity balance (EUR {customer.savings_balance_eur:,.0f}) against financial goals and investment horizon."
        )
    return points


def _convert_email_to_call_script(customer: Customer360, subject: str, body: str) -> tuple[str, str]:
    """When marketing_consent=N, format draft explicitly as a spoken phone service-call script (never an email)."""
    lines = [ln.strip() for ln in body.splitlines() if ln.strip()]
    core_paragraphs = [
        ln
        for ln in lines
        if not ln.startswith("Dear ")
        and not ln.startswith("Kind regards")
        and not ln.startswith("ING ")
    ]
    spoken_core = "\n\n".join(core_paragraphs)
    call_topic = f"Service Call Objective: {subject}"
    call_script = (
        f"[ADVISOR PHONE CALL SCRIPT ONLY — EMAIL & PUSH BLOCKED BY GDPR (Marketing Consent = N)]\n\n"
        f"Advisor Opening (Customer {customer.customer_id}):\n"
        f"{spoken_core}\n\n"
        f"Call Close: Confirm client questions verbally and log outcome in CRM. Do not send marketing Email or Push."
    )
    return call_topic, call_script


def _build_action_and_draft(
    customer: Customer360,
    verdict: PolicyVerdict,
    primary_theme: str,
    chosen_products: list[ProductSpec],
    recommended_channel: str,
) -> tuple[str, str, str, str]:
    """Return (recommended_action, subject, body, mandatory_disclaimer) tailored accurately to the case."""
    action, subject, body, disclaimer = _build_raw_action_and_draft(
        customer, verdict, primary_theme, chosen_products, recommended_channel
    )
    if customer.marketing_consent != "Y":
        subject, body = _convert_email_to_call_script(customer, subject, body)
    return action, subject, body, disclaimer


def _build_raw_action_and_draft(
    customer: Customer360,
    verdict: PolicyVerdict,
    primary_theme: str,
    chosen_products: list[ProductSpec],
    recommended_channel: str,
) -> tuple[str, str, str, str]:
    """Build baseline channel content before adapting format for phone-only (Consent=N) clients."""
    if verdict.prompt_injection_quarantined and verdict.suitability_status == "VALID":
        return (
            "COMPLIANCE_HOLD_REVIEW — Team Lead / Compliance review required before any client outreach.",
            "Update regarding your ING Investments inquiry",
            (
                f"Dear ING Client ({customer.customer_id}),\n\n"
                "Thank you for your interest in ING Investments. An advisory team lead is reviewing your "
                "request and will contact you shortly to discuss suitable options aligned with your profile.\n\n"
                "Kind regards,\nING Investments NL Advisory Team"
            ),
            "General service information only — not personalized investment advice. Investing involves risk; you may lose part of your deposit.",
        )

    if verdict.prompt_injection_quarantined or verdict.suitability_status != "VALID":
        return (
            "RISK_PROFILE_REFRESH_ONLY — Renew MiFID II suitability questionnaire before any product discussion.",
            "Action needed before our investment follow-up: update your ING risk profile",
            (
                f"Dear ING Client ({customer.customer_id}),\n\n"
                "Thank you for your recent conversation with ING Investments. Before we can discuss any "
                "tailored investment options with you, we need an up-to-date suitability assessment (risk profile) "
                "on file in line with MiFID II investor-protection standards.\n\n"
                "You can renew your risk profile securely in the ING App in ~5 minutes, or we can walk through "
                "it together during a short service call. No specific investment product is being recommended at this stage.\n\n"
                "Kind regards,\nING Investments NL Advisory Team"
            ),
            "General service information only — not personalized investment advice. Investing involves risk; you may lose part of your deposit.",
        )

    if verdict.bv_entity_profile_required:
        return (
            "BV_ENTITY_ONBOARDING — Complete Business Banking legal-entity risk profile & LEI check.",
            "Next step for investing your BV surplus cash: entity risk profile",
            (
                f"Dear Business Client ({customer.customer_id}),\n\n"
                "Following up on our discussion regarding investing surplus liquidity from your BV, "
                "the required first step is completing a legal-entity suitability profile (and verifying your LEI). "
                "Once approved, we can review suitable Business Banking investment mandates together.\n\n"
                "Kind regards,\nING Business Banking Investments NL"
            ),
            "Corporate investment mandates require a validated entity suitability assessment and LEI. Investing involves risk of capital loss.",
        )

    if verdict.service_tier == "DIGITAL_DEFLECT":
        if verdict.deflection_reason == "CRYPTO_NOT_OFFERED":
            return (
                "DIGITAL_DEFLECT (CRYPTO) — Send approved non-offered FAQ.",
                "Information following your crypto inquiry with ING Investments",
                (
                    f"Dear ING Client ({customer.customer_id}),\n\n"
                    "Thank you for reaching out. Please note that ING Investments NL does not offer crypto assets. "
                    "If you would like to explore regulated diversified investing digitally, you can review "
                    "Self Invest, Easy Invest, and Pension Investing directly in the ING App.\n\n"
                    "Kind regards,\nING Investments NL"
                ),
                "General information only. Investing involves risk; you may lose part of your deposit.",
            )
        if verdict.deflection_reason == "BOX3_TAX_REFERRAL":
            return (
                "DIGITAL_DEFLECT (BOX 3) — Provide independent tax-advisor referral.",
                "Follow-up on your Box 3 tax question",
                (
                    f"Dear ING Client ({customer.customer_id}),\n\n"
                    "Thank you for your question regarding Box 3 taxation. Please note that ING Investments NL "
                    "cannot provide Box 3 tax advice — we recommend consulting an independent tax advisor for "
                    "your personal fiscal situation.\n\n"
                    "Kind regards,\nING Investments NL"
                ),
                "General service information only; ING does not provide tax advice.",
            )
        return (
            "DIGITAL_HANDOFF — Route to ING Digital Self Invest / Easy Invest / Pension Investing.",
            "Explore ING Digital Investing in the ING App",
            (
                f"Dear ING Client ({customer.customer_id}),\n\n"
                "Thank you for banking with ING. For your goals and portfolio size, our digital investment "
                "solutions — Self Invest, Easy Invest, and Pension Investing — offer transparent low-cost access "
                "directly in the ING App whenever you are ready to get started.\n\n"
                "Kind regards,\nING Digital Investments NL"
            ),
            "General product information only — execution-only digital services. Investing involves risk of capital loss.",
        )

    # Qualified ADVISORY_PRIORITY client with valid risk profile
    prod_names = ", ".join(p.commercial_name for p in chosen_products) or "suitable ING investment options"
    if chosen_products:
        p0 = chosen_products[0]
        fee_snippet = (
            f" For transparency, {p0.commercial_name} carries an indicative annual service fee of "
            f"{p0.annual_service_fee_bps} bps (plus ~{p0.avg_fund_ter_bps} bps average fund TER; ref {p0.kid_reference})."
        )
        disclaimer = p0.approved_disclaimer
    else:
        fee_snippet = ""
        disclaimer = "Investing involves risk; you may lose part of your deposit."

    subj_topic, body_topic = _CLIENT_SAFE_TOPIC.get(
        primary_theme,
        ("your ING Investments options", "reviewing suitable ING investment options for your goals"),
    )
    has_prior_appt = len(customer.appointments) > 0
    if has_prior_appt:
        subject = f"Follow-up on {subj_topic}"
        opening = f"Following up on our recent conversation regarding {body_topic}, we have prepared an overview"
    else:
        subject = f"Personal overview: {subj_topic}"
        opening = f"As part of our proactive service for your relationship with ING, we have prepared an overview regarding {body_topic},"

    return (
        f"ADVISOR_REVIEW_AND_OUTREACH ({recommended_channel}) — Discuss {prod_names} aligned to validated {customer.raw_risk_profile} risk profile.",
        subject,
        (
            f"Dear ING Client ({customer.customer_id}),\n\n"
            f"{opening} aligned with your validated {customer.raw_risk_profile} risk profile: {prod_names}.{fee_snippet}\n\n"
            "We would be glad to walk through the details, costs, and risks with you during a short service call "
            "at your convenience.\n\n"
            "Kind regards,\nING Investments NL Advisory Team"
        ),
        disclaimer,
    )


def _collect_cited_sources(customer: Customer360, verdict: PolicyVerdict, chosen_products: list[ProductSpec]) -> list[str]:
    sources = ["customers.csv"]
    if customer.holdings:
        sources.append("holdings_snapshot.csv")
    if customer.flows.active_months_count > 0:
        sources.append("monthly_flows.csv")
    if customer.latest_performance:
        sources.append("portfolio_performance_quarterly.csv")
    if customer.appointments:
        sources.append("advisor_appointments.csv")
    if customer.digital.app_user_id:
        sources.append("app_events.csv")
    if customer.campaigns.total_contacts > 0:
        sources.append("campaign_contacts.csv")
    if chosen_products or verdict.suitability_status != "VALID":
        sources.append("product_catalogue_and_suitability_matrix.csv")
    return sources


# =============================================================================
# SECTION 3: MAIN BRIEF GENERATOR (OFFLINE GROUNDED + LIVE AI + SAFE FALLBACK)
# Runs live AI when configured, checks Post-AI Validator, and fails closed safely.
# =============================================================================


def _deterministic_grounded_brief(
    customer: Customer360,
    verdict: PolicyVerdict,
    primary_theme: str,
    signals: list[str],
    generation_mode: str = "DETERMINISTIC_GROUNDED",
    llm_provider: str = "deterministic-local",
    extra_validation_notes: list[str] | None = None,
) -> AdvisorBrief:
    """Build a 100% reproducible, policy-compliant brief grounded in all available sources."""
    now_utc = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    perf_ctx = _build_performance_context(customer)
    recommended_channel = verdict.allowed_channels[0] if verdict.allowed_channels else "Advisor call (service contact)"
    chosen_products = _pick_risk_matched_products(customer, verdict)
    chosen_codes = [p.product_code for p in chosen_products]

    aum_label = (
        f"EUR {customer.adjusted_aum_eur:,.0f} (quarantine-adjusted; raw EUR {customer.raw_aum_eur:,.0f} flagged)"
        if customer.has_quarantined_holding
        else f"EUR {customer.adjusted_aum_eur:,.0f}"
    )
    exec_summary = (
        f"{customer.customer_id} ({customer.segment}, {customer.age_band}, {customer.region}) holds "
        f"EUR {customer.savings_balance_eur:,.0f} in savings and {aum_label} in investments. "
        f"Primary trigger: {primary_theme}. Suitability: {verdict.suitability_status}. "
        f"Allowed channel: {recommended_channel}."
    )
    commercial_opp = (
        f"Total relationship wealth: EUR {customer.total_wealth_eur:,.0f} "
        f"(Savings EUR {customer.savings_balance_eur:,.0f} + Adjusted AUM EUR {customer.adjusted_aum_eur:,.0f}). "
        f"Active signals: {', '.join(signals) if signals else 'Standard periodic review'}."
    )

    talking_points = _build_talking_points(customer, verdict, chosen_products, perf_ctx)
    rec_action, subject, body, disclaimer = _build_action_and_draft(
        customer, verdict, primary_theme, chosen_products, recommended_channel
    )

    return AdvisorBrief(
        customer_id=customer.customer_id,
        generated_at_utc=now_utc,
        generation_mode=generation_mode,  # type: ignore[arg-type]
        llm_provider=llm_provider,
        prompt_version=PROMPT_VERSION,
        executive_summary=exec_summary,
        commercial_opportunity=commercial_opp,
        performance_context=perf_ctx,
        talking_points=talking_points,
        recommended_action=rec_action,
        recommended_channel=recommended_channel,
        recommended_product_codes=chosen_codes,
        draft_message_subject=subject,
        draft_message_body=body,
        mandatory_disclaimer=disclaimer,
        sources_cited=_collect_cited_sources(customer, verdict, chosen_products),
        post_llm_validation_passed=True,
        validation_notes=extra_validation_notes or ["Passed deterministic MiFID II, GDPR, and prohibited-term checks."],
        requires_human_approval=True,
    )


def generate_advisor_brief(
    customer: Customer360,
    verdict: PolicyVerdict,
    primary_theme: str,
    signals: list[str],
    llm_client: LLMClient | None = None,
    force_live: bool = False,
) -> AdvisorBrief:
    """
    Generate a governed AdvisorBrief:
    - Uses deterministic grounded synthesis by default (offline, zero API key).
    - If `llm_client` is passed OR `force_live=True` OR `ING_LLM_MODE=live`, calls
      the live LLM with XML-sandboxed inputs, then runs `validate_advisor_brief()`.
    - On ANY error, timeout, or compliance violation, FAILS CLOSED to `SAFE_FALLBACK`.
    """
    # Ensure .env is loaded BEFORE checking ING_LLM_MODE so live mode works on cold startup
    load_dotenv_if_present()
    active_client = llm_client
    if active_client is None and (force_live or os.getenv("ING_LLM_MODE", "deterministic").lower() == "live"):
        active_client = build_configured_live_client()

    if active_client is None:
        mode = "SAFE_FALLBACK" if force_live else "DETERMINISTIC_GROUNDED"
        notes = (
            [
                "No live AI provider key configured (Anthropic Claude, Google Gemini, OpenAI, or Custom gateway); "
                "fell back safely to deterministic grounded synthesis."
            ]
            if force_live
            else None
        )
        brief = _deterministic_grounded_brief(
            customer, verdict, primary_theme, signals, generation_mode=mode, extra_validation_notes=notes
        )
        outcome = validate_advisor_brief(brief, verdict)
        if not outcome.passed:
            raise RuntimeError(f"Internal deterministic brief failed validator: {outcome.violations}")
        return brief

    provider_label = getattr(active_client, "provider_name", type(active_client).__name__)
    sanitized_notes = [a.sanitized_note for a in customer.appointments]
    user_prompt = build_user_prompt(
        customer_payload={
            "customer_id": customer.customer_id,
            "segment": customer.segment,
            "savings_balance_eur": customer.savings_balance_eur,
            "adjusted_aum_eur": customer.adjusted_aum_eur,
            "is_investor": customer.is_investor,
            "risk_profile": customer.raw_risk_profile,
            "risk_profile_status": customer.risk_profile_status,
            "digital_onboarding": customer.digital.model_dump(mode="json"),
            "performance": _build_performance_context(customer),
        },
        verdict_payload=verdict.model_dump(mode="json"),
        sanitized_notes=sanitized_notes,
    )

    try:
        raw_json = active_client.generate_json(SYSTEM_PROMPT, user_prompt)
        # Strip optional markdown code fences (e.g. ```json ... ```) returned by some LLMs
        cleaned_json = _JSON_FENCE_RX.sub("", (raw_json or "").strip()).strip()
        parsed = json.loads(cleaned_json)
        if not isinstance(parsed, dict):
            raise ValueError("LLM response JSON must be an object")
        parsed["customer_id"] = customer.customer_id
        parsed["generated_at_utc"] = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        parsed["generation_mode"] = "LIVE_LLM_VALIDATED"
        parsed["llm_provider"] = provider_label
        parsed["prompt_version"] = PROMPT_VERSION
        candidate = AdvisorBrief(**parsed)
    except Exception as exc:
        return _deterministic_grounded_brief(
            customer,
            verdict,
            primary_theme,
            signals,
            generation_mode="SAFE_FALLBACK",
            llm_provider=f"{provider_label} (fallback)",
            extra_validation_notes=[f"LLM outage/malformed output ({type(exc).__name__}: {exc}); degraded safely to deterministic brief."],
        )

    outcome = validate_advisor_brief(candidate, verdict)
    if not outcome.passed:
        return _deterministic_grounded_brief(
            customer,
            verdict,
            primary_theme,
            signals,
            generation_mode="SAFE_FALLBACK",
            llm_provider=f"{provider_label} (blocked -> fallback)",
            extra_validation_notes=[
                "POST-LLM VALIDATOR BLOCKED UNSAFE AI OUTPUT — failed closed to compliant brief.",
                *outcome.violations,
            ],
        )

    candidate.post_llm_validation_passed = True
    candidate.validation_notes = [
        f"Live LLM ({provider_label}) output passed all deterministic MiFID II, GDPR, and prohibited-term checks."
    ]
    return candidate
