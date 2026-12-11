import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

# Phải đặt trước khi import app: Settings đọc env ngay lúc import.
os.environ.setdefault("DATABASE_URL", "postgresql://u:p@localhost:5432/test")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

from app import ban as ban_module  # noqa: E402
from app.config import settings  # noqa: E402
from app.database import get_db  # noqa: E402
from app.limiter import limiter  # noqa: E402
from app.main import app  # noqa: E402
from app.routers import quiz  # noqa: E402


class FakeResult:
    def first(self):
        return SimpleNamespace(
            code="GVC", name="Test", description="d", img_url="i", music_url=None
        )


class FakeSession:
    """Thay AsyncSession: các test này không cần Postgres."""

    def add(self, _obj):
        pass

    async def commit(self):
        pass

    async def exec(self, _stmt):
        return FakeResult()


async def _fake_db():
    yield FakeSession()


@pytest.fixture(autouse=True)
def clean_state():
    """Reset trạng thái toàn cục giữa các test (limiter, ban store, cache)."""
    limiter.reset()
    ban_module.ban_store._violations.clear()
    ban_module.ban_store._bans.clear()
    quiz.RANKING_CACHE.update({"data": None, "last_updated": 0})
    yield


@pytest.fixture
def hops(monkeypatch):
    """Đặt số proxy tin cậy: hops(1) giả lập chạy sau nginx/Render."""

    def _set(n: int):
        monkeypatch.setattr(settings, "TRUSTED_PROXY_HOPS", n)

    return _set


@pytest.fixture
def client():
    app.dependency_overrides[get_db] = _fake_db
    # Không dùng `with`: bỏ qua lifespan nên không cần kết nối DB.
    yield TestClient(app, client=("203.0.113.9", 50000))
    app.dependency_overrides.clear()
