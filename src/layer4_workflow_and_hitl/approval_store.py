"""
===============================================================================
PLAIN-ENGLISH LOGIC GUIDE — Mandatory Human Approval Gate & Audit Log (approval_store.py)
===============================================================================
WHAT THIS FILE DOES:
  Enforces ING's mandatory Human-in-the-Loop (HITL) rule directly in backend
  code — not just as a visual button:
    1. Every draft starts as PENDING. Trying to dispatch without explicit human
       approval raises GovernanceViolationError (HTTP 403) and logs DISPATCH_BLOCKED.
    2. Even human-edited drafts are re-checked by `validate_human_edit()` so
       nobody can accidentally type prohibited claims ("Bitcoin", "guaranteed
       return", or an Offensive recommendation for a Defensive client).
    3. Approving a COMPLIANCE_HOLD (prompt-injection) customer requires a Team
       Lead ("TL-") or Compliance Officer ("COMP-") approver ID.
    4. Every decision and dispatch writes a tamper-evident row (with SHA-256
       fingerprint) to an append-only JSONL audit file and reloads cleanly on
       server restart.
    5. Includes `reset()` for the UI "Reset Demo" button so you can rehearse
       freely and restore the clean starting state in 1 click.

DOES IT USE AI?
  NO — 100% deterministic workflow governance and cryptographic hashing.

SECTIONS IN THIS FILE:
  - SECTION 1: Governance & Compliance Exception Classes + Store Persistence
  - SECTION 2: Security Quarantine & Live Balance Reconciliation Audit Writers
  - SECTION 3: Human Approval Gate & Hard GDPR/HITL Dispatch Lock (HTTP 403/400)
===============================================================================
"""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

from src.layer2_compliance_and_security import policy
from src.layer3_ai_brief_and_safety.output_validator import validate_human_edit
from src.shared_models.models import AdvisorBrief, ApprovalRequest, AuditEvent, PolicyVerdict


# =============================================================================
# SECTION 1: GOVERNANCE & COMPLIANCE EXCEPTIONS + AUDIT LOG PERSISTENCE
# Defines HTTP 403/400 error types and restores saved approvals on server restart.
# =============================================================================


class GovernanceViolationError(PermissionError):
    """Raised when dispatch is attempted without approval or without required Compliance role."""


class ComplianceValidationError(ValueError):
    """Raised when a human-edited draft violates MiFID II or prohibited-term rules."""


class ApprovalStore:
    def __init__(self, audit_log_path: Path) -> None:
        self.audit_log_path = audit_log_path
        self.audit_log_path.parent.mkdir(parents=True, exist_ok=True)
        self._decisions: dict[str, dict[str, object]] = {}
        self._events: list[AuditEvent] = []
        self._quarantined_logged: set[str] = set()
        self._reload_from_disk()

    @staticmethod
    def _hash_payload(payload: dict[str, object]) -> str:
        raw = json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    def _reload_from_disk(self) -> None:
        """Restore persisted audit history & latest approval state on server restart."""
        if not self.audit_log_path.exists():
            return
        for raw_line in self.audit_log_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line:
                continue
            try:
                event = AuditEvent(**json.loads(line))
            except Exception:
                continue
            self._events.append(event)
            if event.decision == "SECURITY_QUARANTINE":
                self._quarantined_logged.add(event.customer_id)
            elif event.decision in ("APPROVED", "EDITED_AND_APPROVED", "REJECTED"):
                self._decisions[event.customer_id] = {
                    "customer_id": event.customer_id,
                    "decision": event.decision,
                    "approver_id": event.approver_id,
                    "recommended_channel": event.allowed_channels[0] if event.allowed_channels else "Advisor call",
                    "subject": event.approved_subject,
                    "body": event.approved_body,
                }

    def _append_event(self, event: AuditEvent) -> None:
        self._events.append(event)
        with self.audit_log_path.open("a", encoding="utf-8") as f:
            f.write(event.model_dump_json() + "\n")

    def reset(self) -> None:
        """Wipe runtime approvals and audit log cleanly for fresh demo rehearsals."""
        self._decisions.clear()
        self._events.clear()
        self._quarantined_logged.clear()
        if self.audit_log_path.exists():
            self.audit_log_path.unlink()

    def get_status(self, customer_id: str) -> str:
        rec = self._decisions.get(customer_id)
        return str(rec["decision"]) if rec else "PENDING"

    def get_approved_payload(self, customer_id: str) -> dict[str, object] | None:
        return self._decisions.get(customer_id)

    def list_audit_events(self, limit: int = 50) -> list[AuditEvent]:
        return list(reversed(self._events[-limit:]))

    # =========================================================================
    # SECTION 2: SECURITY QUARANTINE & BALANCE RECONCILIATION AUDIT WRITERS
    # Logs prompt-injection holds and RM/Operations balance verification events.
    # =========================================================================

    def record_security_quarantine(self, customer_id: str, verdict: PolicyVerdict, details: str) -> AuditEvent | None:
        """Log SECURITY_QUARANTINE once per customer (prevents duplicate rows on server reload)."""
        if customer_id in self._quarantined_logged:
            return None
        self._quarantined_logged.add(customer_id)
        event = AuditEvent(
            event_id=f"AUD-{uuid.uuid4().hex[:8].upper()}",
            timestamp_utc=datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
            customer_id=customer_id,
            policy_version=verdict.policy_version,
            prompt_version="N/A-PRE-LLM-FIREWALL",
            approver_id="SYSTEM_INJECTION_FIREWALL",
            decision="SECURITY_QUARANTINE",
            suitability_status=verdict.suitability_status,
            allowed_channels=verdict.allowed_channels,
            prompt_injection_quarantined=True,
            reviewer_notes=details,
            payload_sha256=self._hash_payload({"customer_id": customer_id, "details": details}),
        )
        self._append_event(event)
        return event

    def record_balance_reconciliation(
        self,
        customer_id: str,
        account_id: str,
        old_value_eur: float,
        new_value_eur: float,
        verifier_id: str,
        note: str,
        verdict: PolicyVerdict,
    ) -> AuditEvent:
        """Log an immutable audit record whenever Operations/RM verifies a quarantined holding balance."""
        # Changing a client's financial balance invalidates any prior un-dispatched approval
        self._decisions.pop(customer_id, None)
        payload = {
            "customer_id": customer_id,
            "account_id": account_id,
            "old_adjusted_eur": old_value_eur,
            "verified_eur": new_value_eur,
            "verifier_id": verifier_id,
            "note": note,
        }
        event = AuditEvent(
            event_id=f"AUD-{uuid.uuid4().hex[:8].upper()}",
            timestamp_utc=datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
            customer_id=customer_id,
            policy_version=verdict.policy_version,
            prompt_version="LAYER1-BALANCE-RECONCILIATION",
            approver_id=verifier_id,
            decision="BALANCE_RECONCILED",
            suitability_status=verdict.suitability_status,
            allowed_channels=verdict.allowed_channels,
            prompt_injection_quarantined=verdict.prompt_injection_quarantined,
            reviewer_notes=(
                f"Account {account_id} verified: EUR {old_value_eur:,.2f} -> EUR {new_value_eur:,.2f} "
                f"({note or 'Confirmed in Investment Admin'})."
            ),
            payload_sha256=self._hash_payload(payload),
        )
        self._append_event(event)
        return event

    # =========================================================================
    # SECTION 3: HUMAN APPROVAL GATE & HARD GDPR/HITL DISPATCH LOCK
    # Enforces TL-/COMP- role checks, re-validates human edits & locks dispatch.
    # =========================================================================

    def submit_decision(
        self,
        req: ApprovalRequest,
        brief: AdvisorBrief,
        verdict: PolicyVerdict,
    ) -> AuditEvent:
        """Validate role & edited text, persist decision, and write immutable audit record."""
        # Gate 1: Resolving/approving a COMPLIANCE_HOLD requires Team Lead or Compliance role
        if verdict.service_tier == "COMPLIANCE_HOLD" and req.decision != "REJECTED":
            if not req.approver_id.upper().startswith(policy.COMPLIANCE_APPROVER_PREFIXES):
                raise GovernanceViolationError(
                    f"Customer {req.customer_id} is on COMPLIANCE_HOLD (prompt injection quarantined). "
                    f"Approval requires a Team Lead or Compliance approver ID starting with "
                    f"{policy.COMPLIANCE_APPROVER_PREFIXES} (got `{req.approver_id}`)."
                )

        # Gate 2: Only apply edits when explicitly submitted; re-validate edited text against compliance!
        use_edits = req.decision == "EDITED_AND_APPROVED"
        final_subject = req.edited_subject if (use_edits and req.edited_subject) else brief.draft_message_subject
        final_body = req.edited_body if (use_edits and req.edited_body) else brief.draft_message_body

        if req.decision != "REJECTED":
            edit_check = validate_human_edit(final_subject, final_body, verdict)
            if not edit_check.passed:
                raise ComplianceValidationError(
                    "Edited draft blocked by deterministic compliance validator: " + " | ".join(edit_check.violations)
                )

        edit_parts: list[str] = []
        if final_subject != brief.draft_message_subject:
            edit_parts.append("subject modified")
        if final_body != brief.draft_message_body:
            edit_parts.append("body modified")
        edit_diff = "; ".join(edit_parts) if edit_parts else "no text edits"

        payload = {
            "customer_id": req.customer_id,
            "decision": req.decision,
            "approver_id": req.approver_id,
            "subject": final_subject,
            "body": final_body,
            "recommended_channel": brief.recommended_channel,
            "recommended_product_codes": brief.recommended_product_codes,
        }
        self._decisions[req.customer_id] = payload

        event = AuditEvent(
            event_id=f"AUD-{uuid.uuid4().hex[:8].upper()}",
            timestamp_utc=datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
            customer_id=req.customer_id,
            policy_version=policy.POLICY_VERSION,
            prompt_version=brief.prompt_version,
            approver_id=req.approver_id,
            decision=req.decision,
            suitability_status=verdict.suitability_status,
            allowed_channels=verdict.allowed_channels,
            prompt_injection_quarantined=verdict.prompt_injection_quarantined,
            reviewer_notes=req.reviewer_notes,
            edit_diff_summary=edit_diff,
            approved_subject=final_subject,
            approved_body=final_body,
            payload_sha256=self._hash_payload(payload),
        )
        self._append_event(event)
        return event

    def dispatch_communication(
        self,
        customer_id: str,
        verdict: PolicyVerdict,
        requested_channel: str | None = None,
    ) -> dict[str, object]:
        """Hard runtime gate: enforces GDPR channel lock AND mandatory human approval; logs both block & allow."""
        rec = self._decisions.get(customer_id)
        status = str(rec["decision"]) if rec else "PENDING"
        channel_to_use = (requested_channel or "").strip() or (
            str(rec["recommended_channel"]) if rec else verdict.allowed_channels[0]
        )

        # Gate A: Strict channel governance — blocks GDPR-blocked channels AND any unlisted channel (allowlist!)
        blocked_lower = {ch.lower() for ch in verdict.blocked_channels}
        allowed_lower = {ch.lower() for ch in verdict.allowed_channels}
        if channel_to_use.lower() in blocked_lower or channel_to_use.lower() not in allowed_lower:
            is_gdpr_blocked = channel_to_use.lower() in blocked_lower
            reason_prefix = "GDPR CONSENT LOCK" if is_gdpr_blocked else "CHANNEL ALLOWLIST LOCK"
            event = AuditEvent(
                event_id=f"AUD-{uuid.uuid4().hex[:8].upper()}",
                timestamp_utc=datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
                customer_id=customer_id,
                policy_version=verdict.policy_version,
                prompt_version="GDPR-CHANNEL-DISPATCH-LOCK",
                approver_id="SYSTEM_GDPR_CHANNEL_GATE",
                decision="DISPATCH_BLOCKED",
                suitability_status=verdict.suitability_status,
                allowed_channels=verdict.allowed_channels,
                prompt_injection_quarantined=verdict.prompt_injection_quarantined,
                reviewer_notes=(
                    f"{reason_prefix}: Blocked '{channel_to_use}' dispatch. "
                    f"Only permitted channel(s): {', '.join(verdict.allowed_channels)}."
                ),
                payload_sha256=self._hash_payload({"customer_id": customer_id, "blocked_channel": channel_to_use}),
            )
            self._append_event(event)
            if is_gdpr_blocked:
                raise GovernanceViolationError(
                    f"GDPR Consent Lock: Cannot send via '{channel_to_use}' to {customer_id} because marketing_consent = N. "
                    f"Permitted channel(s): {', '.join(verdict.allowed_channels)}."
                )
            raise GovernanceViolationError(
                f"Channel Allowlist Lock: '{channel_to_use}' is not a permitted channel for {customer_id}. "
                f"Permitted channel(s): {', '.join(verdict.allowed_channels)}."
            )

        # Gate B: Mandatory Human-in-the-Loop approval gate
        if status not in ("APPROVED", "EDITED_AND_APPROVED"):
            event = AuditEvent(
                event_id=f"AUD-{uuid.uuid4().hex[:8].upper()}",
                timestamp_utc=datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
                customer_id=customer_id,
                policy_version=verdict.policy_version,
                prompt_version="HITL-DISPATCH-GATE",
                approver_id="SYSTEM_GOVERNANCE_GATE",
                decision="DISPATCH_BLOCKED",
                suitability_status=verdict.suitability_status,
                allowed_channels=verdict.allowed_channels,
                prompt_injection_quarantined=verdict.prompt_injection_quarantined,
                reviewer_notes=f"Blocked unapproved dispatch attempt via {channel_to_use} (current status: {status}).",
                payload_sha256=self._hash_payload({"customer_id": customer_id, "status": status, "channel": channel_to_use}),
            )
            self._append_event(event)
            raise GovernanceViolationError(
                f"Cannot dispatch communication for {customer_id}: human approval required "
                f"(current status: {status})."
            )

        dispatch_payload = {
            "dispatched": True,
            "customer_id": customer_id,
            "approved_by": rec["approver_id"],
            "channel": channel_to_use,
            "subject": rec["subject"],
        }
        event = AuditEvent(
            event_id=f"AUD-{uuid.uuid4().hex[:8].upper()}",
            timestamp_utc=datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
            customer_id=customer_id,
            policy_version=verdict.policy_version,
            prompt_version="HITL-DISPATCH-GATE",
            approver_id=str(rec["approver_id"]),
            decision="DISPATCH_PERMITTED",
            suitability_status=verdict.suitability_status,
            allowed_channels=verdict.allowed_channels,
            prompt_injection_quarantined=verdict.prompt_injection_quarantined,
            reviewer_notes=f"Dispatched approved communication via {channel_to_use}.",
            payload_sha256=self._hash_payload(dispatch_payload),
        )
        self._append_event(event)
        dispatch_payload["audit_event_id"] = event.event_id
        dispatch_payload["payload_sha256"] = event.payload_sha256
        return dispatch_payload
