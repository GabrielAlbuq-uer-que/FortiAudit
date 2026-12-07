from datetime import datetime
from html import escape
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components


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


def _build_policies_df(parsed: dict) -> pd.DataFrame:
    pair_seq_counter: dict[str, int] = {}
    rows = []

    for global_pos, p in enumerate(parsed["policies"], start=1):
        src_str = ", ".join(p["srcintf"]) or "any"
        dst_str = ", ".join(p["dstintf"]) or "any"
        iface_pair = f"{src_str} → {dst_str}"
        pair_seq_counter[iface_pair] = pair_seq_counter.get(iface_pair, 0) + 1

        rows.append(
            {
                "Ordem no Par": pair_seq_counter[iface_pair],
                "Ordem Global": global_pos,
                "Par de Interfaces": iface_pair,
                "ID": p["id"],
                "Nome": p["name"],
                "Status": "Ativa" if p["status"] == "enable" else "Desabilitada",
                "Ação": p["action"].upper(),
                "Descrição": _generate_short_description(p),
                "Responsável / Área": "TI / Infraestrutura",
                "End. Origem": ", ".join(p["srcaddr"]),
                "End. Destino": ", ".join(p["dstaddr"]),
                "Serviços": ", ".join(p["service"]),
                "NAT": "Sim" if p["nat"] == "enable" else "Não",
                "Comentários": p["comments"] or "",
            }
        )
    return pd.DataFrame(rows)


def _render_rules_html(df: pd.DataFrame, parsed: dict, client_name: str) -> str:
    now = datetime.now().strftime("%d/%m/%Y %H:%M")
    total = len(df)
    ativas = int((df["Status"] == "Ativa").sum())
    pares_count = df["Par de Interfaces"].nunique()

    groups_html = ""
    for pair_name, group in df.groupby("Par de Interfaces", sort=False):
        group_sorted = group.sort_values("Ordem Global")
        cards_html = ""
        for _, row in group_sorted.iterrows():
            cards_html += f"""
            <div class="rule-card">
              <div class="rc-head">
                <span class="rc-ord">{int(row['Ordem no Par'])}º</span>
                <span class="rc-id">ID #{int(row['ID'])}</span>
                <b>{escape(str(row['Nome']))}</b>
                <span class="rc-tag">{escape(str(row['Ação']))}</span>
                <span class="rc-tag">{escape(str(row['Status']))}</span>
                <span class="rc-resp">{escape(str(row['Responsável / Área']))}</span>
              </div>
              <p class="rc-desc">{escape(str(row['Descrição']))}</p>
              <div class="rc-meta">
                <span><b>Origem:</b> {escape(str(row['End. Origem']))}</span>
                <span><b>Destino:</b> {escape(str(row['End. Destino']))}</span>
                <span><b>Serviços:</b> {escape(str(row['Serviços']))}</span>
                <span><b>NAT:</b> {escape(str(row['NAT']))}</span>
              </div>
            </div>"""

        cards_html += """
        <div class="implicit-deny">
          <b>Implicit Deny (ID #0)</b> — Fim da lista deste par de interfaces (avaliação Top-Down).
        </div>"""

        groups_html += f"""
        <div class="pair-section">
          <div class="pair-header">
            <span class="pair-title">{escape(str(pair_name))}</span>
            <span class="pair-count">{len(group_sorted)} regra(s) • Ordem Top-Down ↓</span>
          </div>
          {cards_html}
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
  .hero small {{ opacity: .85; font-size: 12px; display: block; }}
  .kpis {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; margin-bottom: 14px; }}
  .kpi {{ background: #fff; border: 1px solid #e2e8f0; border-top: 3px solid #1f3a5f; border-radius: 8px; padding: 10px 14px; }}
  .kpi strong {{ font-size: 20px; display: block; color: #0f172a; }}
  .kpi span {{ font-size: 11.5px; color: #64748b; }}
  .pair-section {{ background: #fff; border: 1px solid #cbd5e1; border-radius: 10px; padding: 12px 14px; margin-bottom: 14px; break-inside: avoid; }}
  .pair-header {{ display: flex; justify-content: space-between; align-items: center; border-bottom: 2px solid #1f3a5f; padding-bottom: 7px; margin-bottom: 10px; }}
  .pair-title {{ font-size: 14px; font-weight: 700; color: #1f3a5f; }}
  .pair-count {{ font-size: 11.5px; color: #475569; font-weight: 600; }}
  .rule-card {{ background: #f8fafc; border: 1px solid #e2e8f0; border-left: 3px solid #1f3a5f; border-radius: 6px; padding: 9px 12px; margin-bottom: 8px; break-inside: avoid; }}
  .rc-head {{ display: flex; align-items: center; gap: 7px; flex-wrap: wrap; margin-bottom: 4px; font-size: 12.5px; }}
  .rc-ord {{ background: #334155; color: #fff; padding: 2px 7px; border-radius: 4px; font-weight: 700; font-size: 11px; }}
  .rc-id {{ background: #1f3a5f; color: #fff; padding: 2px 7px; border-radius: 4px; font-weight: 700; font-size: 11px; }}
  .rc-tag {{ background: #e2e8f0; color: #334155; padding: 2px 7px; border-radius: 10px; font-size: 10.5px; font-weight: 600; }}
  .rc-resp {{ margin-left: auto; font-size: 11px; color: #475569; }}
  .rc-desc {{ margin: 4px 0 6px; font-size: 12px; color: #1e293b; line-height: 1.4; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }}
  .rc-meta {{ display: flex; flex-wrap: wrap; gap: 14px; font-size: 10.5px; color: #475569; border-top: 1px solid #e2e8f0; padding-top: 5px; }}
  .implicit-deny {{ background: #f1f5f9; border: 1px dashed #94a3b8; color: #475569; border-radius: 6px; padding: 6px 10px; font-size: 11px; margin-top: 4px; }}
  footer {{ text-align: center; font-size: 11.5px; color: #64748b; margin-top: 16px; padding-top: 10px; border-top: 1px solid #cbd5e1; }}
</style>
</head>
<body>
  <div class="hero">
    <h1>Relação de Regras de Firewall — {escape(client_name)}</h1>
    <small>FortiGate: {escape(parsed['hostname'])} ({escape(parsed['model'])}) • Organizado por Par de Interfaces (Ordem Top-Down) • Gerado em {now}</small>
  </div>
  <div class="kpis">
    <div class="kpi"><strong>{pares_count}</strong><span>Pares de Interface</span></div>
    <div class="kpi"><strong>{total}</strong><span>Regras Listadas</span></div>
    <div class="kpi"><strong>{ativas}</strong><span>Regras Ativas</span></div>
  </div>
  {groups_html}
  <footer>© Copyright: Gabriel Albuquerque</footer>
</body>
</html>"""


def render_policies_dashboard(parsed: dict, audit: dict, client_name: str = "Matriz") -> None:
    st.subheader("🧱 Relação de Regras de Firewall (Por Interface • Top-Down)")
    st.caption("Documentação objetiva das políticas organizadas por par de interfaces na ordem exata de avaliação do FortiGate.")

    if not parsed["policies"]:
        st.info("Nenhuma política encontrada no bloco 'config firewall policy' do dump enviado.")
        return

    df = _build_policies_df(parsed)

    # --- 1. Filtros simples ---
    f1, f2, f3 = st.columns([2, 2, 1])
    search_txt = f1.text_input("Buscar (ID, nome, IP, serviço ou descrição)", placeholder="Ex.: HTTPS, 192.168, ERP...")
    pares_all = list(dict.fromkeys(df["Par de Interfaces"]))
    pares_sel = f2.multiselect("Par de Interfaces (Origem → Destino)", options=pares_all, default=pares_all)
    status_sel = f3.selectbox("Status", ["Todas", "Ativa", "Desabilitada"])

    filtered = df[df["Par de Interfaces"].isin(pares_sel)].copy()
    if status_sel != "Todas":
        filtered = filtered[filtered["Status"] == status_sel]
    if search_txt.strip():
        q = search_txt.strip().lower()
        mask = filtered.astype(str).apply(lambda col: col.str.lower().str.contains(q, na=False)).any(axis=1)
        filtered = filtered[mask]

    display_cols = [
        "Ordem no Par", "Ordem Global", "Par de Interfaces", "ID", "Nome", "Status", "Ação",
        "Descrição", "Responsável / Área", "End. Origem", "End. Destino", "Serviços", "NAT", "Comentários",
    ]
    editable_set = {"Descrição", "Responsável / Área", "Comentários"}

    # --- 2. Relação editável por Par de Interfaces (Top-Down) ---
    edited_chunks = []
    for pair_idx, (pair_name, group) in enumerate(filtered.groupby("Par de Interfaces", sort=False)):
        group_sorted = group.sort_values("Ordem Global")
        cols_pair = [c for c in display_cols if c != "Par de Interfaces"]
        readonly_pair = [c for c in cols_pair if c not in editable_set]

        with st.expander(f"🔀 {pair_name} — {len(group_sorted)} regra(s) • Top-Down ↓", expanded=True):
            ed = st.data_editor(
                group_sorted[cols_pair],
                use_container_width=True,
                hide_index=True,
                disabled=readonly_pair,
                key=f"pol_doc_{pair_idx}_{pair_name}",
                column_config={
                    "Ordem no Par": st.column_config.NumberColumn("Ordem ↓", format="%dº", width="small"),
                    "Ordem Global": st.column_config.NumberColumn("Seq.", format="#%d", width="small"),
                    "ID": st.column_config.NumberColumn("ID", format="%d", width="small"),
                    "Descrição": st.column_config.TextColumn("Descrição (máx. 2 linhas)", width="large"),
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
    doc_html = _render_rules_html(edited_full, parsed, client_name)
    safe_client = client_name.lower().replace(" ", "_")

    # --- 3. Exportação e Pré-visualização ---
    dl1, dl2 = st.columns(2)
    dl1.download_button(
        "🌐 Baixar Relação de Regras (.html)",
        data=doc_html.encode("utf-8"),
        file_name=f"relacao_regras_{safe_client}.html",
        mime="text/html",
        use_container_width=True,
        type="primary",
    )
    dl2.download_button(
        "⬇️ Exportar Tabela (.csv)",
        data=edited_full[display_cols].to_csv(index=False).encode("utf-8"),
        file_name=f"relacao_regras_{safe_client}.csv",
        mime="text/csv",
        use_container_width=True,
    )

    with st.expander("👁️ Pré-visualizar Relação Documental de Regras", expanded=True):
        components.html(doc_html, height=720, scrolling=True)