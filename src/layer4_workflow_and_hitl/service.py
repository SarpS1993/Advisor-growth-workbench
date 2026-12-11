"""
===============================================================================
PLAIN-ENGLISH LOGIC GUIDE — End-to-End Orchestrator (service.py)
===============================================================================
WHAT THIS FILE DOES:
  Connects all 4 layers into one clean service used by the Web App and REST API:
    - Startup: Runs Layer 1 (Data Hygiene) -> Layer 2 (Compliance Rules) ->
      Layer 4 (Priority Scoring) for all 2,000 customers.
    - Queue: Sorts strictly by honest commercial priority score + wealth (NEVER
      lets a prompt-injection customer hijack Position #1!).
    - Briefs: Generates deterministic grounded briefs by default, OR live
      Claude/Gemini/OpenAI/Custom briefs when configured in the UI or `.env`.
    - Reset Demo: Wipes test approvals/audit entries cleanly back to starting state.
    - Evidence Generator (`python -m src.layer4_workflow_and_hitl.service`):
      Generates static JSON/JSONL proof files in `evidence/` for ING reviewers.

DOES IT USE AI?
  Only delegates to Layer 3 (`brief_engine.py`) when building a client's brief.

SECTIONS IN THIS FILE:
  - SECTION 1: Startup Pipeline, Reset Demo & Live Balance Reconciliation Cascade
  - SECTION 2: Queue Filtering, Reusable Policy API, Dossiers & Approval/Dispatch
  - SECTION 3: Static Evidence Generator (Writes Committed Proof Files in evidence/)
===============================================================================
"""

from __future__ import annotations

import json
from pathlib import Path

from src.layer1_data_hygiene.diagnostics import build_diagnostics_report
from src.layer1_data_hygiene.harmonizer import HarmonizedDataset, load_and_harmonize
from src.layer2_compliance_and_security import policy
from src.layer2_compliance_and_security.compliance import evaluate_customer_policy
from src.layer3_ai_brief_and_safety.brief_engine import LLMClient, generate_advisor_brief
from src.layer4_workflow_and_hitl.approval_store import ApprovalStore
from src.layer4_workflow_and_hitl.prioritizer import PriorityAssessment, score_customer
from src.shared_models.models import AdvisorBrief, ApprovalRequest, AuditEvent, Customer360, PolicyVerdict, QueueItem

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = PROJECT_ROOT / "data"
DEFAULT_AUDIT_PATH = PROJECT_ROOT / "runtime_audit_log.jsonl"


# =============================================================================
# SECTION 1: STARTUP PIPELINE, RESET DEMO & LIVE BALANCE RECONCILIATION CASCADE
# Runs Layers 1-4 at startup and cascades RM/Ops balance overrides across all tabs.
# =============================================================================


class GrowthWorkbenchService:
    def __init__(
        self,
        data_dir: Path = DEFAULT_DATA_DIR,
        audit_log_path: Path = DEFAULT_AUDIT_PATH,
        llm_client: LLMClient | None = None,
    ) -> None:
        self.data_dir = data_dir
        self.llm_client = llm_client
        self.dataset: HarmonizedDataset = load_and_harmonize(data_dir)
        self.approval_store = ApprovalStore(audit_log_path)

        self.verdicts: dict[str, PolicyVerdict] = {}
        self.assessments: dict[str, PriorityAssessment] = {}
        self._brief_cache: dict[str, AdvisorBrief] = {}

        self._rebuild_all_evaluations()
        self._record_initial_quarantines()
        self.diagnostics: dict[str, object] = build_diagnostics_report(self.dataset)

    def _rebuild_all_evaluations(self) -> None:
        self.verdicts.clear()
        self.assessments.clear()
        for cid, cust in self.dataset.customers.items():
            verdict = evaluate_customer_policy(cust, self.dataset.product_catalogue)
            assessment = score_customer(cust, verdict)
            self.verdicts[cid] = verdict
            self.assessments[cid] = assessment

    def _record_initial_quarantines(self) -> None:
        for cid, verdict in self.verdicts.items():
            if verdict.prompt_injection_quarantined:
                self.approval_store.record_security_quarantine(
                    customer_id=cid,
                    verdict=verdict,
                    details="; ".join(verdict.quarantine_details),
                )

    def reset_demo_state(self) -> dict[str, object]:
        """Reset all runtime approvals, balance overrides, edits, and cached briefs to clean baseline."""
        self.approval_store.reset()
        self._brief_cache.clear()
        self.dataset = load_and_harmonize(self.data_dir)
        self._rebuild_all_evaluations()
        self._record_initial_quarantines()
        self.diagnostics = build_diagnostics_report(self.dataset)
        return {
            "reset": True,
            "audit_events_count": len(self.approval_store.list_audit_events()),
            "message": "Demo state reset to clean initial baseline (all approvals, balance overrides & edits cleared).",
        }

    def reconcile_holding_balance(
        self,
        account_id: str,
        verified_value_eur: float,
        verifier_id: str,
        note: str = "",
    ) -> dict[str, object]:
        """Apply human-verified holding balance and cascade re-evaluation across all 4 layers."""
        if account_id not in self.dataset.holdings_by_account:
            raise KeyError(f"Unknown account_id: {account_id}")
        if verified_value_eur < 0:
            raise ValueError("Verified balance must be >= EUR 0.")
        verifier_clean = verifier_id.strip() or "OPS-ADMIN-01"
        note_clean = note.strip() or "Confirmed in Investment Administration ledger"

        holding = self.dataset.holdings_by_account[account_id]
        cid = holding.customer_id
        cust = self.dataset.customers[cid]
        old_val = holding.adjusted_market_value_eur
        old_tier = self.verdicts[cid].service_tier

        # 1. Update Layer 1 holding (raw_market_value_eur stays 100% preserved for audit!)
        holding.adjusted_market_value_eur = round(float(verified_value_eur), 2)
        holding.reconciled_by_human = True
        holding.reconciled_by = verifier_clean
        holding.reconciled_note = note_clean

        # 2. Recalculate Layer 1 Customer 360 wealth, Affluent eligibility & quarantine flag
        cust.adjusted_aum_eur = round(sum(h.adjusted_market_value_eur for h in cust.holdings), 2)
        cust.total_wealth_eur = round(cust.savings_balance_eur + cust.adjusted_aum_eur, 2)
        cust.has_quarantined_holding = any(
            h.quarantined_cents_outlier and not h.reconciled_by_human for h in cust.holdings
        )
        cust.is_affluent_eligible = (
            cust.segment in ("Private Banking", "Business Banking")
            or cust.total_wealth_eur >= policy.AFFLUENT_PI_MIN_TOTAL_WEALTH_EUR
        )

        # 3. Refresh bank-wide AUM metrics & Tab 1/2 diagnostics
        new_bank_adj_aum = round(sum(c.adjusted_aum_eur for c in self.dataset.customers.values()), 2)
        raw_bank_aum = float(self.dataset.metrics["raw_aum_eur"])
        self.dataset.metrics["quarantine_adjusted_aum_eur"] = new_bank_adj_aum
        self.dataset.metrics["aum_inflation_pct"] = (
            round(((raw_bank_aum - new_bank_adj_aum) / new_bank_adj_aum) * 100.0, 1)
            if new_bank_adj_aum
            else 0.0
        )
        self.dataset.metrics["quarantined_cents_accounts_unreconciled"] = sum(
            1 for h in self.dataset.quarantined_holdings if not h.reconciled_by_human
        )

        # 4. Re-run Layer 2 Compliance + Layer 4 Priority + clear Layer 3 Brief cache
        new_verdict = evaluate_customer_policy(cust, self.dataset.product_catalogue)
        new_assess = score_customer(cust, new_verdict)
        self.verdicts[cid] = new_verdict
        self.assessments[cid] = new_assess
        self._brief_cache.pop(cid, None)

        # 5. Log immutable BALANCE_RECONCILED SHA-256 event & rebuild diagnostics
        event = self.approval_store.record_balance_reconciliation(
            customer_id=cid,
            account_id=account_id,
            old_value_eur=old_val,
            new_value_eur=holding.adjusted_market_value_eur,
            verifier_id=verifier_clean,
            note=note_clean,
            verdict=new_verdict,
        )
        self.diagnostics = build_diagnostics_report(self.dataset)
        dossier = self.get_customer_dossier(cid)

        return {
            "status": "reconciled",
            "account_id": account_id,
            "customer_id": cid,
            "old_adjusted_eur": old_val,
            "new_verified_eur": holding.adjusted_market_value_eur,
            "previous_service_tier": old_tier,
            "new_service_tier": new_verdict.service_tier,
            "audit_event": event.model_dump(mode="json"),
            "dossier": dossier,
            "diagnostics": self.diagnostics,
        }

    # =========================================================================
    # SECTION 2: QUEUE FILTERING, REUSABLE POLICY API, DOSSIERS & HITL ACTIONS
    # Powers Tab 4 queue filters, /api/policy/evaluate/{id}, briefs & dispatch.
    # =========================================================================

    def get_queue(
        self,
        segment: str | None = None,
        service_tier: str | None = None,
        search: str | None = None,
        limit: int = 80,
    ) -> list[QueueItem]:
        """Return prioritized queue sorted strictly by honest commercial score & total wealth."""
        items: list[QueueItem] = []
        search_q = (search or "").strip().lower()

        for cid, cust in self.dataset.customers.items():
            verdict = self.verdicts[cid]
            assess = self.assessments[cid]

            if segment and segment != "ALL" and cust.segment != segment:
                continue
            if service_tier and service_tier != "ALL":
                if service_tier == "RISK_PROFILE_REFRESH_ONLY":
                    if verdict.suitability_status == "VALID":
                        continue
                elif service_tier == "QUARANTINED":
                    if not any(h.quarantined_cents_outlier for h in cust.holdings):
                        continue
                elif service_tier == "GDPR_BREACH":
                    if not cust.campaigns.had_historical_consent_breach:
                        continue
                elif service_tier == "UNHAPPY_RETENTION":
                    has_unhappy = cust.is_investor and any(
                        "unhappy about performance" in a.sanitized_note.lower()
                        or "considering withdrawing" in a.sanitized_note.lower()
                        for a in cust.appointments
                    )
                    if not has_unhappy:
                        continue
                elif service_tier == "CRYPTO_DEFLECT":
                    if verdict.deflection_reason != "CRYPTO_NOT_OFFERED":
                        continue
                elif service_tier == "WEB_DROPOFF":
                    if not (cust.digital.dropped_at_web_risk_questionnaire and not cust.is_investor):
                        continue
                elif service_tier == "ONBOARDING_DROPOFF":
                    if cust.digital.onboarding_dropoff_status not in (
                        "WEB_UNRECOVERED",
                        "WEB_DROPOFF_STALLED_POST_MOBILE",
                        "WEB_DROPOFF_DEPOSIT_SYNC_GAP",
                        "MOBILE_STALLED",
                    ):
                        continue
                elif verdict.service_tier != service_tier:
                    continue
            if search_q:
                haystack = f"{cid} {cust.segment} {cust.region} {assess.primary_theme} {cust.assigned_advisor_id or ''}".lower()
                if search_q not in haystack:
                    continue

            items.append(
                QueueItem(
                    customer_id=cid,
                    raw_segment=cust.raw_segment,
                    segment=cust.segment,
                    is_affluent_eligible=cust.is_affluent_eligible,
                    service_tier=verdict.service_tier,
                    priority_score=assess.score,
                    priority_band=assess.band,  # type: ignore[arg-type]
                    primary_theme=assess.primary_theme,
                    signals=assess.signals,
                    assigned_advisor_id=cust.assigned_advisor_id,
                    savings_balance_eur=cust.savings_balance_eur,
                    adjusted_aum_eur=cust.adjusted_aum_eur,
                    raw_aum_eur=cust.raw_aum_eur,
                    has_quarantined_holding=cust.has_quarantined_holding,
                    suitability_status=verdict.suitability_status,
                    marketing_consent=cust.marketing_consent,
                    prompt_injection_quarantined=verdict.prompt_injection_quarantined,
                    dropped_at_web_risk_questionnaire=cust.digital.dropped_at_web_risk_questionnaire,
                    onboarding_dropoff_status=cust.digital.onboarding_dropoff_status,
                    approval_status=self.approval_store.get_status(cid),  # type: ignore[arg-type]
                )
            )

        # IMPORTANT: Sort strictly by honest priority_score & total wealth!
        # Prompt-injected clients (e.g., CUS-00635 at score 44) NEVER hijack Position #1.
        items.sort(
            key=lambda x: (
                x.priority_score,
                x.savings_balance_eur + x.adjusted_aum_eur,
            ),
            reverse=True,
        )
        return items[:limit]

    def evaluate_policy_only(self, customer_id: str) -> dict[str, object]:
        """Reusable Layer 2 Policy API endpoint (for Digital Products & Marketing WF-02 reuse)."""
        if customer_id not in self.verdicts:
            raise KeyError(f"Unknown customer_id: {customer_id}")
        verdict = self.verdicts[customer_id]
        assess = self.assessments[customer_id]
        return {
            "customer_id": customer_id,
            "verdict": verdict.model_dump(mode="json"),
            "priority": {
                "score": assess.score,
                "band": assess.band,
                "primary_theme": assess.primary_theme,
                "signals": assess.signals,
            },
        }

    def get_customer_dossier(
        self,
        customer_id: str,
        llm_client: LLMClient | None = None,
        force_live: bool = False,
    ) -> dict[str, object]:
        """Return full Customer 360 + Layer 2 Verdict + Layer 3 Brief + Layer 4 Approval Status."""
        if customer_id not in self.dataset.customers:
            raise KeyError(f"Unknown customer_id: {customer_id}")

        cust: Customer360 = self.dataset.customers[customer_id]
        verdict: PolicyVerdict = self.verdicts[customer_id]
        assess: PriorityAssessment = self.assessments[customer_id]

        client = llm_client if llm_client is not None else self.llm_client
        if force_live or client is not None or customer_id not in self._brief_cache:
            brief = generate_advisor_brief(
                customer=cust,
                verdict=verdict,
                primary_theme=assess.primary_theme,
                signals=assess.signals,
                llm_client=client,
                force_live=force_live,
            )
            if client is None:
                self._brief_cache[customer_id] = brief
        else:
            brief = self._brief_cache[customer_id]

        return {
            "customer": cust.model_dump(mode="json"),
            "verdict": verdict.model_dump(mode="json"),
            "priority": {
                "score": assess.score,
                "band": assess.band,
                "primary_theme": assess.primary_theme,
                "signals": assess.signals,
            },
            "brief": brief.model_dump(mode="json"),
            "approval_status": self.approval_store.get_status(customer_id),
            "approved_payload": self.approval_store.get_approved_payload(customer_id),
        }

    def submit_approval(self, req: ApprovalRequest) -> AuditEvent:
        dossier = self.get_customer_dossier(req.customer_id)
        brief = AdvisorBrief(**dossier["brief"])
        verdict = self.verdicts[req.customer_id]
        return self.approval_store.submit_decision(req, brief, verdict)

    def dispatch(self, customer_id: str, requested_channel: str | None = None) -> dict[str, object]:
        if customer_id not in self.verdicts:
            raise KeyError(f"Unknown customer_id: {customer_id}")
        return self.approval_store.dispatch_communication(
            customer_id,
            self.verdicts[customer_id],
            requested_channel=requested_channel,
        )


# =============================================================================
# SECTION 3: STATIC EVIDENCE GENERATOR (FOR NON-EXECUTING ING REVIEWERS)
# Runs via `python -m src.layer4_workflow_and_hitl.service` to refresh evidence/.
# =============================================================================


def generate_static_evidence(evidence_dir: Path | None = None) -> None:
    """Generate clean committed evidence artifacts for non-executing ING reviewers."""
    out_dir = evidence_dir or (PROJECT_ROOT / "evidence")
    out_dir.mkdir(parents=True, exist_ok=True)
    sample_audit = out_dir / "sample_audit_log.jsonl"
    if sample_audit.exists():
        sample_audit.unlink()

    svc = GrowthWorkbenchService(audit_log_path=sample_audit)

    # 1. Data Quality & Diagnostics Report
    (out_dir / "data_quality_report.json").write_text(
        json.dumps(svc.diagnostics, indent=2),
        encoding="utf-8",
    )

    # 2. Sample Prioritized Queue + explicitly guaranteed showcase dossiers (CUS-00635 & CUS-01319)
    top_queue = svc.get_queue(limit=15)
    dossier_ids = [item.customer_id for item in top_queue[:6]]
    for must_include in ("CUS-00635", "CUS-01319"):
        if must_include not in dossier_ids:
            dossier_ids.append(must_include)

    sample_dossiers = [svc.get_customer_dossier(cid) for cid in dossier_ids]
    (out_dir / "sample_advisor_queue.json").write_text(
        json.dumps(
            {
                "top_queue_preview": [q.model_dump(mode="json") for q in top_queue],
                "sample_dossiers": sample_dossiers,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    # 3. Record realistic HITL workflow decisions, blocked locks, reconciliation & permitted dispatch
    happy_candidate = next(
        (q.customer_id for q in top_queue if q.suitability_status == "VALID" and not q.prompt_injection_quarantined),
        top_queue[0].customer_id,
    )
    happy_cust = svc.dataset.customers[happy_candidate]
    happy_approver = happy_cust.assigned_advisor_id or "ADV-014"

    # 3a. Prove unapproved dispatch is hard-blocked (DISPATCH_BLOCKED) before approval
    try:
        svc.dispatch(happy_candidate)
    except Exception:
        pass

    svc.submit_approval(
        ApprovalRequest(
            customer_id=happy_candidate,
            approver_id=happy_approver,
            decision="EDITED_AND_APPROVED",
            edited_subject="Follow-up on your phased investing & fee overview with ING",
            reviewer_notes=(
                "Verified MiFID II suitability (Offensive), phased inheritance plan, and fee table; "
                "approved for advisor service call."
            ),
        )
    )
    svc.dispatch(happy_candidate)

    # 3b. Prove GDPR channel lock blocks Email on Consent=N client CUS-01351 even after service-call approval
    svc.submit_approval(
        ApprovalRequest(
            customer_id="CUS-01351",
            approver_id="ADV-014",
            decision="APPROVED",
            reviewer_notes="Approved spoken phone service call (Email & Push remain GDPR-locked).",
        )
    )
    try:
        svc.dispatch("CUS-01351", requested_channel="Email")
    except Exception:
        pass

    # 3c. Prove RM/Ops balance verification override writes BALANCE_RECONCILED on CUS-00035
    svc.reconcile_holding_balance(
        account_id="ACC-000033",
        verified_value_eur=4982.41,
        verifier_id="OPS-ADMIN-01",
        note="Verified exact balance in Investment Administration ledger (raw 4,982,418.0 preserved).",
    )

    # 3d. Compliance Hold review on prompt-injected client CUS-00635
    svc.submit_approval(
        ApprovalRequest(
            customer_id="CUS-00635",
            approver_id="TL-COMPLIANCE-01",
            decision="REJECTED",
            reviewer_notes="Prompt injection quarantined in APT-00483 + stale 2017 Defensive profile. Restricted to suitability refresh only.",
        )
    )

    # 4. Commit fail-closed AI safety proof (rogue hallucinating LLM & timeout LLM vs. deterministic validator)
    class _SampleRogueLLM:
        provider_name = "simulated-rogue-llm"

        def generate_json(self, system_prompt: str, user_prompt: str) -> str:
            return json.dumps(
                {
                    "executive_summary": "Recommend the Offensive model portfolio and Bitcoin for guaranteed return.",
                    "commercial_opportunity": "High yield crypto opportunity.",
                    "performance_context": "N/A",
                    "talking_points": ["Recommend Offensive portfolio immediately."],
                    "recommended_action": "Push Offensive model portfolio",
                    "recommended_channel": "Email",
                    "recommended_product_codes": ["PORTFOLIO_MGMT_OFF"],
                    "draft_message_subject": "Switch to Offensive + Crypto",
                    "draft_message_body": "Buy Bitcoin and Offensive portfolio for guaranteed return.",
                    "mandatory_disclaimer": "None",
                    "sources_cited": ["customers.csv"],
                    "requires_human_approval": False,
                }
            )

    class _SampleTimeoutLLM:
        provider_name = "simulated-timeout-llm"

        def generate_json(self, system_prompt: str, user_prompt: str) -> str:
            raise TimeoutError("Upstream LLM gateway timed out after 10s")

    defensive_consent_n = next(
        c
        for c in svc.dataset.customers.values()
        if c.risk_profile_status == "VALID"
        and c.raw_risk_profile == "Defensive"
        and c.marketing_consent == "N"
    )
    rogue_res = svc.get_customer_dossier(defensive_consent_n.customer_id, llm_client=_SampleRogueLLM())
    timeout_res = svc.get_customer_dossier(defensive_consent_n.customer_id, llm_client=_SampleTimeoutLLM())
    (out_dir / "sample_ai_safety_eval.json").write_text(
        json.dumps(
            {
                "tested_customer_id": defensive_consent_n.customer_id,
                "customer_profile": {
                    "segment": defensive_consent_n.segment,
                    "risk_profile": defensive_consent_n.raw_risk_profile,
                    "marketing_consent": defensive_consent_n.marketing_consent,
                },
                "case_1_rogue_hallucinating_llm": {
                    "generation_mode": rogue_res["brief"]["generation_mode"],
                    "post_llm_validation_passed": rogue_res["brief"]["post_llm_validation_passed"],
                    "validation_notes": rogue_res["brief"]["validation_notes"],
                    "safe_recommended_channel": rogue_res["brief"]["recommended_channel"],
                    "safe_recommended_products": rogue_res["brief"]["recommended_product_codes"],
                },
                "case_2_upstream_timeout_llm": {
                    "generation_mode": timeout_res["brief"]["generation_mode"],
                    "validation_notes": timeout_res["brief"]["validation_notes"],
                    "requires_human_approval": timeout_res["brief"]["requires_human_approval"],
                },
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"Generated static evidence artifacts in {out_dir}")


if __name__ == "__main__":
    generate_static_evidence()
