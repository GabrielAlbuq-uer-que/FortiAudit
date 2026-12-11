import json
from pathlib import Path
from fastapi import APIRouter, HTTPException

from backend.schemas.workspace import SyncCvesRequest
from engine.sync_cves import ADVISORIES_PATH, sync_advisories

router = APIRouter(prefix="/api/cves", tags=["cves"])


@router.get("")
def list_local_cves():
    adv_path = Path(ADVISORIES_PATH)
    if not adv_path.exists():
        return {"updated_at": "—", "source": "Base não encontrada", "total": 0, "kev_count": 0, "branches": {}, "cves": []}
    data = json.loads(adv_path.read_text(encoding="utf-8"))
    cves = data.get("cves", [])
    return {
        "updated_at": data.get("updated_at", "—"),
        "source": data.get("source", "Local"),
        "total": len(cves),
        "kev_count": sum(1 for c in cves if c.get("known_exploited")),
        "branches": data.get("branches", {}),
        "cves": cves,
    }


@router.post("/sync")
def sync_local_cves(req: SyncCvesRequest):
    try:
        res = sync_advisories(
            advisories_path=Path(ADVISORIES_PATH),
            days_back=req.days_back,
            nvd_api_key=req.nvd_api_key or None,
        )
        return {"sync": res, "db": list_local_cves()}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Falha ao sincronizar CVEs: {exc}")
