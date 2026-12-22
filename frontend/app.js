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
  btnSaveProject: document.getElementById("btn-save-project"),
  btnOpenProjects: document.getElementById("btn-open-projects"),
  btnCloseProjects: document.getElementById("btn-close-projects"),
  projectsPopover: document.getElementById("projects-popover"),
  projectsList: document.getElementById("projects-list"),
  btnUndoAction: document.getElementById("btn-undo-action"),
  btnRedoAction: document.getElementById("btn-redo-action"),
  btnInspectorTabManual: document.getElementById("btn-inspector-tab-manual"),
  btnInspectorTabAi: document.getElementById("btn-inspector-tab-ai"),
  inspectorTabManual: document.getElementById("inspector-tab-manual"),
  inspectorTabAi: document.getElementById("inspector-tab-ai"),
  manualInspectorTitle: document.getElementById("manual-inspector-title"),
  manualInspectorBody: document.getElementById("manual-inspector-body"),
  btnResetManualTimeline: document.getElementById("btn-reset-manual-timeline"),
  manualFitMode: document.getElementById("manual-fit-mode"),
  manualSplitScreen: document.getElementById("manual-split-screen"),
  manualResolution: document.getElementById("manual-resolution"),
  manualQuality: document.getElementById("manual-quality"),
  manualOutputFormat: document.getElementById("manual-output-format"),
  manualCodec: document.getElementById("manual-codec"),
  manualFpsSelect: document.getElementById("manual-fps-select"),
  btnRenderManualTimeline: document.getElementById("btn-render-manual-timeline"),
  btnRenderManualPreview: document.getElementById("btn-render-manual-preview"),
  btnExtractCover: document.getElementById("btn-extract-cover"),
  stageOverlayLayer: document.getElementById("stage-overlay-layer"),
  studioBgmPlayer: document.getElementById("studio-bgm-player"),

  radExportExisting: document.getElementById("rad-export-existing"),
  radExportManual: document.getElementById("rad-export-manual"),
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
  aiVisualMode: document.getElementById("ai-visual-mode"),
  chkAiVoiceover: document.getElementById("chk-ai-voiceover"),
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

  btnTimelineStart: document.getElementById("btn-timeline-start"),
  btnTimelineStepBack: document.getElementById("btn-timeline-step-back"),
  btnTimelinePlay: document.getElementById("btn-timeline-play"),
  btnTimelineStepFwd: document.getElementById("btn-timeline-step-fwd"),
  btnTimelineCut: document.getElementById("btn-timeline-cut"),
  btnTimelineDelete: document.getElementById("btn-timeline-delete"),
  btnTimelineDuplicate: document.getElementById("btn-timeline-duplicate"),
  btnTimelineFreeze: document.getElementById("btn-timeline-freeze"),
  btnTimelineDetachAudio: document.getElementById("btn-timeline-detach-audio"),
  btnTimelineMoveLeft: document.getElementById("btn-timeline-move-left"),
  btnTimelineMoveRight: document.getElementById("btn-timeline-move-right"),
  overlayUploadInput: document.getElementById("overlay-upload-input"),
  btnTimelineAddOverlay: document.getElementById("btn-timeline-add-overlay"),
  btnTimelineAddBlur: document.getElementById("btn-timeline-add-blur"),
  btnTimelineAddText: document.getElementById("btn-timeline-add-text"),
  btnTimelineAutoCaptions: document.getElementById("btn-timeline-auto-captions"),
  btnTimelineAddAudio: document.getElementById("btn-timeline-add-audio"),
  btnTimelineAddSfx: document.getElementById("btn-timeline-add-sfx"),
  btnTimelineRecordVoice: document.getElementById("btn-timeline-record-voice"),
  btnTimelineSnap: document.getElementById("btn-timeline-snap"),
  timelineTrackLabels: document.getElementById("timeline-track-labels"),
  timelineLabelsText: document.getElementById("timeline-labels-text"),
  timelineLabelsOverlay: document.getElementById("timeline-labels-overlay"),
  timelineLabelsAudio: document.getElementById("timeline-labels-audio"),
  timelineTrackOverlays: document.getElementById("timeline-track-overlays"),
  timelineWaveformCanvas: document.getElementById("timeline-waveform-canvas"),
  btnTimelineZoomOut: document.getElementById("btn-timeline-zoom-out"),
  btnTimelineZoomIn: document.getElementById("btn-timeline-zoom-in"),
  btnTimelineZoomFit: document.getElementById("btn-timeline-zoom-fit"),
  timelineZoomRange: document.getElementById("timeline-zoom-range"),
  timelineScrollArea: document.getElementById("timeline-scroll-area"),
  timelineCanvas: document.getElementById("timeline-canvas"),
  timelineRuler: document.getElementById("timeline-ruler"),
  timelinePlayhead: document.getElementById("timeline-playhead"),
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
  stopTimelinePlayback();
  if (els.studioVideoPlayer) {
    try {
      els.studioVideoPlayer.pause();
    } catch (_) {
      // Ignore
    }
    els.studioVideoPlayer.removeAttribute("src");
    els.studioVideoPlayer.removeAttribute("data-loaded-path");
    els.studioVideoPlayer.style.filter = "";
    els.studioVideoPlayer.style.transform = "";
    els.studioVideoPlayer.load();
    els.studioVideoPlayer.classList.add("hidden");
  }
  els.stageEmptyState?.classList.remove("hidden");
  activeVideoPath = "";
  activeViewMode = "source";
  lastAnalysisData = null;
  lastEditingPlan = null;
  selectedSegmentId = null;
  timelineState.clips = [];
  timelineState.overlays = [];
  timelineState.textOverlays = [];
  timelineState.audioTracks = [];
  timelineState.playheadSec = 0;
  timelineState.selected = null;
  timelineState.dirty = false;
  undoStack.length = 0;
  redoStack.length = 0;
  els.btnViewSource?.classList.add("active");
  els.btnViewRendered?.classList.remove("active");
  if (els.activeProjectBadge) els.activeProjectBadge.textContent = "Video chưa đặt tên";
  if (els.timelineTimecode) els.timelineTimecode.textContent = "00:00.0 / 00:00.0";
  if (els.timelinePlayhead) els.timelinePlayhead.style.left = "0px";
  if (els.studioPlanSummary) {
    els.studioPlanSummary.textContent = "Chọn video để bắt đầu cắt ghép";
  }
  if (els.timelineTrackSegments) {
    els.timelineTrackSegments.innerHTML = `
      <div class="tl-demo-seg hook">Hook</div>
      <div class="tl-demo-seg main">Main · Nội dung chính</div>
      <div class="tl-demo-seg ending">Ending</div>
    `;
  }
  [
    els.timelineTrackScenes,
    els.timelineTrackOverlays,
    els.timelineLabelsText,
    els.timelineLabelsOverlay,
    els.timelineLabelsAudio,
  ].forEach((el) => {
    if (el) {
      el.innerHTML = "";
      el.classList.add("hidden");
    }
  });
  if (els.timelineTrackAudio) {
    els.timelineTrackAudio.innerHTML = `<canvas id="timeline-waveform-canvas" class="waveform-canvas"></canvas>`;
    els.timelineTrackAudio.classList.add("hidden");
    els.timelineWaveformCanvas = document.getElementById("timeline-waveform-canvas");
  }
  if (els.stageOverlayLayer) els.stageOverlayLayer.innerHTML = "";
  if (els.segmentInspector) {
    els.segmentInspector.innerHTML =
      "Nhấp vào một khối trên Timeline bên dưới để xem và nhảy tới phân đoạn đó.";
  }
  renderManualInspector();
  updateTimelineToolbarState();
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

function loadVideoIntoPlayer(videoPath, mode = "source", seekSec = null) {
  if (!videoPath || !els.studioVideoPlayer) return;
  activeViewMode = mode;
  els.btnViewSource?.classList.toggle("active", mode === "source");
  els.btnViewRendered?.classList.toggle("active", mode === "rendered");

  const streamUrl = buildUrl(
    `/api/media/stream?path=${encodeURIComponent(videoPath)}&token=${encodeURIComponent(authToken)}`
  );
  const currentSrc = els.studioVideoPlayer.getAttribute("data-loaded-path") || "";
  if (currentSrc !== normalizeMediaPath(videoPath)) {
    els.studioVideoPlayer.setAttribute("data-loaded-path", normalizeMediaPath(videoPath));
    els.studioVideoPlayer.src = streamUrl;
    els.studioVideoPlayer.load();
  }
  els.studioVideoPlayer.classList.remove("hidden");
  els.stageEmptyState?.classList.add("hidden");
  if (mode === "rendered") {
    els.studioVideoPlayer.style.filter = "";
    els.studioVideoPlayer.style.transform = "";
    els.studioVideoPlayer.playbackRate = 1;
    els.studioVideoPlayer.controls = true;
    els.stageOverlayLayer?.classList.add("hidden");
  } else {
    els.studioVideoPlayer.controls = false;
    els.stageOverlayLayer?.classList.remove("hidden");
  }
  if (seekSec !== null && Number.isFinite(seekSec)) {
    try {
      els.studioVideoPlayer.currentTime = Math.max(0, seekSec);
    } catch (_) {
      // Wait for metadata load
    }
  }
  updateStageCaption();
  updateStageDeleteButton();
}

function selectSourceVideo(pathStr, labelName) {
  const changed = !isSameMediaPath(activeVideoPath, pathStr);
  activeVideoPath = pathStr;
  if (els.activeProjectBadge) els.activeProjectBadge.textContent = labelName || mediaBasename(pathStr);
  stopTimelinePlayback();
  loadVideoIntoPlayer(pathStr, "source", 0);
  if (changed) {
    initTimelineFromVideo(pathStr, null, { force: true });
  }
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
  if (els.btnRenderManualTimeline) els.btnRenderManualTimeline.disabled = !canOperate || !timelineState.clips.length;
  if (els.btnRenderManualPreview) els.btnRenderManualPreview.disabled = !canOperate || !timelineState.clips.length;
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
            <button type="button" class="thumb-add-btn" data-add-path="${escapeHtml(uidPrefix)}" data-add-name="${escapeHtml(f.name)}" title="Thêm clip này vào Timeline">+</button>
            <button type="button" class="thumb-del-btn" data-del-path="${escapeHtml(uidPrefix)}" data-del-name="${escapeHtml(f.name)}" title="Xóa video">✕</button>
            <span class="thumb-badge">${escapeHtml(formatBytes(f.size_bytes))}</span>
          </div>
          <div class="thumb-name" title="${escapeHtml(f.name)}">${escapeHtml(f.name)}</div>
        </div>`;
      })
      .join("");

    els.mediaInputList.querySelectorAll(".thumb-tile").forEach((tile) => {
      tile.addEventListener("click", (e) => {
        if (e.target.closest(".thumb-del-btn") || e.target.closest(".thumb-add-btn")) return;
        selectSourceVideo(tile.dataset.srcPath, tile.dataset.srcName);
        applyRbacUi();
      });
    });

    els.mediaInputList.querySelectorAll(".thumb-add-btn").forEach((btn) => {
      btn.addEventListener("click", async (e) => {
        e.stopPropagation();
        await appendClipToTimeline(btn.dataset.addPath, btn.dataset.addName);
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
            <button type="button" class="btn btn-outline btn-xs btn-edit-out" data-edit-path="${escapeHtml(f.path)}" data-edit-name="${escapeHtml(f.name)}">Chỉnh tay</button>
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

  els.mediaOutputList.querySelectorAll(".btn-edit-out").forEach((btn) => {
    btn.addEventListener("click", () => {
      selectSourceVideo(btn.dataset.editPath, btn.dataset.editName);
      switchInspectorTab("manual");
      applyRbacUi();
      showToast(`Đã nạp '${btn.dataset.editName}' vào Timeline chỉnh tay.`, "ok");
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
    try {
      const uid = currentUser?.id || "anon";
      localStorage.removeItem(`framemint_draft_${uid}_${normalizeMediaPath(pathStr)}`);
    } catch (_) {
      // Ignore storage errors
    }
    sourceMetaCache.delete(normalizeMediaPath(pathStr));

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
  if (timelineState.clips.length > 0) {
    renderManualTimeline();
    return;
  }
  const analysis = lastAnalysisData;
  const plan = lastEditingPlan;

  const totalDur = Number(
    analysis?.metadata?.duration_sec || plan?.structure_summary?.source_duration_sec || 0
  );
  const silences = analysis?.audio?.silence_intervals || [];
  if (totalDur > 0 && silences.length && els.timelineTrackAudio) {
    els.timelineTrackAudio.innerHTML = silences
      .map((s) => {
        const leftPct = Math.min(100, (s.start_sec / totalDur) * 100);
        const widthPct = Math.max(1.2, ((s.end_sec - s.start_sec) / totalDur) * 100);
        return `<div class="tl-silence-gap" style="left:${leftPct.toFixed(2)}%;width:${widthPct.toFixed(2)}%;" title="Khoảng lặng ${s.start_sec.toFixed(2)}s - ${s.end_sec.toFixed(2)}s"></div>`;
      })
      .join("");
  }

  const scenes = analysis?.editing?.scenes || [];
  if (totalDur > 0 && scenes.length && els.timelineTrackScenes) {
    els.timelineTrackScenes.innerHTML = scenes
      .map((sc) => {
        const pct = Math.max(4, (sc.duration_sec / totalDur) * 100);
        return `<div class="tl-scene-block" style="width:${pct.toFixed(2)}%;" title="Cảnh #${sc.index}: ${sc.start_sec}s → ${sc.end_sec}s">Cảnh #${sc.index}</div>`;
      })
      .join("");
  }

  if (!plan || !plan.segments?.length || !els.timelineTrackSegments) return;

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
    if (plan.segments?.length && activeVideoPath) {
      importAiPlanIntoManualTimeline(plan, activeVideoPath);
    }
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
          ${j.status === "failed" ? `<button type="button" class="btn btn-outline btn-xs btn-resume-job" data-job-id="${escapeHtml(j.job_id)}">Resume</button>` : `<span class="chip ${j.status === "completed" ? "ok" : ""}">${escapeHtml(j.status)}</span>`}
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
  const hasManualClips = timelineState.clips.length > 0 && timelineState.dirty;
  if (els.radExportExisting) {
    els.radExportExisting.disabled = !hasExistingRendered;
    els.radExportExisting.checked = hasExistingRendered && !hasManualClips;
  }
  if (els.radExportManual) {
    els.radExportManual.disabled = timelineState.clips.length === 0;
    els.radExportManual.checked = hasManualClips;
  }
  if (els.radExportRender) {
    els.radExportRender.disabled = !activeVideoPath && !lastEditingPlan;
    els.radExportRender.checked = !hasExistingRendered && !hasManualClips;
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

  let sourceMode = "render";
  if (els.radExportManual?.checked && timelineState.clips.length > 0) sourceMode = "manual";
  else if (els.radExportExisting?.checked && renderedVideoPath) sourceMode = "existing";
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

  if (sourceMode === "manual") {
    const manualRes = await renderManualTimelineVideo({ preview: false, suppressToast: true });
    if (!manualRes || !manualRes.output_path) return;
    targetVideoPath = manualRes.exported_path || manualRes.output_path;
    qcObj = null;
    qcScore = null;
  } else if (sourceMode === "render" || !targetVideoPath) {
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
      const freeEngines = data?.media_providers?.free_engines || [];
      const engineHint = freeEngines.length ? freeEngines.slice(0, 3).join(" + ") : "Chế độ Local";
      els.claudeCliStatusBadge.className = "status-pill status-pill-ok";
      els.claudeCliStatusBadge.textContent = `● AI Free sẵn sàng (${engineHint})`;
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
          visual_mode: els.aiVisualMode?.value || "auto",
          enable_voiceover: Boolean(els.chkAiVoiceover?.checked ?? true),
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
  if (!activeVideoPath) {
    showToast("Hãy chọn một video ở Thư viện trước.", "warn");
    return;
  }
  const op = els.quickOpSelect?.value || "info";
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
          video_path: activeVideoPath,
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

/* ============================================================
   CapCut-Style Manual Multi-Track Timeline Editor
   ============================================================ */
const TIMELINE_MIN_CLIP_DUR = 0.15;
const MAX_UNDO_STEPS = 50;

const FILTER_CSS_MAP = {
  none: "",
  warm: "sepia(0.18) saturate(1.18) hue-rotate(-6deg)",
  cool: "hue-rotate(12deg) saturate(1.06) brightness(1.02)",
  vivid: "contrast(1.12) saturate(1.38) brightness(1.03)",
  cinematic: "contrast(1.16) saturate(0.86) sepia(0.08)",
  bw: "grayscale(1) contrast(1.14)",
  vintage: "sepia(0.45) contrast(0.95) brightness(1.03)",
};

const FILTER_LABELS = [
  ["none", "Gốc"],
  ["warm", "Ấm áp"],
  ["cool", "Mát mẻ"],
  ["vivid", "Sống động"],
  ["cinematic", "Điện ảnh"],
  ["bw", "Đen trắng"],
  ["vintage", "Cổ điển"],
];

const TRANSITION_OPTIONS = [
  ["none", "Không (Cắt thẳng)"],
  ["fade", "Mờ dần (Fade)"],
  ["fadeblack", "Qua màn đen"],
  ["dissolve", "Hòa trộn (Dissolve)"],
  ["slideleft", "Trượt sang trái"],
  ["wipeleft", "Quét sang trái"],
  ["wiperight", "Quét sang phải"],
];

const timelineState = {
  clips: [],
  overlays: [],
  textOverlays: [],
  audioTracks: [],
  playheadSec: 0,
  zoomPxPerSec: 56,
  selected: null, // { type: "clip" | "overlay" | "text" | "audio", id: string }
  fitMode: "crop",
  splitScreen: "none",
  resolution: "1080p",
  quality: "high",
  codec: "h264",
  outputFormat: "mp4",
  fps: 30,
  snapEnabled: true,
  trackFlags: { videoLocked: false, overlayHidden: false, textHidden: false, audioMuted: false },
  projectId: null,
  projectName: "",
  dirty: false,
  isPlaying: false,
};

const undoStack = [];
const redoStack = [];
const sourceMetaCache = new Map(); // normalized path -> { durationSec, label }
const filmstripCache = new Map(); // normalized path -> url
const waveformCache = new Map(); // normalized path -> { peaks, duration_sec, has_audio }
let timelineAssetsCache = { bgm: [], sfx: [], fonts: [], luts: [], broll: [], overlays: [], voiceovers: [] };
let activeInspectorTab = "manual";
let playbackRafId = null;
let playbackLastTs = 0;
let voiceRecorder = null;
let voiceChunks = [];
let voiceRecordStartSec = 0;
let draggingClipId = null;
const previewAudioPool = new Map(); // trackId -> HTMLAudioElement

function getDraftStorageKey() {
  const uid = currentUser?.id || "anon";
  return `framemint_draft_${uid}_${normalizeMediaPath(activeVideoPath || "none")}`;
}

function autoSaveLocalDraft() {
  if (!timelineState.clips.length || !activeVideoPath) return;
  try {
    localStorage.setItem(
      getDraftStorageKey(),
      JSON.stringify({
        clips: timelineState.clips,
        overlays: timelineState.overlays,
        textOverlays: timelineState.textOverlays,
        audioTracks: timelineState.audioTracks,
        fitMode: timelineState.fitMode,
        splitScreen: timelineState.splitScreen,
        resolution: timelineState.resolution,
        quality: timelineState.quality,
        codec: timelineState.codec,
        outputFormat: timelineState.outputFormat,
        fps: timelineState.fps,
      })
    );
  } catch (_) {
    // Ignore quota errors
  }
  scheduleProjectAutoSave();
  if (typeof renderSubtitleEditorList === "function") {
    renderSubtitleEditorList();
  }
}

let projectAutoSaveTimer = null;
let lastProjectsCache = [];
let activeTimelineRenderId = null;
let activeTimelineRenderSource = null;
let activeTimelineRenderPollTimer = null;
let auditionAudioEl = null;
let aiSuggestionsCache = [];

function setSaveStatusBadge(state, labelText = "") {
  const el = document.getElementById("save-status-badge");
  if (!el) return;
  if (!state) {
    el.classList.add("hidden");
    return;
  }
  el.classList.remove("hidden", "saving", "saved", "error");
  el.classList.add(state);
  if (labelText) {
    el.textContent = labelText;
  } else if (state === "saving") {
    el.textContent = "Đang lưu...";
  } else if (state === "saved") {
    el.textContent = "Đã lưu";
  } else if (state === "error") {
    el.textContent = "Lưu lỗi · Thử lại";
  }
}

function buildProjectStatePayload() {
  return {
    activeVideoPath,
    targetAspectRatio,
    clips: timelineState.clips,
    overlays: timelineState.overlays,
    textOverlays: timelineState.textOverlays,
    audioTracks: timelineState.audioTracks,
    fitMode: timelineState.fitMode,
    splitScreen: timelineState.splitScreen,
    resolution: timelineState.resolution,
    quality: timelineState.quality,
    codec: timelineState.codec,
    outputFormat: timelineState.outputFormat,
    fps: timelineState.fps,
  };
}

function scheduleProjectAutoSave() {
  if (!timelineState.projectId || !timelineState.projectName || !authToken || !timelineState.clips.length) {
    return;
  }
  setSaveStatusBadge("saving");
  if (projectAutoSaveTimer) clearTimeout(projectAutoSaveTimer);
  projectAutoSaveTimer = setTimeout(() => {
    projectAutoSaveTimer = null;
    saveProjectToServer({ silent: true });
  }, 2000);
}

function tryRestoreLocalDraft(sourcePath) {
  if (!sourcePath) return false;
  try {
    const uid = currentUser?.id || "anon";
    const raw = localStorage.getItem(`framemint_draft_${uid}_${normalizeMediaPath(sourcePath)}`);
    if (!raw) return false;
    const saved = JSON.parse(raw);
    if (!Array.isArray(saved.clips) || !saved.clips.length) return false;
    timelineState.clips = saved.clips;
    timelineState.overlays = Array.isArray(saved.overlays) ? saved.overlays : [];
    timelineState.textOverlays = Array.isArray(saved.textOverlays) ? saved.textOverlays : [];
    timelineState.audioTracks = Array.isArray(saved.audioTracks) ? saved.audioTracks : [];
    timelineState.fitMode = saved.fitMode || "crop";
    timelineState.splitScreen = saved.splitScreen || "none";
    timelineState.resolution = saved.resolution || "1080p";
    timelineState.quality = saved.quality || "high";
    timelineState.codec = saved.codec || "h264";
    timelineState.outputFormat = saved.outputFormat || "mp4";
    timelineState.fps = Number(saved.fps || 30);
    timelineState.selected = { type: "clip", id: timelineState.clips[0].id };
    timelineState.dirty = true;
    syncExportSettingControls();
    return true;
  } catch (_) {
    return false;
  }
}

function syncExportSettingControls() {
  if (els.manualFitMode) els.manualFitMode.value = timelineState.fitMode;
  if (els.manualSplitScreen) els.manualSplitScreen.value = timelineState.splitScreen;
  if (els.manualResolution) els.manualResolution.value = timelineState.resolution;
  if (els.manualQuality) els.manualQuality.value = timelineState.quality;
  if (els.manualCodec) els.manualCodec.value = timelineState.codec;
  if (els.manualOutputFormat) els.manualOutputFormat.value = timelineState.outputFormat;
  if (els.manualFpsSelect) els.manualFpsSelect.value = String(timelineState.fps);
}

async function loadTimelineAssets() {
  try {
    const { data } = await apiFetch("/api/studio/timeline/assets");
    timelineAssetsCache = {
      bgm: data.bgm || [],
      sfx: data.sfx || [],
      fonts: data.fonts || [],
      luts: data.luts || [],
      broll: data.broll || [],
      overlays: data.overlays || [],
      voiceovers: data.voiceovers || [],
    };
  } catch (_) {
    // Keep defaults
  }
}

async function fetchWaveformForMedia(mediaPath) {
  const key = normalizeMediaPath(mediaPath);
  if (!key || !authToken) return null;
  if (waveformCache.has(key)) return waveformCache.get(key);
  try {
    const { data } = await apiFetch(`/api/studio/timeline/waveform?path=${encodeURIComponent(mediaPath)}&bins=220`);
    waveformCache.set(key, data);
    drawMainWaveformCanvas();
    return data;
  } catch (_) {
    return null;
  }
}

function drawMainWaveformCanvas() {
  const canvas = els.timelineWaveformCanvas;
  if (!canvas || !timelineState.clips.length || !timelineState.audioTracks.length) return;
  const lane = els.timelineTrackAudio?.querySelector(".audio-lane") || els.timelineTrackAudio;
  const width = Math.max(200, lane?.clientWidth || 680);
  const height = Math.max(24, lane?.clientHeight || 32);
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  ctx.clearRect(0, 0, width, height);

  const ranges = computeClipRanges();
  const pxPerSec = timelineState.zoomPxPerSec;
  const midY = height / 2;
  ctx.fillStyle = "rgba(109, 93, 246, 0.55)";

  for (const r of ranges) {
    const wf = waveformCache.get(normalizeMediaPath(r.clip.sourcePath));
    if (!wf || !wf.has_audio || !wf.peaks?.length) continue;
    const srcDur = Math.max(0.1, wf.duration_sec || r.clip.sourceDurationSec || 1);
    const clipX = r.tlStart * pxPerSec;
    const clipW = Math.max(4, r.dur * pxPerSec);
    const barStep = 3;
    const numBars = Math.max(2, Math.floor(clipW / barStep));
    for (let i = 0; i < numBars; i += 1) {
      const frac = i / numBars;
      const srcT = r.clip.startSec + frac * (r.clip.endSec - r.clip.startSec);
      const binIdx = Math.min(wf.peaks.length - 1, Math.max(0, Math.floor((srcT / srcDur) * wf.peaks.length)));
      const amp = r.clip.muted ? 0.05 : Number(wf.peaks[binIdx] || 0);
      const barH = Math.max(2, amp * (height - 6));
      ctx.fillRect(clipX + i * barStep, midY - barH / 2, 2, barH);
    }
  }
}

function snapTime(candidateSec, ignoreId = null, bypassSnap = false) {
  if (!timelineState.snapEnabled || bypassSnap) return candidateSec;
  const thresholdSec = 10 / Math.max(20, timelineState.zoomPxPerSec);
  const points = [0, timelineState.playheadSec];
  for (const r of computeClipRanges()) {
    if (r.clip.id !== ignoreId) {
      points.push(r.tlStart, r.tlEnd);
    }
  }
  for (const t of timelineState.textOverlays) {
    if (t.id !== ignoreId) points.push(t.startSec, t.endSec);
  }
  for (const o of timelineState.overlays) {
    if (o.id !== ignoreId) points.push(o.startSec, o.endSec);
  }
  let best = candidateSec;
  let bestDist = thresholdSec;
  for (const p of points) {
    const d = Math.abs(p - candidateSec);
    if (d < bestDist) {
      bestDist = d;
      best = p;
    }
  }
  return best;
}

function makeTimelineId(prefix) {
  return `${prefix}_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 6)}`;
}

function getFilmstripUrl(sourcePath) {
  const key = normalizeMediaPath(sourcePath);
  if (filmstripCache.has(key)) return filmstripCache.get(key);
  if (!authToken) return "";
  const url = buildUrl(
    `/api/studio/timeline/thumbnails?path=${encodeURIComponent(sourcePath)}&frames=10&token=${encodeURIComponent(authToken)}`
  );
  filmstripCache.set(key, url);
  return url;
}

function getClipOutputDuration(clip) {
  const raw = Math.max(TIMELINE_MIN_CLIP_DUR, Number(clip.endSec) - Number(clip.startSec));
  return raw / Math.max(0.25, Number(clip.speed || 1));
}

function computeClipRanges() {
  const ranges = [];
  let cursor = 0;
  for (let i = 0; i < timelineState.clips.length; i += 1) {
    const clip = timelineState.clips[i];
    const dur = getClipOutputDuration(clip);
    ranges.push({
      clip,
      index: i,
      tlStart: cursor,
      tlEnd: cursor + dur,
      dur,
    });
    cursor += dur;
  }
  return ranges;
}

function getVideoClipsDuration() {
  const ranges = computeClipRanges();
  return ranges.length ? ranges[ranges.length - 1].tlEnd : 0;
}

function getTimelineDuration() {
  const clipTotal = getVideoClipsDuration();
  if (timelineState.clips.length > 0) {
    return clipTotal;
  }
  const ovMax = timelineState.overlays.reduce((m, o) => Math.max(m, Number(o.endSec || 0)), 0);
  const textMax = timelineState.textOverlays.reduce((m, t) => Math.max(m, Number(t.endSec || 0)), 0);
  const audioMax = timelineState.audioTracks.reduce((m, a) => {
    const d = a.durationSec ? Number(a.startSec) + Number(a.durationSec) : 0;
    return Math.max(m, d);
  }, 0);
  return Math.max(ovMax, textMax, audioMax, 0);
}

function computeClipSourceTime(range, tlTime) {
  const { clip, tlStart } = range;
  const clipStart = Number(clip.startSec || 0);
  const clipEnd = Number(clip.endSec || clip.sourceDurationSec || clipStart);
  if (clip.freezeFrame) return clipStart;
  const offsetSrc = Math.max(0, tlTime - tlStart) * Math.max(0.25, Number(clip.speed || 1));
  const raw = clip.reverse ? clipEnd - offsetSrc : clipStart + offsetSrc;
  return Math.max(clipStart, Math.min(clipEnd, raw));
}

function ensureTimelinePreviewMode() {
  if (activeViewMode === "source" || !timelineState.clips.length) return;
  const range = findClipRangeAtTime(timelineState.playheadSec) || { clip: timelineState.clips[0], tlStart: 0 };
  const srcTime = computeClipSourceTime(range, timelineState.playheadSec);
  loadVideoIntoPlayer(range.clip.sourcePath, "source", srcTime);
}

function getTimelineListByKind(kind) {
  if (kind === "text") return timelineState.textOverlays;
  if (kind === "overlay") return timelineState.overlays;
  if (kind === "audio") return timelineState.audioTracks;
  return null;
}

function getItemTimeRange(item, kind, totalDur = 0) {
  const start = Math.max(0, Number(item.startSec || 0));
  if (kind === "audio") {
    const dur = Number(item.durationSec || totalDur || 5);
    return { start, end: start + Math.max(0.2, dur) };
  }
  return { start, end: Math.max(start + 0.1, Number(item.endSec || start + 1)) };
}

function itemsOverlapInTime(aStart, aEnd, bStart, bEnd, eps = 0.02) {
  return aStart < bEnd - eps && bStart < aEnd - eps;
}

function findAvailableTrackIndex(
  list,
  kind,
  startSec,
  endSec,
  { excludeId = null, preferredTrack = null, forceNew = false, totalDur = 0 } = {}
) {
  const others = (list || []).filter((it) => it && it.id !== excludeId);
  if (forceNew) {
    return others.reduce((m, it) => Math.max(m, Number.isInteger(it.trackIndex) ? it.trackIndex : 0), -1) + 1;
  }
  const laneFree = (laneIdx) => {
    for (const other of others) {
      const otherLane = Number.isInteger(other.trackIndex) && other.trackIndex >= 0 ? other.trackIndex : 0;
      if (otherLane !== laneIdx) continue;
      const r = getItemTimeRange(other, kind, totalDur);
      if (itemsOverlapInTime(startSec, endSec, r.start, r.end)) return false;
    }
    return true;
  };
  if (preferredTrack !== null && preferredTrack >= 0 && laneFree(preferredTrack)) {
    return preferredTrack;
  }
  let lane = 0;
  while (!laneFree(lane)) lane += 1;
  return lane;
}

function normalizeLaneIndices(list, kind, totalDur = 0) {
  if (!Array.isArray(list) || !list.length) return 0;
  const placed = [];
  for (const item of list) {
    const r = getItemTimeRange(item, kind, totalDur);
    const hasValidIdx = Number.isInteger(item.trackIndex) && item.trackIndex >= 0;
    const preferred = hasValidIdx ? item.trackIndex : null;
    const laneIdx = findAvailableTrackIndex(placed, kind, r.start, r.end, {
      preferredTrack: preferred,
      totalDur,
    });
    item.trackIndex = laneIdx;
    placed.push(item);
  }
  const distinct = [...new Set(list.map((it) => it.trackIndex))].sort((a, b) => a - b);
  const compactMap = new Map(distinct.map((oldIdx, newIdx) => [oldIdx, newIdx]));
  for (const item of list) {
    item.trackIndex = compactMap.get(item.trackIndex) ?? 0;
  }
  return distinct.length;
}

function getLaneCount(kind) {
  const list = getTimelineListByKind(kind);
  if (!list || !list.length) return 0;
  return Math.max(...list.map((it) => (Number.isInteger(it.trackIndex) && it.trackIndex >= 0 ? it.trackIndex : 0))) + 1;
}

function moveItemToSeparateLane(kind, id) {
  const list = getTimelineListByKind(kind);
  if (!list) return;
  const item = list.find((it) => it.id === id);
  if (!item) return;
  const totalDur = getTimelineDuration();
  const r = getItemTimeRange(item, kind, totalDur);
  pushUndoSnapshot();
  item.trackIndex = findAvailableTrackIndex(list, kind, r.start, r.end, {
    excludeId: id,
    forceNew: true,
    totalDur,
  });
  normalizeLaneIndices(list, kind, totalDur);
  timelineState.dirty = true;
  renderManualTimeline();
  renderStageOverlays();
  renderManualInspector();
  showToast(`Đã tách lớp ra dòng #${item.trackIndex + 1}!`, "ok");
}

function moveItemToLane(kind, id, targetLane) {
  const list = getTimelineListByKind(kind);
  if (!list) return;
  const item = list.find((it) => it.id === id);
  if (!item) return;
  const totalDur = getTimelineDuration();
  const r = getItemTimeRange(item, kind, totalDur);
  const desired = Math.max(0, Number(targetLane || 0));
  pushUndoSnapshot();
  const chosen = findAvailableTrackIndex(list, kind, r.start, r.end, {
    excludeId: id,
    preferredTrack: desired,
    totalDur,
  });
  item.trackIndex = chosen;
  normalizeLaneIndices(list, kind, totalDur);
  timelineState.dirty = true;
  renderManualTimeline();
  renderStageOverlays();
  renderManualInspector();
  if (chosen !== desired) {
    showToast("Dòng đích bị trùng thời gian, đã chuyển sang dòng trống gần nhất.", "info");
  }
}

function findClipRangeAtTime(t) {
  const ranges = computeClipRanges();
  if (!ranges.length) return null;
  const clamped = Math.max(0, Math.min(t, ranges[ranges.length - 1].tlEnd));
  for (const r of ranges) {
    if (clamped >= r.tlStart && clamped < r.tlEnd) return r;
  }
  return ranges[ranges.length - 1];
}

function snapshotTimeline() {
  return JSON.stringify({
    clips: timelineState.clips,
    overlays: timelineState.overlays,
    textOverlays: timelineState.textOverlays,
    audioTracks: timelineState.audioTracks,
    selected: timelineState.selected,
    fitMode: timelineState.fitMode,
    splitScreen: timelineState.splitScreen,
    resolution: timelineState.resolution,
    quality: timelineState.quality,
    codec: timelineState.codec,
    outputFormat: timelineState.outputFormat,
    fps: timelineState.fps,
    dirty: timelineState.dirty,
  });
}

function restoreTimelineSnapshot(raw) {
  try {
    const snap = JSON.parse(raw);
    timelineState.clips = Array.isArray(snap.clips) ? snap.clips : [];
    timelineState.overlays = Array.isArray(snap.overlays) ? snap.overlays : [];
    timelineState.textOverlays = Array.isArray(snap.textOverlays) ? snap.textOverlays : [];
    timelineState.audioTracks = Array.isArray(snap.audioTracks) ? snap.audioTracks : [];
    timelineState.selected = snap.selected || null;
    timelineState.fitMode = snap.fitMode || "crop";
    timelineState.splitScreen = snap.splitScreen || "none";
    timelineState.resolution = snap.resolution || "1080p";
    timelineState.quality = snap.quality || "high";
    timelineState.codec = snap.codec || "h264";
    timelineState.outputFormat = snap.outputFormat || "mp4";
    timelineState.fps = Number(snap.fps || 30);
    timelineState.dirty = Boolean(snap.dirty);
    syncExportSettingControls();
    const total = getTimelineDuration();
    timelineState.playheadSec = Math.max(0, Math.min(timelineState.playheadSec, total));
    renderManualTimeline();
    renderManualInspector();
    ensureTimelinePreviewMode();
    syncVideoElementToPlayhead(true);
    updateTimelineToolbarState();
    applyRbacUi();
  } catch (_) {
    // Ignore invalid snapshot
  }
}

function pushUndoSnapshot() {
  const snap = snapshotTimeline();
  if (undoStack.length && undoStack[undoStack.length - 1] === snap) return;
  undoStack.push(snap);
  if (undoStack.length > MAX_UNDO_STEPS) undoStack.shift();
  redoStack.length = 0;
  updateTimelineToolbarState();
}

function undoTimeline() {
  if (!undoStack.length) {
    showToast("Không còn bước nào để hoàn tác.", "info");
    return;
  }
  stopTimelinePlayback();
  redoStack.push(snapshotTimeline());
  const prev = undoStack.pop();
  restoreTimelineSnapshot(prev);
}

function redoTimeline() {
  if (!redoStack.length) {
    showToast("Không còn bước nào để làm lại.", "info");
    return;
  }
  stopTimelinePlayback();
  undoStack.push(snapshotTimeline());
  const next = redoStack.pop();
  restoreTimelineSnapshot(next);
}

function switchInspectorTab(tab) {
  activeInspectorTab = tab === "ai" ? "ai" : "manual";
  els.btnInspectorTabManual?.classList.toggle("active", activeInspectorTab === "manual");
  els.btnInspectorTabAi?.classList.toggle("active", activeInspectorTab === "ai");
  els.btnInspectorTabManual?.setAttribute("aria-selected", activeInspectorTab === "manual" ? "true" : "false");
  els.btnInspectorTabAi?.setAttribute("aria-selected", activeInspectorTab === "ai" ? "true" : "false");
  els.inspectorTabManual?.classList.toggle("hidden", activeInspectorTab !== "manual");
  els.inspectorTabAi?.classList.toggle("hidden", activeInspectorTab !== "ai");
}

function createDefaultClip(sourcePath, durationSec, label = "") {
  const dur = Math.max(0.5, Number(durationSec || 5));
  return {
    id: makeTimelineId("clip"),
    sourcePath,
    label: label || mediaBasename(sourcePath),
    sourceDurationSec: dur,
    startSec: 0,
    endSec: Number(dur.toFixed(3)),
    speed: 1.0,
    volume: 1.0,
    muted: false,
    reverse: false,
    freezeFrame: false,
    transitionIn: "none",
    transitionDurationSec: 0.4,
    filterPreset: "none",
    brightness: 0.0,
    contrast: 1.0,
    saturation: 1.0,
    temperature: 0.0,
    sharpen: 0.0,
    vignette: false,
    filmGrain: 0.0,
    shake: false,
    lutPath: "",
    zoom: 1.0,
    panX: 0.0,
    panY: 0.0,
    rotation: 0,
    flipH: false,
    chromaKeyEnabled: false,
    chromaKeyColor: "#00FF00",
    chromaKeySimilarity: 0.25,
    chromaKeyBgColor: "#111827",
  };
}

function fitTimelineZoomToViewport() {
  const total = getTimelineDuration();
  const avail = (els.timelineScrollArea?.clientWidth || 720) - 36;
  if (total <= 0 || avail <= 120) return;
  const ideal = Math.max(20, Math.min(180, Math.floor(avail / total)));
  timelineState.zoomPxPerSec = ideal;
  if (els.timelineZoomRange) els.timelineZoomRange.value = String(ideal);
}

function initTimelineFromVideo(sourcePath, knownDuration = null, { force = false, ignoreDraft = false } = {}) {
  if (!sourcePath) return;
  const norm = normalizeMediaPath(sourcePath);
  const cached = sourceMetaCache.get(norm);
  const dur = knownDuration && knownDuration > 0 ? knownDuration : cached?.durationSec || 0;

  if (!force && timelineState.clips.length > 0) {
    if (dur > 0) {
      timelineState.clips.forEach((c) => {
        if (normalizeMediaPath(c.sourcePath) === norm && c.sourceDurationSec !== dur) {
          c.sourceDurationSec = dur;
          if (c.endSec > dur) c.endSec = Number(dur.toFixed(3));
        }
      });
      renderManualTimeline();
      renderManualInspector();
    }
    return;
  }

  if (dur <= 0) {
    timelineState.clips = [];
    timelineState.overlays = [];
    timelineState.textOverlays = [];
    timelineState.audioTracks = [];
    timelineState.playheadSec = 0;
    timelineState.selected = null;
    timelineState.dirty = false;
    return;
  }

  sourceMetaCache.set(norm, { durationSec: dur, label: mediaBasename(sourcePath) });
  if (ignoreDraft) {
    try {
      const uid = currentUser?.id || "anon";
      localStorage.removeItem(`framemint_draft_${uid}_${norm}`);
    } catch (_) {
      // Ignore storage errors
    }
  }
  if (ignoreDraft || !force || !tryRestoreLocalDraft(sourcePath)) {
    const clip = createDefaultClip(sourcePath, dur, mediaBasename(sourcePath));
    timelineState.clips = [clip];
    timelineState.overlays = [];
    timelineState.textOverlays = [];
    timelineState.audioTracks = [];
    timelineState.playheadSec = 0;
    timelineState.selected = { type: "clip", id: clip.id };
    timelineState.dirty = false;
  }
  undoStack.length = 0;
  redoStack.length = 0;
  fitTimelineZoomToViewport();
  fetchWaveformForMedia(sourcePath);
  loadTimelineAssets();
  renderManualTimeline();
  renderManualInspector();
  updateTimelineToolbarState();
  applyRbacUi();
}

function probeVideoDurationInBrowser(sourcePath) {
  const norm = normalizeMediaPath(sourcePath);
  const cached = sourceMetaCache.get(norm);
  if (cached?.durationSec > 0) return Promise.resolve(cached.durationSec);
  return new Promise((resolve) => {
    const tmp = document.createElement("video");
    tmp.preload = "metadata";
    tmp.muted = true;
    tmp.src = buildUrl(`/api/media/stream?path=${encodeURIComponent(sourcePath)}&token=${encodeURIComponent(authToken)}`);
    const done = (val) => {
      tmp.removeAttribute("src");
      tmp.load();
      resolve(val);
    };
    tmp.addEventListener("loadedmetadata", () => {
      const d = Number(tmp.duration || 0);
      if (d > 0) sourceMetaCache.set(norm, { durationSec: d, label: mediaBasename(sourcePath) });
      done(d > 0 ? d : 0);
    }, { once: true });
    tmp.addEventListener("error", () => done(0), { once: true });
    setTimeout(() => done(0), 6000);
  });
}

async function appendClipToTimeline(sourcePath, labelName = "") {
  if (!sourcePath) return;
  showToast(`Đang nạp '${labelName || mediaBasename(sourcePath)}' vào Timeline...`, "info");
  const dur = await probeVideoDurationInBrowser(sourcePath);
  if (!dur || dur <= 0) {
    showToast("Không đọc được độ dài video để thêm vào Timeline.", "err");
    return;
  }
  if (!activeVideoPath) {
    activeVideoPath = sourcePath;
    if (els.activeProjectBadge) els.activeProjectBadge.textContent = labelName || mediaBasename(sourcePath);
  }
  pushUndoSnapshot();
  const clip = createDefaultClip(sourcePath, dur, labelName || mediaBasename(sourcePath));
  timelineState.clips.push(clip);
  timelineState.selected = { type: "clip", id: clip.id };
  timelineState.dirty = true;
  if (timelineState.clips.length === 1) fitTimelineZoomToViewport();
  switchInspectorTab("manual");
  renderManualTimeline();
  renderManualInspector();
  updateTimelineToolbarState();
  applyRbacUi();
  showToast(`Đã thêm '${clip.label}' (${dur.toFixed(1)}s) vào Timeline.`, "ok");
}

function importAiPlanIntoManualTimeline(plan, sourcePath) {
  if (!plan?.segments?.length || !sourcePath) return;
  const norm = normalizeMediaPath(sourcePath);
  const srcDur = Number(
    plan.structure_summary?.source_duration_sec ||
      sourceMetaCache.get(norm)?.durationSec ||
      Math.max(...plan.segments.map((s) => Number(s.end_sec || 0)), 1)
  );
  sourceMetaCache.set(norm, { durationSec: srcDur, label: mediaBasename(sourcePath) });
  pushUndoSnapshot();
  timelineState.clips = plan.segments.map((seg) => ({
    id: makeTimelineId("clip"),
    sourcePath,
    label: `${seg.role.toUpperCase()} #${seg.segment_id}`,
    sourceDurationSec: srcDur,
    startSec: Math.max(0, Number(seg.start_sec || 0)),
    endSec: Math.min(srcDur, Math.max(Number(seg.start_sec || 0) + TIMELINE_MIN_CLIP_DUR, Number(seg.end_sec || srcDur))),
    speed: 1.0,
    volume: 1.0,
    muted: false,
    transitionIn: seg.transition_in && TRANSITION_OPTIONS.some(([k]) => k === seg.transition_in) ? seg.transition_in : "none",
    transitionDurationSec: 0.4,
    filterPreset: "none",
    brightness: 0.0,
    contrast: 1.0,
    saturation: 1.0,
    rotation: 0,
    flipH: false,
  }));
  timelineState.selected = timelineState.clips[0] ? { type: "clip", id: timelineState.clips[0].id } : null;
  timelineState.playheadSec = 0;
  timelineState.dirty = true;
  fitTimelineZoomToViewport();
  renderManualTimeline();
  renderManualInspector();
  updateTimelineToolbarState();
  applyRbacUi();
}

function applyPreviewEffects(clip) {
  const v = els.studioVideoPlayer;
  if (!v || activeViewMode !== "source") return;
  if (!clip) {
    v.style.filter = "";
    v.style.transform = "";
    return;
  }
  const filterParts = [];
  const presetCss = FILTER_CSS_MAP[clip.filterPreset] || "";
  if (presetCss) filterParts.push(presetCss);
  if (Math.abs(clip.brightness) > 0.001) {
    filterParts.push(`brightness(${(1 + Number(clip.brightness)).toFixed(3)})`);
  }
  if (Math.abs(clip.contrast - 1) > 0.001) {
    filterParts.push(`contrast(${Number(clip.contrast).toFixed(3)})`);
  }
  if (Math.abs(clip.saturation - 1) > 0.001) {
    filterParts.push(`saturate(${Number(clip.saturation).toFixed(3)})`);
  }
  if (Math.abs(Number(clip.temperature || 0)) > 0.01) {
    const temp = Number(clip.temperature);
    filterParts.push(temp > 0 ? `sepia(${(temp * 0.45).toFixed(3)})` : `hue-rotate(${(temp * 45).toFixed(1)}deg)`);
  }
  v.style.filter = filterParts.join(" ");

  const transforms = [];
  const z = Math.max(1, Number(clip.zoom || 1));
  if (z > 1.001) transforms.push(`scale(${z.toFixed(2)})`);
  if (Math.abs(Number(clip.panX || 0)) > 0.1 || Math.abs(Number(clip.panY || 0)) > 0.1) {
    transforms.push(`translate(${-Number(clip.panX || 0) * 0.5}%, ${-Number(clip.panY || 0) * 0.5}%)`);
  }
  if (clip.rotation) transforms.push(`rotate(${Number(clip.rotation)}deg)`);
  if (clip.flipH) transforms.push("scaleX(-1)");
  v.style.transform = transforms.join(" ");
  v.playbackRate = Math.max(0.25, Math.min(4.0, Number(clip.speed || 1)));
  v.muted = Boolean(clip.muted || clip.volume <= 0.001 || timelineState.trackFlags.audioMuted);
  v.volume = Math.max(0, Math.min(1, Number(clip.volume ?? 1)));
}

function pausePreviewAudioPool() {
  for (const el of previewAudioPool.values()) {
    try {
      el.pause();
    } catch (_) {
      // Ignore
    }
  }
  els.studioBgmPlayer?.pause();
}

function syncBgmToPlayhead(playing = false) {
  if (timelineState.trackFlags.audioMuted || activeViewMode !== "source") {
    pausePreviewAudioPool();
    return;
  }
  const activeIds = new Set(timelineState.audioTracks.map((tr) => tr.id));
  for (const [tid, el] of previewAudioPool.entries()) {
    if (!activeIds.has(tid)) {
      try {
        el.pause();
        el.removeAttribute("src");
      } catch (_) {
        // Ignore
      }
      previewAudioPool.delete(tid);
    }
  }
  els.studioBgmPlayer?.pause();
  if (!timelineState.audioTracks.length) return;

  const t = timelineState.playheadSec;
  const total = getTimelineDuration();
  for (const track of timelineState.audioTracks) {
    if (!track?.sourcePath) continue;
    let audioEl = previewAudioPool.get(track.id);
    if (!audioEl) {
      audioEl = new Audio();
      audioEl.preload = "auto";
      previewAudioPool.set(track.id, audioEl);
    }
    const trackStart = Number(track.startSec || 0);
    const trackEnd = Math.min(total, track.durationSec ? trackStart + Number(track.durationSec) : total);
    if (t < trackStart || t > trackEnd) {
      if (!audioEl.paused) audioEl.pause();
      continue;
    }
    const audioUrl = buildUrl(`/api/media/stream?path=${encodeURIComponent(track.sourcePath)}&token=${encodeURIComponent(authToken)}`);
    if (audioEl.getAttribute("data-aud-path") !== track.sourcePath) {
      audioEl.setAttribute("data-aud-path", track.sourcePath);
      audioEl.src = audioUrl;
      audioEl.load();
    }
    audioEl.loop = Boolean(track.loop);
    audioEl.volume = Math.max(0, Math.min(1, Number(track.volume ?? 0.25)));
    const targetOffset = Math.max(0, Number(track.trimStartSec || 0) + (t - trackStart));
    if (Math.abs((audioEl.currentTime || 0) - targetOffset) > 0.35 && audioEl.readyState >= 1) {
      try {
        audioEl.currentTime = track.loop && audioEl.duration ? targetOffset % audioEl.duration : targetOffset;
      } catch (_) {
        // Ignore
      }
    }
    if (playing && audioEl.paused) {
      audioEl.play().catch(() => {});
    } else if (!playing && !audioEl.paused) {
      audioEl.pause();
    }
  }
}

function syncVideoElementToPlayhead(seekVideo = true) {
  const total = getTimelineDuration();
  const t = Math.max(0, Math.min(timelineState.playheadSec, total));
  timelineState.playheadSec = t;

  if (els.timelinePlayhead) {
    els.timelinePlayhead.style.left = `${(t * timelineState.zoomPxPerSec).toFixed(1)}px`;
  }
  if (els.timelineTimecode) {
    els.timelineTimecode.textContent = `${formatTime(t)} / ${formatTime(total)}`;
  }

  renderStageOverlays();
  highlightActiveSubtitleRow(t);
  if (activeViewMode !== "source") return;

  const range = findClipRangeAtTime(t);
  if (!range || !els.studioVideoPlayer) return;
  const { clip } = range;
  const localSrcTime = computeClipSourceTime(range, t);
  const targetSrcNorm = normalizeMediaPath(clip.sourcePath);
  const loadedNorm = els.studioVideoPlayer.getAttribute("data-loaded-path") || "";

  if (loadedNorm !== targetSrcNorm) {
    loadVideoIntoPlayer(clip.sourcePath, "source", localSrcTime);
  } else if (seekVideo && Math.abs((els.studioVideoPlayer.currentTime || 0) - localSrcTime) > 0.04) {
    try {
      els.studioVideoPlayer.currentTime = Math.max(0, Math.min(localSrcTime, clip.sourceDurationSec || localSrcTime));
    } catch (_) {
      // Metadata might still be loading
    }
  }
  if (clip.freezeFrame && !els.studioVideoPlayer.paused) {
    els.studioVideoPlayer.pause();
  }
  applyPreviewEffects(clip);
  syncBgmToPlayhead(timelineState.isPlaying);
  updateStageCaption();
}

function stopTimelinePlayback() {
  timelineState.isPlaying = false;
  if (playbackRafId !== null) {
    cancelAnimationFrame(playbackRafId);
    playbackRafId = null;
  }
  els.studioVideoPlayer?.pause();
  pausePreviewAudioPool();
  if (els.btnTimelinePlay) els.btnTimelinePlay.textContent = "▶";
}

function playbackTick(now) {
  if (!timelineState.isPlaying) return;
  const dtSec = Math.min(0.12, Math.max(0, (now - playbackLastTs) / 1000));
  playbackLastTs = now;

  const total = getTimelineDuration();
  if (total <= 0) {
    stopTimelinePlayback();
    return;
  }

  const nextT = timelineState.playheadSec + dtSec;
  if (nextT >= total) {
    timelineState.playheadSec = total;
    syncVideoElementToPlayhead(true);
    stopTimelinePlayback();
    return;
  }

  const prevRange = findClipRangeAtTime(timelineState.playheadSec);
  timelineState.playheadSec = nextT;
  const nextRange = findClipRangeAtTime(nextT);

  const v = els.studioVideoPlayer;
  if (nextRange && v) {
    const srcTime = computeClipSourceTime(nextRange, nextT);
    const crossedClip = !prevRange || prevRange.clip.id !== nextRange.clip.id;
    const targetSrcNorm = normalizeMediaPath(nextRange.clip.sourcePath);
    const loadedNorm = v.getAttribute("data-loaded-path") || "";

    if (nextRange.clip.freezeFrame) {
      if (loadedNorm !== targetSrcNorm) {
        loadVideoIntoPlayer(nextRange.clip.sourcePath, "source", srcTime);
      } else if (!v.seeking && Math.abs((v.currentTime || 0) - srcTime) > 0.04) {
        try {
          v.currentTime = srcTime;
        } catch (_) {
          // Ignore
        }
      }
      if (!v.paused) v.pause();
      applyPreviewEffects(nextRange.clip);
    } else if (nextRange.clip.reverse) {
      if (loadedNorm !== targetSrcNorm) {
        loadVideoIntoPlayer(nextRange.clip.sourcePath, "source", srcTime);
      } else if (!v.seeking && Math.abs((v.currentTime || 0) - srcTime) > 0.04) {
        try {
          v.currentTime = srcTime;
        } catch (_) {
          // Ignore
        }
      }
      if (!v.paused) v.pause();
      applyPreviewEffects(nextRange.clip);
    } else {
      if (loadedNorm !== targetSrcNorm) {
        loadVideoIntoPlayer(nextRange.clip.sourcePath, "source", srcTime);
        v.play().catch(() => {});
      } else if (
        !v.seeking &&
        (crossedClip ||
          Math.abs((v.currentTime || 0) - srcTime) > 0.25 ||
          v.currentTime < nextRange.clip.startSec - 0.05 ||
          v.currentTime > nextRange.clip.endSec + 0.02)
      ) {
        try {
          v.currentTime = Math.max(nextRange.clip.startSec, Math.min(nextRange.clip.endSec, srcTime));
        } catch (_) {
          // Ignore
        }
      }
      applyPreviewEffects(nextRange.clip);
      if (v.paused) v.play().catch(() => {});
    }
  }

  if (els.timelinePlayhead) {
    els.timelinePlayhead.style.left = `${(nextT * timelineState.zoomPxPerSec).toFixed(1)}px`;
  }
  if (els.timelineTimecode) {
    els.timelineTimecode.textContent = `${formatTime(nextT)} / ${formatTime(total)}`;
  }
  renderStageOverlays();
  syncBgmToPlayhead(true);
  playbackRafId = requestAnimationFrame(playbackTick);
}

function toggleTimelinePlayback() {
  if (
    activeViewMode === "rendered" &&
    !(timelineState.dirty && timelineState.clips.length > 0) &&
    els.studioVideoPlayer &&
    !els.studioVideoPlayer.classList.contains("hidden")
  ) {
    if (els.studioVideoPlayer.paused) {
      els.studioVideoPlayer.play().catch(() => {});
      if (els.btnTimelinePlay) els.btnTimelinePlay.textContent = "⏸";
    } else {
      els.studioVideoPlayer.pause();
      if (els.btnTimelinePlay) els.btnTimelinePlay.textContent = "▶";
    }
    return;
  }

  if (!timelineState.clips.length) return;
  if (timelineState.isPlaying) {
    stopTimelinePlayback();
    return;
  }
  if (activeViewMode !== "source") {
    ensureTimelinePreviewMode();
  }
  const total = getTimelineDuration();
  if (timelineState.playheadSec >= total - 0.05) {
    timelineState.playheadSec = 0;
  }
  timelineState.isPlaying = true;
  if (els.btnTimelinePlay) els.btnTimelinePlay.textContent = "⏸";
  syncVideoElementToPlayhead(true);
  const startRange = findClipRangeAtTime(timelineState.playheadSec);
  if (!startRange || (!startRange.clip.freezeFrame && !startRange.clip.reverse)) {
    els.studioVideoPlayer?.play().catch(() => {});
  }
  playbackLastTs = performance.now();
  playbackRafId = requestAnimationFrame(playbackTick);
}

function stepPlayhead(deltaSec) {
  stopTimelinePlayback();
  ensureTimelinePreviewMode();
  const total = getTimelineDuration();
  timelineState.playheadSec = Math.max(0, Math.min(total, timelineState.playheadSec + deltaSec));
  syncVideoElementToPlayhead(true);
}

function updateTimelineToolbarState() {
  const hasClips = timelineState.clips.length > 0;
  const sel = timelineState.selected;
  const selClipIdx = sel?.type === "clip" ? timelineState.clips.findIndex((c) => c.id === sel.id) : -1;

  if (els.btnTimelineCut) els.btnTimelineCut.disabled = !hasClips;
  if (els.btnTimelineDelete) {
    const canDel = Boolean(sel && (sel.type !== "clip" || timelineState.clips.length > 1));
    els.btnTimelineDelete.disabled = !canDel;
  }
  if (els.btnTimelineDuplicate) {
    els.btnTimelineDuplicate.disabled = !sel || sel.type === "audio";
  }
  if (els.btnTimelineMoveLeft) els.btnTimelineMoveLeft.disabled = selClipIdx <= 0;
  if (els.btnTimelineMoveRight) {
    els.btnTimelineMoveRight.disabled = selClipIdx < 0 || selClipIdx >= timelineState.clips.length - 1;
  }
  if (els.btnTimelineFreeze) els.btnTimelineFreeze.disabled = !hasClips;
  if (els.btnTimelineDetachAudio) els.btnTimelineDetachAudio.disabled = selClipIdx < 0;
  if (els.btnTimelineAddOverlay) els.btnTimelineAddOverlay.disabled = !hasClips;
  if (els.btnTimelineAddBlur) els.btnTimelineAddBlur.disabled = !hasClips;
  if (els.btnTimelineAddText) els.btnTimelineAddText.disabled = !hasClips;
  if (els.btnTimelineAutoCaptions) els.btnTimelineAutoCaptions.disabled = !hasClips || !hasPerm("export:test");
  if (els.btnTimelineAddAudio) els.btnTimelineAddAudio.disabled = !hasClips;
  if (els.btnTimelineAddSfx) els.btnTimelineAddSfx.disabled = !hasClips;
  if (els.btnTimelineRecordVoice) els.btnTimelineRecordVoice.disabled = !hasClips || !hasPerm("export:test");
  if (els.btnExtractCover) els.btnExtractCover.disabled = !hasClips || !hasPerm("export:test");
  if (els.btnUndoAction) els.btnUndoAction.disabled = undoStack.length === 0;
  if (els.btnRedoAction) els.btnRedoAction.disabled = redoStack.length === 0;
  if (els.btnRenderManualTimeline) els.btnRenderManualTimeline.disabled = !hasClips || !hasPerm("export:test");
  if (els.btnRenderManualPreview) els.btnRenderManualPreview.disabled = !hasClips || !hasPerm("export:test");
}

function splitClipAtPlayhead() {
  if (!timelineState.clips.length) {
    createEditingPlan();
    return;
  }
  stopTimelinePlayback();
  const range = findClipRangeAtTime(timelineState.playheadSec);
  if (!range) return;
  const offsetTl = timelineState.playheadSec - range.tlStart;
  const srcSplit = range.clip.startSec + offsetTl * range.clip.speed;
  if (
    srcSplit - range.clip.startSec < TIMELINE_MIN_CLIP_DUR ||
    range.clip.endSec - srcSplit < TIMELINE_MIN_CLIP_DUR
  ) {
    showToast("Hãy đưa Playhead vào giữa clip (cách hai mép ít nhất 0.15s) rồi bấm Tách.", "info");
    return;
  }

  pushUndoSnapshot();
  const leftClip = { ...range.clip, endSec: Number(srcSplit.toFixed(3)) };
  const rightClip = {
    ...range.clip,
    id: makeTimelineId("clip"),
    startSec: Number(srcSplit.toFixed(3)),
    transitionIn: "none",
  };
  timelineState.clips.splice(range.index, 1, leftClip, rightClip);
  timelineState.selected = { type: "clip", id: rightClip.id };
  timelineState.dirty = true;
  ensureTimelinePreviewMode();
  switchInspectorTab("manual");
  renderManualTimeline();
  renderManualInspector();
  updateTimelineToolbarState();
  applyRbacUi();
  showToast(`Đã tách clip tại ${timelineState.playheadSec.toFixed(2)}s!`, "ok");
}

function deleteSelectedTimelineItem() {
  const sel = timelineState.selected;
  if (!sel) return;
  stopTimelinePlayback();

  if (sel.type === "clip") {
    if (timelineState.clips.length <= 1) {
      showToast("Cần giữ lại ít nhất 1 clip trên Timeline.", "info");
      return;
    }
    const idx = timelineState.clips.findIndex((c) => c.id === sel.id);
    if (idx === -1) return;
    pushUndoSnapshot();
    timelineState.clips.splice(idx, 1);
    const nextClip = timelineState.clips[Math.min(idx, timelineState.clips.length - 1)];
    timelineState.selected = nextClip ? { type: "clip", id: nextClip.id } : null;
    timelineState.dirty = true;
    const newTotal = getTimelineDuration();
    timelineState.playheadSec = Math.min(timelineState.playheadSec, newTotal);
    timelineState.audioTracks.forEach((tr) => {
      if (tr.durationSec != null && tr.startSec < newTotal && tr.startSec + tr.durationSec > newTotal) {
        tr.durationSec = Number(Math.max(0.2, newTotal - tr.startSec).toFixed(2));
      }
    });
    showToast("Đã xóa clip đã chọn.", "ok");
  } else if (sel.type === "overlay") {
    const idx = timelineState.overlays.findIndex((o) => o.id === sel.id);
    if (idx === -1) return;
    pushUndoSnapshot();
    timelineState.overlays.splice(idx, 1);
    timelineState.selected = null;
    timelineState.dirty = true;
    showToast("Đã xóa lớp phủ / vùng mờ.", "ok");
  } else if (sel.type === "text") {
    const idx = timelineState.textOverlays.findIndex((t) => t.id === sel.id);
    if (idx === -1) return;
    pushUndoSnapshot();
    timelineState.textOverlays.splice(idx, 1);
    timelineState.selected = null;
    timelineState.dirty = true;
    showToast("Đã xóa lớp chữ.", "ok");
  } else if (sel.type === "audio") {
    const idx = timelineState.audioTracks.findIndex((a) => a.id === sel.id);
    if (idx === -1) return;
    pushUndoSnapshot();
    timelineState.audioTracks.splice(idx, 1);
    els.studioBgmPlayer?.pause();
    timelineState.selected = null;
    timelineState.dirty = true;
    showToast("Đã xóa nhạc nền.", "ok");
  }

  ensureTimelinePreviewMode();
  syncVideoElementToPlayhead(true);
  renderManualTimeline();
  renderManualInspector();
  updateTimelineToolbarState();
  applyRbacUi();
}

function duplicateSelectedTimelineItem() {
  const sel = timelineState.selected;
  if (!sel) return;
  stopTimelinePlayback();
  if (sel.type === "clip") {
    const idx = timelineState.clips.findIndex((c) => c.id === sel.id);
    if (idx === -1) return;
    pushUndoSnapshot();
    const copy = { ...timelineState.clips[idx], id: makeTimelineId("clip") };
    timelineState.clips.splice(idx + 1, 0, copy);
    timelineState.selected = { type: "clip", id: copy.id };
    timelineState.dirty = true;
  } else if (sel.type === "overlay") {
    const item = timelineState.overlays.find((o) => o.id === sel.id);
    if (!item) return;
    pushUndoSnapshot();
    const copy = {
      ...item,
      id: makeTimelineId("ov"),
      xPct: Math.min(90, item.xPct + 4),
      yPct: Math.min(90, item.yPct + 4),
    };
    copy.trackIndex = findAvailableTrackIndex(timelineState.overlays, "overlay", copy.startSec, copy.endSec, {
      preferredTrack: Number.isInteger(item.trackIndex) ? item.trackIndex : 0,
    });
    timelineState.overlays.push(copy);
    timelineState.selected = { type: "overlay", id: copy.id };
    timelineState.dirty = true;
  } else if (sel.type === "text") {
    const item = timelineState.textOverlays.find((t) => t.id === sel.id);
    if (!item) return;
    pushUndoSnapshot();
    const dur = Math.max(0.5, item.endSec - item.startSec);
    const total = getTimelineDuration();
    const newStart = Math.min(Math.max(0, total - 0.5), item.endSec + 0.1);
    const copy = {
      ...item,
      id: makeTimelineId("txt"),
      startSec: Number(newStart.toFixed(2)),
      endSec: Number(Math.min(Math.max(total, newStart + dur), newStart + dur).toFixed(2)),
    };
    copy.trackIndex = findAvailableTrackIndex(timelineState.textOverlays, "text", copy.startSec, copy.endSec, {
      preferredTrack: Number.isInteger(item.trackIndex) ? item.trackIndex : 0,
    });
    timelineState.textOverlays.push(copy);
    timelineState.selected = { type: "text", id: copy.id };
    timelineState.dirty = true;
  }
  renderManualTimeline();
  renderManualInspector();
  ensureTimelinePreviewMode();
  updateTimelineToolbarState();
  applyRbacUi();
}

function moveSelectedClip(delta) {
  const sel = timelineState.selected;
  if (sel?.type !== "clip") return;
  const idx = timelineState.clips.findIndex((c) => c.id === sel.id);
  const target = idx + delta;
  if (idx === -1 || target < 0 || target >= timelineState.clips.length) return;
  pushUndoSnapshot();
  const [item] = timelineState.clips.splice(idx, 1);
  timelineState.clips.splice(target, 0, item);
  timelineState.dirty = true;
  ensureTimelinePreviewMode();
  renderManualTimeline();
  syncVideoElementToPlayhead(true);
  updateTimelineToolbarState();
}

function addTextOverlayAtPlayhead() {
  const total = Math.max(1, getTimelineDuration());
  pushUndoSnapshot();
  const start = Number(Math.min(Math.max(0, timelineState.playheadSec), Math.max(0, total - 0.5)).toFixed(2));
  const end = Number(Math.min(total, start + 3.0).toFixed(2));
  const endVal = Math.max(start + 0.5, end);
  const overlay = {
    id: makeTimelineId("txt"),
    text: "Tiêu đề của bạn",
    startSec: start,
    endSec: endVal,
    trackIndex: findAvailableTrackIndex(timelineState.textOverlays, "text", start, endVal),
    xPct: 50,
    yPct: 80,
    fontSize: 44,
    fontName: "",
    color: "#FFFFFF",
    bgColor: "#000000",
    bgOpacity: 0.5,
    strokeColor: "#000000",
    strokeWidth: 0,
    shadow: true,
    align: "center",
    animation: "none",
    bold: true,
  };
  timelineState.textOverlays.push(overlay);
  timelineState.selected = { type: "text", id: overlay.id };
  timelineState.dirty = true;
  switchInspectorTab("manual");
  renderManualTimeline();
  renderStageOverlays();
  renderManualInspector();
  updateTimelineToolbarState();
  applyRbacUi();
  showToast("Đã thêm lớp chữ! Bạn có thể kéo thả chữ trực tiếp trên màn hình xem trước.", "ok");
}

function addAudioTrackToTimeline() {
  const bgmList = timelineAssetsCache.bgm?.length ? timelineAssetsCache.bgm : localAiAssets.bgm || [];
  if (!bgmList.length) {
    showToast("Chưa có file nhạc mẫu trong thư mục assets/bgm/.", "warn");
    return;
  }
  pushUndoSnapshot();
  const total = Math.max(2, getTimelineDuration());
  const durVal = Number(total.toFixed(2));
  const track = {
    id: makeTimelineId("aud"),
    sourcePath: bgmList[0],
    label: bgmList[0],
    kind: "bgm",
    startSec: 0,
    trimStartSec: 0,
    durationSec: durVal,
    trackIndex: findAvailableTrackIndex(timelineState.audioTracks, "audio", 0, durVal, { totalDur: total }),
    volume: 0.25,
    fadeInSec: 0.5,
    fadeOutSec: 0.8,
    loop: true,
  };
  timelineState.audioTracks.push(track);
  timelineState.selected = { type: "audio", id: track.id };
  timelineState.dirty = true;
  ensureTimelinePreviewMode();
  switchInspectorTab("manual");
  renderManualTimeline();
  renderManualInspector();
  updateTimelineToolbarState();
  applyRbacUi();
  showToast(`Đã thêm nhạc nền '${bgmList[0]}'.`, "ok");
}

function insertFreezeFrameAtPlayhead() {
  const range = findClipRangeAtTime(timelineState.playheadSec);
  if (!range) return;
  stopTimelinePlayback();
  pushUndoSnapshot();
  const srcT = range.clip.startSec + (timelineState.playheadSec - range.tlStart) * range.clip.speed;
  const freezeClip = {
    ...createDefaultClip(range.clip.sourcePath, range.clip.sourceDurationSec, `❄ Freeze ${srcT.toFixed(1)}s`),
    startSec: Number(Math.max(0, srcT).toFixed(3)),
    endSec: Number(Math.min(range.clip.sourceDurationSec, srcT + 2.0).toFixed(3)),
    freezeFrame: true,
    muted: true,
    rotation: range.clip.rotation,
    flipH: range.clip.flipH,
    filterPreset: range.clip.filterPreset,
  };
  if (freezeClip.endSec - freezeClip.startSec < 0.2) {
    freezeClip.endSec = freezeClip.startSec + 2.0;
  }
  timelineState.clips.splice(range.index + 1, 0, freezeClip);
  timelineState.selected = { type: "clip", id: freezeClip.id };
  timelineState.dirty = true;
  ensureTimelinePreviewMode();
  switchInspectorTab("manual");
  renderManualTimeline();
  renderManualInspector();
  updateTimelineToolbarState();
  showToast("Đã chèn khung đóng băng 2s sau clip hiện tại!", "ok");
}

function detachAudioFromSelectedClip() {
  const sel = timelineState.selected;
  if (sel?.type !== "clip") return;
  const r = computeClipRanges().find((it) => it.clip.id === sel.id);
  if (!r) return;
  pushUndoSnapshot();
  r.clip.muted = true;
  const audStart = Number(r.tlStart.toFixed(2));
  const audDur = Number(r.dur.toFixed(2));
  const track = {
    id: makeTimelineId("aud"),
    sourcePath: r.clip.sourcePath,
    label: `🔊 Tách: ${r.clip.label}`,
    kind: "detached",
    startSec: audStart,
    trimStartSec: Number(r.clip.startSec.toFixed(2)),
    durationSec: audDur,
    trackIndex: findAvailableTrackIndex(timelineState.audioTracks, "audio", audStart, audStart + audDur, {
      totalDur: getTimelineDuration(),
    }),
    volume: 1.0,
    fadeInSec: 0.1,
    fadeOutSec: 0.1,
    loop: false,
  };
  timelineState.audioTracks.push(track);
  timelineState.selected = { type: "audio", id: track.id };
  timelineState.dirty = true;
  ensureTimelinePreviewMode();
  switchInspectorTab("manual");
  renderManualTimeline();
  renderManualInspector();
  syncVideoElementToPlayhead(false);
  showToast("Đã tách riêng âm thanh ra track Audio để cắt/chỉnh độc lập!", "ok");
}

function addBlurOverlayAtPlayhead() {
  const total = Math.max(1, getTimelineDuration());
  pushUndoSnapshot();
  const start = Number(Math.min(Math.max(0, timelineState.playheadSec), Math.max(0, total - 0.5)).toFixed(2));
  const end = Number(Math.min(total, start + 3.0).toFixed(2));
  const endVal = Math.max(start + 0.5, end);
  const ov = {
    id: makeTimelineId("ov"),
    kind: "blur",
    sourcePath: "",
    label: "Vùng làm mờ",
    startSec: start,
    endSec: endVal,
    trackIndex: findAvailableTrackIndex(timelineState.overlays, "overlay", start, endVal),
    xPct: 50,
    yPct: 45,
    widthPct: 30,
    heightPct: 22,
    opacity: 1.0,
    blurStrength: 18,
  };
  timelineState.overlays.push(ov);
  timelineState.selected = { type: "overlay", id: ov.id };
  timelineState.dirty = true;
  switchInspectorTab("manual");
  renderManualTimeline();
  renderStageOverlays();
  renderManualInspector();
  updateTimelineToolbarState();
  showToast("Đã thêm vùng che mờ! Kéo thả & kéo góc xanh để chỉnh vùng cần che.", "ok");
}

async function uploadAndAddOverlayImage(file) {
  if (!file) return;
  const formData = new FormData();
  formData.append("file", file);
  showToast(`Đang tải ảnh phủ '${file.name}'...`, "info");
  try {
    const res = await fetch(buildUrl("/api/studio/overlay/upload"), {
      method: "POST",
      headers: authToken ? { Authorization: `Bearer ${authToken}` } : {},
      body: formData,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
    await loadTimelineAssets();
    const total = Math.max(1, getTimelineDuration());
    pushUndoSnapshot();
    const start = Number(Math.min(Math.max(0, timelineState.playheadSec), Math.max(0, total - 0.5)).toFixed(2));
    const end = Number(Math.min(total, start + 4.0).toFixed(2));
    const endVal = Math.max(start + 0.5, end);
    const ov = {
      id: makeTimelineId("ov"),
      kind: "image",
      sourcePath: data.relative_path,
      label: data.filename,
      startSec: start,
      endSec: endVal,
      trackIndex: findAvailableTrackIndex(timelineState.overlays, "overlay", start, endVal),
      xPct: 78,
      yPct: 16,
      widthPct: 24,
      heightPct: 18,
      opacity: 1.0,
      blurStrength: 16,
    };
    timelineState.overlays.push(ov);
    timelineState.selected = { type: "overlay", id: ov.id };
    timelineState.dirty = true;
    switchInspectorTab("manual");
    renderManualTimeline();
    renderStageOverlays();
    renderManualInspector();
    showToast(`Đã chèn ảnh/logo '${data.filename}'! Kéo thả trực tiếp trên màn hình.`, "ok");
  } catch (err) {
    showToast(`Lỗi tải ảnh phủ: ${err.message}`, "err");
  } finally {
    if (els.overlayUploadInput) els.overlayUploadInput.value = "";
  }
}

async function addSfxTrackAtPlayhead() {
  if (!timelineAssetsCache.sfx?.length) await loadTimelineAssets();
  const sfxList = timelineAssetsCache.sfx || [];
  if (!sfxList.length) {
    showToast("Chưa có file hiệu ứng trong assets/sfx/.", "warn");
    return;
  }
  pushUndoSnapshot();
  const start = Number(Math.max(0, timelineState.playheadSec).toFixed(2));
  const track = {
    id: makeTimelineId("aud"),
    sourcePath: sfxList[0],
    label: `SFX: ${sfxList[0]}`,
    kind: "sfx",
    startSec: start,
    trimStartSec: 0,
    durationSec: 1.5,
    trackIndex: findAvailableTrackIndex(timelineState.audioTracks, "audio", start, start + 1.5, {
      totalDur: getTimelineDuration(),
    }),
    volume: 0.7,
    fadeInSec: 0.05,
    fadeOutSec: 0.2,
    loop: false,
  };
  timelineState.audioTracks.push(track);
  timelineState.selected = { type: "audio", id: track.id };
  timelineState.dirty = true;
  ensureTimelinePreviewMode();
  switchInspectorTab("manual");
  renderManualTimeline();
  renderManualInspector();
  showToast(`Đã chèn SFX '${sfxList[0]}' tại ${start.toFixed(1)}s.`, "ok");
}

async function runAutoCaptionsToTimeline(langOverride = null) {
  if (!timelineState.clips.length) return;
  if (timelineState.textOverlays.length > 0) {
    const ok = window.confirm("Hiện đã có phụ đề/chữ trên timeline. Bạn có muốn tạo thêm phụ đề AI mới không?");
    if (!ok) return;
  }
  stopTimelinePlayback();
  if (els.btnTimelineAutoCaptions) els.btnTimelineAutoCaptions.disabled = true;
  const subLangEl = document.getElementById("sub-lang-select");
  const lang = langOverride || subLangEl?.value || "vi";
  showToast("Đang nhận diện giọng nói Whisper AI để tạo phụ đề...", "info");
  try {
    const { data } = await apiFetch(
      "/api/studio/timeline/auto-captions",
      {
        method: "POST",
        body: JSON.stringify({
          clips: timelineState.clips.map((c) => ({
            id: c.id,
            source_path: c.sourcePath,
            start_sec: Number(c.startSec),
            end_sec: Number(c.endSec),
            speed: Number(c.speed || 1),
            reverse: Boolean(c.reverse),
          })),
          language: lang === "auto" ? null : lang,
          max_words_per_caption: 6,
        }),
      },
      { timeoutMs: 180000 }
    );
    const caps = data.captions || [];
    if (!caps.length) {
      showToast("Không phát hiện lời thoại rõ ràng trong video (bạn có thể nhấn 'T+ Chữ' để tự thêm).", "info");
      return;
    }
    pushUndoSnapshot();
    for (const cap of caps) {
      cap.trackIndex = findAvailableTrackIndex(timelineState.textOverlays, "text", cap.startSec, cap.endSec);
      timelineState.textOverlays.push(cap);
    }
    timelineState.selected = { type: "text", id: caps[0].id };
    timelineState.dirty = true;
    switchInspectorTab("manual");
    renderManualTimeline();
    renderStageOverlays();
    renderManualInspector();
    showToast(`Đã tạo ${caps.length} dòng phụ đề tự động (${data.backend})! Nhấp từng dòng để sửa chữ.`, "ok");
  } catch (err) {
    showToast(`Lỗi tạo phụ đề AI: ${err.message}`, "err");
  } finally {
    updateTimelineToolbarState();
  }
}

async function toggleVoiceoverRecording() {
  if (voiceRecorder && voiceRecorder.state === "recording") {
    voiceRecorder.stop();
    return;
  }
  if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
    showToast("Trình duyệt không hỗ trợ thu âm Micro trực tiếp.", "err");
    return;
  }
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    voiceChunks = [];
    voiceRecordStartSec = timelineState.playheadSec;
    voiceRecorder = new MediaRecorder(stream);
    voiceRecorder.ondataavailable = (ev) => {
      if (ev.data && ev.data.size > 0) voiceChunks.push(ev.data);
    };
    voiceRecorder.onstop = async () => {
      stream.getTracks().forEach((t) => t.stop());
      if (els.btnTimelineRecordVoice) {
        els.btnTimelineRecordVoice.classList.remove("recording");
        els.btnTimelineRecordVoice.textContent = "🎙 Thu âm";
      }
      const blob = new Blob(voiceChunks, { type: "audio/webm" });
      if (!blob.size) return;
      const fd = new FormData();
      fd.append("file", blob, `voiceover_${Date.now()}.webm`);
      showToast("Đang lưu bản thu âm...", "info");
      try {
        const res = await fetch(buildUrl("/api/studio/audio/upload"), {
          method: "POST",
          headers: authToken ? { Authorization: `Bearer ${authToken}` } : {},
          body: fd,
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
        pushUndoSnapshot();
        const voStart = Number(voiceRecordStartSec.toFixed(2));
        const voDur = Math.max(0.5, Number(data.duration_sec || 3));
        const track = {
          id: makeTimelineId("aud"),
          sourcePath: data.relative_path,
          label: `🎙 ${data.filename}`,
          kind: "voiceover",
          startSec: voStart,
          trimStartSec: 0,
          durationSec: voDur,
          trackIndex: findAvailableTrackIndex(timelineState.audioTracks, "audio", voStart, voStart + voDur, {
            totalDur: getTimelineDuration(),
          }),
          volume: 1.0,
          fadeInSec: 0.05,
          fadeOutSec: 0.1,
          loop: false,
        };
        timelineState.audioTracks.push(track);
        timelineState.selected = { type: "audio", id: track.id };
        timelineState.dirty = true;
        renderManualTimeline();
        renderManualInspector();
        showToast("Đã thêm bản thu âm lồng tiếng lên Timeline!", "ok");
      } catch (err) {
        showToast(`Lỗi lưu thu âm: ${err.message}`, "err");
      }
    };
    voiceRecorder.start();
    if (els.btnTimelineRecordVoice) {
      els.btnTimelineRecordVoice.classList.add("recording");
      els.btnTimelineRecordVoice.textContent = "■ Dừng thu";
    }
    showToast("Đang thu âm... Nhấn lại nút để dừng & thả vào Timeline.", "info");
  } catch (err) {
    showToast(`Không mở được Micro: ${err.message}`, "err");
  }
}

async function extractCurrentCoverImage() {
  const r = findClipRangeAtTime(timelineState.playheadSec);
  const srcPath = r ? r.clip.sourcePath : activeVideoPath;
  const srcTime = r ? r.clip.startSec + (timelineState.playheadSec - r.tlStart) * r.clip.speed : 0;
  if (!srcPath) return;
  try {
    const { data } = await apiFetch("/api/studio/timeline/cover", {
      method: "POST",
      body: JSON.stringify({ video_path: srcPath, time_sec: Number(srcTime.toFixed(2)) }),
    });
    const url = buildMediaStreamUrl(data.output_path);
    showToast(`Đã trích ảnh bìa '${data.filename}'!`, "ok");
    window.open(url, "_blank", "noopener");
  } catch (err) {
    showToast(`Lỗi chụp ảnh bìa: ${err.message}`, "err");
  }
}

async function saveProjectToServer({ silent = false } = {}) {
  if (!timelineState.clips.length) {
    if (!silent) showToast("Chưa có clip nào trên Timeline để lưu.", "warn");
    return false;
  }
  let chosenName = timelineState.projectName || "";
  if (!silent || !chosenName) {
    const defaultName = timelineState.projectName || mediaBasename(activeVideoPath || "Du an moi").replace(/\.[^.]+$/, "");
    const prompted = window.prompt("Nhập tên dự án nháp:", defaultName);
    if (!prompted || !prompted.trim()) return false;
    chosenName = prompted.trim();
  }
  setSaveStatusBadge("saving");
  try {
    const { data } = await apiFetch("/api/studio/timeline/projects", {
      method: "POST",
      body: JSON.stringify({
        project_id: timelineState.projectId,
        name: chosenName,
        state: buildProjectStatePayload(),
      }),
    });
    timelineState.projectId = data.project_id;
    timelineState.projectName = data.name;
    setSaveStatusBadge("saved");
    if (els.activeProjectBadge) els.activeProjectBadge.textContent = data.name;
    if (!silent) {
      autoSaveLocalDraft();
      showToast(`Đã lưu dự án nháp '${data.name}'!`, "ok");
    }
    return true;
  } catch (err) {
    setSaveStatusBadge("error");
    if (!silent) showToast(`Lỗi lưu dự án: ${err.message}`, "err");
    return false;
  }
}

function renderFilteredProjectsList() {
  if (!els.projectsList) return;
  const searchVal = (document.getElementById("projects-search-input")?.value || "").trim().toLowerCase();
  const sortMode = document.getElementById("projects-sort-select")?.value || "updated";
  let items = [...lastProjectsCache];
  if (searchVal) {
    items = items.filter((p) => String(p.name || "").toLowerCase().includes(searchVal));
  }
  if (sortMode === "name") {
    items.sort((a, b) => String(a.name || "").localeCompare(String(b.name || ""), "vi"));
  } else {
    items.sort((a, b) => String(b.updated_at || "").localeCompare(String(a.updated_at || "")));
  }

  els.projectsList.innerHTML = items.length
    ? items
        .map(
          (p) => `
        <div class="project-item-row">
          <div class="project-item-meta">
            <strong>${escapeHtml(p.name)}</strong>
            <span>${p.clip_count} clip · ${p.overlay_count || 0} PIP · ${p.text_count} chữ</span>
          </div>
          <div class="btn-row">
            <button type="button" class="btn btn-primary btn-xs btn-load-proj" data-pid="${escapeHtml(p.project_id)}">Mở</button>
            <button type="button" class="btn btn-ghost btn-xs btn-rename-proj" data-pid="${escapeHtml(p.project_id)}" data-name="${escapeHtml(p.name)}" title="Đổi tên">✎</button>
            <button type="button" class="btn btn-ghost btn-xs btn-dup-proj" data-pid="${escapeHtml(p.project_id)}" title="Nhân bản">⧉</button>
            <button type="button" class="btn btn-danger-outline btn-xs btn-del-proj" data-pid="${escapeHtml(p.project_id)}">✕</button>
          </div>
        </div>`
        )
        .join("")
    : '<p class="muted-sm">Không có dự án nháp phù hợp.</p>';

  els.projectsList.querySelectorAll(".btn-load-proj").forEach((btn) => {
    btn.addEventListener("click", async () => {
      await loadProjectFromServer(btn.dataset.pid);
      els.projectsPopover?.classList.add("hidden");
    });
  });
  els.projectsList.querySelectorAll(".btn-rename-proj").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const nextName = window.prompt("Đổi tên dự án:", btn.dataset.name || "");
      if (!nextName || !nextName.trim()) return;
      try {
        const { data: doc } = await apiFetch(`/api/studio/timeline/projects/${encodeURIComponent(btn.dataset.pid)}`);
        await apiFetch("/api/studio/timeline/projects", {
          method: "POST",
          body: JSON.stringify({ project_id: doc.project_id, name: nextName.trim(), state: doc.state || {} }),
        });
        if (timelineState.projectId === doc.project_id) {
          timelineState.projectName = nextName.trim();
          if (els.activeProjectBadge) els.activeProjectBadge.textContent = timelineState.projectName;
        }
        await refreshProjectsList();
      } catch (err) {
        showToast(`Lỗi đổi tên: ${err.message}`, "err");
      }
    });
  });
  els.projectsList.querySelectorAll(".btn-dup-proj").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try {
        const { data: doc } = await apiFetch(`/api/studio/timeline/projects/${encodeURIComponent(btn.dataset.pid)}`);
        await apiFetch("/api/studio/timeline/projects", {
          method: "POST",
          body: JSON.stringify({ project_id: null, name: `${doc.name} (Bản sao)`, state: doc.state || {} }),
        });
        await refreshProjectsList();
      } catch (err) {
        showToast(`Lỗi nhân bản: ${err.message}`, "err");
      }
    });
  });
  els.projectsList.querySelectorAll(".btn-del-proj").forEach((btn) => {
    btn.addEventListener("click", async () => {
      await apiFetch(`/api/studio/timeline/projects/${encodeURIComponent(btn.dataset.pid)}`, { method: "DELETE" });
      await refreshProjectsList();
    });
  });
}

async function refreshProjectsList() {
  if (!els.projectsList) return;
  try {
    const { data } = await apiFetch("/api/studio/timeline/projects");
    lastProjectsCache = data.projects || [];
    renderFilteredProjectsList();
  } catch (err) {
    els.projectsList.innerHTML = `<p class="muted-sm">${escapeHtml(err.message)}</p>`;
  }
}

async function loadProjectFromServer(projectId) {
  try {
    const { data } = await apiFetch(`/api/studio/timeline/projects/${encodeURIComponent(projectId)}`);
    const st = data.state || {};
    timelineState.projectId = data.project_id;
    timelineState.projectName = data.name;
    timelineState.clips = Array.isArray(st.clips) ? st.clips : [];
    timelineState.overlays = Array.isArray(st.overlays) ? st.overlays : [];
    timelineState.textOverlays = Array.isArray(st.textOverlays) ? st.textOverlays : [];
    timelineState.audioTracks = Array.isArray(st.audioTracks) ? st.audioTracks : [];
    timelineState.fitMode = st.fitMode || "crop";
    timelineState.splitScreen = st.splitScreen || "none";
    timelineState.resolution = st.resolution || "1080p";
    timelineState.quality = st.quality || "high";
    timelineState.codec = st.codec || "h264";
    timelineState.outputFormat = st.outputFormat || "mp4";
    timelineState.fps = Number(st.fps || 30);
    timelineState.playheadSec = 0;
    timelineState.selected = timelineState.clips[0] ? { type: "clip", id: timelineState.clips[0].id } : null;
    timelineState.dirty = true;
    if (st.targetAspectRatio) setTargetAspectRatio(st.targetAspectRatio);
    syncExportSettingControls();
    if (els.activeProjectBadge) els.activeProjectBadge.textContent = data.name;
    setSaveStatusBadge("saved");
    // Check if source video still exists in workspace; offer relink if missing
    try {
      const { data: wsFiles } = await apiFetch("/api/workspace/files");
      const allKnown = new Set(
        [...(wsFiles.input_files || []), ...(wsFiles.output_files || [])].map((f) => mediaBasename(f.path || f.name || ""))
      );
      const missingClips = timelineState.clips.filter((c) => !allKnown.has(mediaBasename(c.sourcePath || "")));
      if (missingClips.length > 0 && wsFiles.input_files?.length) {
        const replacementList = wsFiles.input_files.map((f) => f.name).join(", ");
        const chosen = window.prompt(
          `Thiếu ${missingClips.length} file video gốc (${mediaBasename(missingClips[0].sourcePath)}). Nhập tên file thay thế trong thư viện (${replacementList}) hoặc bỏ trống để giữ nguyên:`,
          wsFiles.input_files[0].name
        );
        if (chosen && chosen.trim()) {
          const match = wsFiles.input_files.find((f) => f.name === chosen.trim());
          if (match) {
            const newPath = `input/user_${currentUser?.id || 1}/${match.name}`;
            missingClips.forEach((c) => { c.sourcePath = newPath; });
            activeVideoPath = newPath;
          }
        }
      }
    } catch (_) {
      // Non-fatal relink check
    }
    if (st.activeVideoPath || timelineState.clips[0]?.sourcePath) {
      activeVideoPath = st.activeVideoPath || timelineState.clips[0].sourcePath;
      loadVideoIntoPlayer(activeVideoPath, "source", 0);
      fetchWaveformForMedia(activeVideoPath);
    }
    fitTimelineZoomToViewport();
    switchInspectorTab("manual");
    renderManualTimeline();
    renderManualInspector();
    ensureTimelinePreviewMode();
    syncVideoElementToPlayhead(true);
    updateTimelineToolbarState();
    applyRbacUi();
    showToast(`Đã mở dự án '${data.name}'!`, "ok");
  } catch (err) {
    showToast(`Lỗi mở dự án: ${err.message}`, "err");
  }
}

function resetManualTimeline() {
  if (!activeVideoPath) return;
  stopTimelinePlayback();
  const norm = normalizeMediaPath(activeVideoPath);
  const dur = sourceMetaCache.get(norm)?.durationSec || els.studioVideoPlayer?.duration || 0;
  if (dur > 0) {
    initTimelineFromVideo(activeVideoPath, dur, { force: true, ignoreDraft: true });
    loadVideoIntoPlayer(activeVideoPath, "source", 0);
    syncVideoElementToPlayhead(true);
    showToast("Đã khôi phục Timeline về video gốc.", "info");
  }
}

function renderStageOverlays() {
  const layer = els.stageOverlayLayer;
  if (!layer) return;
  if (activeViewMode !== "source") {
    layer.innerHTML = "";
    return;
  }
  const t = timelineState.playheadSec;
  const activeClipRange = findClipRangeAtTime(t);
  const frameH = els.previewCanvasFrame?.clientHeight || 400;
  const previewScale = Math.max(0.22, frameH / 1280);
  const parts = [];

  if (activeClipRange?.clip?.vignette) {
    parts.push(`<div class="stage-vignette-layer" aria-hidden="true"></div>`);
  }

  if (!timelineState.trackFlags.overlayHidden) {
    const visibleOvs = timelineState.overlays
      .filter((ov) => t >= ov.startSec && t <= ov.endSec)
      .sort((a, b) => Number(a.trackIndex || 0) - Number(b.trackIndex || 0));
    for (const ov of visibleOvs) {
      const sel = timelineState.selected?.type === "overlay" && timelineState.selected.id === ov.id ? "selected" : "";
      const opacity = Math.max(0, Math.min(1, Number(ov.opacity ?? 1)));
      if (ov.kind === "blur") {
        parts.push(
          `<div class="stage-pip-item blur-box ${sel}" data-pip-id="${escapeHtml(ov.id)}" style="left:${ov.xPct}%;top:${ov.yPct}%;width:${ov.widthPct}%;height:${ov.heightPct}%;backdrop-filter:blur(${Math.max(4, Math.round(ov.blurStrength * 0.7))}px);">` +
          `<div class="pip-resize-handle" data-pip-resize="${escapeHtml(ov.id)}"></div></div>`
        );
      } else {
        const srcUrl = buildMediaStreamUrl(ov.sourcePath);
        parts.push(
          `<div class="stage-pip-item ${sel}" data-pip-id="${escapeHtml(ov.id)}" style="left:${ov.xPct}%;top:${ov.yPct}%;width:${ov.widthPct}%;height:${ov.heightPct}%;opacity:${opacity};">` +
          `<img src="${escapeHtml(srcUrl)}" alt="${escapeHtml(ov.label || "PIP")}" />` +
          `<div class="pip-resize-handle" data-pip-resize="${escapeHtml(ov.id)}"></div></div>`
        );
      }
    }
  }

  if (!timelineState.trackFlags.textHidden) {
    const visibleTxts = timelineState.textOverlays
      .filter((ov) => t >= ov.startSec && t <= ov.endSec)
      .sort((a, b) => Number(a.trackIndex || 0) - Number(b.trackIndex || 0));
    for (const ov of visibleTxts) {
      const sel = timelineState.selected?.type === "text" && timelineState.selected.id === ov.id ? "selected" : "";
      const bgAlpha = Math.max(0, Math.min(1, Number(ov.bgOpacity ?? 0.45)));
      const bgHex = ov.bgColor || "#000000";
      const r = parseInt(bgHex.slice(1, 3) || "0", 16);
      const g = parseInt(bgHex.slice(3, 5) || "0", 16);
      const b = parseInt(bgHex.slice(5, 7) || "0", 16);
      const pxSize = Math.max(12, Math.round(Number(ov.fontSize || 44) * previewScale));
      const strokeW = Number(ov.strokeWidth || 0);
      const strokeCss = strokeW > 0 ? `-webkit-text-stroke:${Math.max(0.5, strokeW * 0.35).toFixed(1)}px ${escapeHtml(ov.strokeColor || "#000000")};paint-order:stroke fill;` : "";
      const shadowCss = ov.shadow !== false ? "text-shadow:0 2px 6px rgba(0,0,0,0.65);" : "";
      const animCls = ov.animation && ov.animation !== "none" ? `anim-${escapeHtml(ov.animation)}` : "";
      const fontCss = ov.fontName ? `font-family:'${escapeHtml(ov.fontName.replace(/\.(ttf|otf)$/i, ""))}',sans-serif;` : "";
      parts.push(
        `<div class="stage-text-item ${sel} ${animCls}" data-ov-id="${escapeHtml(ov.id)}" style="left:${ov.xPct}%;top:${ov.yPct}%;font-size:${pxSize}px;color:${escapeHtml(ov.color || "#FFFFFF")};font-weight:${ov.bold ? "700" : "500"};text-align:${escapeHtml(ov.align || "center")};background:rgba(${r},${g},${b},${bgAlpha});${strokeCss}${shadowCss}${fontCss}">${escapeHtml(ov.text)}</div>`
      );
    }
  }

  layer.innerHTML = parts.join("");

  // Bind PIP drag & corner resize
  layer.querySelectorAll(".stage-pip-item").forEach((el) => {
    el.addEventListener("pointerdown", (e) => {
      e.preventDefault();
      e.stopPropagation();
      const id = el.dataset.pipId;
      const ov = timelineState.overlays.find((item) => item.id === id);
      if (!ov) return;
      timelineState.selected = { type: "overlay", id };
      switchInspectorTab("manual");
      renderManualInspector();
      const isResize = Boolean(e.target.closest(".pip-resize-handle"));
      const rect = layer.getBoundingClientRect();
      pushUndoSnapshot();
      const startX = e.clientX;
      const startY = e.clientY;
      const origX = ov.xPct;
      const origY = ov.yPct;
      const origW = ov.widthPct;
      const origH = ov.heightPct;

      const guideV = document.querySelector(".stage-guide-v");
      const guideH = document.querySelector(".stage-guide-h");
      const onMove = (ev) => {
        const dxPct = ((ev.clientX - startX) / Math.max(1, rect.width)) * 100;
        const dyPct = ((ev.clientY - startY) / Math.max(1, rect.height)) * 100;
        if (isResize) {
          ov.widthPct = Number(Math.max(8, Math.min(95, origW + dxPct * 1.4)).toFixed(1));
          ov.heightPct = Number(Math.max(6, Math.min(90, origH + dyPct * 1.4)).toFixed(1));
          el.style.width = `${ov.widthPct}%`;
          el.style.height = `${ov.heightPct}%`;
        } else {
          let nx = Math.max(4, Math.min(96, origX + dxPct));
          let ny = Math.max(4, Math.min(96, origY + dyPct));
          const snapV = !ev.altKey && Math.abs(nx - 50) <= 1.8;
          const snapH = !ev.altKey && Math.abs(ny - 50) <= 1.8;
          if (snapV) nx = 50;
          if (snapH) ny = 50;
          guideV?.classList.toggle("active", snapV);
          guideH?.classList.toggle("active", snapH);
          ov.xPct = Number(nx.toFixed(1));
          ov.yPct = Number(ny.toFixed(1));
          el.style.left = `${ov.xPct}%`;
          el.style.top = `${ov.yPct}%`;
        }
        timelineState.dirty = true;
      };
      const onUp = () => {
        guideV?.classList.remove("active");
        guideH?.classList.remove("active");
        window.removeEventListener("pointermove", onMove);
        window.removeEventListener("pointerup", onUp);
        renderStageOverlays();
        renderManualInspector();
      };
      window.addEventListener("pointermove", onMove);
      window.addEventListener("pointerup", onUp);
    });
  });

  // Bind Text drag
  layer.querySelectorAll(".stage-text-item").forEach((el) => {
    el.addEventListener("pointerdown", (e) => {
      e.preventDefault();
      e.stopPropagation();
      const id = el.dataset.ovId;
      const ov = timelineState.textOverlays.find((item) => item.id === id);
      if (!ov) return;
      timelineState.selected = { type: "text", id };
      switchInspectorTab("manual");
      renderManualInspector();
      renderStageOverlays();

      const rect = layer.getBoundingClientRect();
      pushUndoSnapshot();
      const startX = e.clientX;
      const startY = e.clientY;
      const origX = ov.xPct;
      const origY = ov.yPct;

      const guideV = document.querySelector(".stage-guide-v");
      const guideH = document.querySelector(".stage-guide-h");
      const onMove = (ev) => {
        const dxPct = ((ev.clientX - startX) / Math.max(1, rect.width)) * 100;
        const dyPct = ((ev.clientY - startY) / Math.max(1, rect.height)) * 100;
        let nx = Math.max(4, Math.min(96, origX + dxPct));
        let ny = Math.max(4, Math.min(96, origY + dyPct));
        const snapV = !ev.altKey && Math.abs(nx - 50) <= 1.8;
        const snapH = !ev.altKey && Math.abs(ny - 50) <= 1.8;
        if (snapV) nx = 50;
        if (snapH) ny = 50;
        guideV?.classList.toggle("active", snapV);
        guideH?.classList.toggle("active", snapH);
        ov.xPct = Number(nx.toFixed(1));
        ov.yPct = Number(ny.toFixed(1));
        timelineState.dirty = true;
        el.style.left = `${ov.xPct}%`;
        el.style.top = `${ov.yPct}%`;
      };
      const onUp = () => {
        guideV?.classList.remove("active");
        guideH?.classList.remove("active");
        window.removeEventListener("pointermove", onMove);
        window.removeEventListener("pointerup", onUp);
      };
      window.addEventListener("pointermove", onMove);
      window.addEventListener("pointerup", onUp);
    });
  });
}

function renderManualTimeline() {
  const ranges = computeClipRanges();
  const total = getTimelineDuration();
  const pxPerSec = timelineState.zoomPxPerSec;
  const widthPx = Math.max(els.timelineScrollArea?.clientWidth || 680, Math.ceil((total + 1.5) * pxPerSec));

  if (els.timelineCanvas) els.timelineCanvas.style.width = `${widthPx}px`;
  if (els.timelineTimecode) {
    els.timelineTimecode.textContent = `${formatTime(timelineState.playheadSec)} / ${formatTime(total)}`;
  }
  if (els.studioPlanSummary) {
    const editedTag = timelineState.dirty ? " · Đã chỉnh sửa" : "";
    els.studioPlanSummary.textContent = `${ranges.length} clip · ${timelineState.textOverlays.length} chữ · ${timelineState.audioTracks.length} nhạc · ${total.toFixed(1)}s${editedTag}`;
  }

  // Dynamic ruler ticks
  if (els.timelineRuler) {
    const majorStep = pxPerSec >= 90 ? 1 : pxPerSec >= 45 ? 2 : pxPerSec >= 25 ? 5 : 10;
    const minorStep = majorStep >= 5 ? 1 : 0.5;
    const ticks = [];
    const maxSec = Math.ceil(widthPx / pxPerSec);
    for (let s = 0; s <= maxSec; s += minorStep) {
      const x = s * pxPerSec;
      const isMajor = Math.abs(s % majorStep) < 0.001;
      if (isMajor) {
        ticks.push(`<div class="ruler-tick" style="left:${x.toFixed(1)}px;">${formatClockShort(s)}</div>`);
      } else {
        ticks.push(`<div class="ruler-tick minor" style="left:${x.toFixed(1)}px;"></div>`);
      }
    }
    els.timelineRuler.innerHTML = ticks.join("");
  }

  if (els.timelinePlayhead) {
    els.timelinePlayhead.style.left = `${(timelineState.playheadSec * pxPerSec).toFixed(1)}px`;
  }

  // Video track clips with filmstrips, trim handles & transition badges
  if (els.timelineTrackSegments) {
    els.timelineTrackSegments.innerHTML = ranges
      .map(({ clip, index, tlStart, dur }) => {
        const left = tlStart * pxPerSec;
        const w = Math.max(22, dur * pxPerSec);
        const selCls = timelineState.selected?.type === "clip" && timelineState.selected.id === clip.id ? "selected" : "";
        const stripUrl = getFilmstripUrl(clip.sourcePath);
        const bgStyle = stripUrl ? `background-image:url('${stripUrl.replace(/'/g, "%27")}');` : "";
        const speedTag = Math.abs(clip.speed - 1) > 0.01 ? `<span class="tl-clip-badge">${clip.speed}x</span>` : "";
        const muteTag = clip.muted ? `<span class="tl-clip-badge">🔇</span>` : "";
        const revTag = clip.reverse ? `<span class="tl-clip-badge">⏪</span>` : "";
        const freezeTag = clip.freezeFrame ? `<span class="tl-clip-badge">❄</span>` : "";
        const lockedCls = timelineState.trackFlags.videoLocked ? "track-locked" : "";
        const transBtn = index > 0
          ? `<button type="button" class="tl-trans-badge ${clip.transitionIn !== "none" ? "has-trans" : ""}" data-trans-clip="${escapeHtml(clip.id)}" title="Chuyển cảnh vào clip này">◆</button>`
          : "";
        return `
        <div class="tl-clip ${selCls} ${lockedCls}" draggable="${!timelineState.trackFlags.videoLocked}" style="left:${left.toFixed(1)}px;width:${w.toFixed(1)}px;${bgStyle}" data-clip-id="${escapeHtml(clip.id)}" title="${escapeHtml(clip.label)} (${clip.startSec.toFixed(2)}s → ${clip.endSec.toFixed(2)}s)">
          ${transBtn}
          <div class="clip-handle clip-handle-left" draggable="false" data-trim="left" data-clip-id="${escapeHtml(clip.id)}" title="Kéo để cắt đầu"></div>
          <div class="tl-clip-meta">
            <span class="tl-clip-name">${escapeHtml(clip.label)}</span>
            <span class="tl-clip-badge">${dur.toFixed(1)}s</span>
            ${speedTag}${muteTag}${revTag}${freezeTag}
          </div>
          <div class="clip-handle clip-handle-right" draggable="false" data-trim="right" data-clip-id="${escapeHtml(clip.id)}" title="Kéo để cắt đuôi"></div>
        </div>`;
      })
      .join("");

    // HTML5 Drag & Drop clip reordering
    els.timelineTrackSegments.querySelectorAll(".tl-clip").forEach((el) => {
      el.addEventListener("dragstart", (e) => {
        if (timelineState.trackFlags.videoLocked || e.target?.closest?.(".clip-handle")) { e.preventDefault(); return; }
        draggingClipId = el.dataset.clipId;
        el.classList.add("dragging");
        e.dataTransfer?.setData("text/plain", draggingClipId);
      });
      el.addEventListener("dragend", () => {
        draggingClipId = null;
        els.timelineTrackSegments.querySelectorAll(".tl-clip").forEach((c) => {
          c.classList.remove("dragging", "drag-over");
        });
      });
      el.addEventListener("dragover", (e) => {
        if (!draggingClipId || draggingClipId === el.dataset.clipId) return;
        e.preventDefault();
        el.classList.add("drag-over");
      });
      el.addEventListener("dragleave", () => el.classList.remove("drag-over"));
      el.addEventListener("drop", (e) => {
        e.preventDefault();
        el.classList.remove("drag-over");
        const targetId = el.dataset.clipId;
        if (!draggingClipId || !targetId || draggingClipId === targetId) return;
        const fromIdx = timelineState.clips.findIndex((c) => c.id === draggingClipId);
        const toIdx = timelineState.clips.findIndex((c) => c.id === targetId);
        if (fromIdx === -1 || toIdx === -1) return;
        pushUndoSnapshot();
        const [moved] = timelineState.clips.splice(fromIdx, 1);
        timelineState.clips.splice(toIdx, 0, moved);
        timelineState.dirty = true;
        draggingClipId = null;
        ensureTimelinePreviewMode();
        renderManualTimeline();
        syncVideoElementToPlayhead(true);
        showToast("Đã đổi vị trí clip trên Timeline!", "ok");
      });
    });

    els.timelineTrackSegments.querySelectorAll(".tl-clip").forEach((el) => {
      el.addEventListener("pointerdown", (e) => {
        if (e.target.closest(".clip-handle") || e.target.closest(".tl-trans-badge")) return;
        const clipId = el.dataset.clipId;
        const r = ranges.find((item) => item.clip.id === clipId);
        if (!r) return;
        stopTimelinePlayback();
        timelineState.selected = { type: "clip", id: clipId };
        const laneRect = els.timelineTrackSegments.getBoundingClientRect();
        const clickSec = (e.clientX - laneRect.left) / pxPerSec;
        timelineState.playheadSec = Math.max(0, Math.min(total, clickSec));
        ensureTimelinePreviewMode();
        switchInspectorTab("manual");
        renderManualTimeline();
        renderManualInspector();
        syncVideoElementToPlayhead(true);
        updateTimelineToolbarState();
      });
    });

    els.timelineTrackSegments.querySelectorAll(".tl-trans-badge").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        const clip = timelineState.clips.find((c) => c.id === btn.dataset.transClip);
        if (!clip) return;
        pushUndoSnapshot();
        const keys = TRANSITION_OPTIONS.map(([k]) => k);
        const curIdx = keys.indexOf(clip.transitionIn);
        clip.transitionIn = keys[(curIdx + 1) % keys.length];
        timelineState.selected = { type: "clip", id: clip.id };
        timelineState.dirty = true;
        switchInspectorTab("manual");
        renderManualTimeline();
        renderManualInspector();
        showToast(`Chuyển cảnh: ${TRANSITION_OPTIONS.find(([k]) => k === clip.transitionIn)?.[1] || clip.transitionIn}`, "info");
      });
    });

    els.timelineTrackSegments.querySelectorAll(".clip-handle").forEach((handle) => {
      handle.addEventListener("pointerdown", (e) => {
        e.preventDefault();
        e.stopPropagation();
        stopTimelinePlayback();
        const clipId = handle.dataset.clipId;
        const side = handle.dataset.trim;
        const clip = timelineState.clips.find((c) => c.id === clipId);
        if (!clip) return;
        const parentClip = handle.closest(".tl-clip");
        const prevDraggable = parentClip ? parentClip.draggable : false;
        if (parentClip) parentClip.draggable = false;
        timelineState.selected = { type: "clip", id: clipId };
        ensureTimelinePreviewMode();
        pushUndoSnapshot();
        const startX = e.clientX;
        const origStart = clip.startSec;
        const origEnd = clip.endSec;

        const onMove = (ev) => {
          const deltaTl = (ev.clientX - startX) / pxPerSec;
          const deltaSrc = deltaTl * clip.speed;
          if (side === "left") {
            clip.startSec = Number(Math.max(0, Math.min(origEnd - TIMELINE_MIN_CLIP_DUR, origStart + deltaSrc)).toFixed(3));
            const r = computeClipRanges().find((it) => it.clip.id === clipId);
            if (r) timelineState.playheadSec = r.tlStart;
          } else {
            clip.endSec = Number(Math.min(clip.sourceDurationSec, Math.max(origStart + TIMELINE_MIN_CLIP_DUR, origEnd + deltaSrc)).toFixed(3));
            const r = computeClipRanges().find((it) => it.clip.id === clipId);
            if (r) timelineState.playheadSec = Math.max(r.tlStart, r.tlEnd - 0.02);
          }
          timelineState.dirty = true;
          renderManualTimeline();
          syncVideoElementToPlayhead(true);
        };
        const onUp = () => {
          if (parentClip) parentClip.draggable = prevDraggable;
          window.removeEventListener("pointermove", onMove);
          window.removeEventListener("pointerup", onUp);
          renderManualInspector();
          updateTimelineToolbarState();
        };
        window.addEventListener("pointermove", onMove);
        window.addEventListener("pointerup", onUp);
      });
    });
  }

  // Normalize multi-lane indices so overlapping items get their own sub-lanes
  const textLaneCount = normalizeLaneIndices(timelineState.textOverlays, "text", total);
  const overlayLaneCount = normalizeLaneIndices(timelineState.overlays, "overlay", total);
  const audioLaneCount = normalizeLaneIndices(timelineState.audioTracks, "audio", total);

  // Text overlay track(s) — hidden when empty
  if (els.timelineTrackScenes && els.timelineLabelsText) {
    if (textLaneCount === 0) {
      els.timelineTrackScenes.classList.add("hidden");
      els.timelineLabelsText.classList.add("hidden");
      els.timelineTrackScenes.innerHTML = "";
      els.timelineLabelsText.innerHTML = "";
    } else {
      els.timelineTrackScenes.classList.remove("hidden");
      els.timelineLabelsText.classList.remove("hidden");
      els.timelineLabelsText.innerHTML = Array.from({ length: textLaneCount }, (_, laneIdx) => {
        const label = textLaneCount === 1 ? "Chữ" : `Chữ ${laneIdx + 1}`;
        const toggleBtn = laneIdx === 0
          ? `<button type="button" class="track-mini-toggle ${timelineState.trackFlags.textHidden ? "off" : ""}" data-track-hide="text" title="Ẩn/hiện lớp chữ">👁</button>`
          : "";
        return `<div class="track-label-row text-label-row" data-label-kind="text" data-lane-index="${laneIdx}"><span>${label}</span>${toggleBtn}</div>`;
      }).join("");

      els.timelineTrackScenes.innerHTML = Array.from({ length: textLaneCount }, (_, laneIdx) => {
        const laneItems = timelineState.textOverlays.filter((ov) => Number(ov.trackIndex || 0) === laneIdx);
        const blocks = laneItems
          .map((ov) => {
            const left = ov.startSec * pxPerSec;
            const w = Math.max(26, (ov.endSec - ov.startSec) * pxPerSec);
            const selCls = timelineState.selected?.type === "text" && timelineState.selected.id === ov.id ? "selected" : "";
            return `
            <div class="tl-text-clip ${selCls}" style="left:${left.toFixed(1)}px;width:${w.toFixed(1)}px;" data-txt-id="${escapeHtml(ov.id)}" title="${escapeHtml(ov.text)} (${ov.startSec.toFixed(1)}s → ${ov.endSec.toFixed(1)}s)">
              <div class="clip-handle clip-handle-left" data-txt-trim="left" data-txt-id="${escapeHtml(ov.id)}"></div>
              <span>T · ${escapeHtml(ov.text)}</span>
              <div class="clip-handle clip-handle-right" data-txt-trim="right" data-txt-id="${escapeHtml(ov.id)}"></div>
            </div>`;
          })
          .join("");
        return `<div class="track-lane sub-lane" data-lane-kind="text" data-lane-index="${laneIdx}">${blocks}</div>`;
      }).join("");
      bindBlockDragAndResize(els.timelineTrackScenes, ".tl-text-clip", "txt", timelineState.textOverlays, "text");
    }
  }

  // Overlay / PIP / Blur track(s) — hidden when empty
  if (els.timelineTrackOverlays && els.timelineLabelsOverlay) {
    if (overlayLaneCount === 0) {
      els.timelineTrackOverlays.classList.add("hidden");
      els.timelineLabelsOverlay.classList.add("hidden");
      els.timelineTrackOverlays.innerHTML = "";
      els.timelineLabelsOverlay.innerHTML = "";
    } else {
      els.timelineTrackOverlays.classList.remove("hidden");
      els.timelineLabelsOverlay.classList.remove("hidden");
      els.timelineLabelsOverlay.innerHTML = Array.from({ length: overlayLaneCount }, (_, laneIdx) => {
        const label = overlayLaneCount === 1 ? "PIP/Mờ" : `PIP/Mờ ${laneIdx + 1}`;
        const toggleBtn = laneIdx === 0
          ? `<button type="button" class="track-mini-toggle ${timelineState.trackFlags.overlayHidden ? "off" : ""}" data-track-hide="overlay" title="Ẩn/hiện lớp phủ">👁</button>`
          : "";
        return `<div class="track-label-row overlay-label-row" data-label-kind="overlay" data-lane-index="${laneIdx}"><span>${label}</span>${toggleBtn}</div>`;
      }).join("");

      els.timelineTrackOverlays.innerHTML = Array.from({ length: overlayLaneCount }, (_, laneIdx) => {
        const laneItems = timelineState.overlays.filter((ov) => Number(ov.trackIndex || 0) === laneIdx);
        const blocks = laneItems
          .map((ov) => {
            const left = ov.startSec * pxPerSec;
            const w = Math.max(26, (ov.endSec - ov.startSec) * pxPerSec);
            const selCls = timelineState.selected?.type === "overlay" && timelineState.selected.id === ov.id ? "selected" : "";
            const kindCls = ov.kind === "blur" ? "blur-kind" : "";
            const icon = ov.kind === "blur" ? "▦" : "🖼";
            return `
            <div class="tl-overlay-clip ${kindCls} ${selCls}" style="left:${left.toFixed(1)}px;width:${w.toFixed(1)}px;" data-ov-id="${escapeHtml(ov.id)}" title="${escapeHtml(ov.label || ov.kind)}">
              <div class="clip-handle clip-handle-left" data-ov-trim="left" data-ov-id="${escapeHtml(ov.id)}"></div>
              <span>${icon} ${escapeHtml(ov.label || ov.kind)}</span>
              <div class="clip-handle clip-handle-right" data-ov-trim="right" data-ov-id="${escapeHtml(ov.id)}"></div>
            </div>`;
          })
          .join("");
        return `<div class="track-lane overlay-lane" data-lane-kind="overlay" data-lane-index="${laneIdx}">${blocks}</div>`;
      }).join("");
      bindBlockDragAndResize(els.timelineTrackOverlays, ".tl-overlay-clip", "ov", timelineState.overlays, "overlay");
    }
  }

  // Audio / BGM / SFX / Voiceover track(s) + Real Waveform Canvas — hidden when empty
  if (els.timelineTrackAudio && els.timelineLabelsAudio) {
    if (audioLaneCount === 0) {
      els.timelineTrackAudio.classList.add("hidden");
      els.timelineLabelsAudio.classList.add("hidden");
      els.timelineLabelsAudio.innerHTML = "";
      els.timelineTrackAudio.innerHTML = `<canvas id="timeline-waveform-canvas" class="waveform-canvas"></canvas>`;
      els.timelineWaveformCanvas = document.getElementById("timeline-waveform-canvas");
    } else {
      els.timelineTrackAudio.classList.remove("hidden");
      els.timelineLabelsAudio.classList.remove("hidden");
      els.timelineLabelsAudio.innerHTML = Array.from({ length: audioLaneCount }, (_, laneIdx) => {
        const label = audioLaneCount === 1 ? "Âm thanh" : `Âm thanh ${laneIdx + 1}`;
        const toggleBtn = laneIdx === 0
          ? `<button type="button" class="track-mini-toggle ${timelineState.trackFlags.audioMuted ? "off" : ""}" data-track-mute="audio" title="Tắt/bật track âm thanh">${timelineState.trackFlags.audioMuted ? "🔇" : "🔊"}</button>`
          : "";
        return `<div class="track-label-row audio-label-row" data-label-kind="audio" data-lane-index="${laneIdx}"><span>${label}</span>${toggleBtn}</div>`;
      }).join("");

      els.timelineTrackAudio.innerHTML = Array.from({ length: audioLaneCount }, (_, laneIdx) => {
        const laneItems = timelineState.audioTracks.filter((tr) => Number(tr.trackIndex || 0) === laneIdx);
        const blocksHtml = laneItems
          .map((tr) => {
            const left = tr.startSec * pxPerSec;
            const rawDur = Number(tr.durationSec || total || 5);
            const dur = total > 0 ? Math.max(0.2, Math.min(rawDur, Math.max(0, total - Number(tr.startSec || 0)))) : rawDur;
            const w = Math.max(30, dur * pxPerSec);
            const selCls = timelineState.selected?.type === "audio" && timelineState.selected.id === tr.id ? "selected" : "";
            return `
            <div class="tl-audio-clip ${selCls}" style="left:${left.toFixed(1)}px;width:${w.toFixed(1)}px;" data-aud-id="${escapeHtml(tr.id)}" title="${escapeHtml(tr.label || tr.sourcePath)}">
              <span>${escapeHtml(tr.label || tr.sourcePath)} (${Math.round((tr.volume ?? 0.25) * 100)}%)</span>
              <div class="clip-handle clip-handle-right" data-aud-trim="right" data-aud-id="${escapeHtml(tr.id)}"></div>
            </div>`;
          })
          .join("");
        const wfHtml = laneIdx === 0 ? `<canvas id="timeline-waveform-canvas" class="waveform-canvas"></canvas>` : "";
        return `<div class="track-lane audio-lane" data-lane-kind="audio" data-lane-index="${laneIdx}">${wfHtml}${blocksHtml}</div>`;
      }).join("");
      els.timelineWaveformCanvas = document.getElementById("timeline-waveform-canvas");
      drawMainWaveformCanvas();

      els.timelineTrackAudio.querySelectorAll(".tl-audio-clip").forEach((el) => {
        el.addEventListener("pointerdown", (e) => {
          e.stopPropagation();
          const audId = el.dataset.audId;
          const tr = timelineState.audioTracks.find((a) => a.id === audId);
          if (!tr) return;
          timelineState.selected = { type: "audio", id: audId };
          switchInspectorTab("manual");
          const isTrimRight = Boolean(e.target.closest("[data-aud-trim='right']"));
          pushUndoSnapshot();
          const startX = e.clientX;
          const startY = e.clientY;
          const origStart = Number(tr.startSec || 0);
          const origDur = Number(tr.durationSec || total || 5);
          const origTrackIdx = Number(tr.trackIndex || 0);
          const maxExistingLane = Math.max(0, audioLaneCount - 1);

          const onMove = (ev) => {
            const dt = (ev.clientX - startX) / pxPerSec;
            const curTotal = getTimelineDuration();
            if (isTrimRight) {
              tr.durationSec = Number(Math.max(0.2, origDur + dt).toFixed(2));
              tr.trackIndex = findAvailableTrackIndex(
                timelineState.audioTracks,
                "audio",
                tr.startSec,
                tr.startSec + tr.durationSec,
                { excludeId: tr.id, preferredTrack: origTrackIdx, totalDur: curTotal }
              );
            } else {
              tr.startSec = Number(Math.max(0, snapTime(origStart + dt, tr.id, ev.altKey)).toFixed(2));
              const dy = ev.clientY - startY;
              const deltaLane = Math.round(dy / 37);
              const desiredLane = Math.max(0, Math.min(maxExistingLane + 1, origTrackIdx + deltaLane));
              tr.trackIndex = findAvailableTrackIndex(
                timelineState.audioTracks,
                "audio",
                tr.startSec,
                tr.startSec + origDur,
                { excludeId: tr.id, preferredTrack: desiredLane, totalDur: curTotal }
              );
            }
            timelineState.dirty = true;
            renderManualTimeline();
          };
          const onUp = () => {
            window.removeEventListener("pointermove", onMove);
            window.removeEventListener("pointerup", onUp);
            renderManualTimeline();
            renderManualInspector();
          };
          window.addEventListener("pointermove", onMove);
          window.addEventListener("pointerup", onUp);
        });
      });
    }
  }
  autoSaveLocalDraft();
}

function bindBlockDragAndResize(container, selector, prefix, list, typeName) {
  const pxPerSec = timelineState.zoomPxPerSec;
  const maxExistingLane = list.reduce((m, it) => Math.max(m, Number(it.trackIndex || 0)), 0);
  container.querySelectorAll(selector).forEach((el) => {
    el.addEventListener("pointerdown", (e) => {
      e.preventDefault();
      e.stopPropagation();
      const id = el.dataset[`${prefix}Id`];
      const item = list.find((it) => it.id === id);
      if (!item) return;
      timelineState.selected = { type: typeName, id };
      switchInspectorTab("manual");
      const trimEl = e.target.closest(`[data-${prefix}-trim]`);
      const trimSide = trimEl ? trimEl.dataset[`${prefix}Trim`] : null;
      pushUndoSnapshot();
      const startX = e.clientX;
      const startY = e.clientY;
      const origStart = item.startSec;
      const origEnd = item.endSec;
      const origTrackIdx = Number(item.trackIndex || 0);

      const onMove = (ev) => {
        const dt = (ev.clientX - startX) / pxPerSec;
        const curTotal = getTimelineDuration();
        if (trimSide === "left") {
          const cand = snapTime(Math.max(0, origStart + dt), item.id, ev.altKey);
          item.startSec = Number(Math.max(0, Math.min(origEnd - 0.3, cand)).toFixed(2));
          item.trackIndex = findAvailableTrackIndex(list, typeName, item.startSec, item.endSec, {
            excludeId: item.id,
            preferredTrack: origTrackIdx,
            totalDur: curTotal,
          });
        } else if (trimSide === "right") {
          const cand = snapTime(Math.max(0.3, origEnd + dt), item.id, ev.altKey);
          item.endSec = Number(Math.max(origStart + 0.3, cand).toFixed(2));
          item.trackIndex = findAvailableTrackIndex(list, typeName, item.startSec, item.endSec, {
            excludeId: item.id,
            preferredTrack: origTrackIdx,
            totalDur: curTotal,
          });
        } else {
          const dur = origEnd - origStart;
          const ns = Math.max(0, snapTime(origStart + dt, item.id, ev.altKey));
          item.startSec = Number(ns.toFixed(2));
          item.endSec = Number((ns + dur).toFixed(2));
          const dy = ev.clientY - startY;
          const deltaLane = Math.round(dy / 33);
          const desiredLane = Math.max(0, Math.min(maxExistingLane + 1, origTrackIdx + deltaLane));
          item.trackIndex = findAvailableTrackIndex(list, typeName, item.startSec, item.endSec, {
            excludeId: item.id,
            preferredTrack: desiredLane,
            totalDur: curTotal,
          });
        }
        timelineState.dirty = true;
        renderManualTimeline();
        renderStageOverlays();
      };
      const onUp = () => {
        window.removeEventListener("pointermove", onMove);
        window.removeEventListener("pointerup", onUp);
        renderManualInspector();
        updateTimelineToolbarState();
      };
      window.addEventListener("pointermove", onMove);
      window.addEventListener("pointerup", onUp);
    });
  });
}

function renderManualInspector() {
  const body = els.manualInspectorBody;
  if (!body) return;
  const sel = timelineState.selected;

  if (!sel || !timelineState.clips.length) {
    if (els.manualInspectorTitle) els.manualInspectorTitle.textContent = "Thuộc tính Timeline";
    body.innerHTML = `<p class="muted-sm" style="margin:0;">Chọn một video từ Thư viện hoặc nhấn vào một clip / chữ / nhạc trên Timeline để chỉnh sửa chi tiết.</p>`;
    return;
  }

  if (sel.type === "clip") {
    const clip = timelineState.clips.find((c) => c.id === sel.id);
    if (!clip) return;
    if (els.manualInspectorTitle) els.manualInspectorTitle.textContent = `Clip: ${clip.label}`;
    const speedOpts = [0.5, 0.75, 1, 1.25, 1.5, 2];
    const transOptsHtml = TRANSITION_OPTIONS.map(
      ([k, lbl]) => `<option value="${k}" ${clip.transitionIn === k ? "selected" : ""}>${escapeHtml(lbl)}</option>`
    ).join("");
    const filterGridHtml = FILTER_LABELS.map(
      ([k, lbl]) => `<button type="button" class="filter-chip-btn ${clip.filterPreset === k ? "active" : ""}" data-filter-preset="${k}">${escapeHtml(lbl)}</button>`
    ).join("");
    const speedPillsHtml = speedOpts
      .map((sp) => `<button type="button" class="pill-btn ${Math.abs(clip.speed - sp) < 0.01 ? "active" : ""}" data-speed-pill="${sp}">${sp}x</button>`)
      .join("");

    body.innerHTML = `
      <div class="manual-prop-group">
        <div class="manual-prop-title">Cắt đoạn (Trim)</div>
        <div class="inline-2">
          <label class="field-sm"><span>Bắt đầu (s)</span><input id="mi-clip-start" type="number" step="0.1" min="0" max="${clip.sourceDurationSec}" value="${clip.startSec.toFixed(2)}" /></label>
          <label class="field-sm"><span>Kết thúc (s)</span><input id="mi-clip-end" type="number" step="0.1" min="0.15" max="${clip.sourceDurationSec}" value="${clip.endSec.toFixed(2)}" /></label>
        </div>
        <div class="inline-2">
          <button id="mi-btn-set-in" class="btn btn-outline btn-xs" type="button">Đặt đầu tại Playhead</button>
          <button id="mi-btn-set-out" class="btn btn-outline btn-xs" type="button">Đặt cuối tại Playhead</button>
        </div>
        <div class="btn-row">
          <button id="mi-btn-split" class="btn btn-outline btn-xs" type="button">✂ Tách</button>
          <button id="mi-btn-dup" class="btn btn-outline btn-xs" type="button">⧉ Nhân bản</button>
          <button id="mi-btn-del" class="btn btn-danger-outline btn-xs" type="button">🗑 Xóa</button>
        </div>
      </div>

      <div class="manual-prop-group">
        <div class="manual-prop-title">Tốc độ &amp; Phát</div>
        <div class="speed-pills">${speedPillsHtml}</div>
        <div class="range-row">
          <label>Tốc độ</label>
          <input id="mi-clip-speed" type="range" min="0.25" max="4" step="0.05" value="${clip.speed}" />
          <span id="mi-clip-speed-val" class="range-val">${clip.speed.toFixed(2)}x</span>
        </div>
        <div class="inline-2">
          <label class="check-row"><input id="mi-clip-reverse" type="checkbox" ${clip.reverse ? "checked" : ""} /><span>⏪ Tua ngược</span></label>
          <label class="check-row"><input id="mi-clip-freeze" type="checkbox" ${clip.freezeFrame ? "checked" : ""} /><span>❄ Đóng băng</span></label>
        </div>
      </div>

      <div class="manual-prop-group">
        <div class="manual-prop-title">Âm lượng clip</div>
        <div class="range-row">
          <label>Âm lượng</label>
          <input id="mi-clip-vol" type="range" min="0" max="2" step="0.05" value="${clip.volume}" />
          <span id="mi-clip-vol-val" class="range-val">${Math.round(clip.volume * 100)}%</span>
        </div>
        <div class="inline-2">
          <label class="check-row"><input id="mi-clip-mute" type="checkbox" ${clip.muted ? "checked" : ""} /><span>Tắt tiếng</span></label>
          <button id="mi-btn-detach" class="btn btn-outline btn-xs" type="button">🔊 Tách tiếng</button>
        </div>
      </div>

      <div class="manual-prop-group">
        <div class="manual-prop-title">Bộ lọc &amp; Màu sắc nâng cao</div>
        <div class="filter-preset-grid">${filterGridHtml}</div>
        <div class="range-row"><label>Độ sáng</label><input id="mi-clip-bright" type="range" min="-0.5" max="0.5" step="0.02" value="${clip.brightness}" /><span id="mi-clip-bright-val" class="range-val">${clip.brightness.toFixed(2)}</span></div>
        <div class="range-row"><label>Tương phản</label><input id="mi-clip-contrast" type="range" min="0.5" max="2" step="0.05" value="${clip.contrast}" /><span id="mi-clip-contrast-val" class="range-val">${clip.contrast.toFixed(2)}</span></div>
        <div class="range-row"><label>Bão hòa</label><input id="mi-clip-sat" type="range" min="0" max="2.5" step="0.05" value="${clip.saturation}" /><span id="mi-clip-sat-val" class="range-val">${clip.saturation.toFixed(2)}</span></div>
        <div class="range-row"><label>Nhiệt độ màu</label><input id="mi-clip-temp" type="range" min="-0.5" max="0.5" step="0.02" value="${clip.temperature || 0}" /><span id="mi-clip-temp-val" class="range-val">${Number(clip.temperature || 0).toFixed(2)}</span></div>
        <div class="range-row"><label>Độ nét</label><input id="mi-clip-sharp" type="range" min="0" max="2" step="0.1" value="${clip.sharpen || 0}" /><span id="mi-clip-sharp-val" class="range-val">${Number(clip.sharpen || 0).toFixed(1)}</span></div>
        <div class="range-row"><label>Film Grain</label><input id="mi-clip-grain" type="range" min="0" max="30" step="1" value="${clip.filmGrain || 0}" /><span id="mi-clip-grain-val" class="range-val">${Number(clip.filmGrain || 0)}</span></div>
        <div class="inline-2">
          <label class="check-row"><input id="mi-clip-vig" type="checkbox" ${clip.vignette ? "checked" : ""} /><span>Viền tối (Vignette)</span></label>
          <label class="check-row"><input id="mi-clip-shake" type="checkbox" ${clip.shake ? "checked" : ""} /><span>Rung camera</span></label>
        </div>
        ${(timelineAssetsCache.luts || []).length ? `<label class="field-sm"><span>LUT (.cube)</span><select id="mi-clip-lut"><option value="">Không dùng</option>${timelineAssetsCache.luts.map((l) => `<option value="${escapeHtml(l)}" ${clip.lutPath === l ? "selected" : ""}>${escapeHtml(l)}</option>`).join("")}</select></label>` : ""}
      </div>

      <div class="manual-prop-group">
        <div class="manual-prop-title">Zoom, Pan, Xoay &amp; Phông xanh</div>
        <div class="range-row"><label>Zoom</label><input id="mi-clip-zoom" type="range" min="1" max="3" step="0.05" value="${clip.zoom || 1}" /><span id="mi-clip-zoom-val" class="range-val">${Number(clip.zoom || 1).toFixed(2)}x</span></div>
        <div class="range-row"><label>Dịch X</label><input id="mi-clip-panx" type="range" min="-50" max="50" step="2" value="${clip.panX || 0}" /><span id="mi-clip-panx-val" class="range-val">${Number(clip.panX || 0)}</span></div>
        <div class="range-row"><label>Dịch Y</label><input id="mi-clip-pany" type="range" min="-50" max="50" step="2" value="${clip.panY || 0}" /><span id="mi-clip-pany-val" class="range-val">${Number(clip.panY || 0)}</span></div>
        <div class="inline-2">
          <button id="mi-btn-rotate" class="btn btn-outline btn-xs" type="button">↻ Xoay (${clip.rotation}°)</button>
          <button id="mi-btn-flip" class="btn ${clip.flipH ? "btn-primary" : "btn-outline"} btn-xs" type="button">⇄ Lật ngang</button>
        </div>
        <label class="check-row"><input id="mi-clip-ck" type="checkbox" ${clip.chromaKeyEnabled ? "checked" : ""} /><span>Xóa phông xanh (Chroma Key)</span></label>
        ${clip.chromaKeyEnabled ? `<div class="inline-2"><label class="field-sm"><span>Màu xóa</span><input id="mi-clip-ck-col" type="color" value="${escapeHtml(clip.chromaKeyColor || "#00FF00")}" /></label><label class="field-sm"><span>Màu nền</span><input id="mi-clip-ck-bg" type="color" value="${escapeHtml(clip.chromaKeyBgColor || "#111827")}" /></label></div><div class="range-row"><label>Độ nhạy</label><input id="mi-clip-ck-sim" type="range" min="0.05" max="0.6" step="0.02" value="${clip.chromaKeySimilarity ?? 0.25}" /><span id="mi-clip-ck-sim-val" class="range-val">${Number(clip.chromaKeySimilarity ?? 0.25).toFixed(2)}</span></div>` : ""}
        <label class="field-sm"><span>Chuyển cảnh vào</span><select id="mi-clip-trans">${transOptsHtml}</select></label>
        <div class="range-row"><label>Độ dài</label><input id="mi-clip-trans-dur" type="range" min="0.1" max="1.5" step="0.1" value="${clip.transitionDurationSec}" /><span id="mi-clip-trans-dur-val" class="range-val">${clip.transitionDurationSec.toFixed(1)}s</span></div>
      </div>
    `;

    const applyClipUpdate = (mutator, { reRenderInspector = false, pushUndo = true } = {}) => {
      if (pushUndo) pushUndoSnapshot();
      mutator();
      timelineState.dirty = true;
      ensureTimelinePreviewMode();
      renderManualTimeline();
      syncVideoElementToPlayhead(true);
      updateTimelineToolbarState();
      if (reRenderInspector) renderManualInspector();
    };

    document.getElementById("mi-clip-start")?.addEventListener("change", (e) => {
      const val = Number(e.target.value);
      applyClipUpdate(() => {
        clip.startSec = Number(Math.max(0, Math.min(clip.endSec - TIMELINE_MIN_CLIP_DUR, val)).toFixed(3));
      }, { reRenderInspector: true });
    });
    document.getElementById("mi-clip-end")?.addEventListener("change", (e) => {
      const val = Number(e.target.value);
      applyClipUpdate(() => {
        clip.endSec = Number(Math.min(clip.sourceDurationSec, Math.max(clip.startSec + TIMELINE_MIN_CLIP_DUR, val)).toFixed(3));
      }, { reRenderInspector: true });
    });
    document.getElementById("mi-btn-set-in")?.addEventListener("click", () => {
      const r = computeClipRanges().find((it) => it.clip.id === clip.id);
      if (!r) return;
      const srcT = clip.startSec + (timelineState.playheadSec - r.tlStart) * clip.speed;
      if (srcT >= 0 && srcT < clip.endSec - TIMELINE_MIN_CLIP_DUR) {
        applyClipUpdate(() => { clip.startSec = Number(srcT.toFixed(3)); }, { reRenderInspector: true });
      }
    });
    document.getElementById("mi-btn-set-out")?.addEventListener("click", () => {
      const r = computeClipRanges().find((it) => it.clip.id === clip.id);
      if (!r) return;
      const srcT = clip.startSec + (timelineState.playheadSec - r.tlStart) * clip.speed;
      if (srcT > clip.startSec + TIMELINE_MIN_CLIP_DUR && srcT <= clip.sourceDurationSec) {
        applyClipUpdate(() => { clip.endSec = Number(srcT.toFixed(3)); }, { reRenderInspector: true });
      }
    });
    document.getElementById("mi-btn-split")?.addEventListener("click", splitClipAtPlayhead);
    document.getElementById("mi-btn-dup")?.addEventListener("click", duplicateSelectedTimelineItem);
    document.getElementById("mi-btn-del")?.addEventListener("click", deleteSelectedTimelineItem);

    body.querySelectorAll("[data-speed-pill]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const sp = Number(btn.dataset.speedPill);
        applyClipUpdate(() => { clip.speed = sp; }, { reRenderInspector: true });
      });
    });
    document.getElementById("mi-clip-speed")?.addEventListener("input", (e) => {
      clip.speed = Number(e.target.value);
      timelineState.dirty = true;
      const lbl = document.getElementById("mi-clip-speed-val");
      if (lbl) lbl.textContent = `${clip.speed.toFixed(2)}x`;
      renderManualTimeline();
      applyPreviewEffects(clip);
    });
    document.getElementById("mi-clip-vol")?.addEventListener("input", (e) => {
      clip.volume = Number(e.target.value);
      timelineState.dirty = true;
      const lbl = document.getElementById("mi-clip-vol-val");
      if (lbl) lbl.textContent = `${Math.round(clip.volume * 100)}%`;
      applyPreviewEffects(clip);
    });
    document.getElementById("mi-clip-mute")?.addEventListener("change", (e) => {
      applyClipUpdate(() => { clip.muted = Boolean(e.target.checked); }, { reRenderInspector: false });
    });
    document.getElementById("mi-btn-detach")?.addEventListener("click", detachAudioFromSelectedClip);
    document.getElementById("mi-clip-reverse")?.addEventListener("change", (e) => {
      applyClipUpdate(() => { clip.reverse = Boolean(e.target.checked); }, { reRenderInspector: false });
    });
    document.getElementById("mi-clip-freeze")?.addEventListener("change", (e) => {
      applyClipUpdate(() => { clip.freezeFrame = Boolean(e.target.checked); }, { reRenderInspector: false });
    });
    document.getElementById("mi-clip-vig")?.addEventListener("change", (e) => {
      applyClipUpdate(() => { clip.vignette = Boolean(e.target.checked); }, { reRenderInspector: false });
      renderStageOverlays();
    });
    document.getElementById("mi-clip-shake")?.addEventListener("change", (e) => {
      applyClipUpdate(() => { clip.shake = Boolean(e.target.checked); }, { reRenderInspector: false });
    });
    document.getElementById("mi-clip-lut")?.addEventListener("change", (e) => {
      applyClipUpdate(() => { clip.lutPath = e.target.value; }, { reRenderInspector: false });
    });
    document.getElementById("mi-clip-ck")?.addEventListener("change", (e) => {
      applyClipUpdate(() => { clip.chromaKeyEnabled = Boolean(e.target.checked); }, { reRenderInspector: true });
    });
    document.getElementById("mi-clip-ck-col")?.addEventListener("input", (e) => { clip.chromaKeyColor = e.target.value; timelineState.dirty = true; });
    document.getElementById("mi-clip-ck-bg")?.addEventListener("input", (e) => { clip.chromaKeyBgColor = e.target.value; timelineState.dirty = true; });
    document.getElementById("mi-clip-ck-sim")?.addEventListener("input", (e) => {
      clip.chromaKeySimilarity = Number(e.target.value);
      const lbl = document.getElementById("mi-clip-ck-sim-val");
      if (lbl) lbl.textContent = clip.chromaKeySimilarity.toFixed(2);
    });
    body.querySelectorAll("[data-filter-preset]").forEach((btn) => {
      btn.addEventListener("click", () => {
        applyClipUpdate(() => { clip.filterPreset = btn.dataset.filterPreset; }, { reRenderInspector: true });
      });
    });
    const bindColorSlider = (id, key, valId, suffix = "") => {
      document.getElementById(id)?.addEventListener("input", (e) => {
        clip[key] = Number(e.target.value);
        timelineState.dirty = true;
        const lbl = document.getElementById(valId);
        if (lbl) lbl.textContent = (key === "filmGrain" || key === "panX" || key === "panY" ? String(clip[key]) : clip[key].toFixed(2)) + suffix;
        applyPreviewEffects(clip);
        autoSaveLocalDraft();
      });
    };
    bindColorSlider("mi-clip-bright", "brightness", "mi-clip-bright-val");
    bindColorSlider("mi-clip-contrast", "contrast", "mi-clip-contrast-val");
    bindColorSlider("mi-clip-sat", "saturation", "mi-clip-sat-val");
    bindColorSlider("mi-clip-temp", "temperature", "mi-clip-temp-val");
    bindColorSlider("mi-clip-sharp", "sharpen", "mi-clip-sharp-val");
    bindColorSlider("mi-clip-grain", "filmGrain", "mi-clip-grain-val");
    bindColorSlider("mi-clip-zoom", "zoom", "mi-clip-zoom-val", "x");
    bindColorSlider("mi-clip-panx", "panX", "mi-clip-panx-val");
    bindColorSlider("mi-clip-pany", "panY", "mi-clip-pany-val");
    document.getElementById("mi-btn-rotate")?.addEventListener("click", () => {
      applyClipUpdate(() => { clip.rotation = (clip.rotation + 90) % 360; }, { reRenderInspector: true });
    });
    document.getElementById("mi-btn-flip")?.addEventListener("click", () => {
      applyClipUpdate(() => { clip.flipH = !clip.flipH; }, { reRenderInspector: true });
    });
    document.getElementById("mi-clip-trans")?.addEventListener("change", (e) => {
      applyClipUpdate(() => { clip.transitionIn = e.target.value; }, { reRenderInspector: false });
    });
    document.getElementById("mi-clip-trans-dur")?.addEventListener("input", (e) => {
      clip.transitionDurationSec = Number(e.target.value);
      timelineState.dirty = true;
      const lbl = document.getElementById("mi-clip-trans-dur-val");
      if (lbl) lbl.textContent = `${clip.transitionDurationSec.toFixed(1)}s`;
    });
    return;
  }

  if (sel.type === "overlay") {
    const ov = timelineState.overlays.find((o) => o.id === sel.id);
    if (!ov) return;
    if (els.manualInspectorTitle) {
      els.manualInspectorTitle.textContent = ov.kind === "blur" ? "Vùng làm mờ / Che mặt" : "Lớp phủ Ảnh / PIP";
    }
    const ovLaneCount = Math.max(1, getLaneCount("overlay"));
    const ovCurLane = Number(ov.trackIndex || 0);
    const ovLaneOpts = Array.from({ length: ovLaneCount }, (_, idx) =>
      `<option value="${idx}" ${idx === ovCurLane ? "selected" : ""}>Dòng ${idx + 1}</option>`
    ).join("");
    body.innerHTML = `
      <div class="manual-prop-group">
        <div class="inline-2">
          <label class="field-sm"><span>Từ (s)</span><input id="mi-ov-start" type="number" step="0.1" min="0" value="${ov.startSec.toFixed(2)}" /></label>
          <label class="field-sm"><span>Đến (s)</span><input id="mi-ov-end" type="number" step="0.1" min="0.2" value="${ov.endSec.toFixed(2)}" /></label>
        </div>
        <div class="inline-2">
          <label class="field-sm"><span>Dòng (Layer)</span><select id="mi-item-lane">${ovLaneOpts}</select></label>
          <button id="mi-btn-split-lane" class="btn btn-outline btn-xs" type="button" style="align-self:end;">+ Tách dòng mới</button>
        </div>
        <div class="range-row"><label>Rộng (%)</label><input id="mi-ov-w" type="range" min="8" max="95" step="1" value="${ov.widthPct}" /><span id="mi-ov-w-val" class="range-val">${ov.widthPct}%</span></div>
        <div class="range-row"><label>Cao (%)</label><input id="mi-ov-h" type="range" min="6" max="90" step="1" value="${ov.heightPct}" /><span id="mi-ov-h-val" class="range-val">${ov.heightPct}%</span></div>
        ${ov.kind === "blur"
          ? `<div class="range-row"><label>Độ mờ</label><input id="mi-ov-blur" type="range" min="4" max="40" step="1" value="${ov.blurStrength}" /><span id="mi-ov-blur-val" class="range-val">${ov.blurStrength}</span></div>`
          : `<div class="range-row"><label>Độ trong suốt</label><input id="mi-ov-op" type="range" min="0.1" max="1" step="0.05" value="${ov.opacity}" /><span id="mi-ov-op-val" class="range-val">${Math.round(ov.opacity * 100)}%</span></div>`
        }
        <p class="muted-sm" style="margin:2px 0 0;">Mẹo: Kéo thả trực tiếp &amp; kéo chấm xanh góc dưới phải để đổi kích thước.</p>
      </div>
      <div class="btn-row">
        <button id="mi-ov-dup" class="btn btn-outline btn-xs" type="button">⧉ Nhân bản</button>
        <button id="mi-ov-del" class="btn btn-danger-outline btn-xs" type="button">🗑 Xóa</button>
      </div>
    `;
    document.getElementById("mi-ov-start")?.addEventListener("change", (e) => {
      pushUndoSnapshot();
      ov.startSec = Number(Math.max(0, Math.min(ov.endSec - 0.2, Number(e.target.value))).toFixed(2));
      timelineState.dirty = true;
      renderManualTimeline(); renderStageOverlays();
    });
    document.getElementById("mi-ov-end")?.addEventListener("change", (e) => {
      pushUndoSnapshot();
      ov.endSec = Number(Math.max(ov.startSec + 0.2, Number(e.target.value)).toFixed(2));
      timelineState.dirty = true;
      renderManualTimeline(); renderStageOverlays();
    });
    document.getElementById("mi-ov-w")?.addEventListener("input", (e) => {
      ov.widthPct = Number(e.target.value);
      const lbl = document.getElementById("mi-ov-w-val"); if (lbl) lbl.textContent = `${ov.widthPct}%`;
      timelineState.dirty = true; renderStageOverlays();
    });
    document.getElementById("mi-ov-h")?.addEventListener("input", (e) => {
      ov.heightPct = Number(e.target.value);
      const lbl = document.getElementById("mi-ov-h-val"); if (lbl) lbl.textContent = `${ov.heightPct}%`;
      timelineState.dirty = true; renderStageOverlays();
    });
    document.getElementById("mi-ov-blur")?.addEventListener("input", (e) => {
      ov.blurStrength = Number(e.target.value);
      const lbl = document.getElementById("mi-ov-blur-val"); if (lbl) lbl.textContent = String(ov.blurStrength);
      timelineState.dirty = true; renderStageOverlays();
    });
    document.getElementById("mi-ov-op")?.addEventListener("input", (e) => {
      ov.opacity = Number(e.target.value);
      const lbl = document.getElementById("mi-ov-op-val"); if (lbl) lbl.textContent = `${Math.round(ov.opacity * 100)}%`;
      timelineState.dirty = true; renderStageOverlays();
    });
    document.getElementById("mi-ov-dup")?.addEventListener("click", duplicateSelectedTimelineItem);
    document.getElementById("mi-ov-del")?.addEventListener("click", deleteSelectedTimelineItem);
    document.getElementById("mi-item-lane")?.addEventListener("change", (e) => moveItemToLane("overlay", ov.id, Number(e.target.value)));
    document.getElementById("mi-btn-split-lane")?.addEventListener("click", () => moveItemToSeparateLane("overlay", ov.id));
    return;
  }

  if (sel.type === "text") {
    const ov = timelineState.textOverlays.find((t) => t.id === sel.id);
    if (!ov) return;
    if (els.manualInspectorTitle) els.manualInspectorTitle.textContent = "Chỉnh sửa chữ / Phụ đề";
    const fontOptions = ["", ...(timelineAssetsCache.fonts || [])]
      .map((f) => `<option value="${escapeHtml(f)}" ${ov.fontName === f ? "selected" : ""}>${escapeHtml(f || "Mặc định (Unicode)")}</option>`)
      .join("");
    const txtLaneCount = Math.max(1, getLaneCount("text"));
    const txtCurLane = Number(ov.trackIndex || 0);
    const txtLaneOpts = Array.from({ length: txtLaneCount }, (_, idx) =>
      `<option value="${idx}" ${idx === txtCurLane ? "selected" : ""}>Dòng ${idx + 1}</option>`
    ).join("");
    body.innerHTML = `
      <div class="manual-prop-group">
        <label class="field-sm"><span>Nội dung chữ</span><textarea id="mi-txt-content" rows="2">${escapeHtml(ov.text)}</textarea></label>
        <div class="inline-2">
          <label class="field-sm"><span>Từ (s)</span><input id="mi-txt-start" type="number" step="0.1" min="0" value="${ov.startSec.toFixed(2)}" /></label>
          <label class="field-sm"><span>Đến (s)</span><input id="mi-txt-end" type="number" step="0.1" min="0.2" value="${ov.endSec.toFixed(2)}" /></label>
        </div>
        <div class="inline-2">
          <label class="field-sm"><span>Dòng (Layer)</span><select id="mi-item-lane">${txtLaneOpts}</select></label>
          <button id="mi-btn-split-lane" class="btn btn-outline btn-xs" type="button" style="align-self:end;">+ Tách dòng mới</button>
        </div>
      </div>
      <div class="manual-prop-group">
        <label class="field-sm"><span>Font chữ</span><select id="mi-txt-font">${fontOptions}</select></label>
        <div class="range-row"><label>Cỡ chữ</label><input id="mi-txt-size" type="range" min="16" max="110" step="2" value="${ov.fontSize}" /><span id="mi-txt-size-val" class="range-val">${ov.fontSize}</span></div>
        <div class="inline-3">
          <label class="field-sm"><span>Màu chữ</span><input id="mi-txt-color" type="color" value="${escapeHtml(ov.color || "#FFFFFF")}" /></label>
          <label class="field-sm"><span>Màu nền</span><input id="mi-txt-bg" type="color" value="${escapeHtml(ov.bgColor || "#000000")}" /></label>
          <label class="field-sm"><span>Viền chữ</span><input id="mi-txt-stroke-col" type="color" value="${escapeHtml(ov.strokeColor || "#000000")}" /></label>
        </div>
        <div class="range-row"><label>Độ dày viền</label><input id="mi-txt-stroke-w" type="range" min="0" max="10" step="1" value="${ov.strokeWidth || 0}" /><span id="mi-txt-stroke-w-val" class="range-val">${ov.strokeWidth || 0}px</span></div>
        <div class="range-row"><label>Độ mờ nền</label><input id="mi-txt-bg-op" type="range" min="0" max="1" step="0.05" value="${ov.bgOpacity}" /><span id="mi-txt-bg-op-val" class="range-val">${Math.round(ov.bgOpacity * 100)}%</span></div>
        <div class="inline-2">
          <label class="check-row"><input id="mi-txt-bold" type="checkbox" ${ov.bold ? "checked" : ""} /><span>In đậm</span></label>
          <label class="check-row"><input id="mi-txt-shadow" type="checkbox" ${ov.shadow !== false ? "checked" : ""} /><span>Đổ bóng</span></label>
        </div>
        <div class="inline-2">
          <label class="field-sm"><span>Canh lề</span><select id="mi-txt-align"><option value="center" ${ov.align === "center" ? "selected" : ""}>Giữa</option><option value="left" ${ov.align === "left" ? "selected" : ""}>Trái</option><option value="right" ${ov.align === "right" ? "selected" : ""}>Phải</option></select></label>
          <label class="field-sm"><span>Animation</span><select id="mi-txt-anim"><option value="none" ${ov.animation === "none" ? "selected" : ""}>Không</option><option value="fade" ${ov.animation === "fade" ? "selected" : ""}>Mờ dần</option><option value="pop" ${ov.animation === "pop" ? "selected" : ""}>Bật nảy (Pop)</option><option value="slide_up" ${ov.animation === "slide_up" ? "selected" : ""}>Trượt lên</option><option value="slide_left" ${ov.animation === "slide_left" ? "selected" : ""}>Trượt trái</option></select></label>
        </div>
        <div class="pos-pills">
          <button type="button" class="pill-btn" data-txt-pos="18">Trên</button>
          <button type="button" class="pill-btn" data-txt-pos="50">Giữa</button>
          <button type="button" class="pill-btn" data-txt-pos="82">Dưới</button>
        </div>
      </div>
      <div class="btn-row">
        <button id="mi-txt-dup" class="btn btn-outline btn-xs" type="button">⧉ Nhân bản</button>
        <button id="mi-txt-del" class="btn btn-danger-outline btn-xs" type="button">🗑 Xóa chữ</button>
      </div>
    `;

    document.getElementById("mi-txt-content")?.addEventListener("input", (e) => {
      ov.text = e.target.value; timelineState.dirty = true; renderStageOverlays(); renderManualTimeline();
    });
    document.getElementById("mi-txt-font")?.addEventListener("change", (e) => {
      ov.fontName = e.target.value; timelineState.dirty = true; renderStageOverlays();
    });
    document.getElementById("mi-txt-start")?.addEventListener("change", (e) => {
      pushUndoSnapshot(); ov.startSec = Number(Math.max(0, Math.min(ov.endSec - 0.2, Number(e.target.value))).toFixed(2));
      timelineState.dirty = true; renderManualTimeline(); renderStageOverlays();
    });
    document.getElementById("mi-txt-end")?.addEventListener("change", (e) => {
      pushUndoSnapshot(); ov.endSec = Number(Math.max(ov.startSec + 0.2, Number(e.target.value)).toFixed(2));
      timelineState.dirty = true; renderManualTimeline(); renderStageOverlays();
    });
    document.getElementById("mi-txt-size")?.addEventListener("input", (e) => {
      ov.fontSize = Number(e.target.value); timelineState.dirty = true;
      const lbl = document.getElementById("mi-txt-size-val"); if (lbl) lbl.textContent = String(ov.fontSize); renderStageOverlays();
    });
    document.getElementById("mi-txt-color")?.addEventListener("input", (e) => { ov.color = e.target.value; timelineState.dirty = true; renderStageOverlays(); });
    document.getElementById("mi-txt-bg")?.addEventListener("input", (e) => { ov.bgColor = e.target.value; timelineState.dirty = true; renderStageOverlays(); });
    document.getElementById("mi-txt-stroke-col")?.addEventListener("input", (e) => { ov.strokeColor = e.target.value; timelineState.dirty = true; renderStageOverlays(); });
    document.getElementById("mi-txt-stroke-w")?.addEventListener("input", (e) => {
      ov.strokeWidth = Number(e.target.value); timelineState.dirty = true;
      const lbl = document.getElementById("mi-txt-stroke-w-val"); if (lbl) lbl.textContent = `${ov.strokeWidth}px`; renderStageOverlays();
    });
    document.getElementById("mi-txt-bg-op")?.addEventListener("input", (e) => {
      ov.bgOpacity = Number(e.target.value); timelineState.dirty = true;
      const lbl = document.getElementById("mi-txt-bg-op-val"); if (lbl) lbl.textContent = `${Math.round(ov.bgOpacity * 100)}%`; renderStageOverlays();
    });
    document.getElementById("mi-txt-bold")?.addEventListener("change", (e) => { ov.bold = Boolean(e.target.checked); timelineState.dirty = true; renderStageOverlays(); });
    document.getElementById("mi-txt-shadow")?.addEventListener("change", (e) => { ov.shadow = Boolean(e.target.checked); timelineState.dirty = true; renderStageOverlays(); });
    document.getElementById("mi-txt-align")?.addEventListener("change", (e) => { ov.align = e.target.value; timelineState.dirty = true; renderStageOverlays(); });
    document.getElementById("mi-txt-anim")?.addEventListener("change", (e) => { ov.animation = e.target.value; timelineState.dirty = true; renderStageOverlays(); });
    body.querySelectorAll("[data-txt-pos]").forEach((btn) => {
      btn.addEventListener("click", () => { pushUndoSnapshot(); ov.xPct = 50; ov.yPct = Number(btn.dataset.txtPos); timelineState.dirty = true; renderStageOverlays(); });
    });
    document.getElementById("mi-txt-dup")?.addEventListener("click", duplicateSelectedTimelineItem);
    document.getElementById("mi-txt-del")?.addEventListener("click", deleteSelectedTimelineItem);
    document.getElementById("mi-item-lane")?.addEventListener("change", (e) => moveItemToLane("text", ov.id, Number(e.target.value)));
    document.getElementById("mi-btn-split-lane")?.addEventListener("click", () => moveItemToSeparateLane("text", ov.id));
    return;
  }

  if (sel.type === "audio") {
    const tr = timelineState.audioTracks.find((a) => a.id === sel.id);
    if (!tr) return;
    if (els.manualInspectorTitle) els.manualInspectorTitle.textContent = "Âm thanh (BGM / SFX / Voice)";
    const allAudio = [
      ...(timelineAssetsCache.bgm || localAiAssets.bgm || []),
      ...(timelineAssetsCache.sfx || []),
      ...(timelineAssetsCache.voiceovers || []),
    ];
    if (tr.sourcePath && !allAudio.includes(tr.sourcePath)) allAudio.unshift(tr.sourcePath);
    const audOptions = allAudio
      .map((f) => `<option value="${escapeHtml(f)}" ${tr.sourcePath === f ? "selected" : ""}>${escapeHtml(mediaBasename(f))}</option>`)
      .join("");
    const audLaneCount = Math.max(1, getLaneCount("audio"));
    const audCurLane = Number(tr.trackIndex || 0);
    const audLaneOpts = Array.from({ length: audLaneCount }, (_, idx) =>
      `<option value="${idx}" ${idx === audCurLane ? "selected" : ""}>Dòng ${idx + 1}</option>`
    ).join("");
    body.innerHTML = `
      <div class="manual-prop-group">
        <label class="field-sm"><span>File âm thanh</span><select id="mi-aud-src">${audOptions}</select></label>
        <div class="inline-3">
          <label class="field-sm"><span>Vào (s)</span><input id="mi-aud-start" type="number" step="0.1" min="0" value="${Number(tr.startSec || 0).toFixed(2)}" /></label>
          <label class="field-sm"><span>Cắt đầu</span><input id="mi-aud-trim" type="number" step="0.1" min="0" value="${Number(tr.trimStartSec || 0).toFixed(2)}" /></label>
          <label class="field-sm"><span>Dài (s)</span><input id="mi-aud-dur" type="number" step="0.1" min="0.2" value="${tr.durationSec ? Number(tr.durationSec).toFixed(2) : ""}" placeholder="Hết" /></label>
        </div>
        <div class="inline-2">
          <label class="field-sm"><span>Dòng (Layer)</span><select id="mi-item-lane">${audLaneOpts}</select></label>
          <button id="mi-btn-split-lane" class="btn btn-outline btn-xs" type="button" style="align-self:end;">+ Tách dòng mới</button>
        </div>
        <div class="range-row"><label>Âm lượng</label><input id="mi-aud-vol" type="range" min="0" max="1.5" step="0.05" value="${tr.volume}" /><span id="mi-aud-vol-val" class="range-val">${Math.round(tr.volume * 100)}%</span></div>
        <div class="inline-2">
          <label class="field-sm"><span>Fade vào (s)</span><input id="mi-aud-fi" type="number" step="0.1" min="0" max="5" value="${tr.fadeInSec}" /></label>
          <label class="field-sm"><span>Fade ra (s)</span><input id="mi-aud-fo" type="number" step="0.1" min="0" max="5" value="${tr.fadeOutSec}" /></label>
        </div>
        <label class="check-row"><input id="mi-aud-loop" type="checkbox" ${tr.loop ? "checked" : ""} /><span>Lặp lại cho hết video</span></label>
        <label class="check-row"><input id="mi-aud-ducking" type="checkbox" ${tr.ducking ? "checked" : ""} /><span>Tự hạ nhạc nền khi có giọng nói (Ducking)</span></label>
        <button id="mi-aud-preview-btn" class="btn btn-outline btn-xs btn-full" type="button">▶ Nghe thử file âm thanh này</button>
      </div>
      <button id="mi-aud-del" class="btn btn-danger-outline btn-xs btn-full" type="button">🗑 Xóa track âm thanh</button>
    `;
    document.getElementById("mi-aud-src")?.addEventListener("change", (e) => {
      pushUndoSnapshot(); tr.sourcePath = e.target.value; tr.label = mediaBasename(e.target.value);
      timelineState.dirty = true; renderManualTimeline(); syncBgmToPlayhead(timelineState.isPlaying);
    });
    document.getElementById("mi-aud-start")?.addEventListener("change", (e) => { tr.startSec = Math.max(0, Number(e.target.value)); timelineState.dirty = true; renderManualTimeline(); });
    document.getElementById("mi-aud-trim")?.addEventListener("change", (e) => { tr.trimStartSec = Math.max(0, Number(e.target.value)); timelineState.dirty = true; });
    document.getElementById("mi-aud-dur")?.addEventListener("change", (e) => { const v = e.target.value.trim(); tr.durationSec = v ? Math.max(0.2, Number(v)) : null; timelineState.dirty = true; renderManualTimeline(); });
    document.getElementById("mi-aud-vol")?.addEventListener("input", (e) => {
      tr.volume = Number(e.target.value); timelineState.dirty = true;
      const lbl = document.getElementById("mi-aud-vol-val"); if (lbl) lbl.textContent = `${Math.round(tr.volume * 100)}%`;
      renderManualTimeline(); syncBgmToPlayhead(timelineState.isPlaying);
    });
    document.getElementById("mi-aud-fi")?.addEventListener("change", (e) => { tr.fadeInSec = Number(e.target.value); timelineState.dirty = true; });
    document.getElementById("mi-aud-fo")?.addEventListener("change", (e) => { tr.fadeOutSec = Number(e.target.value); timelineState.dirty = true; });
    document.getElementById("mi-aud-loop")?.addEventListener("change", (e) => { tr.loop = Boolean(e.target.checked); timelineState.dirty = true; });
    document.getElementById("mi-aud-ducking")?.addEventListener("change", (e) => { tr.ducking = Boolean(e.target.checked); timelineState.dirty = true; });
    document.getElementById("mi-aud-preview-btn")?.addEventListener("click", (e) => {
      const btn = e.currentTarget;
      const url = buildMediaStreamUrl(tr.sourcePath);
      if (!auditionAudioEl) auditionAudioEl = new Audio();
      if (!auditionAudioEl.paused && auditionAudioEl.getAttribute("data-src") === tr.sourcePath) {
        auditionAudioEl.pause();
        btn.textContent = "▶ Nghe thử file âm thanh này";
        return;
      }
      auditionAudioEl.src = url;
      auditionAudioEl.setAttribute("data-src", tr.sourcePath);
      auditionAudioEl.volume = Math.max(0, Math.min(1, Number(tr.volume ?? 0.5)));
      auditionAudioEl.currentTime = Math.max(0, Number(tr.trimStartSec || 0));
      auditionAudioEl.onended = () => { btn.textContent = "▶ Nghe thử file âm thanh này"; };
      auditionAudioEl.play().then(() => {
        btn.textContent = "⏸ Dừng nghe thử";
      }).catch(() => {});
    });
    document.getElementById("mi-aud-del")?.addEventListener("click", deleteSelectedTimelineItem);
    document.getElementById("mi-item-lane")?.addEventListener("change", (e) => moveItemToLane("audio", tr.id, Number(e.target.value)));
    document.getElementById("mi-btn-split-lane")?.addEventListener("click", () => moveItemToSeparateLane("audio", tr.id));
  }
}

async function renderManualTimelineVideo({ preview = false, suppressToast = false } = {}) {
  if (!timelineState.clips.length) {
    showToast("Hãy chọn một video để dựng trước.", "warn");
    return null;
  }
  stopTimelinePlayback();
  const payload = {
    clips: timelineState.clips.map((c) => ({
      id: c.id,
      source_path: c.sourcePath,
      start_sec: Number(c.startSec),
      end_sec: Number(c.endSec),
      speed: Number(c.speed || 1),
      volume: Number(c.volume ?? 1),
      muted: Boolean(c.muted || timelineState.trackFlags.audioMuted),
      reverse: Boolean(c.reverse),
      freeze_frame: Boolean(c.freezeFrame),
      transition_in: c.transitionIn || "none",
      transition_duration_sec: Number(c.transitionDurationSec || 0.4),
      filter_preset: c.filterPreset || "none",
      brightness: Number(c.brightness || 0),
      contrast: Number(c.contrast ?? 1),
      saturation: Number(c.saturation ?? 1),
      temperature: Number(c.temperature || 0),
      sharpen: Number(c.sharpen || 0),
      vignette: Boolean(c.vignette),
      film_grain: Number(c.filmGrain || 0),
      shake: Boolean(c.shake),
      lut_path: c.lutPath || "",
      zoom: Number(c.zoom || 1),
      pan_x: Number(c.panX || 0),
      pan_y: Number(c.panY || 0),
      rotation: Number(c.rotation || 0),
      flip_h: Boolean(c.flipH),
      chroma_key_enabled: Boolean(c.chromaKeyEnabled),
      chroma_key_color: c.chromaKeyColor || "#00FF00",
      chroma_key_similarity: Number(c.chromaKeySimilarity ?? 0.25),
      chroma_key_bg_color: c.chromaKeyBgColor || "#111827",
    })),
    overlays: timelineState.trackFlags.overlayHidden
      ? []
      : [...timelineState.overlays]
          .sort((a, b) => Number(a.trackIndex || 0) - Number(b.trackIndex || 0))
          .map((o) => ({
            id: o.id,
            kind: o.kind || "image",
            source_path: o.sourcePath || "",
            start_sec: Number(o.startSec),
            end_sec: Number(o.endSec),
            x_pct: Number(o.xPct),
            y_pct: Number(o.yPct),
            width_pct: Number(o.widthPct),
            height_pct: Number(o.heightPct),
            opacity: Number(o.opacity ?? 1),
            blur_strength: Number(o.blurStrength || 16),
          })),
    text_overlays: timelineState.trackFlags.textHidden
      ? []
      : [...timelineState.textOverlays]
          .filter((t) => (t.text || "").trim().length > 0 && t.endSec > t.startSec)
          .sort((a, b) => Number(a.trackIndex || 0) - Number(b.trackIndex || 0))
          .map((t) => ({
            id: t.id,
            text: t.text.trim(),
            start_sec: Number(t.startSec),
            end_sec: Number(t.endSec),
            x_pct: Number(t.xPct),
            y_pct: Number(t.yPct),
            font_size: Number(t.fontSize || 44),
            font_name: t.fontName || "",
            color: t.color || "#FFFFFF",
            bg_color: t.bgColor || "#000000",
            bg_opacity: Number(t.bgOpacity ?? 0.45),
            stroke_color: t.strokeColor || "#000000",
            stroke_width: Number(t.strokeWidth || 0),
            shadow: t.shadow !== false,
            align: t.align || "center",
            animation: t.animation || "none",
            bold: Boolean(t.bold),
          })),
    audio_tracks: timelineState.trackFlags.audioMuted
      ? []
      : timelineState.audioTracks.map((a) => ({
          id: a.id,
          source_path: a.sourcePath,
          start_sec: Number(a.startSec || 0),
          trim_start_sec: Number(a.trimStartSec || 0),
          duration_sec: a.durationSec ? Number(a.durationSec) : null,
          volume: Number(a.volume ?? 0.25),
          fade_in_sec: Number(a.fadeInSec ?? 0.5),
          fade_out_sec: Number(a.fadeOutSec ?? 0.8),
          loop: Boolean(a.loop),
          ducking: Boolean(a.ducking),
        })),
    target_aspect_ratio: targetAspectRatio,
    fit_mode: timelineState.fitMode || "crop",
    split_screen: timelineState.splitScreen || "none",
    resolution: timelineState.resolution || "1080p",
    quality: timelineState.quality || "high",
    codec: timelineState.codec || "h264",
    output_format: preview ? "mp4" : (timelineState.outputFormat || "mp4"),
    fps: Number(timelineState.fps || 30),
    preview: Boolean(preview),
    auto_export: false,
  };

  const progBox = document.getElementById("manual-render-progress");
  const progLabel = document.getElementById("manual-render-label");
  const progPct = document.getElementById("manual-render-pct");
  const progBar = document.getElementById("manual-render-bar");
  const resBox = document.getElementById("manual-render-result");
  const cancelBtn = document.getElementById("btn-cancel-timeline-render");

  const setProg = (pct, msg) => {
    if (progBox) progBox.classList.remove("hidden");
    const safePct = Math.max(0, Math.min(100, Number(pct || 0)));
    if (progPct) progPct.textContent = `${Math.round(safePct)}%`;
    if (progBar) progBar.style.width = `${safePct}%`;
    if (progLabel && msg) progLabel.textContent = msg;
  };
  const cleanupStream = () => {
    if (activeTimelineRenderSource) {
      try { activeTimelineRenderSource.close(); } catch (_) {}
      activeTimelineRenderSource = null;
    }
    if (activeTimelineRenderPollTimer) {
      clearInterval(activeTimelineRenderPollTimer);
      activeTimelineRenderPollTimer = null;
    }
  };
  const showRenderError = (msg, detail = "") => {
    if (!resBox) return;
    resBox.classList.remove("hidden");
    const detailHtml = detail && detail !== msg
      ? `<details class="render-err-details"><summary>Xem chi tiết lỗi FFmpeg</summary><pre>${escapeHtml(detail)}</pre></details>`
      : "";
    resBox.innerHTML = `<div style="color:#b91c1c;font-weight:600;">${escapeHtml(msg)}</div>${detailHtml}`;
  };
  const showRenderSuccess = (data, fmt) => {
    if (!resBox) return;
    const outPath = data.exported_path || data.output_path || "";
    resBox.classList.remove("hidden");
    resBox.innerHTML = `
      <div style="color:#047857;font-weight:600;">Đã xuất ${escapeHtml(fmt.toUpperCase())}: ${escapeHtml(data.filename)} (${data.duration_sec}s)</div>
      <div class="btn-row" style="margin-top:6px;">
        <button id="btn-mr-play" class="btn btn-primary btn-xs" type="button">▶ Phát video</button>
        <button id="btn-mr-open-folder" class="btn btn-outline btn-xs" type="button">📂 Mở thư mục</button>
      </div>
    `;
    document.getElementById("btn-mr-play")?.addEventListener("click", () => {
      if (fmt === "mp4" && outPath) loadVideoIntoPlayer(outPath, "rendered", 0);
      else if (outPath) window.open(buildMediaStreamUrl(outPath), "_blank", "noopener");
    });
    document.getElementById("btn-mr-open-folder")?.addEventListener("click", async () => {
      try {
        await apiFetch("/api/workspace/open-folder", {
          method: "POST",
          body: JSON.stringify({ path: outPath }),
        });
      } catch (err) {
        showToast(err.message, "warn");
      }
    });
  };

  if (els.btnRenderManualTimeline) els.btnRenderManualTimeline.disabled = true;
  if (els.btnRenderManualPreview) els.btnRenderManualPreview.disabled = true;
  if (cancelBtn) cancelBtn.disabled = false;
  if (resBox) resBox.classList.add("hidden");
  setProg(2, `Đang khởi tạo render (${preview ? "540p nhanh" : "HD"})...`);
  if (!suppressToast) {
    showToast(`Đang render bản chỉnh tay (${preview ? "540p nhanh" : "HD"})...`, "info");
  }

  try {
    const { data: queued } = await apiFetch("/api/studio/timeline/render-async", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    activeTimelineRenderId = queued.render_id;

    const finalJob = await new Promise((resolve) => {
      let settled = false;
      const finish = (jobObj) => {
        if (settled) return;
        settled = true;
        cleanupStream();
        resolve(jobObj);
      };
      const handleJobUpdate = (job) => {
        if (!job) return;
        setProg(job.progress_pct, job.message || "Đang xử lý...");
        if (job.status === "completed" || job.status === "failed" || job.status === "cancelled") {
          finish(job);
        }
      };
      const startPollingFallback = () => {
        if (activeTimelineRenderPollTimer || settled) return;
        activeTimelineRenderPollTimer = setInterval(async () => {
          if (!activeTimelineRenderId || settled) {
            cleanupStream();
            return;
          }
          try {
            const { data: job } = await apiFetch(`/api/studio/timeline/render-jobs/${encodeURIComponent(activeTimelineRenderId)}`);
            handleJobUpdate(job);
          } catch (_) {
            // Keep retrying briefly
          }
        }, 700);
      };

      if (typeof EventSource !== "undefined" && authToken) {
        const sseUrl = buildUrl(
          `/api/studio/timeline/render-jobs/${encodeURIComponent(activeTimelineRenderId)}/events?token=${encodeURIComponent(authToken)}`
        );
        try {
          const es = new EventSource(sseUrl);
          activeTimelineRenderSource = es;
          es.onmessage = (ev) => {
            try {
              handleJobUpdate(JSON.parse(ev.data));
            } catch (_) {}
          };
          es.onerror = () => {
            try { es.close(); } catch (_) {}
            activeTimelineRenderSource = null;
            startPollingFallback();
          };
        } catch (_) {
          startPollingFallback();
        }
      } else {
        startPollingFallback();
      }
    });

    activeTimelineRenderId = null;
    if (finalJob?.status === "cancelled") {
      setProg(0, "Đã hủy render.");
      showToast("Đã hủy render bản chỉnh tay.", "warn");
      return null;
    }
    if (finalJob?.status !== "completed" || !finalJob?.result) {
      const msg = finalJob?.error || finalJob?.message || "Render thất bại.";
      showRenderError(msg, finalJob?.error_detail || "");
      showToast(`Lỗi render bản chỉnh tay: ${msg}`, "err");
      return null;
    }

    const data = finalJob.result;
    const fmt = data.output_format || payload.output_format || "mp4";
    renderedVideoPath = data.exported_path || data.output_path;
    if (!preview) {
      timelineState.dirty = false;
    }
    if (fmt === "mp4") {
      if (els.btnViewRendered) els.btnViewRendered.disabled = false;
      if (els.btnRunQc) els.btnRunQc.disabled = false;
      if (els.btnSaveRenderedToFolder) els.btnSaveRenderedToFolder.disabled = false;
      loadVideoIntoPlayer(renderedVideoPath, "rendered", 0);
    } else {
      window.open(buildMediaStreamUrl(renderedVideoPath), "_blank", "noopener");
    }
    showRenderSuccess(data, fmt);
    await Promise.all([loadWorkspaceFiles({ autoSelectFirst: false }), loadVideoHistory()]);
    if (!suppressToast) {
      showToast(`Xuất ${fmt.toUpperCase()} hoàn tất ('${data.filename}', ${data.duration_sec}s)!`, "ok");
    }
    return data;
  } catch (err) {
    cleanupStream();
    activeTimelineRenderId = null;
    showRenderError(err.message);
    showToast(`Lỗi render bản chỉnh tay: ${err.message}`, "err");
    return null;
  } finally {
    if (cancelBtn) cancelBtn.disabled = true;
    setTimeout(() => {
      if (!activeTimelineRenderId && progBox) progBox.classList.add("hidden");
    }, 1800);
    updateTimelineToolbarState();
    applyRbacUi();
  }
}

function bindRulerAndPlayheadScrubbing() {
  const scrubFromClientX = (clientX) => {
    const refEl = els.timelineRuler || els.timelineTrackSegments;
    if (!refEl) return;
    const rect = refEl.getBoundingClientRect();
    const sec = (clientX - rect.left) / Math.max(1, timelineState.zoomPxPerSec);
    timelineState.playheadSec = Math.max(0, Math.min(getTimelineDuration(), sec));
    syncVideoElementToPlayhead(true);
  };

  const startScrub = (e) => {
    if (!timelineState.clips.length) return;
    e.preventDefault();
    stopTimelinePlayback();
    ensureTimelinePreviewMode();
    scrubFromClientX(e.clientX);
    const onMove = (ev) => scrubFromClientX(ev.clientX);
    const onUp = () => {
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
    };
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
  };

  els.timelineRuler?.addEventListener("pointerdown", startScrub);
  els.timelinePlayhead?.addEventListener("pointerdown", startScrub);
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
  if (healthy && bootstrapData?.local_mode) {
    try {
      const { data } = await apiFetch(
        "/api/auth/local-login",
        { method: "POST" },
        { allowAuthRedirect: false }
      );
      if (data?.access_token && data?.user) {
        setAuthToken(data.access_token);
        enterDashboard(data.user);
        return;
      }
    } catch (_) {
      // Fall back to standard login form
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
    stopTimelinePlayback();
    if (activeVideoPath) {
      loadVideoIntoPlayer(activeVideoPath, "source");
      syncVideoElementToPlayhead(true);
    }
  });
  els.btnViewRendered?.addEventListener("click", () => {
    stopTimelinePlayback();
    if (renderedVideoPath) loadVideoIntoPlayer(renderedVideoPath, "rendered", 0);
  });

  // Inspector mode tabs (Chỉnh tay / Trợ lý AI)
  els.btnInspectorTabManual?.addEventListener("click", () => switchInspectorTab("manual"));
  els.btnInspectorTabAi?.addEventListener("click", () => switchInspectorTab("ai"));
  els.btnUndoAction?.addEventListener("click", undoTimeline);
  els.btnRedoAction?.addEventListener("click", redoTimeline);
  els.btnResetManualTimeline?.addEventListener("click", resetManualTimeline);
  els.manualFitMode?.addEventListener("change", (e) => { timelineState.fitMode = e.target.value; timelineState.dirty = true; autoSaveLocalDraft(); });
  els.manualSplitScreen?.addEventListener("change", (e) => { timelineState.splitScreen = e.target.value; timelineState.dirty = true; autoSaveLocalDraft(); });
  els.manualResolution?.addEventListener("change", (e) => { timelineState.resolution = e.target.value; autoSaveLocalDraft(); });
  els.manualQuality?.addEventListener("change", (e) => { timelineState.quality = e.target.value; autoSaveLocalDraft(); });
  els.manualOutputFormat?.addEventListener("change", (e) => { timelineState.outputFormat = e.target.value; autoSaveLocalDraft(); });
  els.manualCodec?.addEventListener("change", (e) => { timelineState.codec = e.target.value; autoSaveLocalDraft(); });
  els.manualFpsSelect?.addEventListener("change", (e) => { timelineState.fps = Number(e.target.value); timelineState.dirty = true; autoSaveLocalDraft(); });
  els.btnRenderManualTimeline?.addEventListener("click", () => renderManualTimelineVideo({ preview: false }));
  els.btnRenderManualPreview?.addEventListener("click", () => renderManualTimelineVideo({ preview: true }));
  els.btnExtractCover?.addEventListener("click", extractCurrentCoverImage);

  // Saved Draft Projects
  els.btnSaveProject?.addEventListener("click", saveProjectToServer);
  els.btnOpenProjects?.addEventListener("click", async (e) => {
    e.stopPropagation();
    els.projectsPopover?.classList.toggle("hidden");
    if (!els.projectsPopover?.classList.contains("hidden")) await refreshProjectsList();
  });
  els.btnCloseProjects?.addEventListener("click", () => els.projectsPopover?.classList.add("hidden"));
  document.addEventListener("click", (e) => {
    if (els.projectsPopover && !e.target.closest(".projects-menu-wrap")) {
      els.projectsPopover.classList.add("hidden");
    }
  });

  // CapCut Timeline Transport & Tools
  els.btnTimelineStart?.addEventListener("click", () => { stopTimelinePlayback(); timelineState.playheadSec = 0; ensureTimelinePreviewMode(); syncVideoElementToPlayhead(true); });
  els.btnTimelineStepBack?.addEventListener("click", () => stepPlayhead(-0.1));
  els.btnTimelinePlay?.addEventListener("click", toggleTimelinePlayback);
  els.btnTimelineStepFwd?.addEventListener("click", () => stepPlayhead(0.1));
  els.btnTimelineCut?.addEventListener("click", splitClipAtPlayhead);
  els.btnTimelineDelete?.addEventListener("click", deleteSelectedTimelineItem);
  els.btnTimelineDuplicate?.addEventListener("click", duplicateSelectedTimelineItem);
  els.btnTimelineFreeze?.addEventListener("click", insertFreezeFrameAtPlayhead);
  els.btnTimelineDetachAudio?.addEventListener("click", detachAudioFromSelectedClip);
  els.btnTimelineMoveLeft?.addEventListener("click", () => moveSelectedClip(-1));
  els.btnTimelineMoveRight?.addEventListener("click", () => moveSelectedClip(1));
  els.btnTimelineAddOverlay?.addEventListener("click", () => els.overlayUploadInput?.click());
  els.overlayUploadInput?.addEventListener("change", () => {
    const file = els.overlayUploadInput?.files?.[0];
    if (file) uploadAndAddOverlayImage(file);
  });
  els.btnTimelineAddBlur?.addEventListener("click", addBlurOverlayAtPlayhead);
  els.btnTimelineAddText?.addEventListener("click", addTextOverlayAtPlayhead);
  els.btnTimelineAutoCaptions?.addEventListener("click", runAutoCaptionsToTimeline);
  els.btnTimelineAddAudio?.addEventListener("click", addAudioTrackToTimeline);
  els.btnTimelineAddSfx?.addEventListener("click", addSfxTrackAtPlayhead);
  els.btnTimelineRecordVoice?.addEventListener("click", toggleVoiceoverRecording);
  els.btnTimelineSnap?.addEventListener("click", () => {
    timelineState.snapEnabled = !timelineState.snapEnabled;
    els.btnTimelineSnap.classList.toggle("active", timelineState.snapEnabled);
    showToast(`Hút nam châm (Snap): ${timelineState.snapEnabled ? "BẬT" : "TẮT"}`, "info");
  });

  // Track Lock / Hide / Mute mini toggles (delegated so dynamic multi-lane rows stay wired)
  els.timelineTrackLabels?.addEventListener("click", (e) => {
    const lockBtn = e.target.closest("[data-track-lock]");
    if (lockBtn) {
      timelineState.trackFlags.videoLocked = !timelineState.trackFlags.videoLocked;
      lockBtn.textContent = timelineState.trackFlags.videoLocked ? "🔒" : "🔓";
      lockBtn.classList.toggle("off", timelineState.trackFlags.videoLocked);
      renderManualTimeline();
      return;
    }
    const hideBtn = e.target.closest("[data-track-hide]");
    if (hideBtn) {
      const kind = hideBtn.dataset.trackHide;
      const key = kind === "overlay" ? "overlayHidden" : "textHidden";
      timelineState.trackFlags[key] = !timelineState.trackFlags[key];
      hideBtn.classList.toggle("off", timelineState.trackFlags[key]);
      renderStageOverlays();
      return;
    }
    const muteBtn = e.target.closest("[data-track-mute]");
    if (muteBtn) {
      timelineState.trackFlags.audioMuted = !timelineState.trackFlags.audioMuted;
      muteBtn.textContent = timelineState.trackFlags.audioMuted ? "🔇" : "🔊";
      muteBtn.classList.toggle("off", timelineState.trackFlags.audioMuted);
      syncVideoElementToPlayhead(false);
    }
  });

  const setZoom = (val) => {
    timelineState.zoomPxPerSec = Math.max(20, Math.min(180, Number(val)));
    if (els.timelineZoomRange) els.timelineZoomRange.value = String(timelineState.zoomPxPerSec);
    if (timelineState.clips.length) renderManualTimeline();
  };
  els.timelineZoomRange?.addEventListener("input", (e) => setZoom(e.target.value));
  els.btnTimelineZoomOut?.addEventListener("click", () => setZoom(timelineState.zoomPxPerSec - 16));
  els.btnTimelineZoomIn?.addEventListener("click", () => setZoom(timelineState.zoomPxPerSec + 16));
  els.btnTimelineZoomFit?.addEventListener("click", () => { fitTimelineZoomToViewport(); if (timelineState.clips.length) renderManualTimeline(); });

  bindRulerAndPlayheadScrubbing();

  if (els.studioVideoPlayer) {
    els.studioVideoPlayer.addEventListener("loadedmetadata", () => {
      const v = els.studioVideoPlayer;
      const loadedPath = v.getAttribute("data-loaded-path") || activeVideoPath;
      const dur = Number(v.duration || 0);
      if (activeViewMode === "source" && loadedPath && dur > 0) {
        initTimelineFromVideo(loadedPath, dur, { force: timelineState.clips.length === 0 });
      }
      updateStageCaption();
    });
    els.studioVideoPlayer.addEventListener("timeupdate", () => {
      const v = els.studioVideoPlayer;
      if (activeViewMode === "rendered") {
        const dur = v.duration || 0;
        if (els.timelineTimecode) els.timelineTimecode.textContent = `${formatTime(v.currentTime)} / ${formatTime(dur)}`;
        updateStageCaption();
        return;
      }
      if (activeViewMode === "source" && timelineState.isPlaying && timelineState.clips.length) {
        const curRange = findClipRangeAtTime(timelineState.playheadSec);
        if (curRange && !curRange.clip.freezeFrame && !curRange.clip.reverse) {
          if (v.currentTime >= curRange.clip.endSec - 0.02) {
            const ranges = computeClipRanges();
            const nextRange = ranges[curRange.index + 1];
            if (nextRange) {
              timelineState.playheadSec = nextRange.tlStart;
              const nextSrcNorm = normalizeMediaPath(nextRange.clip.sourcePath);
              const loadedNorm = v.getAttribute("data-loaded-path") || "";
              if (loadedNorm !== nextSrcNorm) {
                loadVideoIntoPlayer(nextRange.clip.sourcePath, "source", nextRange.clip.startSec);
                if (!nextRange.clip.freezeFrame && !nextRange.clip.reverse) {
                  v.play().catch(() => {});
                }
              } else {
                try {
                  v.currentTime = nextRange.clip.startSec;
                } catch (_) {
                  // Ignore
                }
              }
              applyPreviewEffects(nextRange.clip);
            } else {
              timelineState.playheadSec = getTimelineDuration();
              stopTimelinePlayback();
              syncVideoElementToPlayhead(true);
            }
          }
        }
      }
    });
  }

  document.addEventListener("keydown", (e) => {
    if (els.dashboardView?.classList.contains("hidden")) return;
    const tag = (e.target?.tagName || "").toLowerCase();
    if (tag === "input" || tag === "textarea" || tag === "select" || e.target?.isContentEditable) return;
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") {
      e.preventDefault();
      if (e.shiftKey) redoTimeline();
      else undoTimeline();
      return;
    }
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "y") {
      e.preventDefault();
      redoTimeline();
      return;
    }
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
      e.preventDefault();
      saveProjectToServer({ silent: Boolean(timelineState.projectName) });
      return;
    }
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "d" && timelineState.selected) {
      e.preventDefault();
      duplicateSelectedTimelineItem();
      return;
    }
    if (e.code === "Space" && timelineState.clips.length) {
      e.preventDefault();
      toggleTimelinePlayback();
    } else if (e.key.toLowerCase() === "s" && !e.ctrlKey && !e.metaKey && timelineState.clips.length) {
      e.preventDefault();
      splitClipAtPlayhead();
    } else if ((e.key === "Delete" || e.key === "Backspace") && timelineState.selected) {
      e.preventDefault();
      deleteSelectedTimelineItem();
    } else if (e.key === "ArrowLeft" && timelineState.clips.length) {
      e.preventDefault();
      stepPlayhead(-0.1);
    } else if (e.key === "ArrowRight" && timelineState.clips.length) {
      e.preventDefault();
      stepPlayhead(0.1);
    }
  });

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
  updateTimelineToolbarState();
  bindPhase123Controls();

  bootstrapSession();
}

/* ================================================================ */
/* Phase 1-3 Controls: Subtitles, Diagnostics, AI Suggest, Zoom     */
/* ================================================================ */
function formatSrtTime(sec) {
  const s = Math.max(0, Number(sec || 0));
  const hrs = Math.floor(s / 3600);
  const mins = Math.floor((s % 3600) / 60);
  const secs = Math.floor(s % 60);
  const ms = Math.round((s - Math.floor(s)) * 1000);
  return `${String(hrs).padStart(2, "0")}:${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")},${String(ms).padStart(3, "0")}`;
}

function highlightActiveSubtitleRow(playheadSec) {
  const listEl = document.getElementById("subtitle-editor-list");
  if (!listEl) return;
  listEl.querySelectorAll(".subtitle-row").forEach((row) => {
    const s = Number(row.dataset.start || 0);
    const e = Number(row.dataset.end || 0);
    row.classList.toggle("active-playing", playheadSec >= s && playheadSec <= e);
  });
}

function renderSubtitleEditorList() {
  const listEl = document.getElementById("subtitle-editor-list");
  if (!listEl) return;
  // Never rebuild DOM while user is typing inside the subtitle editor
  if (document.activeElement && listEl.contains(document.activeElement)) {
    return;
  }
  const items = [...timelineState.textOverlays].sort((a, b) => Number(a.startSec) - Number(b.startSec));
  if (!items.length) {
    listEl.innerHTML = '<p class="muted-sm" style="margin:0;">Chưa có phụ đề. Nhấn "Tạo phụ đề AI" hoặc "T+ Chữ" trên timeline.</p>';
    return;
  }
  listEl.innerHTML = items
    .map(
      (it, idx) => `
      <div class="subtitle-row" data-sub-id="${escapeHtml(it.id)}" data-start="${it.startSec}" data-end="${it.endSec}">
        <div class="subtitle-row-head">
          <span>#${idx + 1} · ${Number(it.startSec).toFixed(1)}s → ${Number(it.endSec).toFixed(1)}s</span>
          <div class="subtitle-row-actions">
            <button type="button" class="btn btn-ghost btn-xs btn-sub-seek" data-sub-id="${escapeHtml(it.id)}" title="Nhảy tới dòng này">⌖</button>
            <button type="button" class="btn btn-ghost btn-xs btn-sub-split" data-sub-id="${escapeHtml(it.id)}" title="Tách đôi dòng">✂</button>
            ${idx < items.length - 1 ? `<button type="button" class="btn btn-ghost btn-xs btn-sub-merge" data-sub-id="${escapeHtml(it.id)}" data-next-id="${escapeHtml(items[idx + 1].id)}" title="Gộp với dòng sau">⊕</button>` : ""}
            <button type="button" class="btn btn-danger-outline btn-xs btn-sub-del" data-sub-id="${escapeHtml(it.id)}" title="Xóa dòng">✕</button>
          </div>
        </div>
        <input type="text" class="sub-text-input" data-sub-id="${escapeHtml(it.id)}" value="${escapeHtml(it.text || "")}" />
      </div>`
    )
    .join("");

  listEl.querySelectorAll(".sub-text-input").forEach((inp) => {
    inp.addEventListener("input", (e) => {
      const target = timelineState.textOverlays.find((x) => x.id === inp.dataset.subId);
      if (!target) return;
      target.text = e.target.value;
      timelineState.dirty = true;
      renderStageOverlays();
    });
    inp.addEventListener("change", () => {
      renderManualTimeline();
      renderManualInspector();
    });
  });
  listEl.querySelectorAll(".btn-sub-seek").forEach((btn) => {
    btn.addEventListener("click", () => {
      const target = timelineState.textOverlays.find((x) => x.id === btn.dataset.subId);
      if (!target) return;
      timelineState.playheadSec = Number(target.startSec || 0);
      timelineState.selected = { type: "text", id: target.id };
      ensureTimelinePreviewMode();
      syncVideoElementToPlayhead(true);
      renderManualInspector();
    });
  });
  listEl.querySelectorAll(".btn-sub-split").forEach((btn) => {
    btn.addEventListener("click", () => {
      const target = timelineState.textOverlays.find((x) => x.id === btn.dataset.subId);
      if (!target || target.endSec - target.startSec < 0.6) return;
      pushUndoSnapshot();
      const mid = Number(((target.startSec + target.endSec) / 2).toFixed(2));
      const words = String(target.text || "").trim().split(/\s+/);
      const half = Math.max(1, Math.ceil(words.length / 2));
      const firstTxt = words.slice(0, half).join(" ") || target.text;
      const secondTxt = words.slice(half).join(" ") || target.text;
      const clone = { ...target, id: makeTimelineId("txt"), startSec: mid, endSec: target.endSec, text: secondTxt };
      target.endSec = mid;
      target.text = firstTxt;
      timelineState.textOverlays.push(clone);
      timelineState.dirty = true;
      renderManualTimeline();
      renderStageOverlays();
      renderSubtitleEditorList();
    });
  });
  listEl.querySelectorAll(".btn-sub-merge").forEach((btn) => {
    btn.addEventListener("click", () => {
      const a = timelineState.textOverlays.find((x) => x.id === btn.dataset.subId);
      const b = timelineState.textOverlays.find((x) => x.id === btn.dataset.nextId);
      if (!a || !b) return;
      pushUndoSnapshot();
      a.text = `${a.text || ""} ${b.text || ""}`.trim().slice(0, 240);
      a.endSec = Math.max(a.endSec, b.endSec);
      timelineState.textOverlays = timelineState.textOverlays.filter((x) => x.id !== b.id);
      timelineState.dirty = true;
      renderManualTimeline();
      renderStageOverlays();
      renderSubtitleEditorList();
    });
  });
  listEl.querySelectorAll(".btn-sub-del").forEach((btn) => {
    btn.addEventListener("click", () => {
      pushUndoSnapshot();
      timelineState.textOverlays = timelineState.textOverlays.filter((x) => x.id !== btn.dataset.subId);
      if (timelineState.selected?.id === btn.dataset.subId) timelineState.selected = null;
      timelineState.dirty = true;
      renderManualTimeline();
      renderStageOverlays();
      renderManualInspector();
      renderSubtitleEditorList();
    });
  });
  highlightActiveSubtitleRow(timelineState.playheadSec);
}

function exportSubtitlesAsSrt() {
  const items = [...timelineState.textOverlays]
    .filter((x) => (x.text || "").trim().length > 0 && x.endSec > x.startSec)
    .sort((a, b) => Number(a.startSec) - Number(b.startSec));
  if (!items.length) {
    showToast("Chưa có phụ đề nào để xuất .SRT.", "warn");
    return;
  }
  const srt = items
    .map((it, idx) => `${idx + 1}\n${formatSrtTime(it.startSec)} --> ${formatSrtTime(it.endSec)}\n${it.text.trim()}\n`)
    .join("\n");
  const blob = new Blob([srt], { type: "text/plain;charset=utf-8" });
  const a = document.createElement("a");
  const url = URL.createObjectURL(blob);
  a.href = url;
  a.download = `${(timelineState.projectName || "phude").replace(/[^a-zA-Z0-9_-]/g, "_")}.srt`;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
  showToast(`Đã xuất ${items.length} dòng phụ đề .SRT!`, "ok");
}

async function runAiSuggestTimeline() {
  if (!timelineState.clips.length) {
    showToast("Hãy chọn video lên Timeline trước.", "warn");
    return;
  }
  const prompt = (els.aiPromptInput?.value || "").trim();
  const box = document.getElementById("ai-suggestions-box");
  const listEl = document.getElementById("ai-suggestions-list");
  try {
    const { data } = await apiFetch("/api/studio/timeline/ai-suggest", {
      method: "POST",
      body: JSON.stringify({
        clips: timelineState.clips.map((c) => ({
          id: c.id,
          source_path: c.sourcePath,
          start_sec: Number(c.startSec),
          end_sec: Number(c.endSec),
          speed: Number(c.speed || 1),
        })),
        prompt,
        target_aspect_ratio: targetAspectRatio,
      }),
    });
    aiSuggestionsCache = data.suggestions || [];
    if (!box || !listEl) return;
    box.classList.remove("hidden");
    listEl.innerHTML = aiSuggestionsCache
      .map(
        (s) => `
        <label class="ai-suggest-item">
          <input type="checkbox" class="chk-ai-sug" data-sug-id="${escapeHtml(s.id)}" ${s.default_checked ? "checked" : ""} />
          <span><strong>${escapeHtml(s.label)}</strong><small>${escapeHtml(s.detail || "")}</small></span>
        </label>`
      )
      .join("");
    showToast(data.summary || "Đã tạo danh sách đề xuất.", "ok");
  } catch (err) {
    showToast(`Lỗi đề xuất AI: ${err.message}`, "err");
  }
}

async function applyAiSuggestionsToTimeline() {
  const checkedIds = new Set(
    [...document.querySelectorAll(".chk-ai-sug:checked")].map((el) => el.dataset.sugId)
  );
  const selected = aiSuggestionsCache.filter((s) => checkedIds.has(s.id));
  if (!selected.length) {
    showToast("Chưa chọn đề xuất nào để áp dụng.", "warn");
    return;
  }
  pushUndoSnapshot();
  let runCaptions = false;
  let capLang = "vi";
  for (const s of selected) {
    const p = s.params || {};
    if (s.action === "set_ratio" && p.ratio) {
      setTargetAspectRatio(p.ratio);
    } else if (s.action === "set_speed" && p.speed) {
      timelineState.clips.forEach((c) => { c.speed = Number(p.speed); });
    } else if (s.action === "remove_silence" && p.speed) {
      timelineState.clips.forEach((c) => { c.speed = Math.max(Number(c.speed || 1), Number(p.speed)); });
    } else if (s.action === "set_filter" && p.filter_preset) {
      timelineState.clips.forEach((c) => { c.filterPreset = p.filter_preset; });
    } else if (s.action === "trim_end" && p.seconds && timelineState.clips.length) {
      const last = timelineState.clips[timelineState.clips.length - 1];
      const nextEnd = Math.max(last.startSec + 0.3, last.endSec - Number(p.seconds));
      last.endSec = Number(nextEnd.toFixed(2));
    } else if (s.action === "add_bgm" && p.source_path) {
      const tr = {
        id: makeTimelineId("aud"),
        sourcePath: p.source_path,
        label: mediaBasename(p.source_path),
        startSec: 0,
        trimStartSec: 0,
        durationSec: null,
        volume: Number(p.volume ?? 0.25),
        fadeInSec: 0.5,
        fadeOutSec: 0.8,
        loop: true,
        ducking: Boolean(p.ducking),
      };
      tr.trackIndex = findAvailableTrackIndex(timelineState.audioTracks, "audio", 0, getTimelineDuration());
      timelineState.audioTracks.push(tr);
    } else if (s.action === "auto_captions") {
      runCaptions = true;
      capLang = p.language || "vi";
    }
  }
  timelineState.dirty = true;
  renderManualTimeline();
  renderStageOverlays();
  renderManualInspector();
  updateTimelineToolbarState();
  showToast(`Đã áp dụng ${selected.length} mục vào Timeline (bấm Ctrl+Z để hoàn tác).`, "ok");
  if (runCaptions) {
    await runAutoCaptionsToTimeline(capLang);
  }
}

async function loadSystemDiagnostics() {
  const grid = document.getElementById("system-diag-grid");
  const cacheInfo = document.getElementById("system-cache-info");
  if (!grid) return;
  grid.innerHTML = '<p class="muted-sm">Đang kiểm tra hệ thống...</p>';
  try {
    const { data } = await apiFetch("/api/system/diagnostics");
    const rows = [
      ["FFmpeg / FFprobe", `${data.ffmpeg_available ? "✓" : "✕"} / ${data.ffprobe_available ? "✓" : "✕"}`],
      ["Encoder", data.gpu_encoder?.is_gpu ? `GPU (${data.gpu_encoder.backend})` : `CPU (${data.gpu_encoder?.codec || "libx264"})`],
      ["Whisper ASR", `${data.whisper_model} (${data.faster_whisper_installed ? "faster-whisper sẵn sàng" : "chưa cài faster-whisper"})`],
      ["Claude CLI / API", `${data.claude_cli?.ready ? "CLI sẵn sàng" : "CLI chưa sẵn sàng"} · ${data.claude_api_configured ? "Có API Key" : "Không có API Key"}`],
      ["Dung lượng ổ đĩa", `Trống ${data.disk?.free_gb ?? 0} GB / ${data.disk?.total_gb ?? 0} GB`],
      ["Local Mode / Chống xem code", `${data.local_mode ? "BẬT" : "Tắt"} / ${data.protect_web_source ? "BẬT" : "Tắt"}`],
    ];
    grid.innerHTML = rows
      .map(([k, v]) => `<div class="sys-diag-row"><strong>${escapeHtml(k)}</strong><span>${escapeHtml(v)}</span></div>`)
      .join("");
    if (cacheInfo) {
      cacheInfo.textContent = `Cache tạm: ${data.cache?.files ?? 0} file (${data.cache?.mb ?? 0} MB)`;
    }
  } catch (err) {
    grid.innerHTML = `<p class="muted-sm" style="color:#b91c1c;">${escapeHtml(err.message)}</p>`;
  }
}

function bindPhase123Controls() {
  // Retry save badge
  document.getElementById("save-status-badge")?.addEventListener("click", () => {
    if (document.getElementById("save-status-badge")?.classList.contains("error")) {
      saveProjectToServer({ silent: Boolean(timelineState.projectName) });
    }
  });

  // Cancel async timeline render
  document.getElementById("btn-cancel-timeline-render")?.addEventListener("click", async () => {
    if (!activeTimelineRenderId) return;
    try {
      await apiFetch(`/api/studio/timeline/render-jobs/${encodeURIComponent(activeTimelineRenderId)}/cancel`, {
        method: "POST",
      });
    } catch (err) {
      showToast(`Không hủy được: ${err.message}`, "warn");
    }
  });

  // Safe zone toggle
  document.getElementById("btn-toggle-safezone")?.addEventListener("click", (e) => {
    const guideLayer = document.getElementById("stage-guide-layer");
    if (!guideLayer) return;
    const on = guideLayer.classList.toggle("safezone-on");
    e.currentTarget.classList.toggle("active", on);
  });

  // Cursor-anchored Ctrl+wheel zoom on timeline
  els.timelineScrollArea?.addEventListener(
    "wheel",
    (e) => {
      if (!e.ctrlKey && !e.metaKey) return;
      e.preventDefault();
      const area = els.timelineScrollArea;
      const rect = area.getBoundingClientRect();
      const cursorX = e.clientX - rect.left + area.scrollLeft;
      const oldZoom = Math.max(20, timelineState.zoomPxPerSec);
      const anchorSec = cursorX / oldZoom;
      const nextZoom = Math.max(20, Math.min(180, oldZoom + (e.deltaY < 0 ? 10 : -10)));
      timelineState.zoomPxPerSec = nextZoom;
      if (els.timelineZoomRange) els.timelineZoomRange.value = String(nextZoom);
      renderManualTimeline();
      area.scrollLeft = Math.max(0, anchorSec * nextZoom - (e.clientX - rect.left));
    },
    { passive: false }
  );

  // Projects search & sort
  document.getElementById("projects-search-input")?.addEventListener("input", renderFilteredProjectsList);
  document.getElementById("projects-sort-select")?.addEventListener("change", renderFilteredProjectsList);

  // Subtitle editor toolbar
  document.getElementById("btn-sub-generate")?.addEventListener("click", () => runAutoCaptionsToTimeline());
  document.getElementById("btn-sub-export-srt")?.addEventListener("click", exportSubtitlesAsSrt);
  document.getElementById("btn-sub-replace-all")?.addEventListener("click", () => {
    const findVal = document.getElementById("sub-find-input")?.value || "";
    const repVal = document.getElementById("sub-replace-input")?.value || "";
    if (!findVal) {
      showToast("Nhập từ cần tìm trước khi thay thế.", "warn");
      return;
    }
    let count = 0;
    pushUndoSnapshot();
    for (const it of timelineState.textOverlays) {
      if (typeof it.text === "string" && it.text.includes(findVal)) {
        it.text = it.text.split(findVal).join(repVal);
        count += 1;
      }
    }
    timelineState.dirty = true;
    renderManualTimeline();
    renderStageOverlays();
    renderSubtitleEditorList();
    showToast(`Đã thay thế trong ${count} dòng phụ đề.`, "ok");
  });

  // AI suggestions checklist
  document.getElementById("btn-ai-suggest-timeline")?.addEventListener("click", runAiSuggestTimeline);
  document.getElementById("btn-ai-apply-suggestions")?.addEventListener("click", applyAiSuggestionsToTimeline);

  // System diagnostics modal
  const sysModal = document.getElementById("system-modal");
  document.getElementById("btn-open-system-modal")?.addEventListener("click", () => {
    sysModal?.classList.remove("hidden");
    loadSystemDiagnostics();
  });
  document.getElementById("btn-close-system-modal")?.addEventListener("click", () => sysModal?.classList.add("hidden"));
  document.getElementById("btn-refresh-system-diag")?.addEventListener("click", loadSystemDiagnostics);
  sysModal?.addEventListener("click", (e) => {
    if (e.target === sysModal) sysModal.classList.add("hidden");
  });
  document.getElementById("btn-cleanup-cache")?.addEventListener("click", async () => {
    try {
      const { data } = await apiFetch("/api/system/cache/cleanup", { method: "POST" });
      showToast(`Đã dọn ${data.removed_files} file cache (${data.freed_mb} MB).`, "ok");
      await loadSystemDiagnostics();
    } catch (err) {
      showToast(`Lỗi dọn cache: ${err.message}`, "err");
    }
  });
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", init);
} else {
  init();
}
