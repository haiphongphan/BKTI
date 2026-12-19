# Load test bằng k6

Kịch bản `quiz.js` mô phỏng sinh viên làm bài (tải câu hỏi, nộp bài, xem xếp hạng) và một kẻ tấn công
dùng một IP, xoay header giả. Kết quả đã đo và cách đọc: `docs/security-hardening-log.md`, mục 7.

**`PEAK_RATE` là số người MỚI bắt đầu mỗi giây**, không phải số người đang làm đồng thời.
Với tải thật của khoa (khoảng chục lượt mỗi ngày), mức 5 đến 100 là đủ; các mức cao hơn chỉ để tìm trần.

## Chạy

Cần Docker. Không cần cài k6 (dùng image `grafana/k6`). Dựng stack riêng để không làm bẩn DB đang dùng:

```bash
cd <thư mục gốc repo>
cp .env.example .env            # nếu chưa có
FRONTEND_PORT=18080 docker compose -p bkti-load up --build -d
FRONTEND_PORT=18080 docker compose -p bkti-load exec backend python -m app.seed_data   # xóa bảng của stack này

mkdir -p loadtest/results
docker run --rm -i --user "$(id -u):$(id -g)" --network bkti-load_default \
  -v "$PWD/loadtest:/loadtest" \
  grafana/k6 run -e BASE_URL=http://backend:8000 -e PEAK_RATE=20 \
  --summary-export=/loadtest/results/p20.json /loadtest/quiz.js
```

- `--user ...` cần để k6 ghi được file kết quả vào thư mục của bạn (không có thì bị `permission denied`).
- `-e` phải đặt **sau** chữ `run`.
- Ban lưu trong RAM của backend và kéo dài 10 phút. Muốn đếm lại từ đầu giữa hai lần chạy:
  `FRONTEND_PORT=18080 docker compose -p bkti-load restart backend`.

## Dọn

```bash
FRONTEND_PORT=18080 docker compose -p bkti-load down -v   # xóa stack tải và dữ liệu của nó
```

## Đọc kết quả

| Dòng | Ý nghĩa |
|---|---|
| `✓` / `✗` ở phần THRESHOLDS | Đạt hay rớt ngưỡng (p95 dưới 500 ms, lỗi dưới 1%, kẻ tấn công lọt qua tối đa 10) |
| `{ scenario:students }` | Chỉ tính sinh viên bình thường. Dùng dòng này, không dùng dòng tổng |
| `dropped_iterations` | k6 không phát kịp tải đã đặt: tải thật thấp hơn `PEAK_RATE` |
| `attack_201/429/403` | Số request của kẻ tấn công được chấp nhận, bị giới hạn, bị ban |

k6 và server chạy chung máy nên số liệu là mức tối thiểu của máy đó. Đừng ghi như hiệu năng trên Render.
