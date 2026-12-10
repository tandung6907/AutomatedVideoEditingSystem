<<<<<<< HEAD
# AI-Powered Automated Video Editing System (`video_ai_editor`)

Hệ thống tự động hóa dựng video chuyên nghiệp bằng **Python 3.11+**, **FFmpeg**, **OpenCV**, **Whisper**, **FastAPI** và tích hợp **Claude Code / Claude API (MCP)** với cơ chế **One-Time Style Learning** và **tự động lưu video đầu ra về thư mục định sẵn trên máy tính**.

---

## 1. Tài liệu dự án

- **Đặc tả yêu cầu phần mềm (SRS):** [docs/SRS.md](./docs/SRS.md)
- **Kế hoạch phân task 10 ngày (Checklist):** [docs/TASK_BREAKDOWN_10_DAYS.md](./docs/TASK_BREAKDOWN_10_DAYS.md)
- **Hướng dẫn vận hành Claude Code:** [CLAUDE.md](./CLAUDE.md)

---

## 2. Cấu trúc thư mục

- `api/` — FastAPI Backend & REST endpoints kết nối Frontend.
- `frontend/` — Web Dashboard (`index.html`, `styles.css`, `app.js`) hiển thị trạng thái kết nối FE ↔ BE, cấu hình thư mục lưu video trên máy tính và quản lý Editing Profiles.
- `core/` — Các module xử lý video, phân tích, học phong cách, lập kế hoạch, phụ đề, âm thanh, chuyển cảnh, QC và tự động lưu file (`export_manager.py`).
- `claude_integration/` — Tích hợp Claude API và MCP Server cho Claude Code.
- `profiles/` — Các Editing Profile đã học (mặc định có sẵn `sample_viral_tiktok/` để kiểm thử).
- `input/`, `output/`, `assets/`, `memory/`, `templates/`, `tests/`.

---

## 3. Hướng dẫn cài đặt & Chạy kết nối FE ↔ BE

### Yêu cầu hệ thống
- Python **3.11** trở lên
- `ffmpeg` và `ffprobe` (khuyến nghị cài đặt và thêm vào `PATH` cho các phase render video)

### Bước 1: Tạo môi trường & cấu hình `.env`
Từ thư mục gốc dự án (`AutomatedVideoEditingSystem`):

```powershell
# Windows PowerShell
copy .env.example .env
pip install -r requirements.txt
```

```bash
# macOS / Linux
cp .env.example .env
pip install -r requirements.txt
```

> Lưu ý: Để chạy ngay giao diện Web FE ↔ BE và kiểm tra kết nối, chỉ cần `fastapi`, `uvicorn`, `pydantic`, `pydantic-settings`, `python-dotenv`, `PyYAML`, `httpx`, `pytest`. Các thư viện AI/Video nặng (`torch`, `faster-whisper`, `opencv-python`, `moviepy`, `scenedetect`) phục vụ cho Phase 2–7.

### Bước 2: Khởi động Backend & Mở Web UI
```powershell
python main.py
```
Sau khi server chạy, mở trình duyệt tại:
- **Web Dashboard (FE):** `http://127.0.0.1:8000`
- **Swagger API Docs (BE):** `http://127.0.0.1:8000/docs`

### Bước 3: Chạy kiểm thử tự động
```powershell
pytest tests/test_fe_be_connection.py -v
```

---

## 4. Tính năng Tự động lưu video về máy tính (Auto-Export)

1. Trên Web Dashboard, nhập đường dẫn thư mục trên máy tính bạn muốn tự động nhận video hoàn chỉnh (ví dụ: `D:\Videos\AI_Edited` hoặc `/Users/you/Movies/AI_Edited`).
2. Nhấn **Lưu đường dẫn** — Backend sẽ kiểm tra quyền ghi, tạo thư mục nếu chưa có và lưu cấu hình vào `config/runtime_config.json`.
3. Nhấn **Test lưu file vào máy** để xác nhận Python Backend ghi file thành công trực tiếp vào thư mục đích.
=======
# AutomatedVideoEditingSystem
>>>>>>> 8a499b8a26b14184e1ef510839b97ee1388408da
