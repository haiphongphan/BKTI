"""Chấm điểm: đối chiếu với thuật toán cũ và kiểm tra bài nộp không hợp lệ."""
import random

import pytest

from app.scoring import InvalidSubmission, build_index, score
from tests.conftest import real_quiz_rows

INDEX = build_index(real_quiz_rows())
ALL_QUESTIONS = sorted(INDEX.questions)


def legacy_code(answers: dict[str, str]) -> str:
    """Bản sao nguyên văn logic cũ trong routers/quiz.py (trước khi refactor)."""
    d1a = d1b = d2a = d2b = d3a = d3b = 0
    for str_q_id, user_ans in answers.items():
        q_id, ans_id = int(str_q_id), int(user_ans)
        if q_id <= 7:
            if ans_id % 2 == 1:
                d1a += 1
            else:
                d1b += 1
        elif q_id <= 14:
            if ans_id % 2 == 1:
                d2a += 1
            else:
                d2b += 1
        else:
            if ans_id % 2 == 1:
                d3a += 1
            else:
                d3b += 1
    return ("G" if d1a > d1b else "F") + ("V" if d2a > d2b else "H") + ("C" if d3a > d3b else "M")


def pick(rng, side=None):
    """Chọn ngẫu nhiên một đáp án mỗi câu; side='odd'/'even' ép phía."""
    out = {}
    for q in ALL_QUESTIONS:
        ids = sorted(INDEX.questions[q].answer_ids)
        if side == "odd":
            ids = [i for i in ids if i % 2 == 1] or ids
        elif side == "even":
            ids = [i for i in ids if i % 2 == 0] or ids
        out[q] = rng.choice(ids)
    return out


def test_dataset_shape_matches_legacy_assumptions():
    # Quy tắc cũ "câu <=7, <=14, còn lại" phải trùng chiều lấy từ DB, nếu không refactor là sai.
    for q, info in INDEX.questions.items():
        assert info.dimension_id == (1 if q <= 7 else 2 if q <= 14 else 3)
    assert len(ALL_QUESTIONS) == 21


def test_matches_legacy_algorithm_on_random_submissions():
    rng = random.Random(1234)
    for _ in range(3000):
        answers = pick(rng)
        assert score(answers, INDEX).code == legacy_code(
            {str(q): str(a) for q, a in answers.items()}
        )


def test_all_odd_and_all_even_answers():
    assert score(pick(random.Random(1), "odd"), INDEX).code == "GVC"
    assert score(pick(random.Random(1), "even"), INDEX).code == "FHM"


def test_percentages_per_dimension_sum_to_100():
    result = score(pick(random.Random(7)), INDEX)
    for dim in (1, 2, 3):
        a, b = result.percent(dim)
        assert a + b == pytest.approx(100)


def test_missing_question_rejected():
    answers = pick(random.Random(2))
    answers.pop(ALL_QUESTIONS[0])
    with pytest.raises(InvalidSubmission):
        score(answers, INDEX)


def test_unknown_question_rejected():
    answers = pick(random.Random(2))
    answers[9999] = 1
    with pytest.raises(InvalidSubmission):
        score(answers, INDEX)


def test_answer_from_another_question_rejected():
    answers = pick(random.Random(2))
    q0, q1 = ALL_QUESTIONS[0], ALL_QUESTIONS[1]
    answers[q0] = next(iter(INDEX.questions[q1].answer_ids))  # đáp án của câu khác
    with pytest.raises(InvalidSubmission):
        score(answers, INDEX)
