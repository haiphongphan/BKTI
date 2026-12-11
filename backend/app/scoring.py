"""Chấm điểm bài trắc nghiệm. Hàm thuần, không đụng DB, nên test được trực tiếp.

Quy tắc chấm (giữ nguyên hành vi cũ, có test đối chiếu trong tests/test_scoring.py):
- Mỗi câu thuộc một chiều (``Question.dimension_id``), mỗi chiều có 2 phía A và B.
- Đáp án có id LẺ thuộc phía A, id CHẴN thuộc phía B.
- Phía nào được chọn nhiều hơn thì thắng; hòa thì về phía B (7 câu/chiều nên không xảy ra).

Cố tình KHÔNG chấm theo ``Answer.trait_code``: cột này trong answer.csv đang lệch với quy tắc
chẵn/lẻ ở câu 14, 15 và cả chiều 3, nên đổi sang nó sẽ làm đổi kết quả của người dùng.
"""

from __future__ import annotations

from dataclasses import dataclass

# dimension_id -> (chữ cái phía A, chữ cái phía B). Thứ tự chiều 1,2,3 tạo thành mã tính cách.
DIMENSION_LETTERS: dict[int, tuple[str, str]] = {
    1: ("G", "F"),
    2: ("V", "H"),
    3: ("C", "M"),
}


class InvalidSubmission(ValueError):
    """Bài nộp không khớp với bộ câu hỏi hiện có."""


@dataclass(frozen=True)
class QuestionInfo:
    dimension_id: int
    answer_ids: frozenset[int]


@dataclass(frozen=True)
class QuizIndex:
    """Cấu trúc bài trắc nghiệm hợp lệ: question_id -> (chiều, tập đáp án hợp lệ)."""

    questions: dict[int, QuestionInfo]


@dataclass(frozen=True)
class Score:
    code: str
    # dimension_id -> (số đáp án phía A, số đáp án phía B, tổng số câu của chiều)
    counts: dict[int, tuple[int, int, int]]

    def percent(self, dimension_id: int) -> tuple[float, float]:
        a, b, total = self.counts[dimension_id]
        return a / total * 100, b / total * 100


def build_index(rows: list[tuple[int, int, int]]) -> QuizIndex:
    """rows: (answer_id, question_id, dimension_id)."""
    answers: dict[int, set[int]] = {}
    dimensions: dict[int, int] = {}
    for answer_id, question_id, dimension_id in rows:
        answers.setdefault(question_id, set()).add(answer_id)
        dimensions[question_id] = dimension_id
    return QuizIndex(
        {q: QuestionInfo(dimensions[q], frozenset(ids)) for q, ids in answers.items()}
    )


def score(answers: dict[int, int], index: QuizIndex) -> Score:
    """Kiểm tra bài nộp rồi tính mã tính cách. Ném ``InvalidSubmission`` nếu sai."""
    expected = set(index.questions)
    given = set(answers)
    if given != expected:
        missing, unknown = sorted(expected - given), sorted(given - expected)
        raise InvalidSubmission(
            f"Bài nộp phải trả lời đúng {len(expected)} câu "
            f"(thiếu {len(missing)}, thừa {len(unknown)})."
        )

    sides: dict[int, list[int]] = {d: [0, 0, 0] for d in DIMENSION_LETTERS}
    for question_id, answer_id in answers.items():
        info = index.questions[question_id]
        if answer_id not in info.answer_ids:
            raise InvalidSubmission(f"Đáp án {answer_id} không thuộc câu hỏi {question_id}.")
        if info.dimension_id not in sides:
            raise InvalidSubmission(f"Câu hỏi {question_id} thuộc chiều không hợp lệ.")
        bucket = sides[info.dimension_id]
        bucket[0 if answer_id % 2 == 1 else 1] += 1
        bucket[2] += 1

    code = "".join(
        letters[0] if sides[d][0] > sides[d][1] else letters[1]
        for d, letters in sorted(DIMENSION_LETTERS.items())
    )
    return Score(code, {d: (a, b, n) for d, (a, b, n) in sides.items()})
