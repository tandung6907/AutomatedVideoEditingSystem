/**
 * Frontend controller connecting index.html to the Python FastAPI Backend.
 */

const DEFAULT_API_BASE =
  window.location.protocol === "file:" ? "http://127.0.0.1:8000" : window.location.origin;

let apiBaseUrl = localStorage.getItem("video_ai_editor_api_url") || DEFAULT_API_BASE;

const els = {
  apiBaseInput: document.getElementById("api-base-url"),
  btnApplyUrl: document.getElementById("btn-apply-url"),
  btnRefreshHealth: document.getElementById("btn-refresh-health"),
  connectionPill: document.getElementById("connection-pill"),
  connectionText: document.getElementById("connection-text"),
  latencyBadge: document.getElementById("latency-badge"),
  metaStatus: document.getElementById("meta-status"),
  metaPython: document.getElementById("meta-python"),
  metaPlatform: document.getElementById("meta-platform"),
  metaProfilesCount: document.getElementById("meta-profiles-count"),
  metaWorkspace: document.getElementById("meta-workspace"),
  metaServerTime: document.getElementById("meta-server-time"),
  pingForm: document.getElementById("ping-form"),
  pingMessage: document.getElementById("ping-message"),
  pingOutput: document.getElementById("ping-output"),
  exportDirForm: document.getElementById("export-dir-form"),
  exportDirInput: document.getElementById("export-dir-input"),
  exportExistsBadge: document.getElementById("export-exists-badge"),
  exportWritableBadge: document.getElementById("export-writable-badge"),
  exportSourceBadge: document.getElementById("export-source-badge"),
  btnTestExport: document.getElementById("btn-test-export"),
  exportLog: document.getElementById("export-log"),
  btnReloadProfiles: document.getElementById("btn-reload-profiles"),
  profilesList: document.getElementById("profiles-list"),
  profileDetailOutput: document.getElementById("profile-detail-output"),
  modulesList: document.getElementById("modules-list"),
  mcpToolsTags: document.getElementById("mcp-tools-tags"),
};

function buildUrl(path) {
  return `${apiBaseUrl.replace(/\/+$/, "")}${path}`;
}

async function apiFetch(path, options = {}) {
  const response = await fetch(buildUrl(path), {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.detail || `HTTP ${response.status}`);
  }
  return data;
}

function setConnectionState(state, message, latencyMs = null) {
  els.connectionPill.dataset.state = state;
  els.connectionText.textContent = message;
  els.latencyBadge.textContent = latencyMs !== null ? `${latencyMs} ms` : "-- ms";
}

async function checkHealth() {
  const startedAt = performance.now();
  setConnectionState("checking", "Đang kiểm tra kết nối BE...");
  try {
    const data = await apiFetch("/api/health");
    const elapsed = Math.round(performance.now() - startedAt);
    setConnectionState("connected", "Đã kết nối Python Backend", elapsed);

    els.metaStatus.textContent = `${data.status.toUpperCase()} (${data.service})`;
    els.metaPython.textContent = data.python_version;
    els.metaPlatform.textContent = data.platform;
    els.metaProfilesCount.textContent = String(data.profiles_count);
    els.metaWorkspace.textContent = data.workspace_dir;
    els.metaServerTime.textContent = data.server_time;
    return true;
  } catch (err) {
    setConnectionState("error", "Mất kết nối Backend");
    els.metaStatus.textContent = `Lỗi: ${err.message}`;
    return false;
  }
}

async function sendPing(event) {
  event.preventDefault();
  const message = els.pingMessage.value.trim();
  if (!message) return;

  els.pingOutput.textContent = "Đang gửi request tới Python Backend...";
  try {
    const data = await apiFetch("/api/ping", {
      method: "POST",
      body: JSON.stringify({
        message,
        client_time: new Date().toISOString(),
      }),
    });
    els.pingOutput.textContent = JSON.stringify(data, null, 2);
  } catch (err) {
    els.pingOutput.textContent = `Lỗi kết nối BE: ${err.message}`;
  }
}

function renderExportConfig(data) {
  els.exportDirInput.value = data.export_dir;
  els.exportExistsBadge.textContent = `Tồn tại: ${data.exists ? "Có" : "Chưa"}`;
  els.exportExistsBadge.className = `badge ${data.exists ? "ok" : "err"}`;

  els.exportWritableBadge.textContent = `Quyền ghi: ${data.writable ? "OK" : "Không"}`;
  els.exportWritableBadge.className = `badge ${data.writable ? "ok" : "err"}`;

  els.exportSourceBadge.textContent = `Nguồn: ${data.source}`;
}

async function loadExportConfig() {
  try {
    const data = await apiFetch("/api/config/export-dir");
    renderExportConfig(data);
    els.exportLog.textContent = JSON.stringify(data, null, 2);
  } catch (err) {
    els.exportLog.textContent = `Không đọc được cấu hình Auto-Export: ${err.message}`;
  }
}

async function saveExportDir(event) {
  event.preventDefault();
  const exportDir = els.exportDirInput.value.trim();
  if (!exportDir) return;

  try {
    const data = await apiFetch("/api/config/export-dir", {
      method: "POST",
      body: JSON.stringify({ export_dir: exportDir, create_if_missing: true }),
    });
    renderExportConfig(data);
    els.exportLog.textContent = `Đã lưu thư mục Auto-Export thành công:\n${JSON.stringify(data, null, 2)}`;
  } catch (err) {
    els.exportLog.textContent = `Lỗi cấu hình thư mục: ${err.message}`;
  }
}

async function testWriteExportFile() {
  els.exportLog.textContent = "Đang ghi file kiểm chứng vào thư mục máy tính...";
  try {
    const data = await apiFetch("/api/export/test", { method: "POST" });
    els.exportLog.textContent = `Ghi file thành công về máy tính!\n${JSON.stringify(data, null, 2)}`;
  } catch (err) {
    els.exportLog.textContent = `Lỗi ghi file về máy: ${err.message}`;
  }
}

async function loadProfileDetail(profileName, clickedEl) {
  document.querySelectorAll(".profile-item").forEach((el) => el.classList.remove("active"));
  if (clickedEl) clickedEl.classList.add("active");
  els.profileDetailOutput.textContent = `Đang tải chi tiết profile '${profileName}'...`;
  try {
    const data = await apiFetch(`/api/profiles/${encodeURIComponent(profileName)}`);
    els.profileDetailOutput.textContent = JSON.stringify(data, null, 2);
  } catch (err) {
    els.profileDetailOutput.textContent = `Lỗi tải profile: ${err.message}`;
  }
}

async function loadProfiles() {
  els.profilesList.innerHTML = `<p class="muted">Đang tải Editing Profiles...</p>`;
  try {
    const data = await apiFetch("/api/profiles");
    if (!data.profiles || data.profiles.length === 0) {
      els.profilesList.innerHTML = `<p class="muted">Chưa có profile nào trong thư mục profiles/.</p>`;
      return;
    }

    els.profilesList.innerHTML = "";
    data.profiles.forEach((p, idx) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "profile-item";
      btn.innerHTML = `
        <div class="p-title">${p.display_name} <code>(${p.profile_name})</code></div>
        <div class="p-sub">Tỷ lệ mặc định: ${p.default_aspect_ratio} • Trạng thái 5 file: ${p.files_complete ? "Đủ" : "Thiếu"}</div>
      `;
      btn.addEventListener("click", () => loadProfileDetail(p.profile_name, btn));
      els.profilesList.appendChild(btn);
      if (idx === 0) {
        loadProfileDetail(p.profile_name, btn);
      }
    });
  } catch (err) {
    els.profilesList.innerHTML = `<p class="muted">Lỗi nạp profiles: ${err.message}</p>`;
  }
}

async function loadArchitecture() {
  try {
    const data = await apiFetch("/api/system/architecture");
    els.modulesList.innerHTML = "";
    (data.modules || []).forEach((mod) => {
      const row = document.createElement("div");
      row.className = "module-row";
      const isReady = mod.status === "ready";
      row.innerHTML = `
        <div>
          <div class="module-path">${mod.path}</div>
          <div class="muted">${mod.purpose}</div>
        </div>
        <span class="module-phase ${isReady ? "ready" : ""}">${mod.phase} (${mod.status})</span>
      `;
      els.modulesList.appendChild(row);
    });

    els.mcpToolsTags.innerHTML = "";
    (data.mcp_tools || []).forEach((toolName) => {
      const tag = document.createElement("span");
      tag.className = "tag";
      tag.textContent = toolName;
      els.mcpToolsTags.appendChild(tag);
    });
  } catch (err) {
    els.modulesList.innerHTML = `<p class="muted">Không tải được thông tin kiến trúc: ${err.message}</p>`;
  }
}

async function refreshAll() {
  const ok = await checkHealth();
  if (ok) {
    await Promise.all([loadExportConfig(), loadProfiles(), loadArchitecture()]);
  }
}

function init() {
  els.apiBaseInput.value = apiBaseUrl;

  els.btnApplyUrl.addEventListener("click", () => {
    const nextUrl = els.apiBaseInput.value.trim();
    if (!nextUrl) return;
    apiBaseUrl = nextUrl;
    localStorage.setItem("video_ai_editor_api_url", apiBaseUrl);
    refreshAll();
  });

  els.btnRefreshHealth.addEventListener("click", refreshAll);
  els.pingForm.addEventListener("submit", sendPing);
  els.exportDirForm.addEventListener("submit", saveExportDir);
  els.btnTestExport.addEventListener("click", testWriteExportFile);
  els.btnReloadProfiles.addEventListener("click", loadProfiles);

  refreshAll();
}

document.addEventListener("DOMContentLoaded", init);
