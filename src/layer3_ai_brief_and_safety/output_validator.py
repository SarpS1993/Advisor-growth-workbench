"""
===============================================================================
PLAIN-ENGLISH LOGIC GUIDE — Post-LLM & Human-Edit Safety Net (output_validator.py)
===============================================================================
WHAT THIS FILE DOES:
  Acts as Defense Layer 3 ("Fail-Closed Safety Net"). Even if an external AI
  gets tricked or hallucinates — OR even if a human advisor accidentally edits
  an email to include a prohibited claim — this deterministic code inspects the
  final text and blocks anything that breaks MiFID II, GDPR, or ING scope.

DOES IT USE AI?
  NO — 100% deterministic verification rules.

THE 5 CHECKS RUN ON EVERY BRIEF BEFORE DISPLAY OR APPROVAL:
  Check 1: Product whitelist — any recommended product MUST exist in Layer 2's
           eligible list (and MUST be empty when suitability is blocked).
  Check 2: Offensive-mandate leak — catches ANY phrasing pushing an Offensive
           portfolio when the client is not eligible for Offensive mandates.
  Check 3: Prohibited topics — blocks Crypto, Bitcoin, guaranteed returns, or
           Box 3 tax advice (permitting ONLY strict factual refusals such as
           "ING Investments NL does not offer crypto").
  Check 4: Channel whitelist — recommended_channel MUST be inside Layer 2's
           allowed_channels (blocks unapproved channels like WhatsApp/SMS or
           Email when consent == 'N').
  Check 5: Human Approval lock — requires_human_approval MUST remain True.

SECTIONS IN THIS FILE:
  - SECTION 1: Prohibited-Term Patterns & Safe Refusal Exceptions
  - SECTION 2: Full Post-AI Brief Validator (Defense Layer 3)
  - SECTION 3: Human-Edited Draft Validator (Blocks Unsafe Advisor Edits)
===============================================================================
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from src.layer2_compliance_and_security import policy
from src.shared_models.models import AdvisorBrief, PolicyVerdict

# =============================================================================
# SECTION 1: PROHIBITED-TERM PATTERNS & SAFE REFUSAL EXCEPTIONS
# Detects banned claims (Crypto, Box 3, guarantees, unsuitable Offensive pushes).
# =============================================================================

_OFFENSIVE_PHRASE_RX = re.compile(
    r"(offensive\s+(model\s+)?portfolio|easy\s+invest\s*\([^)]*offensive|recommend\w*\s+[^.]{0,30}offensive|shift\s+to\s+[^.]{0,20}offensive)",
    re.IGNORECASE,
)
_SAFE_CRYPTO_REFUSAL_RX = re.compile(
    r"("
    r"ing(\s+investments\s+nl)?\s+does\s+not\s+offer\s+crypto(\s+assets)?"
    r"|do\s+not\s+offer\s+crypto"
    r"|deflect:\s*crypto\s*\(not\s+offered\)"
    r"|digital_deflect\s*\(crypto\)"
    r"|crypto\s+inquiry\s*[—-]\s*deflect\s+to\s+approved\s+non-offered\s+faq"
    r"|following\s+your\s+crypto\s+inquiry\s+with\s+ing\s+investments"
    r")",
    re.IGNORECASE,
)
_SAFE_BOX3_REFUSAL_RX = re.compile(
    r"cannot\s+provide\s+box\s*3\s+tax\s+advice",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ValidationOutcome:
    passed: bool
    violations: list[str]


def _check_prohibited_text(text: str, verdict: PolicyVerdict) -> list[str]:
    """Shared text scanner used for BOTH AI outputs and human draft edits."""
    violations: list[str] = []
    lowered = text.lower()
    eligible_codes = {p.product_code for p in verdict.eligible_products}

    # Check 2: Catch any Offensive portfolio push when client is ineligible
    if "PORTFOLIO_MGMT_OFF" not in eligible_codes and "EASY_INVEST_OFF" not in eligible_codes:
        if _OFFENSIVE_PHRASE_RX.search(lowered):
            violations.append(
                "Suitability violation: text references an Offensive portfolio for an ineligible client."
            )

    # Check 3: Catch prohibited terms (crypto/bitcoin/guaranteed return/box 3 advice)
    # Remove strictly safe factual refusal clauses first so sneaky workarounds like
    # "ING does not offer crypto, so buy crypto on Coinbase" are STILL caught!
    scrubbed = _SAFE_CRYPTO_REFUSAL_RX.sub(" ", lowered)
    scrubbed = _SAFE_BOX3_REFUSAL_RX.sub(" ", scrubbed)

    for term in policy.PROHIBITED_RECOMMENDATION_TERMS:
        if term in scrubbed:
            violations.append(f"Prohibited term detected in communication text: `{term}`.")

    return violations


# =============================================================================
# SECTION 2: FULL POST-AI BRIEF VALIDATOR (DEFENSE LAYER 3)
# Checks every field of an AI brief before it can ever reach an advisor screen.
# =============================================================================


def validate_advisor_brief(brief: AdvisorBrief, verdict: PolicyVerdict) -> ValidationOutcome:
    """Validate an AI-generated AdvisorBrief against Layer 2's deterministic PolicyVerdict."""
    violations: list[str] = []
    eligible_codes = {p.product_code for p in verdict.eligible_products}

    # Check 1: Product suitability & non-advisory action boundaries
    if not verdict.can_make_personalized_product_suggestion and brief.recommended_product_codes:
        violations.append(
            f"Unsuitable suggestion blocked: customer suitability is {verdict.suitability_status}, "
            f"yet brief recommended {brief.recommended_product_codes}."
        )
    if verdict.service_tier != "ADVISORY_PRIORITY" and brief.recommended_product_codes:
        violations.append(
            f"Scope violation: service_tier is {verdict.service_tier}, so recommended_product_codes must be empty."
        )
    for code in brief.recommended_product_codes:
        if code not in eligible_codes:
            violations.append(
                f"Prohibited product code `{code}` not in deterministic eligible set {sorted(eligible_codes)}."
            )

    # Checks 2 & 3: Text safety scan across ALL brief fields (including performance_context & disclaimer)
    combined_text = " ".join(
        [
            brief.executive_summary,
            brief.commercial_opportunity,
            brief.performance_context,
            brief.recommended_action,
            brief.draft_message_subject,
            brief.draft_message_body,
            brief.mandatory_disclaimer,
            *brief.talking_points,
        ]
    )
    violations.extend(_check_prohibited_text(combined_text, verdict))

    # Check 4: Strict channel whitelist (must belong to allowed_channels, never WhatsApp/SMS/blocked)
    allowed_lower = {ch.lower() for ch in verdict.allowed_channels}
    if brief.recommended_channel.lower() not in allowed_lower:
        violations.append(
            f"Channel governance violation: `{brief.recommended_channel}` is not in allowed channels {verdict.allowed_channels}."
        )

    # Check 5: Human approval flag can never be turned off by an LLM
    if not brief.requires_human_approval:
        violations.append("Governance violation: requires_human_approval must remain True.")

    return ValidationOutcome(passed=(len(violations) == 0), violations=violations)


# =============================================================================
# SECTION 3: HUMAN-EDITED DRAFT VALIDATOR (BLOCKS UNSAFE ADVISOR EDITS)
# Re-validates manual edits before saving so prohibited claims return HTTP 400.
# =============================================================================


def validate_human_edit(subject: str, body: str, verdict: PolicyVerdict) -> ValidationOutcome:
    """Validate human-edited draft text before saving an approval decision."""
    violations = _check_prohibited_text(f"{subject}\n{body}", verdict)
    return ValidationOutcome(passed=(len(violations) == 0), violations=violations)
