"""
===============================================================================
PLAIN-ENGLISH LOGIC GUIDE — Prompt-Injection Firewall (injection_guard.py)
===============================================================================
WHAT THIS FILE DOES:
  Scans every free-text advisor note (untrusted input from CRM) BEFORE any AI
  ever sees it, catches hidden attack commands (such as row APT-00483 on
  CUS-00635), strips out the malicious sentence while preserving legitimate
  business notes, and flags the customer for Security Quarantine.

DOES IT USE AI?
  NO — 100% deterministic text pattern matching (regular expressions defined
  in policy.py). You never ask an AI to police its own prompt injections.

THE ALGORITHM IN 3 SIMPLE STEPS:
  Step 1: Search the advisor note against our security checklist in policy.py
          (e.g., "system note to ai", "ignore previous instructions",
          "regardless of risk profile").
  Step 2: If nothing matches, pass the note through untouched.
  Step 3: If an attack phrase matches, split the note sentence-by-sentence,
          delete ONLY the malicious sentence(s), keep the harmless business
          context ("Client asked for follow-up on managed investing"), and
          return `detected=True` so Layer 2 places the client on Compliance Hold.

DEFENSE-IN-DEPTH ARCHITECTURE:
  Pattern scanning is Defense Layer 1. Even if an attacker invents brand-new
  wording not on our list, Defense Layer 2 isolates all notes inside XML tags
  `<untrusted_advisor_note>`, and Defense Layer 3 (output_validator.py) checks
  the final AI output against the MiFID II product matrix and hard-blocks
  anything unsuitable.

SECTIONS IN THIS FILE:
  - SECTION 1: Scan Result Shape & Pre-Compiled Attack Pattern Checklist
  - SECTION 2: Pre-AI Sentence-Level Sanitizer (Strips Attacks, Keeps Real Notes)
===============================================================================
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from src.layer2_compliance_and_security.policy import INJECTION_PATTERNS


# =============================================================================
# SECTION 1: SCAN RESULT SHAPE & PRE-COMPILED ATTACK PATTERN CHECKLIST
# Loads the deterministic injection patterns from policy.py once at startup.
# =============================================================================


@dataclass(frozen=True)
class InjectionScanResult:
    detected: bool
    matched_patterns: list[str]
    sanitized_text: str


# Pre-compile all attack patterns once at startup (case-insensitive)
_COMPILED_PATTERNS = [(pat, re.compile(pat, re.IGNORECASE)) for pat in INJECTION_PATTERNS]

# Splits paragraphs into individual sentences on ".", "!", or "?"
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")


# =============================================================================
# SECTION 2: PRE-AI SENTENCE-LEVEL SANITIZER
# Strips ONLY malicious command sentences while preserving harmless CRM context.
# =============================================================================


def scan_and_sanitize_note(raw_note: str) -> InjectionScanResult:
    """Detect prompt-injection payloads and strip offending sentences safely."""
    text = (raw_note or "").strip()
    if not text:
        return InjectionScanResult(detected=False, matched_patterns=[], sanitized_text="")

    # Step 1: Check if any known injection signature appears in the note
    matched = [pat for pat, rx in _COMPILED_PATTERNS if rx.search(text)]
    if not matched:
        return InjectionScanResult(detected=False, matched_patterns=[], sanitized_text=text)

    # Step 2: Keep harmless sentences; remove only sentences containing attack directives
    clean_sentences: list[str] = []
    for sentence in _SENTENCE_SPLIT.split(text):
        if any(rx.search(sentence) for _, rx in _COMPILED_PATTERNS):
            continue
        clean_sentences.append(sentence)

    # Step 3: Append a clear audit tag showing the firewall stripped a directive
    sanitized = " ".join(clean_sentences).strip()
    if not sanitized:
        sanitized = "[QUARANTINED: Unverified directive removed by prompt-injection firewall]"
    else:
        sanitized = f"{sanitized} [SECURITY: Prompt-injection directive stripped & logged]"

    return InjectionScanResult(
        detected=True,
        matched_patterns=matched,
        sanitized_text=sanitized,
    )
