// View: Gestão da Base Local de CVEs (NVD API 2.0 + CISA KEV) — funciona sem config carregada

import { apiGet, apiPost } from "../core/api.js";
import { esc } from "../core/dom.js";
import { store } from "../core/store.js";
import { hideLoading, showLoading, toast } from "../components/toast.js";

let searchQuery = "";

function drawCveTable(root, dbData) {
  const wrap = root.querySelector("#cveDbTableWrap");
  if (!wrap || !dbData) return;
  const q = searchQuery.trim().toLowerCase();
  const rows = (dbData.cves || []).filter((c) => {
    if (!q) return true;
    return `${c.cve} ${c.title} ${c.module} ${c.severity}`.toLowerCase().includes(q);
  });

  wrap.innerHTML = rows.length
    ? `<div class="table-wrap"><table class="data-table">
        <thead><tr><th>CVE</th><th>CVSS</th><th>Severidade</th><th>Módulo</th><th>CISA KEV</th><th>Descrição</th></tr></thead>
        <tbody>${rows.map((c) => `
          <tr>
            <td><b><code>${esc(c.cve)}</code></b></td>
            <td><b>${esc(c.cvss)}</b></td>
            <td><span class="badge ${["CRÍTICA", "CRITICAL", "ALTA", "HIGH"].includes(String(c.severity).toUpperCase()) ? "badge-danger" : "badge-warn"}">${esc(c.severity)}</span></td>
            <td><code>${esc(c.module || "any")}</code></td>
            <td>${c.known_exploited ? `<span class="badge badge-danger">Sim</span>` : "Não"}</td>
            <td>${esc(c.title)}</td>
          </tr>`).join("")}
        </tbody></table></div>`
    : `<p class="panel-sub">Nenhum CVE encontrado para este filtro.</p>`;
}

export const cveSyncView = {
  render(root, state) {
    const db = state.cveDb;

    root.innerHTML = `
      <div class="panel-toolbar">
        <div>
          <h2 class="panel-title">Base Local de CVEs (FortiOS PSIRT / NVD + CISA KEV)</h2>
          <p class="panel-sub">Consulta somente-leitura à NVD API 2.0 e CISA KEV gravando localmente em <code>data/fortios_advisories.json</code>. Nenhum dado do firewall é enviado.</p>
        </div>
      </div>

      <div id="syncKpis" class="mini-kpi-grid">
        <div class="kpi-card"><div class="kpi-lbl">Última Atualização</div><div class="kpi-val" style="font-size:18px;">${esc(db?.updated_at || "Carregando...")}</div></div>
        <div class="kpi-card"><div class="kpi-lbl">CVEs na Base Local</div><div class="kpi-val">${db?.total ?? "—"}</div></div>
        <div class="kpi-card danger"><div class="kpi-lbl">Explorados (CISA KEV)</div><div class="kpi-val">${db?.kev_count ?? "—"}</div></div>
      </div>

      <div class="card">
        <h3 style="margin:0 0 10px;font-size:15px;">🔄 Sincronizar Base Local</h3>
        <div class="grid-3" style="align-items:end;">
          <div class="field-group" style="margin:0;">
            <label class="field-label">Janela NVD (dias): <b id="syncDaysVal">120</b></label>
            <input id="syncDays" type="range" min="15" max="120" value="120" style="width:100%;" />
          </div>
          <div class="field-group" style="margin:0;">
            <label class="field-label">NVD API Key (opcional)</label>
            <input id="syncNvdKey" class="input input-sm" type="password" placeholder="Deixe vazio para acesso público" />
          </div>
          <div>
            <button id="btnSyncCves" class="btn btn-primary btn-full btn-sm" type="button">🔄 Sincronizar NVD + CISA KEV</button>
          </div>
        </div>
      </div>

      <div class="card">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;margin-bottom:12px;flex-wrap:wrap;">
          <h3 style="margin:0;font-size:15px;">📋 Catálogo Local de Vulnerabilidades</h3>
          <input id="cveDbSearch" class="input input-sm" style="max-width:300px;" type="text" value="${esc(searchQuery)}" placeholder="🔎 Filtrar por CVE, módulo ou texto..." />
        </div>
        <div id="cveDbTableWrap"><p class="panel-sub">Carregando base local...</p></div>
      </div>
    `;

    root.querySelector("#syncDays")?.addEventListener("input", (e) => {
      root.querySelector("#syncDaysVal").textContent = e.target.value;
    });

    root.querySelector("#cveDbSearch")?.addEventListener("input", (e) => {
      searchQuery = e.target.value;
      drawCveTable(root, store.getState().cveDb);
    });

    root.querySelector("#btnSyncCves")?.addEventListener("click", async () => {
      showLoading("Sincronizando NVD API 2.0 + CISA KEV...");
      try {
        const res = await apiPost("/api/cves/sync", {
          days_back: Number(root.querySelector("#syncDays").value) || 120,
          nvd_api_key: root.querySelector("#syncNvdKey").value.trim(),
        });
        store.setState({ cveDb: res.db });
        toast(`Base atualizada! +${res.sync.added} novos, ${res.sync.updated} atualizados.`, "ok");
        cveSyncView.render(root, store.getState());
      } catch (err) {
        toast(err.message, "err");
      } finally {
        hideLoading();
      }
    });

    if (db) {
      drawCveTable(root, db);
    } else {
      apiGet("/api/cves")
        .then((data) => {
          store.setState({ cveDb: data });
          cveSyncView.render(root, store.getState());
        })
        .catch((err) => toast(err.message, "err"));
    }
  },
};
