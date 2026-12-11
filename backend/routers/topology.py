from fastapi import APIRouter, HTTPException

from backend import db
from backend.schemas.overrides import TopologyPatch
from backend.services.audit_service import get_resolved_audit_payload

router = APIRouter(prefix="/api/audits/{audit_id}/topology", tags=["topology"])


@router.patch("")
def patch_topology(audit_id: int, req: TopologyPatch):
    if not db.get_audit(audit_id):
        raise HTTPException(status_code=404, detail="Auditoria não encontrada.")
    patch = req.model_dump(exclude_none=True)
    if patch:
        # Merge node_labels cleanly if both existing and incoming exist
        existing = db.get_override(audit_id, "topology", "config")
        if existing and "node_labels" in patch:
            merged_labels = dict(existing["patch"].get("node_labels", {}))
            for k, v in patch["node_labels"].items():
                if v and str(v).strip():
                    merged_labels[k] = str(v).strip()
                else:
                    merged_labels.pop(k, None)
            patch["node_labels"] = merged_labels
        db.upsert_override(audit_id, "topology", "config", patch, merge=True)
    return get_resolved_audit_payload(audit_id)
