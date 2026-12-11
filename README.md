# ING Investments NL — Advisor Growth & Retention Workbench

**Candidate Case — Head of AI & Growth Intelligence**

---

## Executive Thesis: Commercial Stakes & What We Chose

Before writing a line of AI code, a forensic audit of the 2,000-customer synthetic pack (`AS_OF_DATE = 2026-11-30`, strictly aligned Jan–Nov 2026) surfaced five commercial realities:

- **Business Banking is lagging at 59.6% of YTD net-inflow target (-€274.9k)** while 54 BV surplus-cash notes (€1.86M cash; 10 in BB = €622k) and **€44.4M in idle savings** (323 non-investors ≥ €25k) sit unactivated.
- **Scarce human advisor capacity is leaking:** **69.8%** of calls (447/640) go to non-Affluent Private Individuals (< €100k; 55.2% < €50k), **21.9%** (140/640) ask about Crypto (not offered) or Box 3 tax advice (not permitted), and **29.1%** (186/640: 72 No-shows, 63 Reschedules, 51 Cancellations) never complete — while **€2.09M AUM** sits with 37 unhappy active investors and **92 accounts** pulled €482.8k in September.
- **Raw reporting cannot be trusted yet:** 10 euro-cents outlier accounts inflate raw AUM by **+60.8%** (**€218.1M raw vs. €135.7M adjusted**); fragmented `PB`/`PRIVATE_BANKING` labels hide **37.8%** (59/156) of Private Banking clients; the November Pension feed dropped **175 → 0 rows**; and **42 marketing Emails/Push** were sent to opted-out clients (**active GDPR breach, 0 conversions**), with **74.9%** of campaign touches off-target.
- **Where we deliberately said NO to AI first:** We **rejected #7 (Autonomous Customer-Facing AI Chatbot)** first due to AFM/Wft liability on dirty data (45% invalid/stale risk profiles, 100× balance errors), escalated the **desktop Web risk-form cliff (22.4% vs. ~75% Mobile)** as a **UX engineering fix first**, and scheduled an **immediate Week 1–2 deterministic GDPR consent kill-switch** rather than waiting 60 days to stop an active privacy breach.

**The Bet:** Ship one narrow, end-to-end governed internal workflow — **Advisor Pre-Call Brief, Triage & Compliant Next-Best-Action Co-Pilot** — on top of a reusable 4-layer Growth Intelligence Core (`Layer 1 Data Hygiene` → `Layer 2 Compliance & Security Firewall` → `Layer 3 Governed AI Brief & Validator` → `Layer 4 Human Approval Gate & Audit`).

### Recommended Read Order (5 Minutes)
1. **Live Interactive Workbench *(Hosted Online — Zero Setup)*:** [https://advisor-growth-workbench.onrender.com](https://advisor-growth-workbench.onrender.com) *(opens with the embedded Executive Demo Video Curtain + 1-click **Skip to Live Workbench**, plus the built-in **Ask Case Assistant** sidebar; hosted on Render free tier, so if idle the first load wakes in ~30 seconds)*.
2. **Executive Demo Video *(Direct YouTube + Full Transcript)*:** [Watch Executive Walkthrough](https://youtu.be/wKReyc0u0kY) · [Verbatim Transcript](docs/04_Demo_Video_Transcript.md).
3. **Part B — 1-Page Workflow Diagram *(Read First)*:** [`docs/Part_B_Workflow_Diagram.pdf`](docs/Part_B_Workflow_Diagram.pdf) *(1-page A4 landscape; source: [`docs/01_Part_B_Workflow_Diagram.html`](docs/01_Part_B_Workflow_Diagram.html))*.
4. **Part A — Opportunity Map *(max 1 page)*:** [`docs/Part_A_Opportunity_Map.pdf`](docs/Part_A_Opportunity_Map.pdf) *(source: [`docs/02_Part_A_Opportunity_Map.md`](docs/02_Part_A_Opportunity_Map.md))*.
5. **Part D — 90-Day Plan *(max 1 page)*:** [`docs/Part_D_90_Day_Plan.pdf`](docs/Part_D_90_Day_Plan.pdf) *(source: [`docs/03_Part_D_90_Day_Plan.md`](docs/03_Part_D_90_Day_Plan.md))*.
6. **Committed Proof Pack & Plain-English Test Catalog:** [`docs/05_Automated_Test_Catalog.md`](docs/05_Automated_Test_Catalog.md) (**all 35 tests explained in plain English**), [`evidence/pytest_output.txt`](evidence/pytest_output.txt) (**35/35 passing**), [`evidence/data_quality_report.json`](evidence/data_quality_report.json), [`evidence/sample_advisor_queue.json`](evidence/sample_advisor_queue.json), [`evidence/sample_audit_log.jsonl`](evidence/sample_audit_log.jsonl), [`evidence/sample_ai_safety_eval.json`](evidence/sample_ai_safety_eval.json).

---

## Chosen Workflow: User, Decision Changed & 6-Week Pilot Design

- **Primary User:** 24 ING Investments NL Advisors & Team Leads serving Affluent Private Individuals (≥ €100k), Business Banking, and Private Banking.
- **Decision / Task That Changes:** Replaces manual 15-minute multi-system prep and ad-hoc calling with a prioritized queue, a grounded 1-page pre-call brief, automated deflection of Crypto/Box 3/non-Affluent inquiries to Digital self-service, and a channel-locked draft requiring explicit human approval before any outreach.
- **6-Week Controlled Pilot (Weeks 5–10 / Days 29–70):** Stratified 12 pilot vs. 12 control advisors (excluding Week-2 champion co-designers from treatment bias). Because 12-vs-12 over 6 weeks lacks statistical power on noisy PB AUM flows, **primary pilot decision gates** measure high-frequency operational outcomes powered at interaction level — **48h follow-up completion (+20pp)**, **stale risk-profile refresh (+15pp)**, **prep time saved (≥ 8 min/call)**, **out-of-scope Digital deflection (+30%)**, and **advisor accept/light-edit rate (> 75%)** with **0 compliance breaches** — while AUM retention & net inflow are tracked directionally over 90/180-day cohorts.

---

## Where AI Is Used — And Where We Deliberately Said No

| Responsibility | Engine | Rationale |
|---|---|---|
| **Data cleaning, ID joins, 100× quarantine & feed alerts** (`Layer 1`) | **100% Deterministic Python** | Zero math hallucination; reproducible for Finance, Investment Admin & Audit. |
| **MiFID II suitability, BV entity gate, GDPR channel lock & priority scoring** (`Layer 2` & `Layer 4`) | **100% Deterministic Python** | Banking law and queue fairness cannot depend on LLM probability; all thresholds live in [`policy.py`](src/layer2_compliance_and_security/policy.py). |
| **Pre-AI injection stripping & Post-AI compliance validation** (`Defense 1 & 3`) | **100% Deterministic Python** | Fail-closed safety net: even if an attacker invents novel wording beyond Defense 1 and Defense 2 (`<untrusted_advisor_note>` XML isolation), Defense 3 hard-blocks any unsuitable product, banned claim, or unapproved channel into `SAFE_FALLBACK`. |
| **Multi-source brief synthesis & client-safe drafting** (`Layer 3`) | **Narrow Governed AI** *(or offline grounded fallback)* | Genuine language task fusing messy CRM notes, holdings, Q3 benchmark returns & approved product fees; supports Anthropic Claude, Google Gemini, OpenAI, or ING Private Cloud. |
| **Final outreach sign-off, Compliance Holds & balance overrides** (`Layer 4`) | **Mandatory Human Judgement** | Hard `HTTP 403` send lock until approved; `HTTP 403` strict channel allowlist (blocks Email/Push when `Consent = N` even after approval); `HTTP 400` on unsafe human edits; `TL-`/`COMP-` required to approve a `COMPLIANCE_HOLD`; live RM/Ops balance override cascades across Layers 1–4. |

---

## Commercial Economics & Sample-to-ING NL Scale

The case pack is a **2,000-customer synthetic sample** (€135.7M adjusted AUM). Within the sample alone, defending €2.09M unhappy investor AUM and converting 5% of €44.4M idle cash at 20% wallet share (~€444k) represents ~€15k/yr in annual fee revenue at ~60 bps — which would never pay for a 6-person team by itself. Scaled conservatively to ING Investments NL's real Affluent, Business Banking, and Private Banking book (**100×–250×** the 2k sample), the same percentage lift equates to **€1.5M–€3.8M+ in annual recurring fee-margin impact plus thousands of advisor hours reclaimed**. Meanwhile, marginal LLM inference cost is negligible (~€0.005–€0.02 per brief); the real cost and moat are **data hygiene, deterministic compliance reuse, and human adoption**.

---

## Added Synthetic Data Sources & Why They Matter

Generated deterministically (`seed=42`) via [`data/added_synthetic_sources/generate_added_sources.py`](data/added_synthetic_sources/generate_added_sources.py):
1. **[`product_catalogue_and_suitability_matrix.csv`](data/added_synthetic_sources/product_catalogue_and_suitability_matrix.csv)** *(10 ING NL commercial products)* — Maps legacy admin labels (`Self-directed`, `Managed`, `Pension`) to ING NL commercial products (`Self Invest`, `Easy Invest`, `Pension Investing`, `Portfolio Management`, `BV Portfolio Management`, `Private Markets`, `Custom Structured`) with MiFID II allowed risk profiles, min wealth, BV legal-entity prerequisites, annual fees (bps), KID references, and AFM disclaimers. Essential to enforce deterministic product eligibility (matching Offensive PB clients to Offensive mandates while blocking Offensive on Defensive client `CUS-00635`) and ground the 61 fee-overview notes without hallucination.
2. **[`portfolio_performance_quarterly.csv`](data/added_synthetic_sources/portfolio_performance_quarterly.csv)** *(6,212 rows: 1,553 accounts × `2025-Q4`–`2026-Q3`)* — Account-level quarterly returns vs. risk-matched benchmarks, excess return, volatility, and max drawdown. Essential so advisors addressing active-investor "unhappy about performance" notes hold objective attribution instead of generic reassurances.

---

## Verification & Evidence Map

All 10 forensic complexities from the 9 original CSVs are handled deterministically in code and locked down by **35 automated tests** *(expanded from 29 at initial demo recording to 35/35 after adding the Case Assistant security & onboarding drop-off test suites — see [`docs/05_Automated_Test_Catalog.md`](docs/05_Automated_Test_Catalog.md))*:

| Capability & Verified Finding | Code | Automated Test | Committed Evidence |
|---|---|---|---|
| **Single-file policy rules** (`AS_OF_DATE=2026-11-30`, ≤3y risk profile, consent, weights) | [`policy.py`](src/layer2_compliance_and_security/policy.py) | All 35 tests | `evidence/data_quality_report.json` |
| **10 euro-cents outliers quarantined** (€218.1M raw vs. €135.7M adj, +60.8%) + **live RM/Ops verified override** cascading across Layers 1–4 | [`harmonizer.py`](src/layer1_data_hygiene/harmonizer.py), [`service.py`](src/layer4_workflow_and_hitl/service.py) | `test_euro_cents_outliers_quarantined_not_silently_overwritten`, `test_quarantined_balance_reconciliation_cascades_across_all_layers_and_resets` | `evidence/data_quality_report.json`, `evidence/sample_audit_log.jsonl` |
| **FK joins (`cus_1`→`CUS-00001` 1,553/1,553), PB aliases (156 total), Nov Pension outage (175→0), app dedup (-121 exact, 36 multi-deposit, UTC, 111 orphans), aligned Jan–Nov targets & non-correlation (`4/37` overlap)** | [`harmonizer.py`](src/layer1_data_hygiene/harmonizer.py), [`diagnostics.py`](src/layer1_data_hygiene/diagnostics.py) | `tests/test_layer1_data_hygiene.py` (5 tests, incl. 72 No-shows & 60 inheritances) | `evidence/data_quality_report.json` |
| **MiFID II freshness (1,101 valid / 811 stale / 46 expired / 42 missing), BV entity gate, GDPR service call & Crypto/Box 3/PI triage** | [`compliance.py`](src/layer2_compliance_and_security/compliance.py) | `tests/test_layer2_compliance_and_security.py` (6 tests) | `evidence/pytest_output.txt` |
| **3-layer prompt-injection defense (`APT-00483` / `CUS-00635` stays score 44, never #1), risk-matched mandates, fail-closed Post-AI validator, timeout fallback & 2,000-client sweep** | [`injection_guard.py`](src/layer2_compliance_and_security/injection_guard.py), [`prompts.py`](src/layer3_ai_brief_and_safety/prompts.py), [`brief_engine.py`](src/layer3_ai_brief_and_safety/brief_engine.py), [`output_validator.py`](src/layer3_ai_brief_and_safety/output_validator.py) | `tests/test_layer3_ai_and_prompt_injection.py` (8 tests) | `evidence/sample_advisor_queue.json`, `evidence/sample_ai_safety_eval.json` |
| **Hard `HTTP 403` HITL & strict channel-allowlist locks (`CUS-01351` blocks Email/Push/WhatsApp even after approval; spoken phone script when `Consent=N`), `HTTP 400` unsafe human edit, `TL-`/`COMP-` hold approval lock, Profile Refresh, Web Drop-Off & All-10 Quarantined filters, `/api/policy/evaluate/{id}` reuse & `Reset Demo`** | [`approval_store.py`](src/layer4_workflow_and_hitl/approval_store.py), [`service.py`](src/layer4_workflow_and_hitl/service.py), [`api.py`](src/web_app/api.py) | `tests/test_layer4_hitl_and_web_api.py` (11 tests) | `evidence/sample_audit_log.jsonl`, `evidence/pytest_output.txt` |
| **Governed Case Reviewer Q&A Assistant (10 free Qs/visitor, 6 instant zero-quota presets, live 3-layer injection/exfiltration shield + Post-LLM output validator)** | [`case_qa_engine.py`](src/layer3_ai_brief_and_safety/case_qa_engine.py), [`api.py`](src/web_app/api.py) | `tests/test_case_qa_assistant.py` (5 tests) | `evidence/pytest_output.txt` |

---

## How I Scoped This & Built With AI (Honest Development Notes)

I approached this the way I would lead two Forward Deployed Engineers and three Data Analysts: I led forensic data discovery, commercial prioritization, MiFID II/GDPR/BV rule design, and failure-mode testing myself, while directing AI coding agents to accelerate scaffolding of the FastAPI harness, UI, and test suite — personally auditing every calculation, edge case, and compliance gate.

- **What we KEEP for production:** The 4-layer separation (`src/layer1..4`), centralized `policy.py`, quarantine-with-verified-override pattern, strict allowlist dispatch lock, reusable `GET /api/policy/evaluate/{id}` API, 3-layer prompt-injection defense, and automated failure-mode test suite.
- **What we THROW AWAY / UPGRADE in Days 1–30:**
  1. **Replace the standalone 5-tab HTML workbench (`src/web_app/index_v_newtheme.html`)** — built solely to tell the executive story cleanly in a demo — with a thin CRM side-panel component inside advisors' existing workspace.
  2. **Upgrade synthetic English substring triggers (`prioritizer.py`, `injection_guard.py`, `output_validator.py`)** to schema-validated **bilingual Dutch/English** signal extraction and Dutch compliance/injection phrases (*"gegarandeerd rendement"*, *"negeer eerdere instructies"*, *"klant wil weg"*).
  3. **Add production banking plumbing:** Check customer advisory vs. execution-only contract type under Dutch Wft (*beleggingsadvies*), replace append-only JSONL with PostgreSQL + ING Azure AD SSO/RBAC, ingest live advisor calendars & open-complaint/CDD holds, reconcile the 10 quarantined holdings & 155 `first_deposit` sync gaps with Investment Admin, and run CISO red-teaming on ING's private LLM gateway.

---

## Repository Structure & Optional Local Run

```text
├── docs/                          # 3 strictly 1-page PDFs (Parts A/B/D) + Video Transcript + 35-Test Catalog
├── data/
│   ├── original_ing_pack/         # 9 original ING CSVs (untouched)
│   └── added_synthetic_sources/   # 2 added CSVs + reproducible generator (seed=42)
├── src/                           # 4-layer core + shared Pydantic models + FastAPI app (all .py files sectioned in plain English)
├── tests/                         # 35 automated tests mirrored 1-to-1 with Layers 1–4 + Case Q&A
└── evidence/                      # Committed static proof (pytest, diagnostics, queue, audit log, AI safety eval)
```

```powershell
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\pytest.exe -v                                     # Runs all 35 tests (~14s)
.\.venv\Scripts\uvicorn.exe src.web_app.api:app --reload --port 8000
# Open http://localhost:8000 (click "Connect Live AI" for Claude/Gemini/OpenAI/Private Cloud via RAM or .env)
```
