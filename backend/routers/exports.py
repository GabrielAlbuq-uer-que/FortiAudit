from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

from backend import db
from backend.schemas.exports import ExportConfigPatch, RulesExportRequest
from backend.services.audit_service import get_resolved_audit_payload
from backend.services.export_service import export_audit_deliverable, export_rules_deliverable

router = APIRouter(prefix="/api/audits/{audit_id}", tags=["exports"])


@router.patch("/export-config")
def patch_export_config(audit_id: int, req: ExportConfigPatch):
    if not db.get_audit(audit_id):
        raise HTTPException(status_code=404, detail="Auditoria não encontrada.")
    patch = req.model_dump(exclude_none=True)
    if patch:
        existing = db.get_override(audit_id, "export_config", "config")
        if existing and "sections" in patch:
            merged_sections = dict(existing["patch"].get("sections", {}))
            merged_sections.update(patch["sections"])
            patch["sections"] = merged_sections
        db.upsert_override(audit_id, "export_config", "config", patch, merge=True)
    return get_resolved_audit_payload(audit_id)


@router.get("/export/{fmt}")
def export_report(audit_id: int, fmt: str):
    data, media_type, filename = export_audit_deliverable(audit_id, fmt)
    return Response(
        content=data,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/export/rules/{fmt}")
def export_rules(audit_id: int, fmt: str, req: RulesExportRequest):
    data, media_type, filename = export_rules_deliverable(
        audit_id=audit_id,
        fmt=fmt,
        rules_override=req.rules,
        doc_title=req.doc_title,
        doc_notes=req.doc_notes,
        footer_txt=req.footer_txt,
        view_mode=req.view_mode,
    )
    return Response(
        content=data,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
