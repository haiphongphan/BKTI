import ipaddress

from slowapi import Limiter
from starlette.requests import Request

from app.config import settings


def _valid_ip(value: str) -> str | None:
    try:
        return str(ipaddress.ip_address(value.strip()))
    except ValueError:
        return None


def resolve_client_ip(request: Request) -> str:
    """IP của người dùng, không thể giả mạo bằng header do client tự gửi.

    Quy tắc: chỉ tin phần của ``X-Forwarded-For`` do proxy của mình ghi, tức là
    ``TRUSTED_PROXY_HOPS`` phần tử cuối. Mọi thứ client nhét vào bên trái đều bị bỏ qua.
    Không đủ phần tử hoặc giá trị không phải IP -> dùng IP của socket.

    Cố tình KHÔNG đọc X-Client-ID: header này do client tự khai.
    """
    socket_ip = request.client.host if request.client else "127.0.0.1"
    hops = settings.TRUSTED_PROXY_HOPS
    if hops == 0:
        return socket_ip

    parts = [p for p in request.headers.get("X-Forwarded-For", "").split(",") if p.strip()]
    if len(parts) < hops:
        return socket_ip
    return _valid_ip(parts[-hops]) or socket_ip


def get_identifier(request: Request) -> str:
    return resolve_client_ip(request)


limiter = Limiter(key_func=get_identifier)
