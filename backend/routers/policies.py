import json
from fastapi import APIRouter, HTTPException

from backend import db
from backend.schemas.overrides import PolicyBulkOwnerPatch, PolicyPatch
from backend.services.audit_service import get_resolved_audit_payload

router = APIRouter(prefix="/api/audits/{audit_id}/policies", tags=["policies"])


@router.patch("/bulk")
def bulk_patch_policies(audit_id: int, req: PolicyBulkOwnerPatch):
    audit_row = db.get_audit(audit_id)
    if not audit_row:
        raise HTTPException(status_code=404, detail="Auditoria não encontrada.")
    if req.policy_ids:
        target_ids = [str(pid) for pid in req.policy_ids]
    else:
        raw_parsed = json.loads(audit_row["raw_parsed_json"])
        target_ids = [str(p["id"]) for p in raw_parsed.get("policies", [])]

    for pid in target_ids:
        db.upsert_override(audit_id, "policy", pid, {"owner": req.owner.strip()}, merge=True)
    return get_resolved_audit_payload(audit_id)


@router.patch("/{policy_id}")
def patch_policy(audit_id: int, policy_id: str, req: PolicyPatch):
    if not db.get_audit(audit_id):
        raise HTTPException(status_code=404, detail="Auditoria não encontrada.")
    patch = req.model_dump(exclude_none=True)
    if patch:
        db.upsert_override(audit_id, "policy", str(policy_id), patch, merge=True)
    return get_resolved_audit_payload(audit_id)
