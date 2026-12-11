# BKTI

## Cài đặt

## Chạy bằng Docker

Cần Docker + Docker Compose.

Ở thư mục gốc:

```bash
cp .env.example .env
docker compose up --build -d
docker compose exec backend python -m app.seed_data
```

Mở: `http://localhost`  
Nếu port 80 bị chiếm, sửa `FRONTEND_PORT=8080` trong `.env` rồi `docker compose up -d`, mở `http://localhost:8080`.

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