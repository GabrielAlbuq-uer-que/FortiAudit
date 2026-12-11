// View: Inventário (Interfaces & VLANs, Shadow Rules, VIPs & Órfãos, VPNs IPsec) com notas de negócio editáveis

import { apiDelete, apiPatch } from "../core/api.js";
import { debounce, esc } from "../core/dom.js";
import { store } from "../core/store.js";
import { renderActiveView } from "../core/router.js";
import { toast } from "../components/toast.js";

const uiState = {
  tab: "interfaces",
};

export const inventoryView = {
  render(root, state) {
    const { audit_id, parsed, audit } = state.auditData;
    const shadows = audit.deep_insights.shadow_rules || [];
    const orphansSet = new Set((audit.deep_insights.orphan_vips || []).map((v) => v.name));

    let bodyHtml = "";
    if (uiState.tab === "interfaces") {
      const list = parsed.interfaces || [];
      bodyHtml = list.length
        ? `<div class="table-wrap"><table class="data-table">
            <thead><tr><th>Interface</th><th>Alias</th><th>Papel</th><th>VLAN</th><th>IP / CIDR</th><th>Allowaccess</th><th>Descrição de Negócio</th><th></th></tr></thead>
            <tbody>${list.map((i) => `
              <tr>
                <td><b>${esc(i.name)}</b> ${i.sdwan_member ? `<span class="badge badge-info">SD-WAN</span>` : ""}</td>
                <td>${esc(i.alias)}</td>
                <td><span class="badge badge-neutral">${esc((i.role || "").toUpperCase())}</span></td>
                <td>${esc(i.vlan_id || "—")}</td>
                <td><code>${esc(i.ip)}</code><br/><small>${esc(i.cidr)}</small></td>
                <td>${esc((i.allowaccess || []).join(", ") || "Nenhum")}</td>
                <td style="min-width:220px;">
                  <input class="input input-sm" data-inv-kind="interface" data-inv-key="${esc(i.name)}" value="${esc(i.business_note || "")}" placeholder="Ex.: Rede Corporativa / Link Claro..." />
                </td>
                <td>${i.overridden ? `<button class="btn btn-ghost btn-xs" data-restore-inv="interface::${esc(i.name)}" type="button" title="Restaurar">↩️</button>` : ""}</td>
              </tr>`).join("")}
            </tbody></table></div>`
        : `<p class="panel-sub">Nenhuma interface mapeada.</p>`;
    } else if (uiState.tab === "shadows") {
      bodyHtml = shadows.length
        ? `<div class="table-wrap"><table class="data-table">
            <thead><tr><th>Regra Sombreada</th><th>Coberta Por (Acima)</th><th>Motivo Técnico</th></tr></thead>
            <tbody>${shadows.map((s) => `
              <tr>
                <td><span class="badge badge-danger">#${s.shadowed_id}</span> <b>${esc(s.shadowed_name)}</b></td>
                <td><span class="badge badge-warn">#${s.shadowed_by_id}</span> <b>${esc(s.shadowed_by_name)}</b></td>
                <td>${esc(s.reason)}</td>
              </tr>`).join("")}
            </tbody></table></div>`
        : `<p style="color:var(--green);font-weight:600;">✅ Nenhuma Shadow Rule detectada.</p>`;
    } else if (uiState.tab === "vips") {
      const list = parsed.vips || [];
      bodyHtml = list.length
        ? `<div class="table-wrap"><table class="data-table">
            <thead><tr><th>VIP</th><th>Int. Ext.</th><th>IP Externo → Interno</th><th>Portas</th><th>Status</th><th>Descrição de Negócio</th><th></th></tr></thead>
            <tbody>${list.map((v) => `
              <tr>
                <td><b>${esc(v.name)}</b></td>
                <td>${esc(v.extintf)}</td>
                <td><code>${esc(v.extip)}</code> → <code>${esc(v.mappedip)}</code></td>
                <td>${v.portforward === "enable" ? `${esc(v.extport)} → ${esc(v.mappedport)}` : "NAT 1:1"}</td>
                <td>${orphansSet.has(v.name) ? `<span class="badge badge-warn">Órfão</span>` : `<span class="badge badge-ok">Em uso</span>`}</td>
                <td style="min-width:220px;">
                  <input class="input input-sm" data-inv-kind="vip" data-inv-key="${esc(v.name)}" value="${esc(v.business_note || "")}" placeholder="Ex.: Servidor ERP / Portal Web..." />
                </td>
                <td>${v.overridden ? `<button class="btn btn-ghost btn-xs" data-restore-inv="vip::${esc(v.name)}" type="button" title="Restaurar">↩️</button>` : ""}</td>
              </tr>`).join("")}
            </tbody></table></div>`
        : `<p class="panel-sub">Nenhum VIP configurado.</p>`;
    } else {
      const list = parsed.vpns_p1 || [];
      bodyHtml = list.length
        ? `<div class="table-wrap"><table class="data-table">
            <thead><tr><th>Túnel VPN</th><th>Interface</th><th>Remote GW</th><th>IKE</th><th>Proposal / DH</th><th>Descrição de Negócio</th><th></th></tr></thead>
            <tbody>${list.map((v) => `
              <tr>
                <td><b>${esc(v.name)}</b></td>
                <td>${esc(v.interface)}</td>
                <td><code>${esc(v.remote_gw)}</code></td>
                <td>IKEv${esc(v.ike_version)}</td>
                <td><code>${esc(v.proposal)}</code> (DH ${esc(v.dhgrp)})</td>
                <td style="min-width:220px;">
                  <input class="input input-sm" data-inv-kind="vpn" data-inv-key="${esc(v.name)}" value="${esc(v.business_note || "")}" placeholder="Ex.: Túnel Matriz ↔ Filial SP..." />
                </td>
                <td>${v.overridden ? `<button class="btn btn-ghost btn-xs" data-restore-inv="vpn::${esc(v.name)}" type="button" title="Restaurar">↩️</button>` : ""}</td>
              </tr>`).join("")}
            </tbody></table></div>`
        : `<p class="panel-sub">Nenhum túnel IPsec configurado.</p>`;
    }

    root.innerHTML = `
      <div class="panel-toolbar">
        <div>
          <h2 class="panel-title">Inventário Técnico & Anotações de Negócio</h2>
          <p class="panel-sub">Adicione descrições de negócio em interfaces, VLANs, VIPs e VPNs — salvas automaticamente no SQLite e exportadas no Excel.</p>
        </div>
      </div>

      <div class="pill-bar">
        <button class="pill-btn ${uiState.tab === "interfaces" ? "active" : ""}" data-inv-tab="interfaces" type="button">🌐 Interfaces & VLANs (${(parsed.interfaces || []).length})</button>
        <button class="pill-btn ${uiState.tab === "shadows" ? "active" : ""}" data-inv-tab="shadows" type="button">👻 Shadow Rules (${shadows.length})</button>
        <button class="pill-btn ${uiState.tab === "vips" ? "active" : ""}" data-inv-tab="vips" type="button">🎯 VIPs & Órfãos (${(parsed.vips || []).length})</button>
        <button class="pill-btn ${uiState.tab === "vpns" ? "active" : ""}" data-inv-tab="vpns" type="button">🔐 VPNs IPsec (${(parsed.vpns_p1 || []).length})</button>
      </div>

      <div class="card">${bodyHtml}</div>
    `;

    root.querySelectorAll("[data-inv-tab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        uiState.tab = btn.dataset.invTab;
        renderActiveView();
      });
    });

    const saveNote = debounce(async (kind, key, note) => {
      try {
        const updated = await apiPatch(`/api/audits/${audit_id}/inventory/${kind}/${encodeURIComponent(key)}`, {
          business_note: note,
        });
        store.setAuditData(updated);
        toast(`Nota salva para ${key}.`, "ok", 1800);
      } catch (err) {
        toast(err.message, "err");
      }
    }, 500);

    root.querySelectorAll("[data-inv-kind]").forEach((inp) => {
      inp.addEventListener("input", () => {
        saveNote(inp.dataset.invKind, inp.dataset.invKey, inp.value);
      });
    });

    root.querySelectorAll("[data-restore-inv]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const [kind, ...rest] = btn.dataset.restoreInv.split("::");
        const key = rest.join("::");
        try {
          const updated = await apiDelete(`/api/audits/${audit_id}/overrides/${kind}/${encodeURIComponent(key)}`);
          store.setAuditData(updated);
          toast(`Anotação de ${key} removida.`, "info");
          renderActiveView();
        } catch (err) {
          toast(err.message, "err");
        }
      });
    });
  },
};
