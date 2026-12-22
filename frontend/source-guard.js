/* Framemint Web Source Deterrence Guard (active when PROTECT_WEB_SOURCE=true) */
(function () {
  "use strict";
  const bootstrap = window.__PY_BOOTSTRAP__ || {};
  if (!bootstrap.protect_web_source) {
    return;
  }

  function isEditableTarget(el) {
    if (!el || typeof el.closest !== "function") return false;
    return Boolean(el.closest('input, textarea, select, [contenteditable="true"]'));
  }

  function applyBodyClass() {
    if (document.body) {
      document.body.classList.add("source-protected");
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", applyBodyClass, { once: true });
  } else {
    applyBodyClass();
  }

  // Block right-click context menu outside text inputs
  document.addEventListener(
    "contextmenu",
    function (ev) {
      if (isEditableTarget(ev.target)) return;
      ev.preventDefault();
    },
    true
  );

  // Block common DevTools & view-source shortcuts while keeping editor shortcuts (Ctrl+S/D/Z/Y)
  document.addEventListener(
    "keydown",
    function (ev) {
      const key = String(ev.key || "").toLowerCase();
      const ctrlOrMeta = Boolean(ev.ctrlKey || ev.metaKey);

      if (key === "f12") {
        ev.preventDefault();
        ev.stopPropagation();
        return false;
      }

      if (ctrlOrMeta && ev.shiftKey && (key === "i" || key === "j" || key === "c" || key === "k")) {
        ev.preventDefault();
        ev.stopPropagation();
        return false;
      }

      if (ctrlOrMeta && ev.altKey && (key === "i" || key === "j" || key === "u")) {
        ev.preventDefault();
        ev.stopPropagation();
        return false;
      }

      if (ctrlOrMeta && !ev.shiftKey && !ev.altKey && key === "u") {
        ev.preventDefault();
        ev.stopPropagation();
        return false;
      }
      return undefined;
    },
    true
  );

  // Prevent dragging non-timeline images/UI while preserving timeline clip dragging
  document.addEventListener(
    "dragstart",
    function (ev) {
      const target = ev.target;
      if (target && typeof target.closest === "function") {
        if (target.closest('.tl-clip[draggable="true"], .timeline-clip[draggable="true"], [draggable="true"]')) {
          return;
        }
      }
      if (!isEditableTarget(target)) {
        ev.preventDefault();
      }
    },
    true
  );

  // Light heuristic overlay when DevTools appears docked to the window
  let overlayEl = null;
  function ensureOverlay() {
    if (overlayEl) return overlayEl;
    if (!document.body) return null;
    overlayEl = document.createElement("div");
    overlayEl.id = "source-guard-overlay";
    overlayEl.setAttribute("aria-hidden", "true");
    overlayEl.innerHTML =
      '<div class="source-guard-card">' +
      "<strong>Chế độ bảo vệ giao diện</strong>" +
      "<p>Vui lòng đóng công cụ kiểm tra mã nguồn (DevTools) để tiếp tục chỉnh sửa video.</p>" +
      "</div>";
    document.body.appendChild(overlayEl);
    return overlayEl;
  }

  function checkDevToolsDocked() {
    const widthDiff = Math.abs((window.outerWidth || 0) - (window.innerWidth || 0));
    const heightDiff = Math.abs((window.outerHeight || 0) - (window.innerHeight || 0));
    const suspected = (window.outerWidth > 0 && window.innerWidth > 0) && (widthDiff > 200 || heightDiff > 200);
    const el = ensureOverlay();
    if (!el) return;
    if (suspected) {
      el.classList.add("visible");
      el.setAttribute("aria-hidden", "false");
    } else {
      el.classList.remove("visible");
      el.setAttribute("aria-hidden", "true");
    }
  }

  window.setInterval(checkDevToolsDocked, 1500);
})();
