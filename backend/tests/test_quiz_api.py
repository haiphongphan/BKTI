"""API /quiz và health: validation đầu vào, thiếu dữ liệu, Easter Egg."""
import random

import pytest

from tests.conftest import FakeSession, quiz
from tests.test_scoring import ALL_QUESTIONS, pick


def valid_body():
    return {"answers": {str(q): str(a) for q, a in pick(random.Random(5), "odd").items()}}


def test_valid_submission(client):
    r = client.post("/quiz/submit", json=valid_body())
    assert r.status_code == 201
    body = r.json()
    assert body["code"] == "GVC"
    assert body["dimension1_nguoi_im_lang"] == 100
    assert len(FakeSession.added) == 1


@pytest.mark.parametrize(
    "mutate",
    [
        lambda b: b["answers"].pop(str(ALL_QUESTIONS[0])),  # thiếu câu
        lambda b: b["answers"].update({"9999": "1"}),  # câu không tồn tại
        lambda b: b["answers"].update({str(ALL_QUESTIONS[0]): "9999"}),  # đáp án không tồn tại
        lambda b: b["answers"].update({"abc": "1"}),  # id không phải số
        lambda b: b["answers"].update({str(ALL_QUESTIONS[0]): "x"}),  # đáp án không phải số
        lambda b: b.update({"answers": {}}),  # rỗng
        lambda b: b.update({"answers": {str(i): "1" for i in range(500)}}),  # payload quá lớn
    ],
)
def test_invalid_submissions_get_422_and_write_nothing(client, mutate):
    body = valid_body()
    mutate(body)
    assert client.post("/quiz/submit", json=body).status_code == 422
    assert FakeSession.added == []


def test_missing_personality_is_clean_500_and_writes_nothing(client):
    FakeSession.personalities = set()  # DB chưa seed
    r = client.post("/quiz/submit", json=valid_body())
    assert r.status_code == 500
    assert "detail" in r.json()
    assert FakeSession.added == []


def test_unseeded_questions_return_503(client):
    class Empty:
        def all(self):
            return []

    quiz.QUIZ_INDEX = None
    orig = FakeSession.exec

    async def empty_exec(self, stmt):
        return Empty()

    FakeSession.exec = empty_exec
    try:
        assert client.post("/quiz/submit", json=valid_body()).status_code == 503
    finally:
        FakeSession.exec = orig


@pytest.mark.parametrize("code", ["LMAO", "NSFW"])
def test_secret_codes_accepted(client, code):
    assert client.post(f"/quiz/secret-submit/{code}").status_code == 201
    assert FakeSession.added[0].p_code == code


@pytest.mark.parametrize("code", ["FVC", "GHM", "random", "lmao"])
def test_secret_endpoint_cannot_inflate_normal_personalities(client, code):
    assert client.post(f"/quiz/secret-submit/{code}").status_code == 404
    assert FakeSession.added == []


def test_health_db_ok_and_down(client):
    assert client.get("/api/health/db").json() == {"status": "ok"}
    FakeSession.fail_exec = True
    r = client.get("/api/health/db")
    assert r.status_code == 503


def test_old_fake_db_endpoint_removed(client):
    assert client.get("/test-db").status_code == 404
