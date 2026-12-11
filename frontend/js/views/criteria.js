// View: Critérios CIS com Chart.js (Donut + Barras por Pilar) + Override pontual com recálculo ao vivo

import { apiDelete, apiPatch } from "../core/api.js";
import { esc, statusBadge } from "../core/dom.js";
import { store } from "../core/store.js";
import { renderActiveView } from "../core/router.js";
import { openModal } from "../components/modal.js";
import { toast } from "../components/toast.js";

let donutChart = null;
let pillarsChart = null;

function destroyCharts() {
  if (donutChart) {
    donutChart.destroy();
    donutChart = null;
  }
  if (pillarsChart) {
    pillarsChart.destroy();
    pillarsChart = null;
  }
}

function drawCharts(audit) {
  destroyCharts();
  if (typeof window.Chart === "undefined") return;
  const isDark = (document.documentElement.getAttribute("data-theme") || "dark") === "dark";
  const textColor = isDark ? "#cbd5e1" : "#334155";
  const gridColor = isDark ? "rgba(148,163,184,0.15)" : "rgba(15,23,42,0.08)";

  const donutCanvas = document.getElementById("scoreDonutChart");
  if (donutCanvas) {
    const score = Number(audit.score || 0);
    const scoreCol = score >= 75 ? "#22c55e" : score >= 55 ? "#f59e0b" : "#ef4444";
    donutChart = new window.Chart(donutCanvas, {
      type: "doughnut",
      data: {
        labels: ["Score Obtido", "Gap"],
        datasets: [{
          data: [score, Math.max(0, 100 - score)],
          backgroundColor: [scoreCol, isDark ? "#1e293b" : "#e2e8f0"],
          borderWidth: 0,
        }],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: "72%",
        plugins: { legend: { position: "bottom", labels: { color: textColor } } },
      },
    });
  }

  const pillarsCanvas = document.getElementById("pillarsBarChart");
  if (pillarsCanvas) {
    const map = {};
    (audit.criteria || []).forEach((c) => {
      if (c.status === "Não avaliado") return;
      if (!map[c.pilar]) map[c.pilar] = [0, 0];
      map[c.pilar][0] += Number(c.pontos_obtidos || 0);
      map[c.pilar][1] += Number(c.peso_max || 0);
    });
    const labels = Object.keys(map);
    const pcts = labels.map((k) => (map[k][1] ? Math.round((map[k][0] / map[k][1]) * 100) : 0));
    const cols = pcts.map((v) => (v >= 75 ? "#22c55e" : v >= 50 ? "#f59e0b" : "#ef4444"));

    pillarsChart = new window.Chart(pillarsCanvas, {
      type: "bar",
      data: {
        labels,
        datasets: [{ label: "Aderência (%)", data: pcts, backgroundColor: cols, borderRadius: 6 }],
      },
      options: {
        indexAxis: "y",
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          x: { min: 0, max: 100, ticks: { color: textColor }, grid: { color: gridColor } },
          y: { ticks: { color: textColor }, grid: { display: false } },
        },
        plugins: { legend: { display: false } },
      },
    });
  }
}

function openCriterionEditModal(auditId, criterion) {
  const statuses = ["Aprovado", "Parcial", "Reprovado", "Não avaliado"];
  openModal({
    title: `Ajustar Critério ${criterion.id} — ${criterion.criterio}`,
    bodyHtml: `
      <p class="panel-sub" style="margin-bottom:12px;">
        <b>Referência:</b> ${esc(criterion.referencia)} • <b>Peso máximo:</b> ${criterion.peso_max} pts<br/>
        <b>Original do Firewall:</b> ${esc(criterion.original_status)} (${criterion.original_pontos}/${criterion.peso_max})
      </p>
      <div class="grid-2">
        <div class="field-group">
          <label class="field-label">Novo Status *</label>
          <select id="critStatusSel" class="select">
            ${statuses.map((s) => `<option value="${s}" ${criterion.status === s ? "selected" : ""}>${s}</option>`).join("")}
          </select>
        </div>
        <div class="field-group">
          <label class="field-label">Pontos Obtidos (0 a ${criterion.peso_max})</label>
          <input id="critPtsInput" class="input" type="number" step="0.5" min="0" max="${criterion.peso_max}" value="${criterion.pontos_obtidos}" />
        </div>
      </div>
      <div class="field-group">
        <label class="field-label">Justificativa Técnica (exibida no PDF/DOCX/Excel) *</label>
        <textarea id="critJustInput" class="textarea" rows="3" placeholder="Ex.: Controle compensatório via Jump Host + MFA externo validado na reunião...">${esc(criterion.justificativa || "")}</textarea>
      </div>
    `,
    footerHtml: `
      ${criterion.overridden ? `<button id="critRestoreBtn" class="btn btn-ghost" type="button" style="margin-right:auto;">↩️ Restaurar Original</button>` : ""}
      <button id="critCancelBtn" class="btn btn-ghost" type="button">Cancelar</button>
      <button id="critSaveBtn" class="btn btn-primary" type="button">💾 Salvar & Recalcular Score</button>
    `,
    onMount({ close }) {
      const sel = document.getElementById("critStatusSel");
      const ptsInput = document.getElementById("critPtsInput");
      sel?.addEventListener("change", () => {
        const st = sel.value;
        if (st === "Aprovado") ptsInput.value = criterion.peso_max;
        else if (st === "Parcial") ptsInput.value = (Number(criterion.peso_max) * 0.5).toFixed(1);
        else ptsInput.value = 0;
      });

      document.getElementById("critCancelBtn")?.addEventListener("click", close);

      document.getElementById("critRestoreBtn")?.addEventListener("click", async () => {
        try {
          const updated = await apiDelete(`/api/audits/${auditId}/overrides/criterion/${criterion.id}`);
          store.setAuditData(updated);
          toast(`Critério ${criterion.id} restaurado e Score recalculado!`, "info");
          close();
          renderActiveView();
        } catch (err) {
          toast(err.message, "err");
        }
      });

      document.getElementById("critSaveBtn")?.addEventListener("click", async () => {
        const status = sel.value;
        const justificativa = document.getElementById("critJustInput").value.trim();
        const pontos = Number(ptsInput.value);
        if (!justificativa) return toast("Informe uma justificativa técnica para o override.", "warn");
        try {
          const updated = await apiPatch(`/api/audits/${auditId}/criteria/${criterion.id}`, {
            status,
            justificativa,
            pontos_obtidos: Number.isNaN(pontos) ? undefined : pontos,
          });
          store.setAuditData(updated);
          toast(`Critério ${criterion.id} atualizado! Novo Score: ${updated.audit.score}/100.`, "ok");
          close();
          renderActiveView();
        } catch (err) {
          toast(err.message, "err");
        }
      });
    },
  });
}

export const criteriaView = {
  render(root, state) {
    const { audit_id, audit } = state.auditData;
    const rows = (audit.criteria || []).map((c) => `
      <tr>
        <td><b>${esc(c.id)}</b></td>
        <td>${esc(c.pilar)}</td>
        <td>
          <b>${esc(c.criterio)}</b>
          ${c.overridden ? ` <span class="badge badge-purple">Ajustado</span>` : ""}
          ${c.justificativa ? `<div style="font-size:11.5px;color:var(--primary);margin-top:3px;">💬 ${esc(c.justificativa)}</div>` : ""}
        </td>
        <td><code>${esc(c.referencia)}</code></td>
        <td>${statusBadge(c.status)}</td>
        <td><b>${Number(c.pontos_obtidos).toFixed(1)}</b> / ${c.peso_max}</td>
        <td style="max-width:340px;">${esc(c.evidencia)}</td>
        <td>
          <div class="btn-group" style="gap:4px;">
            <button class="btn btn-secondary btn-xs" data-edit-crit="${esc(c.id)}" type="button">✏️ Editar</button>
            ${c.overridden ? `<button class="btn btn-ghost btn-xs" data-restore-crit="${esc(c.id)}" type="button" title="Restaurar original">↩️</button>` : ""}
          </div>
        </td>
      </tr>
    `).join("");

    root.innerHTML = `
      <div class="panel-toolbar">
        <div>
          <h2 class="panel-title">Critérios de Validação CIS FortiGate</h2>
          <p class="panel-sub">Ajuste o status de qualquer critério mediante justificativa técnica — o Score CIS, a nota e os gráficos recalculam ao vivo.</p>
        </div>
      </div>

      <div class="charts-grid">
        <div class="card">
          <h3 style="margin:0 0 10px;font-size:14px;">Score CIS (${Number(audit.score).toFixed(1)}/100 • ${esc(audit.grade)})</h3>
          <div class="chart-box"><canvas id="scoreDonutChart"></canvas></div>
        </div>
        <div class="card">
          <h3 style="margin:0 0 10px;font-size:14px;">Aderência por Pilar de Segurança (%)</h3>
          <div class="chart-box"><canvas id="pillarsBarChart"></canvas></div>
        </div>
      </div>

      <div class="card">
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>ID</th><th>Pilar</th><th>Critério</th><th>Ref.</th><th>Status</th><th>Pontos</th><th>Evidência Técnica</th><th>Ações</th></tr></thead>
            <tbody>${rows}</tbody>
          </table>
        </div>
      </div>
    `;

    drawCharts(audit);

    root.querySelectorAll("[data-edit-crit]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const c = (audit.criteria || []).find((x) => x.id === btn.dataset.editCrit);
        if (c) openCriterionEditModal(audit_id, c);
      });
    });

    root.querySelectorAll("[data-restore-crit]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const cid = btn.dataset.restoreCrit;
        try {
          const updated = await apiDelete(`/api/audits/${audit_id}/overrides/criterion/${cid}`);
          store.setAuditData(updated);
          toast(`Critério ${cid} restaurado! Score: ${updated.audit.score}/100.`, "info");
          renderActiveView();
        } catch (err) {
          toast(err.message, "err");
        }
      });
    });

    return () => destroyCharts();
  },
};
