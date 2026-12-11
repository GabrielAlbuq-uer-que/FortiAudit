from fastapi import APIRouter, HTTPException

from backend import db
from backend.schemas.overrides import InventoryNotePatch
from backend.services.audit_service import get_resolved_audit_payload

router = APIRouter(prefix="/api/audits/{audit_id}/inventory", tags=["inventory"])

ALLOWED_KINDS = {"interface", "vip", "vpn"}


@router.patch("/{kind}/{item_key:path}")
def patch_inventory_item(audit_id: int, kind: str, item_key: str, req: InventoryNotePatch):
    if kind not in ALLOWED_KINDS:
        raise HTTPException(status_code=400, detail=f"Tipo de inventário inválido: {kind}.")
    if not db.get_audit(audit_id):
        raise HTTPException(status_code=404, detail="Auditoria não encontrada.")
    patch = req.model_dump(exclude_none=True)
    db.upsert_override(audit_id, kind, item_key, patch, merge=True)
    return get_resolved_audit_payload(audit_id)
