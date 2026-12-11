import hmac

from slowapi import Limiter
from starlette.requests import Request

from app.config import settings

ORIGIN_SECRET_HEADER = "X-Origin-Secret"
CLIENT_IP_HEADER = "CF-Connecting-IP"
UNTRUSTED = "untrusted"


def resolve_client_ip(request: Request) -> str | None:
    """IP thật của người dùng, hoặc ``None`` nếu request không đi qua Cloudflare của mình.

    - Chưa cấu hình ``ORIGIN_SECRET`` (dev/local): dùng IP của socket. Chỉ an toàn khi
      không có proxy ở giữa; production bắt buộc có ``ORIGIN_SECRET`` (xem config.py).
    - Đã cấu hình: Cloudflare gắn ``X-Origin-Secret`` vào mọi request. Chỉ khi con dấu khớp
      mới tin ``CF-Connecting-IP`` (Cloudflare ghi đè header này nên client không giả được).
      Request gọi thẳng vào origin không có con dấu -> ``None``.

    Cố tình KHÔNG đọc X-Forwarded-For hay X-Client-ID: cả hai do client tự khai.
    """
    socket_ip = request.client.host if request.client else "127.0.0.1"
    secret = settings.ORIGIN_SECRET
    if not secret:
        return socket_ip

    supplied = request.headers.get(ORIGIN_SECRET_HEADER, "")
    if not hmac.compare_digest(supplied.encode(), secret.encode()):
        return None
    return request.headers.get(CLIENT_IP_HEADER) or socket_ip


def get_identifier(request: Request) -> str:
    """Khóa cho slowapi. Request không tin cậy dồn chung một bucket."""
    return resolve_client_ip(request) or UNTRUSTED


limiter = Limiter(key_func=get_identifier)
