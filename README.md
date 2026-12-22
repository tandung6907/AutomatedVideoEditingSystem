# Framemint — AI Video Editing Automation (`video_ai_editor`)

Hệ thống dựng video **thủ công kiểu CapCut + tự động hóa bằng AI** chạy local trên máy tính (Python **3.11+**, **FFmpeg**, **OpenCV**, **Faster-Whisper**, **FastAPI**). Hỗ trợ **Timeline đa dòng động**, **tạo video mới bằng AI miễn phí** (Stock Video / Ảnh AI + Ken Burns + Giọng đọc tiếng Việt tự nhiên), **One-Time Style Learning**, **QC 8 hạng mục**, **Batch Checkpoint/Resume** và quản lý đa người dùng (JWT + RBAC).

> **Chạy được ngay với 0đ API!** Sau khi clone và cài thư viện, bạn có thể dựng tay, edit nhanh bằng lệnh, dựng tự động 1-click, và tạo video mới từ prompt bằng **Pollinations.ai + Edge-TTS** mà **không bắt buộc đăng ký bất kỳ API key nào**. Các API key miễn phí/tùy chọn bên dưới giúp tăng chất lượng video lên cảnh quay thật HD và kịch bản thông minh hơn.

---

## Mục lục

1. [Tính năng chính](#1-tính-năng-chính)
2. [Yêu cầu hệ thống](#2-yêu-cầu-hệ-thống)
3. [Cài đặt & Chạy nhanh từ đầu (5 phút, 0đ)](#3-cài-đặt--chạy-nhanh-từ-đầu-5-phút-0đ)
4. [Hướng dẫn lấy các API Key (Miễn phí → Tùy chọn)](#4-hướng-dẫn-lấy-các-api-key-miễn-phí--tùy-chọn)
5. [Hướng dẫn sử dụng nhanh trên Web Studio](#5-hướng-dẫn-sử-dụng-nhanh-trên-web-studio)
6. [Chạy bằng Docker Compose (Tùy chọn Production)](#6-chạy-bằng-docker-compose-tùy-chọn-production)
7. [Cấu trúc dự án & Chạy kiểm thử (`pytest`)](#7-cấu-trúc-dự-án--chạy-kiểm-thử-pytest)
8. [Xử lý lỗi thường gặp](#8-xử-lý-lỗi-thường-gặp)
9. [Tài liệu tham khảo](#9-tài-liệu-tham-khảo)

---

## 1. Tính năng chính

- **Trình chỉnh sửa tay kiểu CapCut (Dynamic Multi-Track Timeline):**
  - Cắt đầu/đuôi/giữa, tách (`S`), nhân bản, đóng băng khung hình, tua ngược, tốc độ `0.25x–4x`, tách âm thanh độc lập, thu âm voiceover trực tiếp từ Micro, chèn ảnh/logo/vùng làm mờ (PIP/Blur), phụ đề AI (Whisper) và hiệu ứng màu/VFX/Chroma Key/LUT.
  - **Dòng động theo lớp:** `Chữ`, `PIP/Mờ`, `Âm thanh` chỉ xuất hiện khi được thêm. Các lớp trùng thời gian tự động tách ra dòng riêng (`Chữ 1`, `Chữ 2`, `Âm thanh 1`, `Âm thanh 2`…); hỗ trợ kéo dọc chuyển dòng hoặc bấm **`+ Tách dòng mới`** trong Inspector.
  - Xuất nhiều định dạng (`MP4` H.264/H.265, `GIF`, `MP3`, `WAV`), độ phân giải `540p` → `4K`, tỷ lệ `9:16` / `16:9` / `1:1` / `4:5`.
- **Tạo video mới từ Prompt (Hybrid Free-AI-First):**
  - Hỗ trợ 5 chế độ: **Tự động (Ưu tiên AI Free + Stock)**, **Ảnh AI miễn phí + chuyển động Ken Burns** (`Pollinations.ai` / `FLUX.1-schnell`), **Video Stock thật HD** (`Pexels` / `Pixabay`), **Text-to-Video AI** (`Gemini Veo`), và **Slide đồ họa nhanh (Offline)**.
  - Tự tạo **giọng đọc AI tiếng Việt miễn phí** (`Edge-TTS`) và trộn nhạc nền hạ âm lượng tự động (BGM ducking).
- **Dựng tự động AI & Quy trình sản xuất:**
  - **One-Time Style Learning:** học phong cách từ 1 video mẫu thành Profile 5 file JSON tái sử dụng.
  - **One-Click Edit & Batch Checkpoint/Resume:** tự động cắt khoảng lặng, chia Hook–Main–Ending, gắn phụ đề ASS highlight, kiểm tra **Quality Control 8 điểm** kèm **Safe Auto-Fix**.
  - **Đa người dùng (RBAC):** phân quyền `viewer` / `editor` / `admin`, cô lập thư mục media từng user, chọn thư mục lưu thẳng về máy tính.

---

## 2. Yêu cầu hệ thống

| Thành phần | Yêu cầu | Ghi chú |
| --- | --- | --- |
| **Git** | Khuyến nghị | Để clone dự án từ GitHub |
| **Python** | **3.11** trở lên (khuyến nghị 3.11–3.14) | Nhớ tích **Add Python to PATH** khi cài trên Windows |
| **Internet** | Có (nếu dùng Ảnh AI / Stock / Giọng đọc miễn phí) | Vẫn chạy được offline hoàn toàn với chế độ đồ họa cục bộ |
| **FFmpeg** | Tùy chọn | Dự án đã kèm `imageio-ffmpeg` và `PyAV` làm fallback tự động, nhưng cài FFmpeg gốc sẽ nhanh và ổn định hơn |

### Cài FFmpeg gốc (khuyến nghị, tùy chọn)

- **Windows (PowerShell):**
  ```powershell
  winget install Gyan.FFmpeg
  ```
- **macOS (Homebrew):**
  ```bash
  brew install ffmpeg
  ```
- **Ubuntu / Debian:**
  ```bash
  sudo apt update && sudo apt install -y ffmpeg
  ```

Sau khi cài, mở lại terminal và kiểm tra:
```bash
ffmpeg -version
```

---

## 3. Cài đặt & Chạy nhanh từ đầu (5 phút, 0đ)

### Bước 1: Clone dự án
```bash
git clone https://github.com/tandung6907/AutomatedVideoEditingSystem.git
cd AutomatedVideoEditingSystem
```

### Bước 2: Tạo và kích hoạt môi trường ảo (`venv`)

**Windows PowerShell:**
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```
> Nếu PowerShell báo lỗi `running scripts is disabled on this system`, chạy 1 lần:
> ```powershell
> Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
> ```
> rồi chạy lại `.\venv\Scripts\Activate.ps1`.

**Windows CMD:**
```cmd
python -m venv venv
venv\Scripts\activate.bat
```

**macOS / Linux:**
```bash
python3 -m venv venv
source venv/bin/activate
```

### Bước 3: Cài đặt thư viện
```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### Bước 4: Tạo file cấu hình `.env`

**Windows (PowerShell / CMD):**
```powershell
copy .env.example .env
```

**macOS / Linux:**
```bash
cp .env.example .env
```

> **Mẹo cho người mới không có Claude Pro:** Mở file `.env` vừa tạo và chỉnh 2 dòng sau để dùng mượt ngay:
> ```env
> # Tắt kiểm tra Claude Pro CLI để không phải chờ timeout khi không có gói Pro
> CLAUDE_CLI_ENABLED=false
>
> # (Tùy chọn) Cho phép tài khoản mới đăng ký có quyền dựng video ngay
> DEFAULT_REGISTER_ROLE=editor
> ```
> Để xem cách thêm API miễn phí (Pexels, Pixabay, Gemini, HuggingFace…), chuyển sang [Mục 4](#4-hướng-dẫn-lấy-các-api-key-miễn-phí--tùy-chọn).

### Bước 5: Khởi động server
```bash
python main.py
```
Nếu không muốn tự động mở trình duyệt:
```bash
python main.py --no-browser
```

### Bước 6: Truy cập Web Studio & Đăng nhập
- **Web Studio (Frontend):** `http://127.0.0.1:8000`
- **Swagger API Docs (Backend):** `http://127.0.0.1:8000/docs`
- **Tài khoản Admin mặc định** (tự động tạo khi chạy lần đầu):
  - **Tên đăng nhập:** `admin`
  - **Mật khẩu:** `Admin@123`

> **Lưu ý phân quyền:** Nếu bạn giữ `DEFAULT_REGISTER_ROLE=viewer`, tài khoản tự đăng ký mới chỉ có quyền xem. Hãy đăng nhập bằng `admin` → mở tab **Quản trị** ở thanh icon bên trái → đổi vai trò tài khoản mới từ `viewer` sang `editor` (hoặc đặt `DEFAULT_REGISTER_ROLE=editor` trong `.env` trước khi đăng ký).

---

## 4. Hướng dẫn lấy các API Key (Miễn phí → Tùy chọn)

### Bảng tổng hợp

| Dịch vụ | Chi phí | Công dụng trong Framemint | Biến trong `.env` | Bắt buộc? |
| --- | --- | --- | --- | --- |
| **Pollinations.ai** | **0đ (không cần key)** | Tạo ảnh AI miễn phí theo từng cảnh + hiệu ứng Ken Burns | `POLLINATIONS_ENABLED=true` | Bật sẵn |
| **Microsoft Edge-TTS** | **0đ (không cần key)** | Tạo giọng đọc tiếng Việt / Anh tự nhiên | `TTS_ENABLED=true` | Bật sẵn |
| **Pexels Video API** | **0đ (free key)** | Tải **video quay thật HD** đúng chủ đề | `PEXELS_API_KEY` | Khuyến nghị |
| **Pixabay Video API** | **0đ (free key)** | Nguồn **video quay thật** dự phòng thứ 2 | `PIXABAY_API_KEY` | Tùy chọn |
| **Google Gemini API** | **Free tier** (Veo tính phí/preview) | Nâng cấp kịch bản, lời đọc & prompt ảnh (`gemini-2.5-flash`); tùy chọn tạo video AI (`Veo`) | `GEMINI_API_KEY` | Khuyến nghị |
| **HuggingFace Inference** | **Free tier** | Tạo ảnh AI chất lượng cao bằng `FLUX.1-schnell` | `HF_API_TOKEN` | Tùy chọn |
| **Claude Pro CLI / API** | Trả phí (Pro/API) | Phân tích & lập kế hoạch dựng nâng cao cho lệnh tự do | `CLAUDE_CLI_ENABLED` / `ANTHROPIC_API_KEY` | Không bắt buộc |
| **SMTP / Resend** | Free tier / Gmail App Pass | Gửi mã OTP xác thực email khi deploy công khai | `EMAIL_PROVIDER`, `SMTP_*`, `RESEND_API_KEY` | Không bắt buộc (local tắt sẵn) |

> **Quan trọng:** Sau mỗi lần sửa file `.env`, hãy tắt (`Ctrl+C`) và chạy lại `python main.py` để server nhận cấu hình mới. **Tuyệt đối không commit file `.env` lên GitHub** (file đã được thêm trong `.gitignore`).

---

### A. Pollinations.ai & Edge-TTS — Dùng ngay 0đ, KHÔNG cần key

Hai công cụ này đã được bật mặc định trong `.env.example`:
```env
AI_MEDIA_NETWORK_ENABLED=true
POLLINATIONS_ENABLED=true
TTS_ENABLED=true
TTS_VOICE_VI=vi-VN-HoaiMyNeural
TTS_VOICE_EN=en-US-AriaNeural
```
- Bạn có thể đổi giọng đọc tiếng Việt sang giọng nam: `TTS_VOICE_VI=vi-VN-NamMinhNeural`.
- Nếu muốn chạy **hoàn toàn offline** (không gọi mạng ra ngoài), đặt `AI_MEDIA_NETWORK_ENABLED=false`.

---

### B. Lấy `PEXELS_API_KEY` — Video quay thật HD (Miễn phí)

1. Truy cập https://www.pexels.com/api/ và bấm **Get Started** (hoặc **Join**).
2. Đăng ký / đăng nhập tài khoản Pexels (miễn phí).
3. Điền ngắn gọn tên ứng dụng (vd: `Framemint Local`) và mục đích sử dụng (vd: `Personal video editing tool`).
4. Sau khi gửi form, hệ thống cấp ngay **API Key**. Sao chép key này.
5. Dán vào file `.env`:
   ```env
   PEXELS_API_KEY=your_pexels_api_key_here
   ```

---

### C. Lấy `PIXABAY_API_KEY` — Nguồn video quay thật dự phòng (Miễn phí)

1. Truy cập https://pixabay.com/ và đăng ký / đăng nhập tài khoản miễn phí.
2. Mở trang tài liệu API: https://pixabay.com/api/docs/
3. Kéo xuống mục **Parameters** → dòng **`key`**, API Key của bạn sẽ hiển thị sẵn ngay tại đó (dạng chuỗi số và chữ).
4. Sao chép và dán vào file `.env`:
   ```env
   PIXABAY_API_KEY=your_pixabay_api_key_here
   ```

---

### D. Lấy `GEMINI_API_KEY` — Viết kịch bản hay hơn (Free Tier) & Veo (Tùy chọn)

1. Truy cập **Google AI Studio**: https://aistudio.google.com/apikey
2. Đăng nhập bằng tài khoản Google.
3. Bấm **Create API key** → chọn project (hoặc để mặc định tạo mới) → sao chép key bắt đầu bằng `AIza...`.
4. Dán vào file `.env`:
   ```env
   GEMINI_API_KEY=AIza...your_key_here
   GEMINI_MODEL=gemini-2.5-flash
   GEMINI_VEO_MODEL=veo-3.1-generate-preview
   ```
   - `gemini-2.5-flash` dùng được **Free Tier** để tự viết kịch bản, lời dẫn tiếng Việt & prompt cảnh quay tiếng Anh sắc nét.
   - Chế độ **Text-to-Video AI (Veo)** trong giao diện sẽ gọi `GEMINI_VEO_MODEL` (cần tài khoản Gemini bật billing/quota Veo; nếu không đủ quota hệ thống tự fallback về Ảnh AI miễn phí).

---

### E. Lấy `HF_API_TOKEN` — Tạo ảnh AI `FLUX.1-schnell` (Free Tier)

1. Đăng ký / đăng nhập tài khoản miễn phí tại https://huggingface.co/
2. Truy cập https://huggingface.co/settings/tokens → bấm **Create new token**.
3. Chọn **Fine-grained** (hoặc **Read**) và bật quyền **Make calls to Inference Providers** (quyền gọi Inference API).
4. Sao chép token bắt đầu bằng `hf_...` và dán vào file `.env`:
   ```env
   HF_API_TOKEN=hf_...your_token_here
   HF_IMAGE_MODEL=black-forest-labs/FLUX.1-schnell
   ```

---

### F. Claude Pro CLI hoặc Anthropic API (Tùy chọn)

- **Nếu bạn CÓ gói Claude Pro / Max:**
  1. Cài Claude Code CLI, sau đó chạy 1 lần trong terminal:
     ```bash
     claude auth login
     ```
  2. Giữ `CLAUDE_CLI_ENABLED=true` trong `.env`.
- **Nếu bạn dùng Claude Free / hết gói Pro:**
  - Đặt `CLAUDE_CLI_ENABLED=false` trong `.env` để không bị trễ khi gửi lệnh ở tab **Trợ lý AI**. Toàn bộ việc dựng/xuất video vẫn chạy bình thường bằng FFmpeg local + engine miễn phí ở mục A–E.
- **Nếu muốn dùng Claude API trả phí theo token:**
  1. Truy cập https://console.anthropic.com/ → tạo API key và nạp credit.
  2. Dán vào `.env`:
     ```env
     ANTHROPIC_API_KEY=sk-ant-...your_key_here
     CLAUDE_MODEL=claude-sonnet-5-5
     ```

---

### G. Bảo mật & Email OTP (Chỉ cần khi deploy public / nhiều người dùng)

- **Sinh khóa `JWT_SECRET_KEY` ngẫu nhiên:**
  ```bash
  python -c "import secrets; print(secrets.token_urlsafe(48))"
  ```
  Dán kết quả vào `JWT_SECRET_KEY` và đổi `DEFAULT_ADMIN_PASSWORD` thành mật khẩu mạnh trong `.env`.
- **Bật gửi email OTP thật (tùy chọn):** đặt `REQUIRE_EMAIL_VERIFICATION=true` và chọn `EMAIL_PROVIDER=resend` (lấy key miễn phí tại https://resend.com/) hoặc `EMAIL_PROVIDER=smtp` (điền thông tin SMTP / Gmail App Password).

---

## 5. Hướng dẫn sử dụng nhanh trên Web Studio

### A. Chỉnh sửa tay (CapCut-style Timeline)
1. Vào **Media** → tải video từ máy tính (hoặc kéo thả vào khung Upload).
2. Click vào video để nạp lên Timeline — mặc định chỉ hiện dòng **Video** gọn gàng.
3. Dùng thanh công cụ hoặc phím tắt:
   - `Space`: Phát / tạm dừng
   - `S`: Tách clip tại Playhead
   - `Delete` / `Backspace`: Xóa mục đang chọn
   - `←` / `→`: Nhích Playhead ±0.1s
   - `Ctrl + Z` / `Ctrl + Y`: Hoàn tác / làm lại
4. Thêm các lớp chồng:
   - **`T+ Chữ`** / **`💬 Phụ đề AI`**: thêm chữ hoặc tự chép lời Whisper để chỉnh sửa từng câu.
   - **`🖼+ PIP`** / **`▦+ Che mờ`**: chèn ảnh/logo hoặc khung che mặt kéo thả trực tiếp trên màn hình xem trước.
   - **`♪+ Nhạc`** / **`🔊+ SFX`** / **`🎙 Thu âm`**: thêm nhạc nền, hiệu ứng âm thanh hoặc thu giọng trực tiếp.
   - **Tách dòng:** các lớp trùng thời gian tự động xếp sang dòng riêng (`Chữ 1`, `Chữ 2`, `Âm thanh 1`, `Âm thanh 2`…); bạn cũng có thể kéo dọc đổi dòng hoặc bấm **`+ Tách dòng mới`** trong Inspector.
5. Để chỉnh sửa tiếp một video đã xuất, mở **Âm thanh & Lưu trữ → Video đã dựng** và bấm **`Chỉnh tay`**.
6. Chọn độ phân giải / định dạng (`MP4`, `GIF`, `MP3`, `WAV`) → bấm **`🎬 Render bản chỉnh tay`** (hoặc **`Xuất video`** ở thanh trên để chọn nơi lưu về máy tính).

### B. Tạo video mới từ Prompt bằng AI miễn phí
1. Mở tab **`✦ Trợ lý AI`** bên phải (để **trống** video đang chọn hoặc gõ rõ *"Tạo video …"*).
2. Nhập ý tưởng, ví dụ:
   - `Tạo video giới thiệu quán cà phê hiện đại, tông màu ấm, 12 giây, 9:16`
   - `Tạo video TikTok 10 giây về 3 mẹo học lập trình nhanh hơn`
3. Chọn **Nguồn hình khi tạo video mới** (`✨ Tự động`, `🎨 Ảnh AI miễn phí`, `🎬 Video Stock thật`, `🚀 Text-to-Video AI (Veo)`, hoặc `🎞 Slide đồ họa nhanh`).
4. Giữ tích **`🎙 Tự tạo giọng đọc AI tiếng Việt (Miễn phí)`** rồi bấm **`✦ Gửi lệnh & Tự render`**.
5. Video hoàn thành sẽ tự nạp vào thư viện và khung xem trước để bạn chỉnh tay thêm nếu muốn.

### C. Dựng tự động theo Style Profile & Batch
1. **Học Style 1 lần:** Chọn video mẫu → tab **Mẫu** → **Học Style từ Video đang chọn**.
2. **One-Click Edit:** Chọn video mới + phong cách + tỷ lệ → bấm **`✦ Dựng tự động bằng AI`** (tự phân tích, cắt lặng, phụ đề ASS, BGM ducking, màu, QC 8 điểm & Safe Auto-Fix).
3. **Batch:** Tab **Batch** → **Chạy Batch toàn bộ Video**. Nếu gián đoạn, bấm **Resume** để chạy tiếp từ checkpoint.

### D. Điều khiển qua Claude Code / Claude Desktop MCP (Tùy chọn)
File [`.mcp.json`](./.mcp.json) ở thư mục gốc đã khai báo sẵn MCP server `video-ai-editor` và skill `.claude/skills/video-edit/`. Nếu có Claude Code / Claude Desktop tab `</>`, chỉ cần mở thư mục dự án và ra lệnh tiếng Việt.

---

## 6. Chạy bằng Docker Compose (Tùy chọn Production)

File [`docker-compose.yml`](./docker-compose.yml) khởi chạy đầy đủ **Web API + Celery Worker + PostgreSQL + Redis + MinIO (S3)**:

1. Đảm bảo file `.env` cạnh `docker-compose.yml` đã đặt 2 biến bắt buộc:
   ```env
   JWT_SECRET_KEY=<chuỗi_ngẫu_nhiên_mạnh>
   DEFAULT_ADMIN_PASSWORD=<mật_khẩu_admin_mạnh>
   ```
2. Khởi chạy:
   ```bash
   docker compose up --build -d
   ```
3. Truy cập:
   - Web Studio: `http://127.0.0.1:8000`
   - MinIO Console: `http://127.0.0.1:9001` (`minioadmin` / `minioadmin`)

---

## 7. Cấu trúc dự án & Chạy kiểm thử (`pytest`)

```text
AutomatedVideoEditingSystem/
├── main.py                      # Điểm khởi chạy server FastAPI local
├── api/server.py                # FastAPI app factory, middleware, security headers
├── config/settings.py           # Quản lý biến môi trường (.env)
├── routers/ & services/         # API routes & business logic tách theo module
├── schemas/ & models/           # Pydantic v2 schemas & SQLAlchemy models
├── frontend/                    # Web Studio (index.html, styles.css, app.js)
├── core/
│   ├── timeline_editor.py       # Render Timeline đa lớp kiểu CapCut (FFmpeg)
│   ├── video_generator.py       # Tạo video từ prompt (Stock + Ảnh AI + Ken Burns + TTS)
│   ├── ai_media_providers.py    # Adapters: Pollinations, Edge-TTS, Pexels, Pixabay, HF, Gemini, Veo
│   ├── quick_editor.py          # 14 thao tác FFmpeg nhanh
│   ├── video_analyzer.py        # Phân tích cảnh, màu, âm lượng, Whisper ASR
│   ├── style_learner.py         # Học phong cách 1 lần (5 file JSON)
│   ├── editing_planner.py       # Lập kế hoạch dựng Hook–Main–Ending
│   ├── video_editor.py          # Render pipeline tự động (phụ đề ASS, BGM, màu, B-roll)
│   ├── quality_control.py       # Kiểm tra chất lượng 8 hạng mục
│   ├── auto_repair.py           # Safe Auto-Fix khi QC báo lỗi
│   ├── job_manager.py           # Batch job & checkpoint/resume
│   └── export_manager.py        # Xuất file an toàn (atomic write)
├── claude_integration/          # Claude API client, Local CLI bridge, MCP server
├── worker/ & alembic/           # Celery worker & database migrations
├── assets/                      # Tài nguyên local (bgm/, sfx/, broll/, fonts/)
├── profiles/                    # Editing profiles mẫu (5 file JSON/profile)
├── input/, output/, memory/     # Workspace cô lập theo từng người dùng
└── tests/                       # Bộ test tự động (engines, pipeline, quality, integration, e2e)
```

### Chạy kiểm thử
```bash
# Chạy toàn bộ bộ test
pytest tests -v

# Hoặc chạy từng nhóm chính
pytest tests/engines/test_timeline_editor.py -q
pytest tests/integration/test_ai_prompt_autorender_and_ux.py -q
pytest tests/test_fe_be_connection.py -q
```

---

## 8. Xử lý lỗi thường gặp

- **PowerShell chặn `Activate.ps1`:** chạy `Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned` rồi kích hoạt lại `venv`.
- **Cổng `8000` đã có ứng dụng khác sử dụng:** đổi `API_PORT=8001` trong `.env` rồi chạy lại `python main.py`.
- **Tài khoản mới không bấm được nút dựng/upload:** tài khoản đang có vai trò `viewer`. Đăng nhập bằng `admin` → tab **Quản trị** → đổi sang `editor`, hoặc đặt `DEFAULT_REGISTER_ROLE=editor` trong `.env`.
- **Thiếu FFmpeg / FFprobe:** hệ thống tự dùng `imageio-ffmpeg` và `PyAV`; hoặc cài FFmpeg gốc (xem [Mục 2](#2-yêu-cầu-hệ-thống)) / chỉ rõ `FFMPEG_BIN` trong `.env`.
- **Lỗi font tiếng Việt khi burn phụ đề:** đặt file font Unicode (`.ttf` / `.otf`) vào thư mục `assets/fonts/`.
- **Ảnh AI miễn phí (Pollinations) chậm hoặc giới hạn lượt:** đăng ký thêm **`PEXELS_API_KEY`** (video quay thật HD miễn phí) hoặc **`HF_API_TOKEN`** (FLUX.1-schnell free tier) vào `.env`.
- **Giao diện chưa cập nhật sau khi `git pull`:** nhấn **`Ctrl + F5`** (hard refresh) trên trình duyệt để xóa cache.

---

## 9. Tài liệu tham khảo

- **Đặc tả yêu cầu phần mềm (SRS):** [docs/SRS.md](./docs/SRS.md)
- **Kế hoạch phân task 10 ngày:** [docs/TASK_BREAKDOWN_10_DAYS.md](./docs/TASK_BREAKDOWN_10_DAYS.md)
- **Hướng dẫn vận hành Claude Code:** [CLAUDE.md](./CLAUDE.md)
- **File biến môi trường mẫu:** [.env.example](./.env.example)
