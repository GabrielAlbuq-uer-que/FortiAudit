// View: Clientes, Histórico de Snapshots & Comparativo (Diff)

import { apiDelete, apiGet, apiPatch, apiPost } from "../core/api.js";
import { esc, formatDateTime, severityBadge } from "../core/dom.js";
import { store } from "../core/store.js";
import { navigate, renderActiveView } from "../core/router.js";
import { openModal } from "../components/modal.js";
import { hideLoading, showLoading, toast } from "../components/toast.js";

let selectedClientId = null;

async function refreshClientsAndAudits() {
  const { clients } = await apiGet("/api/clients");
  const { audits } = await apiGet("/api/audits");
  store.setState({ clients, audits });
}

function openClientFormModal(existing = null) {
  let logoB64 = existing?.logo_b64 || "";
  const isEdit = Boolean(existing);

  openModal({
    title: isEdit ? `Editar Cliente — ${existing.name}` : "Novo Cliente / Unidade",
    bodyHtml: `
      <div class="field-group">
        <label class="field-label">Nome do Cliente / Unidade *</label>
        <input id="mcName" class="input" type="text" value="${esc(existing?.name || "")}" placeholder="Ex.: Matriz / Unidade Belém" />
      </div>
      <div class="field-group">
        <label class="field-label">Rodapé Padrão dos Relatórios</label>
        <input id="mcFooter" class="input" type="text" value="${esc(existing?.default_footer || "© Copyright: FortiAudit")}" />
      </div>
      <div class="field-group">
        <label class="field-label">Logo Padrão (PNG/JPG/SVG)</label>
        <div class="btn-group">
          <input id="mcLogoFile" type="file" accept="image/*" class="input input-sm" style="max-width:290px;" />
          <button id="mcClearLogo" class="btn btn-ghost btn-sm" type="button">Remover Logo</button>
        </div>
        <div id="mcLogoWrap" class="${logoB64 ? "" : "hidden"}" style="margin-top:8px;">
          <img id="mcLogoImg" src="${esc(logoB64)}" style="max-height:60px;background:#fff;padding:4px;border-radius:6px;border:1px solid var(--border);" />
        </div>
      </div>
      <div class="field-group">
        <label class="field-label">Notas Internas do Cliente</label>
        <textarea id="mcNotes" class="textarea" rows="3" placeholder="Contatos, SLA, janelas de mudança...">${esc(existing?.notes || "")}</textarea>
      </div>
    `,
    footerHtml: `
      <button id="mcCancel" class="btn btn-ghost" type="button">Cancelar</button>
      <button id="mcSave" class="btn btn-primary" type="button">${isEdit ? "Salvar Alterações" : "Criar Cliente"}</button>
    `,
    onMount({ close }) {
      const wrap = document.getElementById("mcLogoWrap");
      const img = document.getElementById("mcLogoImg");

      document.getElementById("mcLogoFile")?.addEventListener("change", (e) => {
        const file = e.target.files?.[0];
        if (!file) return;
        const reader = new FileReader();
        reader.onload = () => {
          logoB64 = String(reader.result || "");
          img.src = logoB64;
          wrap.classList.remove("hidden");
        };
        reader.readAsDataURL(file);
      });

      document.getElementById("mcClearLogo")?.addEventListener("click", () => {
        logoB64 = "";
        img.src = "";
        wrap.classList.add("hidden");
      });

      document.getElementById("mcCancel")?.addEventListener("click", close);
      document.getElementById("mcSave")?.addEventListener("click", async () => {
        const name = document.getElementById("mcName").value.trim();
        if (!name) return toast("Informe o nome do cliente.", "err");
        const body = {
          name,
          default_footer: document.getElementById("mcFooter").value.trim(),
          notes: document.getElementById("mcNotes").value,
          logo_b64: logoB64,
        };
        try {
          if (isEdit) {
            await apiPatch(`/api/clients/${existing.id}`, body);
            toast("Cliente atualizado!", "ok");
          } else {
            const { client } = await apiPost("/api/clients", body);
            selectedClientId = client.id;
            toast(`Cliente '${client.name}' criado!`, "ok");
          }
          await refreshClientsAndAudits();
          close();
          renderActiveView();
        } catch (err) {
          toast(err.message, "err");
        }
      });
    },
  });
}

async function openDiffModal(baseId, targetId) {
  showLoading("Calculando comparativo (Diff) entre snapshots...");
  try {
    const diff = await apiGet(`/api/audits/diff?base_id=${baseId}&target_id=${targetId}`);
    const delta = Number(diff.score_delta || 0);
    const deltaCls = delta > 0 ? "badge-ok" : delta < 0 ? "badge-danger" : "badge-neutral";
    const deltaTxt = delta > 0 ? `+${delta.toFixed(1)}` : delta.toFixed(1);

    const critRows = (diff.criteria_changes || []).length
      ? `<table class="data-table">
          <thead><tr><th>ID</th><th>Critério</th><th>Antes</th><th>Depois</th></tr></thead>
          <tbody>${diff.criteria_changes.map((c) => `
            <tr>
              <td><b>${esc(c.id)}</b></td>
              <td>${esc(c.criterio)}</td>
              <td>${esc(c.before_status)} (${c.before_pts}/${c.peso_max})</td>
              <td><b>${esc(c.after_status)} (${c.after_pts}/${c.peso_max})</b></td>
            </tr>`).join("")}
          </tbody></table>`
      : `<p class="panel-sub">Nenhuma alteração de status nos critérios CIS.</p>`;

    const polAdded = (diff.policies.added || []).map((p) => `<li><code>#${p.id}</code> <b>${esc(p.name)}</b> (${esc(p.pair)})</li>`).join("");
    const polRemoved = (diff.policies.removed || []).map((p) => `<li><code>#${p.id}</code> <b>${esc(p.name)}</b> (${esc(p.pair)})</li>`).join("");
    const polChanged = (diff.policies.changed || []).map((p) => `
      <li><code>#${p.id}</code> <b>${esc(p.name)}</b>: ${p.changes.map((ch) => `${esc(ch.field)} (${esc(ch.before)} → ${esc(ch.after)})`).join("; ")}</li>
    `).join("");

    const findResolved = (diff.findings.resolved || []).map((f) => `<li>${severityBadge(f.severidade)} <b>${esc(f.titulo)}</b></li>`).join("");
    const findNew = (diff.findings.new || []).map((f) => `<li>${severityBadge(f.severidade)} <b>${esc(f.titulo)}</b></li>`).join("");

    openModal({
      title: `Comparativo (Diff): Snapshot #${diff.base.id} → #${diff.target.id}`,
      large: true,
      bodyHtml: `
        <div class="mini-kpi-grid">
          <div class="kpi-card">
            <div class="kpi-lbl">Snapshot Base (#${diff.base.id})</div>
            <div class="kpi-val">${diff.base.score.toFixed(1)}/100</div>
            <div class="kpi-hint">${esc(diff.base.firmware)} • ${formatDateTime(diff.base.created_at)}</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-lbl">Snapshot Alvo (#${diff.target.id})</div>
            <div class="kpi-val">${diff.target.score.toFixed(1)}/100</div>
            <div class="kpi-hint">${esc(diff.target.firmware)} • ${formatDateTime(diff.target.created_at)}</div>
          </div>
          <div class="kpi-card ${delta > 0 ? "ok" : delta < 0 ? "danger" : ""}">
            <div class="kpi-lbl">Variação Score CIS</div>
            <div class="kpi-val">${deltaTxt} pts</div>
            <div class="kpi-hint"><span class="badge ${deltaCls}">${delta > 0 ? "Evolução" : delta < 0 ? "Regressão" : "Estável"}</span></div>
          </div>
          <div class="kpi-card">
            <div class="kpi-lbl">Achados</div>
            <div class="kpi-val">-${diff.findings.resolved.length} / +${diff.findings.new.length}</div>
            <div class="kpi-hint">Resolvidos / Novos (${diff.findings.persisting_count} mantidos)</div>
          </div>
        </div>

        <div class="card">
          <h4 style="margin:0 0 8px;">📊 Mudanças nos Critérios CIS</h4>
          ${critRows}
        </div>

        <div class="grid-2">
          <div class="card">
            <h4 style="margin:0 0 8px;color:var(--green);">✅ Achados Resolvidos (${diff.findings.resolved.length})</h4>
            ${findResolved ? `<ul style="margin:0;padding-left:18px;font-size:12.5px;display:flex;flex-direction:column;gap:6px;">${findResolved}</ul>` : `<p class="panel-sub">Nenhum achado resolvido.</p>`}
          </div>
          <div class="card">
            <h4 style="margin:0 0 8px;color:var(--red);">⚠️ Novos Achados (${diff.findings.new.length})</h4>
            ${findNew ? `<ul style="margin:0;padding-left:18px;font-size:12.5px;display:flex;flex-direction:column;gap:6px;">${findNew}</ul>` : `<p class="panel-sub">Nenhum novo achado.</p>`}
          </div>
        </div>

        <div class="card">
          <h4 style="margin:0 0 8px;">🧱 Regras de Firewall (+${diff.policies.added.length} adicionadas / -${diff.policies.removed.length} removidas / ${diff.policies.changed.length} alteradas)</h4>
          <div class="grid-3" style="font-size:12px;">
            <div><b>Adicionadas:</b>${polAdded ? `<ul>${polAdded}</ul>` : `<p class="panel-sub">Nenhuma</p>`}</div>
            <div><b>Removidas:</b>${polRemoved ? `<ul>${polRemoved}</ul>` : `<p class="panel-sub">Nenhuma</p>`}</div>
            <div><b>Modificadas:</b>${polChanged ? `<ul>${polChanged}</ul>` : `<p class="panel-sub">Nenhuma</p>`}</div>
          </div>
        </div>
      `,
      footerHtml: `<button id="diffClose" class="btn btn-primary" type="button">Fechar Comparativo</button>`,
      onMount({ close }) {
        document.getElementById("diffClose")?.addEventListener("click", close);
      },
    });
  } catch (err) {
    toast(err.message, "err");
  } finally {
    hideLoading();
  }
}

export const clientsView = {
  render(root, state) {
    const clients = state.clients || [];
    const audits = state.audits || [];

    if (!selectedClientId || !clients.some((c) => c.id === selectedClientId)) {
      selectedClientId = state.activeClientId || clients[0]?.id || null;
    }

    const activeClient = clients.find((c) => c.id === selectedClientId) || null;
    const clientAudits = activeClient ? audits.filter((a) => a.client_id === activeClient.id) : [];

    const clientsListHtml = clients.length
      ? clients.map((c) => `
          <div class="client-item ${c.id === selectedClientId ? "active" : ""}" data-select-client="${c.id}">
            <div class="client-item-head">
              <div style="display:flex;align-items:center;gap:10px;min-width:0;">
                ${c.logo_b64 ? `<img class="client-logo-thumb" src="${esc(c.logo_b64)}" alt="Logo" />` : `<div class="client-logo-thumb" style="display:grid;place-items:center;color:#1f3a5f;font-weight:800;">${esc(c.name.slice(0, 2).toUpperCase())}</div>`}
                <div style="min-width:0;">
                  <div style="font-weight:700;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${esc(c.name)}</div>
                  <div style="font-size:11.5px;color:var(--text-muted);">${c.audits_count || 0} snapshot(s)</div>
                </div>
              </div>
              <div class="btn-group" style="gap:4px;">
                <button class="btn btn-ghost btn-xs" data-edit-client="${c.id}" type="button" title="Editar cliente">✏️</button>
                <button class="btn btn-danger btn-xs" data-del-client="${c.id}" type="button" title="Excluir cliente">🗑️</button>
              </div>
            </div>
          </div>
        `).join("")
      : `<p class="panel-sub">Nenhum cliente cadastrado ainda. Crie um cliente ou importe um backup <code>.conf</code> na barra lateral.</p>`;

    const diffSelectorHtml = clientAudits.length >= 2
      ? `
        <div class="card" style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;border-left:4px solid var(--teal);">
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
            <b>🔀 Comparativo (Diff):</b>
            <select id="diffBaseSelect" class="select select-sm" style="width:auto;">
              ${clientAudits.map((a, idx) => `<option value="${a.id}" ${idx === 1 ? "selected" : ""}>#${a.id} — ${esc(a.hostname)} (${formatDateTime(a.created_at)})</option>`).join("")}
            </select>
            <span>→</span>
            <select id="diffTargetSelect" class="select select-sm" style="width:auto;">
              ${clientAudits.map((a, idx) => `<option value="${a.id}" ${idx === 0 ? "selected" : ""}>#${a.id} — ${esc(a.hostname)} (${formatDateTime(a.created_at)})</option>`).join("")}
            </select>
          </div>
          <button id="btnRunDiff" class="btn btn-primary btn-sm" type="button">📊 Comparar Snapshots</button>
        </div>`
      : "";

    const historyRows = clientAudits.length
      ? `<div class="table-wrap"><table class="data-table">
          <thead><tr><th>ID</th><th>Data</th><th>FortiGate</th><th>Firmware</th><th>Origem</th><th>Score CIS</th><th>Edições</th><th>Ações</th></tr></thead>
          <tbody>
            ${clientAudits.map((a) => {
              const isLoaded = state.activeAuditId === a.id;
              const scCls = a.score >= 75 ? "badge-ok" : a.score >= 55 ? "badge-warn" : "badge-danger";
              return `
                <tr>
                  <td><b>#${a.id}</b> ${isLoaded ? `<span class="badge badge-info">Ativa</span>` : ""}</td>
                  <td>${formatDateTime(a.created_at)}</td>
                  <td><b>${esc(a.hostname)}</b><br/><small style="color:var(--text-muted);">${esc(a.model)}</small></td>
                  <td><code>${esc(a.firmware)}</code></td>
                  <td>${esc(a.source_label)}</td>
                  <td><span class="badge ${scCls}">${Number(a.score).toFixed(1)}/100 (${esc(a.grade)})</span></td>
                  <td>${a.overrides_count > 0 ? `<span class="badge badge-purple">${a.overrides_count}</span>` : "0"}</td>
                  <td>
                    <div class="btn-group" style="gap:5px;">
                      <button class="btn btn-primary btn-xs" data-open-audit="${a.id}" type="button">Abrir</button>
                      <button class="btn btn-danger btn-xs" data-del-audit="${a.id}" type="button" title="Excluir snapshot">🗑️</button>
                    </div>
                  </td>
                </tr>`;
            }).join("")}
          </tbody>
        </table></div>`
      : `<p class="panel-sub">Nenhuma auditoria registrada para este cliente. Use o painel lateral para enviar <code>.conf</code>, colar CLI ou coletar via REST API.</p>`;

    root.innerHTML = `
      <div class="panel-toolbar">
        <div>
          <h2 class="panel-title">Clientes & Histórico de Auditorias</h2>
          <p class="panel-sub">Persistência 100% local em SQLite (<code>data/fortiaudit.db</code>) com snapshots imutáveis, overrides pontuais e Diff histórico.</p>
        </div>
        <button id="btnCreateClient" class="btn btn-primary" type="button">+ Novo Cliente</button>
      </div>

      ${!clients.length ? `
        <div class="hero-card">
          <span class="hero-kicker">🛡️ FORTIAUDIT v3 • ARQUITETURA SAAS MODULAR</span>
          <h2>Comece importando um backup FortiGate ou criando seu primeiro cliente</h2>
          <p>
            Todas as análises rodam localmente com privacidade total. Cada importação salva um snapshot bruto imutável
            no SQLite e permite edições pontuais em cada módulo, propagadas imediatamente para PDF, Word, Excel, PowerPoint e Panorama.
          </p>
          <div class="hero-pills">
            <span>SQLite Local + Overrides</span>
            <span>Recálculo CIS ao Vivo</span>
            <span>Comparativo Histórico (Diff)</span>
            <span>Estúdio de Relatórios & Slides</span>
          </div>
        </div>
      ` : ""}

      <div class="clients-layout">
        <div class="card">
          <h3 style="margin:0 0 12px;font-size:15px;">🏢 Clientes (${clients.length})</h3>
          ${clientsListHtml}
        </div>

        <div>
          ${activeClient ? `
            <div class="card" style="display:flex;justify-content:space-between;align-items:center;gap:14px;flex-wrap:wrap;">
              <div style="display:flex;align-items:center;gap:12px;">
                ${activeClient.logo_b64 ? `<img src="${esc(activeClient.logo_b64)}" style="max-height:46px;max-width:120px;background:#fff;padding:4px;border-radius:6px;border:1px solid var(--border);" />` : ""}
                <div>
                  <h3 style="margin:0;font-size:16px;">${esc(activeClient.name)}</h3>
                  <div class="panel-sub">Rodapé padrão: ${esc(activeClient.default_footer || "—")}</div>
                  ${activeClient.notes ? `<div class="panel-sub" style="margin-top:4px;">${esc(activeClient.notes)}</div>` : ""}
                </div>
              </div>
              <button class="btn btn-secondary btn-sm" id="btnEditSelectedClient" type="button">✏️ Editar Cliente / Logo</button>
            </div>
            ${diffSelectorHtml}
            <div class="card">
              <h3 style="margin:0 0 12px;font-size:15px;">📜 Histórico de Snapshots (${clientAudits.length})</h3>
              ${historyRows}
            </div>
          ` : `
            <div class="card"><p class="panel-sub">Selecione ou crie um cliente para visualizar o histórico de auditorias.</p></div>
          `}
        </div>
      </div>
    `;

    root.querySelector("#btnCreateClient")?.addEventListener("click", () => openClientFormModal(null));
    root.querySelector("#btnEditSelectedClient")?.addEventListener("click", () => openClientFormModal(activeClient));

    root.querySelectorAll("[data-select-client]").forEach((el) => {
      el.addEventListener("click", (e) => {
        if (e.target.closest("button")) return;
        selectedClientId = Number(el.dataset.selectClient);
        store.setState({ activeClientId: selectedClientId });
        renderActiveView();
      });
    });

    root.querySelectorAll("[data-edit-client]").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        const client = clients.find((c) => c.id === Number(btn.dataset.editClient));
        if (client) openClientFormModal(client);
      });
    });

    root.querySelectorAll("[data-del-client]").forEach((btn) => {
      btn.addEventListener("click", async (e) => {
        e.stopPropagation();
        const cid = Number(btn.dataset.delClient);
        const client = clients.find((c) => c.id === cid);
        if (!confirm(`Excluir o cliente "${client?.name}" e todos os seus snapshots?`)) return;
        try {
          await apiDelete(`/api/clients/${cid}`);
          if (state.activeClientId === cid) store.setAuditData(null);
          await refreshClientsAndAudits();
          toast("Cliente excluído.", "info");
          renderActiveView();
        } catch (err) {
          toast(err.message, "err");
        }
      });
    });

    root.querySelectorAll("[data-open-audit]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const aid = Number(btn.dataset.openAudit);
        showLoading(`Carregando snapshot #${aid}...`);
        try {
          const payload = await apiGet(`/api/audits/${aid}`);
          store.setAuditData(payload);
          toast(`Snapshot #${aid} carregado!`, "ok");
          navigate("panorama");
        } catch (err) {
          toast(err.message, "err");
        } finally {
          hideLoading();
        }
      });
    });

    root.querySelectorAll("[data-del-audit]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const aid = Number(btn.dataset.delAudit);
        if (!confirm(`Excluir permanentemente o snapshot #${aid}?`)) return;
        try {
          await apiDelete(`/api/audits/${aid}`);
          if (state.activeAuditId === aid) store.setAuditData(null);
          await refreshClientsAndAudits();
          toast(`Snapshot #${aid} removido.`, "info");
          renderActiveView();
        } catch (err) {
          toast(err.message, "err");
        }
      });
    });

    root.querySelector("#btnRunDiff")?.addEventListener("click", () => {
      const baseId = Number(root.querySelector("#diffBaseSelect").value);
      const targetId = Number(root.querySelector("#diffTargetSelect").value);
      if (baseId === targetId) return toast("Escolha dois snapshots diferentes para comparar.", "warn");
      openDiffModal(baseId, targetId);
    });
  },
};
