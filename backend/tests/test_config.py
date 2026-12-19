"""Cấu hình production phải đặt rõ số proxy tin cậy."""
import pytest
from pydantic import ValidationError

from app.config import Settings

DB = "postgresql://u:p@localhost:5432/test"


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    # Đừng để biến môi trường thật của máy làm lệch kết quả.
    for name in ("DATABASE_URL", "ENVIRONMENT", "TRUSTED_PROXY_HOPS"):
        monkeypatch.delenv(name, raising=False)


def make(**kw):
    return Settings(_env_file=None, DATABASE_URL=DB, **kw)


def test_development_does_not_require_it():
    assert make().TRUSTED_PROXY_HOPS == 0


def test_production_without_explicit_hops_refuses_to_start():
    with pytest.raises(ValidationError, match="TRUSTED_PROXY_HOPS"):
        make(ENVIRONMENT="production")


@pytest.mark.parametrize("hops", [0, 1, 2])
def test_production_with_explicit_hops_starts(hops):
    assert make(ENVIRONMENT="production", TRUSTED_PROXY_HOPS=hops).TRUSTED_PROXY_HOPS == hops


def test_production_reads_hops_from_environment(monkeypatch):
    monkeypatch.setenv("TRUSTED_PROXY_HOPS", "1")
    monkeypatch.setenv("ENVIRONMENT", "production")
    assert Settings(_env_file=None, DATABASE_URL=DB).TRUSTED_PROXY_HOPS == 1


def test_out_of_range_rejected():
    with pytest.raises(ValidationError):
        make(TRUSTED_PROXY_HOPS=9)
