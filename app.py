import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
import json


from pathlib import Path
from sync_cves import ADVISORIES_PATH, sync_advisories
from panorama_view import render_panorama_html
from weasyprint import HTML
from policies_dashboard import render_policies_dashboard
from fortigate_engine import audit_fortigate, parse_fortigate_cli
from report_builder import (
    build_docx_report,
    build_excel_report,
    build_pdf_report,
    generate_ollama_summary,
)
from topology_builder import (
    build_inter_vlan_matrix,
    build_mermaid_topology,
    build_topology_png,
)

st.set_page_config(page_title="FortiGate Auditor Pro", page_icon="🛡️", layout="wide")

st.title("🛡️ FortAudit — Auditoria Profunda, Topologia & CVEs")
st.caption("Suba o dump SSH ou backup .conf do FortiGate para gerar o Score CIS auditável, topologia automática, análise de CVEs e relatórios em PDF, DOCX e Excel.")

with st.sidebar:
    st.header("1. Identificação")
    client_name = st.text_input("Cliente / Unidade", value="Matriz")

    st.divider()
    st.header("2. Entrada FortiGate CLI")
    cli_file = st.file_uploader("Upload (.conf, .txt, .log)", type=["conf", "txt", "log"])
    cli_pasted = st.text_area("Ou cole a saída da CLI", height=180)

    st.divider()
    st.header("3. IA Local (Opcional)")
    use_ollama = st.checkbox("Gerar Parecer Executivo (Ollama)")
    ollama_model = st.text_input("Modelo", value="llama3.1", disabled=not use_ollama)
    
    

raw_cli = cli_file.read().decode("utf-8", errors="ignore") if cli_file is not None else cli_pasted
if not raw_cli.strip():
    st.info("Envie o arquivo `.conf` ou o dump SSH na barra lateral para iniciar a auditoria.")
    st.stop()

parsed = parse_fortigate_cli(raw_cli)
audit = audit_fortigate(parsed)
mermaid_code = build_mermaid_topology(parsed)
topology_png = build_topology_png(parsed)
inter_vlan_df = build_inter_vlan_matrix(parsed)
fw = audit["deep_insights"]["firmware_check"]

ai_summary = ""
if use_ollama:
    with st.spinner(f"Gerando parecer executivo com {ollama_model}..."):
        try:
            ai_summary = generate_ollama_summary(parsed, audit, model=ollama_model)
        except Exception as exc:
            st.warning(f"Ollama indisponível ({exc}). Seguindo com relatório determinístico.")

# --- KPIs ---
c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Score de Segurança", f"{audit['score']}/100", audit["grade"])
c2.metric("Cobertura CIS", f"{audit['cobertura_pct']}%", f"{audit['peso_aplicavel']}/100 pts")
c3.metric("Firmware / Branch", parsed["firmware_semver"] or "—", fw["branch_status"])
c4.metric("CVEs Críticos Ativos", len(fw["active_critical_cves"]))
c5.metric("Shadow / VIPs Órfãos", f"{len(audit['deep_insights']['shadow_rules'])} / {len(audit['deep_insights']['orphan_vips'])}")

st.info(f"**Memória de cálculo do Score:** `{audit['formula_texto']}`")

# --- Exportação DOCX / PDF / Excel ---
safe_name = client_name.lower().replace(" ", "_")
pdf_bytes = build_pdf_report(parsed, audit, client_name, topology_png, inter_vlan_df, ai_summary)
docx_bytes = build_docx_report(parsed, audit, client_name, topology_png, inter_vlan_df, ai_summary)
xlsx_bytes = build_excel_report(parsed, audit, client_name, inter_vlan_df)

b1, b2, b3 = st.columns(3)
b1.download_button("📕 Baixar Relatório PDF (.pdf)", data=pdf_bytes, file_name=f"auditoria_fortigate_{safe_name}.pdf", mime="application/pdf", use_container_width=True, type="primary")
b2.download_button("📘 Baixar Relatório Word (.docx)", data=docx_bytes, file_name=f"auditoria_fortigate_{safe_name}.docx", mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document", use_container_width=True)
b3.download_button("📊 Baixar Planilha Excel (.xlsx)", data=xlsx_bytes, file_name=f"auditoria_fortigate_{safe_name}.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", use_container_width=True)

# --- Abas ---
tab_pan, tab_rules, tab_score, tab_aud, tab_topo, tab_fw, tab_inv, tab_sync= st.tabs([
    "📋 Panorama Executivo",
    f"🧱 Dashboard de Regras ({len(parsed['policies'])})",
    "📊 Critérios do Score",
    f"🔍 Melhorias ({len(audit['findings'])})",
    "🗺️ Topologia & Inter-VLAN",
    "🧬 Firmware & CVEs PSIRT",
    "🧱 Inventário Completo",
    "🔄 Sincronizar CVEs",
])

with tab_pan:
    panorama_html = render_panorama_html(parsed, audit, client_name, ai_summary)
    panorama_pdf = HTML(string=panorama_html).write_pdf()

    col_dl1, col_dl2 = st.columns(2)
    col_dl1.download_button(
        label="📕 Baixar Panorama Executivo (.pdf)",
        data=panorama_pdf,
        file_name=f"panorama_executivo_{safe_name}.pdf",
        mime="application/pdf",
        use_container_width=True,
        type="primary",
    )
    col_dl2.download_button(
        label="🌐 Baixar Panorama Executivo (.html)",
        data=panorama_html.encode("utf-8"),
        file_name=f"panorama_executivo_{safe_name}.html",
        mime="text/html",
        use_container_width=True,
    )

    components.html(panorama_html, height=1380, scrolling=True)
    
with tab_rules:
    render_policies_dashboard(parsed, audit, client_name)

with tab_score:
    df_crit = pd.DataFrame(audit["criteria"])
    st.dataframe(df_crit[["id", "pilar", "criterio", "referencia", "status", "pontos_obtidos", "peso_max", "regra_calculo", "evidencia"]], use_container_width=True, hide_index=True)
    df_eval = df_crit[df_crit["status"] != "Não avaliado"]
    if not df_eval.empty:
        pilar_sum = df_eval.groupby("pilar", as_index=False)[["pontos_obtidos", "peso_max"]].sum()
        pilar_sum["aderencia_pct"] = ((pilar_sum["pontos_obtidos"] / pilar_sum["peso_max"]) * 100).round(1)
        st.bar_chart(pilar_sum.set_index("pilar")["aderencia_pct"])

with tab_aud:
    if ai_summary:
        st.info(ai_summary)
    for f in audit["findings"]:
        badge = {"Crítica": "🔴", "Alta": "🟠", "Média": "🟡", "Baixa": "🔵"}.get(f["severidade"], "⚪")
        with st.expander(f"{badge} [{f['severidade']}] {f['titulo']} — {f['categoria']}", expanded=f["severidade"] in {"Crítica", "Alta"}):
            st.markdown(f"**Impacto para o negócio:** {f['linguagem_simples']}")
            st.markdown(f"**Evidência técnica:** {f['detalhe_tecnico']}")
            st.markdown(f"**Melhoria recomendada:** {f['recomendacao']} *(Ref.: {f['referencia']})*")
            if f["correcao_cli"]:
                st.code(f["correcao_cli"], language="bash")

with tab_topo:
    st.subheader("Diagrama de Topologia (Embutido no PDF/DOCX)")
    st.image(topology_png, use_container_width=True)
    with st.expander("Visualizar diagrama interativo Mermaid"):
        components.html(
            f"""<script type="module">import mermaid from 'https://cdn.jsdelivr.net/npm/mermaid@10/dist/mermaid.esm.min.mjs'; mermaid.initialize({{startOnLoad:true}});</script>
            <div class="mermaid">{mermaid_code}</div>""",
            height=420,
            scrolling=True,
        )
        st.code(mermaid_code, language="mermaid")
    st.subheader("Matriz de Comunicação Inter-VLAN")
    if not inter_vlan_df.empty:
        st.dataframe(inter_vlan_df, use_container_width=True)
    else:
        st.caption("Nenhuma VLAN encontrada no dump para montar a matriz.")

with tab_fw:
    st.subheader(f"FortiOS {fw['semver'] or 'Desconhecido'} — {fw['branch_status']}")
    st.caption(f"Base PSIRT atualizada em: {fw['advisories_updated_at'] or 'N/A'}")
    if fw["matched_cves"]:
        st.dataframe(pd.DataFrame(fw["matched_cves"]), use_container_width=True, hide_index=True)
    else:
        st.success("Nenhum CVE conhecido na base local para esta versão do FortiOS.")

with tab_inv:
    st.subheader("Shadow Rules Detectadas")
    if audit["deep_insights"]["shadow_rules"]:
        st.dataframe(pd.DataFrame(audit["deep_insights"]["shadow_rules"]), use_container_width=True, hide_index=True)
    else:
        st.caption("Nenhuma Shadow Rule detectada.")
    st.subheader("VIPs Órfãos")
    if audit["deep_insights"]["orphan_vips"]:
        st.dataframe(pd.DataFrame(audit["deep_insights"]["orphan_vips"]), use_container_width=True, hide_index=True)
    else:
        st.caption("Nenhum VIP órfão detectado.")
    st.subheader("Interfaces & VLANs")
    st.dataframe(pd.DataFrame(parsed["interfaces"]), use_container_width=True, hide_index=True)
    
with tab_sync:
    st.subheader("🔄 Base de Conhecimento Local (NVD API 2.0 + CISA KEV)")
    st.caption(
        "Sincronize o arquivo `fortios_advisories.json` com as vulnerabilidades mais recentes de FortiOS "
        "sem enviar nenhum dado do seu firewall para a internet."
    )

    adv_path = Path(ADVISORIES_PATH)
    adv_data = json.loads(adv_path.read_text(encoding="utf-8")) if adv_path.exists() else {"cves": [], "updated_at": "—"}
    cves_list = adv_data.get("cves", [])
    kev_count = sum(1 for c in cves_list if c.get("known_exploited"))

    # Resumo da base atual
    m1, m2, m3 = st.columns(3)
    m1.metric("Última Atualização", adv_data.get("updated_at", "—"))
    m2.metric("CVEs na Base Local", len(cves_list))
    m3.metric("Explorados (CISA KEV)", kev_count)

    st.divider()

    # Controles de sincronização
    c1, c2 = st.columns(2)
    days_back = c1.slider("Janela de busca na NVD (dias)", min_value=30, max_value=120, value=120, step=15)
    nvd_key = c2.text_input(
        "NVD API Key (opcional)",
        type="password",
        help="Opcional. Aumenta o limite de requisições na API do NIST.",
    )

    if st.button("🔄 Atualizar Base de CVEs Agora", type="primary"):
        with st.spinner("Consultando NVD API 2.0 e CISA KEV..."):
            try:
                res = sync_advisories(days_back=days_back, nvd_api_key=nvd_key)
                st.success(
                    f"Base atualizada em {res['updated_at']}! "
                    f"+{res['added']} novos, {res['updated']} atualizados (Total: {res['total']} CVEs)."
                )
                st.rerun()
            except Exception as exc:
                st.error(f"Falha ao sincronizar base de CVEs: {exc}")

    # Tabela da base local carregada
    if cves_list:
        st.markdown("**CVEs cadastrados na base local**")
        df_cves = pd.DataFrame([
            {
                "CVE": c.get("cve", ""),
                "CVSS": c.get("cvss", 0.0),
                "Severidade": c.get("severity", ""),
                "Módulo": c.get("module", "any"),
                "CISA KEV": "Sim" if c.get("known_exploited") else "Não",
                "Resumo": c.get("title", ""),
            }
            for c in cves_list
        ])
        st.dataframe(df_cves, use_container_width=True, hide_index=True)
    else:
        st.info("Nenhum CVE cadastrado ainda. Clique em **Atualizar Base de CVEs Agora**.")

st.divider()
st.markdown(
    "<div style='text-align:center; color:#64748b; font-size:12px; padding:6px 0;'>"
    "© Copyright: Gabriel Albuquerque"
    "</div>",
    unsafe_allow_html=True,
)