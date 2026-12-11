from fastapi import APIRouter, HTTPException

from backend import db
from backend.schemas.workspace import ClientCreate, ClientUpdate
from backend.services.audit_service import list_audit_summaries

router = APIRouter(prefix="/api/clients", tags=["clients"])


@router.get("")
def get_clients():
    return {"clients": db.list_clients()}


@router.post("", status_code=201)
def create_client(req: ClientCreate):
    client = db.create_client(
        name=req.name,
        logo_b64=req.logo_b64,
        default_footer=req.default_footer,
        notes=req.notes,
    )
    return {"client": client}


@router.get("/{client_id}")
def get_client(client_id: int):
    client = db.get_client(client_id)
    if not client:
        raise HTTPException(status_code=404, detail="Cliente não encontrado.")
    audits = list_audit_summaries(client_id=client_id)
    return {"client": client, "audits": audits}


@router.patch("/{client_id}")
def patch_client(client_id: int, req: ClientUpdate):
    existing = db.get_client(client_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Cliente não encontrado.")
    updated = db.update_client(client_id, req.model_dump(exclude_none=True))
    return {"client": updated}


@router.delete("/{client_id}")
def remove_client(client_id: int):
    deleted = db.delete_client(client_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Cliente não encontrado.")
    return {"deleted": True, "client_id": client_id}


@router.get("/{client_id}/audits")
def get_client_audits(client_id: int):
    existing = db.get_client(client_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Cliente não encontrado.")
    return {"client": existing, "audits": list_audit_summaries(client_id=client_id)}
