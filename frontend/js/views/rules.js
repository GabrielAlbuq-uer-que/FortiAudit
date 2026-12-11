// View: Regras Top-Down com filtros instantâneos, edição inline persistida em SQLite e ações em lote

import { apiDelete, apiDownloadBlob, apiPatch } from "../core/api.js";
import { debounce, esc, triggerBlobDownload } from "../core/dom.js";
import { store } from "../core/store.js";
import { hideLoading, showLoading, toast } from "../components/toast.js";

const uiState = {
  search: "",
  pair: "__ALL__",
  status: "ALL",
  audit: "ALL",
  mode: "cards",
};

function flagBadgeHtml(flag) {
  let cls = "badge-neutral";
  if (["ALL/ANY Total", "Shadow Rule"].includes(flag)) cls = "badge-danger";
  else if (["Origem/Destino ALL", "Serviço ALL", "WAN sem UTM/SSL", "Sem Log", "0 Hits (API)"].includes(flag)) cls = "badge-warn";
  else if (flag === "Protegida (UTM+SSL)") cls = "badge-ok";
  return `<span class="badge ${cls}">${esc(flag)}</span>`;
}

function getFiltered(policies) {
  const q = uiState.search.trim().toLowerCase();
  return policies.filter((r) => {
    if (uiState.pair !== "__ALL__" && r.pair !== uiState.pair) return false;
    if (uiState.status !== "ALL" && r.status !== uiState.status) return false;
    if (uiState.audit === "ALERT" && !r.has_alert) return false;
    if (uiState.audit === "PERM" && !r.is_permissive) return false;
    if (uiState.audit === "NO_UTM" && !r.is_no_utm_wan) return false;
    if (uiState.audit === "NO_LOG" && !r.is_no_log) return false;
    if (uiState.audit === "SHADOW" && !r.is_shadow) return false;
    if (uiState.audit === "ZERO_HIT" && !r.is_zero_hit) return false;
    if (q) {
      const hay = `${r.id} ${r.name} ${r.pair} ${r.srcaddr} ${r.dstaddr} ${r.service} ${r.description} ${r.owner} ${(r.custom_tags || []).join(" ")} ${r.flags.join(" ")}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });
}

export const rulesView = {
  render(root, state) {
    const data = state.auditData;
    const { audit_id, policies = [], export_config, api_meta } = data;

    const pairs = [...new Set(policies.map((p) => p.pair))];
    if (uiState.pair !== "__ALL__" && !pairs.includes(uiState.pair)) uiState.pair = "__ALL__";

    const ativas = policies.filter((r) => r.status === "Ativa").length;
    const perm = policies.filter((r) => r.is_permissive).length;
    const noUtm = policies.filter((r) => r.is_no_utm_wan).length;
    const noLog = policies.filter((r) => r.is_no_log).length;
    const zeroHits = policies.filter((r) => r.is_zero_hit).length;
    const shadows = policies.filter((r) => r.is_shadow).length;
    const hasApiHits = Boolean(api_meta?.policy_hits && Object.keys(api_meta.policy_hits).length);

    root.innerHTML = `
      <div class="panel-toolbar">
        <div>
          <h2 class="panel-title">Relação de Regras de Firewall (Top-Down)</h2>
          <p class="panel-sub">Edições inline em descrição, responsável, tags e checkbox <b>incluir</b> são salvas automaticamente no SQLite.</p>
        </div>
        <div class="btn-group">
          <button class="btn btn-primary btn-sm" data-rules-export="pdf" type="button">📕 PDF</button>
          <button class="btn btn-secondary btn-sm" data-rules-export="html" type="button">🌐 HTML</button>
          <button class="btn btn-secondary btn-sm" data-rules-export="xlsx" type="button">📊 Excel</button>
          <button class="btn btn-secondary btn-sm" data-rules-export="csv" type="button">⬇️ CSV</button>
        </div>
      </div>

      <div class="mini-kpi-grid">
        <div class="kpi-card"><div class="kpi-lbl">Total Regras</div><div class="kpi-val">${policies.length}</div><div class="kpi-hint">${ativas} ativas</div></div>
        <div class="kpi-card ${perm ? "danger" : "ok"}"><div class="kpi-lbl">Permissivas (ALL)</div><div class="kpi-val">${perm}</div><div class="kpi-hint">Origem/Destino/Serviço</div></div>
        <div class="kpi-card ${noUtm ? "warn" : "ok"}"><div class="kpi-lbl">WAN sem UTM/SSL</div><div class="kpi-val">${noUtm}</div><div class="kpi-hint">Saída internet</div></div>
        <div class="kpi-card ${noLog ? "warn" : "ok"}"><div class="kpi-lbl">Ativas sem Log</div><div class="kpi-val">${noLog}</div><div class="kpi-hint">Visibilidade SIEM</div></div>
        <div class="kpi-card ${(hasApiHits ? zeroHits : shadows) ? "warn" : "ok"}">
          <div class="kpi-lbl">${hasApiHits ? "0 Hits (API)" : "Shadow Rules"}</div>
          <div class="kpi-val">${hasApiHits ? zeroHits : shadows}</div>
          <div class="kpi-hint">${hasApiHits ? "Sem tráfego registrado" : "Inalcançáveis Top-Down"}</div>
        </div>
      </div>

      <div class="card filter-bar">
        <input id="rulesSearch" class="input input-sm" type="text" value="${esc(uiState.search)}" placeholder="🔎 Buscar por ID, nome, IP, serviço, tag ou descrição..." />
        <select id="rulesPairFilter" class="select select-sm">
          <option value="__ALL__">Todos os Pares (${pairs.length})</option>
          ${pairs.map((p) => `<option value="${esc(p)}" ${uiState.pair === p ? "selected" : ""}>${esc(p)}</option>`).join("")}
        </select>
        <select id="rulesStatusFilter" class="select select-sm">
          <option value="ALL" ${uiState.status === "ALL" ? "selected" : ""}>Status: Todas</option>
          <option value="Ativa" ${uiState.status === "Ativa" ? "selected" : ""}>Apenas Ativas</option>
          <option value="Desabilitada" ${uiState.status === "Desabilitada" ? "selected" : ""}>Apenas Desabilitadas</option>
        </select>
        <select id="rulesAuditFilter" class="select select-sm">
          <option value="ALL" ${uiState.audit === "ALL" ? "selected" : ""}>Auditoria: Todas</option>
          <option value="ALERT" ${uiState.audit === "ALERT" ? "selected" : ""}>⚠️ Com Alertas</option>
          <option value="PERM" ${uiState.audit === "PERM" ? "selected" : ""}>🌐 Permissivas (ALL/ANY)</option>
          <option value="NO_UTM" ${uiState.audit === "NO_UTM" ? "selected" : ""}>🔓 WAN sem UTM/SSL</option>
          <option value="NO_LOG" ${uiState.audit === "NO_LOG" ? "selected" : ""}>📝 Sem Log</option>
          <option value="SHADOW" ${uiState.audit === "SHADOW" ? "selected" : ""}>👻 Shadow Rules</option>
          <option value="ZERO_HIT" ${uiState.audit === "ZERO_HIT" ? "selected" : ""}>📊 0 Hits (API)</option>
        </select>
        <div class="segmented" role="group">
          <button class="seg-btn ${uiState.mode === "cards" ? "active" : ""}" data-rules-mode="cards" type="button">Cards</button>
          <button class="seg-btn ${uiState.mode === "table" ? "active" : ""}" data-rules-mode="table" type="button">Tabela</button>
        </div>
      </div>

      <details class="card" style="padding:12px 16px;">
        <summary style="cursor:pointer;font-weight:600;">⚡ Ações em Lote & Cabeçalho do Relatório de Regras</summary>
        <div class="grid-2" style="margin-top:12px;">
          <div class="field-group">
            <label class="field-label">Aplicar Responsável em Lote (nas regras filtradas)</label>
            <div style="display:flex;gap:6px;">
              <input id="rulesBulkOwner" class="input input-sm" type="text" placeholder="Ex.: Equipe Redes / SOC" />
              <button id="btnBulkOwner" class="btn btn-secondary btn-sm" type="button">Aplicar</button>
            </div>
          </div>
          <div class="field-group">
            <label class="field-label">Título do Documento de Regras</label>
            <input id="rulesDocTitle" class="input input-sm" type="text" value="${esc(export_config.rules_doc_title)}" />
          </div>
        </div>
        <div class="field-group" style="margin-bottom:0;">
          <label class="field-label">Observações do Documento de Regras</label>
          <textarea id="rulesDocNotes" class="textarea" rows="2" placeholder="Observações sobre revisão de regras...">${esc(export_config.rules_doc_notes || "")}</textarea>
        </div>
      </details>

      <div id="rulesListWrap"></div>
    `;

    const listWrap = root.querySelector("#rulesListWrap");

    const persistPolicy = debounce(async (policyId, patch) => {
      try {
        const updated = await apiPatch(`/api/audits/${audit_id}/policies/${policyId}`, patch);
        store.setAuditData(updated);
        toast(`Regra #${policyId} salva.`, "ok", 1800);
      } catch (err) {
        toast(err.message, "err");
      }
    }, 480);

    const drawList = () => {
      const currentPolicies = store.getState().auditData?.policies || [];
      const filtered = getFiltered(currentPolicies);
      if (!filtered.length) {
        listWrap.innerHTML = `<div class="card">Nenhuma regra corresponde aos filtros aplicados.</div>`;
        return;
      }

      const groups = new Map();
      filtered.forEach((r) => {
        if (!groups.has(r.pair)) groups.set(r.pair, []);
        groups.get(r.pair).push(r);
      });

      let html = "";
      groups.forEach((items, pairName) => {
        const alertsCnt = items.filter((i) => i.has_alert).length;
        const badgePair = alertsCnt ? `⚠️ ${alertsCnt} alerta(s)` : "✅ OK";

        if (uiState.mode === "table") {
          const rows = items.map((r) => {
            const actCls = r.action === "ACCEPT" ? "badge-ok" : "badge-danger";
            const flagsHtml = r.flags.length ? r.flags.map(flagBadgeHtml).join(" ") : `<span class="badge badge-neutral">OK</span>`;
            const tagsVal = (r.custom_tags || []).join(", ");
            return `
              <tr>
                <td><input type="checkbox" data-pid="${r.id}" data-field="include" ${r.include ? "checked" : ""} /></td>
                <td><b>${r.ord_pair}º</b></td>
                <td><code>#${r.id}</code></td>
                <td style="min-width:230px;">
                  <b>${esc(r.name)}</b> ${r.overridden ? `<button class="btn btn-ghost btn-xs" data-restore-pol="${r.id}" title="Restaurar original" type="button">↩️</button>` : ""}
                  <input class="input input-sm" style="margin-top:4px;" data-pid="${r.id}" data-field="description" value="${esc(r.description)}" />
                </td>
                <td><span class="badge ${actCls}">${esc(r.action)}</span><br/><small>${esc(r.status)}</small></td>
                <td>${esc(r.srcaddr)}</td>
                <td>${esc(r.dstaddr)}</td>
                <td>${esc(r.service)}</td>
                <td>${flagsHtml}</td>
                <td>
                  <input class="input input-sm" style="width:130px;margin-bottom:4px;" data-pid="${r.id}" data-field="owner" value="${esc(r.owner)}" placeholder="Área" />
                  <input class="input input-sm" style="width:130px;" data-pid="${r.id}" data-field="custom_tags" value="${esc(tagsVal)}" placeholder="Tags..." />
                </td>
              </tr>`;
          }).join("");

          html += `
            <div class="pair-group">
              <div class="pair-group-head">
                <span>🔀 ${esc(pairName)}</span>
                <span style="font-size:12px;color:var(--text-muted);font-weight:500;">${items.length} regra(s) • Ordem Top-Down ↓ • ${badgePair}</span>
              </div>
              <div class="table-wrap">
                <table class="data-table">
                  <thead><tr><th>Inc</th><th>Ord</th><th>ID</th><th>Regra & Descrição</th><th>Ação</th><th>Origem</th><th>Destino</th><th>Serviços</th><th>Postura</th><th>Área / Tags</th></tr></thead>
                  <tbody>${rows}</tbody>
                </table>
              </div>
              <div class="implicit-deny" style="margin-top:8px;"><b>Implicit Deny (ID #0)</b> — Fim da lista deste par de interfaces.</div>
            </div>`;
        } else {
          const cards = items.map((r) => {
            const cardCls = r.status !== "Ativa" ? "disabled" : r.action === "DENY" ? "deny" : "";
            const actCls = r.action === "ACCEPT" ? "badge-ok" : "badge-danger";
            const flagsHtml = r.flags.map(flagBadgeHtml).join(" ");
            const customTagsHtml = (r.custom_tags || []).map((t) => `<span class="badge badge-purple">#${esc(t)}</span>`).join(" ");
            const hitsHtml = r.hits !== null && r.hits !== undefined ? `<span><b>Hits (API):</b> ${r.hits}</span>` : "";
            const tagsVal = (r.custom_tags || []).join(", ");

            return `
              <div class="rule-card ${cardCls}">
                <div class="rc-top">
                  <input type="checkbox" title="Incluir na exportação" data-pid="${r.id}" data-field="include" ${r.include ? "checked" : ""} />
                  <span class="pill-num pill-ord">${r.ord_pair}º</span>
                  <span class="pill-num">ID #${r.id}</span>
                  <b>${esc(r.name)}</b>
                  <span class="badge ${actCls}">${esc(r.action)}</span>
                  <span class="badge badge-neutral">${esc(r.status)}</span>
                  ${flagsHtml}
                  ${customTagsHtml}
                  ${r.overridden ? `<button class="btn btn-ghost btn-xs" style="margin-left:auto;" data-restore-pol="${r.id}" type="button" title="Restaurar valores originais do firewall">↩️ Restaurar</button>` : ""}
                </div>
                <div class="rc-edit-grid">
                  <input class="input input-sm" data-pid="${r.id}" data-field="description" value="${esc(r.description)}" placeholder="Descrição de negócio da regra..." />
                  <input class="input input-sm" data-pid="${r.id}" data-field="owner" value="${esc(r.owner)}" placeholder="Responsável / Área" />
                  <input class="input input-sm" data-pid="${r.id}" data-field="custom_tags" value="${esc(tagsVal)}" placeholder="Tags (sep. por vírgula)" />
                </div>
                <div class="rc-meta">
                  <span><b>Origem:</b> ${esc(r.srcaddr)}</span>
                  <span><b>Destino:</b> ${esc(r.dstaddr)}</span>
                  <span><b>Serviços:</b> ${esc(r.service)}</span>
                  <span><b>NAT:</b> ${esc(r.nat)}</span>
                  <span><b>UTM/SSL:</b> ${esc(r.utm)}</span>
                  <span><b>Log:</b> ${esc(r.log)}</span>
                  ${hitsHtml}
                </div>
              </div>`;
          }).join("");

          html += `
            <div class="pair-group">
              <div class="pair-group-head">
                <span>🔀 ${esc(pairName)}</span>
                <span style="font-size:12px;color:var(--text-muted);font-weight:500;">${items.length} regra(s) • Ordem Top-Down ↓ • ${badgePair}</span>
              </div>
              ${cards}
              <div class="implicit-deny"><b>Implicit Deny (ID #0)</b> — Fim da lista deste par de interfaces (avaliação Top-Down).</div>
            </div>`;
        }
      });

      listWrap.innerHTML = html;
    };

    drawList();

    // Filtros instantâneos
    root.querySelector("#rulesSearch").addEventListener("input", (e) => {
      uiState.search = e.target.value;
      drawList();
    });
    root.querySelector("#rulesPairFilter").addEventListener("change", (e) => {
      uiState.pair = e.target.value;
      drawList();
    });
    root.querySelector("#rulesStatusFilter").addEventListener("change", (e) => {
      uiState.status = e.target.value;
      drawList();
    });
    root.querySelector("#rulesAuditFilter").addEventListener("change", (e) => {
      uiState.audit = e.target.value;
      drawList();
    });
    root.querySelectorAll("[data-rules-mode]").forEach((btn) => {
      btn.addEventListener("click", () => {
        uiState.mode = btn.dataset.rulesMode;
        root.querySelectorAll("[data-rules-mode]").forEach((b) => b.classList.toggle("active", b === btn));
        drawList();
      });
    });

    // Edição inline com debounce
    listWrap.addEventListener("input", (e) => {
      const el = e.target;
      const pid = el.dataset.pid;
      const field = el.dataset.field;
      if (!pid || !field) return;
      const list = store.getState().auditData?.policies || [];
      const target = list.find((p) => String(p.id) === String(pid));
      if (!target) return;

      if (field === "description") {
        target.description = el.value;
        persistPolicy(pid, { description: el.value });
      } else if (field === "owner") {
        target.owner = el.value;
        persistPolicy(pid, { owner: el.value });
      } else if (field === "custom_tags") {
        const tags = el.value.split(",").map((t) => t.trim()).filter(Boolean);
        target.custom_tags = tags;
        persistPolicy(pid, { custom_tags: tags });
      }
    });

    listWrap.addEventListener("change", async (e) => {
      const el = e.target;
      if (el.dataset.field !== "include" || !el.dataset.pid) return;
      try {
        const updated = await apiPatch(`/api/audits/${audit_id}/policies/${el.dataset.pid}`, {
          include: el.checked,
        });
        store.setAuditData(updated);
      } catch (err) {
        toast(err.message, "err");
      }
    });

    listWrap.addEventListener("click", async (e) => {
      const btn = e.target.closest("[data-restore-pol]");
      if (!btn) return;
      const pid = btn.dataset.restorePol;
      try {
        const updated = await apiDelete(`/api/audits/${audit_id}/overrides/policy/${pid}`);
        store.setAuditData(updated);
        toast(`Regra #${pid} restaurada ao original.`, "info");
        drawList();
      } catch (err) {
        toast(err.message, "err");
      }
    });

    // Ação em lote: aplicar responsável
    root.querySelector("#btnBulkOwner")?.addEventListener("click", async () => {
      const owner = root.querySelector("#rulesBulkOwner").value.trim();
      if (!owner) return toast("Informe o nome do responsável/área.", "warn");
      const filtered = getFiltered(store.getState().auditData?.policies || []);
      const ids = filtered.map((p) => p.id);
      showLoading(`Atualizando ${ids.length} regra(s)...`);
      try {
        const updated = await apiPatch(`/api/audits/${audit_id}/policies/bulk`, {
          policy_ids: ids,
          owner,
        });
        store.setAuditData(updated);
        toast(`Responsável "${owner}" aplicado a ${ids.length} regra(s).`, "ok");
        drawList();
      } catch (err) {
        toast(err.message, "err");
      } finally {
        hideLoading();
      }
    });

    // Exportações de regras
    root.querySelectorAll("[data-rules-export]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const fmt = btn.dataset.rulesExport;
        const filtered = getFiltered(store.getState().auditData?.policies || []);
        const docTitle = root.querySelector("#rulesDocTitle").value.trim() || export_config.rules_doc_title;
        const docNotes = root.querySelector("#rulesDocNotes").value;

        showLoading(`Gerando Relação de Regras (.${fmt})...`);
        try {
          const { blob, filename } = await apiDownloadBlob(`/api/audits/${audit_id}/export/rules/${fmt}`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              rules: filtered,
              doc_title: docTitle,
              doc_notes: docNotes,
              footer_txt: data.meta.footer,
              view_mode: uiState.mode,
            }),
          });
          triggerBlobDownload(blob, filename);
          toast(`Relação de regras (.${fmt}) gerada!`, "ok");
        } catch (err) {
          toast(err.message, "err");
        } finally {
          hideLoading();
        }
      });
    });
  },
};
