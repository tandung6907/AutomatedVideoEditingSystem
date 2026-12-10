# ĐẶC TẢ YÊU CẦU PHẦN MỀM (SRS)
## Hệ thống Tự động hóa Chỉnh sửa Video AI (`video_ai_editor`)

**Phiên bản:** 1.0.0  
**Ngày lập:** 2026-12-10  
**Trạng thái:** Baseline Specification  
**Công nghệ lõi:** Python 3.11+, FFmpeg, OpenCV, MoviePy, PySceneDetect, Whisper/Faster-Whisper, PyTorch, Pydantic, Claude API & Claude Code (MCP), FastAPI + Vanilla JS/HTML/CSS

---

## 1. Giới thiệu

### 1.1 Mục đích tài liệu
Tài liệu này mô tả đầy đủ các yêu cầu chức năng, yêu cầu phi chức năng, kiến trúc kỹ thuật, mô hình dữ liệu, giao diện API/MCP và tiêu chuẩn nghiệm thu cho sản phẩm **AI-Powered Automated Video Editing System (`video_ai_editor`)**. Tài liệu đóng vai trò chuẩn tham chiếu duy nhất cho quá trình phát triển trong 10 ngày, kiểm thử tự động và vận hành thông qua Claude Code hoặc giao diện Web Dashboard.

### 1.2 Phạm vi hệ thống
Hệ thống `video_ai_editor` là nền tảng tự động hóa hậu kỳ video theo mô hình **One-Time Style Learning**:
1. **Phân tích video mẫu (Sample Video Analysis):** Trích xuất toàn diện thông số kỹ thuật về hình ảnh, nhịp dựng, âm thanh và phụ đề.
2. **Học phong cách một lần (One-Time Style Learning):** Chuyển hóa các đặc trưng kỹ thuật và thẩm mỹ thành **Editing Profile** độc lập, có cấu trúc (JSON/YAML), tách biệt hoàn toàn giữa *quy tắc dựng video có thể tái sử dụng* và *nội dung cụ thể của video mẫu*.
3. **Dựng video tự động theo nội dung thực tế (Adaptive Automated Editing):** Kết hợp Editing Profile với phân tích nội dung video đầu vào mới và năng lực lập kế hoạch của Claude API (validate qua Pydantic) để dựng video hoàn chỉnh bằng Python & FFmpeg.
4. **Tích hợp điều khiển trung tâm qua Claude Code & MCP:** Cho phép vận hành bằng ngôn ngữ tự nhiên thông qua `CLAUDE.md` và MCP Server, có bộ nhớ bền vững (`memory/`) và cơ chế tự sửa lỗi an toàn.
5. **Kiểm soát chất lượng (Quality Control) & Tự động xuất file về máy tính (Auto-Export):** Kiểm tra kỹ thuật toàn diện trước/sau render, tạo bản Preview, sao lưu chống ghi đè file gốc, và tự động lưu video đầu ra vào thư mục định sẵn trên máy tính người dùng (Windows/macOS).
6. **Giao diện Web Dashboard (FE ↔ BE):** Cung cấp màn hình theo dõi kết nối Frontend–Backend, cấu hình thư mục lưu video trên máy tính, quản lý Editing Profiles và giám sát pipeline.

### 1.3 Bảng thuật ngữ & Khái niệm
| Thuật ngữ | Định nghĩa trong hệ thống |
| :--- | :--- |
| **Editing Profile** | Bộ cấu hình gồm 5 file JSON có cấu trúc (`profile.json`, `subtitle_rules.json`, `transition_rules.json`, `color_grading.json`, `audio_rules.json`) đại diện cho phong cách dựng tái sử dụng, lưu tại `profiles/<profile_name>/`. |
| **Editing Plan** | Kế hoạch dựng video cụ thể cho từng video đầu vào (timeline cắt cảnh, hiệu ứng, vị trí subtitle, ducking âm thanh, crop/reframe, B-roll), được Claude API sinh ra và kiểm tra nghiêm ngặt bằng Pydantic trước khi render. |
| **One-Time Learning** | Cơ chế phân tích video mẫu 1 lần duy nhất để sinh Editing Profile; mọi phiên làm việc sau nạp trực tiếp từ đĩa mà không cần phân tích lại video mẫu (trừ khi người dùng yêu cầu cập nhật). |
| **Content vs. Style Separation** | Nguyên tắc bắt buộc: không lưu lời thoại, khuôn mặt, chủ đề cụ thể hay asset riêng của video mẫu vào Editing Profile; chỉ lưu quy tắc dựng mang tính tổng quát (pacing, tỉ lệ zoom, ngưỡng cắt, font, vị trí, quy tắc nhạc nền). |
| **MCP (Model Context Protocol)** | Giao thức chuẩn giúp Claude Code gọi trực tiếp các hàm Python xử lý video, đọc profile, tạo kế hoạch dựng và chạy QC như các MCP Tools. |
| **ASR (Automatic Speech Recognition)** | Nhận dạng giọng nói tự động (Whisper / Faster-Whisper) kèm timestamp từng từ (word-level timestamps) để xóa khoảng lặng và căn chỉnh phụ đề. |
| **Audio Ducking** | Kỹ thuật tự động giảm âm lượng nhạc nền (BGM) khi phát hiện giọng nói (Voice-over) và phục hồi mượt mà khi kết thúc câu nói. |
| **B-roll** | Cảnh quay phụ minh họa được chèn đè lên mạch chính tại các điểm phù hợp ngữ cảnh để tăng giữ chân người xem. |
| **QC (Quality Control)** | Bộ kiểm tra tự động sau dựng: độ phân giải, FPS, độ to âm thanh, đồng bộ voice-subtitle, khung hình lỗi, chuyển cảnh bất thường và bảo toàn nội dung quan trọng. |
| **Atomic Auto-Export** | Cơ chế ghi file kết quả vào thư mục máy tính người dùng qua file tạm (`.tmp`) rồi đổi tên nguyên tử (`os.replace`), kèm quy tắc chống ghi đè để đảm bảo file đích không bao giờ bị hỏng giữa chừng. |

### 1.4 Nguyên tắc cốt lõi: Phân tách Quy tắc Dựng và Nội dung Mẫu
Hệ thống nghiêm cấm việc "học vẹt" nội dung của video mẫu:
- **Được phép trích xuất (Reusable Rules):** Nhịp cắt trung bình (ví dụ 1.8 giây/cảnh), ngưỡng nhảy zoom (+12% tại điểm nhấn), bảng màu/LUT (Contrast +15%, Saturation +10%), kiểu chữ subtitle (Montserrat Bold, 2 dòng tối đa, highlight từ khóa màu vàng), quy tắc hook 3 giây đầu, mức âm lượng BGM (-18 LUFS so với voice).
- **Không được lưu vào Profile (Sample Content):** Nội dung transcript cụ thể của video mẫu, tên nhân vật, file nhạc/B-roll cứng của riêng video mẫu (chỉ lưu *tiêu chí chọn loại* BGM/B-roll trừu tượng), hoặc timestamp tuyệt đối không co giãn theo độ dài video mới.

---

## 2. Tổng quan hệ thống

### 2.1 Bối cảnh sử dụng
Hệ thống phục vụ nhà sáng tạo nội dung (YouTube, TikTok, Reels, Shorts), đội ngũ marketing và kỹ sư AI tự động hóa cần sản xuất video hàng loạt với chất lượng nhất quán theo một phong cách chuẩn thương hiệu (brand style) hoặc phong cách viral mẫu mà không phải dựng thủ công trên Premiere/CapCut hoặc viết prompt lại từ đầu mỗi lần.

### 2.2 Tác nhân hệ thống (Actors)
1. **Người vận hành / Content Creator:** Cung cấp video mẫu (lần đầu), đặt video mới vào `input/`, chọn Editing Profile, cấu hình thư mục Auto-Export trên máy tính qua Web UI hoặc CLI, xem bản Preview và nhận video hoàn chỉnh tại thư mục đích.
2. **Claude Code Agent (AI Orchestrator):** Đọc `CLAUDE.md` và mã nguồn dự án, tương tác với người dùng bằng ngôn ngữ tự nhiên, gọi các MCP Tools hoặc Python modules, lập `EditingPlan`, đọc/cập nhật `memory/` và xử lý phục hồi lỗi an toàn.
3. **Hệ thống tệp cục bộ (Local OS Filesystem & Hardware):** Lưu trữ profile, video input/output, thư mục Auto-Export trên máy tính người dùng, tận dụng GPU (CUDA/NVENC hoặc Apple Silicon MPS/VideoToolbox) khi khả dụng.

### 2.3 Ràng buộc và Giới hạn kỹ thuật thực tế
- **Cơ chế học của Claude Code:** Claude Code không tự huấn luyện lại trọng số mô hình nền tảng (foundation model weights). "Trí nhớ" và "khả năng học" được hiện thực hóa bằng **Editing Profiles có cấu trúc (`profiles/`)**, **Persistent Memory (`memory/`)** (lịch sử quyết định, các rule tinh chỉnh theo phản hồi người dùng) và **Hướng dẫn vận hành (`CLAUDE.md`)**.
- **Phụ thuộc công cụ hệ thống:** Yêu cầu `ffmpeg` và `ffprobe` khả dụng trong `PATH` hoặc cấu hình trong `.env`.
- **Hiệu năng với video dài / 4K:** Không nạp toàn bộ frame video vào RAM cùng lúc bằng MoviePy/OpenCV; phân tích theo frame sampling và render cuối bằng FFmpeg filtergraph/streaming để tối ưu bộ nhớ.
- **Bảo mật khóa API:** `ANTHROPIC_API_KEY` chỉ đọc từ biến môi trường / `.env`, tuyệt đối không ghi vào log, file profile, hay trả về qua API Frontend.
- **Đa nền tảng:** Hỗ trợ Windows 10/11 và macOS (chuẩn hóa đường dẫn bằng `pathlib.Path`, không hardcode dấu `\` hay `/`).

---

## 3. Kiến trúc hệ thống & Luồng xử lý

### 3.1 Sơ đồ kiến trúc tổng thể

```mermaid
flowchart TD
    User["Người dùng / Creator"] --> WebUI["Web Dashboard (FE: HTML/CSS/JS)"]
    User --> ClaudeCode["Claude Code (Natural Language)"]

    WebUI <-->|"REST API (JSON / HTTP)"| FastAPI["FastAPI Backend (api/server.py)"]
    ClaudeCode <-->|"MCP Tools / CLI"| MCP["Claude Integration & MCP Server"]
    ClaudeCode --- CLAUDEMD["CLAUDE.md & Persistent Memory"]

    FastAPI --> Orchestrator["Pipeline Orchestrator & Job State"]
    MCP --> Orchestrator

    Orchestrator --> Analyzer["Video Analysis Engine (FFprobe, OpenCV, PySceneDetect, Whisper)"]
    Orchestrator --> Learner["One-Time Style Learner (Claude API -> 5-File Profile)"]
    Orchestrator --> Planner["Editing Planner (Claude API + Pydantic EditingPlan)"]
    Orchestrator --> Editor["Automated Editing Engine (FFmpeg, MoviePy, Subtitle/Audio/Transition)"]
    Orchestrator --> QC["Quality Control Engine & Preview / Backup-Rollback"]
    Orchestrator --> Export["Auto-Export Manager (Atomic Save to Local PC Folder)"]

    Learner <--> Profiles["profiles/<style_name>/*.json"]
    QC --> OutputDir["output/ & Local Auto-Export Folder"]
```

### 3.2 Luồng 1: One-Time Style Learning (Phân tích mẫu & Học phong cách 1 lần)

```mermaid
sequenceDiagram
    actor U as Người dùng
    participant C as Claude Code / Web UI
    participant VA as VideoAnalyzer
    participant SL as StyleLearner + Claude API
    participant DB as profiles/<style_name>/

    U->>C: Cung cấp video mẫu + tên phong cách
    C->>VA: Chạy phân tích Visual, Editing, Audio, Subtitle
    VA-->>C: Raw Technical Metrics (JSON)
    C->>SL: Trích xuất quy tắc tái sử dụng (tách khỏi nội dung mẫu)
    SL->>SL: Validate schema bằng Pydantic
    SL->>DB: Lưu 5 file (profile, subtitle, transition, color, audio)
    SL-->>C: Xác nhận lưu thành công + bản tóm tắt phong cách
    C-->>U: Sẵn sàng sử dụng vĩnh viễn cho các video sau
```

### 3.3 Luồng 2: One-Click Video Editing, QC & Auto-Export về máy tính

```mermaid
sequenceDiagram
    actor U as Người dùng
    participant UI as Web UI / Claude Code
    participant P as EditingPlanner (Claude + Pydantic)
    participant E as VideoEditor (FFmpeg/MoviePy)
    participant QC as QualityControl
    participant EX as ExportManager

    U->>UI: Đưa video vào input/ + chọn Profile + thư mục đích trên máy
    UI->>P: Nạp Editing Profile (không cần video mẫu) + phân tích input mới
    P-->>UI: EditingPlan hợp lệ (Pydantic validated)
    UI->>E: Thực thi cắt, xóa lặng, subtitle, audio ducking, color, B-roll, reframe
    E-->>UI: File render tạm + Preview (nếu bật)
    UI->>QC: Kiểm tra FPS, resolution, sync, corrupt frames, mất nội dung
    alt QC Fail (lỗi sửa được)
        QC-->>UI: Đề xuất safe auto-fix -> điều chỉnh thông số & render lại
    else QC Pass
        QC->>EX: Chuyển file hoàn chỉnh sang Auto-Export
        EX->>EX: Kiểm tra quyền ghi, tạo tên không trùng, ghi atomic (.tmp -> final)
        EX-->>U: Trả đường dẫn file đã lưu trên máy tính + Báo cáo QC
    end
```

---

## 4. Yêu cầu chức năng (Functional Requirements)

### FR-01: Hệ thống phân tích video (`core/video_analyzer.py`)
Hệ thống phải phân tích tự động và xuất báo cáo kỹ thuật có cấu trúc cho cả video mẫu và video đầu vào ở 4 khía cạnh:
1. **FR-01.1 — Visual Analysis:**
   - Phong cách hình ảnh tổng thể, bảng màu (dominant colors) và xu hướng Color Grading (warm/cool/cinematic/high-contrast).
   - Các chỉ số pixel trung bình & phân phối: Brightness, Contrast, Saturation (qua OpenCV HSV/LAB histogram).
   - Tốc độ chuyển cảnh, phát hiện hiệu ứng Zoom In / Zoom Out (scale optical flow / ORB keypoint scaling), Camera Movement (pan/tilt/static), Crop & Reframe, Visual Effects và Motion Graphics.
2. **FR-01.2 — Editing Analysis:**
   - Nhịp độ dựng video (cuts per minute), độ dài trung bình mỗi cảnh (`avg_shot_duration_sec`), min/max shot duration.
   - Quy tắc cắt cảnh (cut on beat, cut on speech pause, jump cut) và kiểu chuyển cảnh (hard cut, cross dissolve, whip pan, flash/glitch).
   - Cách đồng bộ hình ảnh với âm thanh, tần suất/ngữ cảnh sử dụng B-roll, cấu trúc bố cục Hook (3–5s đầu) – Main Content – Ending (CTA), và các quy tắc giữ chân người xem (pattern interrupt interval).
3. **FR-01.3 — Audio Analysis:**
   - Phát hiện tách lớp hoặc phân vùng Background Music (BGM), Sound Effects (SFX tại điểm chuyển cảnh/text), Voice-over.
   - Đo mức Audio Ducking (dB giảm của BGM khi có giọng nói), thời lượng Fade In / Fade Out, độ to chuẩn hóa (LUFS) và nhịp đồng bộ âm thanh–hình ảnh (beat onset detection).
4. **FR-01.4 — Subtitle Analysis:**
   - Xác định font chữ (hoặc nhóm font gần nhất), kích thước tương đối theo chiều cao khung hình, màu chữ, viền/nền, vị trí (top/center/bottom safe zone).
   - Kiểu animation (pop-in, karaoke word-by-word, slide), quy tắc Highlight Keywords, tốc độ hiển thị (words/sec) và cách chia dòng (max chars/words per line).

### FR-02: Hệ thống học phong cách một lần & Editing Profile (`core/style_learner.py`)
1. **FR-02.1 — One-Time Learning:** Chuyển hóa kết quả từ `FR-01` qua Claude API thành các quy tắc trừu tượng, khái quát hóa, loại bỏ hoàn toàn dữ liệu đặc thù của video mẫu.
2. **FR-02.2 — Cấu trúc lưu trữ Profile 5 file:** Mỗi phong cách lưu trong thư mục riêng `profiles/<profile_name>/` gồm:
   - `profile.json`: Metadata, version, aspect ratio mặc định, pacing, cấu trúc Hook/Main/Ending, retention rules.
   - `subtitle_rules.json`: Font, size, palette màu, safe-zone position, animation, keyword highlighting, line-breaking rules.
   - `transition_rules.json`: Loại chuyển cảnh được phép, thời lượng, ngưỡng kích hoạt zoom/whip-pan/cut.
   - `color_grading.json`: Brightness, contrast, saturation, gamma/tint/LUT config.
   - `audio_rules.json`: Target voice LUFS, BGM volume offset, ducking threshold/attack/release, SFX trigger map, beat sync flag.
   *(Hỗ trợ thêm xuất/nhập dạng YAML khi cần cấu hình thủ công).*
3. **FR-02.3 — Tái sử dụng & Không phân tích lại:** Khi hệ thống khởi động lại, có thể liệt kê và tải trực tiếp mọi profile trong `profiles/` trong `< 200ms` mà không cần video mẫu tồn tại trên máy.
4. **FR-02.4 — Cập nhật theo yêu cầu:** Chỉ cập nhật hoặc ghi đè profile khi người dùng yêu cầu rõ ràng, có lưu bản sao lưu phiên bản trước.

### FR-03: Automated Video Editing Engine (`core/`)
1. **FR-03.1 — Lập kế hoạch dựng thông minh (`editing_planner.py`):**
   - Kết hợp Editing Profile + Transcript (Whisper) + Scene/Audio metrics của video đầu vào để Claude API lập `EditingPlan` (JSON kiểm tra bởi Pydantic).
   - Quyết định mang tính thích ứng theo nội dung thực tế (ví dụ: không chèn zoom liên tục vào đoạn cảm xúc chậm; chỉ chèn B-roll khi transcript nhắc đến đối tượng/khái niệm phù hợp; không cắt mất từ khóa quan trọng).
2. **FR-03.2 — Xử lý cắt ghép & Nhịp dựng (`video_editor.py`, `transition_engine.py`):**
   - Tự động phát hiện và cắt khoảng lặng (silence removal với padding tự nhiên tránh cụt tiếng).
   - Tạo đoạn Hook mở đầu dựa trên câu nói/khoảnh khắc thu hút nhất của video gốc theo rule của Profile.
   - Tự động áp dụng Zoom In/Out, Smart Reframe (theo dõi chủ thể/khuôn mặt khi chuyển tỷ lệ) và Transition.
   - Hỗ trợ xuất chuẩn tối ưu theo 3 tỷ lệ: `9:16` (1080x1920), `16:9` (1920x1080), `1:1` (1080x1080).
3. **FR-03.3 — Phụ đề tự động (`subtitle_engine.py`):**
   - Dùng Whisper / Faster-Whisper trích xuất word-level timestamps.
   - Tự động chia dòng, highlight từ khóa theo ngữ cảnh, căn chỉnh khớp giọng nói và render ASS/SRT bằng FFmpeg `subtitles`/`ass` filter với animation đúng Profile.
4. **FR-03.4 — Âm thanh & Nhạc nền (`audio_engine.py`):**
   - Tự động chọn/nạp nhạc nền từ `assets/bgm/`, chèn SFX từ `assets/sfx/` theo transition/highlight.
   - Áp dụng Audio Ducking tự động dựa trên envelope giọng nói, Fade In/Out đầu cuối, và đồng bộ điểm cắt với nhịp nhạc (beat sync) khi Profile yêu cầu.
5. **FR-03.5 — Màu sắc & B-roll:**
   - Áp dụng Color Grading (FFmpeg `eq`, `curves`, `lut3d`) theo `color_grading.json`.
   - Tự động chèn B-roll từ `assets/broll/` dựa trên từ khóa nội dung trong `EditingPlan` (đảm bảo giữ nguyên audio voice gốc bên dưới).

### FR-04: Tích hợp Claude Code & MCP Server (`claude_integration/`)
1. **FR-04.1 — `CLAUDE.md` chuẩn hóa vận hành:** Mô tả đầy đủ cấu trúc dự án, lệnh chạy, quy tắc Editing Profile, quy trình One-Click, và quy tắc sử dụng Persistent Memory (`memory/`).
2. **FR-04.2 — Claude API Client (`claude_client.py`):** Đóng gói giao tiếp với Anthropic API, hỗ trợ structured outputs (Pydantic), retry với exponential backoff, và theo dõi token/chi phí.
3. **FR-04.3 — MCP Server (`mcp_server.py`):** Cung cấp các MCP tools cho Claude Code gọi trực tiếp:
   - `list_editing_profiles`, `get_editing_profile`
   - `analyze_video`, `learn_style_profile`
   - `create_editing_plan`, `execute_editing_plan`
   - `run_quality_control`, `configure_export_dir`
4. **FR-04.4 — Self-Healing & Persistent Memory:** Khi QC báo lỗi có thể khắc phục an toàn (ví dụ: subtitle tràn màn hình, âm lượng clipping > 0 dBFS, lệch thời lượng ngắn), Claude có thể tự điều chỉnh `EditingPlan` và chạy lại tối đa N lần (mặc định 2 lần). Các sở thích chỉnh sửa của người dùng được ghi lại vào `memory/preferences.json` dưới dạng dữ liệu có cấu trúc.

### FR-05: One-Click Workflow, Web Dashboard (FE ↔ BE) & Batch Processing
1. **FR-05.1 — Web Dashboard (`frontend/` + `api/server.py`):**
   - Hiển thị trạng thái kết nối trực tiếp giữa Frontend (HTML/JS) và Backend (Python FastAPI), độ trễ (ms), thông số môi trường Python.
   - Cho phép gửi thông điệp kiểm thử hai chiều JS ↔ Python (`/api/ping`).
   - Hiển thị danh sách Editing Profiles đã học và chi tiết các file quy tắc.
   - Cho phép cấu hình, kiểm tra và test trực tiếp thư mục tự động lưu video trên máy tính.
   - Theo dõi tiến độ tác vụ chỉnh sửa video (chuẩn bị cho Phase 5–7).
2. **FR-05.2 — Batch Processing & Resumability:**
   - Hỗ trợ xử lý hàng loạt tất cả video trong `input/` theo cùng một Profile.
   - Lưu checkpoint trung gian theo từng stage (`analyzed`, `planned`, `rendered`, `qc_passed`, `exported`) trong `memory/jobs/<job_id>.json` để tiếp tục từ bước dở dang nếu bị ngắt kết nối hoặc mất điện.

### FR-06: Quality Control, Preview, Backup & Rollback (`core/quality_control.py`)
1. **FR-06.1 — Kiểm tra kỹ thuật toàn diện:**
   - Độ phân giải & tỷ lệ khung hình khớp mục tiêu.
   - FPS ổn định, không drop frame nghiêm trọng.
   - Âm thanh không câm (silence bất thường toàn bài), không clipping/distortion, đạt chuẩn loudness.
   - Subtitle tồn tại đúng track/render, không đè nhau, độ lệch đồng bộ với voice nằm trong ngưỡng cho phép (`<= 150ms`).
   - Phát hiện khung hình lỗi (corrupt/black/frozen frames bất thường) và chuyển cảnh lỗi.
   - Kiểm tra độ phủ nội dung (đảm bảo tỷ lệ giữ lại từ khóa chính từ transcript gốc đạt ngưỡng cấu hình, tránh cắt mất ý chính).
2. **FR-06.2 — Preview Mode:** Cho phép render nhanh bản nháp (độ phân giải thấp/preset `ultrafast` hoặc cắt đoạn đại diện) để duyệt trước khi render Final chất lượng cao.
3. **FR-06.3 — Bảo vệ file gốc, Backup & Rollback:** Không bao giờ ghi đè hoặc xóa file trong `input/` và `profiles/` khi chưa sao lưu vào thư mục backup; tự động rollback nếu thao tác cập nhật profile hoặc ghi file gặp lỗi.

### FR-07: Tự động lưu video đầu ra về thư mục định sẵn trên máy tính (`core/export_manager.py`)
1. **FR-07.1 — Cấu hình đường dẫn máy tính:** Người dùng có thể chỉ định bất kỳ thư mục hợp lệ nào trên máy tính (ví dụ `D:\Videos\AI_Edited` trên Windows hoặc `/Users/name/Movies/AI_Edited` trên macOS) thông qua `.env` (`AUTO_EXPORT_DIR`), REST API (`POST /api/config/export-dir`), hoặc giao diện Web Dashboard. Cấu hình được lưu bền vững vào `config/runtime_config.json`.
2. **FR-07.2 — Tự động tạo & Xác thực quyền ghi:** Nếu thư mục chưa tồn tại, hệ thống tự động tạo (`mkdir(parents=True, exist_ok=True)`) và kiểm tra quyền ghi trước khi render/export.
3. **FR-07.3 — Ghi Atomic & Chống ghi đè:**
   - Quy tắc đặt tên chuẩn: `<input_stem>__<profile_name>__<aspect_ratio>__<YYYYMMDD_HHMMSS>.mp4` (tự động thêm hậu tố `_v2`, `_v3` nếu trùng).
   - Ghi ra file `.tmp` trước rồi đổi tên nguyên tử (`os.replace`) sang file `.mp4` chính thức để tránh tạo file hỏng nếu bị ngắt giữa chừng.
4. **FR-07.4 — Xuất kèm Báo cáo QC:** Lưu kèm file `<ten_video>.qc_report.json` cùng thư mục (tùy chọn bật/tắt) chứa điểm số chất lượng, thông số render và cảnh báo (nếu có).

---

## 5. Mô hình dữ liệu & Hợp đồng giao diện

### 5.1 Cấu trúc Editing Profile (5 files)
```
profiles/<profile_name>/
├── profile.json            # Tổng quan, pacing, aspect ratio, hook/main/ending, retention rules
├── subtitle_rules.json     # Font, size, màu, vị trí, animation, highlight keywords, line breaks
├── transition_rules.json   # Danh sách transition, xác suất/ngưỡng, thời lượng, zoom rules
├── color_grading.json      # Brightness, contrast, saturation, temperature, LUT/preset
└── audio_rules.json        # Voice LUFS, BGM offset dB, ducking rules, fade, SFX triggers, beat sync
```

### 5.2 Hợp đồng REST API (FE ↔ BE)
| Method | Endpoint | Mô tả | Request / Response chính |
| :--- | :--- | :--- | :--- |
| `GET` | `/` | Phục vụ trang giao diện `frontend/index.html` | HTML5 |
| `GET` | `/api/health` | Kiểm tra trạng thái sống của Python Backend | `{ status, service, python_version, platform, server_time, auto_export_dir, profiles_count }` |
| `POST` | `/api/ping` | Kiểm thử giao tiếp hai chiều JS ↔ Python | Req: `{ message, client_time }` → Res: `{ reply, received_at, backend_status }` |
| `GET` | `/api/profiles` | Liệt kê tất cả Editing Profiles hiện có | `{ profiles: [...] }` |
| `GET` | `/api/profiles/{name}` | Lấy toàn bộ 5 file cấu hình của 1 Profile | `{ name, profile, subtitle_rules, transition_rules, color_grading, audio_rules }` |
| `GET` | `/api/config/export-dir` | Lấy cấu hình thư mục Auto-Export trên máy tính | `{ export_dir, exists, writable, source }` |
| `POST` | `/api/config/export-dir` | Cập nhật và lưu thư mục Auto-Export trên máy tính | Req: `{ export_dir, create_if_missing }` → Res: `{ export_dir, exists, writable }` |
| `POST` | `/api/export/test` | Ghi thử 1 file kiểm chứng vào thư mục Auto-Export trên máy | `{ saved_path, export_dir, filename, size_bytes }` |
| `GET` | `/api/system/architecture` | Trạng thái các module cốt lõi & thư mục hệ thống | `{ modules: [...], directories: [...] }` |

### 5.3 Danh mục MCP Tools (cho Claude Code)
- `analyze_sample_video(video_path: str)` → Trả về raw analysis metrics.
- `create_or_update_profile(profile_name: str, analysis_json: str, overwrite: bool = False)` → Sinh và lưu 5 file Profile.
- `list_profiles()` / `load_profile(profile_name: str)` → Nạp Profile đã lưu.
- `plan_video_edit(input_video: str, profile_name: str, target_ratio: str = "9:16")` → Tạo `EditingPlan`.
- `render_video(plan_json: str, preview: bool = False, auto_export: bool = True)` → Render & tự động lưu về thư mục máy tính.
- `inspect_quality(output_video: str, plan_json: str)` → Trả về `QualityReport`.

---

## 6. Yêu cầu phi chức năng (Non-Functional Requirements)

1. **Hiệu năng (Performance):**
   - Hỗ trợ xử lý GPU (`NVENC` cho NVIDIA CUDA, `VideoToolbox` cho macOS Apple Silicon) và tự động fallback sang CPU (`libx264`) nếu không có GPU tương thích.
   - Đọc/xử lý video dài (> 30 phút) hoặc độ phân giải cao (1080p/4K) bằng cơ chế phân tích lấy mẫu frame (sampled CV) và FFmpeg pipeline trực tiếp, giữ mức RAM đỉnh ổn định.
2. **Độ tin cậy & An toàn dữ liệu (Reliability):**
   - Mọi tác vụ chỉnh sửa có checkpoint; nếu gián đoạn có thể resume từ bước gần nhất.
   - Không ghi đè file gốc; mọi thao tác cập nhật profile/output đều có backup hoặc đặt tên không trùng.
   - Đạt tối thiểu 80% code coverage với unit tests và integration tests bằng `pytest`.
3. **Bảo mật (Security):**
   - Đọc API key từ `.env`, cung cấp `.env.example`, không commit khóa thật lên Git.
   - Không lộ biến môi trường nhạy cảm qua logs hoặc REST API.
   - Kiểm tra hợp lệ đường dẫn xuất file (`export_manager.py`) trước khi ghi.
4. **Tính khả chuyển (Portability):**
   - Chạy được trên Windows 10/11 và macOS với Python >= 3.11.
5. **Khả năng bảo trì (Maintainability):**
   - Mã nguồn modular rõ ràng, đầy đủ Python type hints, docstrings chuẩn, structured logging (`logging` module) và custom exception classes.

---

## 7. Tiêu chuẩn nghiệm thu (Acceptance Criteria Matrix)

| Mã tiêu chí | Mô tả tiêu chí nghiệm thu | Cách thức kiểm chứng |
| :--- | :--- | :--- |
| **AC-01** | Phân tích được video mẫu (Visual, Editing, Audio, Subtitle) và trích xuất thông số chính xác | Chạy `video_analyzer` trên video mẫu test, kiểm tra JSON đầu ra đủ 4 nhóm chỉ số |
| **AC-02** | Tạo và lưu Editing Profile tách biệt hoàn toàn với nội dung cụ thể của video mẫu | Kiểm tra 5 file trong `profiles/<name>/` không chứa transcript hay dữ liệu riêng video mẫu |
| **AC-03** | Khởi động lại hệ thống và nạp lại Profile mà không cần phân tích lại video mẫu | Xóa/di chuyển video mẫu, khởi động lại app, gọi `load_profile` / `GET /api/profiles` thành công |
| **AC-04** | Dùng Profile đã lưu để tự động dựng video đầu vào mới bằng Python + FFmpeg | Chạy pipeline hoàn chỉnh tạo file `.mp4` phát được với cắt cảnh, subtitle, audio, màu sắc |
| **AC-05** | Điều khiển toàn bộ quy trình qua Claude Code bằng ngôn ngữ tự nhiên & MCP Server | Gọi các MCP tools qua Claude Code theo hướng dẫn trong `CLAUDE.md` |
| **AC-06** | Sinh báo cáo chất lượng (QC) và hỗ trợ Preview + Backup/Rollback | Kiểm tra `QualityReport` JSON có đầy đủ chỉ số và kiểm chứng file gốc không bị ghi đè |
| **AC-07** | Tự động lưu video đầu ra về thư mục định sẵn trên máy tính người dùng | Cấu hình thư mục đích trên máy, chạy export và xác minh file xuất hiện đúng vị trí (atomic write) |
| **AC-08** | Giao diện Web FE kết nối thông suốt với Python BE qua JS ↔ FastAPI | Mở `index.html`, kiểm tra `/api/health`, `/api/ping`, cấu hình `export-dir` và test lưu file thành công |
