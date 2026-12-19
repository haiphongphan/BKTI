# BKTI – Bach Khoa Type Indicator

**BKTI** là bài trắc nghiệm tính cách mang tính giải trí dành cho sinh viên Bách khoa, lấy cảm hứng châm biếm từ MBTI. Trả lời 21 câu hỏi trong khoảng 3–5 phút, bạn sẽ biết mình giống hình mẫu sinh viên Bách khoa nào nhất.

Dự án do Ban Truyền thông, Đoàn – Hội khoa Khoa học và Kỹ thuật Máy tính thực hiện, với mong muốn mang lại chút niềm vui cho sinh viên, đặc biệt là các bạn năm nhất.

🌐 Trang web: <https://bkti.id.vn>

> BKTI chỉ để giải trí, không có giá trị chẩn đoán tâm lý và không nên dùng để xin việc.

## Giới thiệu

### Cách tính kết quả

Bài khảo sát có 3 trục, mỗi trục 7 câu, mỗi câu 2 đáp án. Ở mỗi trục, bên nào được chọn nhiều hơn sẽ cho ra một chữ cái:

| Trục | Lựa chọn 1 | Lựa chọn 2 |
|---|---|---|
| Giao tiếp | **F** – Flexer (người hay nói) | **G** – Ghoster (người im lặng) |
| Chuyên môn | **V** – Vibecoder (nhờ AI viết code) | **H** – Handmade (tự gõ từng dòng) |
| Thói quen | **C** – Chữa lành | **M** – Mutant (càng sát deadline càng nhanh) |

Ghép 3 chữ cái lại được 1 trong 8 tính cách:

| Mã | Tính cách | Mã | Tính cách |
|---|---|---|---|
| FVC | Cô bé đi lạc | GVC | TKKA (Thủ khoa khối A) |
| FHC | LGBT | GHC | SVN8 |
| FVM | ONFA | GVM | Núi Rừng MTV |
| FHM | Tối đa Verstappen | GHM | BUGS |

Ngoài ra còn 2 tính cách ẩn, bạn phải tự tìm trên trang web.

### Tính năng

- Làm bài miễn phí, ẩn danh, không cần tài khoản.
- Trang kết quả có mô tả, hình minh họa linh vật Mochi, nhạc riêng và biểu đồ theo từng trục.
- Lưu kết quả thành ảnh để chia sẻ.
- Bảng xếp hạng các tính cách phổ biến nhất.
- Thứ tự câu hỏi và đáp án được xáo trộn mỗi lần làm.

## Công nghệ

| Phần | Công nghệ |
|---|---|
| Frontend | React 19, TypeScript, Vite, Chart.js |
| Backend | FastAPI, SQLModel, SlowAPI (giới hạn số lần gửi) |
| Database | PostgreSQL 16 |
| Triển khai | Vercel (frontend), Render (backend), hoặc Docker Compose + nginx |

```text
Trình duyệt ──▶ Frontend (React) ──/api──▶ Backend (FastAPI) ──▶ PostgreSQL
```

### Cấu trúc thư mục

```text
backend/app/
  routers/        API câu hỏi, nộp bài, bảng xếp hạng
  data/           Dữ liệu câu hỏi, đáp án, tính cách (CSV)
  seed_data.py    Nạp dữ liệu CSV vào database
frontend/
  src/page/       Các trang: chủ, làm bài, kết quả
  src/elements/   Thành phần dùng chung
  public/         Hình ảnh và nhạc
.github/workflows/  CI và tác vụ giữ backend trên Render hoạt động
```

## Chạy bằng Docker

Cần Docker và Docker Compose. Ở thư mục gốc:

```bash
cp .env.example .env
docker compose up --build -d
```

Lần đầu chạy, nạp dữ liệu câu hỏi:

```bash
docker compose exec backend sh -c 'DATABASE_URL="postgresql+psycopg2://${DATABASE_URL#postgresql://}" python app/seed_data.py'
```

Mở <http://localhost:8080>. Nếu port bị chiếm, đổi `FRONTEND_PORT` trong `.env` rồi chạy lại `docker compose up -d`.

> ⚠️ Lệnh nạp dữ liệu **xóa toàn bộ dữ liệu cũ**, kể cả kết quả người dùng đã làm, rồi tạo 30 kết quả mẫu cho bảng xếp hạng. Không chạy trên database thật.

Lệnh hay dùng:

```bash
docker compose ps             # xem trạng thái
docker compose logs -f        # xem log
docker compose up -d          # bật lại, không build
docker compose up --build -d  # build lại sau khi đổi code
docker compose down           # dừng, giữ dữ liệu
docker compose down -v        # dừng và xóa database
```

Ghi chú vận hành và cách xử lý sự cố: [README_nghia.md](README_nghia.md).

## Chạy trên máy (không dùng Docker)

Cần Python 3.12, Node.js 22 và PostgreSQL.

### 1. Backend

```bash
createdb bkti_db
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Sửa `DATABASE_URL` trong `backend/.env` theo tài khoản PostgreSQL của bạn. Sau đó nạp dữ liệu (thay `user`, `password` cho đúng, và đọc cảnh báo xóa dữ liệu ở phần Docker):

```bash
DATABASE_URL='postgresql+psycopg2://user:password@localhost:5432/bkti_db' python app/seed_data.py
```

Chạy server:

```bash
uvicorn app.main:app --reload
```

API chạy ở <http://localhost:8000>, tài liệu API ở <http://localhost:8000/docs>.

### 2. Frontend

Mặc định `npm run dev` gọi tới **backend thật trên Render**, nên bài làm thử sẽ được tính vào bảng xếp hạng thật. Để dùng backend trên máy, tạo file `frontend/.env.development.local`:

```bash
cd frontend
echo 'VITE_API_BASE_URL=http://localhost:8000' > .env.development.local
npm ci
npm run dev
```

Mở <http://localhost:5173>.

### Chạy cả hai cùng lúc

Sau khi cài đặt xong hai phần trên, chạy ở thư mục gốc (macOS/Linux):

```bash
./run.sh
```

## Biến môi trường

| Biến | Nơi đặt | Ý nghĩa |
|---|---|---|
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | `.env` | Tài khoản và tên database cho Docker |
| `FRONTEND_PORT` | `.env` | Port mở trang web trên máy, mặc định `8080` |
| `DATABASE_URL` | `backend/.env` | Chuỗi kết nối PostgreSQL |
| `ENVIRONMENT` | Môi trường của server | Đặt `production` để tắt trang `/docs` |
| `VITE_API_BASE_URL` | `frontend/.env.*` | Địa chỉ backend mà frontend gọi tới |

Không commit file `.env` chứa mật khẩu thật.

## API

| Phương thức | Đường dẫn | Chức năng |
|---|---|---|
| GET | `/questions` | Lấy danh sách câu hỏi đã xáo trộn |
| POST | `/quiz/submit` | Nộp bài, trả về tính cách (tối đa 5 lần/phút) |
| GET | `/quiz/ranking` | Lấy bảng xếp hạng |
| POST | `/quiz/secret-submit/{code}` | Ghi nhận tính cách ẩn (tối đa 5 lần/phút) |
| GET | `/api/health` | Kiểm tra server còn hoạt động |

Khi gọi qua Vercel hoặc nginx, thêm tiền tố `/api`, ví dụ `/api/questions`.

## Kiểm tra trước khi push

CI chạy lint, build, kiểm tra cú pháp Python và quét lỗ hổng thư viện. Có thể kiểm tra trước phần frontend:

```bash
cd frontend
npm run lint
npm run build
npm audit --audit-level=high
```

## Lệnh tiện ích

Chuyển ảnh PNG sang WebP (chạy trong `frontend`):

```bash
npx --yes sharp-cli -i ./public/image/mochi/*.png -o ./public/image/mochi -f webp
```

Xóa toàn bộ kết quả đã làm, không thể hoàn tác (chạy trong `psql`):

```sql
TRUNCATE TABLE user_ans RESTART IDENTITY CASCADE;
```
