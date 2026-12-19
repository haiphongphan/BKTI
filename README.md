# BKTI

> English version: [README.en.md](README.en.md)

Trắc nghiệm tính cách dành cho sinh viên khoa: 21 câu hỏi chia thành 3 chiều (giao tiếp, chuyên môn, thói quen),
kết quả là một trong các "tính cách" kèm biểu đồ và bảng xếp hạng.

- **Frontend:** React 19, TypeScript, Vite, phục vụ qua nginx.
- **Backend:** FastAPI (async), SQLModel, PostgreSQL 16.
- **Chạy:** Docker Compose (nginx → backend → Postgres).

```
Trình duyệt ──▶ nginx :8080 ──/api──▶ FastAPI :8000 (1 worker) ──▶ PostgreSQL
                  │                        │
                  └─ file tĩnh (React)     ├─ rate limit 5 lần nộp/phút/IP (SlowAPI)
                                           └─ tự khóa IP 10 phút sau 5 lần vi phạm
```

## Điểm kỹ thuật chính

- **Rate limit và ban không bị giả mạo bằng header.** IP lấy từ `X-Forwarded-For` ở vị trí do proxy của mình ghi
  (`TRUSTED_PROXY_HOPS`), bỏ qua phần client tự thêm. Chi tiết, đánh đổi và các phương án đã bỏ:
  [`docs/security-hardening-log.md`](docs/security-hardening-log.md).
- **Bài nộp được kiểm tra chặt:** đủ 21 câu, đáp án phải thuộc đúng câu hỏi, id phải là số; sai thì trả 422.
  Phần chấm điểm là hàm thuần (`backend/app/scoring.py`) có test đối chiếu với thuật toán cũ.
- **47 test** (`backend/tests/`) chạy trong CI cùng lint, build, `pip-audit`, `npm audit` và Trivy. Phiên bản thư viện được ghim, container chạy bằng user thường.
- **Load test k6** (`loadtest/`): chịu 100 người mới/giây với p95 16 ms và 0 lỗi trên máy dev
  (1 worker, k6 chạy chung máy). Chi tiết và giới hạn của phép đo: mục 7 của file log.

## Biến môi trường backend

| Biến | Bắt buộc | Ý nghĩa |
|---|---|---|
| `DATABASE_URL` | có | Chuỗi kết nối PostgreSQL |
| `ENVIRONMENT` | không | `development` (mặc định) hoặc `production` (tắt `/docs`, yêu cầu `TRUSTED_PROXY_HOPS`) |
| `TRUSTED_PROXY_HOPS` | **có khi `production`** | Số proxy tin cậy phía trước app: `0` chạy local, `1` sau nginx hoặc Render. Đặt sai làm cả trang bị khóa hoặc bị giả IP; app từ chối khởi động nếu thiếu |

Backend chỉ chạy **1 worker** (ban lưu trong RAM) và phải bật `--no-proxy-headers`, xem mục chạy backend bên dưới.

## Deploy lên Render (checklist)

1. Đặt `ENVIRONMENT=production` và `TRUSTED_PROXY_HOPS=1`.
2. Lệnh start có `--workers 1 --no-proxy-headers` (nếu dùng Dockerfile thì đã có sẵn).
3. Sau khi chạy: nộp một bài từ điện thoại dùng 4G, đọc log dòng `[CLIENT]: <ip>`. Đúng IP của điện thoại là đúng; thấy
   IP lạ (ví dụ `162.158.x.x`) thì thử `TRUSTED_PROXY_HOPS=2`. Render chưa có tài liệu chính thức về số hop.

## Chạy test

```bash
cd backend
pip install -r requirements-dev.txt
python -m pytest -q
```

---

## Chạy bằng Docker

Cần Docker + Docker Compose.

Ở thư mục gốc:

```bash
cp .env.example .env
docker compose up --build -d
docker compose exec backend python -m app.seed_data
```

Mở: `http://localhost:8080` (đổi bằng `FRONTEND_PORT` trong `.env`, sau đó `docker compose up -d`).

> **Cảnh báo:** `python -m app.seed_data` **xóa toàn bộ các bảng rồi nạp lại**, kể cả bảng xếp hạng. Chỉ chạy trên môi trường thử, không bao giờ chạy trên bản đang có người dùng.

### Đã có container rồi

Chỉ cần bật lại (không build lại):

```bash
docker compose up -d
```

Đổi code / Dockerfile / nginx thì build lại:

```bash
docker compose up --build -d
```

Seed chỉ cần lần đầu (hoặc khi muốn nạp lại data):

```bash
docker compose exec backend python -m app.seed_data
```

Lệnh hay dùng:

```bash
docker compose ps
docker compose logs -f
docker compose down          # dừng, giữ data DB
docker compose down -v       # dừng + xóa volume DB (mất data)
```

---

## Chạy backend (local)

`cd backend`

### venv

`python3 -m venv .venv`  
`source .venv/bin/activate`

### Thư viện

`pip3 install -r requirements.txt`

### PostgreSQL

Cài postgres trước.  
Cấu hình `backend/.env` (xem `backend/.env.example`).

```bash
psql -d postgres
DROP DATABASE bkti_db;
CREATE DATABASE bkti_db;
\q
```

### Nạp data

Từ thư mục `backend` (đã activate venv):

`python -m app.seed_data`

### Khởi tạo

`uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1 --no-proxy-headers`

> Ban/rate limit lưu trong RAM nên chỉ chạy **1 worker**. `--no-proxy-headers` là bắt buộc: uvicorn mặc định tự ghi đè IP bằng `X-Forwarded-For` từ `127.0.0.1`, làm hỏng việc xác định IP. IP do `TRUSTED_PROXY_HOPS` quyết định (0 = local, 1 = sau nginx/Render). Đặt sai thì mọi người dùng chung một IP hoặc bị giả mạo IP, xem `backend/app/limiter.py`.

## Chạy frontend (local)

`cd frontend`

### Tải thư viện

`npm install`

### Chạy frontend

`npm run dev`  
Mở: `http://localhost:5173/`

## Cách chạy cả hai local

Ở thư mục gốc: `./run.sh`

## Convert image to webp
`npx --yes sharp-cli -i ./public/image/mochi/*.png -o ./public/image/mochi -f webp`

## Remove database
`TRUNCATE TABLE user_ans RESTART IDENTITY CASCADE;`