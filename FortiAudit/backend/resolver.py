from copy import deepcopy
from html import escape
import json
from typing import Any

import pandas as pd

from engine.panorama_view import render_panorama_html
from engine.topology_builder import (
    build_inter_vlan_matrix,
    build_mermaid_topology,
    build_topology_png,
)

DEFAULT_EXPORT_CONFIG: dict[str, Any] = {
    "sections": {
        "identification": True,
        "summary": True,
        "criteria": True,
        "topology": True,
        "inter_vlan": True,
        "findings": True,
        "interfaces_sheet": True,
        "policies_sheet": True,
    },
    "slides": [1, 2, 3, 4, 5, 6, 7, 8],
    "rules_doc_title": "",
    "rules_doc_notes": "",
    "rules_view_mode": "cards",
}

SEV_ORDER = {"Crítica": 0, "Alta": 1, "Média": 2, "Baixa": 3}
DEFAULT_HORIZON = {"Crítica": "30d", "Alta": "60d", "Média": "90d", "Baixa": "90d"}


def apply_panorama_edits(
    html: str,
    title: str,
    notes: str,
    logo_b64: str,
    footer_text: str,
) -> str:
    if title.strip() and title.strip() != "Panorama de Segurança do Firewall":
        html = html.replace(
            "<h1>Panorama de Segurança do Firewall</h1>",
            f"<h1>{escape(title.strip())}</h1>",
            1,
        )

    if logo_b64:
        img_tag = (
            f'<img src="{logo_b64}" alt="Logo" '
            f'style="max-height:56px;max-width:154px;object-fit:contain;" />'
        )
        html = html.replace("Espaço para o logo da empresa", img_tag, 1)

    extra_html = ""
    if notes.strip():
        notes_br = escape(notes.strip()).replace("\n", "<br>")
        extra_html += (
            '<div class="panel" style="border-left:4px solid #1f3a5f;">'
            "<h2>Observações e Parecer do Analista</h2>"
            f'<div style="font-size:12.5px;line-height:1.5;color:#1e293b;">{notes_br}</div>'
            "</div>"
        )

    if footer_text.strip():
        extra_html += (
            '<div style="text-align:center;color:#64748b;font-size:11px;'
            'margin-top:10px;padding-top:8px;border-top:1px solid #e2e8f0;">'
            f"{escape(footer_text.strip())}</div>"
        )

    if extra_html and "</body>" in html:
        html = html.replace("</body>", f"{extra_html}\n</body>", 1)
    return html


def build_enriched_policies(
    parsed: dict[str, Any],
    audit: dict[str, Any],
    hits_map: dict[str, int],
    policy_overrides: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    wan_names = {i["name"].lower() for i in parsed.get("interfaces", []) if i.get("role") == "wan"}
    shadow_ids: set[int] = set()
    for sr in audit.get("deep_insights", {}).get("shadow_rules", []):
        for key in ("shadowed_id", "policy_id", "id"):
            val = sr.get(key)
            if val is not None and str(val).isdigit():
                shadow_ids.add(int(val))

    pair_seq: dict[str, int] = {}
    out: list[dict[str, Any]] = []

    for global_pos, p in enumerate(parsed.get("policies", []), start=1):
        src_if = ", ".join(p.get("srcintf", [])) or "any"
        dst_if = ", ".join(p.get("dstintf", [])) or "any"
        pair = f"{src_if} → {dst_if}"
        pair_seq[pair] = pair_seq.get(pair, 0) + 1

        is_active = p.get("status") == "enable"
        is_accept = p.get("action") == "accept"
        src_l = {x.lower() for x in p.get("srcaddr", [])}
        dst_l = {x.lower() for x in p.get("dstaddr", [])}
        svc_l = {x.lower() for x in p.get("service", [])}
        dst_if_l = {x.lower() for x in p.get("dstintf", [])}

        is_wan_out = bool(dst_if_l & wan_names) or any("wan" in x or "sd-wan" in x for x in dst_if_l)
        has_utm = p.get("utm_status") == "enable" or any(
            p.get(k) for k in ("av_profile", "ips_sensor", "webfilter", "app_list")
        )
        has_ssl = bool(p.get("ssl_ssh"))

        flags: list[str] = []
        is_permissive = False
        is_no_utm_wan = False
        is_no_log = False
        is_shadow = int(p["id"]) in shadow_ids if str(p.get("id", "")).isdigit() else False
        hit_val = hits_map.get(str(p["id"])) if hits_map else None

        if not is_active:
            flags.append("Inativa")
        else:
            if is_shadow:
                flags.append("Shadow Rule")
            if is_accept:
                if ("all" in src_l or "any" in src_l) and ("all" in dst_l or "any" in dst_l):
                    flags.append("ALL/ANY Total" if ("all" in svc_l or "any" in svc_l) else "Origem/Destino ALL")
                    is_permissive = True
                elif "all" in svc_l or "any" in svc_l:
                    flags.append("Serviço ALL")
                    is_permissive = True
                if is_wan_out and (not has_utm or not has_ssl):
                    flags.append("WAN sem UTM/SSL")
                    is_no_utm_wan = True
                log_mode = p.get("logtraffic", "utm")
                if log_mode == "disable" or (log_mode == "utm" and not has_utm):
                    flags.append("Sem Log")
                    is_no_log = True
                if has_utm and has_ssl and not is_permissive:
                    flags.append("Protegida (UTM+SSL)")
            if hits_map and hit_val == 0:
                flags.append("0 Hits (API)")

        utm_list = []
        if p.get("av_profile"):
            utm_list.append(f"AV:{p['av_profile']}")
        if p.get("ips_sensor"):
            utm_list.append(f"IPS:{p['ips_sensor']}")
        if p.get("webfilter"):
            utm_list.append(f"WF:{p['webfilter']}")
        if p.get("app_list"):
            utm_list.append(f"APP:{p['app_list']}")
        if p.get("ssl_ssh"):
            utm_list.append(f"SSL:{p['ssl_ssh']}")

        src_addr_s = ", ".join(p.get("srcaddr", [])) or "all"
        dst_addr_s = ", ".join(p.get("dstaddr", [])) or "all"
        svc_s = ", ".join(p.get("service", [])) or "ALL"
        if not is_active:
            default_desc = f"Regra desabilitada entre {src_if} e {dst_if} ({svc_s}); não processa tráfego."
        else:
            verb = "Permite" if is_accept else "Bloqueia"
            nat_s = " com NAT" if p.get("nat") == "enable" else ""
            default_desc = f"{verb} tráfego de {src_addr_s} ({src_if}) para {dst_addr_s} ({dst_if}) em {svc_s}{nat_s}."

        ov = policy_overrides.get(str(p["id"]), {})
        custom_tags = ov.get("custom_tags", [])
        if isinstance(custom_tags, str):
            custom_tags = [t.strip() for t in custom_tags.split(",") if t.strip()]

        out.append({
            "include": bool(ov["include"]) if "include" in ov else True,
            "ord_pair": pair_seq[pair],
            "ord_global": global_pos,
            "pair": pair,
            "id": p["id"],
            "name": p["name"],
            "status": "Ativa" if is_active else "Desabilitada",
            "action": p.get("action", "deny").upper(),
            "flags": flags,
            "description": ov.get("description", default_desc),
            "original_description": default_desc,
            "owner": ov.get("owner", "TI / Infraestrutura"),
            "custom_tags": custom_tags,
            "overridden": bool(ov),
            "srcaddr": src_addr_s,
            "dstaddr": dst_addr_s,
            "service": svc_s,
            "nat": "Sim" if p.get("nat") == "enable" else "Não",
            "utm": ", ".join(utm_list) if utm_list else "Nenhum",
            "log": p.get("logtraffic", "utm").upper(),
            "hits": hit_val,
            "comments": p.get("comments") or "",
            "is_permissive": is_permissive,
            "is_no_utm_wan": is_no_utm_wan,
            "is_no_log": is_no_log,
            "is_shadow": is_shadow,
            "is_zero_hit": (is_active and hit_val == 0),
            "has_alert": any(f not in {"Protegida (UTM+SSL)", "Inativa"} for f in flags),
        })
    return out


def _recompute_cis_score(criteria: list[dict[str, Any]]) -> dict[str, Any]:
    evaluated = [c for c in criteria if c.get("status") != "Não avaliado"]
    peso_aplicavel = round(sum(float(c.get("peso_max", 0)) for c in evaluated), 2)
    pontos_obtidos = round(sum(float(c.get("pontos_obtidos", 0)) for c in evaluated), 2)
    score_final = round((pontos_obtidos / peso_aplicavel) * 100.0, 1) if peso_aplicavel > 0 else 0.0
    grade = (
        "Excelente"
        if score_final >= 90
        else ("Bom" if score_final >= 75 else ("Atenção" if score_final >= 55 else "Crítico"))
    )
    cobertura_pct = round((peso_aplicavel / 100.0) * 100)
    formula_texto = (
        f"Score = ({round(pontos_obtidos, 1)} pts obtidos ÷ {round(peso_aplicavel, 1)} pts avaliados)"
        f" × 100 = {score_final}/100"
    )
    return {
        "score": score_final,
        "grade": grade,
        "pontos_obtidos": round(pontos_obtidos, 1),
        "peso_aplicavel": round(peso_aplicavel, 1),
        "cobertura_pct": cobertura_pct,
        "formula_texto": formula_texto,
    }


def _extract_topology_nodes(parsed: dict[str, Any]) -> list[dict[str, str]]:
    nodes: list[dict[str, str]] = [
        {"key": "__fw__", "kind": "FortiGate", "default_label": parsed.get("hostname", "FortiGate"), "status": "up"}
    ]
    seen = {"__fw__"}
    for i in parsed.get("interfaces", []):
        if i.get("role") == "wan" and i["name"] not in seen:
            seen.add(i["name"])
            def_lbl = f"{i['name']} ({i['alias']})" if i.get("alias") and i["alias"] != i["name"] else i["name"]
            nodes.append({"key": i["name"], "kind": "WAN", "default_label": def_lbl, "status": i.get("status", "up")})
    for m in parsed.get("sdwan", {}).get("members", []):
        if_name = m.get("interface", "")
        if if_name and if_name not in seen:
            seen.add(if_name)
            nodes.append({"key": if_name, "kind": "SD-WAN", "default_label": if_name, "status": "up"})
    for v in parsed.get("vlans", []):
        if v["name"] not in seen:
            seen.add(v["name"])
            nodes.append({
                "key": v["name"],
                "kind": f"VLAN {v.get('vlan_id', '')}",
                "default_label": v.get("alias") or v["name"],
                "status": v.get("status", "up"),
            })
    for vip in parsed.get("vips", []):
        if vip["name"] not in seen:
            seen.add(vip["name"])
            nodes.append({"key": vip["name"], "kind": "VIP", "default_label": vip["name"], "status": "up"})
    for vpn in parsed.get("vpns_p1", []):
        if vpn["name"] not in seen:
            seen.add(vpn["name"])
            nodes.append({"key": vpn["name"], "kind": "VPN", "default_label": vpn["name"], "status": "up"})
    return nodes


def resolve_audit(
    audit_row: dict[str, Any],
    client_row: dict[str, Any],
    overrides: list[dict[str, Any]],
    include_topology_png: bool = False,
) -> dict[str, Any]:
    """
    Mescla snapshot bruto imutável (raw_parsed_json + raw_audit_json) com todos os
    overrides pontuais persistidos em SQLite e recalcula Score CIS / KPIs / Topologia / Panorama.
    """
    parsed: dict[str, Any] = json.loads(audit_row["raw_parsed_json"])
    audit: dict[str, Any] = json.loads(audit_row["raw_audit_json"])
    api_meta: dict[str, Any] = json.loads(audit_row.get("api_meta_json") or "{}")

    by_scope: dict[str, dict[str, dict[str, Any]]] = {}
    for ov in overrides:
        patch = ov["patch"] if "patch" in ov else json.loads(ov["patch_json"])
        by_scope.setdefault(ov["scope"], {})[str(ov["item_key"])] = patch

    # 1. Inventory overrides (interfaces / vlans / vips / vpns)
    iface_ovs = by_scope.get("interface", {})
    for iface in parsed.get("interfaces", []):
        ov = iface_ovs.get(iface["name"], {})
        iface["business_note"] = ov.get("business_note", "")
        if ov.get("alias"):
            iface["original_alias"] = iface["alias"]
            iface["alias"] = ov["alias"]
        iface["overridden"] = bool(ov)
    for vlan in parsed.get("vlans", []):
        ov = iface_ovs.get(vlan["name"], {})
        vlan["business_note"] = ov.get("business_note", "")
        if ov.get("alias"):
            vlan["original_alias"] = vlan["alias"]
            vlan["alias"] = ov["alias"]
        vlan["overridden"] = bool(ov)

    vip_ovs = by_scope.get("vip", {})
    for vip in parsed.get("vips", []):
        ov = vip_ovs.get(vip["name"], {})
        vip["business_note"] = ov.get("business_note", "")
        vip["overridden"] = bool(ov)

    vpn_ovs = by_scope.get("vpn", {})
    for vpn in parsed.get("vpns_p1", []):
        ov = vpn_ovs.get(vpn["name"], {})
        vpn["business_note"] = ov.get("business_note", "")
        vpn["overridden"] = bool(ov)

    # 2. Firmware / CVE Triage overrides
    cve_ovs = by_scope.get("cve", {})
    fw_check = audit.setdefault("deep_insights", {}).setdefault("firmware_check", {})
    matched_cves = fw_check.get("matched_cves", [])
    resolved_active_cves = []
    for cve in matched_cves:
        cid = str(cve.get("cve", ""))
        ov = cve_ovs.get(cid, {})
        triage = ov.get("triage_status", "Aberto")
        cve["triage_status"] = triage
        cve["justification"] = ov.get("justification", "")
        cve["upgrade_plan"] = ov.get("upgrade_plan", "")
        cve["overridden"] = bool(ov)
        if (
            cve.get("module_exposed", True)
            and str(cve.get("effective_severity", "")).startswith(("Crítica", "Alta"))
            and triage not in {"Mitigado", "Falso Positivo"}
        ):
            resolved_active_cves.append(cve)
    fw_check["active_critical_cves"] = resolved_active_cves

    # 3. Criteria CIS overrides + Recalculation
    crit_ovs = by_scope.get("criterion", {})
    for c in audit.get("criteria", []):
        cid = str(c["id"])
        c["original_status"] = c["status"]
        c["original_pontos"] = float(c["pontos_obtidos"])
        c["justificativa"] = ""
        c["overridden"] = False

        if cid in crit_ovs:
            ov = crit_ovs[cid]
            new_status = ov.get("status", c["status"])
            peso_max = float(c.get("peso_max", 0))
            if "pontos_obtidos" in ov and ov["pontos_obtidos"] is not None:
                new_pts = max(0.0, min(peso_max, float(ov["pontos_obtidos"])))
            else:
                if new_status == "Aprovado":
                    new_pts = peso_max
                elif new_status == "Parcial":
                    new_pts = round(peso_max * 0.5, 2)
                else:
                    new_pts = 0.0
            c["status"] = new_status
            c["pontos_obtidos"] = round(new_pts, 2)
            c["justificativa"] = ov.get("justificativa", "")
            c["overridden"] = True

    score_metrics = _recompute_cis_score(audit.get("criteria", []))
    audit.update(score_metrics)

    # 4. Findings (Auto + Overrides + Manual Findings)
    finding_ovs = by_scope.get("finding", {})
    manual_ovs = by_scope.get("manual_finding", {})
    all_findings: list[dict[str, Any]] = []

    for idx, raw_f in enumerate(audit.get("findings", []), start=1):
        fkey = f"auto_{idx}"
        f = deepcopy(raw_f)
        f["key"] = fkey
        f["origin"] = "auto"
        f["hidden"] = False
        f["overridden"] = False
        f["order"] = idx
        f["horizon"] = DEFAULT_HORIZON.get(f.get("severidade", "Média"), "90d")
        f["original"] = deepcopy(raw_f)

        if fkey in finding_ovs:
            ov = finding_ovs[fkey]
            for field in (
                "severidade",
                "categoria",
                "titulo",
                "linguagem_simples",
                "detalhe_tecnico",
                "recomendacao",
                "correcao_cli",
                "referencia",
                "horizon",
                "hidden",
                "order",
            ):
                if field in ov and ov[field] is not None:
                    f[field] = ov[field]
            f["overridden"] = True
        all_findings.append(f)

    next_order = len(all_findings) + 1
    for mkey, mp in manual_ovs.items():
        all_findings.append({
            "key": mkey,
            "origin": "manual",
            "severidade": mp.get("severidade", "Média"),
            "categoria": mp.get("categoria", "Parecer Manual"),
            "titulo": mp.get("titulo", "Achado Manual"),
            "linguagem_simples": mp.get("linguagem_simples", ""),
            "detalhe_tecnico": mp.get("detalhe_tecnico", ""),
            "recomendacao": mp.get("recomendacao", ""),
            "correcao_cli": mp.get("correcao_cli", ""),
            "referencia": mp.get("referencia", "Análise Especialista"),
            "horizon": mp.get("horizon", "30d"),
            "hidden": bool(mp.get("hidden", False)),
            "order": int(mp.get("order", next_order)),
            "overridden": True,
        })
        next_order += 1

    all_findings.sort(key=lambda x: (int(x.get("order", 999)), SEV_ORDER.get(x.get("severidade", "Baixa"), 9)))
    active_findings = [f for f in all_findings if not f.get("hidden")]
    audit["findings"] = active_findings

    # 5. Policies Top-Down with inline overrides
    hits_map = api_meta.get("policy_hits", {})
    policy_ovs = by_scope.get("policy", {})
    policies = build_enriched_policies(parsed, audit, hits_map, policy_ovs)

    # 6. Meta overrides (Panorama / Executive Summary / Logo / Footer)
    meta_ov = by_scope.get("meta", {}).get("global", {})
    wans_active = [i for i in parsed.get("interfaces", []) if i.get("role") == "wan" and i.get("status") != "down"]
    crit_high = sum(1 for f in active_findings if f.get("severidade") in {"Crítica", "Alta"})
    default_summary = (
        f"O firewall {parsed.get('hostname', 'FortiGate')} ({parsed.get('model', 'N/D')}) gerencia {len(wans_active)} link(s) WAN, "
        f"{len(parsed.get('vlans', []))} VLAN(s) e {len(parsed.get('policies', []))} política(s). "
        f"Foram identificados {crit_high} ponto(s) de atenção críticos/altos que merecem decisão da gestão."
    )
    client_display = meta_ov.get("client_display") or client_row.get("name") or "Matriz"
    default_footer = client_row.get("default_footer") or "© Copyright: FortiAudit"
    default_logo = client_row.get("logo_b64") or ""
    meta = {
        "client_display": client_display,
        "title": meta_ov.get("title") or "Panorama de Segurança do Firewall",
        "summary": meta_ov["summary"] if "summary" in meta_ov else default_summary,
        "notes": meta_ov.get("notes", ""),
        "footer": meta_ov["footer"] if "footer" in meta_ov else default_footer,
        "logo_b64": meta_ov["logo_b64"] if "logo_b64" in meta_ov else default_logo,
        "overridden": bool(meta_ov),
    }

    # 7. Topology overrides
    topo_ov = by_scope.get("topology", {}).get("config", {})
    node_labels: dict[str, str] = dict(topo_ov.get("node_labels", {}))
    hide_inactive: bool = bool(topo_ov.get("hide_inactive", True))
    hidden_nodes: list[str] = list(topo_ov.get("hidden_nodes", []))
    mermaid_theme: str = str(topo_ov.get("mermaid_theme", "default"))

    mermaid_code = build_mermaid_topology(
        parsed,
        node_labels=node_labels,
        hide_inactive=hide_inactive,
        hidden_nodes=hidden_nodes,
    )
    inter_vlan_df: pd.DataFrame = build_inter_vlan_matrix(parsed)
    inter_vlan_data = {
        "columns": list(inter_vlan_df.columns) if not inter_vlan_df.empty else [],
        "rows": [
            {"source": str(idx), "values": [str(inter_vlan_df.loc[idx, col]) for col in inter_vlan_df.columns]}
            for idx in inter_vlan_df.index
        ] if not inter_vlan_df.empty else [],
    }
    topology_png_bytes = (
        build_topology_png(
            parsed,
            node_labels=node_labels,
            hide_inactive=hide_inactive,
            hidden_nodes=hidden_nodes,
        )
        if include_topology_png
        else b""
    )

    # 8. Export Studio Config
    exp_ov = by_scope.get("export_config", {}).get("config", {})
    export_config = {
        "sections": {**DEFAULT_EXPORT_CONFIG["sections"], **exp_ov.get("sections", {})},
        "slides": exp_ov.get("slides", list(DEFAULT_EXPORT_CONFIG["slides"])),
        "rules_doc_title": exp_ov.get("rules_doc_title") or f"Relação de Regras de Firewall — {client_display}",
        "rules_doc_notes": exp_ov.get("rules_doc_notes", ""),
        "rules_view_mode": exp_ov.get("rules_view_mode", "cards"),
        "overridden": bool(exp_ov),
    }

    # 9. Panorama HTML (ready for live preview & PDF/HTML export)
    raw_panorama = render_panorama_html(parsed, audit, client_display, meta["summary"])
    panorama_html = apply_panorama_edits(
        html=raw_panorama,
        title=meta["title"],
        notes=meta["notes"],
        logo_b64=meta["logo_b64"],
        footer_text=meta["footer"],
    )

    overrides_summary = [
        {"scope": ov["scope"], "item_key": ov["item_key"], "updated_at": ov["updated_at"]}
        for ov in overrides
    ]

    return {
        "audit_id": audit_row["id"],
        "client_id": client_row["id"],
        "client": {
            "id": client_row["id"],
            "name": client_row["name"],
            "logo_b64": client_row.get("logo_b64", ""),
            "default_footer": client_row.get("default_footer", "© Copyright: FortiAudit"),
            "notes": client_row.get("notes", ""),
        },
        "source_type": audit_row["source_type"],
        "source_label": audit_row["source_label"],
        "created_at": audit_row["created_at"],
        "kb_size": round(len((audit_row.get("raw_cli") or "").encode("utf-8")) / 1024, 1),
        "meta": meta,
        "parsed": parsed,
        "audit": audit,
        "all_findings": all_findings,
        "policies": policies,
        "api_meta": api_meta,
        "topology": {
            "mermaid_code": mermaid_code,
            "node_labels": node_labels,
            "hide_inactive": hide_inactive,
            "hidden_nodes": hidden_nodes,
            "mermaid_theme": mermaid_theme,
            "nodes": _extract_topology_nodes(parsed),
            "overridden": bool(topo_ov),
        },
        "inter_vlan": inter_vlan_data,
        "inter_vlan_df": inter_vlan_df,
        "topology_png_bytes": topology_png_bytes,
        "panorama_html": panorama_html,
        "export_config": export_config,
        "overrides_count": len(overrides),
        "overrides_summary": overrides_summary,
    }


def serialize_resolved_for_api(resolved: dict[str, Any]) -> dict[str, Any]:
    """Remove objetos não serializáveis em JSON (DataFrame / bytes) mantendo tudo que a SPA precisa."""
    out = {k: v for k, v in resolved.items() if k not in {"inter_vlan_df", "topology_png_bytes"}}
    # Avoid shipping bloated raw fields inside parsed while keeping all needed lists
    parsed = out["parsed"]
    out["parsed"] = {
        "vendor": parsed.get("vendor", "Fortinet (FortiGate)"),
        "hostname": parsed.get("hostname", "FortiGate"),
        "model": parsed.get("model", "N/D"),
        "serial": parsed.get("serial", "N/D"),
        "firmware": parsed.get("firmware", "N/D"),
        "firmware_semver": parsed.get("firmware_semver") or "—",
        "vdom_mode": parsed.get("vdom_mode", "Não informado"),
        "interfaces": parsed.get("interfaces", []),
        "vlans": parsed.get("vlans", []),
        "vips": parsed.get("vips", []),
        "vpns_p1": parsed.get("vpns_p1", []),
        "vpns_p2": parsed.get("vpns_p2", []),
        "sdwan": parsed.get("sdwan", {}),
        "admins": parsed.get("admins", []),
        "policies_count": len(parsed.get("policies", [])),
    }
    return out
