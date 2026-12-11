// View: Firmware (EoS) & Triagem Pontual de CVEs PSIRT

import { apiDelete, apiPatch } from "../core/api.js";
import { debounce, esc } from "../core/dom.js";
import { store } from "../core/store.js";
import { renderActiveView } from "../core/router.js";
import { toast } from "../components/toast.js";

const TRIAGE_OPTIONS = ["Aberto", "Mitigado", "Risco Aceito", "Falso Positivo"];

export const firmwareView = {
  render(root, state) {
    const { audit_id, audit, parsed } = state.auditData;
    const fw = audit.deep_insights.firmware_check;
    const isRisk = Boolean(fw.is_eos || (fw.active_critical_cves || []).length > 0);
    const cves = fw.matched_cves || [];

    const rowsHtml = cves.map((c) => `
      <tr>
        <td>
          <b><code>${esc(c.cve)}</code></b>
          ${c.overridden ? `<br/><span class="badge badge-purple" style="margin-top:3px;">Triado</span>` : ""}
        </td>
        <td><b>${esc(c.cvss)}</b></td>
        <td><span class="badge ${String(c.effective_severity).startsWith("Crítica") || String(c.effective_severity).startsWith("Alta") ? "badge-danger" : "badge-neutral"}">${esc(c.effective_severity)}</span></td>
        <td><code>${esc(c.module)}</code><br/><small>${c.module_exposed ? "Exposto" : "Inativo"}</small></td>
        <td><code>${esc(c.fixed_in)}</code></td>
        <td style="min-width:210px;">
          <b>${esc(c.title)}</b>
          <div style="font-size:11.5px;color:var(--text-muted);margin-top:2px;">${esc(c.recommendation)}</div>
        </td>
        <td style="min-width:155px;">
          <select class="select select-sm" data-cve-triage="${esc(c.cve)}">
            ${TRIAGE_OPTIONS.map((opt) => `<option value="${opt}" ${(c.triage_status || "Aberto") === opt ? "selected" : ""}>${opt}</option>`).join("")}
          </select>
        </td>
        <td style="min-width:220px;">
          <input class="input input-sm" style="margin-bottom:4px;" data-cve-just="${esc(c.cve)}" value="${esc(c.justification || "")}" placeholder="Justificativa técnica..." />
          <input class="input input-sm" data-cve-plan="${esc(c.cve)}" value="${esc(c.upgrade_plan || "")}" placeholder="Plano / janela de upgrade..." />
        </td>
        <td>
          ${c.overridden ? `<button class="btn btn-ghost btn-xs" data-restore-cve="${esc(c.cve)}" type="button" title="Restaurar triagem">↩️</button>` : "—"}
        </td>
      </tr>
    `).join("");

    root.innerHTML = `
      <div class="panel-toolbar">
        <div>
          <h2 class="panel-title">Ciclo de Vida do Firmware (EoS) & Triagem de CVEs</h2>
          <p class="panel-sub">Classifique cada CVE (Aberto, Mitigado, Risco Aceito ou Falso Positivo) com justificativa e plano de atualização.</p>
        </div>
      </div>

      <div class="card fw-banner ${isRisk ? "danger" : ""}">
        <h3 style="margin:0 0 6px;font-size:17px;">FortiOS ${esc(fw.semver || parsed.firmware)} — ${esc(fw.branch_status)}</h3>
        <div class="panel-sub">
          Branch: <b>${esc(fw.branch || "N/D")}</b> •
          EoS: <b>${esc(fw.eos_date || "N/D")}</b> •
          CVEs críticos ativos (após triagem): <b>${(fw.active_critical_cves || []).length}</b> •
          Total mapeado: <b>${cves.length}</b> •
          Base PSIRT atualizada em: <b>${esc(fw.advisories_updated_at || "N/A")}</b>
        </div>
      </div>

      <div class="card">
        ${cves.length ? `
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>CVE</th><th>CVSS</th><th>Severidade</th><th>Módulo</th><th>Correção</th>
                  <th>Descrição & Recomendação</th><th>Triagem</th><th>Justificativa / Plano de Upgrade</th><th>Ação</th>
                </tr>
              </thead>
              <tbody>${rowsHtml}</tbody>
            </table>
          </div>` : `
          <p style="color:var(--green);font-weight:600;margin:4px 0;">
            ✅ Nenhum CVE conhecido na base local para esta versão do FortiOS.
          </p>`}
      </div>
    `;

    const saveCve = async (cveId, immediateRefresh = false) => {
      const triage = root.querySelector(`[data-cve-triage="${cveId}"]`)?.value || "Aberto";
      const justification = root.querySelector(`[data-cve-just="${cveId}"]`)?.value || "";
      const upgrade_plan = root.querySelector(`[data-cve-plan="${cveId}"]`)?.value || "";
      try {
        const updated = await apiPatch(`/api/audits/${audit_id}/firmware/cves/${cveId}`, {
          triage_status: triage,
          justification,
          upgrade_plan,
        });
        store.setAuditData(updated);
        toast(`Triagem de ${cveId} salva (${triage}).`, "ok", 2000);
        if (immediateRefresh) renderActiveView();
      } catch (err) {
        toast(err.message, "err");
      }
    };

    const debouncedSave = debounce((cveId) => saveCve(cveId, false), 550);

    root.querySelectorAll("[data-cve-triage]").forEach((sel) => {
      sel.addEventListener("change", () => saveCve(sel.dataset.cveTriage, true));
    });
    root.querySelectorAll("[data-cve-just]").forEach((inp) => {
      inp.addEventListener("input", () => debouncedSave(inp.dataset.cveJust));
    });
    root.querySelectorAll("[data-cve-plan]").forEach((inp) => {
      inp.addEventListener("input", () => debouncedSave(inp.dataset.cvePlan));
    });
    root.querySelectorAll("[data-restore-cve]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const cveId = btn.dataset.restoreCve;
        try {
          const updated = await apiDelete(`/api/audits/${audit_id}/overrides/cve/${cveId}`);
          store.setAuditData(updated);
          toast(`Triagem de ${cveId} restaurada.`, "info");
          renderActiveView();
        } catch (err) {
          toast(err.message, "err");
        }
      });
    });
  },
};
