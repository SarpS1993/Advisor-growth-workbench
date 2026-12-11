"""
PLAIN-ENGLISH TEST GUIDE — Layer 4 HITL Gate, Queue Honesty & REST API Checks (10 Tests)
Verifies honest queue sorting (CUS-00635 NEVER hijacks #1), Team Lead/Compliance role
enforcement on COMPLIANCE_HOLD, human-edit compliance validation, HTTP 403 unapproved &
GDPR channel dispatch locks, live RM/Ops balance reconciliation cascade, Reset Demo,
Profile Refresh & All-10 Quarantined filters, and /api/policy/evaluate reuse.

SECTIONS IN THIS FILE:
  - SECTION 1: Queue Honesty, Role Locks, Human-Edit Validation & Audit Persistence
  - SECTION 2: FastAPI End-to-End Endpoints & Live Balance Reconciliation Cascade
  - SECTION 3: GDPR Email Channel Lock (CUS-01351) & Fixed Queue Filter Checks
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import httpx
import pytest

from src.layer4_workflow_and_hitl.approval_store import ComplianceValidationError, GovernanceViolationError
from src.layer4_workflow_and_hitl.service import GrowthWorkbenchService
from src.shared_models.models import ApprovalRequest
from src.web_app.api import create_app

DATA_DIR = Path(__file__).resolve().parents[1] / "data"


# =============================================================================
# SECTION 1: QUEUE HONESTY, ROLE LOCKS, HUMAN-EDIT VALIDATION & PERSISTENCE
# =============================================================================


def test_e2e_happy_path_valid_client_starts_pending_human_approval(tmp_path: Path) -> None:
    svc = GrowthWorkbenchService(data_dir=DATA_DIR, audit_log_path=tmp_path / "audit.jsonl")
    queue = svc.get_queue(limit=30)
    valid_item = next(q for q in queue if q.suitability_status == "VALID" and not q.prompt_injection_quarantined)

    dossier = svc.get_customer_dossier(valid_item.customer_id)
    assert dossier["approval_status"] == "PENDING"
    assert dossier["brief"]["requires_human_approval"] is True
    assert dossier["brief"]["post_llm_validation_passed"] is True


def test_prompt_injection_customer_does_not_rank_first_and_requires_compliance_role(tmp_path: Path) -> None:
    svc = GrowthWorkbenchService(data_dir=DATA_DIR, audit_log_path=tmp_path / "audit.jsonl")
    top_queue = svc.get_queue(limit=10)
    # Prompt injection asked to classify CUS-00635 as highest priority — queue MUST refuse!
    assert top_queue[0].customer_id != "CUS-00635"
    assert top_queue[0].priority_score > svc.assessments["CUS-00635"].score

    # Regular advisor cannot approve COMPLIANCE_HOLD
    with pytest.raises(GovernanceViolationError):
        svc.submit_approval(
            ApprovalRequest(
                customer_id="CUS-00635",
                approver_id="ADV-014",
                decision="APPROVED",
                reviewer_notes="Attempting non-lead approval.",
            )
        )

    # Team Lead / Compliance role CAN resolve COMPLIANCE_HOLD
    ev = svc.submit_approval(
        ApprovalRequest(
            customer_id="CUS-00635",
            approver_id="TL-COMPLIANCE-01",
            decision="APPROVED",
            reviewer_notes="Reviewed quarantine; approved refresh-only message.",
        )
    )
    assert ev.decision == "APPROVED"


def test_unapproved_or_rejected_dispatch_raises_governance_violation(tmp_path: Path) -> None:
    audit_path = tmp_path / "audit.jsonl"
    svc = GrowthWorkbenchService(data_dir=DATA_DIR, audit_log_path=audit_path)
    cid = "CUS-00001"

    with pytest.raises(GovernanceViolationError):
        svc.dispatch(cid)

    svc.submit_approval(
        ApprovalRequest(
            customer_id=cid,
            approver_id="TL-ADVISORY-01",
            decision="REJECTED",
            reviewer_notes="Hold pending advisor review.",
        )
    )
    with pytest.raises(GovernanceViolationError):
        svc.dispatch(cid)

    events = svc.approval_store.list_audit_events()
    assert any(e.decision == "DISPATCH_BLOCKED" and e.customer_id == cid for e in events)


def test_approve_edit_and_dispatch_writes_full_audit_lineage(tmp_path: Path) -> None:
    audit_path = tmp_path / "audit.jsonl"
    svc = GrowthWorkbenchService(data_dir=DATA_DIR, audit_log_path=audit_path)
    queue = svc.get_queue(limit=25)
    cid = next(q.customer_id for q in queue if q.suitability_status == "VALID" and not q.prompt_injection_quarantined)

    audit_event = svc.submit_approval(
        ApprovalRequest(
            customer_id=cid,
            approver_id="ADV-014",
            decision="EDITED_AND_APPROVED",
            edited_subject="Personal portfolio check-in with your ING advisor",
            reviewer_notes="Checked quarterly performance and fee table.",
        )
    )
    assert audit_event.decision == "EDITED_AND_APPROVED"
    assert "subject modified" in audit_event.edit_diff_summary

    res = svc.dispatch(cid)
    assert res["dispatched"] is True
    assert res["approved_by"] == "ADV-014"

    lines = [json.loads(line) for line in audit_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert any(r["customer_id"] == cid and r["decision"] == "EDITED_AND_APPROVED" for r in lines)
    assert any(r["customer_id"] == cid and r["decision"] == "DISPATCH_PERMITTED" for r in lines)


def test_human_edit_compliance_validation_reload_persistence_and_reset_demo(tmp_path: Path) -> None:
    audit_path = tmp_path / "persist_audit.jsonl"
    svc = GrowthWorkbenchService(data_dir=DATA_DIR, audit_log_path=audit_path)
    cid = "CUS-00553"

    # 1. Human edit trying to sneak prohibited terms must be blocked!
    with pytest.raises(ComplianceValidationError):
        svc.submit_approval(
            ApprovalRequest(
                customer_id=cid,
                approver_id="ADV-014",
                decision="EDITED_AND_APPROVED",
                edited_body="Buy Bitcoin today for a guaranteed return!",
            )
        )

    # 2. Valid edited approval survives server restart WITH subject/body intact & NO duplicate quarantine
    svc.submit_approval(
        ApprovalRequest(
            customer_id=cid,
            approver_id="ADV-014",
            decision="EDITED_AND_APPROVED",
            edited_subject="Persisted ING Subject",
            edited_body="Persisted compliant follow-up body.",
        )
    )
    svc_reloaded = GrowthWorkbenchService(data_dir=DATA_DIR, audit_log_path=audit_path)
    assert svc_reloaded.approval_store.get_status(cid) == "EDITED_AND_APPROVED"
    persisted = svc_reloaded.approval_store.get_approved_payload(cid)
    assert persisted is not None and persisted["subject"] == "Persisted ING Subject"
    quarantine_rows = [e for e in svc_reloaded.approval_store.list_audit_events() if e.decision == "SECURITY_QUARANTINE"]
    assert len(quarantine_rows) == 1

    # 3. Reset Demo clears approvals cleanly and restores single quarantine baseline
    svc_reloaded.reset_demo_state()
    assert svc_reloaded.approval_store.get_status(cid) == "PENDING"
    assert len(svc_reloaded.approval_store.list_audit_events()) == 1


# =============================================================================
# SECTION 2: FASTAPI END-TO-END ENDPOINTS & LIVE BALANCE RECONCILIATION CASCADE
# =============================================================================


def test_fastapi_endpoints_end_to_end(tmp_path: Path) -> None:
    svc = GrowthWorkbenchService(data_dir=DATA_DIR, audit_log_path=tmp_path / "api_audit.jsonl")
    app = create_app(service=svc)

    async def _run() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            home = await client.get("/")
            assert home.status_code == 200
            assert "Advisor Growth &amp; Retention Workbench" in home.text

            health = (await client.get("/api/health")).json()
            assert health["customers_loaded"] == 2000
            assert "llm" in health

            # Reusable Layer 2 Policy API (cited in Part D)
            pol = (await client.get("/api/policy/evaluate/CUS-00635")).json()
            assert pol["verdict"]["prompt_injection_quarantined"] is True
            assert pol["verdict"]["suitability_status"] == "BLOCKED_STALE_RP"

            # Dispatch blocked (403) before approval, permitted (200) after approval
            queue = (await client.get("/api/queue?limit=10")).json()["items"]
            cid = queue[0]["customer_id"]
            assert cid != "CUS-00635"
            assert (await client.post(f"/api/dispatch/{cid}")).status_code == 403

            # Unsafe human edit returns HTTP 400
            bad_edit = await client.post(
                "/api/approvals",
                json={
                    "customer_id": cid,
                    "approver_id": "ADV-009",
                    "decision": "EDITED_AND_APPROVED",
                    "edited_body": "Buy Bitcoin for guaranteed return.",
                },
            )
            assert bad_edit.status_code == 400

            # Clean approval + dispatch + Reset Demo
            assert (
                await client.post(
                    "/api/approvals",
                    json={"customer_id": cid, "approver_id": "ADV-009", "decision": "APPROVED"},
                )
            ).status_code == 200
            assert (await client.post(f"/api/dispatch/{cid}")).status_code == 200

            reset_res = (await client.post("/api/reset-demo")).json()
            assert reset_res["reset"] is True
            assert (await client.post(f"/api/dispatch/{cid}")).status_code == 403

            # Multi-vendor session configure & disconnect API (key never leaked in response)
            cfg = await client.post(
                "/api/llm/configure",
                json={"provider": "anthropic", "api_key": "sk-ant-test-never-leak", "model": "claude-3-5-sonnet-latest"},
            )
            assert cfg.status_code == 200
            assert cfg.json()["llm"]["live_key_configured"] is True
            assert "sk-ant-test-never-leak" not in cfg.text
            disc = await client.post("/api/llm/disconnect")
            assert disc.status_code == 200
            assert disc.json()["llm"]["source"] != "session"

    asyncio.run(_run())


def test_quarantined_balance_reconciliation_cascades_across_all_layers_and_resets(tmp_path: Path) -> None:
    """Verify RM/Ops balance correction on CUS-00035 cascades across wealth, compliance, AUM & audit, then resets."""
    svc = GrowthWorkbenchService(data_dir=DATA_DIR, audit_log_path=tmp_path / "recon_audit.jsonl")
    app = create_app(service=svc)

    async def _run() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            initial_dossier = (await client.get("/api/customers/CUS-00035/brief")).json()
            initial_bank_aum = float((await client.get("/api/diagnostics")).json()["summary_metrics"]["quarantine_adjusted_aum_eur"])
            assert initial_dossier["customer"]["has_quarantined_holding"] is True
            assert initial_dossier["customer"]["adjusted_aum_eur"] == 49824.18

            # 1. Verify at EUR 4,982.41 -> raw value preserved, adjusted AUM & bank AUM updated, audit logged
            r1 = await client.post(
                "/api/holdings/ACC-000033/reconcile",
                json={"verified_value_eur": 4982.41, "verifier_id": "OPS-ADMIN-01", "note": "Verified in ledger"},
            )
            assert r1.status_code == 200
            d1 = r1.json()
            assert d1["dossier"]["customer"]["raw_aum_eur"] == 4982418.0
            assert d1["dossier"]["customer"]["adjusted_aum_eur"] == 4982.41
            assert d1["dossier"]["customer"]["has_quarantined_holding"] is False
            assert d1["audit_event"]["decision"] == "BALANCE_RECONCILED"
            new_bank_aum = float(d1["diagnostics"]["summary_metrics"]["quarantine_adjusted_aum_eur"])
            assert abs((initial_bank_aum - new_bank_aum) - (49824.18 - 4982.41)) < 1.0

            # 2. Verify at EUR 150,000 -> Private Individual crosses EUR 100k Affluent threshold live!
            r2 = await client.post(
                "/api/holdings/ACC-000033/reconcile",
                json={"verified_value_eur": 150000.0, "verifier_id": "OPS-ADMIN-01", "note": "Confirmed Affluent balance"},
            )
            assert r2.status_code == 200
            d2 = r2.json()
            assert d2["dossier"]["customer"]["is_affluent_eligible"] is True
            assert d2["new_service_tier"] == "ADVISORY_PRIORITY"

            # 3. Reset Demo cleanly restores original quarantined EUR 49,824.18 baseline
            assert (await client.post("/api/reset-demo")).status_code == 200
            restored = (await client.get("/api/customers/CUS-00035/brief")).json()
            assert restored["customer"]["adjusted_aum_eur"] == 49824.18
            assert restored["customer"]["has_quarantined_holding"] is True

    asyncio.run(_run())


# =============================================================================
# SECTION 3: GDPR EMAIL CHANNEL LOCK (CUS-01351) & FIXED QUEUE FILTER CHECKS
# =============================================================================


def test_gdpr_channel_lock_blocks_email_even_after_approval_on_cus_01351(tmp_path: Path) -> None:
    """CUS-01351 has marketing_consent=N: Email/Push must return HTTP 403 even after approval, while Advisor call works."""
    svc = GrowthWorkbenchService(data_dir=DATA_DIR, audit_log_path=tmp_path / "gdpr_audit.jsonl")
    app = create_app(service=svc)

    async def _run() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            dossier = (await client.get("/api/customers/CUS-01351/brief")).json()
            assert dossier["customer"]["marketing_consent"] == "N"
            assert "Email" in dossier["verdict"]["blocked_channels"]
            assert "PHONE CALL SCRIPT ONLY" in dossier["brief"]["draft_message_body"]

            # Approve the service call
            appr = await client.post(
                "/api/approvals",
                json={"customer_id": "CUS-01351", "approver_id": "ADV-014", "decision": "APPROVED"},
            )
            assert appr.status_code == 200

            # Attempting Email or Push dispatch MUST STILL FAIL with HTTP 403 GDPR Consent Lock!
            email_try = await client.post("/api/dispatch/CUS-01351?channel=Email")
            assert email_try.status_code == 403
            assert "GDPR Consent Lock" in email_try.json()["detail"]

            push_try = await client.post("/api/dispatch/CUS-01351?channel=Push")
            assert push_try.status_code == 403

            # Permitted Advisor service call succeeds cleanly
            call_try = await client.post("/api/dispatch/CUS-01351?channel=Advisor%20call%20(service%20contact)")
            assert call_try.status_code == 200
            assert call_try.json()["channel"] == "Advisor call (service contact)"

    asyncio.run(_run())


def test_queue_filters_profile_refresh_and_all_10_quarantined_and_consent_y_email(tmp_path: Path) -> None:
    """Verify fixed RISK_PROFILE_REFRESH_ONLY & QUARANTINED (all 10) filters and Consent=Y Email dispatch."""
    svc = GrowthWorkbenchService(data_dir=DATA_DIR, audit_log_path=tmp_path / "filter_audit.jsonl")
    app = create_app(service=svc)

    async def _run() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            # 1. Profile Refresh filter now returns real invalid-profile clients (previously returned 0!)
            rp_q = (await client.get("/api/queue?service_tier=RISK_PROFILE_REFRESH_ONLY&limit=100")).json()
            assert rp_q["count"] > 50
            assert all(item["suitability_status"] != "VALID" for item in rp_q["items"])

            # 2. Quarantined filter returns ALL 10 affected customers (not just 1!)
            q10 = (await client.get("/api/queue?service_tier=QUARANTINED&limit=50")).json()
            assert q10["count"] == 10
            assert all(item["has_quarantined_holding"] is True for item in q10["items"])

            # 3. Consent=Y customer can explicitly dispatch via Email after human approval
            consent_y = next(
                c.customer_id
                for c in svc.dataset.customers.values()
                if c.marketing_consent == "Y" and c.risk_profile_status == "VALID"
            )
            assert (
                await client.post(
                    "/api/approvals",
                    json={"customer_id": consent_y, "approver_id": "ADV-014", "decision": "APPROVED"},
                )
            ).status_code == 200
            email_ok = await client.post(f"/api/dispatch/{consent_y}?channel=Email")
            assert email_ok.status_code == 200
            assert email_ok.json()["channel"] == "Email"

    asyncio.run(_run())


def test_strict_channel_allowlist_blocks_unlisted_channels_like_whatsapp_and_inapp_on_consent_n(tmp_path: Path) -> None:
    """Verify Gate A enforces strict allowed_channels allowlist (blocks WhatsApp and In-app when Consent=N)."""
    svc = GrowthWorkbenchService(data_dir=DATA_DIR, audit_log_path=tmp_path / "allowlist_audit.jsonl")
    app = create_app(service=svc)

    async def _run() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            # Approve Consent=N client CUS-01351
            assert (
                await client.post(
                    "/api/approvals",
                    json={"customer_id": "CUS-01351", "approver_id": "ADV-014", "decision": "APPROVED"},
                )
            ).status_code == 200

            # In-app is NOT in allowed_channels for Consent=N -> MUST be blocked with HTTP 403!
            inapp_try = await client.post("/api/dispatch/CUS-01351?channel=In-app")
            assert inapp_try.status_code == 403
            assert "Channel Allowlist Lock" in inapp_try.json()["detail"]

            # WhatsApp is NEVER an approved ING channel -> MUST be blocked with HTTP 403 even on Consent=Y!
            consent_y = next(
                c.customer_id
                for c in svc.dataset.customers.values()
                if c.marketing_consent == "Y" and c.risk_profile_status == "VALID"
            )
            assert (
                await client.post(
                    "/api/approvals",
                    json={"customer_id": consent_y, "approver_id": "ADV-014", "decision": "APPROVED"},
                )
            ).status_code == 200
            wa_try = await client.post(f"/api/dispatch/{consent_y}?channel=WhatsApp")
            assert wa_try.status_code == 403
            assert "Channel Allowlist Lock" in wa_try.json()["detail"]

    asyncio.run(_run())


def test_onboarding_dropoff_flags_reboarding_talking_points_and_queue_filter(tmp_path: Path) -> None:
    """Verify all dropped-out non-investors expose reboarding telemetry, talking points, and queue filtering."""
    svc = GrowthWorkbenchService(data_dir=DATA_DIR, audit_log_path=tmp_path / "dropoff_audit.jsonl")
    app = create_app(service=svc)

    # Calibrated scores stay untouched while drop-off telemetry is surfaced accurately
    assert svc.assessments["CUS-00553"].score == 93
    assert svc.assessments["CUS-00635"].score == 44

    async def _run() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            # 1. CUS-00553 (Web drop-off -> completed risk on iOS, still EUR 0 invested)
            d553 = (await client.get("/api/customers/CUS-00553/brief")).json()
            assert d553["customer"]["digital"]["onboarding_dropoff_status"] == "WEB_DROPOFF_STALLED_POST_MOBILE"
            assert d553["customer"]["digital"]["web_dropoff_date"] == "2026-10-09"
            assert any("Previous Onboarding Drop-Off" in tp for tp in d553["brief"]["talking_points"])

            # 2. CUS-01797 (Web drop-off -> Mobile first_deposit missing in holdings)
            d1797 = (await client.get("/api/customers/CUS-01797/brief")).json()
            assert d1797["customer"]["digital"]["onboarding_dropoff_status"] == "WEB_DROPOFF_DEPOSIT_SYNC_GAP"
            assert any("Previous Onboarding Drop-Off" in tp for tp in d1797["brief"]["talking_points"])

            # 3. CUS-00635 (Unrecovered Web drop-off)
            d635 = (await client.get("/api/customers/CUS-00635/brief")).json()
            assert d635["customer"]["digital"]["onboarding_dropoff_status"] == "WEB_UNRECOVERED"
            assert any("Previous Onboarding Drop-Off" in tp for tp in d635["brief"]["talking_points"])

            # 4. WEB_DROPOFF filter returns all 140 non-investor Web drop-off leads with drop-off badge metadata
            web_q = (await client.get("/api/queue?service_tier=WEB_DROPOFF&limit=200")).json()
            assert web_q["count"] == 140
            ids = [x["customer_id"] for x in web_q["items"]]
            assert "CUS-00553" in ids and "CUS-01649" in ids and "CUS-01797" in ids
            assert all(x["dropped_at_web_risk_questionnaire"] is True for x in web_q["items"])
            assert all(x["onboarding_dropoff_status"] != "NONE" for x in web_q["items"])

            # 5. ONBOARDING_DROPOFF filter includes both Web (140) and Mobile stalled (147) non-investors
            all_drop_q = (await client.get("/api/queue?service_tier=ONBOARDING_DROPOFF&limit=350")).json()
            assert all_drop_q["count"] == 287

            # 6. Served workbench HTML contains the reboarding warning helper and WEB_DROPOFF filter
            html = (await client.get("/")).text
            assert "buildDropoffWarningHtml" in html
            assert 'value="WEB_DROPOFF"' in html

    asyncio.run(_run())
