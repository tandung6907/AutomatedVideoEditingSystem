# AI-Powered Automated Video Editing System (`video_ai_editor`)

Hệ thống tự động hóa dựng video chuyên nghiệp bằng **Python 3.11+**, **FFmpeg**, **OpenCV**, **Whisper**, **FastAPI** và tích hợp **Claude Code / Claude API (MCP)** với cơ chế **One-Time Style Learning**, **Quality Control 8 hạng mục**, **Batch Checkpoint/Resume** và **tự động lưu video đầu ra về thư mục định sẵn trên máy tính**.

---

## 1. Tài liệu dự án

- **Đặc tả yêu cầu phần mềm (SRS):** [docs/SRS.md](./docs/SRS.md)
- **Kế hoạch phân task 10 ngày (Checklist):** [docs/TASK_BREAKDOWN_10_DAYS.md](./docs/TASK_BREAKDOWN_10_DAYS.md)
- **Hướng dẫn vận hành Claude Code:** [CLAUDE.md](./CLAUDE.md)
- **Hướng dẫn deploy Cloud nhẹ (Render + Neon):** [docs/DEPLOY_RENDER_NEON.md](./docs/DEPLOY_RENDER_NEON.md)

---

## 2. Cấu trúc thư mục

- `api/` — FastAPI app factory (`server.py`).
- `routers/` & `services/` & `schemas/` & `models/` — Kiến trúc modular đa người dùng (JWT, RBAC, cô lập workspace từng user).
- `frontend/` — VideoAI Studio Web Dashboard (`index.html`, `styles.css`, `app.js`) hỗ trợ dựng video, timeline Hook–Main–Ending, QC 8 điểm, Batch Jobs và Rollback Profile.
- `core/` — Các module xử lý cốt lõi:
  - `video_analyzer.py`, `style_learner.py`, `editing_planner.py`
  - `subtitle_engine.py`, `audio_engine.py`, `transition_engine.py`, `color_broll_engine.py`
  - `hardware_accel.py`, `video_editor.py`, `quality_control.py`, `auto_repair.py`
  - `job_manager.py`, `performance.py`, `export_manager.py`
- `claude_integration/` — `claude_client.py` (retry + usage tracking + key redaction) & `mcp_server.py` (10 MCP tools cho Claude Code).
- `profiles/` — Các Editing Profile 5 file (`sample_viral_tiktok/` mặc định).
- `input/`, `output/`, `assets/` (`bgm/`, `sfx/`, `broll/`, `fonts/`), `memory/`, `templates/`.
- `tests/` — Bộ kiểm thử tự động phân chia theo thư mục chức năng:
  - `tests/engines/` — Unit & FFmpeg tests cho Subtitle, Audio, Transition, Color/B-roll, GPU/CPU Fallback.
  - `tests/pipeline/` — Full multi-layer render, Batch/Resume checkpoint, Performance 4K/Long video.
  - `tests/quality/` — 8-point Quality Control & fault-injection tests.
  - `tests/integration/` — ClaudeClient, Safe Auto-Repair & MCP Server v2.
  - `tests/e2e/` — Web API Days 6–10 & Commercial Acceptance E2E.

---

## 3. Hướng dẫn cài đặt & Khởi chạy

### Yêu cầu hệ thống
- Python **3.11** trở lên
- `ffmpeg` (hệ thống tự dùng `ffmpeg` trong `PATH`, `FFMPEG_BIN` trong `.env`, hoặc `imageio-ffmpeg` đi kèm)

### Bước 1: Tạo môi trường ảo, cấu hình `.env` và cài thư viện

#### Windows PowerShell
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
copy .env.example .env
pip install -r requirements.txt
```

#### macOS / Linux Terminal
```bash
python3 -m venv venv
source venv/bin/activate
cp .env.example .env
pip install -r requirements.txt
```

> Lưu ý: Để chạy giao diện Web quản lý nhẹ trên Cloud (không cần AI/FFmpeg nặng), cài `pip install -r requirements-web.txt`.

### Bước 2: Cấu hình `.env` quan trọng
- `ANTHROPIC_API_KEY`: API Key Claude (nếu chưa có, hệ thống tự fallback sang Heuristic Planner).
- `USE_GPU`: `auto` (tự nhận `h264_nvenc` / `h264_videotoolbox` / `h264_qsv` / `h264_amf`, fallback CPU `libx264`), hoặc `false` để ép CPU.
- `AUTO_EXPORT_DIR`: Đường dẫn thư mục trên máy tính nhận video thành phẩm `.mp4` + `.qc_report.json`.

### Bước 3: Khởi động Web Studio & API Docs
```powershell
python main.py
```
- **VideoAI Studio (FE):** `http://127.0.0.1:8000`
- **Swagger API Docs (BE):** `http://127.0.0.1:8000/docs`

### Bước 4: Cấu hình Claude Code MCP Server
Thêm cấu hình sau vào file MCP config của Claude Code (`claude_desktop_config.json` hoặc `.mcp.json`):
```json
{
  "mcpServers": {
    "video-ai-editor": {
      "command": "python",
      "args": ["-m", "claude_integration.mcp_server"],
      "cwd": "D:/Project/AutomatedVideoEditingSystem"
    }
  }
}
```

### Bước 5: Chạy toàn bộ kiểm thử tự động
```powershell
pytest tests -v
```

---

## 4. Quy trình sử dụng nhanh (One-Click & Batch)

1. **Học phong cách 1 lần:** Chọn video mẫu -> Tab **Phong cách** -> **Học Style từ Video đang chọn** để lưu bộ Profile 5 file JSON.
2. **Dựng video mới (One-Click Edit):** Chọn video mới trong `input/` -> chọn Profile & tỷ lệ (`9:16`, `16:9`, `1:1`) -> nhấn **One-Click Edit** để tự động phân tích, lập plan Hook–Main–Ending, render đa lớp (phụ đề ASS highlight, BGM ducking, color grading, B-roll, chuyển cảnh), kiểm tra QC 8 điểm + Safe Auto-Fix và tự lưu `.mp4` + `.qc_report.json` về thư mục máy tính.
3. **Xử lý hàng loạt (Batch + Checkpoint):** Mở tab **Batch** -> nhấn **Chạy Batch toàn bộ Input**. Nếu gián đoạn, nhấn **Resume** để tiếp tục từ bước chưa hoàn tất mà không chạy lại Whisper/Claude.

---

## 5. Xử lý sự cố thường gặp

- **Thiếu FFmpeg / FFprobe:** Đặt `FFMPEG_BIN` trong `.env` hoặc cài `imageio-ffmpeg` (hệ thống dùng PyAV tự động khi không có `ffprobe`).
- **Lỗi font phụ đề ASS:** Đặt file `.ttf`/`.otf` vào `assets/fonts/`; `SubtitleEngine` sẽ tự truyền `fontsdir` vào FFmpeg.
- **Audio bị clipping hoặc Subtitle tràn khung:** Bật **Safe Auto-Fix** (`auto_repair=True`) để tự giảm BGM `-3 dB` + bật `alimiter` hoặc giảm `font_scale` 10%.
