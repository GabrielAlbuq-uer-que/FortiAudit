from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
import requests

from backend import db
from backend.schemas.overrides import MetaPatch
from backend.schemas.workspace import CliAnalyzeRequest, FortiApiRequest
from backend.services.audit_service import (
    compute_snapshot_diff,
    get_resolved_audit_payload,
    ingest_fortigate_snapshot,
    list_audit_summaries,
)
from backend.services.fortios_api import fetch_fortigate_via_api

router = APIRouter(prefix="/api/audits", tags=["audits"])


@router.get("")
def list_all_audits(client_id: int | None = Query(default=None)):
    return {"audits": list_audit_summaries(client_id=client_id)}


@router.get("/diff")
def diff_audits(base_id: int = Query(...), target_id: int = Query(...)):
    if base_id == target_id:
        raise HTTPException(status_code=400, detail="Selecione dois snapshots diferentes para comparar.")
    return compute_snapshot_diff(base_id, target_id)


@router.post("/upload")
async def analyze_upload(
    file: UploadFile = File(...),
    client_id: int | None = Form(default=None),
    client_name: str = Form(default="Matriz"),
):
    raw_bytes = await file.read()
    raw_cli = raw_bytes.decode("utf-8", errors="ignore")
    return ingest_fortigate_snapshot(
        raw_cli=raw_cli,
        source_type="conf",
        source_label=f"📁 {file.filename}",
        client_id=client_id,
        client_name=client_name,
    )


@router.post("/cli")
def analyze_cli(req: CliAnalyzeRequest):
    return ingest_fortigate_snapshot(
        raw_cli=req.raw_cli,
        source_type="cli",
        source_label="💻 Saída CLI colada",
        client_id=req.client_id,
        client_name=req.client_name,
    )


@router.post("/api")
def analyze_api(req: FortiApiRequest):
    try:
        raw_conf, meta = fetch_fortigate_via_api(
            host=req.host,
            api_token=req.api_token,
            port=req.port,
            vdom=req.vdom,
            verify_ssl=req.verify_ssl,
        )
    except requests.HTTPError as exc:
        code = exc.response.status_code if exc.response is not None else 502
        msg = (
            "Token inválido ou expirado (401)."
            if code == 401
            else "Sem permissão de leitura ou IP fora dos Trusted Hosts (403)."
            if code == 403
            else f"Erro HTTP {code} na API do FortiGate."
        )
        raise HTTPException(status_code=code, detail=msg)
    except requests.ConnectionError:
        raise HTTPException(status_code=502, detail="Não foi possível alcançar o FortiGate. Verifique IP, porta e VPN.")
    except requests.Timeout:
        raise HTTPException(status_code=504, detail="Tempo limite excedido ao consultar o FortiGate.")
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Falha na coleta via API: {exc}")

    return ingest_fortigate_snapshot(
        raw_cli=raw_conf,
        source_type="api",
        source_label=f"🔌 API RO ({req.host.strip()} • {req.vdom.strip() or 'root'})",
        client_id=req.client_id,
        client_name=req.client_name,
        api_meta=meta,
    )


@router.get("/{audit_id}")
def get_audit_resolved(audit_id: int):
    return get_resolved_audit_payload(audit_id)


@router.delete("/{audit_id}")
def remove_audit(audit_id: int):
    deleted = db.delete_audit(audit_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Auditoria não encontrada.")
    return {"deleted": True, "audit_id": audit_id}


@router.patch("/{audit_id}/meta")
def patch_audit_meta(audit_id: int, req: MetaPatch):
    if not db.get_audit(audit_id):
        raise HTTPException(status_code=404, detail="Auditoria não encontrada.")
    patch = req.model_dump(exclude_none=True)
    if patch:
        db.upsert_override(audit_id, "meta", "global", patch, merge=True)
    return get_resolved_audit_payload(audit_id)


@router.delete("/{audit_id}/overrides/{scope}/{item_key:path}")
def restore_override(audit_id: int, scope: str, item_key: str):
    if not db.get_audit(audit_id):
        raise HTTPException(status_code=404, detail="Auditoria não encontrada.")
    db.delete_override(audit_id, scope, item_key)
    return get_resolved_audit_payload(audit_id)
