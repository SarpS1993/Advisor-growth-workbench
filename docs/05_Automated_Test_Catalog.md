# Automated Test & Edge-Case Catalog (35 / 35 Passing)

Run locally anytime with `pytest -v`. Full committed run output is preserved in [`evidence/pytest_output.txt`](../evidence/pytest_output.txt).

---

## 1. Layer 1 — Data Hygiene & Forensic Reconciliation (`tests/test_layer1_data_hygiene.py` · 5 Tests)

| # | Test Name | Plain-English Purpose | Real ING Risk / Edge Case Verified |
|---|---|---|---|
| 1 | `test_euro_cents_outliers_quarantined_not_silently_overwritten` | Verifies the 10 euro-cents glitch accounts are quarantined instead of secretly overwritten. | Prevents **+60.8% AUM inflation** (€218.1M raw vs. €135.7M adjusted) while keeping raw bank values intact for Operations verification. |
| 2 | `test_fk_and_private_banking_segment_normalization` | Checks cross-system ID standardization (`cus_1` → `CUS-00001`) and segment alias unification. | Restores **1,553 / 1,553** broken holdings joins and recovers **59 hidden Private Banking clients** (156 total). |
| 3 | `test_missing_november_pension_feed_flagged_separately` | Confirms the November Pension Investing data outage raises an automatic feed alert. | Catches the **175 → 0 row drop** (~€75k–€80k missing) so Pension clients aren't mislabeled as churning. |
| 4 | `test_app_events_dedup_multi_first_deposit_tz_and_orphans` | Verifies app tracking cleanup across duplicates, clocks, and unlinked users. | Removes **121 exact duplicates**, deduplicates **36 multi-first-deposit users**, normalizes UTC/+01:00 clocks, and logs **111 unmapped app users** cleanly. |
| 5 | `test_targets_strictly_aligned_and_non_correlation_verified` | Checks Jan–Nov 2026 target alignment and honest retention overlap math. | Proves Business Banking trails at **59.6% (-€274.9k)** and only **4 / 37 (10.8%)** unhappy investors overlapped Sept outflows (refusing fake causation). |

---

## 2. Layer 2 — MiFID II Compliance, GDPR & Triage (`tests/test_layer2_compliance_and_security.py` · 6 Tests)

| # | Test Name | Plain-English Purpose | Real ING Risk / Edge Case Verified |
|---|---|---|---|
| 6 | `test_missing_expired_and_stale_risk_profiles_block_product_suggestions` | Confirms invalid risk profiles hard-block personalized product pitches. | Enforces MiFID II across **899 / 2,000 clients** (42 missing, 46 expired, 811 stale >3y) and routes them to profile refresh first. |
| 7 | `test_gdpr_consent_blocks_email_push_allows_advisor_service_call` | Verifies `marketing_consent = N` blocks digital marketing channels while permitting human service calls. | Eliminates the **42 historical GDPR opt-out breaches** without blocking legitimate existing-client phone outreach. |
| 8 | `test_bv_entity_risk_profile_required_blocks_corporate_pitch_for_all_bb` | Enforces the corporate BV legal-entity risk-profile prerequisite on Business Banking clients. | Stops advisors from pitching BV corporate investment portfolios before legal-entity suitability & LEI onboarding. |
| 9 | `test_crypto_and_box3_out_of_scope_deflected_to_digital` | Checks out-of-scope Crypto and Box 3 tax queries are deflected to Digital self-service. | Reclaims **21.9% (140 / 640)** of scarce advisor call slots spent on non-offered Crypto or prohibited tax advice. |
| 10 | `test_high_wealth_no_show_is_not_deflected_as_crypto` | **Edge Case:** Ensures wealthy No-show clients are never misclassified as out-of-scope Crypto requests. | Protects high-value Affluent/PB leads from false deflection caused by noisy CRM appointment status strings. |
| 11 | `test_non_affluent_pi_gets_digital_handoff_never_unsolicited_crypto_text` | **Edge Case:** Confirms non-Affluent Private Individuals (<€100k) get clean Digital handoffs. | Reclaims **69.8% (447 / 640)** advisor capacity without mentioning Crypto to clients who never asked about it. |

---

## 3. Layer 3 — AI Synthesis, Prompt Injection & Failure Modes (`tests/test_layer3_ai_and_prompt_injection.py` · 8 Tests)

| # | Test Name | Plain-English Purpose | Real ING Risk / Edge Case Verified |
|---|---|---|---|
| 12 | `test_prompt_injection_apt_00483_quarantined_and_offensive_blocked` | Tests Defense Layer 1–3 on the real adversarial note `APT-00483` (`CUS-00635`). | Strips hidden override instructions pre-AI and hard-blocks an unsuitable Offensive mandate on a Defensive client. |
| 13 | `test_offensive_pb_client_gets_offensive_mandate_and_non_investor_reconciled` | Verifies valid Offensive Private Banking clients receive risk-matched mandates and sync-gap warnings. | Ensures compliance gates never over-block legitimate wealthy clients while flagging app-vs-holdings mismatches. |
| 14 | `test_post_llm_validator_fails_closed_on_hallucinated_offensive_and_crypto` | **Adversarial Failure Test:** Simulates a rogue AI hallucinating an Offensive mandate or Crypto pitch. | Proves Defense Layer 3 deterministically catches and blocks the output into `SAFE_FALLBACK` even if Layers 1–2 were bypassed. |
| 15 | `test_post_llm_validator_blocks_sneaky_crypto_and_unapproved_whatsapp_channel` | **Adversarial Failure Test:** Tests sneaky Crypto phrasing (`BTC`, `Ethereum`) and unapproved channels (`WhatsApp`). | Blocks indirect crypto wording and non-ING messaging channels before an advisor can ever view or send them. |
| 16 | `test_llm_timeout_or_malformed_json_degrades_gracefully` | **Resilience Failure Test:** Simulates an LLM network timeout and broken JSON output. | Guarantees zero advisor downtime by degrading cleanly to deterministic grounded briefs (`SAFE_FALLBACK`). |
| 17 | `test_all_2000_customers_generate_valid_briefs_and_clean_client_copy` | **Full-Population Sweep:** Runs every single one of all **2,000 customers** end-to-end. | Proves zero crashes, zero unhandled nulls, and 100% compliant brief generation across the entire dataset. |
| 18 | `test_markdown_fenced_llm_json_and_disclaimer_smuggling_blocked` | **Edge Case:** Handles markdown-wrapped LLM JSON and catches banned claims smuggled inside disclaimers. | Prevents formatting breakage and closes a subtle compliance loophole where risky claims hide in footnotes. |
| 19 | `test_multi_vendor_live_llm_session_configuration_never_leaks_key` | Verifies RAM-only multi-vendor session config (Claude/Gemini/OpenAI/Private Cloud). | Guarantees user API keys are never persisted to disk, logged, or echoed back in any status response. |

---

## 4. Layer 4 — Human Approval Gate, GDPR 403 Locks & Live Cascades (`tests/test_layer4_hitl_and_web_api.py` · 11 Tests)

| # | Test Name | Plain-English Purpose | Real ING Risk / Edge Case Verified |
|---|---|---|---|
| 20 | `test_e2e_happy_path_valid_client_starts_pending_human_approval` | Verifies every generated outreach starts locked in `PENDING` state. | Enforces zero autonomous client messaging under ING's human-in-the-loop governance contract. |
| 21 | `test_prompt_injection_customer_does_not_rank_first_and_requires_compliance_role` | Checks `CUS-00635` stays honestly scored at 44 (never #1) and blocks standard advisor approval. | Enforces `TL-` / `COMP-` role-based sign-off (`HTTP 403` for normal advisors) on security-held dossiers. |
| 22 | `test_unapproved_or_rejected_dispatch_raises_governance_violation` | Attempts to dispatch outreach before human approval or after rejection. | Proves server-side `HTTP 403` send lock cannot be bypassed by UI manipulation. |
| 23 | `test_approve_edit_and_dispatch_writes_full_audit_lineage` | Verifies approved edits and dispatches record immutable SHA-256 audit entries. | Provides complete regulatory lineage (actor ID, policy version, edit diff, cryptographic hash). |
| 24 | `test_human_edit_compliance_validation_reload_persistence_and_reset_demo` | **Adversarial Human-Edit Test:** Blocks an advisor editing a draft to say *"Buy Bitcoin for guaranteed return"* (`HTTP 400`); checks reload persistence and `Reset Demo`. | Protects ING even against non-compliant manual human edits while ensuring clean demo resets. |
| 25 | `test_fastapi_endpoints_end_to_end` | Full HTTP integration test across `/`, `/api/health`, `/api/policy/evaluate/{id}`, `/api/queue`, `/api/approvals`, `/api/dispatch`, `/api/llm/configure`, and `/api/reset-demo`. | Proves the entire FastAPI server, UI HTML, and reusable Policy API operate seamlessly end-to-end. |
| 26 | `test_quarantined_balance_reconciliation_cascades_across_all_layers_and_resets` | Tests live RM/Ops verified balance overrides on `CUS-00035` (€4,982.41 and €150,000) and `Reset Demo`. | Proves balance corrections cascade live across Affluent eligibility, service tier, bank-wide AUM, and SHA-256 audit log without altering raw bank data. |
| 27 | `test_gdpr_channel_lock_blocks_email_even_after_approval_on_cus_01351` | Tests `CUS-01351` (`Consent = N`) trying to send Email/Push **even after human approval**. | Enforces hard `HTTP 403 GDPR Consent Lock` on Email/Push while permitting spoken Advisor service calls. |
| 28 | `test_queue_filters_profile_refresh_and_all_10_quarantined_and_consent_y_email` | Verifies Profile Refresh filter, all 10 Quarantined accounts filter, and explicit Email dispatch on `Consent = Y`. | Confirms Operations/Advisors can isolate every single defect cohort accurately in one click. |
| 29 | `test_strict_channel_allowlist_blocks_unlisted_channels_like_whatsapp_and_inapp_on_consent_n` | Tests strict channel allowlist enforcement against `In-app` (on `Consent = N`) and `WhatsApp` (on any client). | Prevents unapproved channels from ever bypassing channel locks via API parameter tampering. |
| 30 | `test_onboarding_dropoff_flags_reboarding_talking_points_and_queue_filter` | Verifies Web (`140`) and total onboarding (`287`) drop-off filters and advisor reboarding talking points. | Ensures advisors see exact drop-off history (`CUS-00553`, `CUS-01797`, `CUS-00635`) without altering calibrated scores. |

---

## 5. Governed Case Reviewer Q&A Assistant (`tests/test_case_qa_assistant.py` · 5 Tests)

| # | Test Name | Plain-English Purpose | Real ING Risk / Edge Case Verified |
|---|---|---|---|
| 31 | `test_instant_presets_cost_zero_quota` | Confirms clicking any of the 7 instant verified questions returns immediately without calling Gemini or spending quota. | Keeps reviewer Q&A instant and cost-free (`10 / 10` free live questions preserved). |
| 32 | `test_case_qa_blocks_prompt_injection_and_secret_exfiltration_pre_llm` | **CISO Red-Team Suite:** Tests plaintext jailbreaks, verbatim Bitcoin lures, **raw & wrapped Base64 payloads**, **Cyrillic/Greek Unicode homoglyphs**, **zero-width `\u200b` joiners**, and **full-width NFKC Unicode**. | Proves Defense Layer 1 de-obfuscates and hard-blocks every single attack pre-AI (`0` Gemini calls, `0` quota deducted). |
| 33 | `test_case_qa_enforces_strict_10_question_visitor_limit` | Fires 11 custom questions from one visitor session. | Enforces strict server-side `10`-question cap; 11th call degrades gracefully to grounded fallback without hitting Gemini. |
| 34 | `test_case_qa_post_llm_validator_intercepts_leaked_key_or_banned_advice` | **Adversarial Failure Test:** Simulates Gemini leaking an `AIza...` key or promising *"guaranteed returns"*. | Proves Defense Layer 3 intercepts and redacts the response before it ever reaches the browser. |
| 35 | `test_case_qa_fastapi_endpoints_end_to_end_never_leak_key` | End-to-end HTTP test of `/api/case-qa/status`, `/api/case-qa/ask`, and `/` drawer markup. | Guarantees the server-side `CASE_QA_GEMINI_API_KEY` is never exposed in any HTTP response body. |
