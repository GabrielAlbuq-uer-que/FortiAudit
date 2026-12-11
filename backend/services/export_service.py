import base64
from datetime import datetime
from html import escape
import io
import re
from typing import Any

from fastapi import HTTPException
import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from backend.services.audit_service import get_resolved_audit
from engine.report_builder import build_docx_report, build_excel_report, build_pdf_report

try:
    from weasyprint import HTML as WeasyHTML
except Exception:
    WeasyHTML = None

try:
    from engine.slides_builder import build_pptx_presentation
except Exception:
    build_pptx_presentation = None


def get_export_capabilities() -> dict[str, bool]:
    return {
        "weasyprint": WeasyHTML is not None,
        "pptx": build_pptx_presentation is not None,
    }


def _safe_slug(name: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", (name or "cliente").strip().lower()).strip("_")
    return slug or "fortigate"


def _combined_summary(meta: dict[str, Any]) -> str:
    summary = (meta.get("summary") or "").strip()
    notes = (meta.get("notes") or "").strip()
    if notes:
        return f"{summary}\n\nObservações do Analista:\n{notes}" if summary else notes
    return summary


def export_audit_deliverable(audit_id: int, fmt: str) -> tuple[bytes, str, str]:
    """
    Gera o entregável solicitado aplicando todos os overrides pontuais e a configuração
    do Estúdio de Relatórios. Retorna (content_bytes, media_type, filename).
    """
    needs_png = fmt in {"pdf", "docx", "pptx", "topology_png"}
    resolved = get_resolved_audit(audit_id, include_topology_png=needs_png)

    parsed = resolved["parsed"]
    audit = resolved["audit"]
    meta = resolved["meta"]
    exp_cfg = resolved["export_config"]
    sections = exp_cfg["sections"]
    slides = exp_cfg["slides"]
    client = meta["client_display"]
    safe = _safe_slug(client)
    combined = _combined_summary(meta)

    if fmt == "pdf":
        data = build_pdf_report(
            parsed,
            audit,
            client,
            resolved["topology_png_bytes"],
            resolved["inter_vlan_df"],
            combined,
            sections=sections,
        )
        return data, "application/pdf", f"auditoria_fortigate_{safe}.pdf"

    if fmt == "docx":
        data = build_docx_report(
            parsed,
            audit,
            client,
            resolved["topology_png_bytes"],
            resolved["inter_vlan_df"],
            combined,
            sections=sections,
        )
        return (
            data,
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            f"auditoria_fortigate_{safe}.docx",
        )

    if fmt == "xlsx":
        data = build_excel_report(
            parsed,
            audit,
            client,
            resolved["inter_vlan_df"],
            combined,
            sections=sections,
        )
        return (
            data,
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            f"auditoria_fortigate_{safe}.xlsx",
        )

    if fmt == "pptx":
        if build_pptx_presentation is None:
            raise HTTPException(status_code=501, detail="Módulo slides_builder ou python-pptx não instalado.")
        logo_bytes = None
        logo_b64 = meta.get("logo_b64") or ""
        if "," in logo_b64:
            try:
                logo_bytes = base64.b64decode(logo_b64.split(",", 1)[1])
            except Exception:
                logo_bytes = None
        data = build_pptx_presentation(
            parsed=parsed,
            audit=audit,
            client_name=client,
            topology_png=resolved["topology_png_bytes"],
            title=meta.get("title") or "Panorama de Segurança do Firewall",
            summary_text=meta.get("summary") or "",
            notes_text=meta.get("notes") or "",
            footer_text=meta.get("footer") or "© Copyright: FortiAudit",
            logo_bytes=logo_bytes,
            policy_hits=resolved["api_meta"].get("policy_hits", {}),
            included_slides=slides,
        )
        return (
            data,
            "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            f"apresentacao_fortigate_{safe}.pptx",
        )

    if fmt == "panorama_html":
        return (
            resolved["panorama_html"].encode("utf-8"),
            "text/html; charset=utf-8",
            f"panorama_executivo_{safe}.html",
        )

    if fmt == "panorama_pdf":
        if WeasyHTML is None:
            raise HTTPException(status_code=501, detail="WeasyPrint não está instalado neste ambiente.")
        pdf = WeasyHTML(string=resolved["panorama_html"]).write_pdf()
        return pdf, "application/pdf", f"panorama_executivo_{safe}.pdf"

    if fmt == "topology_png":
        return resolved["topology_png_bytes"], "image/png", f"topologia_{safe}.png"

    raise HTTPException(status_code=404, detail=f"Formato '{fmt}' não suportado.")


def render_rules_export_html(
    resolved: dict[str, Any],
    rules: list[dict[str, Any]],
    doc_title: str,
    doc_notes: str,
    footer_txt: str,
    view_mode: str = "cards",
) -> str:
    parsed = resolved["parsed"]
    client = resolved["meta"]["client_display"]
    now = datetime.now().strftime("%d/%m/%Y %H:%M")
    selected = [r for r in rules if r.get("include", True)]

    pairs_order: list[str] = []
    grouped: dict[str, list[dict[str, Any]]] = {}
    for r in selected:
        pair = r.get("pair", "any → any")
        if pair not in grouped:
            pairs_order.append(pair)
            grouped[pair] = []
        grouped[pair].append(r)

    ativas = sum(1 for r in selected if r.get("status") == "Ativa")
    alertas = sum(1 for r in selected if r.get("has_alert"))

    notes_html = ""
    if doc_notes.strip():
        notes_html = (
            f'<div class="notes"><b>Observações:</b><br>{escape(doc_notes).replace(chr(10), "<br>")}</div>'
        )

    sections_html = ""
    for pair in pairs_order:
        items = grouped[pair]
        if view_mode == "table":
            rows_html = ""
            for r in items:
                all_tags = list(r.get("flags", [])) + list(r.get("custom_tags", []))
                fl = " ".join(f'<span class="b">{escape(str(x))}</span>' for x in all_tags)
                rows_html += (
                    f"<tr><td><b>{r.get('ord_pair')}º</b></td><td>#{r.get('id')}</td>"
                    f"<td><b>{escape(str(r.get('name', '')))}</b><br><small>{escape(str(r.get('description', '')))}</small></td>"
                    f"<td>{escape(str(r.get('action', '')))} / {escape(str(r.get('status', '')))}</td>"
                    f"<td>{escape(str(r.get('srcaddr', '')))}</td><td>{escape(str(r.get('dstaddr', '')))}</td>"
                    f"<td>{escape(str(r.get('service', '')))}</td><td>{fl or 'OK'}</td>"
                    f"<td>{escape(str(r.get('owner', '')))}</td></tr>"
                )
            body = (
                "<table><thead><tr><th>Ord</th><th>ID</th><th>Regra</th><th>Ação</th>"
                "<th>Origem</th><th>Destino</th><th>Serviços</th><th>Postura / Tags</th><th>Área</th></tr></thead>"
                f"<tbody>{rows_html}</tbody></table>"
            )
        else:
            cards = ""
            for r in items:
                all_tags = list(r.get("flags", [])) + list(r.get("custom_tags", []))
                fl = " ".join(f'<span class="b">{escape(str(x))}</span>' for x in all_tags)
                cards += f"""
                <div class="card">
                  <div class="ch">
                    <span class="ord">{r.get('ord_pair')}º</span>
                    <span class="id">ID #{r.get('id')}</span>
                    <b>{escape(str(r.get('name', '')))}</b>
                    <span class="b">{escape(str(r.get('action', '')))}</span>
                    <span class="b">{escape(str(r.get('status', '')))}</span>
                    {fl}
                    <span class="own">{escape(str(r.get('owner', '')))}</span>
                  </div>
                  <p>{escape(str(r.get('description', '')))}</p>
                  <div class="meta">
                    <b>Origem:</b> {escape(str(r.get('srcaddr', '')))} &nbsp;|&nbsp;
                    <b>Destino:</b> {escape(str(r.get('dstaddr', '')))} &nbsp;|&nbsp;
                    <b>Serviços:</b> {escape(str(r.get('service', '')))} &nbsp;|&nbsp;
                    <b>NAT:</b> {escape(str(r.get('nat', '')))} &nbsp;|&nbsp;
                    <b>UTM/SSL:</b> {escape(str(r.get('utm', '')))}
                  </div>
                </div>"""
            body = cards

        sections_html += f"""
        <div class="sec">
          <div class="sh"><span>{escape(pair)}</span><span>{len(items)} regra(s) • Ordem Top-Down ↓</span></div>
          {body}
          <div class="deny"><b>Implicit Deny (ID #0)</b> — Fim da lista deste par de interfaces.</div>
        </div>"""

    return f"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="UTF-8"><style>
@page {{ size: A4 landscape; margin: 10mm; }}
* {{ box-sizing: border-box; font-family: 'Segoe UI', system-ui, sans-serif; }}
body {{ margin: 0; padding: 14px; background: #f8fafc; color: #0f172a; }}
.hero {{ background: #1f3a5f; color: #fff; padding: 18px 22px; border-radius: 10px; margin-bottom: 14px; }}
.hero h1 {{ margin: 0 0 4px; font-size: 20px; }}
.kpis {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin-bottom: 14px; }}
.kpi {{ background: #fff; border: 1px solid #e2e8f0; border-top: 3px solid #1f3a5f; border-radius: 8px; padding: 10px 14px; }}
.kpi b {{ font-size: 20px; display: block; }}
.notes {{ background: #eff6ff; border-left: 4px solid #1f3a5f; padding: 10px 14px; border-radius: 6px; margin-bottom: 14px; font-size: 12px; }}
.sec {{ background: #fff; border: 1px solid #cbd5e1; border-radius: 10px; padding: 12px 14px; margin-bottom: 14px; break-inside: avoid; }}
.sh {{ display: flex; justify-content: space-between; font-weight: 700; color: #1f3a5f; border-bottom: 2px solid #1f3a5f; padding-bottom: 6px; margin-bottom: 10px; }}
.card {{ background: #f8fafc; border: 1px solid #e2e8f0; border-left: 4px solid #1f3a5f; border-radius: 6px; padding: 9px 12px; margin-bottom: 8px; }}
.ch {{ display: flex; gap: 6px; align-items: center; flex-wrap: wrap; font-size: 12px; }}
.ord, .id {{ background: #1f3a5f; color: #fff; padding: 2px 7px; border-radius: 4px; font-weight: 700; font-size: 11px; }}
.ord {{ background: #334155; }}
.b {{ background: #e2e8f0; color: #334155; padding: 2px 7px; border-radius: 10px; font-size: 10.5px; font-weight: 600; }}
.own {{ margin-left: auto; color: #475569; font-size: 11px; }}
.card p {{ margin: 5px 0; font-size: 12px; }}
.meta {{ font-size: 10.5px; color: #475569; border-top: 1px solid #e2e8f0; padding-top: 5px; }}
table {{ width: 100%; border-collapse: collapse; font-size: 11px; margin-bottom: 8px; }}
th {{ background: #1f3a5f; color: #fff; text-align: left; padding: 6px; }}
td {{ border-bottom: 1px solid #e2e8f0; padding: 6px; vertical-align: top; }}
.deny {{ background: #f1f5f9; border: 1px dashed #94a3b8; padding: 6px 10px; border-radius: 6px; font-size: 11px; color: #475569; }}
footer {{ text-align: center; font-size: 11px; color: #64748b; margin-top: 14px; }}
</style></head><body>
<div class="hero"><h1>{escape(doc_title)}</h1>
<small>Cliente: {escape(client)} • FortiGate: {escape(parsed['hostname'])} ({escape(parsed['model'])}) • {now}</small></div>
<div class="kpis">
  <div class="kpi"><b>{len(pairs_order)}</b>Pares de Interface</div>
  <div class="kpi"><b>{len(selected)}</b>Regras Listadas</div>
  <div class="kpi"><b>{ativas}</b>Regras Ativas</div>
  <div class="kpi"><b>{alertas}</b>Com Alertas</div>
</div>
{notes_html}{sections_html}
<footer>{escape(footer_txt)}</footer></body></html>"""


def export_rules_deliverable(
    audit_id: int,
    fmt: str,
    rules_override: list[dict[str, Any]] | None = None,
    doc_title: str | None = None,
    doc_notes: str | None = None,
    footer_txt: str | None = None,
    view_mode: str = "cards",
) -> tuple[bytes, str, str]:
    resolved = get_resolved_audit(audit_id, include_topology_png=False)
    meta = resolved["meta"]
    exp_cfg = resolved["export_config"]
    client = meta["client_display"]
    safe = _safe_slug(client)

    rules = rules_override if rules_override is not None else resolved["policies"]
    selected = [r for r in rules if r.get("include", True)]
    title = doc_title or exp_cfg["rules_doc_title"]
    notes = doc_notes if doc_notes is not None else exp_cfg["rules_doc_notes"]
    footer = footer_txt if footer_txt is not None else meta["footer"]

    if fmt == "html":
        html = render_rules_export_html(resolved, selected, title, notes, footer, view_mode)
        return html.encode("utf-8"), "text/html; charset=utf-8", f"relacao_regras_{safe}.html"

    if fmt == "pdf":
        if WeasyHTML is None:
            raise HTTPException(status_code=501, detail="WeasyPrint não está instalado.")
        html = render_rules_export_html(resolved, selected, title, notes, footer, view_mode)
        return WeasyHTML(string=html).write_pdf(), "application/pdf", f"relacao_regras_{safe}.pdf"

    if fmt == "xlsx":
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Regras Top-Down"
        headers = [
            "Ordem no Par", "Seq. Global", "Par de Interfaces", "ID", "Nome", "Status",
            "Ação", "Alertas", "Tags Customizadas", "Descrição", "Responsável / Área", "Origem",
            "Destino", "Serviços", "NAT", "UTM/SSL", "Log", "Hits (API)", "Comentários",
        ]
        ws.append(headers)
        hf, hfont = PatternFill("solid", fgColor="1F3A5F"), Font(color="FFFFFF", bold=True)
        for i in range(1, len(headers) + 1):
            ws.cell(1, i).fill, ws.cell(1, i).font = hf, hfont
            ws.cell(1, i).alignment = Alignment(horizontal="left", vertical="center")
        for r in selected:
            ws.append([
                r.get("ord_pair"), r.get("ord_global"), r.get("pair"), r.get("id"), r.get("name"),
                r.get("status"), r.get("action"), " | ".join(r.get("flags", [])) or "OK",
                ", ".join(r.get("custom_tags", [])),
                r.get("description"), r.get("owner"), r.get("srcaddr"), r.get("dstaddr"),
                r.get("service"), r.get("nat"), r.get("utm"), r.get("log"),
                r.get("hits") if r.get("hits") is not None else "—", r.get("comments", ""),
            ])
        for col in ws.columns:
            ws.column_dimensions[get_column_letter(col[0].column)].width = min(
                max((len(str(c.value or "")) for c in col), default=10) + 4, 48
            )
        ws.freeze_panes = "A2"
        if selected:
            ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{len(selected) + 1}"
        buf = io.BytesIO()
        wb.save(buf)
        return (
            buf.getvalue(),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            f"relacao_regras_{safe}.xlsx",
        )

    if fmt == "csv":
        headers = [
            "Ordem no Par", "Seq Global", "Par", "ID", "Nome", "Status", "Ação",
            "Alertas", "Tags", "Descrição", "Responsável", "Origem", "Destino",
            "Serviços", "NAT", "UTM/SSL", "Log",
        ]
        lines = [";".join(headers)]
        for r in selected:
            vals = [
                r.get("ord_pair"), r.get("ord_global"), r.get("pair"), r.get("id"), r.get("name"),
                r.get("status"), r.get("action"), " | ".join(r.get("flags", [])) or "OK",
                ", ".join(r.get("custom_tags", [])),
                r.get("description"), r.get("owner"), r.get("srcaddr"), r.get("dstaddr"),
                r.get("service"), r.get("nat"), r.get("utm"), r.get("log"),
            ]
            escaped = ['"' + str(v if v is not None else "").replace('"', '""') + '"' for v in vals]
            lines.append(";".join(escaped))
        csv_bytes = ("\ufeff" + "\n".join(lines)).encode("utf-8")
        return csv_bytes, "text/csv; charset=utf-8", f"relacao_regras_{safe}.csv"

    raise HTTPException(status_code=404, detail="Formato de exportação de regras não suportado.")
