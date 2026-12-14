# Thư mục Tài nguyên Media (`assets/`)

Các engine của `video_ai_editor` tự động quét 4 thư mục con sau:

- **`assets/bgm/`**: Nhạc nền (`.mp3`, `.wav`, `.aac`, `.m4a`, `.ogg`, `.flac`).
  - Hệ thống ưu tiên file có tên khớp `bgm_mood_tags` trong `audio_rules.json` (ví dụ `upbeat_modern.mp3`).
  - Đã có sẵn file khởi đầu `upbeat_starter_loop.wav`.
- **`assets/sfx/`**: Hiệu ứng âm thanh (`.mp3`, `.wav`, `.aac`, `.ogg`).
  - Khớp theo `sfx_triggers` trong `audio_rules.json` (mặc định: `whoosh_impact`, `soft_pop`, `whoosh_fast`).
  - Đã có sẵn `whoosh_impact.wav` và `soft_pop.wav`.
- **`assets/broll/`**: Clip minh họa B-roll (`.mp4`, `.mov`, `.mkv`, `.webm`).
  - Khớp theo từ khóa `broll_query` trong `EditingPlan`.
  - Đã có sẵn `motion_grid_starter.mp4`.
- **`assets/fonts/`**: Font chữ phụ đề ASS (`.ttf`, `.otf`, `.ttc`).
  - Khuyến nghị chép thêm font hỗ trợ đầy đủ dấu tiếng Việt như **Montserrat-Bold.ttf** hoặc **BeVietnamPro-Bold.ttf** (từ Google Fonts). Khi có font trong thư mục này, `SubtitleEngine` tự động truyền `fontsdir` vào FFmpeg.
