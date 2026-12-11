"""Kiểm tra IP client không thể bị giả mạo bằng header do client tự gửi."""
from app.limiter import resolve_client_ip
from tests.conftest import SECRET

VALID_BODY = {"answers": {str(i): "1" for i in range(1, 22)}}


def _ip(client, headers):
    from starlette.requests import Request

    scope = {
        "type": "http",
        "headers": [(k.lower().encode(), v.encode()) for k, v in headers.items()],
        "client": ("203.0.113.9", 1),
    }
    return resolve_client_ip(Request(scope))


def test_without_secret_uses_socket_and_ignores_xff(client):
    # dev/local: không có ORIGIN_SECRET
    assert _ip(client, {"X-Forwarded-For": "6.6.6.6"}) == "203.0.113.9"


def test_with_secret_rejects_missing_or_wrong_seal(client, secret):
    assert _ip(client, {"CF-Connecting-IP": "6.6.6.6"}) is None
    assert _ip(client, {"X-Origin-Secret": "wrong", "CF-Connecting-IP": "6.6.6.6"}) is None


def test_with_secret_trusts_cf_header_and_ignores_xff(client, secret):
    headers = {
        "X-Origin-Secret": SECRET,
        "CF-Connecting-IP": "198.51.100.7",
        "X-Forwarded-For": "6.6.6.6",
        "X-Client-ID": "random",
    }
    assert _ip(client, headers) == "198.51.100.7"


def test_direct_origin_request_is_forbidden_except_health(client, secret):
    assert client.get("/questions").status_code == 403
    assert client.get("/api/health").status_code == 200


def test_rotating_spoofed_headers_does_not_bypass_rate_limit(client):
    """Không có secret (socket IP): đổi XFF/X-Client-ID mỗi lần vẫn bị đếm chung."""
    codes = []
    for i in range(7):
        r = client.post(
            "/quiz/submit",
            json=VALID_BODY,
            headers={"X-Forwarded-For": f"10.0.0.{i}", "X-Client-ID": f"c{i}"},
        )
        codes.append(r.status_code)
    assert codes[:5] == [201] * 5
    assert 429 in codes[5:] or 403 in codes[5:]


def test_one_ip_banned_other_ip_unaffected(client, secret):
    def hit(ip):
        return client.post(
            "/quiz/submit",
            json=VALID_BODY,
            headers={"X-Origin-Secret": SECRET, "CF-Connecting-IP": ip},
        ).status_code

    results = [hit("198.51.100.1") for _ in range(12)]
    assert results[:5] == [201] * 5
    assert 429 in results
    assert results[-1] == 403  # đã bị ban
    assert hit("198.51.100.2") == 201  # người khác vẫn dùng bình thường
