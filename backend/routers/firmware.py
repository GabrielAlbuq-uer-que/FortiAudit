from fastapi import APIRouter, HTTPException

from backend import db
from backend.schemas.overrides import CveTriagePatch
from backend.services.audit_service import get_resolved_audit_payload

router = APIRouter(prefix="/api/audits/{audit_id}/firmware", tags=["firmware"])


@router.patch("/cves/{cve_id}")
def patch_cve_triage(audit_id: int, cve_id: str, req: CveTriagePatch):
    if not db.get_audit(audit_id):
        raise HTTPException(status_code=404, detail="Auditoria não encontrada.")
    patch = req.model_dump(exclude_none=True)
    db.upsert_override(audit_id, "cve", cve_id.strip().upper(), patch, merge=True)
    return get_resolved_audit_payload(audit_id)
