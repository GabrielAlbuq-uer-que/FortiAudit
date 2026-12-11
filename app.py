import base64
from copy import deepcopy
from html import escape
import json
from pathlib import Path
from ui_theme import inject_custom_css, render_empty_state, render_hero_banner
import pandas as pd
import requests
import streamlit as st
import urllib3
from weasyprint import HTML
from slides_builder import build_pptx_presentation
from fortigate_engine import audit_fortigate, parse_fortigate_cli
from panorama_view import render_panorama_html
from policies_dashboard import render_policies_dashboard
from report_builder import (
    build_docx_report,
    build_excel_report,
    build_pdf_report,
    generate_ollama_summary,
)
from sync_cves import ADVISORIES_PATH, sync_advisories
from topology_builder import (
    build_inter_vlan_matrix,
    build_mermaid_topology,
    build_topology_png,
)

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

st.set_page_config(
    page_title="FortiAudit — Auditoria & Documentação FortiGate",
    page_icon="🛡️",
    layout="wide",
)
inject_custom_css()


# ==============================================================================
# HELPERS: REST API FORTIOS (SOMENTE LEITURA), MERMAID E EDIÇÃO DO PANORAMA
# ==============================================================================
def fetch_fortigate_config_via_api(
    host: str,
    api_token: str,
    port: int = 443,
    vdom: str = "root",
    verify_ssl: bool = False,
    timeout: int = 25,
) -> tuple[str, dict]:
    """
    Coleta somente-leitura via REST API do FortiOS:
    - Valida conectividade e versão em /api/v2/monitor/system/status
    - Baixa backup .conf em memória (scope=global com fallback para scope=vdom)
    - Coleta hit_count das políticas para análise de regras sem uso
    """
    base_url = f"https://{host.strip()}:{int(port)}"
    headers = {
        "Authorization": f"Bearer {api_token.strip()}",
        "Accept": "application/json",
    }

    status_resp = requests.get(
        f"{base_url}/api/v2/monitor/system/status",
        headers=headers,
        params={"vdom": vdom},
        verify=verify_ssl,
        timeout=timeout,
    )
    status_resp.raise_for_status()
    status_json = status_resp.json()

    backup_resp = requests.get(
        f"{base_url}/api/v2/monitor/system/config/backup",
        headers=headers,
        params={"scope": "global"},
        verify=verify_ssl,
        timeout=timeout,
    )
    if backup_resp.status_code == 403:
        backup_resp = requests.get(
            f"{base_url}/api/v2/monitor/system/config/backup",
            headers=headers,
            params={"scope": "vdom", "vdom": vdom},
            verify=verify_ssl,
            timeout=timeout,
        )
    backup_resp.raise_for_status()
    raw_conf = backup_resp.text

    policy_hits: dict[str, int] = {}
    try:
        pol_resp = requests.get(
            f"{base_url}/api/v2/monitor/firewall/policy",
            headers=headers,
            params={"vdom": vdom},
            verify=verify_ssl,
            timeout=timeout,
        )
        if pol_resp.ok:
            for item in pol_resp.json().get("results", []):
                pid = str(item.get("policyid", ""))
                if pid:
                    policy_hits[pid] = int(item.get("hit_count", 0))
    except Exception:
        pass

    meta = {
        "serial": status_json.get("serial", ""),
        "version": status_json.get("version", ""),
        "build": status_json.get("build", ""),
        "vdom": vdom,
        "policy_hits": policy_hits,
    }
    return raw_conf, meta


def render_mermaid_interactive(mermaid_code: str, height: int = 560) -> None:
    """
    Renderiza o diagrama Mermaid usando IntersectionObserver + mermaid.render()
    para funcionar corretamente dentro de st.tabs / st.expander, com Zoom e download SVG.
    """
    code_json = json.dumps(mermaid_code)
    html = f"""
    <div style="background:#ffffff;border:1px solid #cbd5e1;border-radius:10px;padding:12px;font-family:'Segoe UI',system-ui,sans-serif;">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;gap:8px;flex-wrap:wrap;">
        <span id="mmd-status" style="font-size:12px;color:#475569;">Aguardando exibição do diagrama...</span>
        <div style="display:flex;gap:6px;">
          <button onclick="zoomSvg(1.2)" style="padding:4px 10px;border:1px solid #cbd5e1;border-radius:6px;background:#f8fafc;cursor:pointer;font-size:12px;">🔍 +</button>
          <button onclick="zoomSvg(0.8)" style="padding:4px 10px;border:1px solid #cbd5e1;border-radius:6px;background:#f8fafc;cursor:pointer;font-size:12px;">🔍 -</button>
          <button onclick="resetZoom()" style="padding:4px 10px;border:1px solid #cbd5e1;border-radius:6px;background:#f8fafc;cursor:pointer;font-size:12px;">100%</button>
          <button onclick="downloadSvg()" style="padding:4px 10px;border:none;border-radius:6px;background:#1f3a5f;color:#ffffff;cursor:pointer;font-size:12px;">⬇️ SVG</button>
        </div>
      </div>
      <div id="mmd-viewport" style="overflow:auto;max-height:{height - 78}px;border:1px dashed #e2e8f0;border-radius:8px;padding:14px;background:#f8fafc;text-align:center;">
        <div id="mmd-target" style="transform-origin:top center;transition:transform 0.15s ease;display:inline-block;"></div>
      </div>
    </div>

    <script type="module">
      const rawCode = {code_json};
      const statusEl = document.getElementById("mmd-status");
      const targetEl = document.getElementById("mmd-target");
      const viewportEl = document.getElementById("mmd-viewport");
      let currentScale = 1.0;
      let rendered = false;

      window.zoomSvg = (factor) => {{
        currentScale = Math.min(3.0, Math.max(0.4, currentScale * factor));
        targetEl.style.transform = `scale(${{currentScale}})`;
      }};
      window.resetZoom = () => {{
        currentScale = 1.0;
        targetEl.style.transform = "scale(1)";
      }};
      window.downloadSvg = () => {{
        const svgEl = targetEl.querySelector("svg");
        if (!svgEl) return;
        const blob = new Blob([svgEl.outerHTML], {{ type: "image/svg+xml;charset=utf-8" }});
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = "topologia_fortigate.svg";
        a.click();
        URL.revokeObjectURL(url);
      }};

      async function drawDiagram() {{
        if (rendered) return;
        statusEl.innerText = "Renderizando topologia interativa...";
        try {{
          const {{ default: mermaid }} = await import("https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs");
          mermaid.initialize({{
            startOnLoad: false,
            theme: "default",
            securityLevel: "loose",
            flowchart: {{ useMaxWidth: false, htmlLabels: true }}
          }});
          const uid = "fgt_mmd_" + Math.random().toString(36).slice(2, 9);
          const {{ svg }} = await mermaid.render(uid, rawCode);
          targetEl.innerHTML = svg;
          statusEl.style.color = "#15803d";
          statusEl.innerText = "Diagrama interativo carregado (use os controles para zoom ou exportar SVG).";
          rendered = true;
        }} catch (err) {{
          statusEl.style.color = "#b91c1c";
          statusEl.innerText = "Não foi possível carregar o Mermaid interativo (sem internet ou sintaxe incompatível). Utilize o diagrama PNG acima.";
        }}
      }}

      const observer = new IntersectionObserver((entries) => {{
        if (entries.some((e) => e.isIntersecting)) {{
          drawDiagram();
          observer.disconnect();
        }}
      }}, {{ threshold: 0.05 }});
      observer.observe(viewportEl);
    </script>
    """
    st.iframe(html, height=height)


def apply_panorama_edits(
    html: str,
    title: str,
    notes: str,
    logo_b64: str,
    footer_text: str,
) -> str:
    """Aplica edições customizadas ao HTML do panorama_view.py sem alterar o layout original."""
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


# ==============================================================================
# ESTADO DE SESSÃO (CONFIGURAÇÃO ATIVA + CACHE OLLAMA)
# ==============================================================================
if "config_raw" not in st.session_state:
    st.session_state["config_raw"] = ""
    st.session_state["config_source"] = ""
    st.session_state["api_meta"] = {}
if "ollama_text" not in st.session_state:
    st.session_state["ollama_text"] = ""

# ==============================================================================
# BARRA LATERAL (3 ORIGENS: .conf | CLI | REST API SOMENTE LEITURA)
# ==============================================================================
with st.sidebar:
    st.header("1. Identificação")
    client_name = st.text_input("Cliente / Unidade", value="Matriz")

    st.divider()
    st.header("2. Entrada FortiGate")

    input_mode = st.radio(
        "Origem da configuração",
        options=["📁 .conf", "💻 CLI", "🔌 API (RO)"],
        horizontal=True,
        label_visibility="collapsed",
    )

    # --- MODO 1: UPLOAD DE ARQUIVO (.conf / .txt / .log) ---
    if input_mode == "📁 .conf":
        cli_file = st.file_uploader(
            "Backup ou dump (.conf, .txt, .log)",
            type=["conf", "txt", "log"],
            help="Processamento 100% local em memória. Senhas e psksecret são sanitizados automaticamente.",
        )
        if cli_file is not None:
            content = cli_file.getvalue().decode("utf-8", errors="ignore")
            st.session_state["config_raw"] = content
            st.session_state["config_source"] = f"📁 {cli_file.name}"
            st.session_state["api_meta"] = {}

    # --- MODO 2: COLAR SAÍDA DA CLI ---
    elif input_mode == "💻 CLI":
        cli_pasted = st.text_area(
            "Cole a saída da CLI",
            height=155,
            placeholder="get system status\nshow full-configuration...",
        )
        if st.button("📥 Carregar CLI", width="stretch", type="primary"):
            if cli_pasted.strip():
                st.session_state["config_raw"] = cli_pasted
                st.session_state["config_source"] = "💻 Saída CLI colada"
                st.session_state["api_meta"] = {}
                st.rerun()
            else:
                st.warning("Cole o conteúdo da CLI antes de carregar.")

        with st.expander("📋 Comandos SSH (Somente Leitura)"):
            st.code(
                "get system status\n"
                "show system interface\n"
                "show firewall policy\n"
                "show firewall vip\n"
                "show router static\n"
                "show system sdwan\n"
                "show vpn ipsec phase1-interface\n"
                "show vpn ssl settings",
                language="bash",
            )

    # --- MODO 3: REST API FORTIOS (SOMENTE LEITURA) ---
    else:
        st.caption("Coleta somente-leitura via REST API do FortiOS (sem alterações no firewall).")
        c_host, c_port = st.columns([2.2, 1])
        api_host = c_host.text_input("IP / Host", placeholder="192.168.1.99")
        api_port = c_port.number_input("Porta", min_value=1, max_value=65535, value=443, step=1)
        api_vdom = st.text_input("VDOM", value="root")
        api_token = st.text_input(
            "Token REST API (Read-Only)",
            type="password",
            help="Gerado em System > Administrators > REST API Admin com perfil Read-Only.",
        )
        verify_ssl = st.checkbox(
            "Validar certificado SSL",
            value=False,
            help="Deixe desmarcado para firewalls internos com certificado autoassinado.",
        )

        if st.button("🔌 Coletar via API (RO)", width="stretch", type="primary"):
            if not api_host.strip() or not api_token.strip():
                st.warning("Informe o IP/Host e o Token REST API.")
            else:
                with st.spinner(f"Conectando em https://{api_host.strip()}:{int(api_port)}..."):
                    try:
                        conf_txt, meta = fetch_fortigate_config_via_api(
                            host=api_host.strip(),
                            api_token=api_token.strip(),
                            port=int(api_port),
                            vdom=api_vdom.strip() or "root",
                            verify_ssl=verify_ssl,
                        )
                        st.session_state["config_raw"] = conf_txt
                        st.session_state["config_source"] = (
                            f"🔌 API RO ({api_host.strip()} • {api_vdom.strip() or 'root'})"
                        )
                        st.session_state["api_meta"] = meta
                        st.rerun()
                    except requests.HTTPError as exc:
                        code = exc.response.status_code if exc.response is not None else 0
                        if code == 401:
                            st.error("Erro 401: Token inválido ou expirado.")
                        elif code == 403:
                            st.error("Erro 403: Sem permissão de leitura ou IP fora dos Trusted Hosts.")
                        else:
                            st.error(f"Erro HTTP {code} ao consultar a API do FortiGate.")
                    except requests.ConnectionError:
                        st.error("Não foi possível alcançar o FortiGate. Verifique IP, porta HTTPS e rota/VPN.")
                    except requests.Timeout:
                        st.error("Tempo limite excedido ao aguardar resposta da API.")
                    except Exception as exc:
                        st.error(f"Falha na coleta via API: {exc}")

        with st.expander("🛡️ Como criar o Token Read-Only"):
            st.markdown(
                "1. Em **System → Admin Profiles**, crie um perfil com permissões apenas em **Read**.\n"
                "2. Em **System → Administrators → Create New → REST API Admin**, vincule o perfil.\n"
                "3. Restrinja **Trusted Hosts** ao IP da sua estação de análise.\n"
                "4. Copie a **API Key** gerada e cole acima."
            )

    # Indicador de fonte ativa
    if st.session_state["config_raw"].strip():
        kb_size = len(st.session_state["config_raw"].encode("utf-8")) / 1024
        st.success(f"**Ativo:** {st.session_state['config_source']} ({kb_size:.1f} KB)")
        if st.button("🗑️ Limpar configuração carregada", width="stretch"):
            st.session_state["config_raw"] = ""
            st.session_state["config_source"] = ""
            st.session_state["api_meta"] = {}
            st.session_state["ollama_text"] = ""
            st.rerun()

    st.divider()
    with st.expander("3. IA Local (Ollama — Opcional)", expanded=False):
        use_ollama = st.checkbox("Habilitar Parecer Executivo (Ollama)", value=False)
        ollama_model = st.text_input("Modelo", value="qwen2.5:3b", disabled=not use_ollama)

# ==============================================================================
# CABEÇALHO E PROCESSAMENTO
# ==============================================================================
raw_cli = st.session_state.get("config_raw", "")
api_meta = st.session_state.get("api_meta", {})

if not raw_cli.strip():
    render_empty_state()
    st.stop()

parsed = parse_fortigate_cli(raw_cli)
audit = audit_fortigate(parsed)
mermaid_code = build_mermaid_topology(parsed)
topology_png = build_topology_png(parsed)
inter_vlan_df = build_inter_vlan_matrix(parsed)
fw = audit["deep_insights"]["firmware_check"]

if use_ollama and st.sidebar.button("🤖 Gerar Parecer com Ollama", width="stretch"):
    with st.spinner(f"Gerando parecer executivo com {ollama_model}..."):
        try:
            st.session_state["ollama_text"] = generate_ollama_summary(parsed, audit, model=ollama_model)
        except Exception as exc:
            st.warning(f"Ollama indisponível ({exc}). Seguindo com relatório determinístico.")

# ==============================================================================
# KPIS SUPERIORES
# ==============================================================================
c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Score de Segurança", f"{audit['score']}/100", audit["grade"])
c2.metric("Cobertura CIS", f"{audit['cobertura_pct']}%", f"{audit['peso_aplicavel']}/100 pts")
c3.metric("Firmware / Branch", parsed["firmware_semver"] or "—", fw["branch_status"])
c4.metric("CVEs Críticos Ativos", len(fw["active_critical_cves"]))
c5.metric(
    "Shadow / VIPs Órfãos",
    f"{len(audit['deep_insights']['shadow_rules'])} / {len(audit['deep_insights']['orphan_vips'])}",
)

st.info(f"**Memória de cálculo do Score:** `{audit['formula_texto']}`")

# ==============================================================================
# EDITOR UNIFICADO (PANORAMA, PDF, DOCX E EXCEL)
# ==============================================================================
wans_active = [i for i in parsed["interfaces"] if i["role"] == "wan" and i["status"] != "down"]
crit_high_default = sum(1 for f in audit["findings"] if f["severidade"] in {"Crítica", "Alta"})
default_exec_summary = (
    st.session_state.get("ollama_text")
    or f"O firewall {parsed['hostname']} ({parsed['model']}) gerencia {len(wans_active)} link(s) WAN, "
       f"{len(parsed['vlans'])} VLAN(s) e {len(parsed['policies'])} política(s). "
       f"Foram identificados {crit_high_default} ponto(s) de atenção críticos/altos que merecem decisão da gestão."
)

with st.expander("✏️ Editar Relatórios (Panorama Executivo, PDF, DOCX e Excel)", expanded=False):
    ec1, ec2, ec3 = st.columns(3)
    custom_client = ec1.text_input("Cliente / Unidade no Relatório", value=client_name)
    custom_title = ec2.text_input("Título do Panorama", value="Panorama de Segurança do Firewall")
    custom_footer = ec3.text_input("Rodapé / Responsável Técnico", value="© Copyright: Gabriel Albuquerque")

    custom_summary = st.text_area(
        "Resumo Executivo (cabeçalho do Panorama + seção inicial do PDF/DOCX)",
        value=default_exec_summary,
        height=90,
    )
    custom_notes = st.text_area(
        "Observações / Recomendações Adicionais do Analista (opcional)",
        value="",
        placeholder="Ex.: Priorizar atualização de firmware na próxima janela de manutenção...",
        height=80,
    )

    logo_file = st.file_uploader(
        "Logo da empresa no Panorama Executivo (substitui 'Espaço para o logo da empresa')",
        type=["png", "jpg", "jpeg"],
    )
    logo_b64 = ""
    logo_bytes = logo_file.getvalue() if logo_file is not None else None
    if logo_file is not None:
        mime = "image/png" if logo_file.name.lower().endswith(".png") else "image/jpeg"
        logo_b64 = f"data:{mime};base64,{base64.b64encode(logo_file.getvalue()).decode()}"

    edited_findings = audit["findings"]
    if edited_findings:
        st.markdown("**Achados e Melhorias (edite textos ou desmarque 'Incluir' para omitir nos relatórios):**")
        df_find = pd.DataFrame(edited_findings)
        df_find.insert(0, "Incluir", True)
        df_find_edited = st.data_editor(
            df_find,
            width="stretch",
            hide_index=True,
            key="global_findings_editor",
            column_config={
                "Incluir": st.column_config.CheckboxColumn("Incluir", default=True),
                "severidade": st.column_config.SelectboxColumn(
                    "Severidade",
                    options=["Crítica", "Alta", "Média", "Baixa"],
                    required=True,
                ),
            },
        )
        edited_findings = (
            df_find_edited[df_find_edited["Incluir"]]
            .drop(columns=["Incluir"])
            .to_dict(orient="records")
        )

edited_audit = deepcopy(audit)
edited_audit["findings"] = edited_findings

# Texto consolidado enviado ao report_builder (PDF / DOCX)
combined_report_summary = custom_summary.strip()
if custom_notes.strip():
    combined_report_summary = f"{combined_report_summary}\n\nObservações do Analista:\n{custom_notes.strip()}"

# ==============================================================================
# EXPORTAÇÃO DOCX / PDF / EXCEL
# ==============================================================================
safe_name = (custom_client or client_name).lower().replace(" ", "_")
pdf_bytes = build_pdf_report(
    parsed, edited_audit, custom_client, topology_png, inter_vlan_df, combined_report_summary
)
docx_bytes = build_docx_report(
    parsed, edited_audit, custom_client, topology_png, inter_vlan_df, combined_report_summary
)
xlsx_bytes = build_excel_report(parsed, edited_audit, custom_client, inter_vlan_df)
pptx_bytes = build_pptx_presentation(
       parsed=parsed,
       audit=edited_audit,
       client_name=custom_client,
       topology_png=topology_png,
       title=custom_title,
       summary_text=custom_summary,
       notes_text=custom_notes,
       footer_text=custom_footer,
       logo_bytes=logo_bytes,
       policy_hits=api_meta.get("policy_hits", {}),
   )

b1, b2, b3, b4= st.columns(4)
b1.download_button(
    "📕 Baixar Relatório PDF (.pdf)",
    data=pdf_bytes,
    file_name=f"auditoria_fortigate_{safe_name}.pdf",
    mime="application/pdf",
    width="stretch",
    type="primary",
)
b2.download_button(
    "📘 Baixar Relatório Word (.docx)",
    data=docx_bytes,
    file_name=f"auditoria_fortigate_{safe_name}.docx",
    mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    width="stretch",
)
b3.download_button(
    "📊 Baixar Planilha Excel (.xlsx)",
    data=xlsx_bytes,
    file_name=f"auditoria_fortigate_{safe_name}.xlsx",
    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    width="stretch",
)
b4.download_button(
       "📽️ Slides Cliente (.pptx)",
       data=pptx_bytes,
       file_name=f"apresentacao_fortigate_{safe_name}.pptx",
       mime="application/vnd.openxmlformats-officedocument.presentationml.presentation",
       width="stretch",
   )

# ==============================================================================
# ABAS PRINCIPAIS
# ==============================================================================
tab_pan, tab_rules, tab_score, tab_aud, tab_topo, tab_fw, tab_inv, tab_sync = st.tabs([
    "📋 Panorama Executivo",
    f"🧱 Dashboard de Regras ({len(parsed['policies'])})",
    "📊 Critérios do Score",
    f"🔍 Melhorias ({len(edited_audit['findings'])})",
    "🗺️ Topologia & Inter-VLAN",
    "🧬 Firmware & CVEs PSIRT",
    "📦 Inventário Completo",
    "🔄 Sincronizar CVEs",
])

# --- ABA 1: PANORAMA EXECUTIVO ---
with tab_pan:
    # Mantém 100% do layout original do panorama_view.py e aplica as customizações
    panorama_html_raw = render_panorama_html(parsed, edited_audit, custom_client, custom_summary)
    panorama_html = apply_panorama_edits(
        html=panorama_html_raw,
        title=custom_title,
        notes=custom_notes,
        logo_b64=logo_b64,
        footer_text=custom_footer,
    )
    panorama_pdf = HTML(string=panorama_html).write_pdf()

    col_dl1, col_dl2 = st.columns(2)
    col_dl1.download_button(
        label="📕 Baixar Panorama Executivo (.pdf)",
        data=panorama_pdf,
        file_name=f"panorama_executivo_{safe_name}.pdf",
        mime="application/pdf",
        width="stretch",
        type="primary",
    )
    col_dl2.download_button(
        label="🌐 Baixar Panorama Executivo (.html)",
        data=panorama_html.encode("utf-8"),
        file_name=f"panorama_executivo_{safe_name}.html",
        mime="text/html",
        width="stretch",
    )

    st.iframe(panorama_html, height=1380)

# --- ABA 2: DASHBOARD DE REGRAS ---
with tab_rules:
    if api_meta.get("policy_hits"):
        hits_map = api_meta["policy_hits"]
        zero_hit_ids = [
            p["id"] for p in parsed["policies"]
            if p["status"] == "enable" and hits_map.get(str(p["id"]), 0) == 0
        ]
        st.info(
            f"**Dados de telemetria REST API:** {len(hits_map)} políticas monitoradas • "
            f"**{len(zero_hit_ids)}** regra(s) ativa(s) com **0 hits**."
        )
        if zero_hit_ids:
            with st.expander("🔍 Ver regras ativas com 0 hits (candidatas à revisão/limpeza)"):
                df_zero = pd.DataFrame([
                    {
                        "ID": p["id"],
                        "Nome": p["name"],
                        "Origem": ", ".join(p["srcintf"]),
                        "Destino": ", ".join(p["dstintf"]),
                        "Serviços": ", ".join(p["service"]),
                        "Hits": 0,
                    }
                    for p in parsed["policies"]
                    if p["id"] in zero_hit_ids
                ])
                st.dataframe(df_zero, width="stretch", hide_index=True)

    render_policies_dashboard(parsed, edited_audit, custom_client)

# --- ABA 3: CRITÉRIOS DO SCORE ---
with tab_score:
    df_crit = pd.DataFrame(edited_audit["criteria"])
    st.dataframe(
        df_crit[
            ["id", "pilar", "criterio", "referencia", "status", "pontos_obtidos", "peso_max", "regra_calculo", "evidencia"]
        ],
        width="stretch",
        hide_index=True,
    )
    df_eval = df_crit[df_crit["status"] != "Não avaliado"]
    if not df_eval.empty:
        pilar_sum = df_eval.groupby("pilar", as_index=False)[["pontos_obtidos", "peso_max"]].sum()
        pilar_sum["aderencia_pct"] = ((pilar_sum["pontos_obtidos"] / pilar_sum["peso_max"]) * 100).round(1)
        st.bar_chart(pilar_sum.set_index("pilar")["aderencia_pct"])

# --- ABA 4: MELHORIAS ---
with tab_aud:
    if combined_report_summary:
        st.info(combined_report_summary)
    if not edited_audit["findings"]:
        st.success("Nenhum ponto de melhoria listado.")
    for f in edited_audit["findings"]:
        badge = {"Crítica": "🔴", "Alta": "🟠", "Média": "🟡", "Baixa": "🔵"}.get(f["severidade"], "⚪")
        with st.expander(
            f"{badge} [{f['severidade']}] {f['titulo']} — {f['categoria']}",
            expanded=f["severidade"] in {"Crítica", "Alta"},
        ):
            st.markdown(f"**Impacto para o negócio:** {f['linguagem_simples']}")
            st.markdown(f"**Evidência técnica:** {f['detalhe_tecnico']}")
            st.markdown(f"**Melhoria recomendada:** {f['recomendacao']} *(Ref.: {f['referencia']})*")
            if f.get("correcao_cli"):
                st.code(f["correcao_cli"], language="bash")

# --- ABA 5: TOPOLOGIA & INTER-VLAN ---
with tab_topo:
    st.subheader("Diagrama de Topologia (Embutido no PDF/DOCX)")
    st.image(topology_png, width="stretch")
    st.download_button(
        "⬇️ Baixar Topologia (.png)",
        data=topology_png,
        file_name=f"topologia_{safe_name}.png",
        mime="image/png",
    )

    with st.expander("🔀 Visualizar Diagrama Interativo (Mermaid + Zoom/SVG)", expanded=True):
        render_mermaid_interactive(mermaid_code, height=560)

    with st.expander("📄 Código Fonte Mermaid (.mmd)", expanded=False):
        st.code(mermaid_code, language="mermaid")

    st.subheader("Matriz de Comunicação Inter-VLAN")
    if not inter_vlan_df.empty:
        st.dataframe(inter_vlan_df, width="stretch")
    else:
        st.caption("Nenhuma VLAN encontrada no dump para montar a matriz.")

# --- ABA 6: FIRMWARE & CVES PSIRT ---
with tab_fw:
    st.subheader(f"FortiOS {fw['semver'] or 'Desconhecido'} — {fw['branch_status']}")
    st.caption(f"Base PSIRT atualizada em: {fw['advisories_updated_at'] or 'N/A'}")
    if fw["matched_cves"]:
        st.dataframe(pd.DataFrame(fw["matched_cves"]), width="stretch", hide_index=True)
    else:
        st.success("Nenhum CVE conhecido na base local para esta versão do FortiOS.")

# --- ABA 7: INVENTÁRIO COMPLETO ---
with tab_inv:
    st.subheader("Shadow Rules Detectadas")
    if edited_audit["deep_insights"]["shadow_rules"]:
        st.dataframe(pd.DataFrame(edited_audit["deep_insights"]["shadow_rules"]), width="stretch", hide_index=True)
    else:
        st.caption("Nenhuma Shadow Rule detectada.")

    st.subheader("VIPs Órfãos")
    if edited_audit["deep_insights"]["orphan_vips"]:
        st.dataframe(pd.DataFrame(edited_audit["deep_insights"]["orphan_vips"]), width="stretch", hide_index=True)
    else:
        st.caption("Nenhum VIP órfão detectado.")

    st.subheader("Interfaces & VLANs")
    if parsed["interfaces"]:
        st.dataframe(pd.DataFrame(parsed["interfaces"]), width="stretch", hide_index=True)
    else:
        st.caption("Nenhuma interface encontrada.")

# --- ABA 8: SINCRONIZAR CVES ---
with tab_sync:
    st.subheader("🔄 Base de Conhecimento Local (NVD API 2.0 + CISA KEV)")
    st.caption(
        "Sincronize o arquivo `fortios_advisories.json` com as vulnerabilidades mais recentes de FortiOS "
        "sem enviar nenhum dado do seu firewall para a internet."
    )

    adv_path = Path(ADVISORIES_PATH)
    adv_data = (
        json.loads(adv_path.read_text(encoding="utf-8"))
        if adv_path.exists()
        else {"cves": [], "updated_at": "—"}
    )
    cves_list = adv_data.get("cves", [])
    kev_count = sum(1 for c in cves_list if c.get("known_exploited"))

    m1, m2, m3 = st.columns(3)
    m1.metric("Última Atualização", adv_data.get("updated_at", "—"))
    m2.metric("CVEs na Base Local", len(cves_list))
    m3.metric("Explorados (CISA KEV)", kev_count)

    st.divider()

    sc1, sc2 = st.columns(2)
    days_back = sc1.slider("Janela de busca na NVD (dias)", min_value=30, max_value=120, value=120, step=15)
    nvd_key = sc2.text_input(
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
        st.dataframe(df_cves, width="stretch", hide_index=True)
    else:
        st.info("Nenhum CVE cadastrado ainda. Clique em **Atualizar Base de CVEs Agora**.")

st.divider()
st.markdown(
    f"<div style='text-align:center; color:#64748b; font-size:12px; padding:6px 0;'>"
    f"{escape(custom_footer or '© Copyright: Gabriel Albuquerque')}"
    f"</div>",
    unsafe_allow_html=True,
)