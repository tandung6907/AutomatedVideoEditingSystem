/**
 * Shared pure UI formatting & escaping utilities for Framemint Frontend.
 */
(function (global) {
  "use strict";

  function escapeHtml(value) {
    return String(value ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function formatBytes(bytes) {
    const num = Number(bytes || 0);
    if (num < 1024) return `${num} B`;
    if (num < 1024 * 1024) return `${(num / 1024).toFixed(1)} KB`;
    return `${(num / (1024 * 1024)).toFixed(1)} MB`;
  }

  function formatTime(sec) {
    const s = Math.max(0, Number(sec || 0));
    const mins = Math.floor(s / 60);
    const rem = (s % 60).toFixed(1).padStart(4, "0");
    return `${String(mins).padStart(2, "0")}:${rem}`;
  }

  function formatClockShort(sec) {
    const s = Math.max(0, Math.floor(Number(sec || 0)));
    const mins = Math.floor(s / 60);
    const rem = s % 60;
    return `${String(mins).padStart(2, "0")}:${String(rem).padStart(2, "0")}`;
  }

  global.FramemintUtils = {
    escapeHtml,
    formatBytes,
    formatTime,
    formatClockShort,
  };
})(typeof window !== "undefined" ? window : globalThis);
