# Development Notes — AI Tools, Decision Log & Manual Verification

**Actual Time Spent:** **6 hours total** — **~5 hours** on forensic data audit, compliance/rule architecture, core 4-layer prototype, and failure-mode testing + **~1 hour** on interactive UI polish and narrated demo video production (using AI voice cloning).

---

### 1. AI Tools Used & For What
- **AI Coding Agents (Antigravity / Gemini & Claude):** Used as a pair-engineering accelerator — similar to leading two Forward Deployed Engineers — to scaffold the FastAPI server (`api.py`), Pydantic schemas (`models.py`), deterministic data harmonizer/diagnostics boilerplate, standalone demo UI (`index_v_newtheme.html`), and pytest test harness.
- **Voice-Cloning & Video Editing Tools:** Used (~1 hour) to produce a clean, clearly paced executive walkthrough of the live prototype and architecture.
- **Role Boundary Kept Strictly Human:** Forensic data audit of all 9 CSVs, commercial prioritization, MiFID II/GDPR/BV banking control rules, rejection of unsuitable AI use cases, and verification of every number and failure mode.

---

### 2. Decision Log — 3 Decisions Where I Rejected or Changed What the AI Proposed

| # | What the AI Proposed | What I Did Instead | Why |
|---|---|---|---|
| **1** | **Silently auto-divide the 10 euro-cents outlier holdings by 100** during CSV ingestion so AUM totals looked clean immediately. | **Quarantined all 10 accounts (`harmonizer.py`) without altering raw bank records**, surfaced both raw (€218.1M) and quarantine-adjusted (€135.7M) AUM transparently, and built a **live RM/Ops verified balance override** (`POST /api/holdings/{account_id}/reconcile`) that cascades across Layers 1–4 with a SHA-256 audit hash. | In regulated Dutch banking, silently mutating ledger figures destroys auditability and risks false wealth tiering if a Private Banking client genuinely holds €10M+. Data anomalies must be quarantined and verified by Operations, never guessed by code. |
| **2** | **Let a single LLM prompt score queue priority, check MiFID II / GDPR eligibility, and write the advisor brief** end-to-end. | **Removed all compliance and scoring authority from the LLM.** Moved every threshold (`AS_OF_DATE`, ≤3y MiFID II freshness, BV entity gate, GDPR channel allowlist, additive scoring weights) into deterministic Python (`policy.py`, `compliance.py`, `prioritizer.py`), restricting the LLM strictly to Layer 3A synthesis behind XML note sandboxing (`prompts.py`) and a fail-closed Layer 3B validator (`output_validator.py`). | Banking law (AFM/Wft, GDPR) and advisor queue fairness cannot depend on LLM probability. Centralizing rules in `policy.py` guarantees deterministic auditability, survives LLM outages via `SAFE_FALLBACK`, and lets Compliance adjust a threshold in seconds without re-prompting. |
| **3** | **Treat the 37 unhappy investors and 92 September withdrawal accounts as a single causal churn cohort**, and include a customer-facing retail AI chatbot as an early Phase 1 win. | **Hand-checked the customer-ID intersection (`4/37 = 10.8%` overlap — non-correlated)** and tracked both retention signals independently; **explicitly rejected Workflow #7 (Autonomous Retail Investment Chatbot) first** in favor of an internal-only Human-in-the-Loop Advisor Co-Pilot. | Inventing causation where data shows near-random overlap misleads commercial steering. Shipping an autonomous retail bot while 45% of risk profiles are stale/missing and 10 balances carry 100× errors invites immediate Dutch AFM scrutiny. |

---

### 3. What I Checked by Hand
- **Raw CSV Forensic Audit (All 9 Files):** Manually inspected raw IDs (`cus_1` vs. `CUS-00001`), Private Banking aliases (`PB`, `PRIVATE_BANKING`, `Private Banking` — recovering 59 hidden clients), unit mismatches (`eur_k` vs. EUR and 100× euro-cents), November's missing Pension Investing feed (`175 → 0` rows), and Jan–Nov 2026 target alignment (excluding December's target row so YTD achievement wasn't understated).
- **Commercial & Compliance Verification:** Manually cross-checked the **42 GDPR opt-out breaches** (0 conversions), desktop Web vs. Mobile onboarding cliff (`22.4%` vs. `~75%`), `4/37` unhappy-vs-Sept-outflow overlap, the prompt-injection payload embedded in `APT-00483` (`CUS-00635`), and the 114 Cancelled/Rescheduled appointments that still carried meeting notes.
- **End-to-End Failure-Mode Walkthrough:** Verified all **35 automated pytest checks** (including the 2,000-customer sweep and adversarial LLM outputs) and manually tested the live UI/API locks on `CUS-01351` (HTTP 403 Email block on `Consent=N` even after approval), `CUS-00635` (prompt injection stripped, score held at 44, Team Lead lock), and `CUS-00035` (live balance override recalculation).
