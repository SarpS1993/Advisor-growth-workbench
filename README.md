# ING Investments NL — Advisor Growth & Retention Workbench

**Candidate:** Sarp Sulun · **Role:** Head of AI & Growth Intelligence · **Snapshot:** `AS_OF_DATE = 2026-11-30` (Jan–Nov 2026 aligned)
**Live Prototype:** [https://advisor-growth-workbench.onrender.com](https://advisor-growth-workbench.onrender.com) · **Demo Video:** [https://youtu.be/wKReyc0u0kY](https://youtu.be/wKReyc0u0kY) · **GitHub:** [SarpS1993/Advisor-growth-workbench](https://github.com/SarpS1993/Advisor-growth-workbench)
**Time Spent:** **6 hours total** (~5 hours forensic data audit, rule/control design, core 4-layer prototype & automated tests + ~1 hour UI polish & narrated demo video production utilizing AI voice cloning).

---

## 1. Problem & Commercial Stakes
Forensic audit of the 2,000-customer synthetic ING Investments NL pack exposed four urgent commercial and control gaps:
- **Commercial Lag & Unactivated Liquidity:** Business Banking sits at **59.6% of YTD net-inflow target (-€274.9k)** while 54 BV surplus-cash notes (€1.86M cash; 10 in BB = €622k) and **€44.4M in idle savings** (323 non-investors ≥€25k) sit unactivated.
- **Advisor Capacity Leakage & Churn Risk:** **69.8%** of advisor calls (447/640) go to non-Affluent Private Individuals (<€100k; 55.2% <€50k), **21.9%** (140/640) ask about Crypto (not offered) or Box 3 tax advice (out of scope), and **29.1%** (186/640) never complete — while **€2.09M AUM** sits with 37 unhappy active investors and 92 accounts withdrew €482.8k in September (only **4/37 = 10.8% overlap**, so both signals are tracked independently).
- **Severe Data & Compliance Failures:** 10 euro-cents outlier accounts inflate raw AUM by **+60.8%** (**€218.1M raw vs. €135.7M quarantine-adjusted**); broken IDs (`cus_1` vs. `CUS-00001`) broke all 1,553 holdings joins; fragmented `PB`/`PRIVATE_BANKING` labels hid **37.8%** (59/156) of Private Banking clients; the November Pension feed dropped **175 → 0 rows**; **45%** (899/2,000) have missing/expired/stale (>3y) MiFID II risk profiles; **42 Email/Push messages breached GDPR opt-outs** (0 conversions); **74.9%** of campaign touches missed their target segment; desktop Web onboarding completes at **22.4% vs. ~75% Mobile**; and CRM note `APT-00483` (`CUS-00635`) contains an embedded prompt-injection attack.
- **Where We Said NO to AI First:** Rejected Workflow #7 (Autonomous Customer-Facing Retail Chatbot) due to AFM/Wft liability on dirty data; escalated the desktop Web drop-off as a **UX engineering fix first**; scheduled an immediate **Week 1–2 deterministic GDPR kill-switch**.

## 2. Primary User, Core Requirements & Success Measure
- **Primary User:** 24 ING Investments NL Advisors & Team Leads serving Affluent Private Individuals (≥€100k), Business Banking, and Private Banking.
- **Functional & Governance Requirements:** (1) Clean and reconcile multi-system customer data without silently mutating ledger balances; (2) enforce deterministic MiFID II ≤3y suitability, Dutch BV legal-entity gates, and strict GDPR channel allowlists (`HTTP 403` send lock); (3) strip and isolate prompt injections (`APT-00483`); (4) synthesize concise pre-call briefs with benchmark attribution & fee grounding (`2 added synthetic CSVs`); (5) enforce mandatory Human-in-the-Loop approval (`TL-`/`COMP-` on holds) with immutable SHA-256 audit logging; (6) expose a reusable Policy API (`GET /api/policy/evaluate/{id}`) for Digital & Marketing reuse.
- **Success Measure (6-Week Controlled Pilot, Weeks 5–10 — 12 Pilot vs. 12 Control Advisors):** Powered interaction-level go/no-go gates: **48h follow-up completion (+20pp)**, **stale risk-profile refresh (+15pp)**, **advisor prep time saved (≥8 min/call)**, **out-of-scope Digital deflection (+30%)**, **advisor accept/light-edit rate (>75%)**, and **strictly 0 MiFID/GDPR breaches (100% HITL sign-off)** — with AUM retention and net inflows tracked directionally over 90/180-day cohorts. *(Scaled 100×–250× from the 2k sample to ING NL's full book = **€1.5M–€3.8M+** annual recurring fee impact vs. ~€0.005–€0.02 marginal LLM cost/brief.)*

## 3. Architecture (Shared 4-Layer Growth Intelligence Core)
| Layer | Engine | Core Responsibility & Key Files |
|---|---|---|
| **Layer 1: Data Hygiene** | **100% Deterministic Python** | Normalizes IDs (`1,553/1,553`), unifies PB aliases (`156`), quarantines 10 euro-cents outliers with live RM/Ops verified override, flags Nov Pension outage & app duplicates (`harmonizer.py`, `diagnostics.py`). |
| **Layer 2: Compliance & Security** | **100% Deterministic Python** | Single-file rulebook (`policy.py`), Defense Layer 1 pre-AI injection guard (`injection_guard.py`), ≤3y MiFID II freshness, BV entity gate, GDPR channel allowlist & deflection (`compliance.py`). |
| **Layer 3: Governed AI Synthesis** | **Narrow AI + Deterministic Validator** | Fuses notes, holdings, Q3 benchmarks & product fees into a 1-page brief & compliant draft using Defense Layer 2 XML note sandboxing (`prompts.py`) + Defense Layer 3 fail-closed post-AI validator (`output_validator.py`, `brief_engine.py`). Supports Claude, Gemini, OpenAI, Private Cloud, or offline grounded fallback. |
| **Layer 4: HITL Gate & Audit** | **Deterministic Gate + Human Judgement** | Transparent additive priority scoring (`prioritizer.py`), hard `HTTP 403` unapproved & channel-allowlist send locks, `HTTP 400` unsafe-edit rejection, `TL-`/`COMP-` hold lock & SHA-256 JSONL audit log (`approval_store.py`, `service.py`, `api.py`). |

## 4. How to Run It Locally (or Online)
- **Hosted Online (Zero Setup):** Open [https://advisor-growth-workbench.onrender.com](https://advisor-growth-workbench.onrender.com) *(Render free tier wakes in ~30s if idle)*.
- **Local Run (Python 3.11+ — runs 100% offline by default; optional Live AI via UI modal or `.env`):**
```powershell
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\pytest.exe -v                                     # Runs all 35 automated tests (~12s)
.\.venv\Scripts\uvicorn.exe src.web_app.api:app --reload --port 8000
# Open http://localhost:8000 (test CUS-00553 top priority, CUS-00635 injection hold, CUS-01351 GDPR 403 lock, CUS-00035 balance override)
```

## 5. Honest Limitations & What Changes for Production (Days 1–30)
- **Keep:** 4-layer separation (`src/layer1..4`), centralized `policy.py`, quarantine-with-verified-override ledger, strict `HTTP 403` channel-allowlist & HITL locks, reusable `GET /api/policy/evaluate/{id}` API, 3-layer injection defense, and the 35-test failure-mode suite.
- **Replace / Upgrade in Days 1–30:** (1) Replace the standalone 5-tab demo HTML UI (`index_v_newtheme.html`) with a thin CRM side-panel inside advisors' existing workspace; (2) upgrade English substring triggers to schema-validated **bilingual Dutch/English** extraction (e.g., *"gegarandeerd rendement"*, *"negeer eerdere instructies"*); (3) replace local JSONL with PostgreSQL + ING Azure AD SSO/RBAC, check Dutch Wft advisory vs. execution-only contracts, connect live advisor calendars & CDD/complaint holds, reconcile the 10 quarantined holdings & 155 `first_deposit` sync gaps with Investment Admin, and run CISO red-teaming on ING's private LLM gateway.
