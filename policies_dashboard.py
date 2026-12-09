import io
from datetime import datetime
from html import escape

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
import pandas as pd
import streamlit as st
from weasyprint import HTML


def _generate_short_description(p: dict) -> str:
    """Gera uma explicação neutra e objetiva da regra (máximo 2 linhas)."""
    src_if = ", ".join(p["srcintf"]) or "origem"
    dst_if = ", ".join(p["dstintf"]) or "destino"
    src_addr = ", ".join(p["srcaddr"][:2]) + ("..." if len(p["srcaddr"]) > 2 else "")
    dst_addr = ", ".join(p["dstaddr"][:2]) + ("..." if len(p["dstaddr"]) > 2 else "")
    svcs = ", ".join(p["service"][:3]) + ("..." if len(p["service"]) > 3 else "")

    if p["status"] != "enable":
        return f"Regra desabilitada entre {src_if} e {dst_if} ({svcs}); não processa tráfego atualmente."

    acao = "Permite" if p["action"] == "accept" else "Bloqueia"
    nat_txt = " com NAT" if p["nat"] == "enable" else ""
    return f"{acao} tráfego de {src_addr} ({src_if}) para {dst_addr} ({dst_if}) nos serviços {svcs}{nat_txt}."


def _collect_utm_profiles(p: dict) -> str:
    """Resume perfis de segurança UTM/SSL aplicados na política."""
    items = []
    if p.get("av_profile"):
        items.append(f"AV:{p['av_profile']}")
    if p.get("ips_sensor"):
        items.append(f"IPS:{p['ips_sensor']}")
    if p.get("webfilter"):
        items.append(f"WF:{p['webfilter']}")
    if p.get("app_list"):
        items.append(f"APP:{p['app_list']}")
    if p.get("ssl_ssh"):
        items.append(f"SSL:{p['ssl_ssh']}")
    return ", ".join(items) if items else "Nenhum"


def _analyze_policy_flags(
    p: dict,
    wan_names: set[str],
    shadow_ids: set[int],
    hits_map: dict[str, int],
) -> tuple[list[str], bool, bool, bool, bool]:
    """
    Retorna:
    (flags_list, is_permissive, is_no_utm_wan, is_no_log, is_shadow)
    """
    flags: list[str] = []
    is_active = p["status"] == "enable"
    is_accept = p["action"] == "accept"

    src_lower = {x.lower() for x in p["srcaddr"]}
    dst_lower = {x.lower() for x in p["dstaddr"]}
    svc_lower = {x.lower() for x in p["service"]}
    dst_if_lower = {x.lower() for x in p["dstintf"]}

    is_wan_out = bool(dst_if_lower & wan_names) or any("wan" in x or "sd-wan" in x or "virtual-wan" in x for x in dst_if_lower)
    has_utm = p.get("utm_status") == "enable" or any(
        p.get(k) for k in ("av_profile", "ips_sensor", "webfilter", "app_list")
    )
    has_ssl = bool(p.get("ssl_ssh"))

    is_permissive = False
    is_no_utm_wan = False
    is_no_log = False
    is_shadow = int(p["id"]) in shadow_ids

    if not is_active:
        flags.append("Inativa")
    else:
        if is_shadow:
            flags.append("Shadow Rule")

        if is_accept:
            if ("all" in src_lower or "any" in src_lower) and ("all" in dst_lower or "any" in dst_lower):
                if "all" in svc_lower or "any" in svc_lower:
                    flags.append("ALL/ANY Total")
                else:
                    flags.append("Origem/Destino ALL")
                is_permissive = True
            elif "all" in svc_lower or "any" in svc_lower:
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

        if hits_map and hits_map.get(str(p["id"]), 0) == 0:
            flags.append("0 Hits (API)")

    return flags, is_permissive, is_no_utm_wan, is_no_log, is_shadow


def _build_policies_df(parsed: dict, audit: dict, default_owner: str, hits_map: dict[str, int]) -> pd.DataFrame:
    wan_names = {i["name"].lower() for i in parsed.get("interfaces", []) if i.get("role") == "wan"}
    shadow_ids: set[int] = set()
    for sr in audit.get("deep_insights", {}).get("shadow_rules", []):
        for key in ("shadowed_id", "policy_id", "id", "regra_id"):
            val = sr.get(key)
            if val is not None and str(val).isdigit():
                shadow_ids.add(int(val))

    pair_seq_counter: dict[str, int] = {}
    rows = []

    for global_pos, p in enumerate(parsed["policies"], start=1):
        src_str = ", ".join(p["srcintf"]) or "any"
        dst_str = ", ".join(p["dstintf"]) or "any"
        iface_pair = f"{src_str} → {dst_str}"
        pair_seq_counter[iface_pair] = pair_seq_counter.get(iface_pair, 0) + 1

        flags, is_perm, is_no_utm, is_no_log, is_shadow = _analyze_policy_flags(
            p, wan_names, shadow_ids, hits_map
        )
        hit_val = hits_map.get(str(p["id"])) if hits_map else None

        rows.append(
            {
                "Incluir": True,
                "Ordem no Par": pair_seq_counter[iface_pair],
                "Ordem Global": global_pos,
                "Par de Interfaces": iface_pair,
                "ID": p["id"],
                "Nome": p["name"],
                "Status": "Ativa" if p["status"] == "enable" else "Desabilitada",
                "Ação": p["action"].upper(),
                "Alertas": " | ".join(flags) if flags else "OK",
                "Descrição": _generate_short_description(p),
                "Responsável / Área": default_owner,
                "End. Origem": ", ".join(p["srcaddr"]) or "all",
                "End. Destino": ", ".join(p["dstaddr"]) or "all",
                "Serviços": ", ".join(p["service"]) or "ALL",
                "NAT": "Sim" if p["nat"] == "enable" else "Não",
                "Perfis UTM/SSL": _collect_utm_profiles(p),
                "Log": p.get("logtraffic", "utm").upper(),
                "Hits (API)": hit_val if hit_val is not None else "—",
                "Comentários": p.get("comments") or "",
                "_is_permissive": is_perm,
                "_is_no_utm_wan": is_no_utm,
                "_is_no_log": is_no_log,
                "_is_shadow": is_shadow,
                "_is_zero_hit": (p["status"] == "enable" and hit_val == 0),
                "_has_alert": any(f not in {"Protegida (UTM+SSL)", "Inativa"} for f in flags),
            }
        )
    return pd.DataFrame(rows)


def _badge_html(flag_txt: str) -> str:
    txt = flag_txt.strip()
    if txt in {"ALL/ANY Total", "Shadow Rule"}:
        bg, fg = "#fee2e2", "#991b1b"
    elif txt in {"Origem/Destino ALL", "Serviço ALL", "WAN sem UTM/SSL"}:
        bg, fg = "#fef3c7", "#92400e"
    elif txt in {"Sem Log", "0 Hits (API)"}:
        bg, fg = "#ffedd5", "#9a3412"
    elif txt == "Protegida (UTM+SSL)":
        bg, fg = "#dcfce7", "#166534"
    elif txt == "Inativa":
        bg, fg = "#f1f5f9", "#475569"
    else:
        bg, fg = "#e2e8f0", "#334155"
    return f'<span class="rc-badge" style="background:{bg};color:{fg};">{escape(txt)}</span>'


def _render_rules_html(
    df: pd.DataFrame,
    parsed: dict,
    client_name: str,
    doc_title: str,
    doc_notes: str,
    footer_txt: str,
    view_mode: str = "Cards Top-Down",
) -> str:
    now = datetime.now().strftime("%d/%m/%Y %H:%M")
    total = len(df)
    ativas = int((df["Status"] == "Ativa").sum())
    pares_count = df["Par de Interfaces"].nunique()
    com_alertas = int((~df["Alertas"].isin(["OK", "Protegida (UTM+SSL)", "Inativa"])).sum())

    notes_block = ""
    if doc_notes.strip():
        notes_br = escape(doc_notes.strip()).replace("\n", "<br>")
        notes_block = f"""
        <div class="notes-box">
          <b>Observações da Auditoria / Revisão:</b><br>{notes_br}
        </div>"""

    groups_html = ""
    for pair_name, group in df.groupby("Par de Interfaces", sort=False):
        group_sorted = group.sort_values("Ordem Global")

        if view_mode == "Tabela Compacta":
            tbody = ""
            for _, row in group_sorted.iterrows():
                act_cls = "act-ok" if str(row["Ação"]) == "ACCEPT" else "act-deny"
                alert_badges = (
                    "".join(_badge_html(x) for x in str(row["Alertas"]).split("|"))
                    if str(row["Alertas"]) != "OK"
                    else _badge_html("OK")
                )
                tbody += f"""
                <tr>
                  <td><b>{int(row['Ordem no Par'])}º</b></td>
                  <td><code>#{int(row['ID'])}</code></td>
                  <td><b>{escape(str(row['Nome']))}</b><br><small style="color:#475569;">{escape(str(row['Descrição']))}</small></td>
                  <td><span class="{act_cls}">{escape(str(row['Ação']))}</span><br><small>{escape(str(row['Status']))}</small></td>
                  <td>{escape(str(row['End. Origem']))}</td>
                  <td>{escape(str(row['End. Destino']))}</td>
                  <td>{escape(str(row['Serviços']))}</td>
                  <td>{escape(str(row['Perfis UTM/SSL']))}</td>
                  <td>{alert_badges}</td>
                  <td>{escape(str(row['Responsável / Área']))}</td>
                </tr>"""
            body_content = f"""
            <table class="rules-tbl">
              <thead>
                <tr>
                  <th>Ord.</th><th>ID</th><th>Regra & Descrição</th><th>Ação</th>
                  <th>Origem</th><th>Destino</th><th>Serviços</th><th>UTM/SSL</th><th>Postura</th><th>Área</th>
                </tr>
              </thead>
              <tbody>{tbody}</tbody>
            </table>"""
        else:
            cards_html = ""
            for _, row in group_sorted.iterrows():
                is_accept = str(row["Ação"]) == "ACCEPT"
                border_col = "#94a3b8" if row["Status"] != "Ativa" else ("#1f3a5f" if is_accept else "#b91c1c")
                act_bg, act_fg = ("#dcfce7", "#166534") if is_accept else ("#fee2e2", "#991b1b")
                alert_str = str(row["Alertas"])
                alert_badges = (
                    "".join(_badge_html(x) for x in alert_str.split("|"))
                    if alert_str and alert_str != "OK"
                    else ""
                )
                hits_span = (
                    f"<span><b>Hits (API):</b> {escape(str(row['Hits (API)']))}</span>"
                    if str(row.get("Hits (API)", "—")) != "—"
                    else ""
                )
                comment_html = (
                    f'<div class="rc-comment"><b>Comentário:</b> {escape(str(row["Comentários"]))}</div>'
                    if str(row.get("Comentários", "")).strip()
                    else ""
                )
                cards_html += f"""
                <div class="rule-card" style="border-left-color:{border_col};">
                  <div class="rc-head">
                    <span class="rc-ord">{int(row['Ordem no Par'])}º</span>
                    <span class="rc-id">ID #{int(row['ID'])}</span>
                    <b>{escape(str(row['Nome']))}</b>
                    <span class="rc-badge" style="background:{act_bg};color:{act_fg};">{escape(str(row['Ação']))}</span>
                    <span class="rc-tag">{escape(str(row['Status']))}</span>
                    {alert_badges}
                    <span class="rc-resp">{escape(str(row['Responsável / Área']))}</span>
                  </div>
                  <p class="rc-desc">{escape(str(row['Descrição']))}</p>
                  {comment_html}
                  <div class="rc-meta">
                    <span><b>Origem:</b> {escape(str(row['End. Origem']))}</span>
                    <span><b>Destino:</b> {escape(str(row['End. Destino']))}</span>
                    <span><b>Serviços:</b> {escape(str(row['Serviços']))}</span>
                    <span><b>NAT:</b> {escape(str(row['NAT']))}</span>
                    <span><b>UTM/SSL:</b> {escape(str(row['Perfis UTM/SSL']))}</span>
                    <span><b>Log:</b> {escape(str(row['Log']))}</span>
                    {hits_span}
                  </div>
                </div>"""
            body_content = cards_html

        groups_html += f"""
        <div class="pair-section">
          <div class="pair-header">
            <span class="pair-title">{escape(str(pair_name))}</span>
            <span class="pair-count">{len(group_sorted)} regra(s) • Ordem Top-Down ↓</span>
          </div>
          {body_content}
          <div class="implicit-deny">
            <b>Implicit Deny (ID #0)</b> — Fim da lista deste par de interfaces (avaliação Top-Down / First-Match).
          </div>
        </div>"""

    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="UTF-8">
<style>
  @page {{ size: A4 landscape; margin: 10mm; }}
  * {{ box-sizing: border-box; font-family: 'Segoe UI', system-ui, sans-serif; -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
  body {{ margin: 0; padding: 10px; background: #f8fafc; color: #1e293b; }}
  .hero {{ background: #1f3a5f; color: #fff; border-radius: 10px; padding: 16px 22px; margin-bottom: 14px; }}
  .hero h1 {{ margin: 0 0 4px; font-size: 19px; }}
  .hero small {{ opacity: .88; font-size: 12px; display: block; }}
  .kpis {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin-bottom: 14px; }}
  .kpi {{ background: #fff; border: 1px solid #e2e8f0; border-top: 3px solid #1f3a5f; border-radius: 8px; padding: 10px 14px; }}
  .kpi.warn {{ border-top-color: #d97706; }}
  .kpi strong {{ font-size: 20px; display: block; color: #0f172a; }}
  .kpi.warn strong {{ color: #b45309; }}
  .kpi span {{ font-size: 11.5px; color: #64748b; }}
  .notes-box {{ background: #eff6ff; border: 1px solid #bfdbfe; border-left: 4px solid #1f3a5f; border-radius: 8px; padding: 10px 14px; margin-bottom: 14px; font-size: 12px; line-height: 1.45; color: #1e293b; }}
  .pair-section {{ background: #fff; border: 1px solid #cbd5e1; border-radius: 10px; padding: 12px 14px; margin-bottom: 14px; break-inside: avoid; }}
  .pair-header {{ display: flex; justify-content: space-between; align-items: center; border-bottom: 2px solid #1f3a5f; padding-bottom: 7px; margin-bottom: 10px; }}
  .pair-title {{ font-size: 14px; font-weight: 700; color: #1f3a5f; }}
  .pair-count {{ font-size: 11.5px; color: #475569; font-weight: 600; }}
  .rule-card {{ background: #f8fafc; border: 1px solid #e2e8f0; border-left: 4px solid #1f3a5f; border-radius: 6px; padding: 9px 12px; margin-bottom: 8px; break-inside: avoid; }}
  .rc-head {{ display: flex; align-items: center; gap: 6px; flex-wrap: wrap; margin-bottom: 4px; font-size: 12.5px; }}
  .rc-ord {{ background: #334155; color: #fff; padding: 2px 7px; border-radius: 4px; font-weight: 700; font-size: 11px; }}
  .rc-id {{ background: #1f3a5f; color: #fff; padding: 2px 7px; border-radius: 4px; font-weight: 700; font-size: 11px; }}
  .rc-tag {{ background: #e2e8f0; color: #334155; padding: 2px 7px; border-radius: 10px; font-size: 10.5px; font-weight: 600; }}
  .rc-badge {{ padding: 2px 7px; border-radius: 10px; font-size: 10.5px; font-weight: 700; display: inline-block; margin-right: 2px; }}
  .rc-resp {{ margin-left: auto; font-size: 11px; color: #475569; font-weight: 600; }}
  .rc-desc {{ margin: 4px 0 5px; font-size: 12px; color: #1e293b; line-height: 1.4; }}
  .rc-comment {{ font-size: 11px; color: #475569; margin-bottom: 5px; font-style: italic; }}
  .rc-meta {{ display: flex; flex-wrap: wrap; gap: 12px; font-size: 10.5px; color: #475569; border-top: 1px solid #e2e8f0; padding-top: 5px; }}
  .rules-tbl {{ width: 100%; border-collapse: collapse; font-size: 11px; margin-bottom: 8px; }}
  .rules-tbl th {{ background: #1f3a5f; color: #fff; text-align: left; padding: 6px 8px; font-weight: 600; }}
  .rules-tbl td {{ border-bottom: 1px solid #e2e8f0; padding: 6px 8px; vertical-align: top; }}
  .rules-tbl tr:nth-child(even) {{ background: #f8fafc; }}
  .act-ok {{ background: #dcfce7; color: #166534; padding: 2px 6px; border-radius: 4px; font-weight: 700; font-size: 10px; }}
  .act-deny {{ background: #fee2e2; color: #991b1b; padding: 2px 6px; border-radius: 4px; font-weight: 700; font-size: 10px; }}
  .implicit-deny {{ background: #f1f5f9; border: 1px dashed #94a3b8; color: #475569; border-radius: 6px; padding: 6px 10px; font-size: 11px; margin-top: 4px; }}
  footer {{ text-align: center; font-size: 11.5px; color: #64748b; margin-top: 16px; padding-top: 10px; border-top: 1px solid #cbd5e1; }}
  @media print {{ body {{ padding: 0; background: #fff; }} }}
</style>
</head>
<body>
  <div class="hero">
    <h1>{escape(doc_title)}</h1>
    <small>Cliente: {escape(client_name)} • FortiGate: {escape(parsed['hostname'])} ({escape(parsed['model'])}) • Ordem Top-Down • Gerado em {now}</small>
  </div>
  <div class="kpis">
    <div class="kpi"><strong>{pares_count}</strong><span>Pares de Interface</span></div>
    <div class="kpi"><strong>{total}</strong><span>Regras Listadas</span></div>
    <div class="kpi"><strong>{ativas}</strong><span>Regras Ativas</span></div>
    <div class="kpi warn"><strong>{com_alertas}</strong><span>Regras com Alertas</span></div>
  </div>
  {notes_block}
  {groups_html}
  <footer>{escape(footer_txt)}</footer>
</body>
</html>"""


def _build_rules_excel(df_export: pd.DataFrame, parsed: dict, client_name: str, doc_title: str, doc_notes: str) -> bytes:
    """Exporta relação de regras em planilha Excel estilizada com auto-filtro e cabeçalho congelado."""
    wb = openpyxl.Workbook()
    header_fill = PatternFill("solid", fgColor="1F3A5F")
    header_font = Font(color="FFFFFF", bold=True)
    zebra_fill = PatternFill("solid", fgColor="F8FAFC")
    warn_fill = PatternFill("solid", fgColor="FEF3C7")
    crit_fill = PatternFill("solid", fgColor="FEE2E2")
    ok_fill = PatternFill("solid", fgColor="DCFCE7")

    ws = wb.active
    ws.title = "Regras Top-Down"

    export_cols = [
        "Ordem no Par", "Ordem Global", "Par de Interfaces", "ID", "Nome", "Status",
        "Ação", "Alertas", "Descrição", "Responsável / Área", "End. Origem",
        "End. Destino", "Serviços", "NAT", "Perfis UTM/SSL", "Log", "Hits (API)", "Comentários",
    ]
    cols_present = [c for c in export_cols if c in df_export.columns]
    ws.append(cols_present)

    for c_idx in range(1, len(cols_present) + 1):
        cell = ws.cell(1, c_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="left", vertical="center")

    for r_idx, (_, row) in enumerate(df_export[cols_present].iterrows(), start=2):
        ws.append([row[c] for c in cols_present])
        for c_idx, col_name in enumerate(cols_present, start=1):
            cell = ws.cell(r_idx, c_idx)
            cell.alignment = Alignment(vertical="top", wrap_text=(col_name in {"Descrição", "Comentários", "Perfis UTM/SSL"}))
            if r_idx % 2 == 0:
                cell.fill = zebra_fill
            val_str = str(row[col_name])
            if col_name == "Alertas":
                if "ALL/ANY Total" in val_str or "Shadow Rule" in val_str:
                    cell.fill = crit_fill
                    cell.font = Font(bold=True, color="991B1B")
                elif val_str not in {"OK", "Inativa", "Protegida (UTM+SSL)"}:
                    cell.fill = warn_fill
                    cell.font = Font(bold=True, color="92400E")
                elif "Protegida" in val_str:
                    cell.fill = ok_fill
                    cell.font = Font(bold=True, color="166534")

    for col in ws.columns:
        max_len = max((len(str(c.value or "")) for c in col), default=10)
        ws.column_dimensions[get_column_letter(col[0].column)].width = min(max_len + 4, 52)

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(cols_present))}{len(df_export) + 1}"

    # Aba de metadados
    ws_meta = wb.create_sheet("Resumo")
    ws_meta.append(["Campo", "Valor"])
    for c_idx in (1, 2):
        ws_meta.cell(1, c_idx).fill = header_fill
        ws_meta.cell(1, c_idx).font = header_font
    meta_rows = [
        ["Título", doc_title],
        ["Cliente", client_name],
        ["Firewall", f"{parsed.get('hostname', 'N/D')} ({parsed.get('model', 'N/D')})"],
        ["Firmware", parsed.get("firmware", "N/D")],
        ["Gerado em", datetime.now().strftime("%d/%m/%Y %H:%M")],
        ["Total de Regras Exportadas", len(df_export)],
        ["Observações", doc_notes or "—"],
    ]
    for mr in meta_rows:
        ws_meta.append(mr)
    ws_meta.column_dimensions["A"].width = 28
    ws_meta.column_dimensions["B"].width = 70

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def render_policies_dashboard(parsed: dict, audit: dict, client_name: str = "Matriz") -> None:
    st.subheader("🧱 Relação de Regras de Firewall (Por Interface • Top-Down)")
    st.caption(
        "Documentação auditável das políticas organizadas por par de interfaces na ordem exata de avaliação (First-Match), "
        "com badges de risco, edição direta e exportação em PDF, HTML, Excel e CSV."
    )

    if not parsed.get("policies"):
        st.info("Nenhuma política encontrada no bloco 'config firewall policy' do dump enviado.")
        return

    hits_map = st.session_state.get("api_meta", {}).get("policy_hits", {})

    # --- 1. Personalização do Relatório de Regras ---
    with st.expander("✏️ Personalizar Relatório de Regras (Título, Observações, Layout e Rodapé)", expanded=False):
        pc1, pc2, pc3 = st.columns(3)
        doc_title = pc1.text_input(
            "Título do Relatório de Regras",
            value=f"Relação de Regras de Firewall — {client_name}",
            key="pol_doc_title",
        )
        default_owner = pc2.text_input(
            "Responsável / Área padrão",
            value="TI / Infraestrutura",
            key="pol_default_owner",
        )
        view_mode = pc3.selectbox(
            "Layout da Pré-visualização / PDF / HTML",
            options=["Cards Top-Down", "Tabela Compacta"],
            key="pol_view_mode",
        )
        doc_notes = st.text_area(
            "Observações / Notas da Revisão de Regras (opcional)",
            value="",
            placeholder="Ex.: Regras revisadas conforme janela de mudança CHG-2026-041...",
            height=75,
            key="pol_doc_notes",
        )
        footer_txt = st.text_input(
            "Rodapé do Relatório de Regras",
            value="© Copyright: Gabriel Albuquerque",
            key="pol_footer_txt",
        )

    df = _build_policies_df(parsed, audit, default_owner=default_owner, hits_map=hits_map)

    # --- 2. KPIs Rápidos de Postura das Regras ---
    total_pols = len(df)
    ativas_cnt = int((df["Status"] == "Ativa").sum())
    perm_cnt = int(df["_is_permissive"].sum())
    no_utm_cnt = int(df["_is_no_utm_wan"].sum())
    no_log_cnt = int(df["_is_no_log"].sum())

    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Total de Regras", total_pols, f"{ativas_cnt} ativa(s)")
    m2.metric("Permissivas (ALL/ANY)", perm_cnt)
    m3.metric("WAN sem UTM/SSL", no_utm_cnt)
    m4.metric("Ativas sem Log", no_log_cnt)
    if hits_map:
        m5.metric("0 Hits (API)", int(df["_is_zero_hit"].sum()))
    else:
        m5.metric("Shadow Rules", int(df["_is_shadow"].sum()))

    # --- 3. Filtros Avançados ---
    f1, f2, f3, f4 = st.columns([2, 2, 1.1, 1.4])
    search_txt = f1.text_input("Buscar (ID, nome, IP, serviço ou descrição)", placeholder="Ex.: HTTPS, 192.168, ERP...")
    pares_all = list(dict.fromkeys(df["Par de Interfaces"]))
    pares_sel = f2.multiselect("Par de Interfaces (Origem → Destino)", options=pares_all, default=pares_all)
    status_sel = f3.selectbox("Status", ["Todas", "Ativa", "Desabilitada"])
    audit_filter_opts = ["Todas", "Com Alertas", "Permissivas (ALL/ANY)", "WAN sem UTM/SSL", "Sem Log", "Shadow Rules"]
    if hits_map:
        audit_filter_opts.append("0 Hits (API)")
    audit_sel = f4.selectbox("Filtro de Auditoria", audit_filter_opts)

    filtered = df[df["Par de Interfaces"].isin(pares_sel)].copy()
    if status_sel != "Todas":
        filtered = filtered[filtered["Status"] == status_sel]

    if audit_sel == "Com Alertas":
        filtered = filtered[filtered["_has_alert"]]
    elif audit_sel == "Permissivas (ALL/ANY)":
        filtered = filtered[filtered["_is_permissive"]]
    elif audit_sel == "WAN sem UTM/SSL":
        filtered = filtered[filtered["_is_no_utm_wan"]]
    elif audit_sel == "Sem Log":
        filtered = filtered[filtered["_is_no_log"]]
    elif audit_sel == "Shadow Rules":
        filtered = filtered[filtered["_is_shadow"]]
    elif audit_sel == "0 Hits (API)":
        filtered = filtered[filtered["_is_zero_hit"]]

    if search_txt.strip():
        q = search_txt.strip().lower()
        visible_cols_for_search = [c for c in filtered.columns if not c.startswith("_")]
        mask = filtered[visible_cols_for_search].astype(str).apply(
            lambda col: col.str.lower().str.contains(q, na=False)
        ).any(axis=1)
        filtered = filtered[mask]

    display_cols = [
        "Incluir", "Ordem no Par", "Ordem Global", "Par de Interfaces", "ID", "Nome",
        "Status", "Ação", "Alertas", "Descrição", "Responsável / Área",
        "End. Origem", "End. Destino", "Serviços", "NAT", "Perfis UTM/SSL", "Log",
    ]
    if hits_map:
        display_cols.append("Hits (API)")
    display_cols.append("Comentários")

    editable_set = {"Incluir", "Descrição", "Responsável / Área", "Comentários"}

    # --- 4. Relação editável por Par de Interfaces (Top-Down) ---
    edited_chunks = []
    for pair_idx, (pair_name, group) in enumerate(filtered.groupby("Par de Interfaces", sort=False)):
        group_sorted = group.sort_values("Ordem Global")
        cols_pair = [c for c in display_cols if c != "Par de Interfaces"]
        readonly_pair = [c for c in cols_pair if c not in editable_set]
        alert_in_pair = int(group_sorted["_has_alert"].sum())
        pair_badge = f" • ⚠️ {alert_in_pair} alerta(s)" if alert_in_pair else " • ✅ OK"

        with st.expander(f"🔀 {pair_name} — {len(group_sorted)} regra(s) • Top-Down ↓{pair_badge}", expanded=True):
            ed = st.data_editor(
                group_sorted[cols_pair],
                width="stretch",
                hide_index=True,
                disabled=readonly_pair,
                key=f"pol_doc_{pair_idx}_{pair_name}",
                column_config={
                    "Incluir": st.column_config.CheckboxColumn("Inc.", default=True, width="small"),
                    "Ordem no Par": st.column_config.NumberColumn("Ordem ↓", format="%dº", width="small"),
                    "Ordem Global": st.column_config.NumberColumn("Seq.", format="#%d", width="small"),
                    "ID": st.column_config.NumberColumn("ID", format="%d", width="small"),
                    "Alertas": st.column_config.TextColumn("Postura / Alertas", width="medium"),
                    "Descrição": st.column_config.TextColumn("Descrição (editável)", width="large"),
                    "Responsável / Área": st.column_config.TextColumn("Responsável / Área", width="medium"),
                },
            )
            ed["Par de Interfaces"] = pair_name
            edited_chunks.append(ed)
            st.caption("Implicit Deny (ID #0) ao final deste par de interfaces.")

    if not edited_chunks:
        st.warning("Nenhuma regra corresponde aos filtros aplicados.")
        return

    edited_full = pd.concat(edited_chunks, ignore_index=True).sort_values("Ordem Global")
    export_df = edited_full[edited_full["Incluir"]].drop(columns=["Incluir"]).copy()

    if export_df.empty:
        st.warning("Todas as regras foram desmarcadas na coluna 'Inc.'. Marque ao menos uma para gerar os relatórios.")
        return

    if "Hits (API)" not in export_df.columns:
        export_df["Hits (API)"] = "—"

    doc_html = _render_rules_html(
        export_df,
        parsed,
        client_name=client_name,
        doc_title=doc_title,
        doc_notes=doc_notes,
        footer_txt=footer_txt,
        view_mode=view_mode,
    )
    doc_pdf = HTML(string=doc_html).write_pdf()
    doc_xlsx = _build_rules_excel(export_df, parsed, client_name, doc_title, doc_notes)

    safe_client = client_name.lower().replace(" ", "_")
    export_csv_cols = [c for c in display_cols if c != "Incluir" and c in export_df.columns]

    # --- 5. Exportação Multi-Formato (PDF, HTML, Excel, CSV) ---
    dl1, dl2, dl3, dl4 = st.columns(4)
    dl1.download_button(
        "📕 Relação de Regras (.pdf)",
        data=doc_pdf,
        file_name=f"relacao_regras_{safe_client}.pdf",
        mime="application/pdf",
        width="stretch",
        type="primary",
    )
    dl2.download_button(
        "🌐 Relação de Regras (.html)",
        data=doc_html.encode("utf-8"),
        file_name=f"relacao_regras_{safe_client}.html",
        mime="text/html",
        width="stretch",
    )
    dl3.download_button(
        "📊 Planilha de Regras (.xlsx)",
        data=doc_xlsx,
        file_name=f"relacao_regras_{safe_client}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        width="stretch",
    )
    dl4.download_button(
        "⬇️ Tabela (.csv)",
        data=export_df[export_csv_cols].to_csv(index=False).encode("utf-8-sig"),
        file_name=f"relacao_regras_{safe_client}.csv",
        mime="text/csv",
        width="stretch",
    )

    with st.expander("👁️ Pré-visualizar Relação Documental de Regras", expanded=True):
        st.iframe(doc_html, height=740)