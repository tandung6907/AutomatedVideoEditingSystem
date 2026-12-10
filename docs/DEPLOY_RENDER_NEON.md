# Hướng dẫn Deploy Miễn phí (Render.com + Neon PostgreSQL)

Hướng dẫn này giúp bạn đưa bản web **Đăng ký / Đăng nhập / Phân quyền RBAC / Profiles** lên mạng miễn phí để cả nhóm cùng truy cập và kiểm thử đồng bộ trên **cùng một cơ sở dữ liệu PostgreSQL**.

---

## Bước 1: Tạo Database PostgreSQL miễn phí trên Neon.tech

1. Truy cập [https://neon.tech](https://neon.tech) và đăng nhập bằng GitHub hoặc Google.
2. Nhấn **Create a project**:
   - Tên project: `video-ai-editor`
   - Region: chọn vùng gần nhất (ví dụ **AWS Asia Pacific (Singapore)**).
3. Sau khi tạo xong, tại mục **Connection Details**, copy chuỗi kết nối (`Connection string`), có dạng:
   ```text
   postgresql://neondb_owner:xxxxxxxx@ep-xxxx.ap-southeast-1.aws.neon.tech/neondb?sslmode=require
   ```
4. Lưu lại chuỗi này để dán vào `DATABASE_URL` ở Bước 3.

> Lưu ý: Hệ thống đã tự động chuẩn hóa `postgres://` hoặc `postgresql://` sang driver `postgresql+psycopg://` và bật `pool_pre_ping=True`, nên không cần chỉnh sửa gì thêm ở chuỗi kết nối của Neon.

---

## Bước 2: Đẩy mã nguồn lên GitHub

Mở PowerShell tại thư mục gốc `D:\Project\AutomatedVideoEditingSystem` và chạy:

```powershell
git init
git add .
git commit -m "Prepare web app for Render + Neon PostgreSQL deploy"
```

Tạo một repository mới trên GitHub (ví dụ `AutomatedVideoEditingSystem`, có thể chọn Public hoặc Private), sau đó gắn remote và push:

```powershell
git branch -M main
git remote add origin https://github.com/<TEN_GITHUB_CUA_BAN>/AutomatedVideoEditingSystem.git
git push -u origin main
```

> File `.gitignore` đã được cấu hình sẵn để không đẩy nhầm `.env`, `data/*.db`, `config/runtime_config.json` hay file video cá nhân lên GitHub.

---

## Bước 3: Deploy tự động trên Render.com bằng `render.yaml`

1. Truy cập [https://dashboard.render.com](https://dashboard.render.com) và đăng nhập bằng tài khoản **GitHub**.
2. Chọn **New +** → **Blueprint** → chọn repository `AutomatedVideoEditingSystem` vừa đẩy lên.
3. Render sẽ tự động đọc file `render.yaml` và yêu cầu bạn nhập 2 biến môi trường còn lại:
   - `DATABASE_URL`: dán chuỗi kết nối PostgreSQL từ **Neon** ở Bước 1.
   - `DEFAULT_ADMIN_PASSWORD`: nhập mật khẩu mạnh cho tài khoản `admin` (ví dụ `MyTeam@2026!`).
4. Nhấn **Apply** để Render cài đặt thư viện từ `requirements-web.txt` và khởi chạy server bằng:
   ```text
   uvicorn api.server:app --host 0.0.0.0 --port $PORT
   ```

---

## Bước 4: Kiểm tra & Chia sẻ link cho mọi người test đồng bộ

1. Khi trạng thái trên Render chuyển sang **Live**, mở link web dạng `https://video-ai-editor-web.onrender.com/`.
2. Kiểm tra endpoint `https://video-ai-editor-web.onrender.com/api/health` — trường `"database_backend"` phải hiển thị `"postgresql"`.
3. Gửi link trang chủ cho nhóm:
   - Mọi người vào trang chủ đều bắt đầu từ màn hình **Đăng ký**, tự tạo tài khoản riêng (mặc định vai trò `viewer`).
   - Bạn đăng nhập bằng tài khoản Admin (`admin` + `DEFAULT_ADMIN_PASSWORD` đã đặt ở Bước 3), vào tab **Quản trị & Phân quyền** để nâng quyền (`editor` / `admin`) hoặc khóa/mở tài khoản theo thời gian thực — tất cả thành viên đều thấy đồng bộ ngay lập tức.

> Lưu ý gói Free của Render: nếu không có ai truy cập trong 15 phút, service sẽ tạm ngủ và mất khoảng 30–50 giây để đánh thức ở lần mở lại đầu tiên; dữ liệu tài khoản vẫn giữ nguyên 100% trên Neon PostgreSQL.
