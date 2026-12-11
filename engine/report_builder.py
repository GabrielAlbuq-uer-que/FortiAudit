import io
import json
from datetime import datetime

import openpyxl
import pandas as pd
import requests
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Image as RLImage
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def generate_ollama_summary(
    parsed: dict,
    audit: dict,
    model: str = "qwen2.5:3b",
    base_url: str = "http://localhost:11434",
) -> str:
    bullet_findings = "\n".join(
        f"- [{f['severidade']}] {f['titulo']}: {f['detalhe_tecnico']}"
        for f in audit["findings"][:10]
    )
    prompt = f"""Você é um arquiteto de cibersegurança especialista em FortiGate.
Elabore um parecer executivo curto (máximo 12 linhas) em português do Brasil:
- Modelo/Firmware: {parsed['model']} ({parsed['firmware']}) | Hostname: {parsed['hostname']}
- Score: {audit['score']}/100 ({audit['grade']}) | Cobertura: {audit['cobertura_pct']}%
- Principais achados:
{bullet_findings or 'Nenhum desvio crítico identificado.'}

Estruture em:
1. Diagnóstico Geral (3 linhas sem jargão técnico)
2. Plano de Ação Priorizado (0-15 dias, 30 dias, 60-90 dias)."""

    chunks = []
    with requests.post(
        f"{base_url.rstrip('/')}/api/generate",
        json={
            "model": model,
            "prompt": prompt,
            "stream": True,
            "keep_alive": "10m",
            "options": {"num_predict": 450, "temperature": 0.3},
        },
        stream=True,
        timeout=(10, 120),
    ) as resp:
        resp.raise_for_status()
        for line in resp.iter_lines(decode_unicode=True):
            if not line:
                continue
            data = json.loads(line)
            chunks.append(data.get("response", ""))
            if data.get("done"):
                break
    return "".join(chunks).strip()


def _set_cell_bg(cell, hex_color: str):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), hex_color)
    tc_pr.append(shd)


def _add_styled_table(doc: Document, headers: list[str], rows: list[list], status_col: int | None = None):
    table = doc.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = "Table Grid"
    status_bg = {
        "Crítica": "FCA5A5", "Alta": "FECACA", "Reprovado": "FECACA",
        "Média": "FDE68A", "Parcial": "FDE68A", "Baixa": "BFDBFE",
        "Aprovado": "BBF7D0", "Não avaliado": "E2E8F0",
    }

    for i, h in enumerate(headers):
        _set_cell_bg(table.rows[0].cells[i], "1F3A5F")
        run = table.rows[0].cells[i].paragraphs[0].add_run(str(h))
        run.bold = True
        run.font.size = Pt(8.5)
        run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

    for row in rows:
        cells = table.add_row().cells
        for i, val in enumerate(row):
            txt = str(val if val is not None else "")
            run = cells[i].paragraphs[0].add_run(txt)
            run.font.size = Pt(8.5)
            if status_col is not None and i == status_col and txt in status_bg:
                _set_cell_bg(cells[i], status_bg[txt])
                run.bold = True
    doc.add_paragraph("")


def build_docx_report(
    parsed: dict,
    audit: dict,
    client_name: str,
    topology_png: bytes,
    inter_vlan_df: pd.DataFrame,
    ai_summary: str = "",
    sections: dict[str, bool] | None = None,
) -> bytes:
    sec = sections or {}
    def _on(key: str) -> bool:
        return bool(sec.get(key, True))

    doc = Document()
    now = datetime.now().strftime("%d/%m/%Y %H:%M")
    for section in doc.sections:
        section.top_margin = section.bottom_margin = section.left_margin = section.right_margin = Inches(0.65)

    title = doc.add_heading(f"Documentação e Auditoria FortiGate — {client_name}", level=0)
    for r in title.runs:
        r.font.color.rgb = RGBColor(0x1F, 0x3A, 0x5F)

    sub = doc.add_paragraph()
    sub.add_run(f"Gerado em: {now}   |   Postura: ").bold = True
    r_sc = sub.add_run(f"{audit['score']}/100 ({audit['grade']})")
    r_sc.bold = True
    r_sc.font.color.rgb = RGBColor(0x16, 0xA3, 0x4A) if audit["score"] >= 75 else RGBColor(0xDC, 0x26, 0x26)
    sub.add_run(f"   |   Cobertura: {audit['cobertura_pct']}%")

    p_form = doc.add_paragraph()
    p_form.add_run("Memória de Cálculo: ").bold = True
    p_form.add_run(audit["formula_texto"])

    sec_num = 1
    if _on("identification"):
        doc.add_heading(f"{sec_num}. Identificação e Ciclo de Vida (Firmware / PSIRT)", level=1)
        sec_num += 1
        fw = audit["deep_insights"]["firmware_check"]
        _add_styled_table(
            doc,
            ["Campo", "Valor", "Campo", "Valor"],
            [
                ["Hostname", parsed["hostname"], "Modelo", parsed["model"]],
                ["Nº de Série", parsed["serial"], "Firmware", parsed["firmware"]],
                ["Status da Branch", fw["branch_status"], "Base PSIRT", fw["advisories_updated_at"] or "—"],
                [
                    "Interfaces / VLANs",
                    f"{len(parsed['interfaces'])} / {len(parsed['vlans'])}",
                    "Políticas / VIPs / VPNs",
                    f"{len(parsed['policies'])} / {len(parsed['vips'])} / {len(parsed['vpns_p1'])}",
                ],
            ],
        )

    if _on("summary") and ai_summary and ai_summary.strip():
        doc.add_heading(f"{sec_num}. Resumo Executivo e Parecer do Analista", level=1)
        sec_num += 1
        for paragraph_line in ai_summary.strip().split("\n\n"):
            doc.add_paragraph(paragraph_line.strip())

    if _on("criteria"):
        doc.add_heading(f"{sec_num}. Critérios de Validação do Score (CIS FortiGate)", level=1)
        sec_num += 1
        _add_styled_table(
            doc,
            ["ID", "Pilar", "Critério (Ref.)", "Status", "Pts", "Evidência"],
            [
                [
                    c["id"],
                    c["pilar"],
                    f"{c['criterio']} ({c['referencia']})",
                    c["status"],
                    f"{c['pontos_obtidos']:.1f}/{c['peso_max']}",
                    c["evidencia"] + (f" [Justificativa: {c['justificativa']}]" if c.get("justificativa") else ""),
                ]
                for c in audit["criteria"]
            ],
            status_col=3,
        )

    if _on("topology"):
        doc.add_heading(f"{sec_num}. Topologia Lógica e Matriz Inter-VLAN", level=1)
        topo_num = sec_num
        sec_num += 1
        if topology_png:
            doc.add_picture(io.BytesIO(topology_png), width=Inches(6.9))
            doc.add_paragraph("Diagrama gerado automaticamente a partir das interfaces WAN/SD-WAN, VLANs e VIPs da CLI.")

        if _on("inter_vlan") and not inter_vlan_df.empty:
            doc.add_heading(f"{topo_num}.1 Matriz de Comunicação Inter-VLAN", level=2)
            cols = ["Origem \\ Destino"] + list(inter_vlan_df.columns)
            rows = [[idx] + [inter_vlan_df.loc[idx, c] for c in inter_vlan_df.columns] for idx in inter_vlan_df.index]
            _add_styled_table(doc, cols, rows)

    if _on("findings"):
        doc.add_heading(f"{sec_num}. Pontos de Atenção, Melhorias e Comandos CLI ({len(audit['findings'])} achados)", level=1)
        if not audit["findings"]:
            doc.add_paragraph("Nenhum ponto de atenção selecionado para este relatório.")
        for idx, f in enumerate(audit["findings"], 1):
            hz = f" • Prazo: {f['horizon']}" if f.get("horizon") else ""
            h = doc.add_heading(f"{idx}. [{f['severidade']}] {f['titulo']} — {f['categoria']}{hz}", level=2)
            for r in h.runs:
                r.font.size = Pt(11)
            for lbl, val in [
                ("Impacto para o negócio: ", f["linguagem_simples"]),
                ("Evidência técnica: ", f["detalhe_tecnico"]),
                ("Melhoria recomendada: ", f"{f['recomendacao']} (Ref.: {f['referencia']})"),
            ]:
                p = doc.add_paragraph()
                p.add_run(lbl).bold = True
                p.add_run(str(val or ""))
            if f.get("correcao_cli"):
                r_cli = doc.add_paragraph().add_run(str(f["correcao_cli"]))
                r_cli.font.name = "Courier New"
                r_cli.font.size = Pt(8.5)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _xml_esc(txt: str) -> str:
    return str(txt or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def build_pdf_report(
    parsed: dict,
    audit: dict,
    client_name: str,
    topology_png: bytes,
    inter_vlan_df: pd.DataFrame,
    ai_summary: str = "",
    sections: dict[str, bool] | None = None,
) -> bytes:
    sec = sections or {}
    def _on(key: str) -> bool:
        return bool(sec.get(key, True))

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=1.4 * cm,
        rightMargin=1.4 * cm,
        topMargin=1.5 * cm,
        bottomMargin=1.5 * cm,
        title=f"Auditoria FortiGate - {client_name}",
    )
    styles = getSampleStyleSheet()
    navy = colors.HexColor("#1F3A5F")

    s_title = ParagraphStyle("T", parent=styles["Heading1"], fontSize=16, textColor=navy, spaceAfter=4)
    s_h2 = ParagraphStyle("H2", parent=styles["Heading2"], fontSize=11.5, textColor=navy, spaceBefore=12, spaceAfter=6)
    s_body = ParagraphStyle("B", parent=styles["Normal"], fontSize=8.5, leading=11.5, textColor=colors.HexColor("#1E293B"))
    s_cell = ParagraphStyle("C", parent=styles["Normal"], fontSize=7.5, leading=9.5)
    s_cell_hdr = ParagraphStyle("CH", parent=styles["Normal"], fontSize=7.5, leading=9.5, textColor=colors.white, fontName="Helvetica-Bold")
    s_code = ParagraphStyle(
        "Code",
        parent=styles["Normal"],
        fontName="Courier",
        fontSize=7.5,
        leading=9.5,
        backColor=colors.HexColor("#0F172A"),
        textColor=colors.HexColor("#E2E8F0"),
        leftIndent=6,
        rightIndent=6,
        spaceBefore=4,
        spaceAfter=6,
        borderPadding=5,
    )

    now = datetime.now().strftime("%d/%m/%Y %H:%M")
    story = [
        Paragraph(f"Documentação e Auditoria FortiGate — {_xml_esc(client_name)}", s_title),
        Paragraph(
            f"<b>Data:</b> {now} &nbsp;|&nbsp; <b>Score:</b> {audit['score']}/100 ({_xml_esc(audit['grade'])}) "
            f"&nbsp;|&nbsp; <b>Cobertura:</b> {audit['cobertura_pct']}%",
            s_body,
        ),
        Paragraph(f"<b>Memória de Cálculo:</b> {_xml_esc(audit['formula_texto'])}", s_body),
        Spacer(1, 8),
    ]

    sec_num = 1
    fw = audit["deep_insights"]["firmware_check"]
    if _on("identification"):
        story.append(Paragraph(f"{sec_num}. Identificação do Equipamento e Ciclo de Vida", s_h2))
        sec_num += 1
        t_id = Table(
            [
                [Paragraph("Hostname", s_cell_hdr), Paragraph(_xml_esc(parsed["hostname"]), s_cell), Paragraph("Modelo", s_cell_hdr), Paragraph(_xml_esc(parsed["model"]), s_cell)],
                [Paragraph("Nº de Série", s_cell_hdr), Paragraph(_xml_esc(parsed["serial"]), s_cell), Paragraph("Firmware", s_cell_hdr), Paragraph(_xml_esc(parsed["firmware"]), s_cell)],
                [Paragraph("Branch / EoS", s_cell_hdr), Paragraph(_xml_esc(fw["branch_status"]), s_cell), Paragraph("CVEs Críticos Ativos", s_cell_hdr), Paragraph(str(len(fw["active_critical_cves"])), s_cell)],
            ],
            colWidths=[3.0 * cm, 6.1 * cm, 3.2 * cm, 5.9 * cm],
        )
        t_id.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (0, -1), navy),
                ("BACKGROUND", (2, 0), (2, -1), navy),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("PADDING", (0, 0), (-1, -1), 5),
            ])
        )
        story += [t_id, Spacer(1, 8)]

    if _on("summary") and ai_summary and ai_summary.strip():
        story += [
            Paragraph(f"{sec_num}. Resumo Executivo e Parecer do Analista", s_h2),
            Paragraph(_xml_esc(ai_summary.strip()).replace("\n", "<br/>"), s_body),
            Spacer(1, 6),
        ]
        sec_num += 1

    if _on("criteria"):
        story.append(Paragraph(f"{sec_num}. Critérios de Validação do Score (CIS FortiGate)", s_h2))
        sec_num += 1
        st_bg = {
            "Aprovado": colors.HexColor("#BBF7D0"),
            "Parcial": colors.HexColor("#FDE68A"),
            "Reprovado": colors.HexColor("#FECACA"),
            "Não avaliado": colors.HexColor("#E2E8F0"),
        }
        crit_rows = [[Paragraph(h, s_cell_hdr) for h in ["ID", "Critério (Ref.)", "Status", "Pontos", "Evidência"]]]
        t_style = [
            ("BACKGROUND", (0, 0), (-1, 0), navy),
            ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("PADDING", (0, 0), (-1, -1), 4),
        ]
        for r_idx, c in enumerate(audit["criteria"], start=1):
            ev_txt = c["evidencia"] + (f" [Justificativa: {c['justificativa']}]" if c.get("justificativa") else "")
            crit_rows.append([
                Paragraph(f"<b>{c['id']}</b>", s_cell),
                Paragraph(f"<b>{_xml_esc(c['criterio'])}</b> ({_xml_esc(c['referencia'])})", s_cell),
                Paragraph(f"<b>{_xml_esc(c['status'])}</b>", s_cell),
                Paragraph(f"{c['pontos_obtidos']:.1f}/{c['peso_max']}", s_cell),
                Paragraph(_xml_esc(ev_txt), s_cell),
            ])
            if c["status"] in st_bg:
                t_style.append(("BACKGROUND", (2, r_idx), (2, r_idx), st_bg[c["status"]]))
        t_crit = Table(crit_rows, colWidths=[1.2 * cm, 5.2 * cm, 2.2 * cm, 1.8 * cm, 7.8 * cm], repeatRows=1)
        t_crit.setStyle(TableStyle(t_style))
        story += [t_crit, Spacer(1, 10)]

    if _on("topology"):
        story.append(Paragraph(f"{sec_num}. Topologia Lógica Automática", s_h2))
        sec_num += 1
        if topology_png:
            story += [RLImage(io.BytesIO(topology_png), width=17.8 * cm, height=8.2 * cm, kind="proportional"), Spacer(1, 8)]

    if _on("findings"):
        story.append(Paragraph(f"{sec_num}. Auditoria Profunda, CVEs e Plano de Melhorias ({len(audit['findings'])})", s_h2))
        if not audit["findings"]:
            story.append(Paragraph("Nenhum ponto de atenção selecionado para este relatório.", s_body))
        sev_hex = {"Crítica": "#991B1B", "Alta": "#DC2626", "Média": "#B45309", "Baixa": "#1D4ED8"}
        for idx, f in enumerate(audit["findings"], 1):
            col_h = sev_hex.get(f["severidade"], "#334155")
            hz = f" • Prazo: {f['horizon']}" if f.get("horizon") else ""
            story.append(
                Paragraph(
                    f"<font color='{col_h}'><b>[{_xml_esc(f['severidade'])}]</b></font> "
                    f"<b>{idx}. {_xml_esc(f['titulo'])}</b> "
                    f"<font color='#64748B'>({_xml_esc(f['categoria'])} • {_xml_esc(f['referencia'])}{_xml_esc(hz)})</font>",
                    s_body,
                )
            )
            story.append(Paragraph(f"<b>Impacto:</b> {_xml_esc(f['linguagem_simples'])}", s_body))
            story.append(Paragraph(f"<b>Evidência:</b> {_xml_esc(f['detalhe_tecnico'])}", s_body))
            story.append(Paragraph(f"<b>Recomendação:</b> {_xml_esc(f['recomendacao'])}", s_body))
            if f.get("correcao_cli"):
                story.append(Paragraph(_xml_esc(f["correcao_cli"]).replace("\n", "<br/>"), s_code))
            story.append(Spacer(1, 5))

    doc.build(story)
    return buf.getvalue()


def build_excel_report(
    parsed: dict,
    audit: dict,
    client_name: str,
    inter_vlan_df: pd.DataFrame,
    ai_summary: str = "",
    sections: dict[str, bool] | None = None,
) -> bytes:
    sec = sections or {}
    def _on(key: str) -> bool:
        return bool(sec.get(key, True))

    wb = openpyxl.Workbook()
    header_fill, header_font = PatternFill("solid", fgColor="1F3A5F"), Font(color="FFFFFF", bold=True)
    status_fills = {
        "Crítica": PatternFill("solid", fgColor="FCA5A5"), "Alta": PatternFill("solid", fgColor="FECACA"),
        "Reprovado": PatternFill("solid", fgColor="FECACA"), "Média": PatternFill("solid", fgColor="FDE68A"),
        "Parcial": PatternFill("solid", fgColor="FDE68A"), "Baixa": PatternFill("solid", fgColor="BFDBFE"),
        "Aprovado": PatternFill("solid", fgColor="BBF7D0"), "Não avaliado": PatternFill("solid", fgColor="E2E8F0"),
    }

    def style_sheet(ws, headers, rows, badge_col=None):
        ws.append(headers)
        for c in range(1, len(headers) + 1):
            ws.cell(1, c).fill = header_fill
            ws.cell(1, c).font = header_font
            ws.cell(1, c).alignment = Alignment(horizontal="left", vertical="center")
        for r_idx, row in enumerate(rows, start=2):
            ws.append(row)
            if badge_col and row[badge_col - 1] in status_fills:
                ws.cell(r_idx, badge_col).fill = status_fills[row[badge_col - 1]]
                ws.cell(r_idx, badge_col).font = Font(bold=True)
        for col in ws.columns:
            ws.column_dimensions[get_column_letter(col[0].column)].width = min(
                max((len(str(c.value or "")) for c in col), default=12) + 4, 58
            )
        ws.freeze_panes = "A2"
        if rows:
            ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{len(rows) + 1}"

    fw = audit["deep_insights"]["firmware_check"]
    ws_sum = wb.active
    ws_sum.title = "Visão Geral"
    overview_rows = [
        ["Cliente", client_name],
        ["Data", datetime.now().strftime("%d/%m/%Y %H:%M")],
        ["Score de Segurança", f"{audit['score']}/100 ({audit['grade']})"],
        ["Fórmula", audit["formula_texto"]],
        ["Cobertura", f"{audit['cobertura_pct']}%"],
        ["Hostname / Modelo", f"{parsed['hostname']} / {parsed['model']}"],
        ["Firmware / Branch", f"{parsed['firmware']} ({fw['branch_status']})"],
        ["CVEs Críticos Ativos", len(fw["active_critical_cves"])],
        ["Shadow Rules / VIPs Órfãos", f"{len(audit['deep_insights']['shadow_rules'])} / {len(audit['deep_insights']['orphan_vips'])}"],
    ]
    if _on("summary") and ai_summary and ai_summary.strip():
        overview_rows.append(["Resumo / Observações do Analista", ai_summary.strip()])
    style_sheet(ws_sum, ["Indicador", "Valor"], overview_rows)

    if _on("criteria"):
        style_sheet(
            wb.create_sheet("1. Critérios do Score"),
            ["ID", "Pilar", "Critério", "Referência", "Status", "Pts Obtidos", "Peso Máx.", "Regra", "Evidência", "Justificativa"],
            [
                [c["id"], c["pilar"], c["criterio"], c["referencia"], c["status"], c["pontos_obtidos"], c["peso_max"], c["regra_calculo"], c["evidencia"], c.get("justificativa", "")]
                for c in audit["criteria"]
            ],
            badge_col=5,
        )
    if _on("findings"):
        style_sheet(
            wb.create_sheet("2. Melhorias e CVEs"),
            ["Severidade", "Prazo", "Categoria", "Ponto de Atenção", "Impacto", "Evidência", "Recomendação", "Correção CLI", "Referência"],
            [
                [f["severidade"], f.get("horizon", ""), f["categoria"], f["titulo"], f["linguagem_simples"], f["detalhe_tecnico"], f["recomendacao"], f.get("correcao_cli", ""), f["referencia"]]
                for f in audit["findings"]
            ],
            badge_col=1,
        )
    if _on("interfaces_sheet"):
        style_sheet(
            wb.create_sheet("3. Interfaces e VLANs"),
            ["Interface", "Alias", "Papel", "SD-WAN", "VLAN ID", "Pai", "IP", "CIDR", "Allowaccess", "Descrição de Negócio"],
            [
                [i["name"], i["alias"], i["role"].upper(), "Sim" if i["sdwan_member"] else "Não", i["vlan_id"] or "—", i["parent"], i["ip"], i["cidr"], ", ".join(i["allowaccess"]) or "Nenhum", i.get("business_note", "")]
                for i in parsed["interfaces"]
            ],
        )
    if _on("policies_sheet"):
        style_sheet(
            wb.create_sheet("4. Políticas de Firewall"),
            ["ID", "Nome", "Status", "Ação", "Int. Origem", "Int. Destino", "End. Origem", "End. Destino", "Serviços", "NAT", "UTM", "SSL/SSH", "Log"],
            [
                [
                    p["id"],
                    p["name"],
                    "Ativa" if p["status"] == "enable" else "Desabilitada",
                    p["action"].upper(),
                    ", ".join(p["srcintf"]),
                    ", ".join(p["dstintf"]),
                    ", ".join(p["srcaddr"]),
                    ", ".join(p["dstaddr"]),
                    ", ".join(p["service"]),
                    "Sim" if p["nat"] == "enable" else "Não",
                    p.get("utm_status", "disable").upper(),
                    p.get("ssl_ssh") or "Nenhum",
                    p.get("logtraffic", "utm").upper(),
                ]
                for p in parsed.get("policies", [])
            ],
        )

    if _on("inter_vlan") and not inter_vlan_df.empty:
        style_sheet(
            wb.create_sheet("5. Matriz Inter-VLAN"),
            ["Origem \\ Destino"] + list(inter_vlan_df.columns),
            [[idx] + [inter_vlan_df.loc[idx, c] for c in inter_vlan_df.columns] for idx in inter_vlan_df.index],
        )

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()