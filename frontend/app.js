/**
 * VideoAI Studio Frontend Controller (CapCut / Canva Light Minimalist UI).
 * Preserves Register-First Auth, JWT Session, RBAC, and full Days 1-5 AI Video pipeline.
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
let activeRailTab = "media";
let activeVideoTab = "editing";
let videoHistoryCache = { editing: [], exported: [] };
let profilesCache = [];
let selectedProfileName = "sample_viral_tiktok";
let activeVideoPath = "";
let renderedVideoPath = "";
let activeViewMode = "source";
let targetAspectRatio = "9:16";
let lastAnalysisData = null;
let lastEditingPlan = null;
let selectedSegmentId = null;
let userLocalDirHandle = null;
let lastQcReport = null;

const ALL_PERMISSION_LABELS = {
  "dashboard:view": "Xem Studio & Media",
  "ping:run": "Kiểm tra kết nối",
  "profile:create": "Tạo & Học Editing Profile",
  "export:test": "Phân tích & Dựng Video",
  "export:config": "Đổi thư mục Auto-Export",
  "users:manage": "Quản lý User & Audit Logs",
};

const els = {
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
  userHeaderChip: document.getElementById("user-header-chip"),
  userAvatar: document.getElementById("user-avatar"),
  userDisplayName: document.getElementById("user-display-name"),
  userRoleBadge: document.getElementById("user-role-badge"),
  btnLogout: document.getElementById("btn-logout"),
  activeProjectBadge: document.getElementById("active-project-badge"),
  btnRenderTop: document.getElementById("btn-render-roughcut"),
  btnRenderSide: document.getElementById("btn-render-roughcut-side"),
  studioLockNote: document.getElementById("studio-lock-note"),
  studioUploadInput: document.getElementById("studio-upload-input"),
  btnStudioUpload: document.getElementById("btn-studio-upload"),
  btnScanFiles: document.getElementById("btn-scan-files"),
  mediaInputList: document.getElementById("media-input-list"),
  mediaOutputList: document.getElementById("media-output-list"),
  countDbEditing: document.getElementById("count-db-editing"),
  countDbExported: document.getElementById("count-db-exported"),
  videoHistoryList: document.getElementById("video-history-list"),
  btnStudioAnalyze: document.getElementById("btn-studio-analyze"),
  btnStudioAnalyzeQuick: document.getElementById("btn-studio-analyze-quick"),
  chkStudioAsr: document.getElementById("chk-studio-asr"),
  anResFps: document.getElementById("an-res-fps"),
  anScenes: document.getElementById("an-scenes"),
  anAudio: document.getElementById("an-audio"),
  anSilence: document.getElementById("an-silence"),
  anColorsRow: document.getElementById("an-colors-row"),
  studioAnalyzeStatus: document.getElementById("studio-analyze-status"),
  studioAnalysisOutput: document.getElementById("studio-analysis-output"),
  btnReloadProfiles: document.getElementById("btn-reload-profiles"),
  profilesList: document.getElementById("profiles-list"),
  studioLearnForm: document.getElementById("studio-learn-form"),
  learnProfileName: document.getElementById("learn-profile-name"),
  learnDisplayName: document.getElementById("learn-display-name"),
  chkLearnOverwrite: document.getElementById("chk-learn-overwrite"),
  btnLearnStyle: document.getElementById("btn-learn-style"),
  studioLearnOutput: document.getElementById("studio-learn-output"),
  createProfileForm: document.getElementById("create-profile-form"),
  newProfileName: document.getElementById("new-profile-name"),
  newProfileDisplay: document.getElementById("new-profile-display"),
  newProfileRatio: document.getElementById("new-profile-ratio"),
  btnCreateProfile: document.getElementById("btn-create-profile"),
  createProfileStatus: document.getElementById("create-profile-status"),
  btnCheckProfileIntegrity: document.getElementById("btn-check-profile-integrity"),
  btnExportProfileYaml: document.getElementById("btn-export-profile-yaml"),
  btnListProfileBackups: document.getElementById("btn-list-profile-backups"),
  profileBackupSelect: document.getElementById("profile-backup-select"),
  btnRollbackProfile: document.getElementById("btn-rollback-profile"),
  profileDetailOutput: document.getElementById("profile-detail-output"),
  studioDiagnosticsBanner: document.getElementById("studio-diagnostics-banner"),
  btnRunBatch: document.getElementById("btn-run-batch"),
  btnReloadJobs: document.getElementById("btn-reload-jobs"),
  jobsList: document.getElementById("jobs-list"),
  btnReloadMemory: document.getElementById("btn-reload-memory"),
  memoryPrefForm: document.getElementById("memory-pref-form"),
  memoryPrefText: document.getElementById("memory-pref-text"),
  memoryPrefCategory: document.getElementById("memory-pref-category"),
  btnAddMemoryPref: document.getElementById("btn-add-memory-pref"),
  memoryPrefsList: document.getElementById("memory-prefs-list"),
  memoryAssetsBadges: document.getElementById("memory-assets-badges"),
  exportConfigLockNote: document.getElementById("export-config-lock-note"),
  exportDirForm: document.getElementById("export-dir-form"),
  exportDirInput: document.getElementById("export-dir-input"),
  btnBrowseServerExportDir: document.getElementById("btn-browse-server-export-dir"),
  btnSaveExportDir: document.getElementById("btn-save-export-dir"),
  btnTestExport: document.getElementById("btn-test-export"),
  btnPickUserFolder: document.getElementById("btn-pick-user-folder"),
  userLocalFolderBadge: document.getElementById("user-local-folder-badge"),
  chkAutoSaveBrowserFolder: document.getElementById("chk-auto-save-browser-folder"),
  btnSaveRenderedToFolder: document.getElementById("btn-save-rendered-to-folder"),
  exportExistsBadge: document.getElementById("export-exists-badge"),
  exportWritableBadge: document.getElementById("export-writable-badge"),
  exportSourceBadge: document.getElementById("export-source-badge"),
  exportLog: document.getElementById("export-log"),
  adminRestrictedCard: document.getElementById("admin-restricted-card"),
  restrictedRoleName: document.getElementById("restricted-role-name"),
  userPermissionsList: document.getElementById("user-permissions-list"),
  adminUsersCard: document.getElementById("admin-users-card"),
  adminLogsCard: document.getElementById("admin-logs-card"),
  btnReloadAdmin: document.getElementById("btn-reload-admin"),
  adminStatsBadges: document.getElementById("admin-stats-badges"),
  adminActionFeedback: document.getElementById("admin-action-feedback"),
  adminUsersBody: document.getElementById("admin-users-body"),
  adminAuditBody: document.getElementById("admin-audit-body"),
  btnViewSource: document.getElementById("btn-view-source"),
  btnViewRendered: document.getElementById("btn-view-rendered"),
  stageActiveStyle: document.getElementById("stage-active-style"),
  previewCanvasFrame: document.getElementById("preview-canvas-frame"),
  studioVideoPlayer: document.getElementById("studio-video-player"),
  stageEmptyState: document.getElementById("stage-empty-state"),
  studioPlanProfile: document.getElementById("studio-plan-profile"),
  btnCreatePlan: document.getElementById("btn-create-plan"),
  chkRoughcutPreview: document.getElementById("chk-roughcut-preview"),
  chkRoughcutExport: document.getElementById("chk-roughcut-export"),
  chkFullSubtitles: document.getElementById("chk-full-subtitles"),
  chkFullAudio: document.getElementById("chk-full-audio"),
  chkFullColor: document.getElementById("chk-full-color"),
  chkFullRepair: document.getElementById("chk-full-repair"),
  btnOneClickEdit: document.getElementById("btn-one-click-edit"),
  jobProgressBox: document.getElementById("job-progress-box"),
  jobProgressLabel: document.getElementById("job-progress-label"),
  jobProgressPct: document.getElementById("job-progress-pct"),
  jobProgressBar: document.getElementById("job-progress-bar"),
  qcScoreBadge: document.getElementById("qc-score-badge"),
  qcChecksList: document.getElementById("qc-checks-list"),
  btnRunQc: document.getElementById("btn-run-qc"),
  segmentInspector: document.getElementById("segment-inspector"),
  profileRulesGlance: document.getElementById("profile-rules-glance"),
  btnTimelinePlay: document.getElementById("btn-timeline-play"),
  timelineTimecode: document.getElementById("timeline-timecode"),
  studioPlanSummary: document.getElementById("studio-plan-summary"),
  timelineTrackSegments: document.getElementById("timeline-track-segments"),
  timelineTrackAudio: document.getElementById("timeline-track-audio"),
  timelineTrackScenes: document.getElementById("timeline-track-scenes"),
  toastContainer: document.getElementById("toast-container"),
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

function formatTime(sec) {
  const s = Math.max(0, Number(sec || 0));
  const mins = Math.floor(s / 60);
  const rem = (s % 60).toFixed(1).padStart(4, "0");
  return `${String(mins).padStart(2, "0")}:${rem}`;
}

function buildUrl(path) {
  return `${apiBaseUrl.replace(/\/+$/, "")}${path}`;
}

function showToast(message, type = "info") {
  if (!els.toastContainer) return;
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  el.textContent = message;
  els.toastContainer.appendChild(el);
  setTimeout(() => {
    el.remove();
  }, 4200);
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

function switchRailTab(tabName) {
  activeRailTab = tabName;
  document.querySelectorAll("[data-rail-tab]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.railTab === tabName);
  });
  ["media", "analyze", "styles", "memory", "export", "jobs", "admin"].forEach((name) => {
    const panel = document.getElementById(`drawer-${name}`);
    if (panel) panel.classList.toggle("hidden", name !== tabName);
  });
  if (tabName === "memory") loadPersistentMemory();
  if (tabName === "jobs") loadBatchJobs();
  if (tabName === "admin" && hasPerm("users:manage")) loadAdminData();
}

function setTargetAspectRatio(ratio) {
  targetAspectRatio = ratio;
  document.querySelectorAll("[data-ratio-btn]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.ratioBtn === ratio);
  });
  if (els.previewCanvasFrame) {
    els.previewCanvasFrame.dataset.ratio = ratio;
  }
}

async function apiFetch(path, options = {}, { timeoutMs = 8000, allowAuthRedirect = true } = {}) {
  const controller = new AbortController();
  const timerId = setTimeout(() => controller.abort(), timeoutMs);
  const headers = {
    "Content-Type": "application/json",
    ...(options.headers || {}),
  };
  if (authToken) headers.Authorization = `Bearer ${authToken}`;

  try {
    const response = await fetch(buildUrl(path), {
      ...options,
      headers,
      signal: controller.signal,
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      if (response.status === 401 && allowAuthRedirect && !path.startsWith("/api/auth/login")) {
        logoutToAuth(data.detail || "Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.");
      }
      throw new Error(data.detail || `HTTP ${response.status}`);
    }
    return { data };
  } finally {
    clearTimeout(timerId);
  }
}

function loadVideoIntoPlayer(videoPath, mode = "source") {
  if (!videoPath || !els.studioVideoPlayer) return;
  activeViewMode = mode;
  els.btnViewSource.classList.toggle("active", mode === "source");
  els.btnViewRendered.classList.toggle("active", mode === "rendered");

  const streamUrl = buildUrl(
    `/api/media/stream?path=${encodeURIComponent(videoPath)}&token=${encodeURIComponent(authToken)}`
  );
  els.studioVideoPlayer.src = streamUrl;
  els.studioVideoPlayer.classList.remove("hidden");
  els.stageEmptyState.classList.add("hidden");
  els.studioVideoPlayer.load();
}

function selectSourceVideo(pathStr, labelName) {
  activeVideoPath = pathStr;
  els.activeProjectBadge.textContent = labelName || pathStr;
  loadVideoIntoPlayer(pathStr, "source");
  renderMediaLists();
}

function applyRbacUi() {
  if (!currentUser) return;
  els.userHeaderChip.classList.remove("hidden");
  const initial = (currentUser.full_name || currentUser.username || "U").trim().charAt(0).toUpperCase();
  els.userAvatar.textContent = initial;
  els.userDisplayName.textContent = currentUser.full_name || currentUser.username;
  els.userRoleBadge.textContent = currentUser.role;
  els.userRoleBadge.className = `role-badge ${currentUser.role}`;

  const canOperate = hasPerm("export:test");
  const canCreateProfile = hasPerm("profile:create");
  const canConfigExport = hasPerm("export:config");
  const isAdmin = hasPerm("users:manage");

  els.studioLockNote.classList.toggle("hidden", canOperate);
  els.btnStudioUpload.disabled = !canOperate;
  els.btnStudioAnalyze.disabled = !canOperate;
  els.btnStudioAnalyzeQuick.disabled = !canOperate;
  els.btnCreatePlan.disabled = !canOperate;
  els.btnRenderTop.disabled = !canOperate || !lastEditingPlan;
  els.btnRenderSide.disabled = !canOperate || !lastEditingPlan;
  if (els.btnOneClickEdit) els.btnOneClickEdit.disabled = !canOperate;
  if (els.btnRunBatch) els.btnRunBatch.disabled = !canOperate;
  if (els.btnRollbackProfile) els.btnRollbackProfile.disabled = !canCreateProfile;

  els.btnLearnStyle.disabled = !canCreateProfile;
  els.btnCreateProfile.disabled = !canCreateProfile;
  els.btnAddMemoryPref.disabled = !canCreateProfile;

  els.exportConfigLockNote.classList.toggle("hidden", canConfigExport);
  els.exportDirInput.disabled = !canConfigExport;
  if (els.btnBrowseServerExportDir) els.btnBrowseServerExportDir.disabled = !canConfigExport;
  els.btnSaveExportDir.disabled = !canConfigExport;
  els.btnTestExport.disabled = !canOperate;

  els.adminRestrictedCard.classList.toggle("hidden", isAdmin);
  els.adminUsersCard.classList.toggle("hidden", !isAdmin);
  els.adminLogsCard.classList.toggle("hidden", !isAdmin);
  els.restrictedRoleName.textContent = currentUser.role;

  const permLabels = bootstrapData?.roles_meta?.permissions || ALL_PERMISSION_LABELS;
  els.userPermissionsList.innerHTML = Object.entries(permLabels)
    .map(([key, label]) => {
      const ok = hasPerm(key);
      return `<span class="chip ${ok ? "ok" : ""}">${ok ? "✓" : "🔒"} ${escapeHtml(label)}</span>`;
    })
    .join("");
}

function enterDashboard(user) {
  currentUser = user;
  els.authView.classList.add("hidden");
  els.dashboardView.classList.remove("hidden");
  applyRbacUi();
  switchRailTab(activeRailTab);
  refreshStudioData();
}

function logoutToAuth(reason = "") {
  currentUser = null;
  setAuthToken("");
  els.userHeaderChip.classList.add("hidden");
  els.dashboardView.classList.add("hidden");
  els.authView.classList.remove("hidden");
  switchAuthTab(reason ? "login" : (bootstrapData?.default_view === "login" ? "login" : "register"));
  if (reason) showAuthFeedback(reason, true);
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

function renderMediaLists() {
  if (!workspaceCache) return;
  const videoRegex = /\.(mp4|mov|mkv|webm|avi)$/i;
  const inputVideos = (workspaceCache.input_files || []).filter((f) => videoRegex.test(f.name));

  if (!inputVideos.length) {
    els.mediaInputList.innerHTML = '<p class="muted-sm">Chưa có video nào trong kho cá nhân. Hãy tải video lên ở trên.</p>';
  } else {
    els.mediaInputList.innerHTML = inputVideos
      .map((f) => {
        const uidPrefix = currentUser ? `input/user_${currentUser.id}/${f.name}` : `input/${f.name}`;
        const active = activeVideoPath === uidPrefix || activeVideoPath === f.path;
        return `
        <button type="button" class="media-card ${active ? "active" : ""}" data-src-path="${escapeHtml(uidPrefix)}" data-src-name="${escapeHtml(f.name)}">
          <div class="card-main">
            <div class="card-title">${escapeHtml(f.name)}</div>
            <div class="card-sub">${escapeHtml(formatBytes(f.size_bytes))}</div>
          </div>
          <span class="chip">Phát</span>
        </button>`;
      })
      .join("");

    els.mediaInputList.querySelectorAll(".media-card").forEach((btn) => {
      btn.addEventListener("click", () => selectSourceVideo(btn.dataset.srcPath, btn.dataset.srcName));
    });

    if (!activeVideoPath && inputVideos[0]) {
      const uidPrefix = currentUser ? `input/user_${currentUser.id}/${inputVideos[0].name}` : `input/${inputVideos[0].name}`;
      selectSourceVideo(uidPrefix, inputVideos[0].name);
    }
  }

  const outFiles = [...(workspaceCache.export_files || []), ...(workspaceCache.output_files || [])].filter((f) =>
    videoRegex.test(f.name)
  );
  const seen = new Set();
  const uniqueOut = outFiles.filter((f) => {
    if (seen.has(f.name)) return false;
    seen.add(f.name);
    return true;
  });

  els.mediaOutputList.innerHTML = uniqueOut.length
    ? uniqueOut
        .map(
          (f) => `
        <div class="media-card" data-out-path="${escapeHtml(f.path)}">
          <div class="card-main">
            <div class="card-title">${escapeHtml(f.name)}</div>
            <div class="card-sub">${escapeHtml(formatBytes(f.size_bytes))}</div>
          </div>
          <div class="btn-row">
            <button type="button" class="btn btn-ghost btn-xs btn-play-out" data-out-path="${escapeHtml(f.path)}">Xem</button>
            <button type="button" class="btn btn-soft btn-xs btn-save-out" data-out-path="${escapeHtml(f.path)}" data-out-name="${escapeHtml(f.name)}">Lưu máy</button>
          </div>
        </div>`
        )
        .join("")
    : '<p class="muted-sm">Chưa có video thành phẩm nào.</p>';

  els.mediaOutputList.querySelectorAll(".btn-play-out").forEach((btn) => {
    btn.addEventListener("click", () => {
      renderedVideoPath = btn.dataset.outPath;
      els.btnViewRendered.disabled = false;
      if (els.btnRunQc) els.btnRunQc.disabled = false;
      if (els.btnSaveRenderedToFolder) els.btnSaveRenderedToFolder.disabled = false;
      loadVideoIntoPlayer(renderedVideoPath, "rendered");
    });
  });

  els.mediaOutputList.querySelectorAll(".btn-save-out").forEach((btn) => {
    btn.addEventListener("click", () => {
      saveArtifactToUserLocalFolder(btn.dataset.outPath, btn.dataset.outName, null);
    });
  });
}

async function loadWorkspaceFiles() {
  try {
    const { data } = await apiFetch("/api/workspace/files");
    workspaceCache = data;
    updateDiagnosticsBanner(data);
    if (data.capabilities && data.capabilities.video_processing_ready === false && els.studioAnalyzeStatus) {
      els.studioAnalyzeStatus.textContent =
        "Đang chạy trên Cloud Web nhẹ (Render Free) — hỗ trợ quản lý media, profiles & phát video; xử lý FFmpeg/OpenCV chạy tại máy local.";
    }
    renderMediaLists();
  } catch (err) {
    els.mediaInputList.innerHTML = `<p class="muted-sm">Không tải được danh sách file: ${escapeHtml(err.message)}</p>`;
  }
}

function renderVideoHistoryList() {
  const items = videoHistoryCache[activeVideoTab] || [];
  els.videoHistoryList.innerHTML = items.length
    ? items
        .map(
          (v) => `
        <div class="media-card">
          <div class="card-main">
            <div class="card-title">${escapeHtml(v.title)}</div>
            <div class="card-sub">${escapeHtml(v.aspect_ratio)} • ${escapeHtml(v.profile_name)}</div>
          </div>
          <span class="chip">${activeVideoTab === "editing" ? `${v.progress_percent ?? 0}%` : "Xong"}</span>
        </div>`
        )
        .join("")
    : '<p class="muted-sm">Chưa có dự án nào.</p>';
}

async function loadVideoHistory() {
  try {
    const [ed, ex] = await Promise.all([apiFetch("/api/videos/editing"), apiFetch("/api/videos/exported")]);
    videoHistoryCache.editing = ed.data.videos || [];
    videoHistoryCache.exported = ex.data.videos || [];
    els.countDbEditing.textContent = String(videoHistoryCache.editing.length);
    els.countDbExported.textContent = String(videoHistoryCache.exported.length);
    renderVideoHistoryList();
  } catch (_) {
    // Silent fallback
  }
}

async function uploadStudioVideo() {
  const file = els.studioUploadInput?.files?.[0];
  if (!file) {
    showToast("Vui lòng chọn một file video trước khi tải lên.", "err");
    return;
  }
  const formData = new FormData();
  formData.append("file", file);
  try {
    const res = await fetch(buildUrl("/api/videos/upload"), {
      method: "POST",
      headers: authToken ? { Authorization: `Bearer ${authToken}` } : {},
      body: formData,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
    showToast(`Đã tải lên '${data.filename}'`, "ok");
    await loadWorkspaceFiles();
    selectSourceVideo(data.relative_path, data.filename);
  } catch (err) {
    showToast(`Lỗi tải lên: ${err.message}`, "err");
  }
}

function renderTimeline() {
  const analysis = lastAnalysisData;
  const plan = lastEditingPlan;

  // Audio & Silences track
  const totalDur = Number(
    analysis?.metadata?.duration_sec || plan?.structure_summary?.source_duration_sec || 0
  );
  const silences = analysis?.audio?.silence_intervals || [];
  if (totalDur > 0 && silences.length) {
    els.timelineTrackAudio.innerHTML = silences
      .map((s) => {
        const leftPct = Math.min(100, (s.start_sec / totalDur) * 100);
        const widthPct = Math.max(1.2, ((s.end_sec - s.start_sec) / totalDur) * 100);
        return `<div class="tl-silence-gap" style="left:${leftPct.toFixed(2)}%;width:${widthPct.toFixed(2)}%;" title="Khoảng lặng ${s.start_sec.toFixed(2)}s - ${s.end_sec.toFixed(2)}s"></div>`;
      })
      .join("");
  } else {
    els.timelineTrackAudio.innerHTML = '<span class="track-placeholder">Không phát hiện khoảng lặng dài</span>';
  }

  // Scene cuts track
  const scenes = analysis?.editing?.scenes || [];
  if (totalDur > 0 && scenes.length) {
    els.timelineTrackScenes.innerHTML = scenes
      .map((sc) => {
        const pct = Math.max(4, (sc.duration_sec / totalDur) * 100);
        return `<div class="tl-scene-block" style="width:${pct.toFixed(2)}%;" title="Cảnh #${sc.index}: ${sc.start_sec}s → ${sc.end_sec}s">#${sc.index}</div>`;
      })
      .join("");
  } else {
    els.timelineTrackScenes.innerHTML = '<span class="track-placeholder">Chưa có dữ liệu mốc cắt cảnh</span>';
  }

  // Video AI Segments track (Hook -> Main -> Ending)
  if (!plan || !plan.segments?.length) {
    els.timelineTrackSegments.innerHTML =
      '<span class="track-placeholder">Phân đoạn Hook → Main → Ending sẽ hiển thị tại đây</span>';
    return;
  }

  const keptTotal = Math.max(0.1, Number(plan.estimated_output_duration_sec || 1));
  els.timelineTrackSegments.innerHTML = plan.segments
    .map((seg) => {
      const dur = Math.max(0.2, seg.end_sec - seg.start_sec);
      const pct = Math.max(8, (dur / keptTotal) * 100);
      const selectedCls = selectedSegmentId === seg.segment_id ? "selected" : "";
      return `
      <button type="button" class="tl-block ${escapeHtml(seg.role)} ${selectedCls}" style="flex:${pct.toFixed(2)} 1 auto;" data-seg-id="${seg.segment_id}">
        <span>${escapeHtml(seg.role.toUpperCase())} #${seg.segment_id}</span>
        <span>${dur.toFixed(1)}s</span>
      </button>`;
    })
    .join("");

  els.timelineTrackSegments.querySelectorAll(".tl-block").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = Number(btn.dataset.segId);
      const seg = plan.segments.find((s) => s.segment_id === id);
      if (!seg) return;
      selectedSegmentId = id;
      renderTimeline();
      inspectSegment(seg);
      if (activeViewMode === "source" && els.studioVideoPlayer && !els.studioVideoPlayer.classList.contains("hidden")) {
        els.studioVideoPlayer.currentTime = seg.start_sec;
      }
    });
  });
}

function inspectSegment(seg) {
  if (!els.segmentInspector) return;
  const kw = (seg.highlight_words || []).join(", ") || "Không có";
  els.segmentInspector.innerHTML = `
    <div class="glance-list">
      <div class="glance-row"><span>Phân đoạn</span><strong>#${seg.segment_id} (${escapeHtml(seg.role.toUpperCase())})</strong></div>
      <div class="glance-row"><span>Thời gian</span><strong>${seg.start_sec.toFixed(2)}s → ${seg.end_sec.toFixed(2)}s</strong></div>
      <div class="glance-row"><span>Zoom</span><strong>${seg.zoom_scale.toFixed(2)}x</strong></div>
      <div class="glance-row"><span>Chuyển cảnh</span><strong>${escapeHtml(seg.transition_in)}</strong></div>
      <div class="glance-row"><span>Từ khóa nhấn</span><strong>${escapeHtml(kw)}</strong></div>
    </div>
    <p class="muted-sm" style="margin-top:8px;">${escapeHtml(seg.text_preview || seg.reason || "")}</p>
  `;
}

async function runStudioAnalysis() {
  if (!activeVideoPath) {
    showToast("Hãy chọn hoặc tải lên một video từ Kho Media trước.", "err");
    return;
  }
  els.studioAnalyzeStatus.textContent = "Đang phân tích hình ảnh, âm thanh & phụ đề...";
  try {
    const { data } = await apiFetch(
      "/api/analyze",
      {
        method: "POST",
        body: JSON.stringify({
          video_path: activeVideoPath,
          enable_asr: Boolean(els.chkStudioAsr?.checked),
          save_report: true,
        }),
      },
      { timeoutMs: 120000 }
    );
    lastAnalysisData = data;
    const meta = data.metadata || {};
    const vis = data.visual || {};
    const ed = data.editing || {};
    const aud = data.audio || {};

    els.anResFps.textContent = `${meta.width || 0}×${meta.height || 0} • ${meta.fps || 0}fps`;
    els.anScenes.textContent = `${ed.total_scenes || 0} cảnh (${ed.cuts_per_minute || 0} c/m)`;
    els.anAudio.textContent = aud.has_audio ? `${aud.loudness_lufs} LUFS / ${aud.estimated_bpm} BPM` : "Không có";
    els.anSilence.textContent = `${(aud.silence_intervals || []).length} đoạn (${Math.round((aud.speech_ratio || 0) * 100)}% thoại)`;

    const swatches = (vis.dominant_colors || [])
      .map((hex) => `<span class="chip"><span class="color-dot" style="background:${escapeHtml(hex)}"></span>${escapeHtml(hex)}</span>`)
      .join("");
    els.anColorsRow.innerHTML = `${swatches}<span class="chip">Tone: ${escapeHtml(vis.color_tone_label || "neutral")}</span><span class="chip">Camera: ${escapeHtml(vis.camera_motion_level || "static")}</span>`;

    els.studioAnalysisOutput.textContent = JSON.stringify(data, null, 2);
    els.studioAnalyzeStatus.textContent = `Hoàn tất trong ${data.analysis_duration_sec}s (${aud.asr_backend}).`;
    renderTimeline();
    showToast("Phân tích video hoàn tất!", "ok");
  } catch (err) {
    els.studioAnalyzeStatus.textContent = `Lỗi: ${err.message}`;
    showToast(`Lỗi phân tích: ${err.message}`, "err");
  }
}

async function selectProfile(profileName) {
  selectedProfileName = profileName;
  if (els.studioPlanProfile) els.studioPlanProfile.value = profileName;
  if (els.stageActiveStyle) els.stageActiveStyle.textContent = `Style: ${profileName}`;

  document.querySelectorAll(".profile-card").forEach((el) => {
    el.classList.toggle("active", el.dataset.profileName === profileName);
  });

  try {
    const { data } = await apiFetch(`/api/profiles/${encodeURIComponent(profileName)}`);
    els.profileDetailOutput.textContent = JSON.stringify(data, null, 2);
    const pacing = data.pacing || {};
    const sub = data.subtitle_rules || {};
    const aud = data.audio_rules || {};
    els.profileRulesGlance.innerHTML = `
      <div class="glance-row"><span>Nhịp cắt mục tiêu</span><strong>${pacing.cuts_per_minute_target || 24} cuts/phút</strong></div>
      <div class="glance-row"><span>Phụ đề</span><strong>${escapeHtml(sub.font_family || "Montserrat")} (${escapeHtml(sub.highlight_color || "#FFD400")})</strong></div>
      <div class="glance-row"><span>Audio Ducking</span><strong>${aud.ducking?.enabled ? "Bật" : "Tắt"} (${aud.target_voice_lufs || -14} LUFS)</strong></div>
    `;
  } catch (_) {
    // Keep existing detail
  }
}

async function loadProfiles() {
  try {
    const { data } = await apiFetch("/api/profiles");
    profilesCache = data.profiles || [];
    if (els.studioPlanProfile) {
      els.studioPlanProfile.innerHTML = profilesCache
        .map((p) => `<option value="${escapeHtml(p.profile_name)}">${escapeHtml(p.display_name)} (${escapeHtml(p.default_aspect_ratio)})</option>`)
        .join("");
    }
    if (!profilesCache.length) {
      els.profilesList.innerHTML = '<p class="muted-sm">Chưa có profile nào.</p>';
      return;
    }
    els.profilesList.innerHTML = profilesCache
      .map(
        (p) => `
      <button type="button" class="profile-card ${p.profile_name === selectedProfileName ? "active" : ""}" data-profile-name="${escapeHtml(p.profile_name)}">
        <div class="card-main">
          <div class="card-title">${escapeHtml(p.display_name)}</div>
          <div class="card-sub">${escapeHtml(p.profile_name)} • ${escapeHtml(p.default_aspect_ratio)}</div>
        </div>
        <span class="chip ${p.files_complete ? "ok" : "err"}">${p.files_complete ? "5 file" : "Thiếu"}</span>
      </button>`
      )
      .join("");

    els.profilesList.querySelectorAll(".profile-card").forEach((btn) => {
      btn.addEventListener("click", () => selectProfile(btn.dataset.profileName));
    });
    const initial = profilesCache.some((p) => p.profile_name === selectedProfileName)
      ? selectedProfileName
      : profilesCache[0].profile_name;
    await selectProfile(initial);
  } catch (err) {
    els.profilesList.innerHTML = `<p class="muted-sm">Lỗi tải profiles: ${escapeHtml(err.message)}</p>`;
  }
}

async function handleLearnStyle(event) {
  event.preventDefault();
  if (!activeVideoPath) {
    showToast("Hãy chọn video mẫu trong Kho Media trước.", "err");
    return;
  }
  const profileName = els.learnProfileName.value.trim();
  if (!profileName) return;

  try {
    const { data } = await apiFetch(
      "/api/profiles/learn",
      {
        method: "POST",
        body: JSON.stringify({
          profile_name: profileName,
          display_name: els.learnDisplayName.value.trim(),
          sample_video_path: activeVideoPath,
          overwrite: Boolean(els.chkLearnOverwrite?.checked),
          enable_asr: Boolean(els.chkStudioAsr?.checked),
          use_claude: true,
        }),
      },
      { timeoutMs: 120000 }
    );
    els.studioLearnOutput.textContent = JSON.stringify(data, null, 2);
    els.studioLearnForm.reset();
    selectedProfileName = data.profile.profile_name;
    await loadProfiles();
    showToast(`Đã học xong phong cách '${selectedProfileName}'!`, "ok");
  } catch (err) {
    showToast(`Lỗi học Style: ${err.message}`, "err");
  }
}

async function handleCreateProfile(event) {
  event.preventDefault();
  try {
    const { data } = await apiFetch("/api/profiles/create", {
      method: "POST",
      body: JSON.stringify({
        profile_name: els.newProfileName.value.trim(),
        display_name: els.newProfileDisplay.value.trim(),
        default_aspect_ratio: els.newProfileRatio.value,
      }),
    });
    els.createProfileForm.reset();
    els.createProfileStatus.textContent = `Đã tạo '${data.profile.profile_name}'.`;
    await loadProfiles();
    showToast(`Đã tạo profile '${data.profile.profile_name}'`, "ok");
  } catch (err) {
    els.createProfileStatus.textContent = err.message;
    showToast(`Lỗi tạo profile: ${err.message}`, "err");
  }
}

async function checkSelectedProfileIntegrity() {
  if (!selectedProfileName) return;
  try {
    const { data } = await apiFetch(`/api/profiles/${encodeURIComponent(selectedProfileName)}/integrity`);
    els.profileDetailOutput.textContent = JSON.stringify(data, null, 2);
  } catch (err) {
    showToast(err.message, "err");
  }
}

async function exportSelectedProfileYaml() {
  if (!selectedProfileName) return;
  try {
    const { data } = await apiFetch(`/api/profiles/${encodeURIComponent(selectedProfileName)}/yaml`);
    els.profileDetailOutput.textContent = data.yaml || "";
  } catch (err) {
    showToast(err.message, "err");
  }
}

async function loadPersistentMemory() {
  try {
    const { data } = await apiFetch("/api/memory");
    const prefs = data.preferences || [];
    els.memoryPrefsList.innerHTML = prefs.length
      ? prefs
          .map(
            (p) => `
          <div class="media-card">
            <div class="card-main">
              <div class="card-title">${escapeHtml(p.rule_text)}</div>
              <div class="card-sub">${escapeHtml(p.category)}</div>
            </div>
            <button type="button" class="btn btn-danger-outline btn-xs btn-del-pref" data-pref-id="${escapeHtml(p.id)}">Xóa</button>
          </div>`
          )
          .join("")
      : '<p class="muted-sm">Chưa có quy tắc nào được lưu.</p>';

    els.memoryPrefsList.querySelectorAll(".btn-del-pref").forEach((btn) => {
      btn.addEventListener("click", async () => {
        try {
          await apiFetch(`/api/memory/preferences/${encodeURIComponent(btn.dataset.prefId)}`, {
            method: "DELETE",
          });
          await loadPersistentMemory();
        } catch (err) {
          showToast(err.message, "err");
        }
      });
    });

    const assets = data.assets || {};
    els.memoryAssetsBadges.innerHTML = `
      <span class="chip">BGM: ${(assets.bgm || []).length}</span>
      <span class="chip">SFX: ${(assets.sfx || []).length}</span>
      <span class="chip">B-roll: ${(assets.broll || []).length}</span>
      <span class="chip">Fonts: ${(assets.fonts || []).length}</span>
    `;
  } catch (_) {
    // Silent fallback
  }
}

async function handleAddMemoryPref(event) {
  event.preventDefault();
  const ruleText = els.memoryPrefText.value.trim();
  if (!ruleText) return;
  try {
    await apiFetch("/api/memory/preferences", {
      method: "POST",
      body: JSON.stringify({ rule_text: ruleText, category: els.memoryPrefCategory.value }),
    });
    els.memoryPrefForm.reset();
    await loadPersistentMemory();
    showToast("Đã lưu quy tắc AI.", "ok");
  } catch (err) {
    showToast(err.message, "err");
  }
}

async function createEditingPlan() {
  if (!activeVideoPath) {
    showToast("Hãy chọn một video từ Kho Media trước.", "err");
    return;
  }
  const profileName = els.studioPlanProfile?.value || selectedProfileName || "sample_viral_tiktok";
  els.studioPlanSummary.textContent = `Đang lập kế hoạch dựng (${targetAspectRatio}) theo phong cách '${profileName}'...`;
  try {
    const { data } = await apiFetch(
      "/api/plan/create",
      {
        method: "POST",
        body: JSON.stringify({
          input_video_path: activeVideoPath,
          profile_name: profileName,
          target_aspect_ratio: targetAspectRatio,
          enable_asr: Boolean(els.chkStudioAsr?.checked),
          use_claude: true,
        }),
      },
      { timeoutMs: 120000 }
    );
    const plan = data.plan;
    lastEditingPlan = plan;
    selectedSegmentId = plan.segments?.[0]?.segment_id || null;
    if (plan.segments?.[0]) inspectSegment(plan.segments[0]);
    applyRbacUi();

    els.studioPlanSummary.textContent =
      `${plan.segments.length} phân đoạn • Thời lượng sau cắt: ${plan.estimated_output_duration_sec}s (đã bỏ ${plan.removed_silence_sec}s lặng)`;
    renderTimeline();
    await loadVideoHistory();
    showToast("Đã lập xong kế hoạch dựng AI!", "ok");
  } catch (err) {
    els.studioPlanSummary.textContent = `Lỗi: ${err.message}`;
    showToast(`Lỗi lập Plan: ${err.message}`, "err");
  }
}

async function renderRoughCut() {
  if (!lastEditingPlan) {
    showToast("Hãy lập kế hoạch AI trước khi xuất video.", "err");
    return;
  }
  const useSubtitles = Boolean(els.chkFullSubtitles?.checked ?? true);
  const useAudioMix = Boolean(els.chkFullAudio?.checked ?? true);
  const useColorTrans = Boolean(els.chkFullColor?.checked ?? true);
  const isRoughCutOnly = !useSubtitles && !useAudioMix && !useColorTrans;
  const endpoint = isRoughCutOnly ? "/api/editor/rough-cut" : "/api/editor/render";
  const bodyPayload = isRoughCutOnly
    ? {
        plan: lastEditingPlan,
        preview: Boolean(els.chkRoughcutPreview?.checked),
        auto_export: Boolean(els.chkRoughcutExport?.checked),
      }
    : {
        plan: lastEditingPlan,
        preview: Boolean(els.chkRoughcutPreview?.checked),
        auto_export: Boolean(els.chkRoughcutExport?.checked),
        enable_subtitles: useSubtitles,
        enable_audio_mix: useAudioMix,
        enable_color_grading: useColorTrans,
        enable_transitions: useColorTrans,
        enable_broll: useColorTrans,
        auto_repair: Boolean(els.chkFullRepair?.checked ?? true),
      };

  showToast("Đang dựng & xuất video bằng FFmpeg...", "info");
  try {
    const { data } = await apiFetch(
      endpoint,
      {
        method: "POST",
        body: JSON.stringify(bodyPayload),
      },
      { timeoutMs: 300000 }
    );
    renderedVideoPath = data.exported_path || data.output_path;
    lastQcReport = data.qc_report || null;
    els.btnViewRendered.disabled = false;
    if (els.btnRunQc) els.btnRunQc.disabled = false;
    if (els.btnSaveRenderedToFolder) els.btnSaveRenderedToFolder.disabled = false;
    loadVideoIntoPlayer(renderedVideoPath, "rendered");
    if (data.qc_report) renderQcReport(data.qc_report);
    await Promise.all([loadWorkspaceFiles(), loadVideoHistory()]);
    if (userLocalDirHandle && els.chkAutoSaveBrowserFolder?.checked) {
      await saveArtifactToUserLocalFolder(renderedVideoPath, null, lastQcReport);
    }
    const qcTag = data.qc_score != null ? `, QC ${data.qc_score}%` : "";
    showToast(
      `Xuất video thành công (${data.width}×${data.height}, ${data.duration_sec}s${qcTag})!`,
      "ok"
    );
  } catch (err) {
    showToast(`Lỗi xuất video: ${err.message}`, "err");
  }
}

function updateDiagnosticsBanner(workspaceData) {
  if (!els.studioDiagnosticsBanner || !workspaceData) return;
  const warnings = [];
  if (!workspaceData.ffmpeg_available) {
    warnings.push("Thiếu FFmpeg trong PATH/imageio-ffmpeg — không thể render video trên máy này.");
  }
  if (!workspaceData.claude_api_configured) {
    warnings.push("Chưa cấu hình ANTHROPIC_API_KEY — AI Planner sẽ chạy ở chế độ Heuristic Fallback.");
  }
  if (!warnings.length) {
    els.studioDiagnosticsBanner.className = "diagnostics-banner hidden";
    els.studioDiagnosticsBanner.textContent = "";
    return;
  }
  els.studioDiagnosticsBanner.className = `diagnostics-banner ${workspaceData.ffmpeg_available ? "" : "err"}`;
  els.studioDiagnosticsBanner.textContent = warnings.join(" • ");
}

function renderQcReport(report) {
  if (!els.qcChecksList || !els.qcScoreBadge || !report) return;
  const passed = Boolean(report.overall_passed);
  els.qcScoreBadge.textContent = `${report.score ?? 0}% ${passed ? "PASS" : "WARN"}`;
  els.qcScoreBadge.className = `chip ${passed ? "ok" : "err"}`;

  const checks = report.checks || [];
  els.qcChecksList.innerHTML = checks.length
    ? checks
        .map(
          (c) => `
      <div class="glance-row" title="${escapeHtml(c.detail)}">
        <span>${escapeHtml(c.name)}</span>
        <strong style="color:${c.passed ? "var(--ok)" : "var(--err)"}">${c.passed ? "PASS" : "FAIL"}</strong>
      </div>`
        )
        .join("")
    : '<p class="muted-sm">Không có chi tiết QC.</p>';
}

function updateJobProgress(visible, pct = 0, label = "") {
  if (!els.jobProgressBox) return;
  els.jobProgressBox.classList.toggle("hidden", !visible);
  if (!visible) return;
  const clamped = Math.max(0, Math.min(100, Math.round(Number(pct || 0))));
  if (els.jobProgressBar) els.jobProgressBar.style.width = `${clamped}%`;
  if (els.jobProgressPct) els.jobProgressPct.textContent = `${clamped}%`;
  if (els.jobProgressLabel && label) els.jobProgressLabel.textContent = label;
}

const STAGE_LABELS = {
  analyze: "Đang phân tích video & ASR...",
  plan: "Đang lập kế hoạch Hook–Main–Ending...",
  render: "Đang render FFmpeg đa lớp...",
  qc: "Đang kiểm tra QC 8 hạng mục...",
  export: "Đang lưu file & QC report...",
};

async function runOneClickEdit() {
  if (!activeVideoPath) {
    showToast("Hãy chọn một video từ Kho Media trước.", "err");
    return;
  }
  const profileName = els.studioPlanProfile?.value || selectedProfileName || "sample_viral_tiktok";
  updateJobProgress(true, 5, `Đang khởi tạo job (${profileName})...`);
  showToast(`Đang chạy One-Click Edit nền (${profileName}, ${targetAspectRatio})...`, "info");
  try {
    const { data: queued } = await apiFetch("/api/jobs/one-click-async", {
      method: "POST",
      body: JSON.stringify({
        input_video_path: activeVideoPath,
        profile_name: profileName,
        target_aspect_ratio: targetAspectRatio,
        preview: Boolean(els.chkRoughcutPreview?.checked),
        auto_export: Boolean(els.chkRoughcutExport?.checked),
        enable_asr: Boolean(els.chkStudioAsr?.checked ?? true),
        use_claude: true,
        auto_repair: Boolean(els.chkFullRepair?.checked ?? true),
      }),
    });

    const jobId = queued.job_id;
    let finalJob = queued;
    for (let i = 0; i < 300; i += 1) {
      await new Promise((r) => setTimeout(r, 1200));
      const { data: jobState } = await apiFetch(`/api/jobs/${encodeURIComponent(jobId)}`);
      finalJob = jobState;
      const stageText = STAGE_LABELS[jobState.current_stage] || (jobState.status === "completed" ? "Hoàn tất!" : "Đang xử lý...");
      updateJobProgress(true, jobState.progress_percent ?? 0, stageText);
      if (jobState.status === "completed" || jobState.status === "failed") {
        break;
      }
    }

    if (finalJob.status === "failed") {
      throw new Error(finalJob.error_message || `Job thất bại tại bước ${finalJob.failed_stage}`);
    }
    if (finalJob.plan) {
      lastEditingPlan = finalJob.plan;
      renderTimeline();
    }
    renderedVideoPath = finalJob.exported_path || finalJob.rendered_path || "";
    lastQcReport = finalJob.qc_report || null;
    if (renderedVideoPath) {
      els.btnViewRendered.disabled = false;
      if (els.btnRunQc) els.btnRunQc.disabled = false;
      if (els.btnSaveRenderedToFolder) els.btnSaveRenderedToFolder.disabled = false;
      loadVideoIntoPlayer(renderedVideoPath, "rendered");
    }
    if (lastQcReport) renderQcReport(lastQcReport);
    await Promise.all([loadWorkspaceFiles(), loadVideoHistory(), loadBatchJobs()]);
    if (renderedVideoPath && userLocalDirHandle && els.chkAutoSaveBrowserFolder?.checked) {
      await saveArtifactToUserLocalFolder(renderedVideoPath, null, lastQcReport);
    }
    showToast(`One-Click Edit hoàn tất! (QC ${finalJob.qc_score ?? 100}%)`, "ok");
  } catch (err) {
    updateJobProgress(false);
    showToast(`Lỗi One-Click Edit: ${err.message}`, "err");
  }
}

async function runManualQcInspect() {
  if (!renderedVideoPath) return;
  try {
    const { data } = await apiFetch("/api/qc/inspect", {
      method: "POST",
      body: JSON.stringify({
        video_path: renderedVideoPath,
        plan: lastEditingPlan,
        preview: Boolean(els.chkRoughcutPreview?.checked),
      }),
    });
    renderQcReport(data);
    showToast(`QC hoàn tất: ${data.score}%`, data.overall_passed ? "ok" : "err");
  } catch (err) {
    showToast(`Lỗi QC: ${err.message}`, "err");
  }
}

async function listProfileBackups() {
  if (!selectedProfileName) return;
  try {
    const { data } = await apiFetch(`/api/profiles/${encodeURIComponent(selectedProfileName)}/backups`);
    const backups = data.backups || [];
    if (els.profileBackupSelect) {
      els.profileBackupSelect.innerHTML = backups.length
        ? backups.map((b) => `<option value="${escapeHtml(b)}">${escapeHtml(b)}</option>`).join("")
        : '<option value="">-- Chưa có backup --</option>';
    }
    showToast(`Tìm thấy ${backups.length} bản backup cho '${selectedProfileName}'.`, "info");
  } catch (err) {
    showToast(err.message, "err");
  }
}

async function rollbackSelectedProfile() {
  const backupName = els.profileBackupSelect?.value || "";
  if (!selectedProfileName || !backupName) {
    showToast("Chọn một bản backup trước khi Rollback.", "err");
    return;
  }
  try {
    const { data } = await apiFetch(
      `/api/profiles/${encodeURIComponent(selectedProfileName)}/rollback`,
      { method: "POST", body: JSON.stringify({ backup_name: backupName }) }
    );
    els.profileDetailOutput.textContent = JSON.stringify(data.profile, null, 2);
    await loadProfiles();
    showToast(`Đã khôi phục '${selectedProfileName}' từ ${backupName}.`, "ok");
  } catch (err) {
    showToast(`Lỗi rollback: ${err.message}`, "err");
  }
}

async function loadBatchJobs() {
  if (!els.jobsList) return;
  try {
    const { data } = await apiFetch("/api/jobs");
    const jobs = data.jobs || [];
    els.jobsList.innerHTML = jobs.length
      ? jobs
          .map(
            (j) => `
        <div class="media-card">
          <div class="card-main">
            <div class="card-title">${escapeHtml(j.job_id)} • ${escapeHtml(j.status)}</div>
            <div class="card-sub">${escapeHtml(j.profile_name)} (${escapeHtml(j.target_aspect_ratio)}) • QC ${j.qc_score ?? "--"}%</div>
          </div>
          ${j.status === "failed" ? `<button type="button" class="btn btn-soft btn-xs btn-resume-job" data-job-id="${escapeHtml(j.job_id)}">Resume</button>` : `<span class="chip ${j.status === "completed" ? "ok" : ""}">${escapeHtml(j.status)}</span>`}
        </div>`
          )
          .join("")
      : '<p class="muted-sm">Chưa có job batch nào.</p>';

    els.jobsList.querySelectorAll(".btn-resume-job").forEach((btn) => {
      btn.addEventListener("click", async () => {
        try {
          await apiFetch(`/api/jobs/${encodeURIComponent(btn.dataset.jobId)}/resume`, { method: "POST" }, { timeoutMs: 300000 });
          await loadBatchJobs();
          showToast(`Đã resume job ${btn.dataset.jobId}`, "ok");
        } catch (err) {
          showToast(err.message, "err");
        }
      });
    });
  } catch (_) {
    // Silent fallback
  }
}

async function runBatchJobs() {
  const profileName = els.studioPlanProfile?.value || selectedProfileName || "sample_viral_tiktok";
  showToast(`Đang đưa toàn bộ video vào hàng đợi Batch (${profileName})...`, "info");
  try {
    const { data } = await apiFetch("/api/jobs/batch-async", {
      method: "POST",
      body: JSON.stringify({
        profile_name: profileName,
        target_aspect_ratio: targetAspectRatio,
        preview: Boolean(els.chkRoughcutPreview?.checked),
        auto_export: Boolean(els.chkRoughcutExport?.checked),
        enable_asr: Boolean(els.chkStudioAsr?.checked ?? true),
        use_claude: true,
        auto_repair: Boolean(els.chkFullRepair?.checked ?? true),
      }),
    });
    await loadBatchJobs();
    if (!data.total_videos) {
      showToast("Thư mục input/ cá nhân hiện chưa có video nào.", "info");
      return;
    }
    const targetIds = new Set((data.jobs || []).map((j) => j.job_id));
    for (let i = 0; i < 300; i += 1) {
      await new Promise((r) => setTimeout(r, 1500));
      const { data: listRes } = await apiFetch("/api/jobs");
      await loadBatchJobs();
      const tracked = (listRes.jobs || []).filter((j) => targetIds.has(j.job_id));
      const finished = tracked.filter((j) => j.status === "completed" || j.status === "failed");
      if (tracked.length && finished.length === tracked.length) {
        const okCount = tracked.filter((j) => j.status === "completed").length;
        await Promise.all([loadWorkspaceFiles(), loadVideoHistory()]);
        showToast(`Batch hoàn tất: ${okCount}/${tracked.length} video thành công.`, "ok");
        return;
      }
    }
  } catch (err) {
    showToast(`Lỗi Batch: ${err.message}`, "err");
  }
}

/* ============================================================
   Per-User Local Folder Picker (File System Access API + IDB)
   ============================================================ */
function openFsDb() {
  return new Promise((resolve, reject) => {
    if (!window.indexedDB) {
      reject(new Error("IndexedDB unavailable"));
      return;
    }
    const req = indexedDB.open("videoai_fs_handles", 1);
    req.onupgradeneeded = () => {
      if (!req.result.objectStoreNames.contains("handles")) {
        req.result.createObjectStore("handles");
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

async function saveDirHandleToIdb(key, handle) {
  try {
    const db = await openFsDb();
    const tx = db.transaction("handles", "readwrite");
    tx.objectStore("handles").put(handle, key);
  } catch (_) {
    // Ignore IDB failures on restricted origins
  }
}

async function loadDirHandleFromIdb(key) {
  try {
    const db = await openFsDb();
    return await new Promise((resolve) => {
      const tx = db.transaction("handles", "readonly");
      const req = tx.objectStore("handles").get(key);
      req.onsuccess = () => resolve(req.result || null);
      req.onerror = () => resolve(null);
    });
  } catch (_) {
    return null;
  }
}

function updateUserFolderBadge() {
  if (!els.userLocalFolderBadge) return;
  if (userLocalDirHandle) {
    els.userLocalFolderBadge.textContent = `📁 ${userLocalDirHandle.name}`;
    els.userLocalFolderBadge.className = "chip ok";
  } else {
    els.userLocalFolderBadge.textContent = "Chưa chọn thư mục";
    els.userLocalFolderBadge.className = "chip";
  }
}

async function restoreUserLocalFolder() {
  if (!currentUser || !window.showDirectoryPicker) return;
  const saved = await loadDirHandleFromIdb(`dir_${currentUser.id}`);
  if (saved) {
    userLocalDirHandle = saved;
    updateUserFolderBadge();
  }
}

async function pickUserLocalFolder() {
  if (!window.showDirectoryPicker) {
    showToast(
      "Trình duyệt này chưa hỗ trợ chọn thư mục trực tiếp (hãy dùng Chrome/Edge, hoặc dùng tải về tự động).",
      "info"
    );
    return;
  }
  try {
    const handle = await window.showDirectoryPicker({
      id: "videoai_user_export",
      mode: "readwrite",
    });
    userLocalDirHandle = handle;
    updateUserFolderBadge();
    if (currentUser) {
      await saveDirHandleToIdb(`dir_${currentUser.id}`, handle);
    }
    showToast(`Đã chọn thư mục lưu trên máy bạn: ${handle.name}`, "ok");
  } catch (err) {
    if (err?.name !== "AbortError") {
      showToast(`Không chọn được thư mục: ${err.message}`, "err");
    }
  }
}

async function resolveUniqueHandleName(dirHandle, desiredName) {
  const dot = desiredName.lastIndexOf(".");
  const stem = dot > 0 ? desiredName.slice(0, dot) : desiredName;
  const ext = dot > 0 ? desiredName.slice(dot) : "";
  let candidate = desiredName;
  for (let idx = 2; idx < 200; idx += 1) {
    try {
      await dirHandle.getFileHandle(candidate, { create: false });
      candidate = `${stem}_v${idx}${ext}`;
    } catch (_) {
      return candidate;
    }
  }
  return `${stem}_${Date.now()}${ext}`;
}

function triggerBrowserDownload(streamUrl, filename) {
  const a = document.createElement("a");
  a.href = streamUrl;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
}

async function saveArtifactToUserLocalFolder(videoPath, customFilename = null, qcReportObj = null) {
  if (!videoPath) return;
  const cleanName = customFilename || String(videoPath).split(/[\\/]/).pop() || "video_edited.mp4";
  const streamUrl = buildUrl(
    `/api/media/stream?path=${encodeURIComponent(videoPath)}&token=${encodeURIComponent(authToken)}`
  );

  if (!userLocalDirHandle || !window.showDirectoryPicker) {
    triggerBrowserDownload(streamUrl, cleanName);
    showToast(`Đang tải về máy: ${cleanName}`, "info");
    return;
  }

  try {
    let perm = await userLocalDirHandle.queryPermission({ mode: "readwrite" });
    if (perm !== "granted") {
      perm = await userLocalDirHandle.requestPermission({ mode: "readwrite" });
    }
    if (perm !== "granted") {
      throw new Error("Chưa được cấp quyền ghi vào thư mục đã chọn.");
    }

    const res = await fetch(streamUrl);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const blob = await res.blob();

    const uniqueName = await resolveUniqueHandleName(userLocalDirHandle, cleanName);
    const fileHandle = await userLocalDirHandle.getFileHandle(uniqueName, { create: true });
    const writable = await fileHandle.createWritable();
    await writable.write(blob);
    await writable.close();

    if (qcReportObj) {
      const dot = uniqueName.lastIndexOf(".");
      const stem = dot > 0 ? uniqueName.slice(0, dot) : uniqueName;
      const qcHandle = await userLocalDirHandle.getFileHandle(`${stem}.qc_report.json`, { create: true });
      const qcWritable = await qcHandle.createWritable();
      await qcWritable.write(JSON.stringify(qcReportObj, null, 2));
      await qcWritable.close();
    }
    showToast(`Đã lưu trực tiếp vào '${userLocalDirHandle.name}/${uniqueName}'!`, "ok");
  } catch (err) {
    showToast(`Không ghi trực tiếp được (${err.message}), chuyển sang tải về trình duyệt.`, "info");
    triggerBrowserDownload(streamUrl, cleanName);
  }
}

async function browseServerExportDir() {
  try {
    const { data } = await apiFetch("/api/config/export-dir/browse", { method: "POST" }, { timeoutMs: 120000 });
    if (data.config) renderExportConfig(data.config);
    if (data.cancelled) {
      showToast("Đã hủy chọn thư mục máy chủ.", "info");
    } else {
      await loadWorkspaceFiles();
      showToast(`Đã chọn thư mục máy chủ: ${data.config?.export_dir}`, "ok");
    }
  } catch (err) {
    showToast(`Lỗi duyệt thư mục: ${err.message}`, "err");
  }
}

function renderExportConfig(data) {
  els.exportDirInput.value = data.export_dir;
  els.exportExistsBadge.textContent = `Tồn tại: ${data.exists ? "Có" : "Chưa"}`;
  els.exportExistsBadge.className = `chip ${data.exists ? "ok" : "err"}`;
  els.exportWritableBadge.textContent = `Quyền ghi: ${data.writable ? "OK" : "Không"}`;
  els.exportWritableBadge.className = `chip ${data.writable ? "ok" : "err"}`;
  els.exportSourceBadge.textContent = `Nguồn: ${data.source}`;
}

async function loadExportConfig() {
  try {
    const { data } = await apiFetch("/api/config/export-dir");
    renderExportConfig(data);
  } catch (_) {
    // Silent fallback
  }
}

async function saveExportDir(event) {
  event.preventDefault();
  try {
    const { data } = await apiFetch("/api/config/export-dir", {
      method: "POST",
      body: JSON.stringify({ export_dir: els.exportDirInput.value.trim(), create_if_missing: true }),
    });
    renderExportConfig(data);
    await loadWorkspaceFiles();
    showToast("Đã cập nhật thư mục Auto-Export!", "ok");
  } catch (err) {
    showToast(`Lỗi cấu hình thư mục: ${err.message}`, "err");
  }
}

async function testWriteExportFile() {
  try {
    const { data } = await apiFetch("/api/export/test", { method: "POST" });
    els.exportLog.textContent = JSON.stringify(data, null, 2);
    await Promise.all([loadWorkspaceFiles(), loadVideoHistory()]);
    showToast(`Đã ghi file kiểm chứng: ${data.filename}`, "ok");
  } catch (err) {
    showToast(`Lỗi ghi file: ${err.message}`, "err");
  }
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
      <span class="chip">Tổng: ${stats.total ?? 0}</span>
      <span class="chip ok">Hoạt động: ${stats.active ?? 0}</span>
      <span class="chip err">Khóa: ${stats.locked ?? 0}</span>
    `;

    els.adminUsersBody.innerHTML = "";
    (usersRes.data.users || []).forEach((u) => {
      const tr = document.createElement("tr");
      const isSelf = currentUser && u.id === currentUser.id;
      tr.innerHTML = `
        <td><strong>${escapeHtml(u.username)}</strong></td>
        <td>
          <select class="admin-role-select" data-user-id="${u.id}">
            <option value="viewer" ${u.role === "viewer" ? "selected" : ""}>viewer</option>
            <option value="editor" ${u.role === "editor" ? "selected" : ""}>editor</option>
            <option value="admin" ${u.role === "admin" ? "selected" : ""}>admin</option>
          </select>
        </td>
        <td><span class="chip ${u.is_active ? "ok" : "err"}">${u.is_active ? "Mở" : "Khóa"}</span></td>
        <td>
          <button type="button" class="btn btn-xs ${u.is_active ? "btn-danger-outline" : "btn-soft"} admin-status-btn" data-user-id="${u.id}" data-next-active="${u.is_active ? "false" : "true"}" ${isSelf ? "disabled" : ""}>
            ${u.is_active ? "Khóa" : "Mở"}
          </button>
        </td>
      `;
      els.adminUsersBody.appendChild(tr);
    });

    els.adminUsersBody.querySelectorAll(".admin-role-select").forEach((sel) => {
      sel.addEventListener("change", async () => {
        try {
          const { data } = await apiFetch(`/api/admin/users/${sel.dataset.userId}/role`, {
            method: "PATCH",
            body: JSON.stringify({ role: sel.value }),
          });
          showToast(`Đã đổi vai trò '${data.user.username}' → ${data.user.role}`, "ok");
          await loadAdminData();
        } catch (err) {
          showToast(err.message, "err");
          await loadAdminData();
        }
      });
    });

    els.adminUsersBody.querySelectorAll(".admin-status-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        try {
          await apiFetch(`/api/admin/users/${btn.dataset.userId}/status`, {
            method: "PATCH",
            body: JSON.stringify({ is_active: btn.dataset.nextActive === "true" }),
          });
          await loadAdminData();
        } catch (err) {
          showToast(err.message, "err");
        }
      });
    });

    els.adminAuditBody.innerHTML = (logsRes.data.logs || [])
      .slice(0, 25)
      .map(
        (l) => `
      <tr>
        <td><code>${escapeHtml(l.username)}</code></td>
        <td><strong>${escapeHtml(l.action)}</strong></td>
        <td>${escapeHtml(l.detail)}</td>
      </tr>`
      )
      .join("");
  } catch (err) {
    showToast(`Lỗi tải dữ liệu quản trị: ${err.message}`, "err");
  }
}

async function refreshStudioData() {
  const tasks = [
    loadWorkspaceFiles(),
    loadVideoHistory(),
    loadProfiles(),
    loadExportConfig(),
    loadPersistentMemory(),
    restoreUserLocalFolder(),
  ];
  if (hasPerm("users:manage")) tasks.push(loadAdminData());
  await Promise.all(tasks);
}

async function bootstrapSession() {
  let healthy = false;
  try {
    const { data } = await apiFetch("/api/health", {}, { allowAuthRedirect: false });
    healthy = data?.status === "ok";
  } catch (_) {
    healthy = false;
  }

  if (healthy && authToken) {
    try {
      const { data } = await apiFetch("/api/auth/me", {}, { allowAuthRedirect: false });
      enterDashboard(data);
      return;
    } catch (_) {
      setAuthToken("");
    }
  }
  switchAuthTab(bootstrapData?.default_view === "login" ? "login" : "register");
}

function init() {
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
  });
  els.btnLogout.addEventListener("click", () => logoutToAuth(""));

  document.querySelectorAll("[data-rail-tab]").forEach((btn) => {
    btn.addEventListener("click", () => switchRailTab(btn.dataset.railTab));
  });

  document.querySelectorAll("[data-ratio-btn]").forEach((btn) => {
    btn.addEventListener("click", () => setTargetAspectRatio(btn.dataset.ratioBtn));
  });

  document.querySelectorAll("[data-video-tab]").forEach((btn) => {
    btn.addEventListener("click", () => {
      activeVideoTab = btn.dataset.videoTab;
      document.querySelectorAll("[data-video-tab]").forEach((b) => {
        b.classList.toggle("active", b === btn);
      });
      renderVideoHistoryList();
    });
  });

  els.btnViewSource.addEventListener("click", () => {
    if (activeVideoPath) loadVideoIntoPlayer(activeVideoPath, "source");
  });
  els.btnViewRendered.addEventListener("click", () => {
    if (renderedVideoPath) loadVideoIntoPlayer(renderedVideoPath, "rendered");
  });

  els.btnTimelinePlay.addEventListener("click", () => {
    const v = els.studioVideoPlayer;
    if (!v || v.classList.contains("hidden")) return;
    if (v.paused) v.play();
    else v.pause();
  });

  if (els.studioVideoPlayer) {
    els.studioVideoPlayer.addEventListener("timeupdate", () => {
      const v = els.studioVideoPlayer;
      els.timelineTimecode.textContent = `${formatTime(v.currentTime)} / ${formatTime(v.duration || 0)}`;
    });
  }

  els.btnScanFiles.addEventListener("click", loadWorkspaceFiles);
  els.btnStudioUpload.addEventListener("click", uploadStudioVideo);
  els.btnStudioAnalyze.addEventListener("click", runStudioAnalysis);
  els.btnStudioAnalyzeQuick.addEventListener("click", runStudioAnalysis);
  els.btnReloadProfiles.addEventListener("click", loadProfiles);
  els.studioPlanProfile.addEventListener("change", () => selectProfile(els.studioPlanProfile.value));
  els.studioLearnForm.addEventListener("submit", handleLearnStyle);
  els.createProfileForm.addEventListener("submit", handleCreateProfile);
  els.btnCheckProfileIntegrity.addEventListener("click", checkSelectedProfileIntegrity);
  els.btnExportProfileYaml.addEventListener("click", exportSelectedProfileYaml);
  if (els.btnListProfileBackups) els.btnListProfileBackups.addEventListener("click", listProfileBackups);
  if (els.btnRollbackProfile) els.btnRollbackProfile.addEventListener("click", rollbackSelectedProfile);
  els.btnReloadMemory.addEventListener("click", loadPersistentMemory);
  els.memoryPrefForm.addEventListener("submit", handleAddMemoryPref);
  els.btnCreatePlan.addEventListener("click", createEditingPlan);
  els.btnRenderTop.addEventListener("click", renderRoughCut);
  els.btnRenderSide.addEventListener("click", renderRoughCut);
  if (els.btnOneClickEdit) els.btnOneClickEdit.addEventListener("click", runOneClickEdit);
  if (els.btnRunQc) els.btnRunQc.addEventListener("click", runManualQcInspect);
  if (els.btnRunBatch) els.btnRunBatch.addEventListener("click", runBatchJobs);
  if (els.btnReloadJobs) els.btnReloadJobs.addEventListener("click", loadBatchJobs);
  if (els.btnPickUserFolder) els.btnPickUserFolder.addEventListener("click", pickUserLocalFolder);
  if (els.btnSaveRenderedToFolder) {
    els.btnSaveRenderedToFolder.addEventListener("click", () => {
      if (renderedVideoPath) saveArtifactToUserLocalFolder(renderedVideoPath, null, lastQcReport);
    });
  }
  if (els.btnBrowseServerExportDir) {
    els.btnBrowseServerExportDir.addEventListener("click", browseServerExportDir);
  }
  els.exportDirForm.addEventListener("submit", saveExportDir);
  els.btnTestExport.addEventListener("click", testWriteExportFile);
  els.btnReloadAdmin.addEventListener("click", loadAdminData);

  bootstrapSession();
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", init);
} else {
  init();
}
