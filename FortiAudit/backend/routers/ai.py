from urllib.parse import urlparse
from fastapi import APIRouter, HTTPException

from backend import db
from backend.schemas.workspace import OllamaRequest
from backend.services.audit_service import get_resolved_audit, get_resolved_audit_payload
from engine.report_builder import generate_ollama_summary

router = APIRouter(prefix="/api/audits/{audit_id}/ai", tags=["ai"])


def _validate_localhost_url(url: str) -> str:
    parsed = urlparse(url.strip())
    host = (parsed.hostname or "").lower()
    if host not in {"localhost", "127.0.0.1", "::1"}:
        raise HTTPException(
            status_code=400,
            detail="Por privacidade, o Ollama só pode ser consultado em localhost / 127.0.0.1.",
        )
    return url.strip()


@router.post("/summary")
def generate_ai_summary(audit_id: int, req: OllamaRequest):
    safe_url = _validate_localhost_url(req.base_url)
    resolved = get_resolved_audit(audit_id, include_topology_png=False)
    try:
        summary = generate_ollama_summary(
            resolved["parsed"],
            resolved["audit"],
            model=req.model,
            base_url=safe_url,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Ollama local indisponível: {exc}")

    if req.save_to_meta:
        db.upsert_override(audit_id, "meta", "global", {"summary": summary}, merge=True)
        return {"summary": summary, "audit": get_resolved_audit_payload(audit_id)}
    return {"summary": summary}
