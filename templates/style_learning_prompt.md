# Style Learning Prompt Template (One-Time Style Learning)

Dùng làm tham chiếu khi tinh chỉnh prompt cho `core/style_learner.py`:

## Nguyên tắc bắt buộc (Content vs. Style Separation)
1. Tuyệt đối KHÔNG lưu lời thoại, tên riêng, đường dẫn file, hay timestamp tuyệt đối của video mẫu.
2. Chỉ trích xuất quy tắc tái sử dụng:
   - `pacing`: `cuts_per_minute_target`, `avg/min/max_shot_duration_sec`, `silence_threshold_db`, `silence_padding_ms`
   - `structure`: `hook_duration_sec`, `hook_strategy`, `main_content_pattern_interrupt_sec`, `ending_cta_duration_sec`
   - `subtitle_rules`: `font_family`, `font_size_px_1080w`, `primary_color`, `highlight_color`, `position`, `animation`, `max_words_per_line`, `max_lines`
   - `transition_rules`: `primary_cut_style`, `allowed_transitions`, `camera_movement`, `cut_on_beat`
   - `color_grading`: `style_label`, `brightness`, `contrast`, `saturation`, `gamma`, `temperature_shift`, `sharpen_amount`
   - `audio_rules`: `target_voice_lufs`, `bgm_mood_tags`, `bgm_base_volume_db`, `ducking`, `fade_in_ms`, `fade_out_ms`, `sfx_triggers`
