// View: Topologia & VLANs — Mermaid v11 nativo no DOM, Zoom, SVG/PNG, edição de rótulos e Matriz Inter-VLAN

import { apiDelete, apiDownloadBlob, apiPatch } from "../core/api.js";
import { copyToClipboard, esc, triggerBlobDownload } from "../core/dom.js";
import { store } from "../core/store.js";
import { renderActiveView } from "../core/router.js";
import { hideLoading, showLoading, toast } from "../components/toast.js";

const uiState = {
  tab: "mermaid",
  scale: 1.0,
};

async function renderMermaidInDom(code, theme) {
  const statusEl = document.getElementById("mermaidStatus");
  const targetEl = document.getElementById("mermaidTarget");
  if (!targetEl || !code) return;
  if (statusEl) statusEl.textContent = "Renderizando diagrama Mermaid v11 nativo...";

  try {
    const { default: mermaid } = await import("https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs");
    mermaid.initialize({
      startOnLoad: false,
      theme: theme || "default",
      securityLevel: "loose",
      flowchart: { useMaxWidth: false, htmlLabels: true },
    });
    const uid = "fgt_graph_" + Math.random().toString(36).slice(2, 9);
    const { svg } = await mermaid.render(uid, code);
    targetEl.innerHTML = svg;
    targetEl.style.transform = `scale(${uiState.scale})`;
    if (statusEl) statusEl.textContent = "Diagrama interativo pronto — use +, -, 100% ou baixe em SVG/PNG.";
  } catch (err) {
    if (statusEl) statusEl.textContent = "Mermaid offline ou indisponível. Use a aba 'Imagem (PNG)'.";
    targetEl.innerHTML = `<p style="color:#b91c1c;padding:20px;">Não foi possível carregar Mermaid: ${esc(err?.message || err)}</p>`;
  }
}

export const topologyView = {
  render(root, state) {
    const { audit_id, topology, inter_vlan } = state.auditData;
    const nodeLabels = topology.node_labels || {};
    const nodes = topology.nodes || [];

    const ivHtml = inter_vlan?.columns?.length
      ? `<div class="table-wrap"><table class="data-table">
          <thead><tr><th>Origem \\ Destino</th>${inter_vlan.columns.map((c) => `<th>${esc(c)}</th>`).join("")}</tr></thead>
          <tbody>${inter_vlan.rows.map((r) => `
            <tr>
              <td><b>${esc(r.source)}</b></td>
              ${r.values.map((v) => {
                const cls = v.startsWith("ACCEPT") ? "badge-ok" : v.startsWith("DENY") ? "badge-danger" : "";
                return `<td>${cls ? `<span class="badge ${cls}">${esc(v)}</span>` : esc(v)}</td>`;
              }).join("")}
            </tr>`).join("")}
          </tbody></table></div>`
      : `<p class="panel-sub">Nenhuma VLAN configurada neste dump para montar a matriz.</p>`;

    const nodeInputsHtml = nodes.map((n) => `
      <div class="field-group" style="margin-bottom:8px;">
        <label class="field-label">
          <span class="badge badge-neutral" style="margin-right:4px;">${esc(n.kind)}</span>
          <code>${esc(n.key === "__fw__" ? "FortiGate" : n.key)}</code>
          ${n.status === "down" ? `<span class="badge badge-warn">down</span>` : ""}
        </label>
        <input class="input input-sm" data-node-label-key="${esc(n.key)}" type="text"
               value="${esc(nodeLabels[n.key] || "")}" placeholder="${esc(n.default_label)}" />
      </div>
    `).join("");

    root.innerHTML = `
      <div class="panel-toolbar">
        <div>
          <h2 class="panel-title">Topologia Lógica & Matriz Inter-VLAN</h2>
          <p class="panel-sub">Renomeie rótulos (ex.: <code>wan1</code> → <code>Link Dedicado Claro</code>), oculte interfaces inativas e exporte SVG/PNG.</p>
        </div>
        <div class="btn-group">
          <button id="btnTopoSvg" class="btn btn-secondary btn-sm" type="button">⬇️ SVG</button>
          <button id="btnTopoPng" class="btn btn-primary btn-sm" type="button">🖼️ Baixar PNG</button>
          <button id="btnCopyMermaid" class="btn btn-ghost btn-sm" type="button">📋 Copiar Mermaid</button>
        </div>
      </div>

      <div class="topology-layout">
        <div class="card">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:10px;">
            <div class="segmented">
              <button class="seg-btn ${uiState.tab === "mermaid" ? "active" : ""}" data-topo-tab="mermaid" type="button">🗺️ Mermaid Interativo</button>
              <button class="seg-btn ${uiState.tab === "png" ? "active" : ""}" data-topo-tab="png" type="button">🖼️ Imagem (PNG)</button>
              <button class="seg-btn ${uiState.tab === "code" ? "active" : ""}" data-topo-tab="code" type="button">💻 Código Mermaid</button>
            </div>
            <div class="btn-group ${uiState.tab === "mermaid" ? "" : "hidden"}" id="zoomControls">
              <button id="btnZoomOut" class="btn btn-secondary btn-xs" type="button">➖</button>
              <button id="btnZoomReset" class="btn btn-secondary btn-xs" type="button">100%</button>
              <button id="btnZoomIn" class="btn btn-secondary btn-xs" type="button">➕</button>
            </div>
          </div>

          <div id="topoPanelMermaid" class="${uiState.tab === "mermaid" ? "" : "hidden"}">
            <div id="mermaidStatus" class="panel-sub" style="margin-bottom:8px;"></div>
            <div class="mermaid-stage">
              <div id="mermaidTarget" class="mermaid-target"></div>
            </div>
          </div>

          <div id="topoPanelPng" class="${uiState.tab === "png" ? "" : "hidden"}" style="text-align:center;">
            <img id="topoPngPreview" src="/api/audits/${audit_id}/export/topology_png?t=${Date.now()}" alt="Topologia PNG" style="max-width:100%;border-radius:8px;background:#fff;border:1px solid var(--border);" />
          </div>

          <div id="topoPanelCode" class="${uiState.tab === "code" ? "" : "hidden"}">
            <pre class="mini-code" style="max-height:500px;font-size:12px;">${esc(topology.mermaid_code)}</pre>
          </div>
        </div>

        <div class="card">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;">
            <h3 style="margin:0;font-size:15px;">✏️ Rótulos & Visibilidade</h3>
            ${topology.overridden ? `<button id="btnRestoreTopo" class="btn btn-ghost btn-xs" type="button">↩️ Restaurar</button>` : ""}
          </div>

          <div class="field-group">
            <label class="field-label">Tema Mermaid</label>
            <select id="topoThemeSelect" class="select select-sm">
              ${["default", "neutral", "dark", "forest"].map((t) => `<option value="${t}" ${topology.mermaid_theme === t ? "selected" : ""}>${t}</option>`).join("")}
            </select>
          </div>

          <label class="check-row" style="margin-bottom:12px;">
            <input id="topoHideInactive" type="checkbox" ${topology.hide_inactive ? "checked" : ""} />
            <span>Ocultar interfaces inativas (status down)</span>
          </label>

          <div style="max-height:360px;overflow-y:auto;padding-right:4px;margin-bottom:12px;">
            ${nodeInputsHtml}
          </div>

          <button id="btnSaveTopo" class="btn btn-primary btn-full btn-sm" type="button">💾 Aplicar na Topologia & Relatórios</button>
        </div>
      </div>

      <div class="card">
        <h3 style="margin:0 0 10px;font-size:15px;">🔀 Matriz de Comunicação Inter-VLAN</h3>
        ${ivHtml}
      </div>
    `;

    if (uiState.tab === "mermaid") {
      renderMermaidInDom(topology.mermaid_code, topology.mermaid_theme);
    }

    root.querySelectorAll("[data-topo-tab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        uiState.tab = btn.dataset.topoTab;
        renderActiveView();
      });
    });

    const applyZoom = (scale) => {
      uiState.scale = Math.min(3.0, Math.max(0.4, scale));
      const t = root.querySelector("#mermaidTarget");
      if (t) t.style.transform = `scale(${uiState.scale})`;
    };
    root.querySelector("#btnZoomIn")?.addEventListener("click", () => applyZoom(uiState.scale * 1.2));
    root.querySelector("#btnZoomOut")?.addEventListener("click", () => applyZoom(uiState.scale * 0.8));
    root.querySelector("#btnZoomReset")?.addEventListener("click", () => applyZoom(1.0));

    root.querySelector("#btnTopoSvg")?.addEventListener("click", () => {
      const svg = root.querySelector("#mermaidTarget svg");
      if (!svg) return toast("Renderize o diagrama Mermaid primeiro.", "warn");
      triggerBlobDownload(new Blob([svg.outerHTML], { type: "image/svg+xml;charset=utf-8" }), "topologia_fortigate.svg");
      toast("SVG baixado!", "ok");
    });

    root.querySelector("#btnTopoPng")?.addEventListener("click", async () => {
      showLoading("Gerando imagem PNG da topologia...");
      try {
        const { blob, filename } = await apiDownloadBlob(`/api/audits/${audit_id}/export/topology_png`);
        triggerBlobDownload(blob, filename);
        toast(`Imagem baixada: ${filename}`, "ok");
      } catch (err) {
        toast(err.message, "err");
      } finally {
        hideLoading();
      }
    });

    root.querySelector("#btnCopyMermaid")?.addEventListener("click", async () => {
      await copyToClipboard(topology.mermaid_code || "");
      toast("Código Mermaid copiado!", "ok");
    });

    root.querySelector("#btnSaveTopo")?.addEventListener("click", async () => {
      const labels = {};
      root.querySelectorAll("[data-node-label-key]").forEach((inp) => {
        labels[inp.dataset.nodeLabelKey] = inp.value.trim();
      });
      const payload = {
        node_labels: labels,
        hide_inactive: root.querySelector("#topoHideInactive").checked,
        mermaid_theme: root.querySelector("#topoThemeSelect").value,
      };
      showLoading("Atualizando diagrama e topologia...");
      try {
        const updated = await apiPatch(`/api/audits/${audit_id}/topology`, payload);
        store.setAuditData(updated);
        toast("Topologia atualizada (Mermaid + PNG + Relatórios)!", "ok");
        renderActiveView();
      } catch (err) {
        toast(err.message, "err");
      } finally {
        hideLoading();
      }
    });

    root.querySelector("#btnRestoreTopo")?.addEventListener("click", async () => {
      try {
        const updated = await apiDelete(`/api/audits/${audit_id}/overrides/topology/config`);
        store.setAuditData(updated);
        toast("Topologia restaurada para o padrão original.", "info");
        renderActiveView();
      } catch (err) {
        toast(err.message, "err");
      }
    });
  },
};
