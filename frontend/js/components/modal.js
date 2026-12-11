// Modal reutilizável para formulários, edições CIS e Comparativo (Diff)

import { esc } from "../core/dom.js";

export function openModal({ title, bodyHtml, footerHtml = "", large = false, onMount = null }) {
  const root = document.getElementById("modalRoot");
  if (!root) return;

  root.innerHTML = `
    <div class="backdrop" id="activeModalBackdrop">
      <div class="modal-box ${large ? "modal-lg" : ""}" role="dialog" aria-modal="true">
        <div class="modal-head">
          <h3>${esc(title)}</h3>
          <button id="btnCloseModal" class="btn btn-ghost btn-xs" type="button" aria-label="Fechar">✕</button>
        </div>
        <div class="modal-body" id="activeModalBody">${bodyHtml}</div>
        ${footerHtml ? `<div class="modal-foot" id="activeModalFoot">${footerHtml}</div>` : ""}
      </div>
    </div>
  `;

  const close = () => {
    root.innerHTML = "";
  };

  document.getElementById("btnCloseModal")?.addEventListener("click", close);
  document.getElementById("activeModalBackdrop")?.addEventListener("click", (e) => {
    if (e.target.id === "activeModalBackdrop") close();
  });

  if (typeof onMount === "function") {
    onMount({
      close,
      bodyEl: document.getElementById("activeModalBody"),
      footEl: document.getElementById("activeModalFoot"),
    });
  }
  return { close };
}

export function closeModal() {
  const root = document.getElementById("modalRoot");
  if (root) root.innerHTML = "";
}
