import io
from collections import Counter
from datetime import datetime

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image as PILImage
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

# Paleta executiva FortiAudit
NAVY = RGBColor(0x1F, 0x3A, 0x5F)
DARK_BG = RGBColor(0x0F, 0x17, 0x2A)
TEAL = RGBColor(0x0F, 0x76, 0x6E)
CYAN_ACCENT = RGBColor(0x38, 0xBD, 0xF8)
LIGHT_BG = RGBColor(0xF8, 0xFA, 0xFC)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
TEXT_DARK = RGBColor(0x0F, 0x17, 0x2A)
TEXT_MUTED = RGBColor(0x47, 0x55, 0x69)
BORDER_GRAY = RGBColor(0xCB, 0xD5, 0xE1)

GREEN = RGBColor(0x15, 0x80, 0x3D)
GREEN_BG = RGBColor(0xDC, 0xFC, 0xE7)
AMBER = RGBColor(0xB4, 0x53, 0x09)
AMBER_BG = RGBColor(0xFE, 0xF3, 0xC7)
RED = RGBColor(0xB9, 0x1C, 0x1C)
RED_BG = RGBColor(0xFE, 0xE2, 0xE2)
BLUE = RGBColor(0x1D, 0x4E, 0xD8)
BLUE_BG = RGBColor(0xDB, 0xEA, 0xFE)
SLATE_BG = RGBColor(0xE2, 0xE8, 0xF0)

FONT_FAMILY = "Calibri"


def _trunc(text: object, limit: int) -> str:
    s = str(text or "").strip().replace("\n", " ")
    return s if len(s) <= limit else s[: limit - 1].rstrip() + "…"


def _set_bg(slide, color: RGBColor) -> None:
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def _add_rect(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    fill_color: RGBColor,
    border_color: RGBColor | None = None,
    rounded: bool = False,
):
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    shape = slide.shapes.add_shape(
        shape_type, Inches(left), Inches(top), Inches(width), Inches(height)
    )
    shape.shadow.inherit = False
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill_color
    if border_color is not None:
        shape.line.color.rgb = border_color
        shape.line.width = Pt(1)
    else:
        shape.line.fill.background()
    if rounded and shape.adjustments:
        shape.adjustments[0] = 0.06
    return shape


def _add_text(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    text: str,
    font_size: int = 12,
    bold: bool = False,
    color: RGBColor = TEXT_DARK,
    align: PP_ALIGN = PP_ALIGN.LEFT,
    valign: MSO_ANCHOR = MSO_ANCHOR.TOP,
):
    tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = valign
    tf.margin_left = Inches(0.03)
    tf.margin_right = Inches(0.03)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)
    p = tf.paragraphs[0]
    p.alignment = align
    run = p.add_run()
    run.text = str(text or "")
    run.font.name = FONT_FAMILY
    run.font.size = Pt(font_size)
    run.font.bold = bold
    run.font.color.rgb = color
    return tb


def _add_picture_fit(
    slide, img_bytes: bytes, left: float, top: float, max_w: float, max_h: float
) -> None:
    """Insere imagem mantendo proporção exata dentro da caixa informada."""
    try:
        with PILImage.open(io.BytesIO(img_bytes)) as im:
            w_px, h_px = im.size
        if not w_px or not h_px:
            return
        scale = min(max_w / w_px, max_h / h_px)
        final_w = w_px * scale
        final_h = h_px * scale
        x = left + (max_w - final_w) / 2.0
        y = top + (max_h - final_h) / 2.0
        slide.shapes.add_picture(
            io.BytesIO(img_bytes), Inches(x), Inches(y), width=Inches(final_w), height=Inches(final_h)
        )
    except Exception:
        return


def _add_header_and_footer(
    slide,
    kicker: str,
    title: str,
    client_name: str,
    footer_text: str,
    slide_num: int,
    total_slides: int,
) -> None:
    _set_bg(slide, LIGHT_BG)
    # Faixa superior fina
    _add_rect(slide, 0, 0, 13.333, 0.08, NAVY)
    _add_text(slide, 0.55, 0.22, 9.0, 0.25, kicker.upper(), font_size=10, bold=True, color=TEAL)
    _add_text(slide, 0.55, 0.45, 10.5, 0.48, title, font_size=22, bold=True, color=NAVY)
    _add_text(
        slide,
        10.2,
        0.35,
        2.58,
        0.35,
        _trunc(client_name, 28),
        font_size=11,
        bold=True,
        color=TEXT_MUTED,
        align=PP_ALIGN.RIGHT,
    )
    _add_rect(slide, 0.55, 1.0, 12.23, 0.02, BORDER_GRAY)

    # Rodapé
    _add_rect(slide, 0.55, 7.02, 12.23, 0.015, BORDER_GRAY)
    _add_text(slide, 0.55, 7.08, 9.5, 0.28, footer_text, font_size=9, color=TEXT_MUTED)
    _add_text(
        slide,
        10.8,
        7.08,
        1.98,
        0.28,
        f"Slide {slide_num} / {total_slides}",
        font_size=9,
        bold=True,
        color=TEXT_MUTED,
        align=PP_ALIGN.RIGHT,
    )


def _add_kpi_card(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    value: str,
    label: str,
    hint: str = "",
    accent: RGBColor = NAVY,
) -> None:
    _add_rect(slide, left, top, width, height, WHITE, BORDER_GRAY, rounded=True)
    _add_rect(slide, left, top, width, 0.07, accent)
    _add_text(slide, left + 0.14, top + 0.14, width - 0.28, 0.48, value, font_size=24, bold=True, color=accent)
    _add_text(slide, left + 0.14, top + 0.62, width - 0.28, 0.30, label, font_size=11, bold=True, color=TEXT_DARK)
    if hint:
        _add_text(slide, left + 0.14, top + 0.90, width - 0.28, 0.28, hint, font_size=9.5, color=TEXT_MUTED)


def _style_table(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    headers: list[str],
    rows: list[list[str]],
    col_widths: list[float],
    status_col: int | None = None,
    font_size: int = 9,
) -> None:
    table_shape = slide.shapes.add_table(
        len(rows) + 1, len(headers), Inches(left), Inches(top), Inches(width), Inches(height)
    )
    tbl = table_shape.table
    for idx, cw in enumerate(col_widths):
        tbl.columns[idx].width = Inches(cw)

    status_styles = {
        "Aprovado": (GREEN_BG, GREEN),
        "Parcial": (AMBER_BG, AMBER),
        "Reprovado": (RED_BG, RED),
        "Não avaliado": (SLATE_BG, TEXT_MUTED),
        "Crítica": (RED_BG, RED),
        "CRITICAL": (RED_BG, RED),
        "Alta": (RED_BG, RED),
        "HIGH": (RED_BG, RED),
        "Média": (AMBER_BG, AMBER),
        "MEDIUM": (AMBER_BG, AMBER),
        "Baixa": (BLUE_BG, BLUE),
        "LOW": (BLUE_BG, BLUE),
    }

    for c_idx, h in enumerate(headers):
        cell = tbl.cell(0, c_idx)
        cell.fill.solid()
        cell.fill.fore_color.rgb = NAVY
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        cell.margin_left = Inches(0.08)
        cell.margin_right = Inches(0.08)
        cell.margin_top = Inches(0.04)
        cell.margin_bottom = Inches(0.04)
        p = cell.text_frame.paragraphs[0]
        r = p.add_run()
        r.text = str(h)
        r.font.name = FONT_FAMILY
        r.font.size = Pt(font_size)
        r.font.bold = True
        r.font.color.rgb = WHITE

    for r_idx, row in enumerate(rows, start=1):
        zebra = WHITE if r_idx % 2 == 1 else LIGHT_BG
        for c_idx, val in enumerate(row):
            cell = tbl.cell(r_idx, c_idx)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.margin_left = Inches(0.08)
            cell.margin_right = Inches(0.08)
            cell.margin_top = Inches(0.04)
            cell.margin_bottom = Inches(0.04)
            txt = str(val if val is not None else "—")
            bg, fg, is_bold = zebra, TEXT_DARK, False
            if status_col is not None and c_idx == status_col:
                for key, (s_bg, s_fg) in status_styles.items():
                    if key.lower() == txt.strip().lower():
                        bg, fg, is_bold = s_bg, s_fg, True
                        break
            cell.fill.solid()
            cell.fill.fore_color.rgb = bg
            p = cell.text_frame.paragraphs[0]
            r = p.add_run()
            r.text = txt
            r.font.name = FONT_FAMILY
            r.font.size = Pt(font_size)
            r.font.bold = is_bold
            r.font.color.rgb = fg


def _make_score_donut_png(score: float, grade: str) -> bytes:
    color = "#15803d" if score >= 75 else ("#d97706" if score >= 55 else "#b91c1c")
    rem = max(0.0, 100.0 - score)
    fig, ax = plt.subplots(figsize=(3.4, 3.4), dpi=180)
    ax.pie(
        [score, rem],
        startangle=90,
        counterclock=False,
        colors=[color, "#e2e8f0"],
        wedgeprops=dict(width=0.28, edgecolor="white"),
    )
    ax.text(0, 0.08, f"{score:.1f}", ha="center", va="center", fontsize=30, fontweight="bold", color=color)
    ax.text(0, -0.22, f"/ 100  •  {grade}", ha="center", va="center", fontsize=10, fontweight="bold", color="#334155")
    ax.set(aspect="equal")
    plt.tight_layout(pad=0.1)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", transparent=True)
    plt.close(fig)
    return buf.getvalue()


def _make_pillars_chart_png(criteria: list[dict]) -> bytes:
    pilares: dict[str, list[float]] = {}
    for c in criteria:
        if c.get("status") == "Não avaliado":
            continue
        p = pilares.setdefault(c["pilar"], [0.0, 0.0])
        p[0] += float(c.get("pontos_obtidos", 0.0))
        p[1] += float(c.get("peso_max", 0.0))

    labels = list(pilares.keys()) or ["Sem dados"]
    values = [round((obt / mx) * 100, 1) if mx else 0.0 for obt, mx in pilares.values()] or [0.0]
    bar_colors = ["#15803d" if v >= 75 else ("#d97706" if v >= 50 else "#dc2626") for v in values]

    fig, ax = plt.subplots(figsize=(6.0, 4.2), dpi=180)
    y_pos = range(len(labels))
    bars = ax.barh(y_pos, values, color=bar_colors, height=0.58)
    ax.set_yticks(list(y_pos))
    ax.set_yticklabels([_trunc(lbl, 24) for lbl in labels], fontsize=9.5, color="#1e293b", fontweight="bold")
    ax.invert_yaxis()
    ax.set_xlim(0, 114)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#cbd5e1")
    ax.spines["bottom"].set_color("#cbd5e1")
    ax.grid(axis="x", linestyle="--", alpha=0.4, color="#94a3b8")
    ax.set_xlabel("Aderência (%)", fontsize=9, color="#475569")

    for bar, val in zip(bars, values):
        ax.text(val + 2, bar.get_y() + bar.get_height() / 2, f"{val:.0f}%", va="center", fontsize=9.5, fontweight="bold", color="#0f172a")

    plt.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", facecolor="white")
    plt.close(fig)
    return buf.getvalue()


def _compute_policy_metrics(parsed: dict, audit: dict, policy_hits: dict[str, int]) -> dict:
    policies = parsed.get("policies", [])
    wan_names = {i["name"].lower() for i in parsed.get("interfaces", []) if i.get("role") == "wan"}
    active = perm = no_utm_wan = no_log = zero_hits = 0
    pair_counter: Counter[str] = Counter()

    for p in policies:
        src_if = ", ".join(p.get("srcintf", [])) or "any"
        dst_if = ", ".join(p.get("dstintf", [])) or "any"
        pair_counter[f"{src_if} → {dst_if}"] += 1

        if p.get("status") != "enable":
            continue
        active += 1
        if policy_hits and policy_hits.get(str(p["id"]), 0) == 0:
            zero_hits += 1

        if p.get("action") != "accept":
            continue
        src_l = {x.lower() for x in p.get("srcaddr", [])}
        dst_l = {x.lower() for x in p.get("dstaddr", [])}
        svc_l = {x.lower() for x in p.get("service", [])}
        dst_if_l = {x.lower() for x in p.get("dstintf", [])}

        if (("all" in src_l or "any" in src_l) and ("all" in dst_l or "any" in dst_l)) or (
            "all" in svc_l or "any" in svc_l
        ):
            perm += 1

        is_wan_out = bool(dst_if_l & wan_names) or any("wan" in x or "sd-wan" in x for x in dst_if_l)
        has_utm = p.get("utm_status") == "enable" or any(
            p.get(k) for k in ("av_profile", "ips_sensor", "webfilter", "app_list")
        )
        has_ssl = bool(p.get("ssl_ssh"))
        if is_wan_out and (not has_utm or not has_ssl):
            no_utm_wan += 1

        log_mode = p.get("logtraffic", "utm")
        if log_mode == "disable" or (log_mode == "utm" and not has_utm):
            no_log += 1

    return {
        "total": len(policies),
        "active": active,
        "disabled": len(policies) - active,
        "permissive": perm,
        "no_utm_wan": no_utm_wan,
        "no_log": no_log,
        "shadow": len(audit.get("deep_insights", {}).get("shadow_rules", [])),
        "orphan_vips": len(audit.get("deep_insights", {}).get("orphan_vips", [])),
        "zero_hits": zero_hits,
        "has_hits": bool(policy_hits),
        "top_pairs": pair_counter.most_common(6),
    }


def build_pptx_presentation(
    parsed: dict,
    audit: dict,
    client_name: str,
    topology_png: bytes | None = None,
    title: str = "Panorama de Segurança do Firewall",
    summary_text: str = "",
    notes_text: str = "",
    footer_text: str = "© Copyright: Gabriel Albuquerque",
    logo_bytes: bytes | None = None,
    policy_hits: dict[str, int] | None = None,
    included_slides: list[int] | None = None,
) -> bytes:
    """Gera apresentação executiva PowerPoint (.pptx) 16:9 a partir da auditoria FortiAudit."""
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    enabled_set = set(included_slides) if included_slides else {1, 2, 3, 4, 5, 6, 7, 8}
    ordered_enabled = [i for i in range(1, 9) if i in enabled_set] or [1]
    total_slides = len(ordered_enabled)
    slide_pos = {s_id: idx for idx, s_id in enumerate(ordered_enabled, start=1)}

    now_str = datetime.now().strftime("%d/%m/%Y")
    fw = audit["deep_insights"]["firmware_check"]
    findings = audit.get("findings", [])
    wans = [i for i in parsed.get("interfaces", []) if i.get("role") == "wan" and i.get("status") != "down"]
    crit_high = sum(1 for f in findings if f.get("severidade") in {"Crítica", "Alta"})
    score = float(audit.get("score", 0.0))

    # ==========================================================================
    # SLIDE 1 — CAPA EXECUTIVA (DARK NAVY)
    # ==========================================================================
    if 1 in enabled_set:
        s1 = prs.slides.add_slide(blank)
        _set_bg(s1, DARK_BG)
        _add_rect(s1, 0, 0, 0.28, 7.5, CYAN_ACCENT)
        _add_rect(s1, 0.28, 0, 13.053, 0.08, NAVY)

        if logo_bytes:
            _add_rect(s1, 10.1, 0.55, 2.6, 1.05, WHITE, rounded=True)
            _add_picture_fit(s1, logo_bytes, 10.22, 0.65, 2.36, 0.85)

        _add_text(
            s1, 0.9, 1.45, 9.0, 0.35,
            "AUDITORIA DE SEGURANÇA & ARQUITETURA FORTIGATE",
            font_size=12, bold=True, color=CYAN_ACCENT,
        )
        _add_text(
            s1, 0.9, 1.90, 11.2, 1.45,
            title.strip() or "Panorama de Segurança do Firewall",
            font_size=36, bold=True, color=WHITE,
        )
        _add_rect(s1, 0.9, 3.45, 1.8, 0.06, CYAN_ACCENT)

        _add_text(
            s1, 0.9, 3.80, 10.8, 0.50,
            f"Cliente / Unidade: {client_name}",
            font_size=20, bold=True, color=RGBColor(0xE2, 0xE8, 0xF0),
        )
        _add_text(
            s1, 0.9, 4.38, 10.8, 0.70,
            f"Equipamento: {parsed.get('hostname', 'FortiGate')} ({parsed.get('model', 'N/D')})   •   "
            f"Firmware: {parsed.get('firmware', 'N/D')}   •   Data: {now_str}",
            font_size=14, color=RGBColor(0x94, 0xA3, 0xB8),
        )

        # Selo resumido de postura no rodapé da capa
        _add_rect(s1, 0.9, 5.55, 3.8, 0.85, NAVY, CYAN_ACCENT, rounded=True)
        _add_text(
            s1, 1.1, 5.65, 3.4, 0.30,
            "SCORE CIS DE SEGURANÇA", font_size=9.5, bold=True, color=CYAN_ACCENT
        )
        _add_text(
            s1, 1.1, 5.93, 3.4, 0.40,
            f"{score:.1f}/100  ({audit.get('grade', '')})  •  Cobertura {audit.get('cobertura_pct', 0)}%",
            font_size=13, bold=True, color=WHITE,
        )
        _add_text(s1, 0.9, 6.85, 11.5, 0.35, footer_text, font_size=10, color=RGBColor(0x94, 0xA3, 0xB8))

    # ==========================================================================
    # SLIDE 2 — RESUMO EXECUTIVO & SCORE CIS
    # ==========================================================================
    if 2 in enabled_set:
        s2 = prs.slides.add_slide(blank)
        _add_header_and_footer(
            s2, "01 • Visão Geral", "Resumo Executivo & Postura CIS", client_name, footer_text, slide_pos[2], total_slides
        )

        # Coluna esquerda: Donut do Score
        _add_rect(s2, 0.55, 1.25, 3.95, 5.55, WHITE, BORDER_GRAY, rounded=True)
        _add_text(s2, 0.75, 1.42, 3.55, 0.35, "Score CIS FortiGate", font_size=15, bold=True, color=NAVY, align=PP_ALIGN.CENTER)
        donut_png = _make_score_donut_png(score, audit.get("grade", ""))
        _add_picture_fit(s2, donut_png, 0.82, 1.85, 3.4, 3.4)
        _add_text(
            s2, 0.75, 5.35, 3.55, 0.35,
            f"Cobertura avaliada: {audit.get('cobertura_pct', 0)}% ({audit.get('peso_aplicavel', 0)}/100 pts)",
            font_size=10.5, bold=True, color=TEXT_DARK, align=PP_ALIGN.CENTER,
        )
        _add_text(
            s2, 0.75, 5.75, 3.55, 0.85,
            _trunc(audit.get("formula_texto", ""), 120),
            font_size=9.5, color=TEXT_MUTED, align=PP_ALIGN.CENTER,
        )

        # Direita topo: Resumo Executivo
        exec_txt = (
            summary_text.strip()
            or f"O firewall {parsed.get('hostname', 'FortiGate')} ({parsed.get('model', 'N/D')}) gerencia "
               f"{len(wans)} link(s) WAN, {len(parsed.get('vlans', []))} VLAN(s) e {len(parsed.get('policies', []))} política(s). "
               f"Foram identificados {crit_high} ponto(s) críticos/altos que requerem priorização."
        )
        _add_rect(s2, 4.75, 1.25, 8.03, 1.95, WHITE, BORDER_GRAY, rounded=True)
        _add_rect(s2, 4.75, 1.25, 0.10, 1.95, TEAL)
        _add_text(s2, 5.02, 1.40, 7.55, 0.30, "DIAGNÓSTICO EXECUTIVO", font_size=10, bold=True, color=TEAL)
        _add_text(s2, 5.02, 1.72, 7.55, 1.35, _trunc(exec_txt, 420), font_size=12, color=TEXT_DARK)

        # Direita baixo: Grade 2x3 de KPIs
        kpi_specs = [
            (str(len(wans)), "Links WAN", "SD-WAN ativo" if parsed.get("sdwan", {}).get("enabled") else "Roteamento estático", NAVY),
            (str(len(parsed.get("vlans", []))), "Redes (VLANs)", "Segmentação interna", TEAL),
            (str(len(parsed.get("policies", []))), "Políticas", f"{len(parsed.get('vips', []))} VIP(s) / {len(parsed.get('vpns_p1', []))} VPN(s)", NAVY),
            (str(len(fw.get("active_critical_cves", []))), "CVEs Críticos Ativos", _trunc(fw.get("branch_status", ""), 24), RED if fw.get("active_critical_cves") or fw.get("is_eos") else GREEN),
            (str(crit_high), "Críticos / Altos", f"De {len(findings)} achados totais", RED if crit_high > 0 else GREEN),
            (f"{len(audit['deep_insights']['shadow_rules'])} / {len(audit['deep_insights']['orphan_vips'])}", "Shadow / VIPs Órfãos", "Higiene de regras", AMBER if (audit["deep_insights"]["shadow_rules"] or audit["deep_insights"]["orphan_vips"]) else GREEN),
        ]
        for idx, (val, lbl, hint, acc) in enumerate(kpi_specs):
            col = idx % 3
            row = idx // 3
            _add_kpi_card(s2, 4.75 + col * 2.74, 3.45 + row * 1.72, 2.55, 1.52, val, lbl, hint, acc)

    # ==========================================================================
    # SLIDE 3 — ADERÊNCIA CIS POR PILAR & CONTROLES
    # ==========================================================================
    if 3 in enabled_set:
        s3 = prs.slides.add_slide(blank)
        _add_header_and_footer(
            s3, "02 • Benchmark CIS FortiGate", "Aderência por Pilar e Controles Avaliados", client_name, footer_text, slide_pos[3], total_slides
        )

        _add_rect(s3, 0.55, 1.25, 5.85, 5.55, WHITE, BORDER_GRAY, rounded=True)
        _add_text(s3, 0.75, 1.40, 5.45, 0.35, "Percentual de Aderência por Pilar", font_size=13, bold=True, color=NAVY)
        pil_png = _make_pillars_chart_png(audit.get("criteria", []))
        _add_picture_fit(s3, pil_png, 0.68, 1.82, 5.58, 4.82)

        crit_rows = [
            [
                str(c.get("id", "")),
                _trunc(c.get("criterio", ""), 38),
                str(c.get("status", "")),
                f"{float(c.get('pontos_obtidos', 0)):.1f}/{c.get('peso_max', 0)}",
            ]
            for c in audit.get("criteria", [])[:11]
        ]
        _style_table(
            s3,
            left=6.62,
            top=1.25,
            width=6.16,
            height=5.55,
            headers=["ID", "Critério CIS", "Status", "Pts"],
            rows=crit_rows or [["—", "Nenhum critério avaliado", "Não avaliado", "0/0"]],
            col_widths=[0.65, 3.45, 1.26, 0.80],
            status_col=2,
            font_size=9,
        )

    # ==========================================================================
    # SLIDE 4 — TOPOLOGIA LÓGICA & CONECTIVIDADE
    # ==========================================================================
    if 4 in enabled_set:
        s4 = prs.slides.add_slide(blank)
        _add_header_and_footer(
            s4, "03 • Arquitetura de Rede", "Topologia Lógica & Segmentação do Ambiente", client_name, footer_text, slide_pos[4], total_slides
        )

        _add_rect(s4, 0.55, 1.25, 8.95, 5.55, WHITE, BORDER_GRAY, rounded=True)
        if topology_png:
            _add_picture_fit(s4, topology_png, 0.70, 1.38, 8.65, 5.28)
        else:
            _add_text(
                s4, 0.75, 3.7, 8.5, 0.5,
                "Diagrama de topologia não disponível para este dump.",
                font_size=14, color=TEXT_MUTED, align=PP_ALIGN.CENTER,
            )

        # Cards laterais de arquitetura
        sdwan_on = parsed.get("sdwan", {}).get("enabled", False)
        topo_cards = [
            ("Internet / Borda", f"{len(wans)} link(s) WAN", "SD-WAN gerenciado" if sdwan_on else "Roteamento estático", NAVY),
            ("Segmentação", f"{len(parsed.get('vlans', []))} VLAN(s)", "Redes internas isoladas", TEAL),
            ("Publicações (VIPs)", f"{len(parsed.get('vips', []))} serviço(s)", f"{len(audit['deep_insights']['orphan_vips'])} VIP(s) órfão(s)", AMBER),
            ("Conectividade VPN", f"{len(parsed.get('vpns_p1', []))} túnel(is) IPsec", f"Modelo {parsed.get('model', 'N/D')}", BLUE),
        ]
        for idx, (lbl, val, hint, acc) in enumerate(topo_cards):
            _add_kpi_card(s4, 9.72, 1.25 + idx * 1.42, 3.06, 1.28, val, lbl, hint, acc)

    # ==========================================================================
    # SLIDE 5 — FIRMWARE (EoS) & CVEs PSIRT
    # ==========================================================================
    if 5 in enabled_set:
        s5 = prs.slides.add_slide(blank)
        _add_header_and_footer(
            s5, "04 • Gestão de Vulnerabilidades", "Ciclo de Vida do Firmware (EoS) & CVEs PSIRT", client_name, footer_text, slide_pos[5], total_slides
        )

        is_risk_fw = bool(fw.get("is_eos") or fw.get("active_critical_cves"))
        banner_bg = RED_BG if is_risk_fw else GREEN_BG
        banner_fg = RED if is_risk_fw else GREEN
        _add_rect(s5, 0.55, 1.25, 12.23, 0.95, banner_bg, banner_fg, rounded=True)
        _add_text(
            s5, 0.80, 1.35, 8.5, 0.38,
            f"FortiOS {fw.get('semver') or parsed.get('firmware', 'Desconhecido')}  —  {fw.get('branch_status', 'Verificado')}",
            font_size=16, bold=True, color=banner_fg,
        )
        _add_text(
            s5, 0.80, 1.75, 11.7, 0.32,
            f"CVEs críticos em módulos ativos: {len(fw.get('active_critical_cves', []))}   •   "
            f"Total de CVEs mapeados para esta versão: {len(fw.get('matched_cves', []))}   •   "
            f"Base PSIRT/NVD atualizada em: {fw.get('advisories_updated_at') or 'N/A'}",
            font_size=10.5, color=TEXT_DARK,
        )

        matched_cves = fw.get("matched_cves", [])
        if matched_cves:
            cve_rows = []
            for c in matched_cves[:9]:
                cve_id = c.get("cve") or c.get("CVE") or "—"
                cvss = c.get("cvss") or c.get("CVSS") or "—"
                sev = c.get("effective_severity") or c.get("severidade") or c.get("severity") or "Alta"
                mod = c.get("modulo") or c.get("module") or "any"
                triage = c.get("triage_status") or ("CISA KEV" if c.get("known_exploited") else "Aberto")
                resumo = c.get("titulo") or c.get("title") or "—"
                cve_rows.append([str(cve_id), str(cvss), str(sev), str(mod), str(triage), _trunc(resumo, 68)])
            _style_table(
                s5,
                left=0.55,
                top=2.40,
                width=12.23,
                height=4.35,
                headers=["CVE", "CVSS", "Severidade", "Módulo", "Triagem", "Descrição"],
                rows=cve_rows,
                col_widths=[1.75, 0.85, 1.35, 1.25, 1.25, 5.78],
                status_col=2,
                font_size=9.5,
            )
        else:
            _add_rect(s5, 0.55, 2.55, 12.23, 2.2, WHITE, BORDER_GRAY, rounded=True)
            _add_text(
                s5, 0.85, 3.25, 11.6, 0.8,
                "Nenhum CVE conhecido na base local para esta versão do FortiOS.\n"
                "Mantenha a base sincronizada periodicamente pela aba 'Base de CVEs' (NVD API 2.0 + CISA KEV).",
                font_size=14, bold=True, color=GREEN, align=PP_ALIGN.CENTER,
            )

    # ==========================================================================
    # SLIDE 6 — POSTURA DAS REGRAS DE FIREWALL (TOP-DOWN)
    # ==========================================================================
    if 6 in enabled_set:
        s6 = prs.slides.add_slide(blank)
        _add_header_and_footer(
            s6, "05 • Políticas de Acesso", "Postura e Higiene das Regras de Firewall", client_name, footer_text, slide_pos[6], total_slides
        )

        pm = _compute_policy_metrics(parsed, audit, policy_hits or {})
        rule_kpis = [
            (str(pm["total"]), "Total de Regras", f"{pm['active']} ativa(s) • {pm['disabled']} inativa(s)", NAVY),
            (str(pm["permissive"]), "Permissivas (ALL)", "Origem/Destino ou Serviço ALL", RED if pm["permissive"] else GREEN),
            (str(pm["no_utm_wan"]), "WAN sem UTM/SSL", "Saída internet sem inspeção", AMBER if pm["no_utm_wan"] else GREEN),
            (str(pm["no_log"]), "Ativas sem Log", "Ponto cego para SIEM/SOC", AMBER if pm["no_log"] else GREEN),
            (
                str(pm["zero_hits"]) if pm["has_hits"] else str(pm["shadow"]),
                "0 Hits (API)" if pm["has_hits"] else "Shadow Rules",
                "Candidatas à limpeza" if pm["has_hits"] else "Regras inalcançáveis Top-Down",
                AMBER if (pm["zero_hits"] if pm["has_hits"] else pm["shadow"]) else GREEN,
            ),
        ]
        for idx, (val, lbl, hint, acc) in enumerate(rule_kpis):
            _add_kpi_card(s6, 0.55 + idx * 2.49, 1.25, 2.30, 1.48, val, lbl, hint, acc)

        # Tabela dos principais pares de interface + resumo de auditoria de regras
        pair_rows = [
            [pair, str(cnt), f"{(cnt / pm['total'] * 100):.0f}%" if pm["total"] else "0%"]
            for pair, cnt in pm["top_pairs"]
        ] or [["Nenhuma política encontrada", "0", "0%"]]

        _add_text(s6, 0.55, 2.98, 7.2, 0.35, "Distribuição por Par de Interfaces (Top 6 Fluxos)", font_size=13, bold=True, color=NAVY)
        _style_table(
            s6,
            left=0.55,
            top=3.38,
            width=7.35,
            height=3.40,
            headers=["Par de Interfaces (Origem → Destino)", "Regras", "% da Base"],
            rows=pair_rows,
            col_widths=[4.85, 1.20, 1.30],
            font_size=10,
        )

        _add_rect(s6, 8.15, 3.38, 4.63, 3.40, WHITE, BORDER_GRAY, rounded=True)
        _add_rect(s6, 8.15, 3.38, 4.63, 0.08, TEAL)
        _add_text(s6, 8.38, 3.58, 4.18, 0.35, "Destaques de Higiene", font_size=13, bold=True, color=NAVY)
        hygiene_lines = [
            "• Avaliação Top-Down com Implicit Deny (ID #0) mapeado.",
            f"• Shadow Rules detectadas: {pm['shadow']}.",
            f"• VIPs órfãos sem regra vinculada: {pm['orphan_vips']}.",
            f"• Políticas permissivas (ALL/ANY): {pm['permissive']}.",
            f"• Saídas WAN sem proteção UTM/SSL completa: {pm['no_utm_wan']}.",
        ]
        if pm["has_hits"]:
            hygiene_lines.append(f"• Telemetria REST API: {pm['zero_hits']} regra(s) ativa(s) com 0 hits.")
        _add_text(s6, 8.38, 4.02, 4.18, 2.60, "\n".join(hygiene_lines), font_size=11, color=TEXT_DARK)

    # ==========================================================================
    # SLIDE 7 — PRINCIPAIS PONTOS DE ATENÇÃO (VISÃO DE NEGÓCIO)
    # ==========================================================================
    sev_rank = {"Crítica": 0, "Alta": 1, "Média": 2, "Baixa": 3}
    sev_colors = {"Crítica": RED, "Alta": RED, "Média": AMBER, "Baixa": BLUE}
    sorted_findings = sorted(findings, key=lambda x: (x.get("order", 999), sev_rank.get(x.get("severidade", "Baixa"), 9)))

    if 7 in enabled_set:
        s7 = prs.slides.add_slide(blank)
        _add_header_and_footer(
            s7, "06 • Riscos Prioritários", "Principais Pontos de Atenção e Recomendações", client_name, footer_text, slide_pos[7], total_slides
        )

        if sorted_findings:
            max_cards = 4
            for idx, f in enumerate(sorted_findings[:max_cards]):
                y = 1.25 + idx * 1.36
                sev = str(f.get("severidade", "Info"))
                bar_col = sev_colors.get(sev, NAVY)
                hz = f" • {f['horizon']}" if f.get("horizon") else ""
                _add_rect(s7, 0.55, y, 12.23, 1.20, WHITE, BORDER_GRAY, rounded=True)
                _add_rect(s7, 0.55, y, 0.14, 1.20, bar_col)
                _add_text(
                    s7, 0.85, y + 0.08, 11.7, 0.32,
                    f"[{sev.upper()}]  {_trunc(f.get('titulo', ''), 78)}   •   {f.get('categoria', '')}{hz}",
                    font_size=12.5, bold=True, color=bar_col if sev in {"Crítica", "Alta"} else NAVY,
                )
                _add_text(
                    s7, 0.85, y + 0.42, 11.7, 0.34,
                    f"Impacto: {_trunc(f.get('linguagem_simples', ''), 135)}",
                    font_size=10.5, color=TEXT_DARK,
                )
                _add_text(
                    s7, 0.85, y + 0.78, 11.7, 0.34,
                    f"Recomendação: {_trunc(f.get('recomendacao', ''), 135)}",
                    font_size=10, bold=True, color=TEAL,
                )
            if len(sorted_findings) > max_cards:
                _add_text(
                    s7, 0.55, 6.68, 12.23, 0.28,
                    f"Exibindo os {max_cards} pontos mais prioritários de {len(sorted_findings)} achados totais "
                    "(detalhamento completo e comandos CLI no relatório PDF/DOCX).",
                    font_size=9.5, color=TEXT_MUTED, align=PP_ALIGN.RIGHT,
                )
        else:
            _add_rect(s7, 0.55, 2.3, 12.23, 2.2, GREEN_BG, GREEN, rounded=True)
            _add_text(
                s7, 0.85, 3.05, 11.6, 0.7,
                "Nenhum ponto de atenção crítico ou melhoria pendente selecionada para esta apresentação.",
                font_size=16, bold=True, color=GREEN, align=PP_ALIGN.CENTER,
            )

    # ==========================================================================
    # SLIDE 8 — PLANO DE AÇÃO (30 / 60 / 90 DIAS) & ENCERRAMENTO
    # ==========================================================================
    if 8 in enabled_set:
        s8 = prs.slides.add_slide(blank)
        _set_bg(s8, DARK_BG)
        _add_rect(s8, 0, 0, 13.333, 0.08, CYAN_ACCENT)

        _add_text(s8, 0.65, 0.35, 10.0, 0.30, "07 • ROADMAP & PRÓXIMOS PASSOS", font_size=11, bold=True, color=CYAN_ACCENT)
        _add_text(s8, 0.65, 0.68, 11.8, 0.55, "Plano de Ação Priorizado (30 / 60 / 90 Dias)", font_size=26, bold=True, color=WHITE)

        if notes_text.strip():
            _add_rect(s8, 0.65, 1.48, 12.03, 4.25, NAVY, CYAN_ACCENT, rounded=True)
            _add_text(s8, 0.95, 1.70, 11.4, 0.35, "PARECER E RECOMENDAÇÕES DO ANALISTA", font_size=11, bold=True, color=CYAN_ACCENT)
            _add_text(s8, 0.95, 2.12, 11.4, 3.40, _trunc(notes_text.strip(), 1100), font_size=13, color=WHITE)
        else:
            has_horizons = any(f.get("horizon") for f in sorted_findings)
            if has_horizons:
                crit_items = [f["titulo"] for f in sorted_findings if f.get("horizon") == "30d" or (not f.get("horizon") and f.get("severidade") == "Crítica")][:3]
                high_items = [f["titulo"] for f in sorted_findings if f.get("horizon") == "60d" or (not f.get("horizon") and f.get("severidade") == "Alta")][:3]
                med_items = [f["titulo"] for f in sorted_findings if f.get("horizon") == "90d" or (not f.get("horizon") and f.get("severidade") in {"Média", "Baixa"})][:3]
            else:
                crit_items = [f["titulo"] for f in sorted_findings if f.get("severidade") == "Crítica"][:3]
                high_items = [f["titulo"] for f in sorted_findings if f.get("severidade") == "Alta"][:3]
                med_items = [f["titulo"] for f in sorted_findings if f.get("severidade") in {"Média", "Baixa"}][:3]

            horizons = [
                (
                    "0 – 30 DIAS • CURTO PRAZO",
                    "Contenção & Risco Crítico",
                    RED,
                    crit_items or ["Validar ciclo de vida (EoS) e patches PSIRT", "Restringir gestão administrativa exposta na WAN"],
                ),
                (
                    "60 DIAS • MÉDIO PRAZO",
                    "Hardening & Proteção Ativa",
                    AMBER,
                    high_items or ["Ativar perfis UTM e inspeção SSL nas saídas WAN", "Revisar regras permissivas (ALL/ANY) e MFA"],
                ),
                (
                    "90 DIAS • EVOLUÇÃO",
                    "Governança & Higiene Contínua",
                    CYAN_ACCENT,
                    med_items or ["Remover Shadow Rules, VIPs órfãos e regras sem uso", "Estabelecer auditoria periódica do Score CIS"],
                ),
            ]
            for idx, (kicker_h, sub_h, bar_col, items_h) in enumerate(horizons):
                x = 0.65 + idx * 4.10
                _add_rect(s8, x, 1.55, 3.83, 4.15, NAVY, BORDER_GRAY, rounded=True)
                _add_rect(s8, x, 1.55, 3.83, 0.09, bar_col)
                _add_text(s8, x + 0.22, 1.78, 3.38, 0.30, kicker_h, font_size=10, bold=True, color=CYAN_ACCENT)
                _add_text(s8, x + 0.22, 2.08, 3.38, 0.40, sub_h, font_size=15, bold=True, color=WHITE)
                bullets = "\n\n".join(f"• {_trunc(it, 75)}" for it in items_h)
                _add_text(s8, x + 0.22, 2.62, 3.38, 2.85, bullets, font_size=11.5, color=RGBColor(0xE2, 0xE8, 0xF0))

        # Rodapé de encerramento
        _add_rect(s8, 0.65, 6.08, 12.03, 0.02, RGBColor(0x33, 0x41, 0x55))
        _add_text(
            s8, 0.65, 6.22, 8.5, 0.42,
            "Obrigado! Espaço aberto para dúvidas e alinhamento das janelas de mudança.",
            font_size=14, bold=True, color=WHITE,
        )
        _add_text(
            s8, 0.65, 6.68, 9.5, 0.35,
            f"{footer_text}   •   FortiAudit ({now_str})",
            font_size=10, color=RGBColor(0x94, 0xA3, 0xB8),
        )
        _add_text(
            s8, 10.8, 6.68, 1.88, 0.35,
            f"Slide {slide_pos[8]} / {total_slides}",
            font_size=10, bold=True, color=RGBColor(0x94, 0xA3, 0xB8), align=PP_ALIGN.RIGHT,
        )

    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()