---
name: video-edit
description: Chỉnh sửa video theo yêu cầu tự do của người dùng bằng Python + FFmpeg - cắt, ghép, đổi tốc độ, đổi tỉ lệ khung hình (TikTok/Shorts/Reels), chèn chữ, logo, nhạc nền, phụ đề, cắt đoạn im lặng, nén, tách audio. Hãy dùng skill này bất cứ khi nào người dùng nhắc đến edit/chỉnh/cắt/ghép/nén video, file .mp4 .mov .mkv .avi .webm, phụ đề cho video, hoặc muốn làm clip ngắn từ video dài, kể cả khi họ không nói rõ chữ "FFmpeg".
---

# Chỉnh sửa video

Skill này giúp chỉnh sửa video theo yêu cầu bằng lời của người dùng. Công cụ chính là
`scripts/edit_video.py` (gọi engine dùng chung `core/quick_editor.py`, bọc FFmpeg). Với yêu cầu
mà script chưa có lệnh phù hợp, tự viết lệnh FFmpeg hoặc code Python riêng thông qua
`core.media_tools.resolve_ffmpeg_bin()`, nhưng vẫn tuân thủ các quy tắc bên dưới.

Đường dẫn script tính từ thư mục của skill này. Trên dự án `AutomatedVideoEditingSystem` (Windows),
hãy ưu tiên gọi bằng Python trong `venv` (đã tích hợp sẵn `imageio-ffmpeg`, `PyAV`, `faster-whisper`
nên chạy được ngay kể cả khi máy chưa thêm `ffmpeg`/`ffprobe` vào `PATH`):

```bash
D:/Project/AutomatedVideoEditingSystem/venv/Scripts/python.exe .claude/skills/video-edit/scripts/edit_video.py ...
```

Nếu `python` đang trỏ đúng `venv` hoặc máy đã cài Python/FFmpeg vào `PATH`, có thể gọi ngắn:
`python .claude/skills/video-edit/scripts/edit_video.py ...`

## Quy trình

1. **Kiểm tra môi trường lần đầu**: chạy `venv/Scripts/python.exe .claude/skills/video-edit/scripts/edit_video.py --help`
   hoặc `venv/Scripts/python.exe -c "from core.media_tools import get_media_tools_status; print(get_media_tools_status())"`.
   Nếu chưa có FFmpeg lẫn `imageio-ffmpeg`, hướng dẫn người dùng cài (Windows: `winget install ffmpeg`;
   macOS: `brew install ffmpeg`; Ubuntu: `sudo apt install ffmpeg`).
2. **Xem video trước**: `edit_video.py info <file>` (hoặc MCP tool `quick_video_info`) để biết độ dài,
   độ phân giải, fps, có audio hay không.
3. **Hiểu yêu cầu**. Nếu yêu cầu mơ hồ ("làm cho sinh động hơn"), hỏi lại một câu về mục đích và nền tảng
   đăng. Nếu đủ rõ thì làm luôn, nêu giả định ở cuối.
4. **Làm thử trên đoạn ngắn** nếu video dài (hơn vài phút) và thao tác nặng; ưng ý mới chạy toàn bộ.
5. **Xuất ra file mới trong `output/`**, đặt tên có hậu tố mô tả (ví dụ `output/bai_giang_cat_im_lang.mp4`).
   Tuyệt đối không sửa/xóa hay ghi đè file gốc trong `input/`.
6. **Kiểm tra kết quả**: chạy `info` trên file đầu ra, so độ dài với dự kiến. Nếu cần, trích khung hình
   bằng `frames` (hoặc MCP `quick_extract_frames`) rồi xem ảnh bằng tool đọc file để chắc chữ/logo nằm đúng chỗ.
7. **Báo lại ngắn gọn**: đường dẫn file, độ dài, dung lượng, những gì đã làm, và gợi ý chỉnh tiếp nếu có.

## Các lệnh có sẵn

| Việc cần làm | Lệnh (`edit_video.py ...`) |
|---|---|
| Xem thông tin | `info in.mp4` |
| Cắt đoạn (giây) | `cut in.mp4 out.mp4 --start 10 --end 30` |
| Ghép nhiều clip | `concat out.mp4 a.mp4 b.mp4 c.mp4` |
| Đổi tốc độ | `speed in.mp4 out.mp4 --factor 1.25` |
| Đổi khung hình | `resize in.mp4 out.mp4 --preset 9:16` (`--mode pad` để thêm viền đen thay vì cắt) |
| Chèn chữ | `text in.mp4 out.mp4 --text "Nội dung" --position bottom --start 2 --end 6` |
| Chèn logo | `watermark in.mp4 out.mp4 --image logo.png --position top-right` |
| Thêm nhạc nền | `music in.mp4 out.mp4 --audio nhac.mp3 --volume 0.2` |
| Cắt đoạn im lặng | `remove-silence in.mp4 out.mp4 --noise -30 --min-silence 0.6` |
| Gắn phụ đề | `subtitles in.mp4 out.mp4 --srt sub.srt` |
| Chép lời ra .srt | `transcribe in.mp4 sub.srt --lang vi` (đã có sẵn `faster-whisper` trong `venv`) |
| Nén dung lượng | `compress in.mp4 out.mp4 --crf 28` |
| Tách audio | `audio in.mp4 out.mp3` |
| Trích khung hình | `frames in.mp4 thư_mục --fps 1` |

Thêm `--overwrite` nếu người dùng đồng ý ghi đè file đầu ra đã tồn tại (script vẫn chặn ghi đè trực tiếp file đầu vào).

Có thể kết hợp nhiều bước bằng cách nối đầu ra của lệnh này làm đầu vào của lệnh sau
(ví dụ: `remove-silence` → `transcribe` → `subtitles` → `resize --preset 9:16`).
Dùng file trung gian đặt tên rõ ràng trong `output/`, xong việc thì xoá file trung gian.

## Kết hợp với MCP Server `video-ai-editor` (Chế độ Hybrid)

Dự án chạy song song 2 chế độ trên cùng gói **Claude Pro** (không cần `ANTHROPIC_API_KEY`):

1. **Chế độ Edit Tự Do (`video-edit` skill / MCP `quick_*`):**
   - Dùng `edit_video.py` hoặc MCP tools `quick_video_info`, `quick_edit_video`, `quick_extract_frames`
     khi người dùng yêu cầu thao tác cụ thể/tự do: cắt đoạn, nối clip, tăng/giảm tốc, crop 9:16,
     chèn chữ, gắn logo, thêm nhạc nền, cắt khoảng lặng, chép lời `.srt`, gắn phụ đề, nén, tách audio.
2. **Chế độ Style-Profile Pipeline (10 MCP tools còn lại):**
   - Dùng `learn_style_profile`, `plan_video_edit`, `render_video`, `run_quality_control`, `run_batch_jobs`
     khi người dùng muốn học phong cách từ video mẫu thành Profile 5 file, dựng Hook–Main–Ending
     kèm karaoke/keyword highlight + sidechain ducking + QC 8 hạng mục + Auto-Export.
   - Có thể phối hợp cả hai: ví dụ dùng `remove-silence` hoặc `cut` sơ bộ bằng `video-edit` trước,
     hoặc dùng `quick_extract_frames` để kiểm tra trực quan thành phẩm sau khi `render_video`.

## Giới hạn cần nói thật với người dùng

- **Claude không xem được video trực tiếp.** Chỉ làm việc qua thông số kỹ thuật, bản chép lời và khung
  hình trích ra. Với yêu cầu như "cắt đoạn hay nhất", hãy dựa vào bản chép lời hoặc nhờ người dùng cho mốc
  thời gian, đừng giả vờ đã "xem" video.
- Hiệu ứng phức tạp (chuyển cảnh cầu kỳ, motion graphics, chỉnh màu tinh tế) nên khuyên dùng phần mềm dựng
  chuyên dụng, hoặc chỉ làm bản đơn giản.
- Cắt bằng `cut` mã hoá lại video nên chính xác từng khung hình nhưng tốn thời gian hơn với video dài.

## Xử lý sự cố thường gặp

- **Chữ tiếng Việt bị lỗi dấu/ô vuông khi dùng `text` hoặc `subtitles`**: script tự tìm font Unicode
  (`assets/fonts/` hoặc `C:/Windows/Fonts/arial.ttf`), hoặc bạn truyền font rõ ràng bằng
  `--font` (Windows: `C:/Windows/Fonts/arial.ttf`; macOS: `/Library/Fonts/Arial.ttf`; Linux:
  `/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf`).
- **`remove-silence` cắt quá nhiều hoặc quá ít**: tăng `--noise` (ví dụ `-25`) để coi nhiều đoạn là im lặng hơn;
  giảm (ví dụ `-40`) để chỉ cắt đoạn thật sự lặng. Tăng `--pad` nếu bị cụt đầu/đuôi câu.
- **Video không có audio** thì `speed`, `concat`, `music` vẫn chạy; `remove-silence` và `audio` sẽ báo lỗi.
- **Lệnh chạy lâu**: video 4K hoặc dài sẽ chậm; cân nhắc `resize --preset 720p` hoặc làm thử đoạn ngắn trước.

## Khi cần làm ngoài các lệnh có sẵn

Tự viết lệnh FFmpeg qua `subprocess` (lấy đường dẫn binary từ `core.media_tools.resolve_ffmpeg_bin()`,
truyền danh sách tham số, không nối chuỗi shell), luôn thêm `-y` chỉ khi đã chắc file đầu ra là file mới,
và mã hoá `-c:v libx264 -pix_fmt yuv420p -c:a aac` để video phát được trên mọi thiết bị. Nếu thao tác đó
hay lặp lại, đề xuất thêm thành lệnh con mới trong `core/quick_editor.py`.
