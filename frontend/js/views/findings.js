// View: Melhorias / Findings com edição pontual, criação manual, horizonte 30/60/90d, reordenação e CLI copy

import { apiDelete, apiPatch, apiPost } from "../core/api.js";
import { copyToClipboard, esc, severityBadge } from "../core/dom.js";
import { store } from "../core/store.js";
import { renderActiveView } from "../core/router.js";
import { openDrawer } from "../components/drawer.js";
import { openModal } from "../components/modal.js";
import { toast } from "../components/toast.js";

const uiState = {
  sev: "ALL",
  showHidden: false,
};

function findingFormFields(f = {}) {
  const sevs = ["Crítica", "Alta", "Média", "Baixa"];
  const horizons = ["30d", "60d", "90d"];
  return `
    <div class="grid-2">
      <div class="field-group">
        <label class="field-label">Severidade</label>
        <select id="ffSev" class="select">
          ${sevs.map((s) => `<option value="${s}" ${(f.severidade || "Média") === s ? "selected" : ""}>${s}</option>`).join("")}
        </select>
      </div>
      <div class="field-group">
        <label class="field-label">Horizonte (Roadmap)</label>
        <select id="ffHorizon" class="select">
          ${horizons.map((h) => `<option value="${h}" ${(f.horizon || "30d") === h ? "selected" : ""}>${h}</option>`).join("")}
        </select>
      </div>
    </div>
    <div class="field-group">
      <label class="field-label">Título do Achado *</label>
      <input id="ffTitulo" class="input" type="text" value="${esc(f.titulo || "")}" placeholder="Ex.: Ausência de redundância HA entre firewalls" />
    </div>
    <div class="grid-2">
      <div class="field-group">
        <label class="field-label">Categoria</label>
        <input id="ffCategoria" class="input" type="text" value="${esc(f.categoria || "Parecer Especialista")}" />
      </div>
      <div class="field-group">
        <label class="field-label">Referência</label>
        <input id="ffRef" class="input" type="text" value="${esc(f.referencia || "Análise Manual")}" />
      </div>
    </div>
    <div class="field-group">
      <label class="field-label">Impacto para o Negócio (Linguagem Simples)</label>
      <textarea id="ffImpacto" class="textarea" rows="2">${esc(f.linguagem_simples || "")}</textarea>
    </div>
    <div class="field-group">
      <label class="field-label">Evidência Técnica</label>
      <textarea id="ffEvidencia" class="textarea" rows="2">${esc(f.detalhe_tecnico || "")}</textarea>
    </div>
    <div class="field-group">
      <label class="field-label">Recomendação</label>
      <textarea id="ffRec" class="textarea" rows="3">${esc(f.recomendacao || "")}</textarea>
    </div>
    <div class="field-group">
      <label class="field-label">Comandos FortiOS CLI (Opcional)</label>
      <textarea id="ffCli" class="textarea mono" rows="4" placeholder="config ...">${esc(f.correcao_cli || "")}</textarea>
    </div>
  `;
}

function collectFindingForm() {
  return {
    severidade: document.getElementById("ffSev").value,
    horizon: document.getElementById("ffHorizon").value,
    titulo: document.getElementById("ffTitulo").value.trim(),
    categoria: document.getElementById("ffCategoria").value.trim() || "Geral",
    referencia: document.getElementById("ffRef").value.trim() || "FortiAudit",
    linguagem_simples: document.getElementById("ffImpacto").value.trim(),
    detalhe_tecnico: document.getElementById("ffEvidencia").value.trim(),
    recomendacao: document.getElementById("ffRec").value.trim(),
    correcao_cli: document.getElementById("ffCli").value,
  };
}

function openNewManualFindingModal(auditId) {
  openModal({
    title: "+ Novo Achado Manual",
    bodyHtml: findingFormFields({ severidade: "Alta", horizon: "30d" }),
    footerHtml: `
      <button id="mfCancel" class="btn btn-ghost" type="button">Cancelar</button>
      <button id="mfSave" class="btn btn-primary" type="button">Criar Achado</button>
    `,
    onMount({ close }) {
      document.getElementById("mfCancel")?.addEventListener("click", close);
      document.getElementById("mfSave")?.addEventListener("click", async () => {
        const body = collectFindingForm();
        if (!body.titulo) return toast("Informe o título do achado.", "warn");
        try {
          const updated = await apiPost(`/api/audits/${auditId}/findings/manual`, body);
          store.setAuditData(updated);
          toast("Achado manual adicionado!", "ok");
          close();
          renderActiveView();
        } catch (err) {
          toast(err.message, "err");
        }
      });
    },
  });
}

function openEditFindingDrawer(auditId, finding) {
  openDrawer({
    title: `Editar Achado (${finding.origin === "manual" ? "Manual" : "Automático"})`,
    bodyHtml: findingFormFields(finding),
    footerHtml: `
      ${finding.origin === "auto" && finding.overridden ? `<button id="efRestore" class="btn btn-ghost" style="margin-right:auto;" type="button">↩️ Restaurar Original</button>` : ""}
      <button id="efCancel" class="btn btn-ghost" type="button">Cancelar</button>
      <button id="efSave" class="btn btn-primary" type="button">💾 Salvar Alterações</button>
    `,
    onMount({ close }) {
      document.getElementById("efCancel")?.addEventListener("click", close);
      document.getElementById("efRestore")?.addEventListener("click", async () => {
        try {
          const updated = await apiDelete(`/api/audits/${auditId}/overrides/finding/${finding.key}`);
          store.setAuditData(updated);
          toast("Achado restaurado ao texto original.", "info");
          close();
          renderActiveView();
        } catch (err) {
          toast(err.message, "err");
        }
      });
      document.getElementById("efSave")?.addEventListener("click", async () => {
        const body = collectFindingForm();
        if (!body.titulo) return toast("O título não pode ficar vazio.", "warn");
        try {
          const updated = await apiPatch(`/api/audits/${auditId}/findings/${finding.key}`, body);
          store.setAuditData(updated);
          toast("Achado atualizado!", "ok");
          close();
          renderActiveView();
        } catch (err) {
          toast(err.message, "err");
        }
      });
    },
  });
}

export const findingsView = {
  render(root, state) {
    const { audit_id, all_findings = [] } = state.auditData;
    const hiddenCount = all_findings.filter((f) => f.hidden).length;

    const visibleList = all_findings.filter((f) => {
      if (!uiState.showHidden && f.hidden) return false;
      if (uiState.sev !== "ALL" && f.severidade !== uiState.sev) return false;
      return true;
    });

    const sevClasses = { "Crítica": "sev-crit", Alta: "sev-alta", "Média": "sev-media", Baixa: "sev-baixa" };
    const sevs = ["ALL", "Crítica", "Alta", "Média", "Baixa"];

    const cardsHtml = visibleList.length
      ? visibleList.map((f, idx) => {
          const cliBlock = f.correcao_cli
            ? `<div class="cli-box">
                 <div class="cli-box-head">
                   <span>Correção sugerida (FortiOS CLI)</span>
                   <button class="btn btn-secondary btn-xs" data-copy-cli="${encodeURIComponent(f.correcao_cli)}" type="button">📋 Copiar CLI</button>
                 </div>
                 <pre>${esc(f.correcao_cli)}</pre>
               </div>`
            : "";

          return `
            <div class="finding-card ${sevClasses[f.severidade] || ""} ${f.hidden ? "is-hidden" : ""}">
              <div class="finding-head">
                <div class="finding-title">
                  ${severityBadge(f.severidade)}
                  <span>${esc(f.titulo)}</span>
                  ${f.origin === "manual" ? `<span class="badge badge-purple">Manual</span>` : ""}
                  ${f.overridden && f.origin === "auto" ? `<span class="badge badge-info">Editado</span>` : ""}
                  ${f.hidden ? `<span class="badge badge-neutral">Oculto (Falso Positivo)</span>` : ""}
                </div>
                <div class="btn-group" style="gap:5px;">
                  <select class="select select-sm" style="width:76px;padding:3px 6px;" data-horizon-key="${esc(f.key)}" title="Prazo no Roadmap">
                    <option value="30d" ${f.horizon === "30d" ? "selected" : ""}>30d</option>
                    <option value="60d" ${f.horizon === "60d" ? "selected" : ""}>60d</option>
                    <option value="90d" ${f.horizon === "90d" ? "selected" : ""}>90d</option>
                  </select>
                  <button class="btn btn-ghost btn-xs" data-move-up="${esc(f.key)}" ${idx === 0 ? "disabled" : ""} type="button" title="Mover acima">↑</button>
                  <button class="btn btn-ghost btn-xs" data-move-down="${esc(f.key)}" ${idx === visibleList.length - 1 ? "disabled" : ""} type="button" title="Mover abaixo">↓</button>
                  <button class="btn btn-secondary btn-xs" data-edit-finding="${esc(f.key)}" type="button">✏️ Editar</button>
                  <button class="btn btn-ghost btn-xs" data-toggle-hide="${esc(f.key)}" data-is-hidden="${f.hidden ? "1" : "0"}" type="button">
                    ${f.hidden ? "👁️ Reativar" : "🙈 Ocultar"}
                  </button>
                  ${f.origin === "manual" ? `<button class="btn btn-danger btn-xs" data-del-manual="${esc(f.key)}" type="button" title="Excluir achado manual">🗑️</button>` : ""}
                </div>
              </div>
              <div class="finding-body">
                <div style="font-size:11.5px;color:var(--text-soft);margin-bottom:6px;">${esc(f.categoria)} • ${esc(f.referencia)}</div>
                <p><b>Impacto para o negócio:</b> ${esc(f.linguagem_simples)}</p>
                <p><b>Evidência técnica:</b> ${esc(f.detalhe_tecnico)}</p>
                <p><b>Recomendação:</b> ${esc(f.recomendacao)}</p>
                ${cliBlock}
              </div>
            </div>`;
        }).join("")
      : `<div class="card">Nenhum achado encontrado para os filtros selecionados.</div>`;

    root.innerHTML = `
      <div class="panel-toolbar">
        <div>
          <h2 class="panel-title">Melhorias & Plano de Ação</h2>
          <p class="panel-sub">Edite textos, ajuste o prazo (30/60/90d), reordene prioridades, oculte falsos positivos ou crie achados manuais.</p>
        </div>
        <div class="btn-group">
          <label class="check-row" style="margin-right:8px;">
            <input id="chkShowHidden" type="checkbox" ${uiState.showHidden ? "checked" : ""} />
            <span>Mostrar ocultos (${hiddenCount})</span>
          </label>
          <button id="btnAddManualFinding" class="btn btn-primary btn-sm" type="button">+ Novo Achado Manual</button>
        </div>
      </div>

      <div class="pill-bar">
        ${sevs.map((s) => `<button class="pill-btn ${uiState.sev === s ? "active" : ""}" data-sev="${s}" type="button">${s === "ALL" ? "Todas" : s}</button>`).join("")}
      </div>

      <div id="findingsList">${cardsHtml}</div>
    `;

    root.querySelector("#btnAddManualFinding")?.addEventListener("click", () => openNewManualFindingModal(audit_id));
    root.querySelector("#chkShowHidden")?.addEventListener("change", (e) => {
      uiState.showHidden = e.target.checked;
      renderActiveView();
    });
    root.querySelectorAll("[data-sev]").forEach((btn) => {
      btn.addEventListener("click", () => {
        uiState.sev = btn.dataset.sev;
        renderActiveView();
      });
    });

    root.querySelectorAll("[data-horizon-key]").forEach((sel) => {
      sel.addEventListener("change", async () => {
        try {
          const updated = await apiPatch(`/api/audits/${audit_id}/findings/${sel.dataset.horizonKey}`, {
            horizon: sel.value,
          });
          store.setAuditData(updated);
          toast(`Prazo atualizado para ${sel.value}.`, "ok", 1800);
        } catch (err) {
          toast(err.message, "err");
        }
      });
    });

    root.querySelectorAll("[data-edit-finding]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const f = all_findings.find((x) => x.key === btn.dataset.editFinding);
        if (f) openEditFindingDrawer(audit_id, f);
      });
    });

    root.querySelectorAll("[data-toggle-hide]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const key = btn.dataset.toggleHide;
        const currentlyHidden = btn.dataset.isHidden === "1";
        try {
          const updated = await apiPatch(`/api/audits/${audit_id}/findings/${key}`, {
            hidden: !currentlyHidden,
          });
          store.setAuditData(updated);
          toast(currentlyHidden ? "Achado reativado nos relatórios." : "Achado ocultado como falso positivo.", "info");
          renderActiveView();
        } catch (err) {
          toast(err.message, "err");
        }
      });
    });

    root.querySelectorAll("[data-del-manual]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const key = btn.dataset.delManual;
        if (!confirm("Excluir permanentemente este achado manual?")) return;
        try {
          const updated = await apiDelete(`/api/audits/${audit_id}/findings/manual/${key}`);
          store.setAuditData(updated);
          toast("Achado manual excluído.", "info");
          renderActiveView();
        } catch (err) {
          toast(err.message, "err");
        }
      });
    });

    const moveItem = async (key, dir) => {
      const keys = all_findings.map((x) => x.key);
      const pos = keys.indexOf(key);
      const swap = pos + dir;
      if (pos < 0 || swap < 0 || swap >= keys.length) return;
      [keys[pos], keys[swap]] = [keys[swap], keys[pos]];
      try {
        const updated = await apiPost(`/api/audits/${audit_id}/findings/reorder`, { ordered_keys: keys });
        store.setAuditData(updated);
        renderActiveView();
      } catch (err) {
        toast(err.message, "err");
      }
    };

    root.querySelectorAll("[data-move-up]").forEach((btn) => {
      btn.addEventListener("click", () => moveItem(btn.dataset.moveUp, -1));
    });
    root.querySelectorAll("[data-move-down]").forEach((btn) => {
      btn.addEventListener("click", () => moveItem(btn.dataset.moveDown, 1));
    });

    root.querySelectorAll("[data-copy-cli]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        await copyToClipboard(decodeURIComponent(btn.dataset.copyCli));
        toast("Comandos CLI copiados!", "ok");
      });
    });
  },
};
