from typing import Dict

from pydantic import BaseModel, Field


class QuizSubmit(BaseModel):
    # {"id câu hỏi": "id đáp án"}. Pydantic ép số dạng chuỗi sang int, chuỗi không phải số -> 422.
    # Giới hạn kích thước để payload khổng lồ bị chặn trước khi vào logic.
    answers: Dict[int, int] = Field(min_length=1, max_length=100)
