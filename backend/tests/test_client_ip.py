"""IP client không thể bị giả mạo bằng header do client tự gửi."""
import random

import pytest
from starlette.requests import Request

from app.limiter import resolve_client_ip
from tests.test_scoring import pick

SOCKET_IP = "203.0.113.9"
VALID_BODY = {
    "answers": {str(q): str(a) for q, a in pick(random.Random(3), "odd").items()}
}


def _ip(headers):
    scope = {
        "type": "http",
        "headers": [(k.lower().encode(), v.encode()) for k, v in headers.items()],
        "client": (SOCKET_IP, 1),
    }
    return resolve_client_ip(Request(scope))


def test_no_proxy_uses_socket_and_ignores_xff(hops):
    hops(0)
    assert _ip({"X-Forwarded-For": "6.6.6.6"}) == SOCKET_IP


def test_one_proxy_takes_rightmost_and_ignores_forged_left(hops):
    hops(1)
    # client tự thêm "6.6.6.6", proxy của mình nối IP thật vào cuối
    assert _ip({"X-Forwarded-For": "6.6.6.6, 198.51.100.7"}) == "198.51.100.7"


def test_two_proxies_takes_second_from_right(hops):
    hops(2)
    assert _ip({"X-Forwarded-For": "6.6.6.6, 198.51.100.7, 10.0.0.1"}) == "198.51.100.7"


@pytest.mark.parametrize("xff", ["", "   ,  ", "not-an-ip"])
def test_missing_or_garbage_header_falls_back_to_socket(hops, xff):
    hops(1)
    headers = {"X-Forwarded-For": xff} if xff else {}
    assert _ip(headers) == SOCKET_IP


def test_too_few_entries_falls_back_to_socket(hops):
    hops(2)
    assert _ip({"X-Forwarded-For": "198.51.100.7"}) == SOCKET_IP


def test_x_client_id_never_changes_identity(hops):
    hops(1)
    a = _ip({"X-Forwarded-For": "198.51.100.7", "X-Client-ID": "a"})
    b = _ip({"X-Forwarded-For": "198.51.100.7", "X-Client-ID": "b"})
    assert a == b == "198.51.100.7"


def test_rotating_headers_does_not_bypass_rate_limit_without_proxy(client, hops):
    hops(0)
    codes = [
        client.post(
            "/quiz/submit",
            json=VALID_BODY,
            headers={"X-Forwarded-For": f"10.0.0.{i}", "X-Client-ID": f"c{i}"},
        ).status_code
        for i in range(7)
    ]
    assert codes[:5] == [201] * 5
    assert set(codes[5:]) <= {429, 403} and codes[5] == 429


def test_rotating_forged_left_entries_does_not_bypass_rate_limit_behind_proxy(client, hops):
    hops(1)
    codes = [
        client.post(
            "/quiz/submit",
            json=VALID_BODY,
            headers={"X-Forwarded-For": f"10.0.0.{i}, 198.51.100.7"},
        ).status_code
        for i in range(7)
    ]
    assert codes[:5] == [201] * 5
    assert codes[5] == 429


def test_one_ip_banned_other_ip_unaffected(client, hops):
    hops(1)

    def hit(ip):
        return client.post(
            "/quiz/submit", json=VALID_BODY, headers={"X-Forwarded-For": ip}
        ).status_code

    results = [hit("198.51.100.1") for _ in range(12)]
    assert results[:5] == [201] * 5
    assert 429 in results
    assert results[-1] == 403  # đã bị ban
    assert hit("198.51.100.2") == 201  # người khác vẫn dùng bình thường
