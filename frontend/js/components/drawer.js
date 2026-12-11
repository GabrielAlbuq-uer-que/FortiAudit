// Slide-over Drawer reutilizável para edições detalhadas

import { esc } from "../core/dom.js";

export function openDrawer({ title, bodyHtml, footerHtml = "", onMount = null }) {
  const root = document.getElementById("drawerRoot");
  if (!root) return;

  root.innerHTML = `
    <div class="drawer-backdrop" id="activeDrawerBackdrop">
      <aside class="drawer-panel" role="dialog" aria-modal="true">
        <div class="drawer-head">
          <h3>${esc(title)}</h3>
          <button id="btnCloseDrawer" class="btn btn-ghost btn-xs" type="button" aria-label="Fechar">✕</button>
        </div>
        <div class="drawer-body" id="activeDrawerBody">${bodyHtml}</div>
        ${footerHtml ? `<div class="drawer-foot" id="activeDrawerFoot">${footerHtml}</div>` : ""}
      </aside>
    </div>
  `;

  const close = () => {
    root.innerHTML = "";
  };

  document.getElementById("btnCloseDrawer")?.addEventListener("click", close);
  document.getElementById("activeDrawerBackdrop")?.addEventListener("click", (e) => {
    if (e.target.id === "activeDrawerBackdrop") close();
  });

  if (typeof onMount === "function") {
    onMount({
      close,
      bodyEl: document.getElementById("activeDrawerBody"),
      footEl: document.getElementById("activeDrawerFoot"),
    });
  }
  return { close };
}

export function closeDrawer() {
  const root = document.getElementById("drawerRoot");
  if (root) root.innerHTML = "";
}
