// Bootstrap principal FortiAudit SaaS Modular v3 (ES Modules nativos)

import { apiDownloadBlob, apiGet, apiPost, apiUpload } from "./core/api.js";
import { esc, triggerBlobDownload } from "./core/dom.js";
import { navigate, registerView, renderActiveView } from "./core/router.js";
import { store } from "./core/store.js";
import { renderKpiBar } from "./components/kpi-bar.js";
import { hideLoading, showLoading, toast } from "./components/toast.js";

import { clientsView } from "./views/clients.js";
import { panoramaView } from "./views/panorama.js";
import { rulesView } from "./views/rules.js";
import { criteriaView } from "./views/criteria.js";
import { findingsView } from "./views/findings.js";
import { topologyView } from "./views/topology.js";
import { firmwareView } from "./views/firmware.js";
import { inventoryView } from "./views/inventory.js";
import { reportStudioView } from "./views/report_studio.js";
import { cveSyncView } from "./views/cve_sync.js";

// Registra as 10 views modulares
registerView("clients", clientsView);
registerView("panorama", panoramaView);
registerView("rules", rulesView);
registerView("criteria", criteriaView);
registerView("findings", findingsView);
registerView("topology", topologyView);
registerView("firmware", firmwareView);
registerView("inventory", inventoryView);
registerView("report_studio", reportStudioView);
registerView("cve_sync", cveSyncView);

// ==================== TEMA DARK / LIGHT ====================
function applyTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);
  localStorage.setItem("fortiaudit_theme", theme);
  const btn = document.getElementById("btnThemeToggle");
  if (btn) btn.textContent = theme === "dark" ? "☀️ Claro" : "🌙 Escuro";
  if (store.getState().activeView === "criteria") {
    renderActiveView();
  }
}

function initTheme() {
  const saved = localStorage.getItem("fortiaudit_theme") || "dark";
  applyTheme(saved);
  document.getElementById("btnThemeToggle")?.addEventListener("click", () => {
    const cur = document.documentElement.getAttribute("data-theme") || "dark";
    applyTheme(cur === "dark" ? "light" : "dark");
  });
}

// ==================== SINCRONIZAÇÃO UI GLOBAL ====================
function syncShellWithState(state) {
  // Select de clientes na sidebar
  const sel = document.getElementById("sidebarClientSelect");
  const nameInput = document.getElementById("sidebarClientNameInput");
  if (sel) {
    const clients = state.clients || [];
    if (clients.length) {
      sel.classList.remove("hidden");
      sel.innerHTML = clients
        .map((c) => `<option value="${c.id}" ${c.id === state.activeClientId ? "selected" : ""}>${esc(c.name)}</option>`)
        .join("") + `<option value="__NEW__">+ Novo cliente ao importar...</option>`;
      if (nameInput && sel.value !== "__NEW__") nameInput.classList.add("hidden");
    } else {
      sel.classList.add("hidden");
      nameInput?.classList.remove("hidden");
    }
  }

  // Badges da sidebar
  const badgeClients = document.getElementById("navBadgeClients");
  if (badgeClients) badgeClients.textContent = (state.clients || []).length;

  const data = state.auditData;
  const badgeRules = document.getElementById("navBadgeRules");
  const badgeFindings = document.getElementById("navBadgeFindings");
  const badgeCves = document.getElementById("navBadgeCves");
  const expDropdown = document.getElementById("exportDropdown");
  const topTitle = document.getElementById("topbarTitle");
  const topMeta = document.getElementById("topbarMeta");

  if (data) {
    if (badgeRules) badgeRules.textContent = (data.policies || []).length;
    if (badgeFindings) badgeFindings.textContent = (data.audit?.findings || []).length;
    if (badgeCves) badgeCves.textContent = (data.audit?.deep_insights?.firmware_check?.active_critical_cves || []).length;
    expDropdown?.classList.remove("hidden");
    if (topTitle) topTitle.textContent = `${data.meta.client_display} — ${data.parsed.hostname}`;
    if (topMeta) {
      topMeta.textContent = `Snapshot #${data.audit_id} • ${data.parsed.model} • FortiOS ${data.parsed.firmware} • ${data.source_label}`;
    }
  } else {
    if (badgeRules) badgeRules.textContent = "0";
    if (badgeFindings) badgeFindings.textContent = "0";
    if (badgeCves) badgeCves.textContent = "0";
    expDropdown?.classList.add("hidden");
    if (topTitle) topTitle.textContent = "FortiAudit Workspace";
    if (topMeta) topMeta.textContent = "Selecione uma auditoria ou importe um backup FortiGate na barra lateral";
  }

  renderKpiBar(state);
}

async function refreshWorkspaceLists() {
  const [{ clients }, { audits }] = await Promise.all([
    apiGet("/api/clients"),
    apiGet("/api/audits"),
  ]);
  store.setState({ clients, audits });
}

function getSelectedClientTarget() {
  const sel = document.getElementById("sidebarClientSelect");
  const inp = document.getElementById("sidebarClientNameInput");
  if (sel && !sel.classList.contains("hidden") && sel.value && sel.value !== "__NEW__") {
    return { client_id: Number(sel.value), client_name: sel.options[sel.selectedIndex]?.text || "Matriz" };
  }
  return { client_id: null, client_name: (inp?.value || "").trim() || "Matriz" };
}

// ==================== CONTROLES DA SIDEBAR & TOPBAR ====================
function initSidebarControls() {
  // Troca entre modos .conf / CLI / API
  document.querySelectorAll(".mode-tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".mode-tab").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".mode-panel").forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById(`mode-${btn.dataset.mode}`)?.classList.add("active");
    });
  });

  // Seletor de cliente na sidebar
  const sel = document.getElementById("sidebarClientSelect");
  const nameInp = document.getElementById("sidebarClientNameInput");
  sel?.addEventListener("change", () => {
    if (sel.value === "__NEW__") {
      nameInp?.classList.remove("hidden");
      nameInp?.focus();
    } else {
      nameInp?.classList.add("hidden");
      store.setState({ activeClientId: Number(sel.value) });
    }
  });

  document.getElementById("btnQuickNewClient")?.addEventListener("click", () => {
    navigate("clients");
    setTimeout(() => document.getElementById("btnCreateClient")?.click(), 50);
  });

  // Upload .conf drag-and-drop
  const dropzone = document.getElementById("dropzone");
  const fileInput = document.getElementById("confFileInput");

  const handleFile = async (file) => {
    if (!file) return;
    const { client_id, client_name } = getSelectedClientTarget();
    const fd = new FormData();
    fd.append("file", file);
    if (client_id) fd.append("client_id", String(client_id));
    fd.append("client_name", client_name);

    showLoading(`Analisando ${file.name}...`);
    try {
      const payload = await apiUpload("/api/audits/upload", fd);
      store.setAuditData(payload);
      await refreshWorkspaceLists();
      toast(`Snapshot #${payload.audit_id} salvo com sucesso!`, "ok");
      navigate("panorama");
    } catch (err) {
      toast(err.message, "err");
    } finally {
      hideLoading();
      if (fileInput) fileInput.value = "";
    }
  };

  fileInput?.addEventListener("change", (e) => handleFile(e.target.files?.[0]));
  ["dragenter", "dragover"].forEach((ev) =>
    dropzone?.addEventListener(ev, (e) => {
      e.preventDefault();
      dropzone.classList.add("dragover");
    })
  );
  ["dragleave", "drop"].forEach((ev) =>
    dropzone?.addEventListener(ev, (e) => {
      e.preventDefault();
      dropzone.classList.remove("dragover");
    })
  );
  dropzone?.addEventListener("drop", (e) => handleFile(e.dataTransfer?.files?.[0]));

  // Colar CLI
  document.getElementById("btnLoadCli")?.addEventListener("click", async () => {
    const raw_cli = document.getElementById("cliTextarea")?.value.trim();
    if (!raw_cli) return toast("Cole a saída da CLI antes de analisar.", "warn");
    const { client_id, client_name } = getSelectedClientTarget();

    showLoading("Analisando saída CLI e salvando no SQLite...");
    try {
      const payload = await apiPost("/api/audits/cli", { raw_cli, client_id, client_name });
      store.setAuditData(payload);
      await refreshWorkspaceLists();
      toast(`Snapshot #${payload.audit_id} criado a partir da CLI!`, "ok");
      navigate("panorama");
    } catch (err) {
      toast(err.message, "err");
    } finally {
      hideLoading();
    }
  });

  // REST API FortiGate (Read-Only)
  document.getElementById("btnLoadApi")?.addEventListener("click", async () => {
    const host = document.getElementById("apiHost")?.value.trim();
    const api_token = document.getElementById("apiToken")?.value.trim();
    if (!host || !api_token) return toast("Informe o IP/Host e o Token REST API.", "warn");
    const { client_id, client_name } = getSelectedClientTarget();

    showLoading(`Conectando via REST API RO em https://${host}...`);
    try {
      const payload = await apiPost("/api/audits/api", {
        host,
        port: Number(document.getElementById("apiPort")?.value) || 443,
        vdom: document.getElementById("apiVdom")?.value.trim() || "root",
        api_token,
        verify_ssl: Boolean(document.getElementById("apiVerifySsl")?.checked),
        client_id,
        client_name,
      });
      store.setAuditData(payload);
      await refreshWorkspaceLists();
      toast(`Snapshot #${payload.audit_id} coletado via REST API (${host})!`, "ok");
      navigate("panorama");
    } catch (err) {
      toast(err.message, "err");
    } finally {
      hideLoading();
    }
  });

  // Navegação da sidebar
  document.querySelectorAll("#mainNav .nav-item").forEach((btn) => {
    btn.addEventListener("click", () => navigate(btn.dataset.view));
  });

  // Dropdown de exportação rápida na topbar
  const dd = document.getElementById("exportDropdown");
  document.getElementById("btnExportMenu")?.addEventListener("click", (e) => {
    e.stopPropagation();
    dd?.classList.toggle("open");
  });
  document.addEventListener("click", () => dd?.classList.remove("open"));

  document.querySelectorAll("[data-export]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      dd?.classList.remove("open");
      const aid = store.getState().activeAuditId;
      if (!aid) return;
      const fmt = btn.dataset.export;
      showLoading(`Gerando arquivo (${fmt.toUpperCase()})...`);
      try {
        const { blob, filename } = await apiDownloadBlob(`/api/audits/${aid}/export/${fmt}`);
        triggerBlobDownload(blob, filename);
        toast(`Download iniciado: ${filename}`, "ok");
      } catch (err) {
        toast(err.message, "err");
      } finally {
        hideLoading();
      }
    });
  });
}

// ==================== BOOTSTRAP ====================
async function boot() {
  try {
    initTheme();
    initSidebarControls();
    store.subscribe(syncShellWithState);

    const health = await apiGet("/api/health");
    store.setState({ health });

    await refreshWorkspaceLists();
    const { audits } = store.getState();

    if (audits.length > 0) {
      const latest = await apiGet(`/api/audits/${audits[0].id}`);
      store.setAuditData(latest);
      navigate("panorama");
    } else {
      navigate("clients");
    }
    console.info("[FortiAudit v3] SPA modular inicializada com sucesso.");
  } catch (err) {
    console.error("[FortiAudit v3] Erro no bootstrap:", err);
    const dot = document.getElementById("healthDot");
    if (dot) dot.textContent = "🔴";
    toast(`Erro ao conectar ao backend local: ${err.message}`, "err", 6000);
    navigate("clients");
  }
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", boot);
} else {
  boot();
}
