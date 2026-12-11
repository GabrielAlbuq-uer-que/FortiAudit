from fastapi import APIRouter, HTTPException

from backend import db
from backend.schemas.overrides import CriterionPatch
from backend.services.audit_service import get_resolved_audit_payload

router = APIRouter(prefix="/api/audits/{audit_id}/criteria", tags=["criteria"])


@router.patch("/{criterion_id}")
def patch_criterion(audit_id: int, criterion_id: str, req: CriterionPatch):
    if not db.get_audit(audit_id):
        raise HTTPException(status_code=404, detail="Auditoria não encontrada.")
    patch = req.model_dump(exclude_none=True)
    db.upsert_override(audit_id, "criterion", criterion_id.strip().upper(), patch, merge=False)
    return get_resolved_audit_payload(audit_id)
