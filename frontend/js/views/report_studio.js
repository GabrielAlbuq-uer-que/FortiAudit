// View: Estúdio de Relatórios & Slides (ligar/desligar seções e slides + downloads consolidados)

import { apiDelete, apiDownloadBlob, apiPatch } from "../core/api.js";
import { esc, triggerBlobDownload } from "../core/dom.js";
import { store } from "../core/store.js";
import { renderActiveView } from "../core/router.js";
import { hideLoading, showLoading, toast } from "../components/toast.js";

const REPORT_SECTIONS = [
  { key: "identification", title: "1. Identificação & Ciclo de Vida", desc: "Modelo, serial, firmware, branch EoS e totais" },
  { key: "summary", title: "2. Resumo Executivo & Parecer", desc: "Texto executivo (Ollama/manual) e observações" },
  { key: "criteria", title: "3. Critérios CIS FortiGate", desc: "Tabela ponderada com overrides e justificativas" },
  { key: "topology", title: "4. Topologia Lógica (PNG)", desc: "Diagrama com rótulos personalizados" },
  { key: "inter_vlan", title: "4.1 Matriz Inter-VLAN", desc: "Tabela de fluxos permitidos entre VLANs" },
  { key: "findings", title: "5. Melhorias & Comandos CLI", desc: "Achados ativos, manuais e prazos 30/60/90d" },
  { key: "interfaces_sheet", title: "Excel: Aba Interfaces & VLANs", desc: "Inclui descrições de negócio salvas no Inventário" },
  { key: "policies_sheet", title: "Excel: Aba Políticas de Firewall", desc: "Base completa das políticas do FortiGate" },
];

const SLIDES_CATALOG = [
  { id: 1, title: "Slide 1 — Capa Executiva", desc: "Título, cliente, logo, equipamento e selo CIS" },
  { id: 2, title: "Slide 2 — Resumo Executivo & Score", desc: "Donut CIS, diagnóstico e grade 2×3 de KPIs" },
  { id: 3, title: "Slide 3 — Aderência por Pilar", desc: "Gráfico de barras por pilar + tabela CIS" },
  { id: 4, title: "Slide 4 — Topologia Lógica", desc: "Diagrama PNG + cards de borda/VLAN/VIP/VPN" },
  { id: 5, title: "Slide 5 — Firmware (EoS) & CVEs", desc: "Banner de risco + tabela com triagem de CVEs" },
  { id: 6, title: "Slide 6 — Postura das Regras", desc: "KPIs Top-Down + Top 6 pares de interfaces" },
  { id: 7, title: "Slide 7 — Riscos Prioritários", desc: "Principais pontos de atenção em visão de negócio" },
  { id: 8, title: "Slide 8 — Plano 30/60/90 Dias", desc: "Roadmap priorizado ou parecer do analista" },
];

export const reportStudioView = {
  render(root, state) {
    const { audit_id, export_config, meta } = state.auditData;
    const sections = export_config.sections || {};
    const slidesSet = new Set(export_config.slides || [1, 2, 3, 4, 5, 6, 7, 8]);
    const caps = state.health?.capabilities || {};

    root.innerHTML = `
      <div class="panel-toolbar">
        <div>
          <h2 class="panel-title">Estúdio de Relatórios & Slides</h2>
          <p class="panel-sub">Escolha exatamente quais seções incluir nos relatórios (PDF/DOCX/XLSX) e quais slides compõem a apresentação PowerPoint (<code>.pptx</code>).</p>
        </div>
        ${export_config.overridden ? `<button id="btnResetStudio" class="btn btn-ghost btn-sm" type="button">↩️ Restaurar Padrão</button>` : ""}
      </div>

      <div class="card">
        <h3 style="margin:0 0 10px;font-size:15px;">📑 Seções dos Relatórios (PDF, Word .docx & Excel .xlsx)</h3>
        <div class="studio-check-grid">
          ${REPORT_SECTIONS.map((s) => `
            <label class="studio-toggle">
              <input type="checkbox" data-sec-key="${s.key}" ${sections[s.key] !== false ? "checked" : ""} />
              <div>
                <strong>${esc(s.title)}</strong>
                <small>${esc(s.desc)}</small>
              </div>
            </label>
          `).join("")}
        </div>
      </div>

      <div class="card">
        <h3 style="margin:0 0 10px;font-size:15px;">📽️ Slides da Apresentação PowerPoint (.pptx) — ${slidesSet.size} de 8 selecionados</h3>
        <div class="studio-check-grid">
          ${SLIDES_CATALOG.map((sl) => `
            <label class="studio-toggle">
              <input type="checkbox" data-slide-id="${sl.id}" ${slidesSet.has(sl.id) ? "checked" : ""} />
              <div>
                <strong>${esc(sl.title)}</strong>
                <small>${esc(sl.desc)}</small>
              </div>
            </label>
          `).join("")}
        </div>
      </div>

      <div class="card">
        <h3 style="margin:0 0 12px;font-size:15px;">📥 Downloads Consolidados (com todas as edições aplicadas)</h3>
        <div class="export-cards-grid">
          <div class="export-card">
            <div><b>📕 Relatório Técnico (.pdf)</b><p class="panel-sub">ReportLab com Score CIS, Topologia e CLI</p></div>
            <button class="btn btn-primary btn-sm" data-dl-fmt="pdf" type="button">Baixar PDF</button>
          </div>
          <div class="export-card">
            <div><b>📘 Relatório Editável (.docx)</b><p class="panel-sub">Microsoft Word formatado com tabelas e matriz</p></div>
            <button class="btn btn-primary btn-sm" data-dl-fmt="docx" type="button">Baixar Word</button>
          </div>
          <div class="export-card">
            <div><b>📊 Planilha Completa (.xlsx)</b><p class="panel-sub">Abas filtráveis de CIS, Achados, Inventário e Regras</p></div>
            <button class="btn btn-primary btn-sm" data-dl-fmt="xlsx" type="button">Baixar Excel</button>
          </div>
          <div class="export-card">
            <div><b>📽️ Apresentação Slides (.pptx)</b><p class="panel-sub">Deck 16:9 executivo (${slidesSet.size} slides)</p></div>
            <button class="btn btn-primary btn-sm" data-dl-fmt="pptx" ${caps.pptx === false ? "disabled" : ""} type="button">Baixar Slides</button>
          </div>
          <div class="export-card">
            <div><b>📋 Panorama Executivo (.pdf)</b><p class="panel-sub">Visão executiva 1 página (WeasyPrint)</p></div>
            <button class="btn btn-secondary btn-sm" data-dl-fmt="panorama_pdf" ${caps.weasyprint === false ? "disabled" : ""} type="button">Baixar Panorama PDF</button>
          </div>
          <div class="export-card">
            <div><b>🌐 Panorama Executivo (.html)</b><p class="panel-sub">HTML autossuficiente para navegador</p></div>
            <button class="btn btn-secondary btn-sm" data-dl-fmt="panorama_html" type="button">Baixar HTML</button>
          </div>
          <div class="export-card">
            <div><b>🧱 Relação de Regras (.pdf)</b><p class="panel-sub">Políticas Top-Down com descrições e tags</p></div>
            <button class="btn btn-secondary btn-sm" data-dl-rules="pdf" type="button">Baixar Regras PDF</button>
          </div>
          <div class="export-card">
            <div><b>📊 Relação de Regras (.xlsx)</b><p class="panel-sub">Planilha Top-Down com responsáveis e hits</p></div>
            <button class="btn btn-secondary btn-sm" data-dl-rules="xlsx" type="button">Baixar Regras Excel</button>
          </div>
        </div>
      </div>
    `;

    const persistStudioConfig = async () => {
      const nextSections = {};
      root.querySelectorAll("[data-sec-key]").forEach((chk) => {
        nextSections[chk.dataset.secKey] = chk.checked;
      });
      const nextSlides = [];
      root.querySelectorAll("[data-slide-id]").forEach((chk) => {
        if (chk.checked) nextSlides.push(Number(chk.dataset.slideId));
      });
      if (!nextSlides.length) {
        toast("Mantenha pelo menos 1 slide selecionado.", "warn");
        return renderActiveView();
      }
      try {
        const updated = await apiPatch(`/api/audits/${audit_id}/export-config`, {
          sections: nextSections,
          slides: nextSlides,
        });
        store.setAuditData(updated);
        toast("Configuração do Estúdio salva!", "ok", 1800);
        renderActiveView();
      } catch (err) {
        toast(err.message, "err");
      }
    };

    root.querySelectorAll("[data-sec-key], [data-slide-id]").forEach((chk) => {
      chk.addEventListener("change", persistStudioConfig);
    });

    root.querySelector("#btnResetStudio")?.addEventListener("click", async () => {
      try {
        const updated = await apiDelete(`/api/audits/${audit_id}/overrides/export_config/config`);
        store.setAuditData(updated);
        toast("Estúdio restaurado para todas as seções e slides.", "info");
        renderActiveView();
      } catch (err) {
        toast(err.message, "err");
      }
    });

    root.querySelectorAll("[data-dl-fmt]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const fmt = btn.dataset.dlFmt;
        showLoading(`Gerando arquivo (${fmt.toUpperCase()})...`);
        try {
          const { blob, filename } = await apiDownloadBlob(`/api/audits/${audit_id}/export/${fmt}`);
          triggerBlobDownload(blob, filename);
          toast(`Download iniciado: ${filename}`, "ok");
        } catch (err) {
          toast(err.message, "err");
        } finally {
          hideLoading();
        }
      });
    });

    root.querySelectorAll("[data-dl-rules]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const fmt = btn.dataset.dlRules;
        showLoading(`Gerando Relação de Regras (${fmt.toUpperCase()})...`);
        try {
          const { blob, filename } = await apiDownloadBlob(`/api/audits/${audit_id}/export/rules/${fmt}`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              doc_title: export_config.rules_doc_title,
              doc_notes: export_config.rules_doc_notes,
              footer_txt: meta.footer,
              view_mode: export_config.rules_view_mode || "cards",
            }),
          });
          triggerBlobDownload(blob, filename);
          toast(`Download iniciado: ${filename}`, "ok");
        } catch (err) {
          toast(err.message, "err");
        } finally {
          hideLoading();
        }
      });
    });
  },
};
