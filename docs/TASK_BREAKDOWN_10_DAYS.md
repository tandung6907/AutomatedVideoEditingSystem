# KẾ HOẠCH PHÂN CHIA TASK TRONG 10 NGÀY
## Dự án: AI-Powered Automated Video Editing System (`video_ai_editor`)

> **Mục tiêu:** Hoàn thành sản phẩm thương mại thực tế từ Phase 1 đến Phase 8 trong 10 ngày, đảm bảo đủ các tính năng One-Time Style Learning, Automated Editing Engine, Claude Code + MCP Integration, Quality Control, Giao diện Web FE ↔ BE và Tự động lưu video đầu ra về thư mục định sẵn trên máy tính.

---

## Tổng quan lộ trình 10 ngày

| Ngày | Trọng tâm công việc | Phase theo Master Prompt | Trạng thái |
| :--- | :--- | :--- | :--- |
| **Ngày 1** | Kiến trúc hệ thống, cấu trúc thư mục, Schemas, FE ↔ BE & cấu hình Auto-Export | Phase 1: Thiết kế kiến trúc | [ ] |
| **Ngày 2** | Video Analysis Engine (Phần 1): FFprobe, PySceneDetect, OpenCV Visual & Camera Motion | Phase 2: Video Analysis Engine | [ ] |
| **Ngày 3** | Video Analysis Engine (Phần 2): Whisper ASR, Audio/Ducking/Beat & Subtitle Analysis | Phase 2: Video Analysis Engine | [ ] |
| **Ngày 4** | One-Time Style Learning Engine, 5-File Editing Profile & Persistent Memory | Phase 3 & 4: Style Learning & Memory | [ ] |
| **Ngày 5** | Editing Planner (Claude API + Pydantic) & Cắt cảnh, Xóa khoảng lặng, Hook, Multi-Ratio | Phase 5: Automated Editing Engine | [ ] |
| **Ngày 6** | Subtitle Engine, Audio Engine (BGM/SFX/Ducking/Beat), Transition & Color Grading + B-roll | Phase 5: Automated Editing Engine | [ ] |
| **Ngày 7** | FFmpeg Render Pipeline hoàn chỉnh, GPU/CPU Fallback, Batch/Resume & Auto-Export về máy | Phase 5 + Auto-Export | [ ] |
| **Ngày 8** | Tích hợp Claude Code (`CLAUDE.md`, `claude_client.py`, MCP Server & Auto-Repair) | Phase 6: Claude Code & MCP | [ ] |
| **Ngày 9** | Quality Control Engine, Preview Mode, Backup/Rollback & Nối full tính năng lên Web UI | Phase 7: Quality Control Engine | [ ] |
| **Ngày 10** | Testing toàn diện (Unit/Integration/E2E), Tối ưu hiệu năng 4K/Long video & Nghiệm thu | Phase 8: Testing & Optimization | [ ] |

---

## Chi tiết Checklist từng ngày

### NGÀY 1: Khởi tạo Kiến trúc, Môi trường, Schemas & Kết nối FE ↔ BE
**Mục tiêu:** Dựng xong khung dự án chuẩn modular, Pydantic schemas, cơ chế cấu hình đường dẫn lưu file trên máy tính và kết nối thông suốt giữa Frontend (`index.html` + `app.js`) với Backend (`FastAPI`).

- [ ] **D1-T1** *(1.0h)*: Thiết lập môi trường Python 3.11+, cài đặt `ffmpeg`/`ffprobe` vào PATH, tạo `.env` từ `.env.example` và cài bộ thư viện nền (`fastapi`, `uvicorn`, `pydantic`, `python-dotenv`, `pytest`, `httpx`).
- [ ] **D1-T2** *(1.5h)*: Hoàn thiện cấu trúc thư mục dự án (`config/`, `core/`, `claude_integration/`, `profiles/`, `input/`, `output/`, `assets/`, `memory/`, `templates/`, `api/`, `frontend/`, `tests/`).
- [ ] **D1-T3** *(1.5h)*: Xây dựng `config/settings.py` và `core/schemas.py` định nghĩa đầy đủ Pydantic models cho Editing Profile, Editing Plan, Quality Report và Export Config.
- [ ] **D1-T4** *(1.5h)*: Xây dựng `core/export_manager.py` hỗ trợ cấu hình, kiểm tra quyền ghi và lưu file atomic vào thư mục định sẵn trên máy tính.
- [ ] **D1-T5** *(2.0h)*: Hoàn thiện `api/server.py` (CORS, `/api/health`, `/api/ping`, `/api/profiles`, `/api/config/export-dir`, `/api/export/test`) và giao diện `frontend/index.html` + `app.js` hiển thị trạng thái kết nối FE ↔ BE trực quan.
- [ ] **D1-T6** *(0.5h)*: Viết và chạy `pytest tests/test_fe_be_connection.py` kiểm chứng kết nối JS ↔ Python.

> **Tiêu chí hoàn thành Ngày 1:** Chạy `python main.py`, mở `http://127.0.0.1:8000` thấy trạng thái "Backend Connected", gửi Ping thành công và test ghi file vào thư mục máy tính hoạt động.

---

### NGÀY 2: Video Analysis Engine — Visual & Scene Detection
**Mục tiêu:** Trích xuất chính xác các thông số hình ảnh, chuyển cảnh và chuyển động camera từ video mẫu/input bằng FFprobe, PySceneDetect và OpenCV.

- [ ] **D2-T1** *(1.5h)*: Viết wrapper `ffprobe` trong `core/video_analyzer.py` lấy metadata kỹ thuật (resolution, FPS, codec, bitrate, duration, pixel format, audio stream info).
- [ ] **D2-T2** *(2.0h)*: Tích hợp `PySceneDetect` (ContentDetector & AdaptiveDetector) phát hiện các mốc cắt cảnh, tính tổng số cảnh, độ dài trung bình mỗi cảnh (`avg_shot_duration`), min/max shot length và nhịp độ cắt (`cuts_per_minute`).
- [ ] **D2-T3** *(2.0h)*: Xây dựng bộ phân tích màu sắc & ánh sáng bằng OpenCV (lấy mẫu frame tối ưu RAM): tính Brightness, Contrast, Saturation trung bình, độ lệch chuẩn và bảng màu chủ đạo (dominant colors).
- [ ] **D2-T4** *(2.0h)*: Xây dựng thuật toán ước lượng chuyển động camera & hiệu ứng Zoom In / Zoom Out (Optical Flow / feature scale tracking giữa các frame liên tiếp) và nhận diện tỷ lệ crop/aspect ratio.
- [ ] **D2-T5** *(0.5h)*: Viết unit tests (`tests/test_video_analyzer_visual.py`) với video mẫu ngắn tạo bằng FFmpeg testsrc.

> **Tiêu chí hoàn thành Ngày 2:** `analyze_visual()` chạy trên 1 video MP4 thực tế và trả về JSON đầy đủ thông số scene cuts, brightness/contrast/saturation và camera motion.

---

### NGÀY 3: Video Analysis Engine — Audio & Subtitle Analysis
**Mục tiêu:** Hoàn thiện nửa còn lại của `video_analyzer.py` cho âm thanh, giọng nói (ASR) và phân tích đặc trưng phụ đề.

- [ ] **D3-T1** *(2.0h)*: Tích hợp `faster-whisper` (hoặc `openai-whisper`) chạy ASR hỗ trợ GPU/CPU fallback, trích xuất transcript kèm word-level timestamps và phát hiện các đoạn khoảng lặng (silence intervals).
- [ ] **D3-T2** *(2.0h)*: Xây dựng bộ phân tích âm thanh (`librosa` / `ffmpeg loudnorm` / `pydub` hoặc `numpy`): đo loudness LUFS, ước lượng nhịp beat (BPM & beat timestamps), phát hiện audio ducking (tương quan năng lượng nền khi có/không có voice) và fade in/out.
- [ ] **D3-T3** *(2.0h)*: Xây dựng bộ phân tích phụ đề (Subtitle Region Analysis): kiểm tra subtitle stream nhúng (nếu có) hoặc quét vùng text trên frame mẫu để ước lượng vị trí (top/middle/bottom), màu sắc nổi bật, tần suất xuất hiện và tốc độ từ/giây.
- [ ] **D3-T4** *(1.5h)*: Hợp nhất 4 nhóm kết quả (Visual, Editing, Audio, Subtitle) vào một `VideoAnalysisResult` chuẩn Pydantic và lưu log cấu trúc.
- [ ] **D3-T5** *(0.5h)*: Viết unit tests (`tests/test_video_analyzer_audio.py`) kiểm tra phát hiện silence, beat và xuất JSON hoàn chỉnh.

> **Tiêu chí hoàn thành Ngày 3:** Gọi `VideoAnalyzer().analyze(sample_video_path)` xuất ra file JSON phân tích đủ 4 phần A, B, C, D đúng theo SRS.

---

### NGÀY 4: One-Time Style Learning & Editing Profile + Persistent Memory
**Mục tiêu:** Xây dựng bộ não học phong cách 1 lần (`style_learner.py`), tách biệt hoàn toàn *quy tắc dựng* khỏi *nội dung video mẫu*, và hệ thống lưu trữ bền vững (`profiles/` + `memory/`).

- [ ] **D4-T1** *(2.0h)*: Thiết kế system prompt chuyên sâu cho Claude API trong `core/style_learner.py` ép buộc mô hình chỉ trích xuất *reusable editing rules* và loại bỏ mọi nội dung cụ thể của video mẫu (lời thoại, tên riêng, file cứng).
- [ ] **D4-T2** *(2.0h)*: Implement hàm phân rã kết quả học phong cách thành 5 file JSON độc lập trong `profiles/<profile_name>/` (`profile.json`, `subtitle_rules.json`, `transition_rules.json`, `color_grading.json`, `audio_rules.json`) và validate bằng Pydantic.
- [ ] **D4-T3** *(1.5h)*: Implement cơ chế quản lý Profile: liệt kê, tải lại sau restart không cần video mẫu, kiểm tra tính toàn vẹn, backup trước khi cập nhật đè và hỗ trợ xuất/nhập YAML.
- [ ] **D4-T4** *(2.0h)*: Xây dựng `memory/memory_store.py` (Persistent Memory) lưu quy tắc tinh chỉnh từ phản hồi người dùng, lịch sử dựng thành công và ánh xạ asset gợi ý (`assets/bgm`, `assets/sfx`, `assets/broll`).
- [ ] **D4-T5** *(0.5h)*: Viết integration test (`tests/test_style_learner.py`): phân tích -> lưu profile -> xóa tham chiếu video mẫu -> tải lại profile thành công.

> **Tiêu chí hoàn thành Ngày 4:** Học xong 1 video mẫu thành 1 bộ Profile 5 file; khởi động lại Python vẫn nạp được Profile ngay lập tức và áp dụng được mà không cần video mẫu.

---

### NGÀY 5: Automated Editing Engine (Phần 1) — Editing Planner, Cắt cảnh & Multi-Ratio
**Mục tiêu:** Kết nối Editing Profile với nội dung thực tế của video đầu vào để lập `EditingPlan` thông minh và thực thi các thao tác cắt, xóa khoảng lặng, tạo Hook và reframe tỷ lệ.

- [ ] **D5-T1** *(2.5h)*: Xây dựng `core/editing_planner.py`: nạp Editing Profile + kết quả phân tích video đầu vào mới (transcript + scenes + audio) -> gọi Claude API tạo `EditingPlan` (JSON strict validate bởi Pydantic).
- [ ] **D5-T2** *(1.5h)*: Đảm bảo logic quyết định thích ứng (adaptive rules): không cắt giữa từ khóa quan trọng, không spam hiệu ứng ở đoạn nói chậm, lựa chọn câu nói ấn tượng nhất làm Hook mở đầu theo cấu trúc Hook–Main–Ending.
- [ ] **D5-T3** *(2.0h)*: Xây dựng phần lõi cắt ghép trong `core/video_editor.py`: cắt bỏ khoảng lặng tự nhiên (giữ padding ~80–120ms), ghép các phân đoạn theo thứ tự Hook -> Main -> Ending.
- [ ] **D5-T4** *(1.5h)*: Implement Auto Zoom & Smart Reframe cho 3 tỷ lệ `9:16` (1080x1920), `16:9` (1920x1080) và `1:1` (1080x1080) sử dụng OpenCV face/subject centering kết hợp FFmpeg `crop`/`scale`.
- [ ] **D5-T5** *(0.5h)*: Viết unit tests cho `EditingPlanner` và thuật toán tính timeline cắt không bị overlap/mất tiếng.

> **Tiêu chí hoàn thành Ngày 5:** Đưa 1 video đầu vào + Profile -> sinh `EditingPlan` hợp lệ và cắt ghép ra video thô đúng tỷ lệ `9:16` / `16:9` / `1:1` có Hook và đã loại bỏ khoảng lặng.

---

### NGÀY 6: Automated Editing Engine (Phần 2) — Subtitle, Audio, Transition, Color & B-roll
**Mục tiêu:** Hiện thực hóa toàn bộ các engine xử lý lớp (phụ đề động, âm thanh/ducking, chuyển cảnh, màu sắc và B-roll).

- [ ] **D6-T1** *(2.0h)*: Xây dựng `core/subtitle_engine.py`: tạo file `.ass` nâng cao từ word-level timestamps + `subtitle_rules.json` (tự chia dòng, tô màu highlight từ khóa theo `EditingPlan`, hiệu ứng pop-in/karaoke, căn đúng vùng an toàn).
- [ ] **D6-T2** *(2.0h)*: Xây dựng `core/audio_engine.py`: nạp BGM từ `assets/bgm/` và SFX từ `assets/sfx/`, thực hiện Audio Ducking mượt mà (FFmpeg `sidechaincompress` hoặc envelope filter), Fade In/Out, chuẩn hóa âm lượng Voice và căn nhịp cắt theo beat.
- [ ] **D6-T3** *(1.5h)*: Xây dựng `core/transition_engine.py`: tạo FFmpeg `xfade` transitions, zoom punch keyframes, whip-pan/flash chuyển cảnh đúng theo `transition_rules.json` và nhịp độ thực tế.
- [ ] **D6-T4** *(2.0h)*: Implement Color Grading (`eq`, `curves`, `lut3d` theo `color_grading.json`) và chèn B-roll overlay từ `assets/broll/` tại các timestamp trong `EditingPlan` (giữ nguyên mạch âm thanh giọng nói).
- [ ] **D6-T5** *(0.5h)*: Viết tests kiểm tra sinh file `.ass`, filtergraph FFmpeg cho audio ducking và color grading không lỗi cú pháp.

> **Tiêu chí hoàn thành Ngày 6:** Từng engine (`subtitle`, `audio`, `transition`, `color`) chạy độc lập thành công và tạo filtergraph hợp lệ.

---

### NGÀY 7: Full Render Pipeline, GPU/CPU Fallback, Batch/Resume & Auto-Export
**Mục tiêu:** Ghép toàn bộ các engine thành quy trình render FFmpeg hoàn chỉnh, tối ưu phần cứng, hỗ trợ chạy hàng loạt có phục hồi khi gián đoạn và tự động lưu ra thư mục máy tính.

- [ ] **D7-T1** *(2.5h)*: Hợp nhất pipeline trong `core/video_editor.py`: dựng filtergraph tổng hợp (video cuts + reframe + color + B-roll + transitions + ASS subtitles + mixed/ducked audio) để hạn chế số lần re-encode trung gian.
- [ ] **D7-T2** *(1.5h)*: Implement phát hiện phần cứng tự động (NVIDIA `h264_nvenc`, macOS `h264_videotoolbox`, fallback CPU `libx264`), hỗ trợ tùy chọn `USE_GPU` trong `.env`.
- [ ] **D7-T3** *(2.0h)*: Xây dựng Batch Processor & Checkpoint/Resume (`core/job_manager.py`): quét toàn bộ video trong `input/`, lưu trạng thái từng bước vào `memory/jobs/`, cho phép tiếp tục job bị ngắt mà không chạy lại từ đầu.
- [ ] **D7-T4** *(1.5h)*: Tích hợp `core/export_manager.py` vào cuối pipeline render: tự động lưu video hoàn chỉnh + file `.qc_report.json` về thư mục đã cấu hình trên máy tính bằng ghi atomic và quy tắc chống ghi đè.
- [ ] **D7-T5** *(0.5h)*: Chạy thử nghiệm end-to-end 1 batch gồm 2 video mẫu ngắn, xác nhận file đầu ra tự động xuất hiện đúng thư mục máy tính.

> **Tiêu chí hoàn thành Ngày 7:** Một lệnh duy nhất (hoặc 1 click) xử lý xong video từ `input/` và tự động lưu thành phẩm `.mp4` vào thư mục định sẵn trên máy tính.

---

### NGÀY 8: Tích hợp Claude Code, MCP Server & Cơ chế Auto-Repair
**Mục tiêu:** Biến Claude Code thành trung tâm điều phối thông minh qua `CLAUDE.md`, `claude_client.py` và `mcp_server.py`.

- [ ] **D8-T1** *(2.0h)*: Hoàn thiện `claude_integration/claude_client.py` chuẩn hóa retry, structured JSON output parsing, bảo vệ API key và theo dõi usage/latency.
- [ ] **D8-T2** *(3.0h)*: Xây dựng đầy đủ `claude_integration/mcp_server.py` (sử dụng Python `mcp` SDK) expose các MCP tools: phân tích video, học profile, nạp profile, lập `EditingPlan`, render preview/final, chạy QC và cấu hình thư mục Auto-Export.
- [ ] **D8-T3** *(1.5h)*: Cập nhật `CLAUDE.md` chi tiết với playbook vận hành cho Claude Code: cách chọn profile, cách đọc `memory/`, cách xử lý lỗi phổ biến và quy tắc không tự ý sửa file gốc.
- [ ] **D8-T4** *(1.0h)*: Implement vòng lặp tự kiểm tra và sửa lỗi an toàn (Safe Auto-Fix loop): ví dụ tự điều chỉnh kích thước font nếu subtitle tràn khung hình, tự giảm gain nếu audio bị clipping.
- [ ] **D8-T5** *(0.5h)*: Viết unit tests cho MCP tool handlers (`tests/test_mcp_server.py`).

> **Tiêu chí hoàn thành Ngày 8:** Claude Code có thể kết nối MCP Server, liệt kê profile, lên `EditingPlan`, gọi render và nhận kết quả hoàn toàn qua ngôn ngữ tự nhiên.

---

### NGÀY 9: Quality Control Engine, Preview, Backup/Rollback & Full Web UI
**Mục tiêu:** Đảm bảo chất lượng video đầu ra chuẩn thương mại với `quality_control.py` và hoàn thiện giao diện Web Dashboard kết nối đầy đủ FE ↔ BE.

- [ ] **D9-T1** *(2.5h)*: Xây dựng `core/quality_control.py` kiểm tra đủ 8 hạng mục: độ phân giải, FPS, độ to/clipping âm thanh, sự tồn tại & định dạng subtitle, phát hiện frame hỏng/đen bất thường, kiểm tra chuyển cảnh lỗi, độ lệch đồng bộ voice–subtitle (`<= 150ms`) và tỷ lệ giữ lại nội dung chính.
- [ ] **D9-T2** *(1.5h)*: Implement Preview Mode (render nhanh bản xem trước 480p/720p trước khi xuất Final) và cơ chế Backup/Rollback khi cập nhật profile hoặc xử lý file.
- [ ] **D9-T3** *(2.5h)*: Nâng cấp FastAPI (`api/server.py`) và Frontend (`frontend/index.html`, `app.js`) bổ sung API & UI cho: kích hoạt học style từ video mẫu, chạy One-Click Edit với Profile đã chọn, xem tiến độ job, xem báo cáo QC và mở/kiểm tra file tại thư mục Auto-Export trên máy.
- [ ] **D9-T4** *(1.0h)*: Kiểm tra xử lý ngoại lệ trên Web UI (hiển thị thông báo lỗi rõ ràng khi thiếu FFmpeg, sai đường dẫn máy tính hoặc thiếu API key).
- [ ] **D9-T5** *(0.5h)*: Viết unit tests cho `quality_control.py` (test case pass và test case cố tình tạo lỗi âm thanh/độ phân giải/lệch sync).

> **Tiêu chí hoàn thành Ngày 9:** Mọi video render xong đều có bảng điểm `QualityReport` chính xác, có Preview mode và hiển thị trực quan trên Web UI.

---

### NGÀY 10: Testing tổng thể, Tối ưu hiệu năng & Tài liệu bàn giao
**Mục tiêu:** Kiểm thử E2E trên dữ liệu thực tế, tối ưu hiệu năng video dài/độ phân giải cao, rà soát toàn bộ Acceptance Criteria và hoàn thiện tài liệu cài đặt Windows/macOS.

- [ ] **D10-T1** *(2.0h)*: Chạy toàn bộ bộ test (`pytest -v`), kiểm tra coverage và sửa triệt để các lỗi phát sinh hoặc cảnh báo type hints (`mypy`/`ruff`).
- [ ] **D10-T2** *(2.0h)*: Benchmark và tối ưu hiệu năng cho video dài (> 15–30 phút) và độ phân giải 1080p/4K (kiểm tra mức dùng RAM, tối ưu frame sampling rate của OpenCV, dọn dẹp file tạm sau render).
- [ ] **D10-T3** *(2.0h)*: Thực hiện kiểm thử nghiệm thu E2E (End-to-End Acceptance Test):
  1. Video mẫu A -> Học 1 lần -> Tạo Profile X.
  2. Khởi động lại toàn bộ server/app (không dùng lại video mẫu A).
  3. Đưa video mới B vào `input/` -> Chọn Profile X -> Render -> Kiểm tra QC Pass -> Xác nhận file `.mp4` tự động xuất hiện trong thư mục đích trên máy tính.
- [ ] **D10-T4** *(1.5h)*: Hoàn thiện `README.md` (hướng dẫn cài đặt chi tiết từng bước cho Windows PowerShell và macOS Terminal, cấu hình Claude Code MCP, xử lý sự cố thường gặp) và kiểm tra lại `SRS.md`.
- [ ] **D10-T5** *(0.5h)*: Đánh dấu hoàn tất bảng tiêu chuẩn nghiệm thu bên dưới và chuẩn bị bàn giao.

> **Tiêu chí hoàn thành Ngày 10:** Tất cả unit/integration/E2E tests xanh 100%, không còn file tạm rác, tài liệu đầy đủ và đạt mọi tiêu chuẩn nghiệm thu.

---

## Bảng kiểm tra tiêu chuẩn nghiệm thu cuối dự án (Final Acceptance Checklist)

- [ ] Phân tích được video mẫu và sinh bộ Editing Profile 5 file tách biệt khỏi nội dung video mẫu.
- [ ] Khởi động lại hệ thống, nạp lại Profile thành công mà không cần phân tích lại video mẫu.
- [ ] Dùng Profile đã lưu để dựng video mới khác hoàn toàn video mẫu với Python + FFmpeg.
- [ ] Điều khiển được quy trình qua Claude Code (`CLAUDE.md` + MCP Server).
- [ ] Render được video đầu ra hoàn chỉnh (cắt cảnh, xóa lặng, subtitle sync, audio ducking, color grading, reframe).
- [ ] Có báo cáo Quality Control, bản Preview và cơ chế Backup/Rollback không ghi đè file gốc.
- [ ] Tự động lưu video đầu ra + báo cáo QC về thư mục định sẵn trên máy tính (Windows/macOS).
- [ ] Giao diện Web FE (`index.html`) kết nối mượt mà với Python BE (`FastAPI`) và kiểm thử được toàn bộ trạng thái.

---

## Ghi chú quản lý rủi ro (Risk & Buffer)
- **Thiếu GPU hoặc video 4K nặng:** Luôn ưu tiên test với preset `veryfast`/`medium` trên CPU và tách hàm benchmark sớm ở Ngày 7 thay vì đợi đến Ngày 10.
- **Độ lệch font chữ khi render subtitle ASS trên Windows/macOS:** Đóng gói sẵn font chuẩn trong `assets/fonts/` và truyền tham số `fontsdir` trực tiếp vào FFmpeg filter.
- **Mất kết nối API hoặc hết hạn mức Claude API giữa chừng:** Bắt buộc lưu checkpoint sau bước phân tích Whisper và lưu cache `EditingPlan` trước khi vào bước render FFmpeg.
