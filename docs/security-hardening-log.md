# Nhật ký sửa lỗi và hardening backend BKTI

Ngày ghi: 2026-12-11. Nhánh: `feat/hardening` (5 commit, chưa push, chưa lên Render).

Tài liệu này kể lại **vì sao** code ở trạng thái hiện tại, không chỉ nó làm gì. Phần lớn là về rate limit và ban, vì đó là phần đã đổi hướng nhiều nhất.

**Cách đọc nguồn gốc của từng quyết định:**

| Nhãn | Nghĩa |
|---|---|
| `[chat này]` | Bạn nói trực tiếp trong cuộc trò chuyện này. |
| `[Git]` | Có bằng chứng trong lịch sử commit hoặc docstring của repo. |
| `[suy ra]` | Suy ra từ code. Các đoạn chat khác trước đây của bạn không nằm trong tay người viết file này, nên mục này cần bạn đối chiếu lại và sửa nếu sai. |

---

## 1. Tóm tắt

- Rate limit cũ **né được bằng cách đổi header** (`X-Forwarded-For`, `X-Client-ID`). Đã vá bằng cách chỉ tin phần IP do proxy của mình ghi (`TRUSTED_PROXY_HOPS`).
- Phát hiện thêm khi chạy thử thật: **uvicorn tự ghi đè IP** bằng header giả. Đã tắt bằng `--no-proxy-headers`.
- API nhận bài nộp bậy (thiếu câu, đáp án lạ) và lỗi 500 ở vài chỗ. Đã thêm validation, đã tách phần chấm điểm để test.
- Từ 0 test lên **47 test**, chạy trong CI. Có thử trên Postgres thật và qua nginx thật.
- Production **từ chối khởi động** nếu quên đặt `TRUSTED_PROXY_HOPS` (chốt chặn trong `config.py`).
- Đã load test bằng k6: chịu 100 người mới/giây với p95 16 ms và 0 lỗi, hỏng ở mức cao hơn nhiều so với nhu cầu thật (mục 7).
- Cloudflare **không dùng** (quyết định của bạn, để tiết kiệm thời gian setup). Cái giá phải trả nằm ở mục 2.4.

---

## 2. Rate limit và ban

### 2.1 Các phương án đã từng có, theo thứ tự thời gian

| # | Phương án | Nguồn | Vấn đề |
|---|---|---|---|
| A | Khóa limiter = phần tử **đầu tiên** của `X-Forwarded-For` (commit `8bede13`, 2026-08-15 "auto ban") | `[Git]` | Client tự gửi header này, đổi mỗi request là mỗi lần một "người mới". Né được cả limit lẫn ban. |
| B | Khóa = IP của socket, uvicorn `ProxyHeadersMiddleware` + cờ `TRUST_PROXY`, thêm limit mặc định 90/phút (commit `5717ddd`, 2026-08-15 "cloudflare configs + security updates") | `[Git]` | Docstring ghi rõ vì sao bỏ A: "Attacker có thể xoay header đó để mỗi request là một client mới". Hướng đúng, nhưng sau đó nhánh `nghia` lại có limiter kiểu A+ (xem C). |
| C | Khóa = `IP:X-Client-ID`, IP lấy từ `X-Forwarded-For` (có trên `nghia` và `main`) | `[Git]` | Cả hai phần đều do client khai. **Docstring của `ban.py` nói "ban theo IP socket" nhưng code thật gọi limiter kiểu C**: tài liệu và code mâu thuẫn nhau. |
| D | Cloudflare gắn header bí mật `X-Origin-Secret`, backend chỉ tin `CF-Connecting-IP` khi secret khớp; thêm 1 worker, `/api/health` mở cho keep-alive | `[Git]` docstring + stash `[suy ra]` | Thiết kế tốt, **nhưng chưa bao giờ được commit** (chỉ nằm trong stash). Đã commit tạm vào nhánh này (`7f6c7ab`) rồi gỡ ra (`c972ef1`). Bỏ vì phải setup Cloudflare, xem 2.3. |
| E | **Hiện tại**: `TRUSTED_PROXY_HOPS` + `--no-proxy-headers` | `[chat này]` | Xem 2.2 và 2.4. |

### 2.2 Cách hoạt động hiện tại

1. **Xác định IP** (`backend/app/limiter.py`, `resolve_client_ip`):
   - `TRUSTED_PROXY_HOPS=0`: dùng IP của socket, bỏ qua mọi header.
   - `TRUSTED_PROXY_HOPS=N`: lấy phần tử thứ N **tính từ bên phải** của `X-Forwarded-For`. Mỗi proxy tin cậy nối IP nó thấy vào *cuối* chuỗi, nên phần client tự thêm vào bên trái đều bị bỏ qua.
   - Không đủ phần tử hoặc không phải IP hợp lệ thì dùng IP socket. Không bao giờ đọc `X-Client-ID`.
2. **Rate limit** (SlowAPI): `/quiz/submit` và `/quiz/secret-submit` giới hạn 5 lần/phút theo IP ở trên.
3. **Ban** (`backend/app/ban.py`): 5 lần bị 429 trong 60 giây thì khóa IP 10 phút (trả 403). Lưu trong RAM của tiến trình.
4. **uvicorn chạy `--workers 1 --no-proxy-headers`** (Dockerfile, `run.sh`, `run.bat`, README).

Giá trị `TRUSTED_PROXY_HOPS` theo môi trường:

| Môi trường | Giá trị | Ghi chú |
|---|---|---|
| Chạy local không proxy | 0 | Mặc định. |
| Docker Compose (nginx đứng trước) | 1 | Đã đặt sẵn trong `docker-compose.yml`. |
| Render | 1 là giả định ban đầu | **Chưa xác minh**, xem 2.5. |

### 2.3 Các quyết định và lý do

| Quyết định | Lý do | Nguồn |
|---|---|---|
| Không dùng Cloudflare | Tiết kiệm thời gian setup, dành cho việc khác quan trọng hơn. | `[chat này]` |
| Không tin `X-Forwarded-For` phần tử đầu và bỏ `X-Client-ID` khỏi khóa | Hai thứ này client tự khai, đổi giá trị là né được. Đây là lý do bỏ phương án A và C. | `[Git]` |
| Chỉ chạy 1 worker, ban lưu trong RAM | Ban nằm trong bộ nhớ của từng tiến trình, nhiều worker thì mỗi worker đếm riêng. Docstring `ban.py` đã nêu giới hạn này. | `[Git]` |
| Không dùng Redis (dù đã đề xuất lúc đầu) | Với 1 worker, Redis chỉ thêm một dịch vụ phải vận hành mà chưa mang lại lợi ích. Chỉ cần nếu sau này tăng worker hoặc chạy nhiều instance. | Đề xuất của Claude hạ ưu tiên Redis sau khi đọc code; bạn không phản đối và chọn bỏ Cloudflare, nên Redis chưa làm. Chưa phải quyết định tường minh của bạn. |
| Chạy và test local trước, chưa động tới Render | Chỉ 1 người trong nhóm có quyền vào Render, và không muốn load test hay đổi cấu hình trên bản đang chạy thật. | `[chat này]` |
| Làm trên nhánh riêng, chưa push | Nếu Render tự deploy từ `main`, cấu hình proxy sai có thể khóa cả trang. | Đề xuất của Claude; bạn đồng ý chạy local trước, chưa nói về việc push. |
| Tắt `--proxy-headers` của uvicorn | Phát hiện khi chạy thật: uvicorn tin `X-Forwarded-For` từ `127.0.0.1` và ghi đè IP trước khi code chạy, làm hỏng cả cơ chế. | phát hiện khi smoke test |

### 2.4 Trade-off của cách hiện tại

**Điều được:** không phụ thuộc dịch vụ ngoài, tự kiểm chứng được, đổi header giả không né được (có test và đã thử bằng curl).

**Điều mất, và rủi ro cần biết:**

1. **Phải đặt đúng số hop.** Đây là rủi ro lớn nhất.
   - Đặt *thấp hơn* thực tế (ví dụ để 0 trên Render): mọi người dùng thấy cùng IP của proxy, nên 5 lần nộp/phút của **cả hệ thống** là hết, rồi cả trang bị ban 10 phút.
   - Đặt *cao hơn* thực tế: lại bị giả mạo IP.
   - **Chốt chặn:** phương án D từng bắt buộc `ORIGIN_SECRET` ở production. Phương án hiện tại có chốt tương đương: `ENVIRONMENT=production` mà không đặt tường minh `TRUSTED_PROXY_HOPS` thì app **không khởi động** và in thông báo rõ ràng (`backend/app/config.py`, có test). Hệ quả khi deploy: người phụ trách Render phải đặt biến này trước, nếu không bản mới sẽ không chạy. Giá trị đặt sai (thay vì quên) thì chốt này không bắt được.
2. **Mất lớp chống DDoS.** Docstring `ban.py` đã ghi: "Đây là lớp phụ; DDoS thật cần Cloudflare trước origin". Cách hiện tại chỉ chống spam ở tầng ứng dụng, một nguồn tấn công thật vẫn đánh thẳng vào origin trên Render.
3. **Ban mất khi restart.** Render free ngủ sau 15 phút không có request, workflow `keep-alive.yml` ping mỗi 5 phút để tránh. Mỗi lần restart là mọi ban và đếm vi phạm về 0.
4. **Không scale ngang.** Một worker, một instance. Chấp nhận được vì xử lý là async và nặng về I/O, nhưng đó là trần hiện tại.
5. **IP chung là rủi ro công bằng, chưa đo.** Bỏ `X-Client-ID` khỏi khóa nghĩa là mọi người sau cùng một IP (Wi-Fi trường, ký túc xá, mạng di động dùng chung CGNAT) chia nhau 5 lần nộp/phút và cùng chịu một lệnh ban. Với trang của sinh viên Bách khoa, tình huống cả lớp làm bài cùng lúc là có thể xảy ra. Tôi chưa có số liệu, đây là giả thuyết cần theo dõi: sau khi lên Render, đếm tỉ lệ 429 và 403 trong log.
6. **Chỉ ban theo IP**, không theo thiết bị hay tài khoản. Người dùng đổi IP (4G, VPN) vẫn thoát ban.

### 2.5 Điều chưa được kiểm chứng

- **Render đặt IP thật ở đâu trong `X-Forwarded-For`?** Chưa có tài liệu chính thức. Forum Render mâu thuẫn: có bài nói Render chỉ nối thêm vào header client gửi, một nhân viên nói IP đầu là IP thật. Nếu Render còn thêm một lớp proxy nữa thì số hop phải là 2, không phải 1.
- **Cách kiểm tra khi deploy:** để `TRUSTED_PROXY_HOPS=1`, nộp một bài từ điện thoại dùng 4G, đọc dòng log `[CLIENT]: <ip>`. Đúng IP của điện thoại thì đúng, thấy IP lạ như `162.158.x.x` thì thử 2.
- **Lệnh start trên Render** có đang dùng `--no-proxy-headers` không (phụ thuộc cấu hình của bạn trong nhóm).

### 2.6 Đã thử gì và kết quả

- **Test tự động** (`backend/tests/`): hàm xác định IP, `BanStore`, xoay header giả không né được limit trong cả hai chế độ (hop 0 và hop 1), một IP bị ban còn IP khác dùng bình thường.
- **Thử phá có chủ đích** (mutation): cố tình đổi code sang "lấy phần tử đầu" thì 3 test fail đúng như mong đợi; sau đó khôi phục.
- **Chạy thật bằng uvicorn trên Postgres local:** 5 request đầu `201`, sau đó `429`, rồi `403` (còn 599 giây) với header giả xoay mỗi lần.
- **Chạy qua nginx thật trong Docker Compose:** 8 request với header giả, 5 qua và 3 bị `429`, log backend chỉ thấy một IP duy nhất (cổng Docker `172.18.0.1`).
- **Load test k6:** xem mục 7.
- **Chưa thử:** Render thật, nhiều hơn một lớp proxy.

---

## 3. Các lỗi khác đã sửa

| Lỗi | Hậu quả trước đó | Cách sửa |
|---|---|---|
| `QuizSubmit` không kiểm tra gì (`Dict[str, str]`, `int()` trần) | Bài thiếu câu hoặc id lạ cho ra kết quả tùy ý, giá trị không phải số gây 500 | Kiểm tra đủ đúng bộ câu hỏi, đáp án thuộc đúng câu, id là số, giới hạn kích thước payload; sai thì 422 |
| Thiếu dữ liệu `Personality` | Gọi `.code` trên `None` gây 500, và bản ghi đã ghi vào DB thành mồ côi | Tra tính cách **trước** khi ghi; thiếu thì trả lỗi gọn và không ghi gì; chưa seed câu hỏi thì 503 |
| `/quiz/secret-submit/{code}` nhận mọi mã tính cách | Ai cũng cộng được lượt cho bất kỳ tính cách nào, làm lệch bảng xếp hạng | Chỉ nhận `LMAO` và `NSFW` (đúng hai mã frontend gọi) |
| `/test-db` luôn trả "thành công" | Không hỏi DB, nên DB hỏng vẫn báo OK | Thay bằng `/api/health/db` chạy `SELECT 1`, hỏng thì 503 |
| `python -m app.seed_data` lỗi `ModuleNotFoundError` | Hướng dẫn trong README và Docker không chạy được | Sửa import thành `app.models`, `app.config` |
| `SQLAlchemy 2.1` mặc định dùng driver `psycopg` v3 | Seed lỗi vì `requirements.txt` không ghim phiên bản | Chỉ định rõ `postgresql+psycopg2` trong `seed_data.py` (việc ghim version vẫn còn mở, xem mục 6) |
| Không có test | Không có gì chặn việc sửa sai | 40 test, chạy trong CI (`backend/requirements-dev.txt`) |

**Về chấm điểm:** phần chấm điểm được tách ra `backend/app/scoring.py` để test. Kết quả cho người dùng **không đổi**, đã đối chiếu với đúng thuật toán cũ trên 3000 bài nộp ngẫu nhiên.

---

## 4. Vấn đề dữ liệu chưa giải quyết: `answer.csv` lệch

Quy tắc chấm hiện tại: đáp án có id lẻ thuộc phía A, id chẵn thuộc phía B. Cột `trait_code` trong `answer.csv` **không khớp** quy tắc này ở:

- Chiều 3 (câu 15 đến 21): id lẻ mang trait `M`, id chẵn mang `C`, ngược với code (lẻ = `C`).
- Câu 14: đáp án 27 mang trait `J`, nằm sai chiều.
- Câu 15: đáp án 29 mang trait `H`, cũng sai chiều.

Đọc nội dung câu 15 ("CHI MOT DEM LA DU" là kiểu Mutant) thì quy tắc chẵn/lẻ cho ra kết quả hợp lý còn cột `trait_code` thì không, nên tôi giữ nguyên cách chấm. Câu 16 và 21 chưa xác minh được. **Việc cần làm:** nhờ người viết câu hỏi xác nhận. Đừng đổi sang chấm theo `trait_code` khi chưa có xác nhận, vì nó làm đổi kết quả của người dùng.

---

## 5. Sai sót trong quá trình làm (ghi lại để không lặp lại)

- Ban đầu tôi nói repo "chưa có CI" vì phân tích trên nhánh cũ `tmp/debug-ip`. Nhánh `nghia` đã có CI (lint, build, `pip-audit`, `npm audit`, Trivy). Bài học: kiểm tra đúng nhánh trước khi kết luận.
- Tôi từng vô tình ghi đè mất một file chưa commit (`limiter.py`) khi hoàn tác một phép thử. Đã viết lại đúng nội dung và kiểm tra bằng test. Từ đó các phép thử làm trên bản sao.
- Test pytest ban đầu **không bắt được** lỗi uvicorn ghi đè IP, vì test không đi qua uvicorn. Chỉ chạy thật mới thấy. Bài học: với phần mạng, test đơn vị chưa đủ.
- Cột `trait_code` ban đầu tôi định dùng để chấm điểm. Đọc dữ liệu thấy lệch nên đã dừng, xem mục 4.
- Tôi từng báo kết quả k6 đã lưu ở `loadtest/results/run1.json` mà không kiểm tra. File không tồn tại vì k6 trong container không có quyền ghi vào thư mục của host (`permission denied`). Cách sửa là thêm `--user "$(id -u):$(id -g)"` khi chạy.
- Tôi gợi ý đẩy load test tới 1500 người mới/giây mà không hỏi trước quy mô thật của ứng dụng. Với khoảng 10 lượt làm bài mỗi ngày, các mức đó mất thời gian mà không có ích. Bài học: hỏi tải dự kiến trước khi thiết kế phép đo.

---

## 6. Việc còn mở

1. ~~Thêm chốt chặn khi chạy production~~ **Đã xong** (mục 2.4, điểm 1). Còn lại: báo người phụ trách Render đặt `ENVIRONMENT=production` cùng `TRUSTED_PROXY_HOPS` trước khi deploy bản này.
2. Xác minh số hop trên Render bằng cách ở mục 2.5, rồi nhờ bạn trong nhóm đặt biến môi trường và kiểm tra lệnh start có `--no-proxy-headers`.
3. Theo dõi tỉ lệ 429 và 403 sau khi deploy để biết rủi ro IP dùng chung có thật không (mục 2.4, điểm 5).
4. Ghim phiên bản `requirements.txt`, Dockerfile chạy bằng user thường.
5. Load test k6 **đã xong** (mục 7). Metrics (Prometheus, Grafana) hạ ưu tiên: với tải thật cỡ chục lượt mỗi ngày, log hiện có là đủ.
6. Xác nhận lại dữ liệu `answer.csv` (mục 4).
7. **Cảnh báo vận hành:** `python -m app.seed_data` **xóa toàn bộ các bảng rồi nạp lại** (hàm `clear_all_tables`). Chạy nhầm trên môi trường thật sẽ mất toàn bộ bảng xếp hạng.

---

## 7. Load test: đo gì và đọc thế nào

Kịch bản: `loadtest/quiz.js` (k6). Mỗi "sinh viên" có IP riêng, gọi `GET /questions`, `POST /quiz/submit`, 30% gọi thêm `GET /quiz/ranking`. Song song có một "kẻ tấn công" dùng một IP duy nhất, xoay `X-Forwarded-For` và `X-Client-ID`. Chạy trên cùng một máy dev (WSL2, Docker Compose, 1 worker, Postgres 16), k6 chạy chung máy nên số liệu là mức tối thiểu của máy này, không phải của Render.

**`PEAK_RATE` là số người MỚI bắt đầu mỗi giây, không phải số người làm đồng thời.** Một người thật làm bài khoảng vài phút (giả định 4 phút), nên số người đồng thời xấp xỉ tốc độ đến nhân thời gian làm bài.

| `PEAK_RATE` | p95 của sinh viên | Lỗi | Ngưỡng | Ghi chú |
|---|---|---|---|---|
| 5 | 20,7 ms | 0% | ✓ | Lần chạy thử kịch bản |
| 100 | 16,1 ms | 0% (0/20385) | ✓ | 8824 lượt hoàn tất, k6 cần tối đa 7 VU |
| 300 | 13,55 s | 25,5% | ✗ | Hỏng |
| 600 | 14,26 s | 29,7% | ✗ | k6 đã bỏ phần lớn lượt (`dropped_iterations`), không còn là mức 600 thật |
| 1000 | 14,92 s | 33,1% | ✗ | Như trên |
| 1500 | 14,03 s | 34,6% | ✗ | Như trên |

**Điểm bắt đầu hỏng** ước lượng khoảng 120 đến 140 người mới/giây, đọc từ lúc số VU của k6 bắt đầu tăng ở lần chạy 300. Đây là ước lượng, chưa đo chính xác.

**Nguyên nhân (từ log backend, chỉ phủ lần chạy cuối):** `QueuePool limit of size 10 overflow 5 reached, connection timed out, timeout 10.00`. Pool kết nối DB cạn nên request lỗi 500 sau 10 giây chờ, khớp với p95 khoảng 14 giây. Lỗi nằm ở `/quiz/submit` và `/quiz/ranking`, trong lúc CPU của backend rảnh. Mới giải thích được khoảng một nửa số request lỗi, phần còn lại chưa rõ nguyên nhân. Giả thuyết chưa kiểm chứng: cache ranking hết hạn thì nhiều request cùng chạy truy vấn nhóm số liệu một lúc.

**Kẻ tấn công:** ở mọi mức, chỉ 0 đến 5 request lọt qua trong khoảng 1200, phần còn lại bị 429 hoặc 403. Rate limit và ban hoạt động đúng cả khi server đang quá tải.

**Cách diễn giải cho quy mô thật.** Theo thông tin một người bạn trong nhóm cung cấp (chưa tự kiểm chứng), từ tháng 9 đến giữa tháng 12 có hơn 1000 lượt làm bài, tức trung bình khoảng 10 lượt mỗi ngày. Hệ thống chịu được 100 người mới mỗi giây, dư hàng nghìn lần so với đỉnh hợp lý. Vì vậy **không tối ưu pool DB** (không có lợi ích thực tế). Nếu sau này tải tăng, hướng xử lý theo thứ tự: tăng `pool_size`, giảm `pool_timeout` để lỗi nhanh (503) thay vì treo 10 giây, chặn việc nhiều request cùng chạy truy vấn ranking khi cache hết hạn.

**Điều chưa đo:** nhiều người cùng một IP (phòng máy, Wi-Fi trường) bị giới hạn 5 lần mỗi phút. Với tải cỡ chục lượt mỗi ngày, rủi ro này chỉ đáng lo khi có thông báo làm cả lớp bấm cùng lúc.

Cách chạy lại: `loadtest/README.md`.

---

## 8. Cách chạy lại các kiểm tra

```bash
# Test tự động
cd backend && pip install -r requirements-dev.txt && python -m pytest -q

# Stack đầy đủ (nginx -> backend -> postgres), cần bật Docker Desktop
cp .env.example .env
docker compose up --build -d
docker compose exec backend python -m app.seed_data

# Thử spam với header giả: dùng test thật thay vì curl tay, vì thân request phải đủ 21 đáp án
# hợp lệ mới được tính vào rate limit (body sai bị 422 trước khi tới limiter).
cd backend && python -m pytest -q tests/test_client_ip.py -v
```
