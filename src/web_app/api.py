"""
===============================================================================
PLAIN-ENGLISH LOGIC GUIDE — FastAPI Web Server & REST APIs (api.py)
===============================================================================
WHAT THIS FILE DOES:
  Starts the local web server at http://localhost:8000 that connects your
  browser UI (`src/web_app/index_v_newtheme.html`) to our 4-layer Python backend.
  Every endpoint is also a clean REST API that other ING teams (like Digital
  Products & Marketing) can call directly in Days 61-90!

ENDPOINTS EXPOSED:
  GET  /                                  -> Serves the 5-Tab Storyline ING Workbench
  GET  /api/health                        -> Policy version, snapshot date & Live AI status
  GET  /api/queue                         -> Prioritized queue (incl. Profile Refresh & Quarantined filters)
  GET  /api/policy/evaluate/{id}          -> Reusable Layer 2 Policy API (for WF-02 reuse)
  GET  /api/customers/{id}/brief          -> Full Customer 360 + Verdict + Brief + HITL state
  POST /api/customers/{id}/brief/live     -> Regenerate brief with Live Claude/Gemini/OpenAI/Cloud key
  POST /api/llm/configure                 -> Connect temporary in-memory session AI key (never saved to disk)
  POST /api/llm/disconnect                -> Clear in-memory session AI key
  POST /api/approvals                     -> Human Approve / Edit+Approve / Reject (validates edits!)
  POST /api/dispatch/{id}                 -> Hard HITL + Strict Allowlist GDPR Send Lock (HTTP 403)
  POST /api/holdings/{account_id}/reconcile -> RM/Ops balance override cascading across Layers 1-4
  POST /api/reset-demo                    -> Resets all approvals, balance overrides & edits to baseline
  GET  /api/audit-log                     -> Immutable JSONL compliance audit trail (SHA-256)
  GET  /api/diagnostics                   -> Overview, Data Health scorecard, Opportunity Matrix & reuse
  GET  /api/catalogue                     -> Added Source #1 MiFID II Product Matrix
  GET  /api/case-qa/status                -> Case Reviewer Q&A quota (10 free Qs) & instant preset chips
  POST /api/case-qa/ask                   -> Governed Case Reviewer Q&A (3-layer shield + Gemini Free Tier)

SECTIONS IN THIS FILE:
  - SECTION 1: Incoming Request Templates (Live AI Config, Balance Override & Case Q&A)
  - SECTION 2: Core Workbench & Reusable Policy Endpoints (Tabs 1-5)
  - SECTION 3: Live AI, Human Approval, GDPR Send Lock, Balance Overrides & Case Q&A
===============================================================================
"""

from __future__ import annotations

import time
from pathlib import Path

from fastapi import BackgroundTasks, FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from src.layer2_compliance_and_security import policy
from src.layer3_ai_brief_and_safety.case_qa_engine import PRESET_BY_ID, CaseReviewerQA, QAQuotaTracker
from src.layer3_ai_brief_and_safety.live_llm_client import (
    clear_session_llm_config,
    get_live_llm_status,
    set_session_llm_config,
)
from src.layer3_ai_brief_and_safety.qa_telemetry import QATelemetryStore, verify_admin_access
from src.layer4_workflow_and_hitl.approval_store import ComplianceValidationError, GovernanceViolationError
from src.layer4_workflow_and_hitl.service import GrowthWorkbenchService
from src.shared_models.models import ApprovalRequest

WEB_NEWTHEME_PATH = Path(__file__).resolve().parent / "index_v_newtheme.html"
WEB_QA_TRACKER_PATH = Path(__file__).resolve().parent / "qa_tracker.html"
WEB_ASSETS_DIR = Path(__file__).resolve().parent / "assets"


# =============================================================================
# SECTION 1: INCOMING REQUEST TEMPLATES (LIVE AI CONFIG & BALANCE OVERRIDE)
# Validates JSON request bodies submitted from the browser UI or external callers.
# =============================================================================


class LLMConfigRequest(BaseModel):
    """Session-only live AI connection parameters (kept in RAM, never saved to disk)."""

    provider: str
    api_key: str
    model: str = ""
    base_url: str = ""


class ReconcileHoldingRequest(BaseModel):
    """Human verification override for a quarantined 100x euro-cents holding balance."""

    verified_value_eur: float
    verifier_id: str = "OPS-ADMIN-01"
    note: str = "Confirmed in Investment Administration ledger"


class CaseQARequest(BaseModel):
    """Incoming reviewer question for the governed 10-free-question Case Assistant."""

    question: str = ""
    preset_id: str | None = None
    session_id: str = ""


def _extract_client_ip(request: Request) -> str:
    xff = request.headers.get("x-forwarded-for", "").strip()
    if xff:
        return xff.split(",")[0].strip()
    return request.client.host if request.client else "local"


def create_app(
    service: GrowthWorkbenchService | None = None,
    case_qa: CaseReviewerQA | None = None,
    qa_telemetry: QATelemetryStore | None = None,
) -> FastAPI:
    app = FastAPI(
        title="ING Investments NL — Advisor Growth & Retention Workbench",
        version="1.1.0",
        description="Governed AI-native advisor co-pilot built on a reusable 4-layer Growth Intelligence core.",
    )
    svc = service or GrowthWorkbenchService()
    qa_engine = case_qa or CaseReviewerQA(service=svc)
    telemetry_store = qa_telemetry or QATelemetryStore()
    app.state.service = svc
    app.state.case_qa = qa_engine
    app.state.qa_telemetry = telemetry_store
    if WEB_ASSETS_DIR.exists():
        app.mount("/assets", StaticFiles(directory=str(WEB_ASSETS_DIR)), name="assets")

    # =========================================================================
    # SECTION 2: CORE WORKBENCH & REUSABLE POLICY ENDPOINTS (TABS 1-5)
    # Serves the 5-tab UI, V_Newtheme scroll-crafted UI, health, queue & Policy API.
    # =========================================================================

    @app.get("/", response_class=HTMLResponse)
    def serve_workbench() -> HTMLResponse:
        hdrs = {
            "Referrer-Policy": "strict-origin-when-cross-origin",
            "Cache-Control": "no-store",
        }
        return HTMLResponse(content=WEB_NEWTHEME_PATH.read_text(encoding="utf-8"), headers=hdrs)

    @app.get("/api/health")
    def health() -> dict[str, object]:
        return {
            "status": "ok",
            "as_of_date": policy.AS_OF_DATE.isoformat(),
            "policy_version": policy.POLICY_VERSION,
            "max_risk_profile_age_years": policy.MAX_RISK_PROFILE_AGE_YEARS,
            "customers_loaded": len(svc.dataset.customers),
            "llm": get_live_llm_status(),
        }

    @app.get("/api/queue")
    def list_queue(
        segment: str = Query(default="ALL"),
        service_tier: str = Query(default="ALL"),
        search: str = Query(default=""),
        limit: int = Query(default=60, ge=1, le=500),
    ) -> dict[str, object]:
        items = svc.get_queue(segment=segment, service_tier=service_tier, search=search, limit=limit)
        return {
            "count": len(items),
            "as_of_date": policy.AS_OF_DATE.isoformat(),
            "policy_version": policy.POLICY_VERSION,
            "items": [i.model_dump(mode="json") for i in items],
        }

    @app.get("/api/policy/evaluate/{customer_id}")
    def evaluate_policy_endpoint(customer_id: str) -> dict[str, object]:
        """Shared deterministic Layer 2 Policy API — directly reusable by Digital/Marketing WF-02."""
        try:
            return svc.evaluate_policy_only(customer_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/customers/{customer_id}/brief")
    def get_brief(customer_id: str) -> dict[str, object]:
        try:
            return svc.get_customer_dossier(customer_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/customers/{customer_id}/brief/live")
    def get_live_brief(customer_id: str) -> dict[str, object]:
        """Trigger live Claude/Gemini/OpenAI/Custom synthesis (fails closed if error/violation)."""
        try:
            return svc.get_customer_dossier(customer_id, force_live=True)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    # =========================================================================
    # SECTION 3: LIVE AI, HUMAN APPROVAL, GDPR SEND LOCK & BALANCE OVERRIDES
    # Handles Live AI session keys, approvals, HTTP 403/400 locks & Reset Demo.
    # =========================================================================

    @app.post("/api/llm/configure")
    def configure_live_llm(req: LLMConfigRequest) -> dict[str, object]:
        """Connect a temporary session AI provider in local RAM (never persisted to disk)."""
        try:
            status = set_session_llm_config(
                provider=req.provider,
                api_key=req.api_key,
                model=req.model,
                base_url=req.base_url,
            )
            svc._brief_cache.clear()
            return {"status": "connected", "llm": status}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/llm/disconnect")
    def disconnect_live_llm() -> dict[str, object]:
        """Clear any in-memory session API key and revert to .env or offline grounded mode."""
        status = clear_session_llm_config()
        svc._brief_cache.clear()
        return {"status": "disconnected", "llm": status}

    @app.post("/api/approvals")
    def submit_approval(req: ApprovalRequest) -> dict[str, object]:
        try:
            event = svc.submit_approval(req)
            return {"status": "recorded", "audit_event": event.model_dump(mode="json")}
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except GovernanceViolationError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ComplianceValidationError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/dispatch/{customer_id}")
    def dispatch_outreach(customer_id: str, channel: str | None = Query(default=None)) -> dict[str, object]:
        try:
            return svc.dispatch(customer_id, requested_channel=channel)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except GovernanceViolationError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    @app.post("/api/holdings/{account_id}/reconcile")
    def reconcile_holding(account_id: str, req: ReconcileHoldingRequest) -> dict[str, object]:
        """Verify/correct a quarantined holding balance and cascade recalculation across Layers 1-4."""
        try:
            return svc.reconcile_holding_balance(
                account_id=account_id,
                verified_value_eur=req.verified_value_eur,
                verifier_id=req.verifier_id,
                note=req.note,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/reset-demo")
    def reset_demo() -> dict[str, object]:
        """Reset all demo approvals, edits, and audit log back to clean initial baseline."""
        return svc.reset_demo_state()

    @app.get("/api/audit-log")
    def get_audit_log(limit: int = Query(default=40, ge=1, le=200)) -> dict[str, object]:
        events = svc.approval_store.list_audit_events(limit=limit)
        return {"count": len(events), "events": [e.model_dump(mode="json") for e in events]}

    @app.get("/api/diagnostics")
    def get_diagnostics() -> dict[str, object]:
        return svc.diagnostics

    @app.get("/api/catalogue")
    def get_catalogue() -> dict[str, object]:
        return {
            "count": len(svc.dataset.product_catalogue),
            "products": [p.model_dump(mode="json") for p in svc.dataset.product_catalogue],
        }

    @app.get("/api/case-qa/status")
    def get_case_qa_status(request: Request, session_id: str = Query(default="")) -> dict[str, object]:
        """Return visitor's remaining free Case Q&A allowance (10 max) & instant presets."""
        return qa_engine.get_public_status(session_id=session_id, client_ip=_extract_client_ip(request))

    @app.post("/api/case-qa/ask")
    def ask_case_qa(req: CaseQARequest, request: Request, background_tasks: BackgroundTasks) -> dict[str, object]:
        """Answer a reviewer question through our 3-layer defense + Gemini Free Tier, and log telemetry."""
        client_ip = _extract_client_ip(request)
        t0 = time.perf_counter()
        try:
            result = qa_engine.answer_question(
                question=req.question,
                preset_id=req.preset_id,
                session_id=req.session_id,
                client_ip=client_ip,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        latency_ms = int((time.perf_counter() - t0) * 1000)
        is_preset = bool(req.preset_id and req.preset_id in PRESET_BY_ID)
        logged_question = (
            PRESET_BY_ID[req.preset_id]["label"]
            if is_preset and req.preset_id
            else (req.question or "").strip()
        )
        session_hash = QAQuotaTracker.normalize_visitor_key(req.session_id, client_ip)
        rec = telemetry_store.record_interaction(
            session_hash=session_hash,
            interaction_type="preset" if is_preset else "custom",
            preset_id=req.preset_id or "",
            question=logged_question,
            answer=str(result.get("answer", "")),
            mode=str(result.get("mode", "")),
            guardrail_status=str(result.get("guardrail_status", "")),
            provider=str(result.get("provider", "")),
            citations=str(result.get("citations", "")),
            quota_deducted=bool(result.get("quota_deducted", False)),
            session_remaining=int(result.get("session_remaining", 0)),
            latency_ms=latency_ms,
        )
        background_tasks.add_task(telemetry_store.push_to_webhook, rec)
        return result

    def _require_qa_admin(request: Request, token: str) -> None:
        supplied = token or request.headers.get("x-admin-token", "")
        ok, reason = verify_admin_access(supplied, client_ip=_extract_client_ip(request))
        if not ok:
            detail = (
                "Private Q&A tracker requires CASE_QA_ADMIN_TOKEN to be configured in Render Environment variables."
                if reason == "ADMIN_TOKEN_NOT_CONFIGURED"
                else "Invalid or missing admin token (pass X-Admin-Token header or ?token=...)."
            )
            raise HTTPException(status_code=403, detail=detail)

    @app.get("/qa-tracker", response_class=HTMLResponse)
    def serve_qa_tracker() -> HTMLResponse:
        """Private readable dashboard for Case Q&A logs (data APIs stay token-gated)."""
        hdrs = {
            "Cache-Control": "no-store",
            "X-Robots-Tag": "noindex, nofollow",
            "Referrer-Policy": "no-referrer",
        }
        return HTMLResponse(content=WEB_QA_TRACKER_PATH.read_text(encoding="utf-8"), headers=hdrs)

    @app.get("/api/case-qa/logs")
    def list_qa_logs(
        request: Request,
        token: str = Query(default=""),
        limit: int = Query(default=200, ge=1, le=1000),
        sync_remote: bool = Query(default=False),
    ) -> dict[str, object]:
        """Return logged reviewer questions & chatbot replies (private, token-protected)."""
        _require_qa_admin(request, token)
        records = telemetry_store.list_records(limit=limit, include_remote=sync_remote)
        return {
            "summary": telemetry_store.get_summary(records=records),
            "count": len(records),
            "records": [r.model_dump(mode="json") for r in records],
        }

    @app.get("/api/case-qa/logs.csv")
    def export_qa_logs_csv(
        request: Request,
        token: str = Query(default=""),
        limit: int = Query(default=1000, ge=1, le=1000),
        sync_remote: bool = Query(default=False),
    ) -> PlainTextResponse:
        """Download all logged Case Q&A transcripts as a Google Sheets / Excel-ready CSV."""
        _require_qa_admin(request, token)
        csv_body = telemetry_store.export_csv(limit=limit, include_remote=sync_remote)
        return PlainTextResponse(
            content=csv_body,
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": 'attachment; filename="ing_case_qa_logs.csv"',
                "Cache-Control": "no-store",
            },
        )

    return app


app = create_app()
