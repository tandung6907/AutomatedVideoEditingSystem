/**
 * Framemint — AI Video Editing Automation Frontend Controller.
 * Responsive Desktop / Tablet / Mobile Studio with Real Email OTP Verification,
 * Terms Modal, Quota & Data Deletion, Pastel Media Library, Live Async Progress,
 * Per-User Browser Folder Picker, and Full FFmpeg + QC Pipeline.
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
let pendingVerifyEmail = "";
let localAiAssets = { bgm: [], fonts: [] };
let serverExportDirCache = "";
let activeDialogResolver = null;

const ALL_PERMISSION_LABELS = {
  "dashboard:view": "Xem Studio & Media",
  "ping:run": "Kiểm tra kết nối",
  "profile:create": "Tạo & Học mẫu phong cách",
  "export:test": "Phân tích & Dựng Video",
  "export:config": "Đổi thư mục Auto-Export máy chủ",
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
  regTerms: document.getElementById("reg-terms"),
  btnOpenTerms: document.getElementById("btn-open-terms"),
  termsModal: document.getElementById("terms-modal"),
  termsModalBody: document.getElementById("terms-modal-body"),
  btnCloseTerms: document.getElementById("btn-close-terms"),
  btnAcceptTermsModal: document.getElementById("btn-accept-terms-modal"),
  verifyEmailForm: document.getElementById("verify-email-form"),
  verifyTargetEmail: document.getElementById("verify-target-email"),
  verifyOtpCode: document.getElementById("verify-otp-code"),
  btnResendOtp: document.getElementById("btn-resend-otp"),
  loginForm: document.getElementById("login-form"),
  loginIdentifier: document.getElementById("login-identifier"),
  loginPassword: document.getElementById("login-password"),
  authFeedback: document.getElementById("auth-feedback"),

  userHeaderChip: document.getElementById("user-header-chip"),
  userAvatar: document.getElementById("user-avatar"),
  userDisplayName: document.getElementById("user-display-name"),
  userRoleBadge: document.getElementById("user-role-badge"),
  accountPopover: document.getElementById("account-popover"),
  userQuotaSummary: document.getElementById("user-quota-summary"),
  btnWipeAccountData: document.getElementById("btn-wipe-account-data"),
  btnLogout: document.getElementById("btn-logout"),

  activeProjectBadge: document.getElementById("active-project-badge"),
  btnRenderTop: document.getElementById("btn-render-roughcut"),
  btnRenderSide: document.getElementById("btn-render-roughcut-side"),
  btnQuickPreview: document.getElementById("btn-quick-preview"),
  btnMobileAiPill: document.getElementById("btn-mobile-ai-pill"),
  btnMobileDrawer: document.getElementById("btn-mobile-drawer"),
  btnCloseDrawer: document.getElementById("btn-close-drawer"),
  drawerBackdrop: document.getElementById("drawer-backdrop"),
  toolDrawer: document.getElementById("tool-drawer"),
  studioInspector: document.getElementById("studio-inspector"),
  railBtnAdmin: document.getElementById("rail-btn-admin"),

  studioLockNote: document.getElementById("studio-lock-note"),
  uploadDropzone: document.getElementById("upload-dropzone"),
  studioUploadInput: document.getElementById("studio-upload-input"),
  btnStudioUpload: document.getElementById("btn-studio-upload"),
  btnScanFiles: document.getElementById("btn-scan-files"),
  mediaCountBadge: document.getElementById("media-count-badge"),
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
  adminUsersBody: document.getElementById("admin-users-body"),
  adminAuditBody: document.getElementById("admin-audit-body"),

  btnViewSource: document.getElementById("btn-view-source"),
  btnViewRendered: document.getElementById("btn-view-rendered"),
  btnStageDeleteVideo: document.getElementById("btn-stage-delete-video"),
  stageActiveStyle: document.getElementById("stage-active-style"),
  previewCanvasFrame: document.getElementById("preview-canvas-frame"),
  studioVideoPlayer: document.getElementById("studio-video-player"),
  stageEmptyState: document.getElementById("stage-empty-state"),
  stagePreviewCaption: document.getElementById("stage-preview-caption"),

  appDialogModal: document.getElementById("app-dialog-modal"),
  appDialogIcon: document.getElementById("app-dialog-icon"),
  appDialogTitle: document.getElementById("app-dialog-title"),
  appDialogMessage: document.getElementById("app-dialog-message"),
  appDialogDetail: document.getElementById("app-dialog-detail"),
  btnAppDialogClose: document.getElementById("btn-app-dialog-close"),
  btnAppDialogCancel: document.getElementById("btn-app-dialog-cancel"),
  btnAppDialogConfirm: document.getElementById("btn-app-dialog-confirm"),

  exportModal: document.getElementById("export-modal"),
  btnCloseExportModal: document.getElementById("btn-close-export-modal"),
  btnCancelExportModal: document.getElementById("btn-cancel-export-modal"),
  btnExportModalConfirm: document.getElementById("btn-export-modal-confirm"),
  exportModalFilename: document.getElementById("export-modal-filename"),
  radExportExisting: document.getElementById("rad-export-existing"),
  radExportRender: document.getElementById("rad-export-render"),
  exportModalFolderBadge: document.getElementById("export-modal-folder-badge"),
  btnExportModalPickFolder: document.getElementById("btn-export-modal-pick-folder"),
  exportModalServerWrap: document.getElementById("export-modal-server-wrap"),
  chkExportUseServerDir: document.getElementById("chk-export-use-server-dir"),
  exportModalServerDir: document.getElementById("export-modal-server-dir"),
  btnExportModalBrowseServer: document.getElementById("btn-export-modal-browse-server"),

  studioPlanProfile: document.getElementById("studio-plan-profile"),
  btnRefreshAiStatus: document.getElementById("btn-refresh-ai-status"),
  claudeCliStatusBadge: document.getElementById("claude-cli-status-badge"),
  aiPromptInput: document.getElementById("ai-prompt-input"),
  btnAiPromptRun: document.getElementById("btn-ai-prompt-run"),
  btnAiPromptPlan: document.getElementById("btn-ai-prompt-plan"),
  aiPromptResult: document.getElementById("ai-prompt-result"),
  quickOpSelect: document.getElementById("quick-op-select"),
  quickOpFields: document.getElementById("quick-op-fields"),
  btnRunQuickEdit: document.getElementById("btn-run-quick-edit"),
  quickEditResult: document.getElementById("quick-edit-result"),
  btnCreatePlan: document.getElementById("btn-create-plan"),
  btnEstimateCost: document.getElementById("btn-estimate-cost"),
  costEstimateBadge: document.getElementById("cost-estimate-badge"),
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
  btnTimelineCut: document.getElementById("btn-timeline-cut"),
  timelinePlayhead: document.getElementById("timeline-playhead"),
  timelineTimecode: document.getElementById("timeline-timecode"),
  studioPlanSummary: document.getElementById("studio-plan-summary"),
  timelineTrackSegments: document.getElementById("timeline-track-segments"),
  timelineTrackAudio: document.getElementById("timeline-track-audio"),
  timelineTrackScenes: document.getElementById("timeline-track-scenes"),
  toastContainer: document.getElementById("toast-container"),
};

const _utils = typeof window !== "undefined" && window.FramemintUtils ? window.FramemintUtils : null;

function escapeHtml(value) {
  if (_utils) return _utils.escapeHtml(value);
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function formatBytes(bytes) {
  if (_utils) return _utils.formatBytes(bytes);
  const num = Number(bytes || 0);
  if (num < 1024) return `${num} B`;
  if (num < 1024 * 1024) return `${(num / 1024).toFixed(1)} KB`;
  return `${(num / (1024 * 1024)).toFixed(1)} MB`;
}

function formatTime(sec) {
  if (_utils) return _utils.formatTime(sec);
  const s = Math.max(0, Number(sec || 0));
  const mins = Math.floor(s / 60);
  const rem = (s % 60).toFixed(1).padStart(4, "0");
  return `${String(mins).padStart(2, "0")}:${rem}`;
}

function formatClockShort(sec) {
  if (_utils) return _utils.formatClockShort(sec);
  const s = Math.max(0, Math.floor(Number(sec || 0)));
  const mins = Math.floor(s / 60);
  const rem = s % 60;
  return `${String(mins).padStart(2, "0")}:${String(rem).padStart(2, "0")}`;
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
  setTimeout(() => el.remove(), 4200);
}

const DIALOG_ICONS = {
  info: "ℹ",
  ok: "✓",
  warn: "!",
  err: "✕",
};

function closeAppDialog(result) {
  els.appDialogModal?.classList.add("hidden");
  if (activeDialogResolver) {
    const resolve = activeDialogResolver;
    activeDialogResolver = null;
    resolve(result);
  }
}

function openAppDialog({
  title = "Thông báo",
  message = "",
  detail = "",
  tone = "info",
  confirmText = "Đồng ý",
  cancelText = "Hủy",
  showCancel = false,
  danger = false,
} = {}) {
  if (!els.appDialogModal) {
    if (showCancel) return Promise.resolve(window.confirm(message || title));
    window.alert(message || title);
    return Promise.resolve(true);
  }
  if (activeDialogResolver) closeAppDialog(false);

  if (els.appDialogIcon) {
    els.appDialogIcon.className = `dialog-badge ${tone}`;
    els.appDialogIcon.textContent = DIALOG_ICONS[tone] || "ℹ";
  }
  if (els.appDialogTitle) els.appDialogTitle.textContent = title;
  if (els.appDialogMessage) els.appDialogMessage.textContent = message;
  if (els.appDialogDetail) {
    const cleanDetail = String(detail || "").trim();
    els.appDialogDetail.textContent = cleanDetail;
    els.appDialogDetail.classList.toggle("hidden", !cleanDetail);
  }
  if (els.btnAppDialogCancel) {
    els.btnAppDialogCancel.textContent = cancelText;
    els.btnAppDialogCancel.classList.toggle("hidden", !showCancel);
  }
  if (els.btnAppDialogConfirm) {
    els.btnAppDialogConfirm.textContent = confirmText;
    els.btnAppDialogConfirm.className = `btn btn-sm ${danger ? "btn-danger" : "btn-primary"}`;
  }

  els.appDialogModal.classList.remove("hidden");
  return new Promise((resolve) => {
    activeDialogResolver = resolve;
  });
}

function showConfirmModal({
  title = "Xác nhận",
  message = "",
  detail = "",
  confirmText = "Xác nhận",
  cancelText = "Hủy",
  tone = "warn",
  danger = false,
} = {}) {
  return openAppDialog({
    title,
    message,
    detail,
    tone,
    confirmText,
    cancelText,
    showCancel: true,
    danger,
  });
}

function showAlertModal({
  title = "Thông báo",
  message = "",
  detail = "",
  okText = "Đã hiểu",
  tone = "ok",
} = {}) {
  return openAppDialog({
    title,
    message,
    detail,
    tone,
    confirmText: okText,
    showCancel: false,
    danger: false,
  });
}

function normalizeMediaPath(rawPath) {
  return String(rawPath || "").trim().replace(/\\/g, "/").replace(/\/+/g, "/");
}

function mediaBasename(rawPath) {
  const norm = normalizeMediaPath(rawPath);
  const parts = norm.split("/");
  return parts[parts.length - 1] || norm;
}

function isSameMediaPath(a, b) {
  const na = normalizeMediaPath(a);
  const nb = normalizeMediaPath(b);
  if (!na || !nb) return false;
  if (na === nb) return true;
  if (na.endsWith(`/${nb}`) || nb.endsWith(`/${na}`)) return true;
  const uidTag = currentUser ? `/user_${currentUser.id}/` : "";
  if (uidTag) {
    const idxA = na.indexOf(uidTag);
    const idxB = nb.indexOf(uidTag);
    if (idxA !== -1 && idxB !== -1) {
      return na.slice(idxA) === nb.slice(idxB);
    }
  }
  return false;
}

function updateStageDeleteButton() {
  if (!els.btnStageDeleteVideo) return;
  const currentTarget = activeViewMode === "rendered" ? renderedVideoPath : activeVideoPath;
  const canDelete = Boolean(currentTarget) && hasPerm("export:test");
  els.btnStageDeleteVideo.classList.toggle("hidden", !canDelete);
}

function clearRenderedVideoState() {
  renderedVideoPath = "";
  lastQcReport = null;
  if (els.btnViewRendered) els.btnViewRendered.disabled = true;
  if (els.btnRunQc) els.btnRunQc.disabled = true;
  if (els.btnSaveRenderedToFolder) els.btnSaveRenderedToFolder.disabled = true;
  if (els.qcScoreBadge) {
    els.qcScoreBadge.textContent = "--";
    els.qcScoreBadge.className = "chip";
  }
  if (els.qcChecksList) {
    els.qcChecksList.innerHTML = '<p class="muted-sm">Chưa có báo cáo QC.</p>';
  }
}

function clearMainStageVideo() {
  if (els.studioVideoPlayer) {
    try {
      els.studioVideoPlayer.pause();
    } catch (_) {
      // Ignore
    }
    els.studioVideoPlayer.removeAttribute("src");
    els.studioVideoPlayer.load();
    els.studioVideoPlayer.classList.add("hidden");
  }
  els.stageEmptyState?.classList.remove("hidden");
  activeVideoPath = "";
  activeViewMode = "source";
  lastAnalysisData = null;
  lastEditingPlan = null;
  selectedSegmentId = null;
  els.btnViewSource?.classList.add("active");
  els.btnViewRendered?.classList.remove("active");
  if (els.activeProjectBadge) els.activeProjectBadge.textContent = "Video chưa đặt tên";
  if (els.timelineTimecode) els.timelineTimecode.textContent = "00:00.0 / 00:00.0";
  if (els.timelinePlayhead) els.timelinePlayhead.style.left = "22%";
  if (els.studioPlanSummary) {
    els.studioPlanSummary.textContent =
      'Chọn video rồi nhấn "Dựng tự động bằng AI" hoặc ✂ để xem timeline Hook → Main → Ending.';
  }
  if (els.timelineTrackSegments) {
    els.timelineTrackSegments.innerHTML = `
      <div class="tl-demo-seg hook">Hook</div>
      <div class="tl-demo-seg main">Main · Nội dung chính</div>
      <div class="tl-demo-seg ending">Ending</div>
    `;
  }
  if (els.segmentInspector) {
    els.segmentInspector.innerHTML =
      "Nhấp vào một khối trên Timeline bên dưới để xem và nhảy tới phân đoạn đó.";
  }
  updateStageCaption();
  updateStageDeleteButton();
  applyRbacUi();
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
  if (!els.authFeedback) return;
  els.authFeedback.textContent = message;
  els.authFeedback.className = `feedback-box ${isError ? "err" : "ok"}`;
}

function clearAuthFeedback() {
  if (!els.authFeedback) return;
  els.authFeedback.textContent = "";
  els.authFeedback.className = "feedback-box hidden";
}

function switchAuthTab(tabName) {
  const isRegister = tabName === "register";
  const isVerify = tabName === "verify";
  els.tabBtnRegister?.classList.toggle("active", isRegister);
  els.tabBtnLogin?.classList.toggle("active", !isRegister && !isVerify);
  els.registerForm?.classList.toggle("hidden", !isRegister);
  els.loginForm?.classList.toggle("hidden", isRegister || isVerify);
  els.verifyEmailForm?.classList.toggle("hidden", !isVerify);
  clearAuthFeedback();
}

function closeMobileSheets() {
  els.toolDrawer?.classList.remove("open");
  els.studioInspector?.classList.remove("open");
  els.drawerBackdrop?.classList.remove("open");
}

function openDrawerSheet(tabName) {
  switchRailTab(tabName);
  els.studioInspector?.classList.remove("open");
  els.toolDrawer?.classList.add("open");
  els.drawerBackdrop?.classList.add("open");
}

function openInspectorSheet() {
  els.toolDrawer?.classList.remove("open");
  els.studioInspector?.classList.add("open");
  els.drawerBackdrop?.classList.add("open");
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
  updateStageCaption();
}

function updateStageCaption() {
  if (!els.stagePreviewCaption) return;
  const t = els.studioVideoPlayer && !els.studioVideoPlayer.classList.contains("hidden")
    ? els.studioVideoPlayer.currentTime
    : 0;
  els.stagePreviewCaption.textContent = `Xem trước · ${targetAspectRatio} · ${formatClockShort(t)}`;
}

async function apiFetch(path, options = {}, { timeoutMs = 10000, allowAuthRedirect = true } = {}) {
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
  els.btnViewSource?.classList.toggle("active", mode === "source");
  els.btnViewRendered?.classList.toggle("active", mode === "rendered");

  const streamUrl = buildUrl(
    `/api/media/stream?path=${encodeURIComponent(videoPath)}&token=${encodeURIComponent(authToken)}`
  );
  els.studioVideoPlayer.src = streamUrl;
  els.studioVideoPlayer.classList.remove("hidden");
  els.stageEmptyState?.classList.add("hidden");
  els.studioVideoPlayer.load();
  updateStageCaption();
  updateStageDeleteButton();
}

function selectSourceVideo(pathStr, labelName) {
  activeVideoPath = pathStr;
  if (els.activeProjectBadge) els.activeProjectBadge.textContent = labelName || pathStr;
  loadVideoIntoPlayer(pathStr, "source");
  renderMediaLists({ autoSelectFirst: false });
}

function applyRbacUi() {
  if (!currentUser) return;
  els.userHeaderChip?.classList.remove("hidden");
  const initial = (currentUser.full_name || currentUser.username || "U").trim().charAt(0).toUpperCase();
  if (els.userAvatar) els.userAvatar.textContent = initial;
  if (els.userDisplayName) els.userDisplayName.textContent = currentUser.full_name || currentUser.username;
  if (els.userRoleBadge) els.userRoleBadge.textContent = currentUser.role;

  const canOperate = hasPerm("export:test");
  const canCreateProfile = hasPerm("profile:create");
  const canConfigExport = hasPerm("export:config");
  const isAdmin = hasPerm("users:manage");

  els.railBtnAdmin?.classList.toggle("hidden", !isAdmin);
  els.studioLockNote?.classList.toggle("hidden", canOperate);
  if (els.btnStudioUpload) els.btnStudioUpload.disabled = !canOperate;
  if (els.btnStudioAnalyze) els.btnStudioAnalyze.disabled = !canOperate;
  if (els.btnStudioAnalyzeQuick) els.btnStudioAnalyzeQuick.disabled = !canOperate;
  if (els.btnCreatePlan) els.btnCreatePlan.disabled = !canOperate;
  if (els.btnRenderTop) {
    els.btnRenderTop.disabled = !canOperate || (!lastEditingPlan && !activeVideoPath && !renderedVideoPath);
  }
  if (els.btnRenderSide) els.btnRenderSide.disabled = !canOperate || !lastEditingPlan;
  updateStageDeleteButton();
  if (els.btnOneClickEdit) els.btnOneClickEdit.disabled = !canOperate;
  if (els.btnQuickPreview) els.btnQuickPreview.disabled = !canOperate;
  if (els.btnMobileAiPill) els.btnMobileAiPill.disabled = !canOperate;
  if (els.btnAiPromptRun) els.btnAiPromptRun.disabled = !canOperate;
  if (els.btnAiPromptPlan) els.btnAiPromptPlan.disabled = !canOperate;
  if (els.btnRunQuickEdit) els.btnRunQuickEdit.disabled = !canOperate;
  if (els.btnRunBatch) els.btnRunBatch.disabled = !canOperate;
  if (els.btnLearnStyle) els.btnLearnStyle.disabled = !canCreateProfile;
  if (els.btnCreateProfile) els.btnCreateProfile.disabled = !canCreateProfile;
  if (els.btnRollbackProfile) els.btnRollbackProfile.disabled = !canCreateProfile;
  if (els.btnAddMemoryPref) els.btnAddMemoryPref.disabled = !canCreateProfile;

  els.exportConfigLockNote?.classList.toggle("hidden", canConfigExport);
  if (els.exportDirInput) els.exportDirInput.disabled = !canConfigExport;
  if (els.btnBrowseServerExportDir) els.btnBrowseServerExportDir.disabled = !canConfigExport;
  if (els.btnSaveExportDir) els.btnSaveExportDir.disabled = !canConfigExport;
  if (els.btnTestExport) els.btnTestExport.disabled = !canOperate;

  els.adminRestrictedCard?.classList.toggle("hidden", isAdmin);
  els.adminUsersCard?.classList.toggle("hidden", !isAdmin);
  els.adminLogsCard?.classList.toggle("hidden", !isAdmin);
  if (els.restrictedRoleName) els.restrictedRoleName.textContent = currentUser.role;

  const permLabels = bootstrapData?.roles_meta?.permissions || ALL_PERMISSION_LABELS;
  if (els.userPermissionsList) {
    els.userPermissionsList.innerHTML = Object.entries(permLabels)
      .map(([key, label]) => {
        const ok = hasPerm(key);
        return `<span class="chip ${ok ? "ok" : ""}">${ok ? "✓" : "🔒"} ${escapeHtml(label)}</span>`;
      })
      .join("");
  }
}

function enterDashboard(user) {
  currentUser = user;
  els.authView?.classList.add("hidden");
  els.dashboardView?.classList.remove("hidden");
  applyRbacUi();
  switchRailTab(activeRailTab);
  refreshStudioData();
}

function logoutToAuth(reason = "") {
  const previousToken = authToken;
  if (previousToken && !reason) {
    fetch(buildUrl("/api/auth/logout"), {
      method: "POST",
      headers: { Authorization: `Bearer ${previousToken}` },
    }).catch(() => {});
  }
  currentUser = null;
  setAuthToken("");
  els.accountPopover?.classList.add("hidden");
  els.userHeaderChip?.classList.add("hidden");
  els.dashboardView?.classList.add("hidden");
  els.authView?.classList.remove("hidden");
  switchAuthTab(reason ? "login" : (bootstrapData?.default_view === "login" ? "login" : "register"));
  if (reason) showAuthFeedback(reason, true);
}

async function openTermsModal() {
  els.termsModal?.classList.remove("hidden");
  try {
    const { data } = await apiFetch("/api/legal/terms", {}, { allowAuthRedirect: false });
    if (els.termsModalBody) {
      els.termsModalBody.innerHTML = (data.sections || [])
        .map((s) => `<h3>${escapeHtml(s.title)}</h3><p>${escapeHtml(s.content)}</p>`)
        .join("");
    }
  } catch (err) {
    if (els.termsModalBody) els.termsModalBody.textContent = `Không tải được điều khoản: ${err.message}`;
  }
}

async function handleRegister(event) {
  event.preventDefault();
  clearAuthFeedback();
  if (!els.regTerms?.checked) {
    showAuthFeedback("Vui lòng đồng ý Điều khoản sử dụng & Cam kết bản quyền.", true);
    return;
  }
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
          terms_accepted: Boolean(els.regTerms.checked),
        }),
      },
      { allowAuthRedirect: false }
    );
    if (data.email_verification_required) {
      pendingVerifyEmail = data.user.email;
      if (els.verifyTargetEmail) els.verifyTargetEmail.textContent = pendingVerifyEmail;
      switchAuthTab("verify");
      showAuthFeedback(data.message || "Đã gửi mã OTP tới email của bạn.", false);
      return;
    }
    setAuthToken(data.access_token);
    els.registerForm.reset();
    enterDashboard(data.user);
  } catch (err) {
    showAuthFeedback(`Đăng ký thất bại: ${err.message}`, true);
  }
}

async function handleVerifyEmail(event) {
  event.preventDefault();
  clearAuthFeedback();
  try {
    const { data } = await apiFetch(
      "/api/auth/verify-email",
      {
        method: "POST",
        body: JSON.stringify({
          email: pendingVerifyEmail,
          code: els.verifyOtpCode.value.trim(),
        }),
      },
      { allowAuthRedirect: false }
    );
    setAuthToken(data.access_token);
    els.verifyEmailForm?.reset();
    enterDashboard(data.user);
  } catch (err) {
    showAuthFeedback(`Xác thực thất bại: ${err.message}`, true);
  }
}

async function handleResendOtp() {
  if (!pendingVerifyEmail) return;
  try {
    const { data } = await apiFetch(
      "/api/auth/resend-verification",
      { method: "POST", body: JSON.stringify({ email: pendingVerifyEmail }) },
      { allowAuthRedirect: false }
    );
    showAuthFeedback(data.message || "Đã gửi lại mã OTP.", false);
  } catch (err) {
    showAuthFeedback(err.message, true);
  }
}

async function handleLogin(event) {
  event.preventDefault();
  clearAuthFeedback();
  try {
    const identifier = els.loginIdentifier.value.trim();
    const { data } = await apiFetch(
      "/api/auth/login",
      {
        method: "POST",
        body: JSON.stringify({
          identifier,
          password: els.loginPassword.value,
        }),
      },
      { allowAuthRedirect: false }
    );
    setAuthToken(data.access_token);
    els.loginPassword.value = "";
    enterDashboard(data.user);
  } catch (err) {
    if (err.message.includes("Email chưa được xác thực") && els.loginIdentifier.value.includes("@")) {
      pendingVerifyEmail = els.loginIdentifier.value.trim().toLowerCase();
      if (els.verifyTargetEmail) els.verifyTargetEmail.textContent = pendingVerifyEmail;
      switchAuthTab("verify");
    }
    showAuthFeedback(`Đăng nhập thất bại: ${err.message}`, true);
  }
}

function renderMediaLists({ autoSelectFirst = true } = {}) {
  if (!workspaceCache) return;
  const videoRegex = /\.(mp4|mov|mkv|webm|avi)$/i;
  const inputVideos = (workspaceCache.input_files || []).filter((f) => videoRegex.test(f.name));

  if (els.mediaCountBadge) {
    els.mediaCountBadge.textContent = `${inputVideos.length} video`;
  }

  if (!inputVideos.length) {
    els.mediaInputList.innerHTML = '<p class="muted-sm" style="grid-column:1/-1;">Chưa có video nào. Hãy tải video từ máy tính.</p>';
  } else {
    els.mediaInputList.innerHTML = inputVideos
      .map((f, idx) => {
        const uidPrefix = currentUser ? `input/user_${currentUser.id}/${f.name}` : `input/${f.name}`;
        const active = isSameMediaPath(activeVideoPath, uidPrefix) || isSameMediaPath(activeVideoPath, f.path);
        return `
        <div class="thumb-tile ${active ? "active" : ""}" data-src-path="${escapeHtml(uidPrefix)}" data-src-name="${escapeHtml(f.name)}">
          <div class="thumb-art tone-${idx % 4}">
            <button type="button" class="thumb-del-btn" data-del-path="${escapeHtml(uidPrefix)}" data-del-name="${escapeHtml(f.name)}" title="Xóa video">✕</button>
            <span class="thumb-badge">${escapeHtml(formatBytes(f.size_bytes))}</span>
          </div>
          <div class="thumb-name" title="${escapeHtml(f.name)}">${escapeHtml(f.name)}</div>
        </div>`;
      })
      .join("");

    els.mediaInputList.querySelectorAll(".thumb-tile").forEach((tile) => {
      tile.addEventListener("click", (e) => {
        if (e.target.closest(".thumb-del-btn")) return;
        selectSourceVideo(tile.dataset.srcPath, tile.dataset.srcName);
        applyRbacUi();
      });
    });

    els.mediaInputList.querySelectorAll(".thumb-del-btn").forEach((btn) => {
      btn.addEventListener("click", async (e) => {
        e.stopPropagation();
        await deleteUserMediaFile(btn.dataset.delPath, btn.dataset.delName);
      });
    });

    if (autoSelectFirst && !activeVideoPath && inputVideos[0]) {
      const uidPrefix = currentUser ? `input/user_${currentUser.id}/${inputVideos[0].name}` : `input/${inputVideos[0].name}`;
      selectSourceVideo(uidPrefix, inputVideos[0].name);
      applyRbacUi();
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
            <button type="button" class="btn btn-outline btn-xs btn-save-out" data-out-path="${escapeHtml(f.path)}" data-out-name="${escapeHtml(f.name)}">Lưu máy</button>
            <button type="button" class="btn btn-danger-outline btn-xs btn-del-out" data-del-path="${escapeHtml(f.path)}" data-del-name="${escapeHtml(f.name)}">Xóa</button>
          </div>
        </div>`
        )
        .join("")
    : '<p class="muted-sm">Chưa có video thành phẩm nào.</p>';

  els.mediaOutputList.querySelectorAll(".btn-play-out").forEach((btn) => {
    btn.addEventListener("click", () => {
      renderedVideoPath = btn.dataset.outPath;
      if (els.btnViewRendered) els.btnViewRendered.disabled = false;
      if (els.btnRunQc) els.btnRunQc.disabled = false;
      if (els.btnSaveRenderedToFolder) els.btnSaveRenderedToFolder.disabled = false;
      loadVideoIntoPlayer(renderedVideoPath, "rendered");
      applyRbacUi();
    });
  });

  els.mediaOutputList.querySelectorAll(".btn-save-out").forEach((btn) => {
    btn.addEventListener("click", () => {
      saveArtifactToUserLocalFolder(btn.dataset.outPath, btn.dataset.outName, null);
    });
  });

  els.mediaOutputList.querySelectorAll(".btn-del-out").forEach((btn) => {
    btn.addEventListener("click", async () => {
      await deleteUserMediaFile(btn.dataset.delPath, btn.dataset.delName);
    });
  });
}

async function deleteUserMediaFile(pathStr, displayName = "") {
  if (!pathStr) return;
  const label = displayName || mediaBasename(pathStr);
  const confirmed = await showConfirmModal({
    title: "Xác nhận xóa video",
    message: `Bạn có chắc chắn muốn xóa vĩnh viễn video '${label}'?`,
    detail: "File sẽ bị xóa khỏi thư viện lưu trữ và không thể khôi phục.",
    confirmText: "Xóa video",
    cancelText: "Giữ lại",
    tone: "warn",
    danger: true,
  });
  if (!confirmed) return;

  const deletingActive = isSameMediaPath(activeVideoPath, pathStr);
  const deletingRendered = isSameMediaPath(renderedVideoPath, pathStr);
  const playingDeleted =
    (activeViewMode === "source" && deletingActive) ||
    (activeViewMode === "rendered" && deletingRendered);

  if (playingDeleted && els.studioVideoPlayer) {
    try {
      els.studioVideoPlayer.pause();
    } catch (_) {
      // Ignore
    }
    els.studioVideoPlayer.removeAttribute("src");
    els.studioVideoPlayer.load();
  }

  try {
    await apiFetch(`/api/videos/file?path=${encodeURIComponent(pathStr)}`, { method: "DELETE" });
    if (els.studioUploadInput) els.studioUploadInput.value = "";

    if (deletingRendered) {
      clearRenderedVideoState();
    }
    if (deletingActive) {
      clearMainStageVideo();
    } else if (deletingRendered && activeViewMode === "rendered") {
      if (activeVideoPath) {
        loadVideoIntoPlayer(activeVideoPath, "source");
      } else {
        clearMainStageVideo();
      }
    }

    await Promise.all([loadWorkspaceFiles({ autoSelectFirst: false }), loadVideoHistory()]);
    applyRbacUi();
    showToast(`Đã xóa '${label}'.`, "ok");
    await showAlertModal({
      title: "Đã xóa video thành công",
      message: `Video '${label}' đã được xóa khỏi lưu trữ và màn hình chính.`,
      tone: "ok",
      okText: "Đóng",
    });
  } catch (err) {
    if (playingDeleted) {
      const restoreTarget = activeViewMode === "rendered" ? renderedVideoPath : activeVideoPath;
      if (restoreTarget) loadVideoIntoPlayer(restoreTarget, activeViewMode);
    }
    showToast(`Không xóa được video: ${err.message}`, "err");
    await showAlertModal({
      title: "Không xóa được video",
      message: err.message || "Đã xảy ra lỗi khi xóa file.",
      tone: "err",
      okText: "Đóng",
    });
  }
}

async function loadWorkspaceFiles({ autoSelectFirst = true } = {}) {
  try {
    const { data } = await apiFetch("/api/workspace/files");
    workspaceCache = data;
    updateDiagnosticsBanner(data);
    if (data.capabilities && data.capabilities.video_processing_ready === false && els.studioAnalyzeStatus) {
      els.studioAnalyzeStatus.textContent =
        "Đang chạy trên Cloud Web nhẹ — hỗ trợ quản lý media, mẫu & phát video; xử lý FFmpeg chạy trên Worker/Local.";
    }
    renderMediaLists({ autoSelectFirst });
  } catch (err) {
    if (els.mediaInputList) {
      els.mediaInputList.innerHTML = `<p class="muted-sm">Không tải được danh sách file: ${escapeHtml(err.message)}</p>`;
    }
  }
}

async function loadUserQuota() {
  if (!els.userQuotaSummary) return;
  try {
    const { data } = await apiFetch("/api/account/quota");
    if (data.unlimited) {
      els.userQuotaSummary.textContent = `Hôm nay: ${data.daily_jobs_used ?? 0} lượt • Không giới hạn (Admin)`;
    } else {
      els.userQuotaSummary.textContent =
        `Hôm nay: ${data.daily_jobs_used}/${data.daily_jobs_limit} lượt • Tháng: ${data.monthly_minutes_used}/${data.monthly_minutes_limit} phút`;
    }
  } catch (_) {
    // Ignore
  }
}

async function wipeAccountData() {
  const confirmed = await showConfirmModal({
    title: "Xóa toàn bộ dữ liệu cá nhân",
    message: "Thao tác này sẽ xóa toàn bộ video tải lên, bản dựng và lịch sử của bạn.",
    detail: "Dữ liệu sau khi xóa không thể khôi phục.",
    confirmText: "Xóa toàn bộ",
    cancelText: "Hủy",
    tone: "err",
    danger: true,
  });
  if (!confirmed) return;
  try {
    await apiFetch("/api/account/data", { method: "DELETE" });
    clearRenderedVideoState();
    clearMainStageVideo();
    await Promise.all([loadWorkspaceFiles({ autoSelectFirst: false }), loadVideoHistory(), loadUserQuota()]);
    showToast("Đã xóa toàn bộ dữ liệu cá nhân của bạn.", "ok");
    await showAlertModal({
      title: "Đã xóa toàn bộ dữ liệu",
      message: "Toàn bộ video, bản dựng và lịch sử cá nhân của bạn đã được dọn sạch.",
      tone: "ok",
    });
  } catch (err) {
    showToast(`Lỗi xóa dữ liệu: ${err.message}`, "err");
  }
}

function renderVideoHistoryList() {
  if (!els.videoHistoryList) return;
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
    if (els.countDbEditing) els.countDbEditing.textContent = String(videoHistoryCache.editing.length);
    if (els.countDbExported) els.countDbExported.textContent = String(videoHistoryCache.exported.length);
    renderVideoHistoryList();
  } catch (_) {
    // Silent fallback
  }
}

async function uploadStudioVideoFile(file) {
  if (!file) return;
  const formData = new FormData();
  formData.append("file", file);
  showToast(`Đang tải lên '${file.name}'...`, "info");
  try {
    const res = await fetch(buildUrl("/api/videos/upload"), {
      method: "POST",
      headers: authToken ? { Authorization: `Bearer ${authToken}` } : {},
      body: formData,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
    showToast(`Đã tải lên '${data.filename}'`, "ok");
    await loadWorkspaceFiles({ autoSelectFirst: false });
    selectSourceVideo(data.relative_path, data.filename);
    applyRbacUi();
  } catch (err) {
    showToast(`Lỗi tải lên: ${err.message}`, "err");
  } finally {
    if (els.studioUploadInput) els.studioUploadInput.value = "";
  }
}

function renderTimeline() {
  const analysis = lastAnalysisData;
  const plan = lastEditingPlan;

  const totalDur = Number(
    analysis?.metadata?.duration_sec || plan?.structure_summary?.source_duration_sec || 0
  );
  const silences = analysis?.audio?.silence_intervals || [];
  if (els.timelineTrackAudio) {
    els.timelineTrackAudio.innerHTML =
      totalDur > 0 && silences.length
        ? silences
            .map((s) => {
              const leftPct = Math.min(100, (s.start_sec / totalDur) * 100);
              const widthPct = Math.max(1.2, ((s.end_sec - s.start_sec) / totalDur) * 100);
              return `<div class="tl-silence-gap" style="left:${leftPct.toFixed(2)}%;width:${widthPct.toFixed(2)}%;" title="Khoảng lặng ${s.start_sec.toFixed(2)}s - ${s.end_sec.toFixed(2)}s"></div>`;
            })
            .join("")
        : "";
  }

  const scenes = analysis?.editing?.scenes || [];
  if (els.timelineTrackScenes) {
    els.timelineTrackScenes.innerHTML =
      totalDur > 0 && scenes.length
        ? scenes
            .map((sc) => {
              const pct = Math.max(4, (sc.duration_sec / totalDur) * 100);
              return `<div class="tl-scene-block" style="width:${pct.toFixed(2)}%;" title="Cảnh #${sc.index}: ${sc.start_sec}s → ${sc.end_sec}s">Cảnh #${sc.index}</div>`;
            })
            .join("")
        : "";
  }

  if (!els.timelineTrackSegments) return;
  if (!plan || !plan.segments?.length) {
    els.timelineTrackSegments.innerHTML = "";
    return;
  }

  const keptTotal = Math.max(0.1, Number(plan.estimated_output_duration_sec || 1));
  els.timelineTrackSegments.innerHTML = plan.segments
    .map((seg) => {
      const dur = Math.max(0.2, seg.end_sec - seg.start_sec);
      const pct = Math.max(8, (dur / keptTotal) * 100);
      const selectedCls = selectedSegmentId === seg.segment_id ? "selected" : "";
      const roleLabel = seg.role === "main" ? "Main · Nội dung chính" : seg.role.charAt(0).toUpperCase() + seg.role.slice(1);
      return `
      <button type="button" class="tl-block ${escapeHtml(seg.role)} ${selectedCls}" style="flex:${pct.toFixed(2)} 1 auto;" data-seg-id="${seg.segment_id}">
        <span>${escapeHtml(roleLabel)}</span>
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
  const transitions = ["hard_cut", "zoom_punch", "crossfade", "whip_pan", "flash", "dissolve"];
  const transOpts = transitions
    .map(
      (t) =>
        `<option value="${t}" ${seg.transition_in === t ? "selected" : ""}>${t}</option>`
    )
    .join("");
  els.segmentInspector.innerHTML = `
    <div class="glance-list">
      <div class="glance-row"><span>Phân đoạn</span><strong>#${seg.segment_id} (${escapeHtml(seg.role.toUpperCase())})</strong></div>
      <div class="glance-row">
        <span>Bắt đầu (s)</span>
        <input type="number" step="0.1" min="0" class="seg-edit-start" value="${Number(seg.start_sec).toFixed(2)}" style="width:82px;text-align:right;" />
      </div>
      <div class="glance-row">
        <span>Kết thúc (s)</span>
        <input type="number" step="0.1" min="0.1" class="seg-edit-end" value="${Number(seg.end_sec).toFixed(2)}" style="width:82px;text-align:right;" />
      </div>
      <div class="glance-row">
        <span>Zoom (x)</span>
        <input type="number" step="0.05" min="1.0" max="2.5" class="seg-edit-zoom" value="${Number(seg.zoom_scale).toFixed(2)}" style="width:82px;text-align:right;" />
      </div>
      <div class="glance-row">
        <span>Chuyển cảnh</span>
        <select class="seg-edit-trans">${transOpts}</select>
      </div>
      <div class="glance-row"><span>Từ khóa nhấn</span><strong>${escapeHtml(kw)}</strong></div>
    </div>
    <div style="display:flex;gap:8px;margin-top:8px;">
      <button type="button" class="btn btn-outline btn-xs btn-seg-apply">Áp dụng</button>
      <button type="button" class="btn btn-outline btn-xs btn-seg-delete">Xóa đoạn</button>
    </div>
    <p class="muted-sm" style="margin-top:8px;">${escapeHtml(seg.text_preview || seg.reason || "")}</p>
  `;

  els.segmentInspector.querySelector(".btn-seg-apply")?.addEventListener("click", () => {
    const newStart = Number(els.segmentInspector.querySelector(".seg-edit-start")?.value);
    const newEnd = Number(els.segmentInspector.querySelector(".seg-edit-end")?.value);
    const newZoom = Number(els.segmentInspector.querySelector(".seg-edit-zoom")?.value);
    const newTrans = els.segmentInspector.querySelector(".seg-edit-trans")?.value || "hard_cut";
    if (!Number.isFinite(newStart) || !Number.isFinite(newEnd) || newEnd - newStart < 0.15) {
      showToast("Thời lượng phân đoạn phải tối thiểu 0.15 giây.", "err");
      return;
    }
    seg.start_sec = Math.max(0, Number(newStart.toFixed(3)));
    seg.end_sec = Number(newEnd.toFixed(3));
    seg.zoom_scale = Math.max(1.0, Math.min(2.5, Number.isFinite(newZoom) ? newZoom : 1.0));
    seg.transition_in = newTrans;
    if (lastEditingPlan?.segments) {
      lastEditingPlan.estimated_output_duration_sec = Number(
        lastEditingPlan.segments.reduce((acc, s) => acc + Math.max(0.1, s.end_sec - s.start_sec), 0).toFixed(3)
      );
    }
    renderTimeline();
    inspectSegment(seg);
    showToast(`Đã cập nhật phân đoạn #${seg.segment_id}.`, "ok");
  });

  els.segmentInspector.querySelector(".btn-seg-delete")?.addEventListener("click", () => {
    if (!lastEditingPlan?.segments || lastEditingPlan.segments.length <= 1) {
      showToast("Kế hoạch cần giữ lại ít nhất 1 phân đoạn.", "err");
      return;
    }
    lastEditingPlan.segments = lastEditingPlan.segments
      .filter((s) => s.segment_id !== seg.segment_id)
      .map((s, idx) => ({ ...s, segment_id: idx + 1 }));
    lastEditingPlan.estimated_output_duration_sec = Number(
      lastEditingPlan.segments.reduce((acc, s) => acc + Math.max(0.1, s.end_sec - s.start_sec), 0).toFixed(3)
    );
    selectedSegmentId = lastEditingPlan.segments[0]?.segment_id ?? null;
    renderTimeline();
    if (lastEditingPlan.segments[0]) inspectSegment(lastEditingPlan.segments[0]);
    showToast("Đã xóa phân đoạn khỏi timeline.", "info");
  });
}

async function runStudioAnalysis() {
  if (!activeVideoPath) {
    showToast("Hãy chọn hoặc tải lên một video từ Thư viện trước.", "err");
    return;
  }
  if (els.studioAnalyzeStatus) els.studioAnalyzeStatus.textContent = "Đang phân tích hình ảnh, âm thanh & phụ đề...";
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

    if (els.anResFps) els.anResFps.textContent = `${meta.width || 0}×${meta.height || 0} • ${meta.fps || 0}fps`;
    if (els.anScenes) els.anScenes.textContent = `${ed.total_scenes || 0} cảnh (${ed.cuts_per_minute || 0} c/m)`;
    if (els.anAudio) els.anAudio.textContent = aud.has_audio ? `${aud.loudness_lufs} LUFS / ${aud.estimated_bpm} BPM` : "Không có";
    if (els.anSilence) els.anSilence.textContent = `${(aud.silence_intervals || []).length} đoạn (${Math.round((aud.speech_ratio || 0) * 100)}% thoại)`;

    const swatches = (vis.dominant_colors || [])
      .map((hex) => `<span class="chip"><span class="color-dot" style="background:${escapeHtml(hex)}"></span>${escapeHtml(hex)}</span>`)
      .join("");
    if (els.anColorsRow) {
      els.anColorsRow.innerHTML = `${swatches}<span class="chip">Tone: ${escapeHtml(vis.color_tone_label || "neutral")}</span><span class="chip">Camera: ${escapeHtml(vis.camera_motion_level || "static")}</span>`;
    }

    if (els.studioAnalysisOutput) els.studioAnalysisOutput.textContent = JSON.stringify(data, null, 2);
    if (els.studioAnalyzeStatus) els.studioAnalyzeStatus.textContent = `Hoàn tất trong ${data.analysis_duration_sec}s (${aud.asr_backend}).`;
    renderTimeline();
    showToast("Phân tích video hoàn tất!", "ok");
  } catch (err) {
    if (els.studioAnalyzeStatus) els.studioAnalyzeStatus.textContent = `Lỗi: ${err.message}`;
    showToast(`Lỗi phân tích: ${err.message}`, "err");
  }
}

async function selectProfile(profileName) {
  selectedProfileName = profileName;
  if (els.studioPlanProfile) els.studioPlanProfile.value = profileName;
  if (els.stageActiveStyle) els.stageActiveStyle.textContent = `Phong cách: ${profileName}`;

  document.querySelectorAll(".profile-card").forEach((el) => {
    el.classList.toggle("active", el.dataset.profileName === profileName);
  });

  try {
    const { data } = await apiFetch(`/api/profiles/${encodeURIComponent(profileName)}`);
    if (els.profileDetailOutput) els.profileDetailOutput.textContent = JSON.stringify(data, null, 2);
    const pacing = data.pacing || {};
    const sub = data.subtitle_rules || {};
    const aud = data.audio_rules || {};
    if (els.profileRulesGlance) {
      els.profileRulesGlance.innerHTML = `
        <div class="glance-row"><span>Nhịp cắt mục tiêu</span><strong>${pacing.cuts_per_minute_target || 24} cuts/phút</strong></div>
        <div class="glance-row"><span>Phụ đề</span><strong>${escapeHtml(sub.font_family || "Montserrat")} (${escapeHtml(sub.highlight_color || "#FFD400")})</strong></div>
        <div class="glance-row"><span>Audio Ducking</span><strong>${aud.ducking?.enabled ? "Bật" : "Tắt"} (${aud.target_voice_lufs || -14} LUFS)</strong></div>
      `;
    }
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
        .map((p) => `<option value="${escapeHtml(p.profile_name)}">${escapeHtml(p.display_name)}</option>`)
        .join("");
    }
    if (!profilesCache.length) {
      els.profilesList.innerHTML = '<p class="muted-sm">Chưa có mẫu phong cách nào.</p>';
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
    if (els.profilesList) {
      els.profilesList.innerHTML = `<p class="muted-sm">Lỗi tải mẫu: ${escapeHtml(err.message)}</p>`;
    }
  }
}

async function handleLearnStyle(event) {
  event.preventDefault();
  if (!activeVideoPath) {
    showToast("Hãy chọn video mẫu trong Thư viện trước.", "err");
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
          enable_asr: Boolean(els.chkStudioAsr?.checked ?? true),
          use_claude: true,
        }),
      },
      { timeoutMs: 120000 }
    );
    if (els.studioLearnOutput) els.studioLearnOutput.textContent = JSON.stringify(data, null, 2);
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
    if (els.createProfileStatus) els.createProfileStatus.textContent = `Đã tạo '${data.profile.profile_name}'.`;
    await loadProfiles();
    showToast(`Đã tạo mẫu '${data.profile.profile_name}'`, "ok");
  } catch (err) {
    if (els.createProfileStatus) els.createProfileStatus.textContent = err.message;
    showToast(`Lỗi tạo mẫu: ${err.message}`, "err");
  }
}

async function checkSelectedProfileIntegrity() {
  if (!selectedProfileName) return;
  try {
    const { data } = await apiFetch(`/api/profiles/${encodeURIComponent(selectedProfileName)}/integrity`);
    if (els.profileDetailOutput) els.profileDetailOutput.textContent = JSON.stringify(data, null, 2);
  } catch (err) {
    showToast(err.message, "err");
  }
}

async function exportSelectedProfileYaml() {
  if (!selectedProfileName) return;
  try {
    const { data } = await apiFetch(`/api/profiles/${encodeURIComponent(selectedProfileName)}/yaml`);
    if (els.profileDetailOutput) els.profileDetailOutput.textContent = data.yaml || "";
  } catch (err) {
    showToast(err.message, "err");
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
    if (els.profileDetailOutput) els.profileDetailOutput.textContent = JSON.stringify(data.profile, null, 2);
    await loadProfiles();
    showToast(`Đã khôi phục '${selectedProfileName}' từ ${backupName}.`, "ok");
  } catch (err) {
    showToast(`Lỗi rollback: ${err.message}`, "err");
  }
}

async function loadPersistentMemory() {
  try {
    const { data } = await apiFetch("/api/memory");
    const prefs = data.preferences || [];
    if (els.memoryPrefsList) {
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
    }

    const assets = data.assets || {};
    if (els.memoryAssetsBadges) {
      els.memoryAssetsBadges.innerHTML = `
        <span class="chip">BGM: ${(assets.bgm || []).length}</span>
        <span class="chip">SFX: ${(assets.sfx || []).length}</span>
        <span class="chip">B-roll: ${(assets.broll || []).length}</span>
        <span class="chip">Fonts: ${(assets.fonts || []).length}</span>
      `;
    }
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

async function estimateProcessingCost() {
  try {
    const { data } = await apiFetch("/api/editor/estimate-cost", {
      method: "POST",
      body: JSON.stringify({
        video_path: activeVideoPath || null,
        duration_sec: Number(lastAnalysisData?.metadata?.duration_sec || 30),
        target_aspect_ratio: targetAspectRatio,
        enable_asr: Boolean(els.chkStudioAsr?.checked ?? true),
        use_claude: true,
        preview: Boolean(els.chkRoughcutPreview?.checked),
      }),
    });
    if (els.costEstimateBadge) {
      els.costEstimateBadge.classList.remove("hidden");
      els.costEstimateBadge.textContent = `Ước tính: ~$${data.total_estimated_usd} • ~${data.estimated_render_sec}s xử lý`;
    }
  } catch (err) {
    showToast(`Lỗi ước tính chi phí: ${err.message}`, "err");
  }
}

async function createEditingPlan() {
  if (!activeVideoPath) {
    showToast("Hãy chọn một video từ Thư viện trước.", "err");
    return;
  }
  const profileName = els.studioPlanProfile?.value || selectedProfileName || "sample_viral_tiktok";
  if (els.studioPlanSummary) {
    els.studioPlanSummary.textContent = `Đang lập kế hoạch dựng (${targetAspectRatio}) theo '${profileName}'...`;
  }
  try {
    const { data } = await apiFetch(
      "/api/plan/create",
      {
        method: "POST",
        body: JSON.stringify({
          input_video_path: activeVideoPath,
          profile_name: profileName,
          target_aspect_ratio: targetAspectRatio,
          enable_asr: Boolean(els.chkStudioAsr?.checked ?? true),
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

    if (els.studioPlanSummary) {
      els.studioPlanSummary.textContent =
        `${plan.segments.length} phân đoạn • Thời lượng sau cắt: ${plan.estimated_output_duration_sec}s (đã bỏ ${plan.removed_silence_sec}s lặng)`;
    }
    renderTimeline();
    await loadVideoHistory();
    showToast("Đã lập xong kế hoạch dựng AI!", "ok");
  } catch (err) {
    if (els.studioPlanSummary) els.studioPlanSummary.textContent = `Lỗi: ${err.message}`;
    showToast(`Lỗi lập Plan: ${err.message}`, "err");
  }
}

async function renderRoughCut({
  suppressAutoSave = false,
  suppressToast = false,
  autoExportOverride = null,
} = {}) {
  if (!lastEditingPlan) {
    if (activeVideoPath) {
      return await runOneClickEdit(Boolean(els.chkRoughcutPreview?.checked), {
        suppressAutoSave,
        suppressToast,
        autoExportOverride,
      });
    }
    showToast("Hãy chọn video và lập kế hoạch trước khi xuất.", "err");
    return null;
  }
  const useSubtitles = Boolean(els.chkFullSubtitles?.checked ?? true);
  const useAudioMix = Boolean(els.chkFullAudio?.checked ?? true);
  const useColorTrans = Boolean(els.chkFullColor?.checked ?? true);
  const isRoughCutOnly = !useSubtitles && !useAudioMix && !useColorTrans;
  const endpoint = isRoughCutOnly ? "/api/editor/rough-cut" : "/api/editor/render";
  const autoExp =
    autoExportOverride !== null ? Boolean(autoExportOverride) : Boolean(els.chkRoughcutExport?.checked);
  const bodyPayload = isRoughCutOnly
    ? {
        plan: lastEditingPlan,
        preview: Boolean(els.chkRoughcutPreview?.checked),
        auto_export: autoExp,
      }
    : {
        plan: lastEditingPlan,
        preview: Boolean(els.chkRoughcutPreview?.checked),
        auto_export: autoExp,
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
      { method: "POST", body: JSON.stringify(bodyPayload) },
      { timeoutMs: 300000 }
    );
    renderedVideoPath = data.exported_path || data.output_path;
    lastQcReport = data.qc_report || null;
    if (els.btnViewRendered) els.btnViewRendered.disabled = false;
    if (els.btnRunQc) els.btnRunQc.disabled = false;
    if (els.btnSaveRenderedToFolder) els.btnSaveRenderedToFolder.disabled = false;
    loadVideoIntoPlayer(renderedVideoPath, "rendered");
    if (lastQcReport) renderQcReport(lastQcReport);
    await Promise.all([loadWorkspaceFiles({ autoSelectFirst: false }), loadVideoHistory(), loadUserQuota()]);
    applyRbacUi();
    if (!suppressAutoSave && userLocalDirHandle && els.chkAutoSaveBrowserFolder?.checked) {
      await saveArtifactToUserLocalFolder(renderedVideoPath, null, lastQcReport);
    }
    const qcTag = data.qc_score != null ? `, QC ${data.qc_score}%` : "";
    if (!suppressToast) {
      showToast(`Xuất video thành công (${data.width}×${data.height}, ${data.duration_sec}s${qcTag})!`, "ok");
    }
    return {
      path: renderedVideoPath,
      qcReport: lastQcReport,
      qcScore: data.qc_score,
      width: data.width,
      height: data.height,
      duration_sec: data.duration_sec,
    };
  } catch (err) {
    showToast(`Lỗi xuất video: ${err.message}`, "err");
    return null;
  }
}

function updateDiagnosticsBanner(workspaceData) {
  if (!els.studioDiagnosticsBanner || !workspaceData) return;
  const warnings = [];
  if (!workspaceData.ffmpeg_available) {
    warnings.push("Thiếu FFmpeg trong hệ thống — không thể render trực tiếp tại máy này.");
  }
  if (!workspaceData.claude_api_configured) {
    warnings.push("Chưa có khóa API — AI đang chạy chế độ cơ bản. Kết nối khóa API trong .env để có kết quả tốt hơn.");
  }
  if (!warnings.length) {
    els.studioDiagnosticsBanner.className = "amber-notice hidden";
    els.studioDiagnosticsBanner.textContent = "";
    return;
  }
  els.studioDiagnosticsBanner.className = `amber-notice ${workspaceData.ffmpeg_available ? "" : "err"}`;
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
  analyze: "Đang phân tích video & giọng nói...",
  plan: "Đang lập kế hoạch Hook–Main–Ending...",
  render: "Đang render FFmpeg đa lớp...",
  qc: "Đang kiểm tra QC 8 hạng mục...",
  export: "Đang lưu file & QC report...",
};

async function runOneClickEdit(
  forcePreview = false,
  { suppressAutoSave = false, suppressToast = false, autoExportOverride = null } = {}
) {
  if (!activeVideoPath) {
    const promptText = (els.aiPromptInput?.value || "").trim();
    if (promptText.length >= 2) {
      return await runAiPromptEdit(false);
    }
    els.aiPromptInput?.focus();
    showToast("Hãy nhập ý tưởng vào ô Trợ lý AI để tự tạo video, hoặc tải video từ Thư viện.", "info");
    return null;
  }
  const previewFlag = Boolean(forcePreview || els.chkRoughcutPreview?.checked);
  const profileName = els.studioPlanProfile?.value || selectedProfileName || "sample_viral_tiktok";
  const autoExp =
    autoExportOverride !== null ? Boolean(autoExportOverride) : Boolean(els.chkRoughcutExport?.checked ?? true);
  updateJobProgress(true, 5, `Khởi tạo dựng (${profileName})...`);
  showToast(`Đang dựng tự động bằng AI (${profileName}, ${targetAspectRatio})...`, "info");

  try {
    const { data: queued } = await apiFetch("/api/jobs/one-click-async", {
      method: "POST",
      body: JSON.stringify({
        input_video_path: activeVideoPath,
        profile_name: profileName,
        target_aspect_ratio: targetAspectRatio,
        preview: previewFlag,
        auto_export: autoExp,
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
      if (jobState.status === "completed" || jobState.status === "failed" || jobState.status === "cancelled") {
        break;
      }
    }

    if (finalJob.status === "cancelled") {
      updateJobProgress(false);
      await loadBatchJobs();
      showToast("Đã hủy tác vụ dựng video.", "info");
      return null;
    }
    if (finalJob.status === "failed") {
      throw new Error(finalJob.error_message || `Job thất bại tại bước ${finalJob.failed_stage}`);
    }
    if (finalJob.status !== "completed") {
      throw new Error("Tác vụ vẫn đang chạy nền quá thời gian chờ. Hãy kiểm tra tiến độ ở tab Batch.");
    }
    if (finalJob.plan) {
      lastEditingPlan = finalJob.plan;
      renderTimeline();
      applyRbacUi();
    }
    renderedVideoPath = finalJob.exported_path || finalJob.rendered_path || "";
    lastQcReport = finalJob.qc_report || null;
    if (renderedVideoPath) {
      if (els.btnViewRendered) els.btnViewRendered.disabled = false;
      if (els.btnRunQc) els.btnRunQc.disabled = false;
      if (els.btnSaveRenderedToFolder) els.btnSaveRenderedToFolder.disabled = false;
      loadVideoIntoPlayer(renderedVideoPath, "rendered");
    }
    if (lastQcReport) renderQcReport(lastQcReport);
    await Promise.all([loadWorkspaceFiles({ autoSelectFirst: false }), loadVideoHistory(), loadBatchJobs(), loadUserQuota()]);
    applyRbacUi();
    if (!suppressAutoSave && renderedVideoPath && userLocalDirHandle && els.chkAutoSaveBrowserFolder?.checked) {
      await saveArtifactToUserLocalFolder(renderedVideoPath, null, lastQcReport);
    }
    if (!suppressToast) {
      showToast(`Dựng AI hoàn tất! (QC ${finalJob.qc_score ?? 100}%)`, "ok");
    }
    return {
      path: renderedVideoPath,
      qcReport: lastQcReport,
      qcScore: finalJob.qc_score,
    };
  } catch (err) {
    updateJobProgress(false);
    showToast(`Lỗi dựng AI: ${err.message}`, "err");
    return null;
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
            <div class="card-title">${escapeHtml(j.job_id)} • ${j.progress_percent ?? 0}%</div>
            <div class="card-sub">${escapeHtml(j.profile_name)} (${escapeHtml(j.target_aspect_ratio)}) • ${escapeHtml(j.status)}</div>
          </div>
          ${
            j.status === "failed"
              ? `<button type="button" class="btn btn-outline btn-xs btn-resume-job" data-job-id="${escapeHtml(j.job_id)}">Resume</button>`
              : j.status === "pending" || j.status === "running"
                ? `<button type="button" class="btn btn-outline btn-xs btn-cancel-job" data-job-id="${escapeHtml(j.job_id)}">Hủy</button>`
                : `<span class="chip ${j.status === "completed" ? "ok" : ""}">${escapeHtml(j.status)}</span>`
          }
        </div>`
          )
          .join("")
      : '<p class="muted-sm">Chưa có tác vụ nào.</p>';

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

    els.jobsList.querySelectorAll(".btn-cancel-job").forEach((btn) => {
      btn.addEventListener("click", async () => {
        try {
          await apiFetch(`/api/jobs/${encodeURIComponent(btn.dataset.jobId)}/cancel`, { method: "POST" });
          await loadBatchJobs();
          showToast(`Đã hủy job ${btn.dataset.jobId}`, "info");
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
        auto_export: Boolean(els.chkRoughcutExport?.checked ?? true),
        enable_asr: Boolean(els.chkStudioAsr?.checked ?? true),
        use_claude: true,
        auto_repair: Boolean(els.chkFullRepair?.checked ?? true),
      }),
    });
    await loadBatchJobs();
    if (!data.total_videos) {
      showToast("Thư viện cá nhân hiện chưa có video nào.", "info");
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
        await Promise.all([loadWorkspaceFiles(), loadVideoHistory(), loadUserQuota()]);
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
    const req = indexedDB.open("framemint_fs_handles", 1);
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
    // Ignore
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
      "Trình duyệt này chưa hỗ trợ chọn thư mục trực tiếp (hãy dùng Chrome/Edge, hoặc tải về trực tiếp).",
      "info"
    );
    return;
  }
  try {
    const handle = await window.showDirectoryPicker({
      id: "framemint_user_export",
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
  if (!videoPath) return null;
  const cleanName = customFilename || String(videoPath).split(/[\\/]/).pop() || "framemint_video.mp4";
  const streamUrl = buildUrl(
    `/api/media/stream?path=${encodeURIComponent(videoPath)}&token=${encodeURIComponent(authToken)}`
  );

  if (!userLocalDirHandle || !window.showDirectoryPicker) {
    triggerBrowserDownload(streamUrl, cleanName);
    showToast(`Đang tải về máy: ${cleanName}`, "info");
    return { savedName: cleanName, locationLabel: "Thư mục tải xuống của trình duyệt", method: "download" };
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
    showToast(`Đã lưu vào '${userLocalDirHandle.name}/${uniqueName}'!`, "ok");
    return {
      savedName: uniqueName,
      locationLabel: `${userLocalDirHandle.name}/${uniqueName}`,
      method: "directory",
    };
  } catch (err) {
    showToast(`Chuyển sang tải trực tiếp (${err.message})`, "info");
    triggerBrowserDownload(streamUrl, cleanName);
    return { savedName: cleanName, locationLabel: "Thư mục tải xuống của trình duyệt", method: "download" };
  }
}

async function saveVideoToFileHandle(videoPath, fileHandle) {
  const streamUrl = buildMediaStreamUrl(videoPath);
  const res = await fetch(streamUrl);
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  const blob = await res.blob();
  const writable = await fileHandle.createWritable();
  await writable.write(blob);
  await writable.close();
  return fileHandle.name;
}

function updateExportModalBadges() {
  if (els.exportModalFolderBadge) {
    if (userLocalDirHandle) {
      els.exportModalFolderBadge.textContent = `📁 ${userLocalDirHandle.name}`;
      els.exportModalFolderBadge.className = "chip ok";
    } else {
      els.exportModalFolderBadge.textContent = window.showSaveFilePicker
        ? "Chọn vị trí lưu khi bấm Xuất & Lưu"
        : "Tải về thư mục Downloads";
      els.exportModalFolderBadge.className = "chip";
    }
  }
}

function openExportModal() {
  if (!activeVideoPath && !renderedVideoPath && !lastEditingPlan) {
    showToast("Hãy chọn hoặc dựng một video trước khi xuất.", "warn");
    return;
  }

  const basePath = renderedVideoPath || activeVideoPath || "framemint_video.mp4";
  const baseName = mediaBasename(basePath);
  const stem = baseName.replace(/\.[^.]+$/, "") || "framemint_video";
  const defaultOutName = renderedVideoPath ? `${stem}.mp4` : `${stem}__${targetAspectRatio.replace(":", "x")}.mp4`;
  if (els.exportModalFilename) {
    els.exportModalFilename.value = defaultOutName;
  }

  const hasExistingRendered = Boolean(renderedVideoPath);
  if (els.radExportExisting) {
    els.radExportExisting.disabled = !hasExistingRendered;
    els.radExportExisting.checked = hasExistingRendered;
  }
  if (els.radExportRender) {
    els.radExportRender.disabled = !activeVideoPath && !lastEditingPlan;
    els.radExportRender.checked = !hasExistingRendered;
  }

  const canConfigServer = hasPerm("export:config");
  els.exportModalServerWrap?.classList.toggle("hidden", !canConfigServer);
  if (canConfigServer) {
    if (els.exportModalServerDir && !els.exportModalServerDir.value) {
      els.exportModalServerDir.value = serverExportDirCache || els.exportDirInput?.value || "";
    }
    if (els.chkExportUseServerDir) {
      els.chkExportUseServerDir.checked = false;
    }
  }

  updateExportModalBadges();
  els.exportModal?.classList.remove("hidden");
}

function closeExportModal() {
  els.exportModal?.classList.add("hidden");
}

async function confirmExportModal() {
  let desiredFilename = (els.exportModalFilename?.value || "").trim() || "framemint_video.mp4";
  if (!/\.[a-z0-9]{2,5}$/i.test(desiredFilename)) {
    desiredFilename += ".mp4";
  }

  const sourceMode = els.radExportExisting?.checked && renderedVideoPath ? "existing" : "render";
  const useServerDir = Boolean(hasPerm("export:config") && els.chkExportUseServerDir?.checked);
  const serverTargetDir = (els.exportModalServerDir?.value || "").trim();

  if (useServerDir && !serverTargetDir) {
    showToast("Vui lòng nhập hoặc duyệt chọn thư mục lưu trên máy.", "warn");
    return;
  }

  // Acquire browser save handle synchronously within the user-click gesture before async render
  let pickedFileHandle = null;
  if (!useServerDir) {
    if (userLocalDirHandle && window.showDirectoryPicker) {
      try {
        let perm = await userLocalDirHandle.queryPermission({ mode: "readwrite" });
        if (perm !== "granted") {
          perm = await userLocalDirHandle.requestPermission({ mode: "readwrite" });
        }
        if (perm !== "granted") {
          userLocalDirHandle = null;
        }
      } catch (_) {
        userLocalDirHandle = null;
      }
    }

    if (!userLocalDirHandle && window.showSaveFilePicker) {
      try {
        pickedFileHandle = await window.showSaveFilePicker({
          suggestedName: desiredFilename,
          types: [{ description: "MP4 Video", accept: { "video/mp4": [".mp4"] } }],
        });
      } catch (err) {
        if (err?.name === "AbortError") return;
        pickedFileHandle = null;
      }
    } else if (!userLocalDirHandle && window.showDirectoryPicker) {
      try {
        const handle = await window.showDirectoryPicker({
          id: "framemint_user_export",
          mode: "readwrite",
        });
        userLocalDirHandle = handle;
        updateUserFolderBadge();
        updateExportModalBadges();
        if (currentUser) await saveDirHandleToIdb(`dir_${currentUser.id}`, handle);
      } catch (err) {
        if (err?.name === "AbortError") return;
      }
    }
  }

  closeExportModal();

  let targetVideoPath = renderedVideoPath;
  let qcObj = lastQcReport;
  let qcScore = lastQcReport?.score ?? null;

  if (sourceMode === "render" || !targetVideoPath) {
    const renderedInfo = await renderRoughCut({
      suppressAutoSave: true,
      suppressToast: true,
      autoExportOverride: false,
    });
    if (!renderedInfo || !renderedInfo.path) return;
    targetVideoPath = renderedInfo.path;
    qcObj = renderedInfo.qcReport || lastQcReport;
    qcScore = renderedInfo.qcScore ?? qcObj?.score ?? null;
  }

  try {
    if (useServerDir) {
      const { data: savedRes } = await apiFetch("/api/export/save-local", {
        method: "POST",
        body: JSON.stringify({
          video_path: targetVideoPath,
          target_dir: serverTargetDir,
          filename: desiredFilename,
        }),
      });
      await Promise.all([loadExportConfig(), loadWorkspaceFiles({ autoSelectFirst: false }), loadVideoHistory()]);
      const qcNote = qcScore != null ? ` · QC ${qcScore}%` : "";
      showToast(`Đã xuất và lưu '${savedRes.filename}'!`, "ok");
      await showAlertModal({
        title: "Xuất video thành công!",
        message: `Video đã được lưu thành công${qcNote}.`,
        detail: `Đường dẫn: ${savedRes.saved_path}\nDung lượng: ${formatBytes(savedRes.size_bytes)}`,
        tone: "ok",
      });
      return;
    }

    if (pickedFileHandle) {
      const savedName = await saveVideoToFileHandle(targetVideoPath, pickedFileHandle);
      const qcNote = qcScore != null ? ` · QC ${qcScore}%` : "";
      showToast(`Đã lưu video '${savedName}'!`, "ok");
      await showAlertModal({
        title: "Xuất video thành công!",
        message: `Video '${savedName}' đã được lưu vào vị trí bạn chọn${qcNote}.`,
        tone: "ok",
      });
      return;
    }

    const res = await saveArtifactToUserLocalFolder(targetVideoPath, desiredFilename, qcObj);
    const qcNote = qcScore != null ? ` · QC ${qcScore}%` : "";
    await showAlertModal({
      title: "Xuất video thành công!",
      message: `Video đã được lưu thành công${qcNote}.`,
      detail: res ? `Vị trí: ${res.locationLabel}` : `File: ${desiredFilename}`,
      tone: "ok",
    });
  } catch (err) {
    showToast(`Lỗi lưu video: ${err.message}`, "err");
    await showAlertModal({
      title: "Không lưu được video",
      message: err.message || "Đã xảy ra lỗi khi lưu video.",
      tone: "err",
    });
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
  serverExportDirCache = data.export_dir || "";
  if (els.exportDirInput) els.exportDirInput.value = data.export_dir;
  if (els.exportModalServerDir) els.exportModalServerDir.value = data.export_dir;
  if (els.exportExistsBadge) {
    els.exportExistsBadge.textContent = `Tồn tại: ${data.exists ? "Có" : "Chưa"}`;
    els.exportExistsBadge.className = `chip ${data.exists ? "ok" : "err"}`;
  }
  if (els.exportWritableBadge) {
    els.exportWritableBadge.textContent = `Quyền ghi: ${data.writable ? "OK" : "Không"}`;
    els.exportWritableBadge.className = `chip ${data.writable ? "ok" : "err"}`;
  }
  if (els.exportSourceBadge) els.exportSourceBadge.textContent = `Nguồn: ${data.source}`;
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
    if (els.exportLog) {
      els.exportLog.classList.remove("hidden");
      els.exportLog.textContent = JSON.stringify(data, null, 2);
    }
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
    if (els.adminStatsBadges) {
      els.adminStatsBadges.innerHTML = `
        <span class="chip">Tổng: ${stats.total ?? 0}</span>
        <span class="chip ok">Hoạt động: ${stats.active ?? 0}</span>
        <span class="chip err">Khóa: ${stats.locked ?? 0}</span>
      `;
    }

    if (els.adminUsersBody) {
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
            <button type="button" class="btn btn-xs ${u.is_active ? "btn-danger-outline" : "btn-outline"} admin-status-btn" data-user-id="${u.id}" data-next-active="${u.is_active ? "false" : "true"}" ${isSelf ? "disabled" : ""}>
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
    }

    if (els.adminAuditBody) {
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
    }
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
    loadUserQuota(),
    restoreUserLocalFolder(),
    loadLocalAiStatus(),
  ];
  if (hasPerm("users:manage")) tasks.push(loadAdminData());
  await Promise.all(tasks);
}

function buildMediaStreamUrl(filePath) {
  return buildUrl(
    `/api/media/stream?path=${encodeURIComponent(filePath)}&token=${encodeURIComponent(authToken)}`
  );
}

async function loadLocalAiStatus() {
  if (!els.claudeCliStatusBadge) return;
  try {
    const { data } = await apiFetch("/api/studio/ai-status");
    const cli = data?.claude_cli || {};
    localAiAssets = data?.assets || { bgm: [], fonts: [] };
    renderQuickOpFields();
    if (cli.ready) {
      els.claudeCliStatusBadge.className = "status-pill status-pill-ok";
      els.claudeCliStatusBadge.textContent = `● Sẵn sàng tự render (Claude Pro CLI)`;
    } else if (data?.claude_api_configured) {
      els.claudeCliStatusBadge.className = "status-pill status-pill-ok";
      els.claudeCliStatusBadge.textContent = "● Sẵn sàng tự render (Claude API)";
    } else if (data?.local_parser_ready !== false) {
      els.claudeCliStatusBadge.className = "status-pill status-pill-ok";
      els.claudeCliStatusBadge.textContent = "● Sẵn sàng tự động render (Chế độ Local)";
    } else {
      els.claudeCliStatusBadge.className = "status-pill status-pill-warn";
      els.claudeCliStatusBadge.textContent = `○ ${cli.hint || "Chưa sẵn sàng"}`;
    }
  } catch (err) {
    els.claudeCliStatusBadge.className = "status-pill status-pill-warn";
    els.claudeCliStatusBadge.textContent = `○ Không kiểm tra được AI: ${err.message}`;
  }
}

function renderStepsSummaryHtml(steps) {
  if (!Array.isArray(steps) || !steps.length) return "";
  const items = steps
    .map((s, idx) => {
      const op = escapeHtml(s.operation || "");
      const params = escapeHtml(JSON.stringify(s.params || s.result || {}));
      return `<li><strong>#${idx + 1} ${op}</strong>: <code>${params}</code></li>`;
    })
    .join("");
  return `<ul>${items}</ul>`;
}

async function runAiPromptEdit(dryRun = false) {
  const prompt = (els.aiPromptInput?.value || "").trim();
  if (prompt.length < 2) {
    showToast("Vui lòng nhập ý tưởng tạo video hoặc yêu cầu chỉnh sửa.", "warn");
    els.aiPromptInput?.focus();
    return null;
  }

  const profileName = els.studioPlanProfile?.value || selectedProfileName || "sample_viral_tiktok";
  if (els.btnAiPromptRun) els.btnAiPromptRun.disabled = true;
  if (els.btnAiPromptPlan) els.btnAiPromptPlan.disabled = true;
  if (!dryRun) {
    updateJobProgress(
      true,
      28,
      activeVideoPath
        ? "AI đang phân tích yêu cầu & tự render video..."
        : "AI đang viết kịch bản & tự tạo video từ prompt..."
    );
  }
  if (els.aiPromptResult) {
    els.aiPromptResult.classList.remove("hidden");
    els.aiPromptResult.textContent = dryRun
      ? "AI đang phân tích yêu cầu và lập kế hoạch..."
      : activeVideoPath
        ? "AI đang lập kế hoạch & tự động render video cho bạn..."
        : "AI đang tạo cảnh, ghép chuyển cảnh & nhạc nền thành video mới...";
  }

  try {
    const { data } = await apiFetch(
      "/api/studio/ai-edit",
      {
        method: "POST",
        body: JSON.stringify({
          video_path: activeVideoPath || "",
          prompt,
          target_aspect_ratio: targetAspectRatio,
          profile_name: profileName,
          preview: Boolean(els.chkRoughcutPreview?.checked),
          auto_export: false,
          dry_run: dryRun,
        }),
      },
      { timeoutMs: 300000 }
    );

    const assumptionsHtml =
      Array.isArray(data.assumptions) && data.assumptions.length
        ? `<div class="muted-sm" style="margin-top:4px;">Ghi chú: ${escapeHtml(data.assumptions.join("; "))}</div>`
        : "";

    if (data.status === "clarify" || data.status === "planned") {
      if (els.aiPromptResult) {
        els.aiPromptResult.innerHTML =
          `<strong>${data.status === "clarify" ? "Cần làm rõ:" : "Kế hoạch dự kiến:"}</strong> ` +
          `${escapeHtml(data.reply || "")}${assumptionsHtml}${renderStepsSummaryHtml(data.steps)}`;
      }
      showToast(data.status === "clarify" ? "AI cần bạn bổ sung thêm chi tiết." : "Đã lập kế hoạch xong.", "info");
      return data;
    }

    updateJobProgress(true, 100, "AI đã render video hoàn tất!");

    let linkHtml = "";
    if (data.output_path) {
      const dlUrl = buildMediaStreamUrl(data.output_path);
      linkHtml = `<div><a class="result-link" href="${dlUrl}" target="_blank" rel="noopener">Mở / Tải file đầu ra</a></div>`;
    }
    if (data.srt_path) {
      const srtUrl = buildMediaStreamUrl(data.srt_path);
      linkHtml += `<div><a class="result-link" href="${srtUrl}" target="_blank" rel="noopener">Tải file phụ đề (.srt)</a></div>`;
    }

    const durInfo = data.final_info?.duration_sec
      ? ` · ${data.final_info.duration_sec}s (${data.final_info.size_mb || 0} MB)`
      : "";
    if (els.aiPromptResult) {
      els.aiPromptResult.innerHTML =
        `<strong>Hoàn tất${escapeHtml(durInfo)}:</strong> ${escapeHtml(data.reply || "")}` +
        `${assumptionsHtml}${renderStepsSummaryHtml(data.steps_executed)}${linkHtml}`;
    }

    if (data.plan) {
      lastEditingPlan = data.plan;
      selectedSegmentId = data.plan.segments?.[0]?.segment_id || null;
      if (data.plan.segments?.[0]) inspectSegment(data.plan.segments[0]);
      if (els.studioPlanSummary) {
        els.studioPlanSummary.textContent =
          `${data.plan.segments?.length || 0} phân đoạn • Thời lượng: ${data.plan.estimated_output_duration_sec || 0}s`;
      }
      renderTimeline();
    }
    if (data.qc_report) {
      lastQcReport = data.qc_report;
      renderQcReport(data.qc_report);
    }

    if (data.mode === "generate_video" && data.output_path) {
      activeVideoPath = data.source_relative_path || data.output_path;
      renderedVideoPath = data.output_path;
      if (els.activeProjectBadge) {
        els.activeProjectBadge.textContent = data.filename || mediaBasename(activeVideoPath);
      }
      if (els.btnViewRendered) els.btnViewRendered.disabled = false;
      if (els.btnRunQc) els.btnRunQc.disabled = false;
      if (els.btnSaveRenderedToFolder) els.btnSaveRenderedToFolder.disabled = false;
      loadVideoIntoPlayer(activeVideoPath, "source");
      await Promise.all([loadWorkspaceFiles({ autoSelectFirst: false }), loadVideoHistory(), loadUserQuota()]);
      showToast("AI đã tạo xong video và nạp vào khung chỉnh sửa!", "ok");
      return data;
    }

    if (data.is_video && data.output_path) {
      renderedVideoPath = data.output_path;
      if (els.btnViewRendered) els.btnViewRendered.disabled = false;
      if (els.btnRunQc) els.btnRunQc.disabled = false;
      if (els.btnSaveRenderedToFolder) els.btnSaveRenderedToFolder.disabled = false;
      loadVideoIntoPlayer(data.output_path, "rendered");
    }
    await Promise.all([loadWorkspaceFiles({ autoSelectFirst: false }), loadVideoHistory(), loadUserQuota()]);
    if (data.is_video && data.output_path && userLocalDirHandle && els.chkAutoSaveBrowserFolder?.checked) {
      await saveArtifactToUserLocalFolder(data.output_path, null, lastQcReport);
    }
    showToast("AI đã dựng & render xong video!", "ok");
    return data;
  } catch (err) {
    updateJobProgress(false);
    if (els.aiPromptResult) {
      els.aiPromptResult.classList.remove("hidden");
      els.aiPromptResult.innerHTML = `<strong style="color:var(--err);">Lỗi:</strong> ${escapeHtml(err.message)}`;
    }
    showToast(`Lỗi AI Edit: ${err.message}`, "err");
    return null;
  } finally {
    applyRbacUi();
  }
}

function renderQuickOpFields() {
  if (!els.quickOpSelect || !els.quickOpFields) return;
  const op = els.quickOpSelect.value;
  const bgmOptions = (localAiAssets.bgm || [])
    .map((f) => `<option value="${escapeHtml(f)}">${escapeHtml(f)}</option>`)
    .join("");

  const templates = {
    info: `<p class="muted-sm" style="margin:0;">Đọc độ dài, độ phân giải, fps và kênh audio của video đang chọn.</p>`,
    cut: `
      <div class="inline-2">
        <label class="field-sm"><span>Bắt đầu (giây)</span><input id="qop-start" type="number" step="0.1" min="0" value="0" /></label>
        <label class="field-sm"><span>Kết thúc (giây)</span><input id="qop-end" type="number" step="0.1" min="0" placeholder="Hết video" /></label>
      </div>`,
    concat: `${buildConcatClipPickerHtml()}`,
    speed: `<label class="field-sm"><span>Hệ số tốc độ (vd: 1.25 hoặc 0.75)</span><input id="qop-factor" type="number" step="0.05" min="0.1" value="1.25" /></label>`,
    resize: `
      <div class="inline-2">
        <label class="field-sm"><span>Khung hình</span>
          <select id="qop-preset">
            <option value="9:16">9:16 (TikTok/Shorts)</option>
            <option value="16:9">16:9 (YouTube)</option>
            <option value="1:1">1:1 (Vuông)</option>
            <option value="4:5">4:5 (Instagram)</option>
            <option value="720p">720p</option>
            <option value="1080p">1080p</option>
          </select>
        </label>
        <label class="field-sm"><span>Chế độ</span>
          <select id="qop-mode">
            <option value="crop">crop (Cắt vừa khung)</option>
            <option value="pad">pad (Thêm viền đen)</option>
          </select>
        </label>
      </div>`,
    text: `
      <label class="field-sm"><span>Nội dung chữ</span><input id="qop-text" type="text" placeholder="vd: Mẹo dựng video cực nhanh" /></label>
      <div class="inline-2">
        <label class="field-sm"><span>Vị trí</span>
          <select id="qop-position"><option value="bottom">Dưới</option><option value="center">Giữa</option><option value="top">Trên</option></select>
        </label>
        <label class="field-sm"><span>Cỡ chữ</span><input id="qop-size" type="number" min="12" max="120" value="44" /></label>
      </div>`,
    "remove-silence": `
      <div class="inline-2">
        <label class="field-sm"><span>Ngưỡng (dB)</span><input id="qop-noise" type="number" step="1" value="-30" /></label>
        <label class="field-sm"><span>Lặng tối thiểu (s)</span><input id="qop-min-silence" type="number" step="0.1" value="0.6" /></label>
      </div>`,
    music: `
      <label class="field-sm"><span>File nhạc nền (<code>assets/bgm/</code> hoặc đường dẫn)</span>
        ${bgmOptions ? `<select id="qop-audio-select">${bgmOptions}</select>` : `<input id="qop-audio-input" type="text" placeholder="upbeat_starter_loop.wav" />`}
      </label>
      <label class="field-sm"><span>Âm lượng nhạc (0.05 – 1.0)</span><input id="qop-volume" type="number" step="0.05" min="0.02" max="1.0" value="0.2" /></label>`,
    compress: `<label class="field-sm"><span>CRF (18 đẹp/nặng — 32 nhẹ)</span><input id="qop-crf" type="number" min="16" max="40" value="28" /></label>`,
    audio: `<p class="muted-sm" style="margin:0;">Tách riêng âm thanh thành file <code>.mp3</code> trong thư mục xuất.</p>`,
    frames: `<label class="field-sm"><span>Số khung hình / giây (FPS)</span><input id="qop-fps" type="number" step="0.5" min="0.1" value="1" /></label>`,
    transcribe: `
      <div class="inline-2">
        <label class="field-sm"><span>Ngôn ngữ</span><input id="qop-lang" type="text" value="vi" placeholder="vi, en hoặc trống" /></label>
        <label class="field-sm"><span>Model Whisper</span>
          <select id="qop-model"><option value="small">small</option><option value="base">base</option><option value="medium">medium</option></select>
        </label>
      </div>`,
    watermark: `
      <label class="field-sm"><span>Tên/đường dẫn file logo (.png)</span><input id="qop-image" type="text" placeholder="vd: logo.png" /></label>
      <div class="inline-2">
        <label class="field-sm"><span>Vị trí</span>
          <select id="qop-wm-pos"><option value="top-right">Trên phải</option><option value="top-left">Trên trái</option><option value="bottom-right">Dưới phải</option><option value="bottom-left">Dưới trái</option></select>
        </label>
        <label class="field-sm"><span>Tỉ lệ</span><input id="qop-wm-scale" type="number" step="0.05" value="0.15" /></label>
      </div>`,
    subtitles: `
      <label class="field-sm"><span>File phụ đề (.srt trong thư mục output/input)</span><input id="qop-srt" type="text" placeholder="vd: sub.srt" /></label>
      <label class="field-sm"><span>Cỡ chữ</span><input id="qop-sub-size" type="number" min="12" max="72" value="22" /></label>`,
  };
  els.quickOpFields.innerHTML = templates[op] || "";
}

function listWorkspaceVideoOptions() {
  const videoRegex = /\.(mp4|mov|mkv|webm|avi)$/i;
  const items = [];
  const seen = new Set();
  const pushFile = (path, name) => {
    const key = String(path || "");
    if (!key || seen.has(key)) return;
    seen.add(key);
    items.push({ path: key, name: name || mediaBasename(key) });
  };
  for (const f of workspaceCache?.input_files || []) {
    if (!videoRegex.test(f.name)) continue;
    const uidPrefix = currentUser ? `input/user_${currentUser.id}/${f.name}` : `input/${f.name}`;
    pushFile(uidPrefix, f.name);
  }
  for (const f of [...(workspaceCache?.export_files || []), ...(workspaceCache?.output_files || [])]) {
    if (!videoRegex.test(f.name || f.path || "")) continue;
    pushFile(f.path, f.name);
  }
  if (activeVideoPath) pushFile(activeVideoPath, mediaBasename(activeVideoPath));
  return items;
}

function buildConcatClipPickerHtml() {
  const clips = listWorkspaceVideoOptions();
  if (!clips.length) {
    return `<p class="muted-sm" style="margin:0;">Chưa có clip để ghép. Hãy tải ít nhất 2 video vào thư viện.</p>`;
  }
  const boxes = clips
    .map((c) => {
      const checked = isSameMediaPath(activeVideoPath, c.path) ? "checked" : "";
      return `<label class="field-sm" style="flex-direction:row;align-items:center;gap:8px;">
        <input type="checkbox" class="qop-concat-clip" value="${escapeHtml(c.path)}" ${checked} />
        <span>${escapeHtml(c.name)}</span>
      </label>`;
    })
    .join("");
  return `<p class="muted-sm" style="margin:0;">Chọn ít nhất 2 clip theo thứ tự muốn ghép (clip đang chọn được tick sẵn).</p>${boxes}`;
}

function collectConcatInputPaths() {
  return Array.from(document.querySelectorAll(".qop-concat-clip:checked"))
    .map((el) => String(el.value || "").trim())
    .filter(Boolean);
}

function collectQuickOpParams(op) {
  const val = (id) => document.getElementById(id)?.value ?? "";
  if (op === "cut") {
    const p = { start: Number(val("qop-start") || 0) };
    const endRaw = val("qop-end").trim();
    if (endRaw) p.end = Number(endRaw);
    return p;
  }
  if (op === "speed") return { factor: Number(val("qop-factor") || 1.25) };
  if (op === "resize") return { preset: val("qop-preset") || "9:16", mode: val("qop-mode") || "crop" };
  if (op === "text") return { text: val("qop-text"), position: val("qop-position") || "bottom", size: Number(val("qop-size") || 44) };
  if (op === "remove-silence") return { noise: Number(val("qop-noise") || -30), min_silence: Number(val("qop-min-silence") || 0.6) };
  if (op === "music") {
    const audio = val("qop-audio-select") || val("qop-audio-input");
    return { audio, volume: Number(val("qop-volume") || 0.2) };
  }
  if (op === "compress") return { crf: Number(val("qop-crf") || 28) };
  if (op === "frames") return { fps: Number(val("qop-fps") || 1) };
  if (op === "transcribe") return { lang: val("qop-lang").trim() || null, model: val("qop-model") || "small" };
  if (op === "watermark") return { image: val("qop-image").trim(), position: val("qop-wm-pos") || "top-right", scale: Number(val("qop-wm-scale") || 0.15) };
  if (op === "subtitles") return { srt: val("qop-srt").trim(), size: Number(val("qop-sub-size") || 22) };
  return {};
}

async function runQuickEdit() {
  const op = els.quickOpSelect?.value || "info";
  const concatPaths = op === "concat" ? collectConcatInputPaths() : [];
  if (op === "concat") {
    if (concatPaths.length < 2) {
      showToast("Ghép clip cần chọn ít nhất 2 video.", "warn");
      return;
    }
  } else if (!activeVideoPath) {
    showToast("Hãy chọn một video ở Thư viện trước.", "warn");
    return;
  }
  const params = collectQuickOpParams(op);
  if (els.btnRunQuickEdit) els.btnRunQuickEdit.disabled = true;
  if (els.quickEditResult) {
    els.quickEditResult.classList.remove("hidden");
    els.quickEditResult.textContent = `Đang chạy thao tác '${op}'...`;
  }

  try {
    const { data } = await apiFetch(
      "/api/studio/quick-edit",
      {
        method: "POST",
        body: JSON.stringify({
          operation: op,
          video_path: activeVideoPath || concatPaths[0] || "",
          input_paths: concatPaths,
          params,
        }),
      },
      { timeoutMs: 300000 }
    );

    if (op === "info") {
      if (els.quickEditResult) {
        els.quickEditResult.innerHTML = `<pre style="margin:0;white-space:pre-wrap;">${escapeHtml(data.formatted_text || JSON.stringify(data, null, 2))}</pre>`;
      }
      return;
    }

    const r = data.result || {};
    let html = `<strong>Xong (${escapeHtml(op)}):</strong> `;
    if (op === "frames") {
      html += `Đã trích ${escapeHtml(r.frame_count || 0)} khung hình vào <code>${escapeHtml(data.output_path)}</code>.`;
    } else {
      const dlUrl = data.output_path ? buildMediaStreamUrl(data.output_path) : "";
      html += `<code>${escapeHtml(data.output_path || "")}</code>`;
      if (r.duration_sec !== undefined) html += ` · ${escapeHtml(r.duration_sec)}s`;
      if (r.removed_sec !== undefined) html += ` (bỏ ${escapeHtml(r.removed_sec)}s im lặng)`;
      if (dlUrl) html += `<div><a class="result-link" href="${dlUrl}" target="_blank" rel="noopener">Mở / Tải file đầu ra</a></div>`;
    }
    if (els.quickEditResult) els.quickEditResult.innerHTML = html;

    if (data.is_video && data.output_path) {
      renderedVideoPath = data.output_path;
      if (els.btnViewRendered) els.btnViewRendered.disabled = false;
      loadVideoIntoPlayer(data.output_path, "rendered");
    }
    await loadWorkspaceFiles();
    showToast(`Hoàn tất thao tác ${op}!`, "ok");
  } catch (err) {
    if (els.quickEditResult) {
      els.quickEditResult.classList.remove("hidden");
      els.quickEditResult.innerHTML = `<strong style="color:var(--err);">Lỗi:</strong> ${escapeHtml(err.message)}`;
    }
    showToast(`Lỗi Quick-Edit: ${err.message}`, "err");
  } finally {
    applyRbacUi();
  }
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
  els.tabBtnRegister?.addEventListener("click", () => switchAuthTab("register"));
  els.tabBtnLogin?.addEventListener("click", () => switchAuthTab("login"));
  els.registerForm?.addEventListener("submit", handleRegister);
  els.verifyEmailForm?.addEventListener("submit", handleVerifyEmail);
  els.btnResendOtp?.addEventListener("click", handleResendOtp);
  els.loginForm?.addEventListener("submit", handleLogin);

  els.btnOpenTerms?.addEventListener("click", openTermsModal);
  els.btnCloseTerms?.addEventListener("click", () => els.termsModal?.classList.add("hidden"));
  els.btnAcceptTermsModal?.addEventListener("click", () => {
    if (els.regTerms) els.regTerms.checked = true;
    els.termsModal?.classList.add("hidden");
  });

  els.userHeaderChip?.addEventListener("click", (e) => {
    e.stopPropagation();
    els.accountPopover?.classList.toggle("hidden");
    loadUserQuota();
  });
  document.addEventListener("click", (e) => {
    if (els.accountPopover && !e.target.closest(".avatar-menu-wrap")) {
      els.accountPopover.classList.add("hidden");
    }
  });
  els.btnWipeAccountData?.addEventListener("click", wipeAccountData);
  els.btnLogout?.addEventListener("click", () => logoutToAuth(""));

  document.querySelectorAll("[data-rail-tab]").forEach((btn) => {
    btn.addEventListener("click", () => switchRailTab(btn.dataset.railTab));
  });

  // Mobile & Tablet drawer/sheet toggles
  els.btnMobileDrawer?.addEventListener("click", () => {
    if (els.toolDrawer?.classList.contains("open")) closeMobileSheets();
    else openDrawerSheet(activeRailTab);
  });
  els.btnCloseDrawer?.addEventListener("click", closeMobileSheets);
  els.drawerBackdrop?.addEventListener("click", closeMobileSheets);

  document.querySelectorAll("[data-mob-tab]").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("[data-mob-tab]").forEach((b) => b.classList.toggle("active", b === btn));
      const tab = btn.dataset.mobTab;
      if (tab === "ai") openInspectorSheet();
      else openDrawerSheet(tab);
    });
  });

  document.querySelectorAll("[data-ratio-btn]").forEach((btn) => {
    btn.addEventListener("click", () => setTargetAspectRatio(btn.dataset.ratioBtn));
  });

  document.querySelectorAll("[data-video-tab]").forEach((btn) => {
    btn.addEventListener("click", () => {
      activeVideoTab = btn.dataset.videoTab;
      document.querySelectorAll("[data-video-tab]").forEach((b) => b.classList.toggle("active", b === btn));
      renderVideoHistoryList();
    });
  });

  els.btnViewSource?.addEventListener("click", () => {
    if (activeVideoPath) loadVideoIntoPlayer(activeVideoPath, "source");
  });
  els.btnViewRendered?.addEventListener("click", () => {
    if (renderedVideoPath) loadVideoIntoPlayer(renderedVideoPath, "rendered");
  });

  els.btnTimelinePlay?.addEventListener("click", () => {
    const v = els.studioVideoPlayer;
    if (!v || v.classList.contains("hidden")) return;
    if (v.paused) v.play();
    else v.pause();
  });
  els.btnTimelineCut?.addEventListener("click", createEditingPlan);

  if (els.studioVideoPlayer) {
    els.studioVideoPlayer.addEventListener("timeupdate", () => {
      const v = els.studioVideoPlayer;
      const dur = v.duration || 0;
      if (els.timelineTimecode) els.timelineTimecode.textContent = `${formatTime(v.currentTime)} / ${formatTime(dur)}`;
      if (els.timelinePlayhead && dur > 0) {
        const pct = Math.min(99, Math.max(1, (v.currentTime / dur) * 100));
        els.timelinePlayhead.style.left = `${pct.toFixed(2)}%`;
      }
      updateStageCaption();
    });
  }

  // Click + Drag-and-drop Upload
  els.btnStudioUpload?.addEventListener("click", () => els.studioUploadInput?.click());
  els.studioUploadInput?.addEventListener("change", () => {
    const file = els.studioUploadInput?.files?.[0];
    if (file) uploadStudioVideoFile(file);
  });
  if (els.uploadDropzone) {
    els.uploadDropzone.addEventListener("dragover", (e) => {
      e.preventDefault();
      els.uploadDropzone.classList.add("drag-over");
    });
    els.uploadDropzone.addEventListener("dragleave", () => els.uploadDropzone.classList.remove("drag-over"));
    els.uploadDropzone.addEventListener("drop", (e) => {
      e.preventDefault();
      els.uploadDropzone.classList.remove("drag-over");
      const file = e.dataTransfer?.files?.[0];
      if (file) uploadStudioVideoFile(file);
    });
  }

  els.btnScanFiles?.addEventListener("click", () => loadWorkspaceFiles({ autoSelectFirst: false }));
  els.btnStageDeleteVideo?.addEventListener("click", async () => {
    const target = activeViewMode === "rendered" ? renderedVideoPath : activeVideoPath;
    if (target) await deleteUserMediaFile(target);
  });

  els.btnAppDialogClose?.addEventListener("click", () => closeAppDialog(false));
  els.btnAppDialogCancel?.addEventListener("click", () => closeAppDialog(false));
  els.btnAppDialogConfirm?.addEventListener("click", () => closeAppDialog(true));
  els.appDialogModal?.addEventListener("click", (e) => {
    if (e.target === els.appDialogModal) closeAppDialog(false);
  });

  els.btnCloseExportModal?.addEventListener("click", closeExportModal);
  els.btnCancelExportModal?.addEventListener("click", closeExportModal);
  els.exportModal?.addEventListener("click", (e) => {
    if (e.target === els.exportModal) closeExportModal();
  });
  els.btnExportModalPickFolder?.addEventListener("click", async () => {
    await pickUserLocalFolder();
    updateExportModalBadges();
  });
  els.btnExportModalBrowseServer?.addEventListener("click", async () => {
    await browseServerExportDir();
    if (els.chkExportUseServerDir) els.chkExportUseServerDir.checked = true;
  });
  els.btnExportModalConfirm?.addEventListener("click", confirmExportModal);

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      if (els.appDialogModal && !els.appDialogModal.classList.contains("hidden")) {
        closeAppDialog(false);
      } else if (els.exportModal && !els.exportModal.classList.contains("hidden")) {
        closeExportModal();
      }
    }
  });

  els.btnStudioAnalyze?.addEventListener("click", runStudioAnalysis);
  els.btnStudioAnalyzeQuick?.addEventListener("click", runStudioAnalysis);
  els.btnReloadProfiles?.addEventListener("click", loadProfiles);
  els.studioPlanProfile?.addEventListener("change", () => selectProfile(els.studioPlanProfile.value));
  els.studioLearnForm?.addEventListener("submit", handleLearnStyle);
  els.createProfileForm?.addEventListener("submit", handleCreateProfile);
  els.btnCheckProfileIntegrity?.addEventListener("click", checkSelectedProfileIntegrity);
  els.btnExportProfileYaml?.addEventListener("click", exportSelectedProfileYaml);
  els.btnListProfileBackups?.addEventListener("click", listProfileBackups);
  els.btnRollbackProfile?.addEventListener("click", rollbackSelectedProfile);
  els.btnReloadMemory?.addEventListener("click", loadPersistentMemory);
  els.memoryPrefForm?.addEventListener("submit", handleAddMemoryPref);
  els.btnCreatePlan?.addEventListener("click", createEditingPlan);
  els.btnEstimateCost?.addEventListener("click", estimateProcessingCost);
  els.btnRenderTop?.addEventListener("click", openExportModal);
  els.btnRenderSide?.addEventListener("click", () => renderRoughCut());
  els.btnOneClickEdit?.addEventListener("click", () => runOneClickEdit(false));
  els.btnQuickPreview?.addEventListener("click", () => runOneClickEdit(true));
  els.btnMobileAiPill?.addEventListener("click", () => runOneClickEdit(false));
  els.btnRunQc?.addEventListener("click", runManualQcInspect);
  els.btnRunBatch?.addEventListener("click", runBatchJobs);
  els.btnReloadJobs?.addEventListener("click", loadBatchJobs);
  els.btnPickUserFolder?.addEventListener("click", pickUserLocalFolder);
  els.btnSaveRenderedToFolder?.addEventListener("click", () => {
    if (renderedVideoPath) saveArtifactToUserLocalFolder(renderedVideoPath, null, lastQcReport);
  });
  els.btnBrowseServerExportDir?.addEventListener("click", browseServerExportDir);
  els.exportDirForm?.addEventListener("submit", saveExportDir);
  els.btnTestExport?.addEventListener("click", testWriteExportFile);
  els.btnReloadAdmin?.addEventListener("click", loadAdminData);
  els.btnRefreshAiStatus?.addEventListener("click", loadLocalAiStatus);
  els.btnAiPromptRun?.addEventListener("click", () => runAiPromptEdit(false));
  els.btnAiPromptPlan?.addEventListener("click", () => runAiPromptEdit(true));
  els.aiPromptInput?.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      runAiPromptEdit(false);
    }
  });
  els.quickOpSelect?.addEventListener("change", renderQuickOpFields);
  els.btnRunQuickEdit?.addEventListener("click", runQuickEdit);
  document.querySelectorAll("[data-ai-prompt]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (els.aiPromptInput) {
        els.aiPromptInput.value = btn.getAttribute("data-ai-prompt") || "";
        els.aiPromptInput.focus();
      }
    });
  });
  renderQuickOpFields();

  bootstrapSession();
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", init);
} else {
  init();
}
