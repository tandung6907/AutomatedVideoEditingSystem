# CLAUDE.md — Hướng dẫn vận hành hệ thống `video_ai_editor`

Đây là tài liệu hướng dẫn trung tâm dành cho **Claude Code** khi vận hành, phát triển hoặc tự động điều khiển hệ thống chỉnh sửa video AI (`video_ai_editor`).

---

## 1. Tổng quan kiến trúc dự án

```text
AutomatedVideoEditingSystem/
├── CLAUDE.md                 # Tài liệu vận hành cho Claude Code (file này)
├── .mcp.json                 # Cấu hình MCP Server cho Claude Code / Desktop tab Code
├── .claude/
│   └── skills/video-edit/    # Skill chỉnh sửa video tự do (SKILL.md + scripts/edit_video.py)
├── main.py                   # Entry point khởi chạy Web Backend (FastAPI) & giao diện local
├── requirements.txt          # Thư viện đầy đủ (AI/CV/FFmpeg/MCP)
├── .env.example              # Mẫu biến môi trường (Claude CLI local, GPU, đường dẫn lưu máy)
├── api/server.py             # FastAPI app factory
├── routers/                  # Modular FastAPI routers (auth, admin, profiles, workspace, studio, jobs)
├── services/                 # Per-user isolated business services
├── schemas/                  # Pydantic v2 models (profile, analysis, editing, quality, jobs, export)
├── models/                   # SQLAlchemy ORM models (User, AuditLog, EditingVideo, ExportedVideo)
├── frontend/                 # Web Dashboard (index.html, styles.css, app.js)
├── config/settings.py        # Quản lý cấu hình & runtime_config.json
├── core/
│   ├── video_analyzer.py     # Phân tích Visual, Editing, Audio, Subtitle (FFprobe/PyAV, OpenCV, Whisper)
│   ├── style_learner.py      # One-Time Style Learning -> 5-file Editing Profile + Backup/Rollback
│   ├── editing_planner.py    # Lập EditingPlan thích ứng (Hook–Main–Ending)
│   ├── subtitle_engine.py    # Remap timeline + sinh file ASS + keyword highlight + pop-in/karaoke
│   ├── audio_engine.py       # Loudnorm + BGM sidechain ducking + SFX + fade + limiter + beat sync
│   ├── transition_engine.py  # Hard cut / xfade + audio crossfade (afade+adelay+amix) đồng bộ + anti-spam khi nói chậm
│   ├── color_broll_engine.py # Color grading (eq, colorbalance, unsharp, lut3d) + B-roll overlay
│   ├── hardware_accel.py     # Auto-detect NVENC / VideoToolbox / QSV / AMF -> fallback CPU libx264
│   ├── video_editor.py       # Pipeline dựng video rough-cut & full multi-layer single-pass FFmpeg
│   ├── quality_control.py    # Kiểm tra chất lượng 8 hạng mục (QC) + sync <= 150ms
│   ├── auto_repair.py        # Safe Auto-Fix loop (tối đa 2 lần sửa an toàn)
│   ├── job_manager.py        # Batch processor & Checkpoint/Resume trong memory/jobs/
│   ├── performance.py        # Adaptive OpenCV sampling cho 4K/video dài & dọn dẹp file tạm
│   ├── quick_editor.py       # Engine FFmpeg dùng chung cho skill `video-edit` & MCP quick_* tools
│   └── export_manager.py     # Tự động lưu video + .qc_report.json atomic về máy tính
├── claude_integration/
│   ├── claude_client.py      # Wrapper Anthropic SDK (retry, JSON parsing, usage tracking, redact key)
│   ├── local_cli_bridge.py   # Cầu nối Claude Pro CLI (`claude -p`) chạy local cho Web Dashboard
│   └── mcp_server.py         # MCP Server (`mcp` v2 MCPServer / v1 FastMCP) expose 13 tools
├── profiles/                 # Nơi lưu các Editing Profile tái sử dụng
├── input/                    # Thư mục đặt video đầu vào cần dựng (tuyệt đối không sửa/xóa gốc)
├── output/                   # Thư mục output mặc định nội bộ
├── assets/                   # BGM (assets/bgm/), SFX (assets/sfx/), Fonts (assets/fonts/), B-roll (assets/broll/)
├── memory/                   # Persistent Memory (preferences, run_history, analyses, plans, jobs)
└── tests/                    # Bộ kiểm thử phân chia theo thư mục chức năng (engines, pipeline, quality, integration, e2e)
```

---

## 2. Nguyên tắc vận hành bắt buộc

1. **Tách biệt Style Rules và Sample Content:**
   - Khi học từ video mẫu, **tuyệt đối không** lưu lời thoại, nội dung cụ thể hay tên file cứng của video mẫu vào `profiles/<name>/`.
   - Chỉ lưu các quy tắc có thể tái sử dụng (nhịp cắt, thông số màu, quy tắc subtitle, ngưỡng ducking, cấu trúc Hook/Main/Ending).
2. **One-Time Learning:**
   - Nếu `profiles/<profile_name>/` đã tồn tại, hãy nạp trực tiếp từ đĩa qua `load_profile()` hoặc MCP tool `get_editing_profile`.
   - **Không** phân tích lại video mẫu ở những lần edit sau, trừ khi người dùng yêu cầu cập nhật profile rõ ràng (`overwrite=True`, hệ thống sẽ tự backup vào `_backups/`).
3. **Không tự động ghi đè file gốc:**
   - Không bao giờ sửa trực tiếp hoặc xóa file trong `input/`.
   - Luôn tạo bản sao lưu trước khi ghi đè profile và dùng `export_manager.py` để ghi file đầu ra theo cơ chế atomic + chống trùng tên (`_v2`, `_v3`...).
4. **Bảo mật API Keys & Chế độ Local:**
   - Không đọc/in `ANTHROPIC_API_KEY` ra log hoặc trả về qua HTTP/MCP response.
   - Mọi file tải lên và xử lý cho Web đều phải cô lập theo thư mục riêng của user hiện tại (`resolve_video_path`, `resolve_asset_or_user_file`).
5. **Tự động lưu về thư mục máy tính:**
   - Sau khi render và vượt qua Quality Control, luôn gọi `export_manager.export_with_qc_report()` để lưu thành phẩm `.mp4` + `.qc_report.json` vào `AUTO_EXPORT_DIR`.

---

## 3. Playbook vận hành cho Claude Code (MCP Server)

### Danh sách MCP Tools (`claude_integration/mcp_server.py`)
| Tool | Chức năng |
| :--- | :--- |
| `list_editing_profiles` | Liệt kê toàn bộ Profile 5 file hiện có |
| `get_editing_profile` | Đọc chi tiết 5 file quy tắc của 1 Profile |
| `analyze_sample_video` | Phân tích 4 phần (Visual, Editing, Audio, Subtitle) |
| `learn_style_profile` | Học phong cách 1 lần từ video mẫu -> lưu Profile 5 file |
| `plan_video_edit` | Lập `EditingPlan` thích ứng (tự đọc `memory/preferences.json`) |
| `render_video` | Render full pipeline + Safe Auto-Fix + QC + Auto-Export |
| `run_quality_control` | Chạy kiểm tra chất lượng 8 hạng mục trên file `.mp4` |
| `configure_export_dir` | Đặt & kiểm tra quyền ghi thư mục xuất file trên máy tính |
| `run_batch_jobs` | Xử lý hàng loạt video trong `input/` với checkpoint |
| `get_job_status` | Kiểm tra tiến độ / trạng thái lỗi của các job checkpoint |
| `quick_video_info` | Xem nhanh thông số video (độ dài, độ phân giải, fps, audio) |
| `quick_edit_video` | Chỉnh sửa video tự do 12 thao tác (`cut`, `concat`, `speed`, `resize`, `text`, `watermark`, `music`, `remove-silence`, `subtitles`, `compress`, `audio`, `transcribe`) |
| `quick_extract_frames` | Trích khung hình `.jpg` để Claude kiểm tra vị trí chữ/logo/khung hình |

### Chế độ Claude Pro (Hybrid — chạy Local không cần `ANTHROPIC_API_KEY`)
- **Qua Web Dashboard (`python main.py` -> `http://127.0.0.1:8000`):** Chỉ cần chạy `claude auth login` 1 lần trong terminal; khi đó khung **Trợ lý Claude Pro (Local)** trên Web sẽ gọi ngầm `claude -p` (qua `claude_integration/local_cli_bridge.py`) để chuyển lệnh tiếng Việt thành chuỗi thao tác `QuickVideoEditor` — không cần mở song song Claude Desktop.
- **Qua Claude Desktop (tab Code `</>`) hoặc `claude` CLI:** Mở thư mục `d:\Project\AutomatedVideoEditingSystem`. Claude sẽ tự nạp `CLAUDE.md`, `.mcp.json` (13 MCP tools) và skill `.claude/skills/video-edit/SKILL.md`.
- **Khi `ANTHROPIC_API_KEY` trống:** Hệ thống không gọi Anthropic API trả phí mà tận dụng chính bộ não của **Claude Pro** qua 2 chế độ song song:
  1. **Chế độ 1 — Skill `video-edit` / MCP `quick_*` (Chỉnh sửa tự do & nhanh):**
     - Dùng khi người dùng yêu cầu các thao tác cụ thể: cắt đoạn, ghép clip, đổi tốc độ, crop/pad `9:16`, chèn chữ, gắn logo/watermark, lồng nhạc nền, cắt khoảng lặng, chép lời `.srt`, gắn phụ đề, nén dung lượng, tách audio, trích frame kiểm tra.
     - Thực thi qua `.claude/skills/video-edit/scripts/edit_video.py` (dùng `venv/Scripts/python.exe`) hoặc MCP tools `quick_video_info` / `quick_edit_video` / `quick_extract_frames`.
  2. **Chế độ 2 — Style-Profile Pipeline (10 MCP tools chuẩn):**
     - Dùng khi người dùng muốn học phong cách từ video mẫu (`learn_style_profile`), dựng tự động Hook–Main–Ending kèm keyword highlight + sidechain ducking + QC 8 hạng mục (`plan_video_edit` -> `render_video`), hoặc chạy hàng loạt (`run_batch_jobs`).
     - Khi `ANTHROPIC_API_KEY` trống, `plan_video_edit` trả plan heuristic (`planner_mode="heuristic_fallback"`). Claude Pro tự rà soát plan JSON (chọn Hook mạnh, thứ tự đoạn, `highlight_words`, transition) trước khi gọi `render_video(plan_json=...)`.

### Quy trình chuẩn khi dựng video mới
1. Gọi `list_editing_profiles` để chọn Profile phù hợp (mặc định `sample_viral_tiktok`).
2. Đọc `memory/preferences.json` (tự động thực hiện trong `plan_video_edit`) để áp dụng quy tắc tinh chỉnh từ người dùng.
3. Gọi `plan_video_edit(input_video_path, profile_name, target_aspect_ratio)` để sinh `EditingPlan`.
4. Nếu người dùng muốn xem nhanh, gọi `render_video(..., preview=True)`; khi chốt xuất final gọi `render_video(..., preview=False, auto_export=True, auto_repair=True)`.
5. Nếu xử lý nhiều video, dùng `run_batch_jobs` và theo dõi/khôi phục qua `get_job_status`.

---

## 4. Quy trình xử lý lỗi an toàn (Safe Auto-Fix) & Sự cố phổ biến

Khi `quality_control.py` phát hiện lỗi không nghiêm trọng, `AutoRepairRunner` sẽ thử tối đa **2 lần**:
- **Subtitle tràn lề / chồng lấn (`subtitle_presence_format`):** Giảm `font_scale` 10% (`* 0.90`) và siết `max_words_per_line` xuống 1 đơn vị rồi render lại.
- **Âm thanh bị clipping (`audio_loudness_clipping`, peak >= -0.1 dBFS):** Giảm `bgm_gain_adjust_db` thêm `-3.0 dB` và bật `alimiter` trong `audio_engine.py`.
- **Lệch đồng bộ Voice–Subtitle (`voice_subtitle_sync`, > 150ms):** Bù trừ `subtitle_offset_sec` theo `sync_drift_sec` rồi render lại.
- **Lỗi nghiêm trọng / thiếu môi trường (thiếu FFmpeg, file input không tồn tại, sai đường dẫn Auto-Export):** Dừng ngay lập tức, giữ nguyên checkpoint và file gốc, trả thông báo lỗi rõ ràng.

---

## 5. Lệnh chạy nhanh

- **Khởi chạy Web Dashboard (FE + BE):**
  ```bash
  python main.py
  ```
- **Chạy toàn bộ kiểm thử:**
  ```bash
  pytest tests -v
  ```
- **Chạy MCP Server cho Claude Code:**
  ```bash
  python -m claude_integration.mcp_server
  ```
