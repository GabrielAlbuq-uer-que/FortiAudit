// Barra persistente de KPIs + Memória de Cálculo do Score CIS

import { esc } from "../core/dom.js";

export function renderKpiBar(state) {
  const root = document.getElementById("kpiBarRoot");
  if (!root) return;

  const hideOnViews = new Set(["clients", "cve_sync"]);
  if (!state.auditData || hideOnViews.has(state.activeView)) {
    root.innerHTML = "";
    return;
  }

  const { parsed, audit, overrides_count } = state.auditData;
  const fw = audit.deep_insights.firmware_check;
  const score = Number(audit.score || 0);
  const scoreCls = score >= 75 ? "ok" : score >= 55 ? "warn" : "danger";
  const cvesCnt = (fw.active_critical_cves || []).length;
  const shCnt = (audit.deep_insights.shadow_rules || []).length;
  const vCnt = (audit.deep_insights.orphan_vips || []).length;

  root.innerHTML = `
    <div class="kpi-grid">
      <div class="kpi-card ${scoreCls}">
        <div class="kpi-lbl">Score CIS</div>
        <div class="kpi-val">${score.toFixed(1)}/100</div>
        <div class="kpi-hint">${esc(audit.grade)}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-lbl">Cobertura CIS</div>
        <div class="kpi-val">${audit.cobertura_pct}%</div>
        <div class="kpi-hint">${audit.peso_aplicavel}/100 pts avaliados</div>
      </div>
      <div class="kpi-card ${fw.is_eos ? "danger" : "ok"}">
        <div class="kpi-lbl">Firmware / Branch</div>
        <div class="kpi-val">${esc(parsed.firmware_semver)}</div>
        <div class="kpi-hint">${esc(fw.branch_status)}</div>
      </div>
      <div class="kpi-card ${cvesCnt > 0 ? "danger" : "ok"}">
        <div class="kpi-lbl">CVEs Críticos Ativos</div>
        <div class="kpi-val">${cvesCnt}</div>
        <div class="kpi-hint">Total mapeado: ${(fw.matched_cves || []).length}</div>
      </div>
      <div class="kpi-card ${shCnt + vCnt > 0 ? "warn" : "ok"}">
        <div class="kpi-lbl">Shadow / VIPs Órfãos</div>
        <div class="kpi-val">${shCnt} / ${vCnt}</div>
        <div class="kpi-hint">Higiene da base</div>
      </div>
    </div>
    <div class="formula-strip">
      <span><b>Memória de cálculo do Score:</b> <code>${esc(audit.formula_texto)}</code></span>
      ${overrides_count > 0 ? `<span class="badge badge-purple">✏️ ${overrides_count} ajuste(s) salvo(s) no SQLite</span>` : `<span class="badge badge-neutral">Snapshot original</span>`}
    </div>
  `;
}
