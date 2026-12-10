/**
 * Frontend controller for Register-First Auth, JWT Session, RBAC Dashboard, and Live Python API.
 */

const STORAGE_API_KEY = "video_ai_editor_api_url";
const STORAGE_TOKEN_KEY = "video_ai_editor_jwt";
const FALLBACK_BACKEND_URL = "http://127.0.0.1:8000";

const bootstrapData =
  typeof window !== "undefined" && window.__PY_BOOTSTRAP__ ? window.__PY_BOOTSTRAP__ : null;

let apiBaseUrl = bootstrapData
  ? window.location.origin
  : localStorage.getItem(STORAGE_API_KEY) || FALLBACK_BACKEND_URL;

let authToken = localStorage.getItem(STORAGE_TOKEN_KEY) || "";
let currentUser = null;
let workspaceCache = null;
let activeFileTab = "input";
let activeVideoTab = "editing";
let videoHistoryCache = { editing: [], exported: [] };
let activeDashTab = "overview";
let autoSyncTimer = null;
const requestLogEntries = [];

const ALL_PERMISSION_LABELS = {
  "dashboard:view": "Xem Dashboard & File",
  "ping:run": "Gửi Ping JS ↔ Python",
  "profile:create": "Tạo Editing Profile",
  "export:test": "Test lưu file vào máy",
  "export:config": "Đổi thư mục Auto-Export",
  "users:manage": "Quản lý User & Phân quyền",
};

const els = {
  btnOpenDocs: document.getElementById("btn-open-docs"),
  connectionPill: document.getElementById("connection-pill"),
  connectionText: document.getElementById("connection-text"),
  modeChip: document.getElementById("mode-chip"),
  latencyBadge: document.getElementById("latency-badge"),
  userHeaderChip: document.getElementById("user-header-chip"),
  userAvatar: document.getElementById("user-avatar"),
  userDisplayName: document.getElementById("user-display-name"),
  userRoleBadge: document.getElementById("user-role-badge"),
  btnLogout: document.getElementById("btn-logout"),
  modeBanner: document.getElementById("mode-banner"),
  modeBannerText: document.getElementById("mode-banner-text"),
  btnOpenServer: document.getElementById("btn-open-server"),
  btnRetryDiscover: document.getElementById("btn-retry-discover"),
  authView: document.getElementById("auth-view"),
  dashboardView: document.getElementById("dashboard-view"),
  tabBtnRegister: document.getElementById("tab-btn-register"),
  tabBtnLogin: document.getElementById("tab-btn-login"),
  registerForm: document.getElementById("register-form"),
  regUsername: document.getElementById("reg-username"),
  regEmail: document.getElementById("reg-email"),
  regFullname: document.getElementById("reg-fullname"),
  regPassword: document.getElementById("reg-password"),
  loginForm: document.getElementById("login-form"),
  loginIdentifier: document.getElementById("login-identifier"),
  loginPassword: document.getElementById("login-password"),
  quickDemoBox: document.getElementById("quick-demo-box"),
  btnFillAdmin: document.getElementById("btn-fill-admin"),
  authFeedback: document.getElementById("auth-feedback"),
  chkAutoSync: document.getElementById("chk-auto-sync"),
  btnRefreshAll: document.getElementById("btn-refresh-all"),
  userPermissionsList: document.getElementById("user-permissions-list"),
  apiBaseInput: document.getElementById("api-base-url"),
  btnApplyUrl: document.getElementById("btn-apply-url"),
  btnResetUrl: document.getElementById("btn-reset-url"),
  btnRefreshHealth: document.getElementById("btn-refresh-health"),
  metaStatus: document.getElementById("meta-status"),
  metaPython: document.getElementById("meta-python"),
  metaPlatform: document.getElementById("meta-platform"),
  metaProfilesCount: document.getElementById("meta-profiles-count"),
  badgeFfmpeg: document.getElementById("badge-ffmpeg"),
  badgeFfprobe: document.getElementById("badge-ffprobe"),
  badgeClaude: document.getElementById("badge-claude"),
  badgeBootstrap: document.getElementById("badge-bootstrap"),
  metaWorkspace: document.getElementById("meta-workspace"),
  metaServerTime: document.getElementById("meta-server-time"),
  pingForm: document.getElementById("ping-form"),
  pingMessage: document.getElementById("ping-message"),
  pingOutput: document.getElementById("ping-output"),
  btnClearLog: document.getElementById("btn-clear-log"),
  requestLogBody: document.getElementById("request-log-body"),
  modulesList: document.getElementById("modules-list"),
  mcpToolsTags: document.getElementById("mcp-tools-tags"),
  btnScanFiles: document.getElementById("btn-scan-files"),
  countInput: document.getElementById("count-input"),
  countOutput: document.getElementById("count-output"),
  countExport: document.getElementById("count-export"),
  activeFilesDir: document.getElementById("active-files-dir"),
  workspaceFilesList: document.getElementById("workspace-files-list"),
  exportConfigLockNote: document.getElementById("export-config-lock-note"),
  exportDirForm: document.getElementById("export-dir-form"),
  exportDirInput: document.getElementById("export-dir-input"),
  btnSaveExportDir: document.getElementById("btn-save-export-dir"),
  exportExistsBadge: document.getElementById("export-exists-badge"),
  exportWritableBadge: document.getElementById("export-writable-badge"),
  exportSourceBadge: document.getElementById("export-source-badge"),
  btnTestExport: document.getElementById("btn-test-export"),
  exportTestLockNote: document.getElementById("export-test-lock-note"),
  exportLog: document.getElementById("export-log"),
  btnReloadVideoHistory: document.getElementById("btn-reload-video-history"),
  countDbEditing: document.getElementById("count-db-editing"),
  countDbExported: document.getElementById("count-db-exported"),
  videoHistoryLockNote: document.getElementById("video-history-lock-note"),
  videoHistoryForm: document.getElementById("video-history-form"),
  videoHistTitle: document.getElementById("video-hist-title"),
  videoHistPath: document.getElementById("video-hist-path"),
  videoHistRatio: document.getElementById("video-hist-ratio"),
  btnAddVideoHist: document.getElementById("btn-add-video-hist"),
  videoHistStatus: document.getElementById("video-hist-status"),
  videoHistoryList: document.getElementById("video-history-list"),
  btnReloadProfiles: document.getElementById("btn-reload-profiles"),
  profilesList: document.getElementById("profiles-list"),
  profileCreateLockNote: document.getElementById("profile-create-lock-note"),
  createProfileForm: document.getElementById("create-profile-form"),
  newProfileName: document.getElementById("new-profile-name"),
  newProfileDisplay: document.getElementById("new-profile-display"),
  newProfileRatio: document.getElementById("new-profile-ratio"),
  btnCreateProfile: document.getElementById("btn-create-profile"),
  createProfileStatus: document.getElementById("create-profile-status"),
  profileDetailOutput: document.getElementById("profile-detail-output"),
  adminRestrictedCard: document.getElementById("admin-restricted-card"),
  restrictedRoleName: document.getElementById("restricted-role-name"),
  btnTestForbidden: document.getElementById("btn-test-forbidden"),
  forbiddenTestOutput: document.getElementById("forbidden-test-output"),
  adminUsersCard: document.getElementById("admin-users-card"),
  adminLogsCard: document.getElementById("admin-logs-card"),
  btnReloadAdmin: document.getElementById("btn-reload-admin"),
  adminStatsBadges: document.getElementById("admin-stats-badges"),
  adminActionFeedback: document.getElementById("admin-action-feedback"),
  adminUsersBody: document.getElementById("admin-users-body"),
  adminAuditBody: document.getElementById("admin-audit-body"),
};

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
  return `${(num / (1024 * 1024)).toFixed(2)} MB`;
}

function buildUrl(path) {
  return `${apiBaseUrl.replace(/\/+$/, "")}${path}`;
}

function syncDocsLinks() {
  const cleanBase = apiBaseUrl.replace(/\/+$/, "");
  if (els.btnOpenDocs) els.btnOpenDocs.href = `${cleanBase}/docs`;
  if (els.btnOpenServer) els.btnOpenServer.href = `${cleanBase}/`;
}

function hasPerm(perm) {
  return Boolean(currentUser && Array.isArray(currentUser.permissions) && currentUser.permissions.includes(perm));
}

function setAuthToken(token) {
  authToken = token || "";
  if (authToken) {
    localStorage.setItem(STORAGE_TOKEN_KEY, authToken);
  } else {
    localStorage.removeItem(STORAGE_TOKEN_KEY);
  }
}

function showAuthFeedback(message, isError = true) {
  els.authFeedback.textContent = message;
  els.authFeedback.className = `feedback-box ${isError ? "err" : "ok"}`;
}

function clearAuthFeedback() {
  els.authFeedback.textContent = "";
  els.authFeedback.className = "feedback-box hidden";
}

function switchAuthTab(tabName) {
  const isRegister = tabName === "register";
  els.tabBtnRegister.classList.toggle("active", isRegister);
  els.tabBtnLogin.classList.toggle("active", !isRegister);
  els.registerForm.classList.toggle("hidden", !isRegister);
  els.loginForm.classList.toggle("hidden", isRegister);
  clearAuthFeedback();
}

function switchDashTab(tabName) {
  activeDashTab = tabName;
  document.querySelectorAll("[data-dash-tab]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.dashTab === tabName);
  });
  ["overview", "files", "profiles", "admin"].forEach((name) => {
    const panel = document.getElementById(`tab-panel-${name}`);
    if (panel) panel.classList.toggle("hidden", name !== tabName);
  });
  if (tabName === "admin" && hasPerm("users:manage")) {
    loadAdminData();
  }
}

function pushRequestLog(method, path, statusLabel, ok, latencyMs) {
  const timeStr = new Date().toLocaleTimeString("vi-VN", { hour12: false });
  requestLogEntries.unshift({ timeStr, method, path, statusLabel, ok, latencyMs });
  if (requestLogEntries.length > 12) {
    requestLogEntries.length = 12;
  }
  renderRequestLog();
}

function renderRequestLog() {
  if (!els.requestLogBody) return;
  if (requestLogEntries.length === 0) {
    els.requestLogBody.innerHTML = '<tr><td colspan="5" class="muted">Chưa có request nào...</td></tr>';
    return;
  }
  els.requestLogBody.innerHTML = requestLogEntries
    .map(
      (entry) => `
      <tr>
        <td>${escapeHtml(entry.timeStr)}</td>
        <td>${escapeHtml(entry.method)}</td>
        <td>${escapeHtml(entry.path)}</td>
        <td class="${entry.ok ? "status-ok" : "status-err"}">${escapeHtml(entry.statusLabel)}</td>
        <td>${entry.latencyMs} ms</td>
      </tr>`
    )
    .join("");
}

async function apiFetch(path, options = {}, { timeoutMs = 6000, logRequest = true, allowAuthRedirect = true } = {}) {
  const method = (options.method || "GET").toUpperCase();
  const startedAt = performance.now();
  const controller = new AbortController();
  const timerId = setTimeout(() => controller.abort(), timeoutMs);

  const headers = {
    "Content-Type": "application/json",
    ...(options.headers || {}),
  };
  if (authToken) {
    headers.Authorization = `Bearer ${authToken}`;
  }

  try {
    const response = await fetch(buildUrl(path), {
      ...options,
      headers,
      signal: controller.signal,
    });
    const elapsed = Math.round(performance.now() - startedAt);
    const data = await response.json().catch(() => ({}));

    if (!response.ok) {
      if (logRequest) pushRequestLog(method, path, `ERR ${response.status}`, false, elapsed);
      if (response.status === 401 && allowAuthRedirect && !path.startsWith("/api/auth/login")) {
        logoutToAuth(data.detail || "Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.");
      }
      throw new Error(data.detail || `HTTP ${response.status}`);
    }

    if (logRequest) pushRequestLog(method, path, `${response.status} OK`, true, elapsed);
    return { data, elapsed };
  } catch (err) {
    const elapsed = Math.round(performance.now() - startedAt);
    if (logRequest && err.name === "AbortError") {
      pushRequestLog(method, path, "TIMEOUT", false, elapsed);
    } else if (logRequest && !String(err.message || "").startsWith("HTTP ")) {
      pushRequestLog(method, path, "NETWORK ERR", false, elapsed);
    }
    throw err;
  } finally {
    clearTimeout(timerId);
  }
}

async function discoverBackendUrl() {
  const candidates = [];
  const pushCandidate = (url) => {
    if (!url || url === "null" || url.startsWith("file:")) return;
    const normalized = url.replace(/\/+$/, "");
    if (!candidates.includes(normalized)) candidates.push(normalized);
  };

  pushCandidate(localStorage.getItem(STORAGE_API_KEY));
  pushCandidate(FALLBACK_BACKEND_URL);
  pushCandidate("http://localhost:8000");
  if (window.location.protocol.startsWith("http")) {
    pushCandidate(window.location.origin);
  }

  for (const candidate of candidates) {
    const controller = new AbortController();
    const timerId = setTimeout(() => controller.abort(), 2500);
    try {
      const res = await fetch(`${candidate}/api/health`, { signal: controller.signal });
      if (!res.ok) continue;
      const body = await res.json().catch(() => null);
      if (body && body.status === "ok" && body.service === "video_ai_editor") {
        apiBaseUrl = candidate;
        localStorage.setItem(STORAGE_API_KEY, candidate);
        if (els.apiBaseInput) els.apiBaseInput.value = candidate;
        syncDocsLinks();
        return true;
      }
    } catch (_) {
      // Try next candidate
    } finally {
      clearTimeout(timerId);
    }
  }
  return false;
}

function setConnectionState(state, message, latencyMs = null) {
  els.connectionPill.dataset.state = state;
  els.connectionText.textContent = message;
  els.latencyBadge.textContent = latencyMs !== null ? `${latencyMs} ms` : "-- ms";
  els.modeChip.textContent = bootstrapData ? "FastAPI SSR" : "Live API";
}

function updateModeBanner(connected) {
  if (!connected) {
    els.modeBanner.className = "mode-banner error";
    els.modeBannerText.innerHTML =
      "Chưa kết nối được tới Python Backend. Hãy chạy <code>python main.py</code> rồi nhấn <strong>Dò lại Backend</strong>.";
    return;
  }
  if (!bootstrapData) {
    els.modeBanner.className = "mode-banner";
    els.modeBannerText.innerHTML = `Đang mở HTML rời và kết nối tới Python Backend tại <code>${escapeHtml(
      apiBaseUrl
    )}</code>.`;
    return;
  }
  els.modeBanner.className = "mode-banner hidden";
}

function renderHealthData(data, pythonPid = null) {
  els.metaStatus.textContent = `${String(data.status || "ok").toUpperCase()} (${data.service})`;
  els.metaPython.textContent = pythonPid ? `${data.python_version} (PID ${pythonPid})` : data.python_version;
  els.metaPlatform.textContent = data.platform;
  els.metaProfilesCount.textContent = String(data.profiles_count ?? 0);
  els.metaWorkspace.textContent = data.workspace_dir;
  els.metaServerTime.textContent = data.server_time;
}

async function checkHealth() {
  setConnectionState("checking", "Đang kiểm tra kết nối BE...");
  try {
    const { data, elapsed } = await apiFetch("/api/health", {}, { allowAuthRedirect: false });
    setConnectionState("connected", "Đã kết nối Python Backend", elapsed);
    const pid = workspaceCache?.python_pid || bootstrapData?.python_pid || null;
    renderHealthData(data, pid);
    updateModeBanner(true);
    return true;
  } catch (err) {
    setConnectionState("error", "Mất kết nối Backend");
    els.metaStatus.textContent = `Lỗi: ${err.message}`;
    updateModeBanner(false);
    return false;
  }
}

function applyRbacUi() {
  if (!currentUser) return;

  // Header chip
  els.userHeaderChip.classList.remove("hidden");
  const initial = (currentUser.full_name || currentUser.username || "U").trim().charAt(0).toUpperCase();
  els.userAvatar.textContent = initial;
  els.userDisplayName.textContent = `${currentUser.full_name} (@${currentUser.username})`;
  els.userRoleBadge.textContent = currentUser.role;
  els.userRoleBadge.className = `role-badge ${currentUser.role}`;

  // Permissions strip
  const permLabels = bootstrapData?.roles_meta?.permissions || ALL_PERMISSION_LABELS;
  els.userPermissionsList.innerHTML = Object.entries(permLabels)
    .map(([permKey, label]) => {
      const allowed = hasPerm(permKey);
      return `<span class="badge ${allowed ? "ok" : ""}">${allowed ? "✓" : "🔒"} ${escapeHtml(label)}</span>`;
    })
    .join("");

  // Export config gate (admin only)
  const canConfigExport = hasPerm("export:config");
  els.exportDirInput.disabled = !canConfigExport;
  els.btnSaveExportDir.disabled = !canConfigExport;
  els.exportConfigLockNote.classList.toggle("hidden", canConfigExport);

  // Export test & Video history add gate (editor + admin)
  const canTestExport = hasPerm("export:test");
  els.btnTestExport.disabled = !canTestExport;
  els.exportTestLockNote.classList.toggle("hidden", canTestExport);
  if (els.videoHistTitle) {
    els.videoHistTitle.disabled = !canTestExport;
    els.videoHistPath.disabled = !canTestExport;
    els.videoHistRatio.disabled = !canTestExport;
    els.btnAddVideoHist.disabled = !canTestExport;
    els.videoHistoryLockNote.classList.toggle("hidden", canTestExport);
  }

  // Create profile gate (editor + admin)
  const canCreateProfile = hasPerm("profile:create");
  els.newProfileName.disabled = !canCreateProfile;
  els.newProfileDisplay.disabled = !canCreateProfile;
  els.newProfileRatio.disabled = !canCreateProfile;
  els.btnCreateProfile.disabled = !canCreateProfile;
  els.profileCreateLockNote.classList.toggle("hidden", canCreateProfile);

  // Admin tab gate (admin only)
  const isAdmin = hasPerm("users:manage");
  els.adminRestrictedCard.classList.toggle("hidden", isAdmin);
  els.adminUsersCard.classList.toggle("hidden", !isAdmin);
  els.adminLogsCard.classList.toggle("hidden", !isAdmin);
  els.restrictedRoleName.textContent = currentUser.role;
}

function enterDashboard(user) {
  currentUser = user;
  els.authView.classList.add("hidden");
  els.dashboardView.classList.remove("hidden");
  applyRbacUi();
  switchDashTab(activeDashTab);
  configureAutoSync();
  refreshDashboardData();
}

function logoutToAuth(reason = "") {
  currentUser = null;
  setAuthToken("");
  if (autoSyncTimer) {
    clearInterval(autoSyncTimer);
    autoSyncTimer = null;
  }
  els.userHeaderChip.classList.add("hidden");
  els.dashboardView.classList.add("hidden");
  els.authView.classList.remove("hidden");

  const defaultView = bootstrapData?.default_view === "login" ? "login" : "register";
  switchAuthTab(reason ? "login" : defaultView);
  if (reason) {
    showAuthFeedback(reason, true);
  }
}

async function handleRegister(event) {
  event.preventDefault();
  clearAuthFeedback();
  try {
    const { data } = await apiFetch(
      "/api/auth/register",
      {
        method: "POST",
        body: JSON.stringify({
          username: els.regUsername.value.trim(),
          email: els.regEmail.value.trim(),
          full_name: els.regFullname.value.trim(),
          password: els.regPassword.value,
        }),
      },
      { allowAuthRedirect: false }
    );
    setAuthToken(data.access_token);
    els.registerForm.reset();
    enterDashboard(data.user);
  } catch (err) {
    showAuthFeedback(`Đăng ký thất bại: ${err.message}`, true);
  }
}

async function handleLogin(event) {
  event.preventDefault();
  clearAuthFeedback();
  try {
    const { data } = await apiFetch(
      "/api/auth/login",
      {
        method: "POST",
        body: JSON.stringify({
          identifier: els.loginIdentifier.value.trim(),
          password: els.loginPassword.value,
        }),
      },
      { allowAuthRedirect: false }
    );
    setAuthToken(data.access_token);
    els.loginPassword.value = "";
    enterDashboard(data.user);
  } catch (err) {
    showAuthFeedback(`Đăng nhập thất bại: ${err.message}`, true);
  }
}

function renderActiveWorkspaceFiles() {
  if (!workspaceCache) return;
  const tabMap = {
    input: { dir: workspaceCache.input_dir, files: workspaceCache.input_files || [] },
    output: { dir: workspaceCache.output_dir, files: workspaceCache.output_files || [] },
    export: { dir: workspaceCache.export_dir, files: workspaceCache.export_files || [] },
  };
  const current = tabMap[activeFileTab] || tabMap.input;
  els.activeFilesDir.textContent = current.dir || "--";

  if (!current.files.length) {
    els.workspaceFilesList.innerHTML = '<p class="muted">Thư mục trống (chưa có file nào).</p>';
    return;
  }

  els.workspaceFilesList.innerHTML = current.files
    .map(
      (f) => `
      <div class="file-row">
        <span class="file-name">${escapeHtml(f.name)}</span>
        <span class="file-meta">${escapeHtml(formatBytes(f.size_bytes))}</span>
      </div>`
    )
    .join("");
}

async function loadWorkspaceFiles() {
  try {
    const { data } = await apiFetch("/api/workspace/files");
    workspaceCache = data;
    if (els.metaPython && data.python_pid) {
      const ver = els.metaPython.textContent.split(" (PID")[0];
      if (ver && ver !== "--") {
        els.metaPython.textContent = `${ver} (PID ${data.python_pid})`;
      }
    }
    els.badgeFfmpeg.textContent = `FFmpeg: ${data.ffmpeg_available ? "Sẵn sàng" : "Chưa có"}`;
    els.badgeFfmpeg.className = `badge ${data.ffmpeg_available ? "ok" : "warn"}`;

    els.badgeFfprobe.textContent = `FFprobe: ${data.ffprobe_available ? "Sẵn sàng" : "Chưa có"}`;
    els.badgeFfprobe.className = `badge ${data.ffprobe_available ? "ok" : "warn"}`;

    els.badgeClaude.textContent = `Claude API: ${data.claude_api_configured ? "Đã cấu hình" : "Chưa đặt key"}`;
    els.badgeClaude.className = `badge ${data.claude_api_configured ? "ok" : "warn"}`;

    els.countInput.textContent = String((data.input_files || []).length);
    els.countOutput.textContent = String((data.output_files || []).length);
    els.countExport.textContent = String((data.export_files || []).length);
    renderActiveWorkspaceFiles();
  } catch (err) {
    els.workspaceFilesList.innerHTML = `<p class="muted">Không quét được file: ${escapeHtml(err.message)}</p>`;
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
    const { data } = await apiFetch("/api/config/export-dir");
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
    const { data } = await apiFetch("/api/config/export-dir", {
      method: "POST",
      body: JSON.stringify({ export_dir: exportDir, create_if_missing: true }),
    });
    renderExportConfig(data);
    els.exportLog.textContent = `Đã lưu thư mục Auto-Export thành công:\n${JSON.stringify(data, null, 2)}`;
    await loadWorkspaceFiles();
  } catch (err) {
    els.exportLog.textContent = `Lỗi cấu hình thư mục: ${err.message}`;
  }
}

async function testWriteExportFile() {
  els.exportLog.textContent = "Đang ghi file kiểm chứng vào thư mục máy tính...";
  try {
    const { data } = await apiFetch("/api/export/test", { method: "POST" });
    els.exportLog.textContent = `Ghi file thành công về máy tính!\n${JSON.stringify(data, null, 2)}`;
    activeFileTab = "export";
    document.querySelectorAll("[data-file-tab]").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.fileTab === "export");
    });
    await Promise.all([loadWorkspaceFiles(), loadVideoHistory()]);
  } catch (err) {
    els.exportLog.textContent = `Lỗi ghi file về máy: ${err.message}`;
  }
}

function renderVideoHistoryList() {
  if (!els.videoHistoryList) return;
  const items = videoHistoryCache[activeVideoTab] || [];
  if (!items.length) {
    els.videoHistoryList.innerHTML =
      '<p class="muted">Chưa có video nào được lưu trong mục này (tối đa 5 video gần nhất).</p>';
    return;
  }

  els.videoHistoryList.innerHTML = items
    .map((v, idx) => {
      const pathStr = activeVideoTab === "editing" ? v.source_path : v.output_path;
      const statusBadge =
        activeVideoTab === "editing"
          ? `<span class="badge warn">${escapeHtml(v.status)} (${v.progress_percent ?? 0}%)</span>`
          : `<span class="badge ${v.qc_passed ? "ok" : "err"}">QC ${v.qc_passed ? "Pass" : "Fail"} (${
              v.qc_score ?? 100
            })</span>`;
      const timeStr = activeVideoTab === "editing" ? v.created_at : v.exported_at;
      return `
      <div class="file-row">
        <div>
          <div class="file-name">#${idx + 1} • ${escapeHtml(v.title)}</div>
          <div class="muted">${escapeHtml(pathStr)} • <code>${escapeHtml(v.aspect_ratio)}</code> • @${escapeHtml(
        v.username
      )}</div>
        </div>
        <div class="badges-row">
          ${statusBadge}
          <span class="file-meta">${escapeHtml(String(timeStr || "").slice(0, 19).replace("T", " "))}</span>
        </div>
      </div>`;
    })
    .join("");
}

async function loadVideoHistory() {
  if (!els.videoHistoryList) return;
  try {
    const [editingRes, exportedRes] = await Promise.all([
      apiFetch("/api/videos/editing"),
      apiFetch("/api/videos/exported"),
    ]);
    videoHistoryCache.editing = editingRes.data.videos || [];
    videoHistoryCache.exported = exportedRes.data.videos || [];
    if (els.countDbEditing) els.countDbEditing.textContent = String(videoHistoryCache.editing.length);
    if (els.countDbExported) els.countDbExported.textContent = String(videoHistoryCache.exported.length);
    renderVideoHistoryList();
  } catch (err) {
    els.videoHistoryList.innerHTML = `<p class="muted">Không tải được lịch sử video: ${escapeHtml(err.message)}</p>`;
  }
}

async function handleAddVideoHistory(event) {
  event.preventDefault();
  const title = els.videoHistTitle.value.trim();
  const pathVal = els.videoHistPath.value.trim();
  const ratio = els.videoHistRatio.value;
  if (!title || !pathVal) return;

  const isEditing = activeVideoTab === "editing";
  const endpoint = isEditing ? "/api/videos/editing" : "/api/videos/exported";
  const payload = isEditing
    ? {
        title,
        source_path: pathVal,
        aspect_ratio: ratio,
        status: "editing",
        progress_percent: 35,
      }
    : {
        title,
        output_path: pathVal,
        aspect_ratio: ratio,
        qc_passed: true,
        qc_score: 98.5,
      };

  els.videoHistStatus.textContent = "Đang lưu vào Database...";
  try {
    const { data } = await apiFetch(endpoint, {
      method: "POST",
      body: JSON.stringify(payload),
    });
    const evictedNames = (data.evicted || []).map((item) => item.title).join(", ");
    els.videoHistStatus.textContent = evictedNames
      ? `Đã lưu '${data.video.title}' (${data.total_stored}/5). Tự đẩy video cũ nhất: ${evictedNames}.`
      : `Đã lưu '${data.video.title}' (${data.total_stored}/5).`;
    els.videoHistoryForm.reset();
    await loadVideoHistory();
  } catch (err) {
    els.videoHistStatus.textContent = `Lỗi lưu video vào DB: ${err.message}`;
  }
}

async function loadProfileDetail(profileName, clickedEl) {
  document.querySelectorAll(".profile-item").forEach((el) => el.classList.remove("active"));
  if (clickedEl) clickedEl.classList.add("active");
  els.profileDetailOutput.textContent = `Đang tải chi tiết profile '${profileName}'...`;
  try {
    const { data } = await apiFetch(`/api/profiles/${encodeURIComponent(profileName)}`);
    els.profileDetailOutput.textContent = JSON.stringify(data, null, 2);
  } catch (err) {
    els.profileDetailOutput.textContent = `Lỗi tải profile: ${err.message}`;
  }
}

async function loadProfiles() {
  els.profilesList.innerHTML = '<p class="muted">Đang tải Editing Profiles...</p>';
  try {
    const { data } = await apiFetch("/api/profiles");
    els.metaProfilesCount.textContent = String(data.count ?? (data.profiles || []).length);
    if (!data.profiles || data.profiles.length === 0) {
      els.profilesList.innerHTML = '<p class="muted">Chưa có profile nào trong thư mục profiles/.</p>';
      return;
    }
    els.profilesList.innerHTML = "";
    data.profiles.forEach((p, idx) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "profile-item";
      btn.innerHTML = `
        <div class="p-title">${escapeHtml(p.display_name)} <code>(${escapeHtml(p.profile_name)})</code></div>
        <div class="p-sub">Tỷ lệ: ${escapeHtml(p.default_aspect_ratio)} • 5 file JSON: ${
        p.files_complete ? "Đủ" : "Thiếu"
      }</div>
      `;
      btn.addEventListener("click", () => loadProfileDetail(p.profile_name, btn));
      els.profilesList.appendChild(btn);
      if (idx === 0) {
        loadProfileDetail(p.profile_name, btn);
      }
    });
  } catch (err) {
    els.profilesList.innerHTML = `<p class="muted">Lỗi nạp profiles: ${escapeHtml(err.message)}</p>`;
  }
}

async function handleCreateProfile(event) {
  event.preventDefault();
  const profileName = els.newProfileName.value.trim();
  const displayName = els.newProfileDisplay.value.trim();
  const ratio = els.newProfileRatio.value;
  if (!profileName || !displayName) return;

  els.createProfileStatus.textContent = "Đang tạo 5 file JSON profile trên Python Backend...";
  try {
    const { data } = await apiFetch("/api/profiles/create", {
      method: "POST",
      body: JSON.stringify({
        profile_name: profileName,
        display_name: displayName,
        default_aspect_ratio: ratio,
      }),
    });
    els.createProfileStatus.textContent = `Đã tạo thành công tại: ${data.profile_dir}`;
    els.createProfileForm.reset();
    await loadProfiles();
  } catch (err) {
    els.createProfileStatus.textContent = `Lỗi tạo profile: ${err.message}`;
  }
}

async function sendPing(event) {
  event.preventDefault();
  const message = els.pingMessage.value.trim();
  if (!message) return;

  els.pingOutput.textContent = "Đang gửi request tới Python Backend...";
  try {
    const { data } = await apiFetch("/api/ping", {
      method: "POST",
      body: JSON.stringify({ message, client_time: new Date().toISOString() }),
    });
    els.pingOutput.textContent = JSON.stringify(data, null, 2);
  } catch (err) {
    els.pingOutput.textContent = `Lỗi kết nối BE: ${err.message}`;
  }
}

async function loadArchitecture() {
  try {
    const { data } = await apiFetch("/api/system/architecture");
    els.modulesList.innerHTML = "";
    (data.modules || []).forEach((mod) => {
      const row = document.createElement("div");
      row.className = "module-row";
      const isReady = mod.status === "ready";
      row.innerHTML = `
        <div>
          <div class="module-path">${escapeHtml(mod.path)}</div>
          <div class="muted">${escapeHtml(mod.purpose)}</div>
        </div>
        <span class="module-phase ${isReady ? "ready" : ""}">${escapeHtml(mod.phase)} (${escapeHtml(
        mod.status
      )})</span>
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
    els.modulesList.innerHTML = `<p class="muted">Không tải được thông tin kiến trúc: ${escapeHtml(err.message)}</p>`;
  }
}

function showAdminFeedback(message, isError = false) {
  els.adminActionFeedback.textContent = message;
  els.adminActionFeedback.className = `feedback-box ${isError ? "err" : "ok"}`;
}

async function loadAdminData() {
  if (!hasPerm("users:manage")) return;
  try {
    const [usersRes, logsRes] = await Promise.all([
      apiFetch("/api/admin/users"),
      apiFetch("/api/admin/audit-logs"),
    ]);

    const stats = usersRes.data.stats || {};
    els.adminStatsBadges.innerHTML = `
      <span class="badge">Tổng: ${stats.total ?? 0}</span>
      <span class="badge ok">Hoạt động: ${stats.active ?? 0}</span>
      <span class="badge err">Đã khóa: ${stats.locked ?? 0}</span>
      <span class="badge">Admin: ${stats.admin ?? 0}</span>
      <span class="badge">Editor: ${stats.editor ?? 0}</span>
      <span class="badge">Viewer: ${stats.viewer ?? 0}</span>
    `;

    const users = usersRes.data.users || [];
    els.adminUsersBody.innerHTML = "";
    users.forEach((u) => {
      const tr = document.createElement("tr");
      const isSelf = currentUser && u.id === currentUser.id;
      tr.innerHTML = `
        <td>#${u.id}</td>
        <td><strong>${escapeHtml(u.username)}</strong>${isSelf ? ' <span class="badge">Bạn</span>' : ""}</td>
        <td>${escapeHtml(u.full_name)}<br><span class="muted">${escapeHtml(u.email)}</span></td>
        <td>
          <select class="admin-role-select" data-user-id="${u.id}">
            <option value="viewer" ${u.role === "viewer" ? "selected" : ""}>viewer</option>
            <option value="editor" ${u.role === "editor" ? "selected" : ""}>editor</option>
            <option value="admin" ${u.role === "admin" ? "selected" : ""}>admin</option>
          </select>
        </td>
        <td><span class="badge ${u.is_active ? "ok" : "err"}">${u.is_active ? "Hoạt động" : "Đã khóa"}</span></td>
        <td>
          <button type="button" class="btn btn-sm ${u.is_active ? "btn-danger-outline" : "btn-secondary"} admin-status-btn" data-user-id="${u.id}" data-next-active="${u.is_active ? "false" : "true"}" ${isSelf ? "disabled" : ""}>
            ${u.is_active ? "Khóa tài khoản" : "Mở khóa"}
          </button>
        </td>
      `;
      els.adminUsersBody.appendChild(tr);
    });

    els.adminUsersBody.querySelectorAll(".admin-role-select").forEach((sel) => {
      sel.addEventListener("change", async () => {
        const uid = sel.dataset.userId;
        try {
          const { data } = await apiFetch(`/api/admin/users/${uid}/role`, {
            method: "PATCH",
            body: JSON.stringify({ role: sel.value }),
          });
          showAdminFeedback(`Đã cập nhật vai trò của '${data.user.username}' thành '${data.user.role}'.`, false);
          if (currentUser && data.user.id === currentUser.id) {
            currentUser = data.user;
            applyRbacUi();
          }
          await loadAdminData();
        } catch (err) {
          showAdminFeedback(`Không thể đổi vai trò: ${err.message}`, true);
          await loadAdminData();
        }
      });
    });

    els.adminUsersBody.querySelectorAll(".admin-status-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const uid = btn.dataset.userId;
        const nextActive = btn.dataset.nextActive === "true";
        try {
          const { data } = await apiFetch(`/api/admin/users/${uid}/status`, {
            method: "PATCH",
            body: JSON.stringify({ is_active: nextActive }),
          });
          showAdminFeedback(
            `Đã ${nextActive ? "mở khóa" : "khóa"} tài khoản '${data.user.username}'.`,
            false
          );
          await loadAdminData();
        } catch (err) {
          showAdminFeedback(`Lỗi cập nhật trạng thái: ${err.message}`, true);
        }
      });
    });

    const logs = logsRes.data.logs || [];
    els.adminAuditBody.innerHTML = logs.length
      ? logs
          .map(
            (l) => `
          <tr>
            <td>${escapeHtml(l.created_at)}</td>
            <td><code>${escapeHtml(l.username)}</code></td>
            <td><strong>${escapeHtml(l.action)}</strong></td>
            <td>${escapeHtml(l.detail)}</td>
          </tr>`
          )
          .join("")
      : '<tr><td colspan="4" class="muted">Chưa có nhật ký hoạt động nào.</td></tr>';
  } catch (err) {
    showAdminFeedback(`Không tải được dữ liệu quản trị: ${err.message}`, true);
  }
}

async function testForbiddenEndpoint() {
  els.forbiddenTestOutput.textContent = "Đang gọi GET /api/admin/users với tài khoản hiện tại...";
  try {
    const { data } = await apiFetch("/api/admin/users");
    els.forbiddenTestOutput.textContent = JSON.stringify(data, null, 2);
  } catch (err) {
    els.forbiddenTestOutput.textContent = `Backend đã chặn thành công:\n${err.message}`;
  }
}

async function refreshDashboardData() {
  const ok = await checkHealth();
  if (!ok || !currentUser) return;

  const tasks = [
    loadWorkspaceFiles(),
    loadVideoHistory(),
    loadExportConfig(),
    loadProfiles(),
    loadArchitecture(),
  ];
  if (hasPerm("users:manage")) {
    tasks.push(loadAdminData());
  }
  await Promise.all(tasks);
}

function configureAutoSync() {
  if (autoSyncTimer) {
    clearInterval(autoSyncTimer);
    autoSyncTimer = null;
  }
  if (currentUser && els.chkAutoSync && els.chkAutoSync.checked) {
    autoSyncTimer = setInterval(() => {
      checkHealth();
    }, 5000);
  }
}

async function bootstrapSession() {
  let ok = await checkHealth();
  if (!ok && !bootstrapData) {
    const found = await discoverBackendUrl();
    if (found) {
      ok = await checkHealth();
    }
  }

  if (bootstrapData) {
    els.badgeBootstrap.textContent = `Chế độ nạp: FastAPI SSR (PID ${bootstrapData.python_pid})`;
    els.badgeBootstrap.className = "badge ok";
  } else {
    els.badgeBootstrap.textContent = "Chế độ nạp: Standalone HTML";
    els.badgeBootstrap.className = "badge warn";
  }

  if (ok && authToken) {
    try {
      const { data } = await apiFetch("/api/auth/me", {}, { allowAuthRedirect: false });
      enterDashboard(data);
      return;
    } catch (_) {
      setAuthToken("");
    }
  }

  const defaultView = bootstrapData?.default_view === "login" ? "login" : "register";
  switchAuthTab(defaultView);
}

function init() {
  els.apiBaseInput.value = apiBaseUrl;
  syncDocsLinks();

  if (bootstrapData?.health) {
    renderHealthData(bootstrapData.health, bootstrapData.python_pid);
  }
  if (bootstrapData && bootstrapData.show_demo_admin_hint === false && els.quickDemoBox) {
    els.quickDemoBox.classList.add("hidden");
  }

  els.tabBtnRegister.addEventListener("click", () => switchAuthTab("register"));
  els.tabBtnLogin.addEventListener("click", () => switchAuthTab("login"));
  els.registerForm.addEventListener("submit", handleRegister);
  els.loginForm.addEventListener("submit", handleLogin);

  els.btnFillAdmin.addEventListener("click", () => {
    switchAuthTab("login");
    els.loginIdentifier.value = "admin";
    els.loginPassword.value = "Admin@123";
    showAuthFeedback("Đã điền sẵn tài khoản Admin mẫu. Nhấn 'Đăng nhập' để kiểm tra toàn quyền.", false);
  });

  els.btnLogout.addEventListener("click", () => logoutToAuth(""));

  document.querySelectorAll("[data-dash-tab]").forEach((btn) => {
    btn.addEventListener("click", () => switchDashTab(btn.dataset.dashTab));
  });

  document.querySelectorAll("[data-file-tab]").forEach((btn) => {
    btn.addEventListener("click", () => {
      activeFileTab = btn.dataset.fileTab;
      document.querySelectorAll("[data-file-tab]").forEach((b) => {
        b.classList.toggle("active", b === btn);
      });
      renderActiveWorkspaceFiles();
    });
  });

  document.querySelectorAll("[data-video-tab]").forEach((btn) => {
    btn.addEventListener("click", () => {
      activeVideoTab = btn.dataset.videoTab;
      document.querySelectorAll("[data-video-tab]").forEach((b) => {
        b.classList.toggle("active", b === btn);
      });
      if (els.videoHistStatus) els.videoHistStatus.textContent = "";
      renderVideoHistoryList();
    });
  });

  if (els.btnReloadVideoHistory) {
    els.btnReloadVideoHistory.addEventListener("click", loadVideoHistory);
  }
  if (els.videoHistoryForm) {
    els.videoHistoryForm.addEventListener("submit", handleAddVideoHistory);
  }

  els.btnRetryDiscover.addEventListener("click", async () => {
    await discoverBackendUrl();
    await bootstrapSession();
  });

  els.btnApplyUrl.addEventListener("click", () => {
    const nextUrl = els.apiBaseInput.value.trim();
    if (!nextUrl) return;
    apiBaseUrl = nextUrl.replace(/\/+$/, "");
    localStorage.setItem(STORAGE_API_KEY, apiBaseUrl);
    syncDocsLinks();
    refreshDashboardData();
  });

  els.btnResetUrl.addEventListener("click", () => {
    apiBaseUrl = bootstrapData ? window.location.origin : FALLBACK_BACKEND_URL;
    localStorage.removeItem(STORAGE_API_KEY);
    els.apiBaseInput.value = apiBaseUrl;
    syncDocsLinks();
    refreshDashboardData();
  });

  els.chkAutoSync.addEventListener("change", configureAutoSync);
  els.btnRefreshHealth.addEventListener("click", checkHealth);
  els.btnRefreshAll.addEventListener("click", refreshDashboardData);
  els.btnScanFiles.addEventListener("click", loadWorkspaceFiles);
  els.pingForm.addEventListener("submit", sendPing);
  els.btnClearLog.addEventListener("click", () => {
    requestLogEntries.length = 0;
    renderRequestLog();
  });
  els.exportDirForm.addEventListener("submit", saveExportDir);
  els.btnTestExport.addEventListener("click", testWriteExportFile);
  els.btnReloadProfiles.addEventListener("click", loadProfiles);
  els.createProfileForm.addEventListener("submit", handleCreateProfile);
  els.btnReloadAdmin.addEventListener("click", loadAdminData);
  els.btnTestForbidden.addEventListener("click", testForbiddenEndpoint);

  bootstrapSession();
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", init);
} else {
  init();
}
