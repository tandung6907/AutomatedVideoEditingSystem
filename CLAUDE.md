# CLAUDE.md — Hướng dẫn vận hành hệ thống `video_ai_editor`

Đây là tài liệu hướng dẫn trung tâm dành cho **Claude Code** khi vận hành, phát triển hoặc tự động điều khiển hệ thống chỉnh sửa video AI (`video_ai_editor`).

---

## 1. Tổng quan kiến trúc dự án

```text
AutomatedVideoEditingSystem/
├── CLAUDE.md                 # Tài liệu vận hành cho Claude Code (file này)
├── main.py                   # Entry point khởi chạy Web Backend (FastAPI) & giao diện
├── requirements.txt          # Thư viện Python 3.11+
├── .env.example              # Mẫu biến môi trường (API keys, GPU, đường dẫn lưu máy)
├── api/server.py             # FastAPI REST API + phục vụ Web Dashboard FE
├── frontend/                 # Giao diện Web (index.html, styles.css, app.js)
├── config/settings.py        # Quản lý cấu hình & runtime_config.json
├── core/
│   ├── schemas.py            # Pydantic models (EditingProfile, EditingPlan, QCReport...)
│   ├── video_analyzer.py     # Phân tích Visual, Editing, Audio, Subtitle
│   ├── style_learner.py      # One-Time Style Learning -> 5-file Editing Profile
│   ├── editing_planner.py    # Lập EditingPlan từ Profile + nội dung video mới
│   ├── video_editor.py       # Pipeline dựng video bằng FFmpeg / MoviePy / OpenCV
│   ├── subtitle_engine.py    # ASR + tạo phụ đề đồng bộ giọng nói (.ass/.srt)
│   ├── audio_engine.py       # BGM, SFX, Audio Ducking, Fade, Beat Sync
│   ├── transition_engine.py  # Chuyển cảnh, zoom, camera motion
│   ├── quality_control.py    # Kiểm tra chất lượng, Preview, Backup/Rollback
│   └── export_manager.py     # Tự động lưu video đầu ra về thư mục máy tính (atomic)
├── claude_integration/
│   ├── claude_client.py      # Giao tiếp chuẩn hóa với Claude API
│   └── mcp_server.py         # MCP Server expose các tools cho Claude Code
├── profiles/                 # Nơi lưu các Editing Profile tái sử dụng
├── input/                    # Thư mục đặt video đầu vào cần dựng
├── output/                   # Thư mục output mặc định nội bộ
├── assets/                   # BGM, SFX, Fonts, B-roll
├── memory/                   # Persistent Memory (preferences, job checkpoints)
├── templates/                # Mẫu prompt / preset cấu hình
├── docs/                     # SRS.md & TASK_BREAKDOWN_10_DAYS.md
└── tests/                    # Unit & Integration tests (pytest)
```

---

## 2. Nguyên tắc vận hành bắt buộc

1. **Tách biệt Style Rules và Sample Content:**
   - Khi học từ video mẫu, **tuyệt đối không** lưu lời thoại, nội dung cụ thể hay tên file cứng của video mẫu vào `profiles/<name>/`.
   - Chỉ lưu các quy tắc có thể tái sử dụng (nhịp cắt, thông số màu, quy tắc subtitle, ngưỡng ducking, cấu trúc Hook/Main/Ending).
2. **One-Time Learning:**
   - Nếu `profiles/<profile_name>/` đã tồn tại, hãy nạp trực tiếp từ đĩa qua `style_learner.load_profile()`.
   - **Không** phân tích lại video mẫu ở những lần edit sau, trừ khi người dùng yêu cầu cập nhật profile rõ ràng.
3. **Không tự động ghi đè file gốc:**
   - Không bao giờ sửa trực tiếp hoặc xóa file trong `input/`.
   - Luôn tạo bản sao lưu trước khi ghi đè profile và dùng `export_manager.py` để ghi file đầu ra theo cơ chế atomic + chống trùng tên.
4. **Bảo mật API Keys:**
   - Không đọc/in `ANTHROPIC_API_KEY` ra log hoặc trả về qua HTTP response.
5. **Tự động lưu về thư mục máy tính:**
   - Sau khi render và vượt qua Quality Control, luôn gọi `export_manager` để lưu thành phẩm vào thư mục đích đã cấu hình (`AUTO_EXPORT_DIR` trong `.env` hoặc `config/runtime_config.json`).

---

## 3. Lệnh chạy nhanh

- **Khởi chạy Web Dashboard (FE + BE):**
  ```bash
  python main.py
  ```
  Truy cập: `http://127.0.0.1:8000` (API Docs: `http://127.0.0.1:8000/docs`).

- **Chạy kiểm thử:**
  ```bash
  pytest tests -v
  ```

- **Chạy MCP Server cho Claude Code:**
  ```bash
  python -m claude_integration.mcp_server
  ```

---

## 4. Quy trình xử lý lỗi an toàn (Safe Auto-Fix)

Khi `quality_control.py` phát hiện lỗi không nghiêm trọng:
- **Subtitle tràn lề / chồng lấn:** Giảm `font_size` 10% hoặc siết `max_words_per_line` trong `EditingPlan` rồi render lại.
- **Âm thanh bị clipping (> 0 dBFS):** Giảm `bgm_volume_db` thêm -3 dB và bật limiter trong `audio_engine.py`.
- **Lệch đồng bộ Voice–Subtitle (> 150ms):** Căn chỉnh lại offset trong `subtitle_engine.py` theo word timestamps.
- Nếu thất bại quá 2 lần hoặc lỗi phần cứng/thiếu FFmpeg, dừng pipeline, giữ nguyên file backup và báo cáo chi tiết cho người dùng.
