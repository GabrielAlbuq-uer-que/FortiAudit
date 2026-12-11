// View: Panorama Executivo com edição pontual direta + Ollama local + Preview ao vivo

import { apiDelete, apiDownloadBlob, apiPatch, apiPost } from "../core/api.js";
import { esc, triggerBlobDownload } from "../core/dom.js";
import { store } from "../core/store.js";
import { renderActiveView } from "../core/router.js";
import { hideLoading, showLoading, toast } from "../components/toast.js";

export const panoramaView = {
  render(root, state) {
    const data = state.auditData;
    const { meta, audit_id } = data;
    let draftLogo = meta.logo_b64 || "";

    root.innerHTML = `
      <div class="panel-toolbar">
        <div>
          <h2 class="panel-title">Panorama Executivo</h2>
          <p class="panel-sub">Edite título, resumo executivo (ou gere via Ollama local), observações, rodapé e logo — todas as alterações propagam imediatamente para PDF, DOCX, PPTX e Panorama.</p>
        </div>
        <div class="btn-group">
          <button id="btnPanPdf" class="btn btn-primary btn-sm" type="button">📕 Baixar Panorama (.pdf)</button>
          <button id="btnPanHtml" class="btn btn-secondary btn-sm" type="button">🌐 Baixar HTML</button>
        </div>
      </div>

      <div class="panorama-grid">
        <div class="card">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">
            <h3 style="margin:0;font-size:15px;">✏️ Edição Direta</h3>
            ${meta.overridden ? `<button id="btnRestoreMeta" class="btn btn-ghost btn-xs" type="button" title="Restaurar padrão do cliente/firewall">↩️ Restaurar Padrão</button>` : `<span class="badge badge-neutral">Padrão</span>`}
          </div>

          <div class="field-group">
            <label class="field-label">Nome Exibido do Cliente</label>
            <input id="panClientDisplay" class="input input-sm" type="text" value="${esc(meta.client_display)}" />
          </div>

          <div class="field-group">
            <label class="field-label">Título do Panorama / Capa dos Slides</label>
            <input id="panTitle" class="input input-sm" type="text" value="${esc(meta.title)}" />
          </div>

          <div class="field-group">
            <div style="display:flex;justify-content:space-between;align-items:center;">
              <label class="field-label">Resumo Executivo</label>
              <div style="display:flex;gap:4px;align-items:center;">
                <input id="panOllamaModel" class="input input-sm" style="width:118px;padding:3px 7px;font-size:11.5px;" type="text" value="qwen2.5:3b" title="Modelo Ollama local" />
                <button id="btnPanOllama" class="btn btn-secondary btn-xs" type="button">🤖 Gerar via Ollama</button>
              </div>
            </div>
            <textarea id="panSummary" class="textarea" rows="5">${esc(meta.summary)}</textarea>
          </div>

          <div class="field-group">
            <label class="field-label">Observações / Parecer do Analista</label>
            <textarea id="panNotes" class="textarea" rows="4" placeholder="Recomendações adicionais, janelas de mudança, contexto do cliente...">${esc(meta.notes)}</textarea>
          </div>

          <div class="field-group">
            <label class="field-label">Rodapé</label>
            <input id="panFooter" class="input input-sm" type="text" value="${esc(meta.footer)}" />
          </div>

          <div class="field-group">
            <label class="field-label">Logo desta Auditoria</label>
            <div class="btn-group">
              <input id="panLogoInput" class="input input-sm" type="file" accept="image/*" style="max-width:220px;" />
              <button id="btnPanClearLogo" class="btn btn-ghost btn-xs" type="button">Limpar</button>
            </div>
            <div id="panLogoPreviewWrap" class="${draftLogo ? "" : "hidden"}" style="margin-top:6px;">
              <img id="panLogoPreview" src="${esc(draftLogo)}" style="max-height:50px;background:#fff;padding:4px;border-radius:6px;border:1px solid var(--border);" />
            </div>
          </div>

          <button id="btnSaveMeta" class="btn btn-primary btn-full" type="button">💾 Salvar & Atualizar Preview</button>
        </div>

        <div class="panorama-frame-wrap">
          <iframe id="panoramaFrame" title="Preview Panorama Executivo" class="panorama-frame"></iframe>
        </div>
      </div>
    `;

    const frame = root.querySelector("#panoramaFrame");
    frame.srcdoc = data.panorama_html || "";

    root.querySelector("#panLogoInput")?.addEventListener("change", (e) => {
      const file = e.target.files?.[0];
      if (!file) return;
      const reader = new FileReader();
      reader.onload = () => {
        draftLogo = String(reader.result || "");
        root.querySelector("#panLogoPreview").src = draftLogo;
        root.querySelector("#panLogoPreviewWrap").classList.remove("hidden");
      };
      reader.readAsDataURL(file);
    });

    root.querySelector("#btnPanClearLogo")?.addEventListener("click", () => {
      draftLogo = "";
      root.querySelector("#panLogoPreview").src = "";
      root.querySelector("#panLogoPreviewWrap").classList.add("hidden");
    });

    root.querySelector("#btnSaveMeta")?.addEventListener("click", async () => {
      showLoading("Salvando personalizações do Panorama...");
      try {
        const updated = await apiPatch(`/api/audits/${audit_id}/meta`, {
          client_display: root.querySelector("#panClientDisplay").value.trim(),
          title: root.querySelector("#panTitle").value.trim(),
          summary: root.querySelector("#panSummary").value,
          notes: root.querySelector("#panNotes").value,
          footer: root.querySelector("#panFooter").value.trim(),
          logo_b64: draftLogo,
        });
        store.setAuditData(updated);
        toast("Panorama e metadados atualizados!", "ok");
        renderActiveView();
      } catch (err) {
        toast(err.message, "err");
      } finally {
        hideLoading();
      }
    });

    root.querySelector("#btnRestoreMeta")?.addEventListener("click", async () => {
      try {
        const updated = await apiDelete(`/api/audits/${audit_id}/overrides/meta/global`);
        store.setAuditData(updated);
        toast("Metadados restaurados para o padrão original.", "info");
        renderActiveView();
      } catch (err) {
        toast(err.message, "err");
      }
    });

    root.querySelector("#btnPanOllama")?.addEventListener("click", async () => {
      const model = root.querySelector("#panOllamaModel").value.trim() || "qwen2.5:3b";
      showLoading(`Consultando Ollama local (${model})...`);
      try {
        const res = await apiPost(`/api/audits/${audit_id}/ai/summary`, {
          model,
          base_url: "http://localhost:11434",
          save_to_meta: true,
        });
        if (res.audit) store.setAuditData(res.audit);
        toast("Resumo executivo gerado via Ollama e salvo!", "ok");
        renderActiveView();
      } catch (err) {
        toast(err.message, "err");
      } finally {
        hideLoading();
      }
    });

    const downloadFmt = async (fmt) => {
      showLoading(`Gerando ${fmt.toUpperCase()}...`);
      try {
        const { blob, filename } = await apiDownloadBlob(`/api/audits/${audit_id}/export/${fmt}`);
        triggerBlobDownload(blob, filename);
        toast(`Download iniciado: ${filename}`, "ok");
      } catch (err) {
        toast(err.message, "err");
      } finally {
        hideLoading();
      }
    };
    root.querySelector("#btnPanPdf")?.addEventListener("click", () => downloadFmt("panorama_pdf"));
    root.querySelector("#btnPanHtml")?.addEventListener("click", () => downloadFmt("panorama_html"));
  },
};
