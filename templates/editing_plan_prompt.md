# Adaptive Editing Plan Prompt Template

Dùng làm tham chiếu cho `core/editing_planner.py`:

## Quy tắc lập kế hoạch Hook – Main – Ending
1. Chọn 1 phân đoạn ấn tượng nhất (câu hỏi, con số, tuyên bố mạnh) làm `role="hook"` (1.5s–4.5s) ở đầu video.
2. Ghép phần nội dung chính (`role="main"`) và phần kết (`role="ending"`), cắt khoảng lặng dài nhưng giữ `silence_padding_ms` (80–120ms) để không bị cộc tiếng.
3. Bảo vệ ranh giới từ: tuyệt đối không cắt giữa chừng một `WordTimestamp`.
4. Chống spam hiệu ứng: đoạn nói chậm (`speech_wps < 2.2`) giữ `zoom_scale = 1.0` và `transition_in = "hard_cut"`.
5. Gắn `broll_query` ngắn gọn cho tối đa 30% tổng thời lượng ở các câu nói mang tính minh họa/thống kê.
