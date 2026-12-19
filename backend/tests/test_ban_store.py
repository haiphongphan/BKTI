from app import ban as ban_module
from app.ban import BanStore, MAX_VIOLATIONS, BAN_DURATION, VIOLATION_WINDOW


def test_ban_triggers_exactly_at_threshold():
    store = BanStore()
    for _ in range(MAX_VIOLATIONS - 1):
        assert store.record_violation("1.1.1.1") is False
    assert store.remaining_ban_seconds("1.1.1.1") is None
    assert store.record_violation("1.1.1.1") is True
    assert 0 < store.remaining_ban_seconds("1.1.1.1") <= BAN_DURATION


def test_ban_is_per_ip():
    store = BanStore()
    for _ in range(MAX_VIOLATIONS):
        store.record_violation("1.1.1.1")
    assert store.remaining_ban_seconds("1.1.1.1") is not None
    assert store.remaining_ban_seconds("2.2.2.2") is None


def test_old_violations_fall_out_of_window(monkeypatch):
    store = BanStore()
    now = [1000.0]
    monkeypatch.setattr(ban_module.time, "time", lambda: now[0])
    for _ in range(MAX_VIOLATIONS - 1):
        store.record_violation("1.1.1.1")
    now[0] += VIOLATION_WINDOW + 1  # các lần cũ hết hạn
    assert store.record_violation("1.1.1.1") is False
    assert store.remaining_ban_seconds("1.1.1.1") is None


def test_ban_expires_and_is_cleaned(monkeypatch):
    store = BanStore()
    now = [1000.0]
    monkeypatch.setattr(ban_module.time, "time", lambda: now[0])
    for _ in range(MAX_VIOLATIONS):
        store.record_violation("1.1.1.1")
    now[0] += BAN_DURATION + 1
    assert store.remaining_ban_seconds("1.1.1.1") is None
    assert "1.1.1.1" not in store._bans
