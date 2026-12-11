from collections import Counter
from datetime import datetime
from html import escape


def render_panorama_html(parsed: dict, audit: dict, client_name: str, ai_summary: str = "") -> str:
    now = datetime.now().strftime("%d/%m/%Y")
    score = audit["score"]
    fw = audit["deep_insights"]["firmware_check"]
    findings = audit["findings"]

    sev_counts = Counter(f["severidade"] for f in findings)
    crit_high = sev_counts["Crítica"] + sev_counts["Alta"]
    wans = [i for i in parsed["interfaces"] if i["role"] == "wan" and i["status"] != "down"]
    approved = sum(1 for c in audit["criteria"] if c["status"] == "Aprovado")
    evaluated = sum(1 for c in audit["criteria"] if c["status"] != "Não avaliado")

    # Resumo executivo no cabeçalho azul-marinho
    exec_text = (
        ai_summary.splitlines()[0]
        if ai_summary
        else f"O firewall {parsed['hostname']} ({parsed['model']}) gerencia {len(wans)} link(s) WAN, "
             f"{len(parsed['vlans'])} VLAN(s) e {len(parsed['policies'])} política(s). "
             f"Foram identificados {crit_high} ponto(s) de atenção críticos/altos que merecem decisão da gestão."
    )

    # Barras de Severidade (esquerda - espelha "Sistemas internos por importância")
    max_sev = max(sev_counts.values(), default=1)
    sev_defs = [
        ("Crítica", "#991b1b"),
        ("Alta", "#dc2626"),
        ("Média", "#d97706"),
        ("Baixa", "#15803d"),
    ]
    sev_blocks = ""
    for sev_name, color in sev_defs:
        items = [f for f in findings if f["severidade"] == sev_name]
        pct = int((len(items) / max_sev) * 100) if max_sev else 0
        bullets = "".join(
            f"<li><b>{escape(f['titulo'])}</b> — {escape(f['linguagem_simples'])}</li>"
            for f in items[:3]
        )
        if len(items) > 3:
            bullets += f"<li><i>... e mais {len(items) - 3} item(ns) na aba Melhorias.</i></li>"
        sev_blocks += f"""
        <div class="sev-row">
          <div class="sev-label"><b>{sev_name}</b><span>{len(items)} achado(s)</span></div>
          <div class="bar-track"><div class="bar-fill" style="width:{max(pct, 4) if items else 0}%;background:{color};"></div></div>
          {"<ul class='sev-list'>" + bullets + "</ul>" if bullets else ""}
        </div>"""

    # Donut SVG do Score (direita - espelha "Equipamentos com suporte do fabricante")
    donut_color = "#16a34a" if score >= 75 else ("#d97706" if score >= 55 else "#b91c1c")
    radius = 42
    circ = 2 * 3.14159 * radius
    dash = (score / 100.0) * circ

    badge_map = {
        "Aprovado": ("#dcfce7", "#15803d"),
        "Parcial": ("#fef3c7", "#b45309"),
        "Reprovado": ("#fee2e2", "#b91c1c"),
        "Não avaliado": ("#f1f5f9", "#64748b"),
    }
    ctrl_rows = ""
    for c in audit["criteria"][:7]:
        bg, fg = badge_map.get(c["status"], ("#f1f5f9", "#334155"))
        ctrl_rows += f"""
        <div class="ctrl-item">
          <span><b>{escape(c['id'])}</b> {escape(c['criterio'])}</span>
          <span class="pill" style="background:{bg};color:{fg};border-color:{fg};">{escape(c['status'])}</span>
        </div>"""

    # Barras por Pilar (espelha "Redes por marca e negócio")
    pilares = {}
    for c in audit["criteria"]:
        if c["status"] == "Não avaliado":
            continue
        p = pilares.setdefault(c["pilar"], [0.0, 0.0])
        p[0] += c["pontos_obtidos"]
        p[1] += c["peso_max"]
    pilar_bars = ""
    for pname, (obt, mx) in pilares.items():
        pct = round((obt / mx) * 100) if mx else 0
        pilar_bars += f"""
        <div class="h-bar-row">
          <div class="h-bar-lbl">{escape(pname)}</div>
          <div class="bar-track"><div class="bar-fill" style="width:{pct}%;background:#0f766e;"></div></div>
          <div class="h-bar-val">{pct}%</div>
        </div>"""

    # Links WAN / SD-WAN (espelha "Conectividade e internet")
    wan_bars = ""
    for idx, w in enumerate(wans[:5], 1):
        role_txt = "Membro SD-WAN" if w["sdwan_member"] else f"Link WAN #{idx}"
        wan_bars += f"""
        <div class="wan-item">
          <div class="wan-head"><b>{escape(w['name'])} ({escape(w['alias'])})</b><span>{escape(role_txt)}</span></div>
          <div class="bar-track"><div class="bar-fill" style="width:100%;background:#1f3a5f;"></div></div>
          <small>IP: {escape(w['ip'])} • Modo: {escape(w['mode'].upper())} • Gestão: {escape(', '.join(w['allowaccess']) or 'Nenhuma')}</small>
        </div>"""
    if not wan_bars:
        wan_bars = "<p class='muted'>Nenhuma interface WAN identificada no dump.</p>"

    # Cards de VLANs (espelha "Sistemas em nuvem")
    vlan_cards = ""
    for v in parsed["vlans"][:10]:
        vlan_cards += f"""
        <div class="mini-card">
          <div class="mini-kicker">VLAN {v['vlan_id']} • PAI: {escape(v['parent'])}</div>
          <div class="mini-title">{escape(v['alias'])}</div>
          <div class="mini-sub">Faixa: <code>{escape(v['cidr'])}</code></div>
        </div>"""
    if not vlan_cards:
        vlan_cards = "<p class='muted'>Nenhuma VLAN configurada no dump.</p>"

    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="UTF-8">
<style>
  @page {{ size: A4 landscape; margin: 10mm; }}
  * {{ box-sizing: border-box; font-family: 'Segoe UI', system-ui, sans-serif; -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
  body {{ margin: 0; padding: 8px; background: #f8fafc; color: #1e293b; }}

  .hero {{ background: #1f3a5f; color: #fff; border-radius: 10px; padding: 20px 24px; display: flex; justify-content: space-between; align-items: center; gap: 20px; margin-bottom: 14px; break-inside: avoid; page-break-inside: avoid; }}
  .hero h1 {{ margin: 2px 0 6px; font-size: 22px; }}
  .hero .client {{ font-size: 13px; opacity: .85; font-style: italic; }}
  .hero .sub {{ font-size: 11.5px; opacity: .75; margin-bottom: 10px; }}
  .hero p {{ margin: 0; font-size: 13px; line-height: 1.45; max-width: 780px; }}
  .logo-box {{ background: #fff; color: #64748b; border-radius: 8px; width: 170px; height: 68px; display: flex; align-items: center; justify-content: center; font-size: 11px; flex-shrink: 0; text-align: center; padding: 8px; }}

  .kpi-grid {{ display: grid; grid-template-columns: repeat(6, 1fr); gap: 10px; margin-bottom: 14px; break-inside: avoid; page-break-inside: avoid; }}
  .kpi {{ background: #fff; border: 1px solid #e2e8f0; border-top: 3px solid #1f3a5f; border-radius: 8px; padding: 12px 14px; }}
  .kpi.danger {{ border-top-color: #b91c1c; }}
  .kpi.ok {{ border-top-color: #16a34a; }}
  .kpi .val {{ font-size: 24px; font-weight: 700; color: #0f172a; line-height: 1.1; }}
  .kpi.danger .val {{ color: #b91c1c; }}
  .kpi .lbl {{ font-size: 11.5px; font-weight: 600; color: #334155; margin-top: 4px; }}
  .kpi .hint {{ font-size: 10.5px; color: #64748b; margin-top: 2px; }}

  .panel {{ background: #fff; border: 1px solid #e2e8f0; border-radius: 10px; padding: 16px 18px; margin-bottom: 14px; break-inside: avoid; page-break-inside: avoid; }}
  .panel h2 {{ margin: 0 0 4px; font-size: 15px; color: #1f3a5f; }}
  .panel .desc {{ font-size: 11.5px; color: #64748b; margin: 0 0 14px; }}

  .flow-grid {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin-bottom: 10px; }}
  .flow-box {{ border: 1.5px solid #1f3a5f; border-radius: 8px; padding: 12px; background: #f8fafc; }}
  .flow-box .step {{ font-size: 11px; font-weight: 700; color: #1f3a5f; }}
  .flow-box .big {{ font-size: 17px; font-weight: 700; color: #0f766e; margin: 4px 0; }}
  .flow-box small {{ font-size: 11px; color: #475569; display: block; line-height: 1.35; }}
  .dashed-strip {{ border: 1.5px dashed #1f3a5f; border-radius: 8px; padding: 10px 14px; font-size: 11.5px; color: #334155; background: #f8fafc; }}

  .two-col {{ display: grid; grid-template-columns: 1fr 1fr; gap: 14px; margin-bottom: 14px; break-inside: avoid; page-break-inside: avoid; }}
  .sev-row {{ margin-bottom: 12px; }}
  .sev-label {{ display: flex; justify-content: space-between; font-size: 12px; margin-bottom: 4px; }}
  .bar-track {{ width: 100%; height: 10px; background: #e2e8f0; border-radius: 6px; overflow: hidden; }}
  .bar-fill {{ height: 100%; border-radius: 6px; }}
  .sev-list {{ margin: 6px 0 0 16px; padding: 0; font-size: 11.5px; color: #475569; }}
  .sev-list li {{ margin-bottom: 3px; }}

  .donut-wrap {{ display: flex; align-items: center; gap: 18px; margin-bottom: 14px; }}
  .ctrl-item {{ display: flex; justify-content: space-between; align-items: center; padding: 6px 0; border-bottom: 1px solid #f1f5f9; font-size: 12px; gap: 8px; }}
  .pill {{ font-size: 10.5px; font-weight: 700; padding: 2px 9px; border-radius: 12px; border: 1px solid; white-space: nowrap; }}

  .h-bar-row {{ display: grid; grid-template-columns: 150px 1fr 42px; align-items: center; gap: 10px; margin-bottom: 10px; font-size: 12px; }}
  .h-bar-val {{ font-weight: 700; text-align: right; color: #0f172a; }}
  .wan-item {{ margin-bottom: 12px; }}
  .wan-head {{ display: flex; justify-content: space-between; font-size: 12px; margin-bottom: 4px; }}
  .wan-item small {{ font-size: 11px; color: #64748b; display: block; margin-top: 3px; }}

  .mini-grid {{ display: grid; grid-template-columns: repeat(5, 1fr); gap: 10px; }}
  .mini-card {{ border: 1px solid #cbd5e1; border-radius: 8px; padding: 10px; background: #f8fafc; break-inside: avoid; page-break-inside: avoid; }}
  .mini-kicker {{ font-size: 9.5px; font-weight: 700; color: #0f766e; text-transform: uppercase; }}
  .mini-title {{ font-size: 12.5px; font-weight: 700; color: #0f172a; margin: 3px 0; }}
  .mini-sub {{ font-size: 11px; color: #475569; }}
  .muted {{ color: #64748b; font-size: 12px; }}

  @media print {{
    body {{ padding: 0; background: #fff; }}
  }}
</style>
</head>
<body>
  <div class="hero">
    <div>
      <div class="client">{escape(client_name)}</div>
      <h1>Panorama de Segurança do Firewall</h1>
      <div class="sub">Visão executiva sem jargão técnico, gerada automaticamente da CLI FortiGate em {now}.</div>
      <p>{escape(exec_text)}</p>
    </div>
    <div class="logo-box">Espaço para o logo da empresa</div>
  </div>

  <div class="kpi-grid">
    <div class="kpi {'ok' if score >= 75 else 'danger'}">
      <div class="val">{score:.0f}%</div>
      <div class="lbl">Score CIS ({escape(audit['grade'])})</div>
      <div class="hint">Cobertura: {audit['cobertura_pct']}%</div>
    </div>
    <div class="kpi">
      <div class="val">{len(parsed['vlans'])}</div>
      <div class="lbl">Redes (VLANs)</div>
      <div class="hint">Segmentos configurados</div>
    </div>
    <div class="kpi">
      <div class="val">{len(parsed['policies'])}</div>
      <div class="lbl">Políticas de Firewall</div>
      <div class="hint">{len(parsed['vips'])} serviço(s) VIP</div>
    </div>
    <div class="kpi">
      <div class="val">{len(wans)}</div>
      <div class="lbl">Links de Internet</div>
      <div class="hint">{'SD-WAN ativo' if parsed['sdwan']['enabled'] else 'Roteamento estático'}</div>
    </div>
    <div class="kpi {'danger' if fw['active_critical_cves'] or fw['is_eos'] else 'ok'}">
      <div class="val">{len(fw['active_critical_cves'])}</div>
      <div class="lbl">CVEs Críticos Ativos</div>
      <div class="hint">{escape(fw['branch_status'][:22])}</div>
    </div>
    <div class="kpi {'danger' if crit_high > 0 else 'ok'}">
      <div class="val">{crit_high}</div>
      <div class="lbl">Pontos Críticos/Altos</div>
      <div class="hint">De {len(findings)} achados totais</div>
    </div>
  </div>

  <div class="panel">
    <h2>Como o ambiente funciona</h2>
    <p class="desc">Caminho do tráfego da internet até as redes internas, conforme configuração extraída do FortiGate.</p>
    <div class="flow-grid">
      <div class="flow-box">
        <div class="step">1. Internet</div>
        <div class="big">{len(wans)} link(s)</div>
        <small>{'Gerenciados via SD-WAN com ' + str(len(parsed['sdwan']['health_checks'])) + ' health-check(s).' if parsed['sdwan']['enabled'] else 'Interfaces WAN conectadas à borda.'}</small>
      </div>
      <div class="flow-box">
        <div class="step">2. Proteção da rede</div>
        <div class="big">{escape(parsed['model'])}</div>
        <small>Firmware {escape(parsed['firmware'])} filtrando {len(parsed['policies'])} política(s).</small>
      </div>
      <div class="flow-box">
        <div class="step">3. Segmentação</div>
        <div class="big">{len(parsed['vlans'])} VLAN(s)</div>
        <small>Separação lógica de redes internas e controle inter-VLAN.</small>
      </div>
      <div class="flow-box">
        <div class="step">4. Serviços & VPNs</div>
        <div class="big">{len(parsed['vips'])} VIPs / {len(parsed['vpns_p1'])} VPNs</div>
        <small>Publicações externas e túneis IPsec/SSL-VPN configurados.</small>
      </div>
    </div>
    <div class="dashed-strip">
      <b>Memória de Cálculo do Score:</b> {escape(audit['formula_texto'])} &nbsp;•&nbsp;
      <b>Shadow Rules:</b> {len(audit['deep_insights']['shadow_rules'])} &nbsp;•&nbsp;
      <b>VIPs Órfãos:</b> {len(audit['deep_insights']['orphan_vips'])}
    </div>
  </div>

  <div class="two-col">
    <div class="panel" style="margin-bottom:0;">
      <h2>Pontos de atenção por severidade</h2>
      <p class="desc">Agrupamento dos desvios pelo impacto potencial na operação e segurança da empresa.</p>
      {sev_blocks}
    </div>
    <div class="panel" style="margin-bottom:0;">
      <h2>Aderência aos controles CIS FortiGate</h2>
      <p class="desc">Quanto mais próximo de 100%, menor a exposição a ataques e falhas operacionais.</p>
      <div class="donut-wrap">
        <svg width="110" height="110" viewBox="0 0 110 110">
          <circle cx="55" cy="55" r="{radius}" fill="none" stroke="#e2e8f0" stroke-width="14"/>
          <circle cx="55" cy="55" r="{radius}" fill="none" stroke="{donut_color}" stroke-width="14"
                  stroke-dasharray="{dash:.1f} {circ:.1f}" transform="rotate(-90 55 55)"/>
          <text x="55" y="60" text-anchor="middle" font-size="18" font-weight="700" fill="{donut_color}">{score:.0f}%</text>
        </svg>
        <div>
          <div style="font-size:20px;font-weight:700;color:{donut_color};">{approved} de {evaluated}</div>
          <div style="font-size:12px;color:#475569;">controles totalmente aprovados</div>
          <div style="font-size:11px;color:#64748b;margin-top:4px;">Classificação: <b>{escape(audit['grade'])}</b></div>
        </div>
      </div>
      {ctrl_rows}
    </div>
  </div>

  <div class="two-col">
    <div class="panel" style="margin-bottom:0;">
      <h2>Aderência por pilar de segurança</h2>
      <p class="desc">Percentual atingido em cada domínio técnico avaliado na auditoria.</p>
      {pilar_bars or "<p class='muted'>Sem pilares avaliados.</p>"}
    </div>
    <div class="panel" style="margin-bottom:0;">
      <h2>Conectividade e links de internet</h2>
      <p class="desc">Interfaces WAN e membros SD-WAN identificados na configuração.</p>
      {wan_bars}
    </div>
  </div>

  <div class="panel">
    <h2>Segmentação de redes internas (VLANs)</h2>
    <p class="desc">Redes lógicas configuradas no FortiGate (até 10 exibidas no resumo; lista completa na aba Inventário).</p>
    <div class="mini-grid">{vlan_cards}</div>
  </div>
</body>
</html>"""