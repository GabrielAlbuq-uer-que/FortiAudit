import json
from typing import Any

from fastapi import HTTPException

from backend import db
from backend.resolver import resolve_audit, serialize_resolved_for_api
from engine.fortigate_engine import audit_fortigate, parse_fortigate_cli


def resolve_or_create_client(client_id: int | None, client_name: str = "Matriz") -> dict[str, Any]:
    if client_id is not None:
        existing = db.get_client(client_id)
        if not existing:
            raise HTTPException(status_code=404, detail=f"Cliente #{client_id} não encontrado.")
        return existing

    clean_name = (client_name or "").strip() or "Matriz"
    found = db.find_client_by_name(clean_name)
    if found:
        return found
    return db.create_client(name=clean_name)


def ingest_fortigate_snapshot(
    raw_cli: str,
    source_type: str,
    source_label: str,
    client_id: int | None = None,
    client_name: str = "Matriz",
    api_meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if not raw_cli or not raw_cli.strip():
        raise HTTPException(status_code=400, detail="Conteúdo da configuração está vazio.")

    client = resolve_or_create_client(client_id, client_name)

    try:
        parsed = parse_fortigate_cli(raw_cli)
        audit = audit_fortigate(parsed)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Erro ao processar configuração FortiGate: {exc}")

    audit_row = db.create_audit(
        client_id=client["id"],
        hostname=parsed.get("hostname", "FortiGate"),
        model=parsed.get("model", "N/D"),
        serial=parsed.get("serial", "N/D"),
        firmware=parsed.get("firmware", "N/D"),
        source_type=source_type,
        source_label=source_label,
        raw_cli=raw_cli,
        raw_parsed=parsed,
        raw_audit=audit,
        api_meta=api_meta or {},
    )
    return get_resolved_audit_payload(audit_row["id"])


def get_resolved_audit(audit_id: int, include_topology_png: bool = False) -> dict[str, Any]:
    audit_row = db.get_audit(audit_id)
    if not audit_row:
        raise HTTPException(status_code=404, detail=f"Auditoria #{audit_id} não encontrada.")
    client_row = db.get_client(audit_row["client_id"])
    if not client_row:
        raise HTTPException(status_code=404, detail="Cliente associado à auditoria não encontrado.")
    overrides = db.list_overrides(audit_id)
    return resolve_audit(audit_row, client_row, overrides, include_topology_png=include_topology_png)


def get_resolved_audit_payload(audit_id: int) -> dict[str, Any]:
    resolved = get_resolved_audit(audit_id, include_topology_png=False)
    return serialize_resolved_for_api(resolved)


def list_audit_summaries(client_id: int | None = None) -> list[dict[str, Any]]:
    rows = db.list_audits(client_id=client_id)
    out = []
    for r in rows:
        raw_audit = json.loads(r["raw_audit_json"])
        # If there are overrides, compute resolved score so history always reflects edits
        if r["overrides_count"] > 0:
            resolved = get_resolved_audit(r["id"], include_topology_png=False)
            score = resolved["audit"]["score"]
            grade = resolved["audit"]["grade"]
            findings_count = len(resolved["audit"]["findings"])
        else:
            score = raw_audit.get("score", 0.0)
            grade = raw_audit.get("grade", "")
            findings_count = len(raw_audit.get("findings", []))

        out.append({
            "id": r["id"],
            "client_id": r["client_id"],
            "client_name": r["client_name"],
            "hostname": r["hostname"],
            "model": r["model"],
            "serial": r["serial"],
            "firmware": r["firmware"],
            "source_type": r["source_type"],
            "source_label": r["source_label"],
            "created_at": r["created_at"],
            "score": score,
            "grade": grade,
            "findings_count": findings_count,
            "overrides_count": r["overrides_count"],
        })
    return out


def compute_snapshot_diff(base_id: int, target_id: int) -> dict[str, Any]:
    """Compara dois snapshots (base -> target): variação CIS, regras e achados."""
    base = get_resolved_audit(base_id)
    target = get_resolved_audit(target_id)

    base_score = float(base["audit"]["score"])
    target_score = float(target["audit"]["score"])
    score_delta = round(target_score - base_score, 1)

    # Regras por ID
    base_pols = {str(p["id"]): p for p in base["policies"]}
    target_pols = {str(p["id"]): p for p in target["policies"]}

    added_policies = [target_pols[pid] for pid in target_pols if pid not in base_pols]
    removed_policies = [base_pols[pid] for pid in base_pols if pid not in target_pols]
    changed_policies = []
    for pid in sorted(set(base_pols) & set(target_pols), key=lambda x: int(x) if x.isdigit() else 0):
        bp, tp = base_pols[pid], target_pols[pid]
        diffs = []
        for fld, lbl in (
            ("status", "Status"),
            ("action", "Ação"),
            ("srcaddr", "Origem"),
            ("dstaddr", "Destino"),
            ("service", "Serviços"),
            ("utm", "UTM/SSL"),
            ("log", "Log"),
        ):
            if bp.get(fld) != tp.get(fld):
                diffs.append({"field": lbl, "before": bp.get(fld), "after": tp.get(fld)})
        if diffs:
            changed_policies.append({
                "id": tp["id"],
                "name": tp["name"],
                "pair": tp["pair"],
                "changes": diffs,
            })

    # Achados ativos por (categoria, titulo)
    base_findings = {(f.get("categoria", ""), f.get("titulo", "")): f for f in base["audit"]["findings"]}
    target_findings = {(f.get("categoria", ""), f.get("titulo", "")): f for f in target["audit"]["findings"]}

    resolved_findings = [base_findings[k] for k in base_findings if k not in target_findings]
    new_findings = [target_findings[k] for k in target_findings if k not in base_findings]
    persisting_findings = [target_findings[k] for k in target_findings if k in base_findings]

    # Critérios CIS alterados
    base_crit = {c["id"]: c for c in base["audit"]["criteria"]}
    target_crit = {c["id"]: c for c in target["audit"]["criteria"]}
    criteria_changes = []
    for cid, tc in target_crit.items():
        bc = base_crit.get(cid)
        if bc and (bc["status"] != tc["status"] or bc["pontos_obtidos"] != tc["pontos_obtidos"]):
            criteria_changes.append({
                "id": cid,
                "criterio": tc["criterio"],
                "before_status": bc["status"],
                "after_status": tc["status"],
                "before_pts": bc["pontos_obtidos"],
                "after_pts": tc["pontos_obtidos"],
                "peso_max": tc["peso_max"],
            })

    return {
        "base": {
            "id": base["audit_id"],
            "hostname": base["parsed"]["hostname"],
            "firmware": base["parsed"]["firmware"],
            "created_at": base["created_at"],
            "score": base_score,
            "grade": base["audit"]["grade"],
            "policies_count": len(base["policies"]),
            "findings_count": len(base["audit"]["findings"]),
        },
        "target": {
            "id": target["audit_id"],
            "hostname": target["parsed"]["hostname"],
            "firmware": target["parsed"]["firmware"],
            "created_at": target["created_at"],
            "score": target_score,
            "grade": target["audit"]["grade"],
            "policies_count": len(target["policies"]),
            "findings_count": len(target["audit"]["findings"]),
        },
        "score_delta": score_delta,
        "firmware_changed": base["parsed"]["firmware"] != target["parsed"]["firmware"],
        "criteria_changes": criteria_changes,
        "policies": {
            "added": added_policies,
            "removed": removed_policies,
            "changed": changed_policies,
        },
        "findings": {
            "resolved": resolved_findings,
            "new": new_findings,
            "persisting_count": len(persisting_findings),
        },
    }
