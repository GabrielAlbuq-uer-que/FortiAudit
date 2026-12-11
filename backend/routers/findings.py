import uuid
from fastapi import APIRouter, HTTPException

from backend import db
from backend.schemas.overrides import FindingPatch, FindingsReorderRequest, ManualFindingCreate
from backend.services.audit_service import get_resolved_audit_payload

router = APIRouter(prefix="/api/audits/{audit_id}/findings", tags=["findings"])


@router.post("/manual", status_code=201)
def create_manual_finding(audit_id: int, req: ManualFindingCreate):
    if not db.get_audit(audit_id):
        raise HTTPException(status_code=404, detail="Auditoria não encontrada.")
    mkey = f"manual_{uuid.uuid4().hex[:8]}"
    payload = req.model_dump()
    payload["hidden"] = False
    payload["order"] = 0  # coloca no topo ou respeita ordenação posterior
    db.upsert_override(audit_id, "manual_finding", mkey, payload, merge=False)
    return get_resolved_audit_payload(audit_id)


@router.delete("/manual/{finding_key}")
def delete_manual_finding(audit_id: int, finding_key: str):
    if not db.get_audit(audit_id):
        raise HTTPException(status_code=404, detail="Auditoria não encontrada.")
    db.delete_override(audit_id, "manual_finding", finding_key)
    return get_resolved_audit_payload(audit_id)


@router.post("/reorder")
def reorder_findings(audit_id: int, req: FindingsReorderRequest):
    if not db.get_audit(audit_id):
        raise HTTPException(status_code=404, detail="Auditoria não encontrada.")
    for idx, key in enumerate(req.ordered_keys, start=1):
        scope = "manual_finding" if key.startswith("manual_") else "finding"
        db.upsert_override(audit_id, scope, key, {"order": idx}, merge=True)
    return get_resolved_audit_payload(audit_id)


@router.patch("/{finding_key}")
def patch_finding(audit_id: int, finding_key: str, req: FindingPatch):
    if not db.get_audit(audit_id):
        raise HTTPException(status_code=404, detail="Auditoria não encontrada.")
    scope = "manual_finding" if finding_key.startswith("manual_") else "finding"
    patch = req.model_dump(exclude_none=True)
    if patch:
        db.upsert_override(audit_id, scope, finding_key, patch, merge=True)
    return get_resolved_audit_payload(audit_id)
