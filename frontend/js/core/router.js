// Router SPA sem recarregamento de página

import { store } from "./store.js";

const viewsRegistry = new Map();
let activeCleanup = null;

export function registerView(name, viewModule) {
  viewsRegistry.set(name, viewModule);
}

export function navigate(viewName) {
  const target = viewsRegistry.has(viewName) ? viewName : "clients";
  store.setState({ activeView: target });
  renderActiveView();
}

export function renderActiveView() {
  const state = store.getState();
  const root = document.getElementById("appView");
  if (!root) return;

  // Atualiza destaque da sidebar
  document.querySelectorAll("#mainNav .nav-item").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.view === state.activeView);
  });

  if (typeof activeCleanup === "function") {
    try {
      activeCleanup();
    } catch (_) {}
    activeCleanup = null;
  }

  const view = viewsRegistry.get(state.activeView);
  if (!view) {
    root.innerHTML = `<div class="card">Módulo não encontrado.</div>`;
    return;
  }

  // Views que exigem uma auditoria carregada
  const freeViews = new Set(["clients", "cve_sync"]);
  if (!freeViews.has(state.activeView) && !state.auditData) {
    root.innerHTML = `
      <div class="hero-card">
        <span class="hero-kicker">🛡️ FORTIAUDIT v3 • WORKSPACE MODULAR</span>
        <h2>Nenhuma auditoria ativa selecionada</h2>
        <p>
          Importe um backup <code>.conf</code>, cole uma saída CLI ou conecte via REST API na barra lateral —
          ou abra uma auditoria salva na aba <b>Clientes & Histórico</b>.
        </p>
        <div class="btn-group">
          <button id="btnGoClients" class="btn btn-primary" type="button">🏢 Ir para Clientes & Histórico</button>
        </div>
      </div>
    `;
    const btn = document.getElementById("btnGoClients");
    if (btn) btn.addEventListener("click", () => navigate("clients"));
    return;
  }

  try {
    const cleanup = view.render(root, state);
    if (typeof cleanup === "function") activeCleanup = cleanup;
  } catch (err) {
    console.error(`[FortiAudit Router] Erro na view '${state.activeView}':`, err);
    root.innerHTML = `<div class="card" style="border-left:4px solid var(--red);"><b>Erro ao renderizar tela:</b> ${err.message}</div>`;
  }
}
