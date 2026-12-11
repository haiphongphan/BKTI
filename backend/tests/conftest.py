import csv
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
from app.scoring import build_index  # noqa: E402

DATA_DIR = Path(__file__).resolve().parent.parent / "app" / "data"


def _read(name):
    with open(DATA_DIR / name, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def real_quiz_rows():
    """(answer_id, question_id, dimension_id) lấy từ đúng file CSV mà seed_data nạp vào DB."""
    dim = {int(r["id"]): int(r["dimension_id"]) for r in _read("question.csv")}
    return [
        (int(a["id"]), int(a["question_id"]), dim[int(a["question_id"])])
        for a in _read("answer.csv")
    ]


class FakeResult:
    def __init__(self, item=None):
        self._item = item

    def first(self):
        return self._item


class FakeSession:
    """Thay AsyncSession: các test này không cần Postgres."""

    # Mã tính cách "có trong DB". Test đặt rỗng để giả lập DB chưa seed.
    personalities: set[str] = set()
    added: list = []
    fail_exec = False

    def add(self, obj):
        FakeSession.added.append(obj)

    async def commit(self):
        pass

    async def exec(self, stmt):
        if FakeSession.fail_exec:
            raise RuntimeError("db down")
        params = list(stmt.compile().params.values())
        code = params[0] if params else None
        if code in FakeSession.personalities:
            return FakeResult(
                SimpleNamespace(
                    code=code, name=f"name-{code}", description="d", img_url="i", music_url=None
                )
            )
        return FakeResult(None)


async def _fake_db():
    yield FakeSession()


ALL_PERSONALITIES = {
    "FVC", "FHC", "FVM", "FHM", "GVC", "GHC", "GVM", "GHM", "LMAO", "NSFW",
}


@pytest.fixture(autouse=True)
def clean_state():
    """Reset trạng thái toàn cục giữa các test (limiter, ban store, cache, DB giả)."""
    limiter.reset()
    ban_module.ban_store._violations.clear()
    ban_module.ban_store._bans.clear()
    quiz.RANKING_CACHE.update({"data": None, "last_updated": 0})
    quiz.QUIZ_INDEX = build_index(real_quiz_rows())
    FakeSession.personalities = set(ALL_PERSONALITIES)
    FakeSession.added = []
    FakeSession.fail_exec = False
    yield
    quiz.QUIZ_INDEX = None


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
