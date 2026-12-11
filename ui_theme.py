from html import escape
import streamlit as st


def inject_custom_css() -> None:
    """Aplica identidade visual FortiAudit (SaaS Clean: Navy + Teal + Slate)."""
    st.markdown(
        """
        <style>
        /* 1. Layout geral e espaçamento superior */
        .block-container {
            padding-top: 1.5rem !important;
            padding-bottom: 2.5rem !important;
            max-width: 1400px;
        }
        /* Mantém o botão de recolher/abrir sidebar visível, removendo a faixa branca */
        header[data-testid="stHeader"] {
            background: transparent !important;
        }
        #MainMenu, footer {
            visibility: hidden;
        }

        /* 2. Barra lateral */
        section[data-testid="stSidebar"] {
            background-color: #ffffff;
            border-right: 1px solid #e2e8f0;
        }
        section[data-testid="stSidebar"] .block-container {
            padding-top: 1.2rem !important;
        }

        /* 3. Cards de KPI (st.metric) */
        div[data-testid="stMetric"] {
            background: #ffffff;
            border: 1px solid #e2e8f0;
            border-top: 3.5px solid #1f3a5f;
            border-radius: 10px;
            padding: 14px 16px;
            box-shadow: 0 2px 6px rgba(15, 23, 42, 0.04);
            transition: transform 0.15s ease, box-shadow 0.15s ease;
        }
        div[data-testid="stMetric"]:hover {
            transform: translateY(-2px);
            box-shadow: 0 6px 14px rgba(15, 23, 42, 0.08);
        }
        div[data-testid="stMetricLabel"] {
            font-size: 0.78rem !important;
            font-weight: 700 !important;
            color: #475569 !important;
            text-transform: uppercase;
            letter-spacing: 0.03em;
        }
        div[data-testid="stMetricValue"] {
            font-size: 1.65rem !important;
            font-weight: 700 !important;
            color: #0f172a !important;
        }

        /* 4. Abas modernas em estilo Pills */
        div[data-baseweb="tab-list"] {
            gap: 6px;
            background-color: #eef2f6;
            padding: 6px;
            border-radius: 10px;
            border: 1px solid #cbd5e1;
            flex-wrap: wrap;
        }
        button[data-baseweb="tab"] {
            border-radius: 7px !important;
            padding: 6px 14px !important;
            font-weight: 600 !important;
            font-size: 0.85rem !important;
            color: #334155 !important;
            background: transparent !important;
            border: none !important;
            transition: all 0.15s ease;
        }
        button[data-baseweb="tab"]:hover {
            background-color: rgba(31, 58, 95, 0.08) !important;
            color: #1f3a5f !important;
        }
        button[data-baseweb="tab"][aria-selected="true"] {
            background-color: #1f3a5f !important;
            color: #ffffff !important;
            box-shadow: 0 2px 6px rgba(31, 58, 95, 0.25);
        }
        div[data-baseweb="tab-highlight"] {
            display: none !important;
        }

        /* 5. Expanders e containers com borda */
        details[data-testid="stExpander"] {
            background-color: #ffffff;
            border: 1px solid #e2e8f0 !important;
            border-radius: 10px !important;
            box-shadow: 0 1px 4px rgba(15, 23, 42, 0.03);
        }
        details[data-testid="stExpander"] summary {
            font-weight: 600;
            color: #1e293b;
        }

        /* 6. Botões */
        button[kind="primary"] {
            background-color: #1f3a5f !important;
            border-color: #1f3a5f !important;
            border-radius: 8px !important;
            font-weight: 600 !important;
        }
        button[kind="primary"]:hover {
            background-color: #162b47 !important;
            border-color: #162b47 !important;
        }
        button[kind="secondary"], div[data-testid="stPopover"] > button {
            border-radius: 8px !important;
            border: 1px solid #cbd5e1 !important;
            font-weight: 600 !important;
        }

        /* 7. Hero Banner e Cards customizados */
        .fa-hero {
            background: linear-gradient(135deg, #0f172a 0%, #1f3a5f 65%, #0f766e 100%);
            color: #ffffff;
            border-radius: 12px;
            padding: 20px 24px;
            margin-bottom: 14px;
            box-shadow: 0 4px 14px rgba(15, 23, 42, 0.12);
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 16px;
            flex-wrap: wrap;
        }
        .fa-hero-kicker {
            font-size: 0.75rem;
            font-weight: 700;
            letter-spacing: 0.08em;
            text-transform: uppercase;
            color: #38bdf8;
            margin-bottom: 4px;
        }
        .fa-hero-title {
            font-size: 1.55rem;
            font-weight: 700;
            margin: 0 0 4px 0;
            line-height: 1.2;
        }
        .fa-hero-sub {
            font-size: 0.88rem;
            color: #cbd5e1;
            margin: 0;
        }
        .fa-badges {
            display: flex;
            gap: 8px;
            flex-wrap: wrap;
            align-items: center;
        }
        .fa-pill {
            background: rgba(255, 255, 255, 0.12);
            border: 1px solid rgba(255, 255, 255, 0.22);
            color: #f8fafc;
            padding: 5px 12px;
            border-radius: 20px;
            font-size: 0.80rem;
            font-weight: 600;
        }
        .fa-formula {
            background: #ffffff;
            border: 1px solid #e2e8f0;
            border-left: 4px solid #0f766e;
            border-radius: 8px;
            padding: 9px 14px;
            font-size: 0.84rem;
            color: #334155;
            margin: 8px 0 12px 0;
        }
        .fa-step-card {
            background: #ffffff;
            border: 1px solid #e2e8f0;
            border-top: 3.5px solid #1f3a5f;
            border-radius: 10px;
            padding: 18px;
            height: 100%;
            box-shadow: 0 2px 6px rgba(15, 23, 42, 0.04);
        }
        .fa-step-num {
            display: inline-block;
            background: #e0f2fe;
            color: #0369a1;
            font-weight: 700;
            font-size: 0.75rem;
            padding: 2px 9px;
            border-radius: 12px;
            margin-bottom: 8px;
        }
        .fa-step-card h4 {
            margin: 0 0 6px 0;
            color: #0f172a;
            font-size: 1.02rem;
        }
        .fa-step-card p {
            margin: 0;
            color: #475569;
            font-size: 0.86rem;
            line-height: 1.45;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_hero_banner(
    client_name: str,
    parsed: dict | None = None,
    audit: dict | None = None,
    source_label: str = "",
) -> None:
    """Renderiza o cabeçalho executivo no topo da aplicação."""
    if parsed and audit:
        hostname = escape(str(parsed.get("hostname", "FortiGate")))
        model = escape(str(parsed.get("model", "N/D")))
        fw = escape(str(parsed.get("firmware", "N/D")))
        grade = escape(str(audit.get("grade", "")))
        src_pill = f'<span class="fa-pill">{escape(source_label)}</span>' if source_label else ""
        st.markdown(
            f"""
            <div class="fa-hero">
              <div>
                <div class="fa-hero-kicker">🛡️ FortiAudit • Documentação & Auditoria FortiGate</div>
                <div class="fa-hero-title">{escape(client_name)} — {hostname}</div>
                <p class="fa-hero-sub">Hardware: <b>{model}</b> • Firmware: <b>{fw}</b> • Processamento 100% Local</p>
              </div>
              <div class="fa-badges">
                {src_pill}
                <span class="fa-pill">Postura: {grade}</span>
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            """
            <div class="fa-hero">
              <div>
                <div class="fa-hero-kicker">🛡️ FortiAudit • Automação de Segurança & Arquitetura</div>
                <div class="fa-hero-title">Auditoria Profunda, Topologia & Entregáveis Executivos</div>
                <p class="fa-hero-sub">Analise backups .conf, dumps CLI ou conecte via REST API (Somente Leitura) sem enviar dados do firewall para a nuvem.</p>
              </div>
              <div class="fa-badges">
                <span class="fa-pill">CIS Benchmark</span>
                <span class="fa-pill">NVD + CISA KEV</span>
                <span class="fa-pill">PDF • DOCX • XLSX • PPTX</span>
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def render_empty_state() -> None:
    """Tela inicial limpa quando nenhuma configuração foi carregada ainda."""
    render_hero_banner("Matriz")
    c1, c2, c3 = st.columns(3)
    with c1:
        st.markdown(
            """
            <div class="fa-step-card">
              <span class="fa-step-num">PASSO 1 • COLETA</span>
              <h4>📁 .conf, 💻 CLI ou 🔌 API (RO)</h4>
              <p>Escolha a origem na barra lateral. Senhas, hashes ENC e psksecret são mascarados automaticamente em memória.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with c2:
        st.markdown(
            """
            <div class="fa-step-card" style="border-top-color:#0f766e;">
              <span class="fa-step-num" style="background:#ccfbf1;color:#0f766e;">PASSO 2 • MOTOR DE AUDITORIA</span>
              <h4>📊 Score CIS, CVEs & Topologia</h4>
              <p>Avaliação ponderada de hardening, detecção de Shadow Rules, VIPs órfãos, vulnerabilidades PSIRT/KEV e mapa interativo.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with c3:
        st.markdown(
            """
            <div class="fa-step-card" style="border-top-color:#0284c7;">
              <span class="fa-step-num" style="background:#e0f2fe;color:#0369a1;">PASSO 3 • ENTREGÁVEIS</span>
              <h4>📑 Relatórios & Slides Editáveis</h4>
              <p>Personalize logo, textos e achados para exportar Panorama Executivo, Relatório Técnico (PDF/Word/Excel) e Slides PowerPoint.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )