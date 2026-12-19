import logging
import time
from typing import Dict, Any
from fastapi import APIRouter, Depends, status, HTTPException, Request
from sqlmodel import select, func
from sqlmodel.ext.asyncio.session import AsyncSession
from app.database import get_db
from app.models import User_ans, Personality, Answer, Question
from app.schemas import QuizSubmit
from app.limiter import limiter
from app.scoring import InvalidSubmission, QuizIndex, build_index, score

logger = logging.getLogger("uvicorn.error")

RANKING_CACHE: Dict[str, Any] = {"data": None, "last_updated": 0}
CACHE_TTL = 5  # Cache tồn tại trong 5 giây

# Easter Egg: chỉ các mã này được ghi nhận qua /secret-submit. Mã tính cách thường chỉ có
# thể có được bằng cách làm bài, nên không ai bơm số liệu cho chúng bằng endpoint này.
SECRET_CODES = frozenset({"LMAO", "NSFW"})

# Bộ câu hỏi hợp lệ, nạp một lần từ DB (đáp án/câu hỏi không đổi khi app đang chạy).
QUIZ_INDEX: QuizIndex | None = None


async def get_quiz_index(db: AsyncSession) -> QuizIndex:
    global QUIZ_INDEX
    if QUIZ_INDEX is None:
        stmt = select(Answer.id, Answer.question_id, Question.dimension_id).join(
            Question, Answer.question_id == Question.id
        )
        rows = (await db.exec(stmt)).all()
        if not rows:
            # Chưa seed dữ liệu: không cache, để lần sau thử lại.
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Hệ thống chưa có dữ liệu câu hỏi.",
            )
        QUIZ_INDEX = build_index([(r[0], r[1], r[2]) for r in rows])
    return QUIZ_INDEX


router = APIRouter(prefix="/quiz", tags=["Quiz"])

@router.post("/submit", status_code=status.HTTP_201_CREATED)
@limiter.limit("5/minute")
async def submit(request: Request, submission: QuizSubmit, db: AsyncSession = Depends(get_db)):
    index = await get_quiz_index(db)
    try:
        result = score(submission.answers, index)
    except InvalidSubmission as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))

    # Tìm tính cách TRƯỚC khi ghi kết quả: thiếu dữ liệu thì không ghi bản ghi mồ côi.
    statement = select(Personality).where(Personality.code == result.code)
    existing_personality = (await db.exec(statement)).first()
    if existing_personality is None:
        logger.error("Thiếu Personality '%s' trong DB (chưa seed?)", result.code)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Máy chủ đang bận hoặc có lỗi xảy ra. Vui lòng thử lại sau!",
        )

    db.add(User_ans(p_code=existing_personality.code))
    await db.commit()

    silent, talker = result.percent(1)
    vibe, handmade = result.percent(2)
    healing, mutant = result.percent(3)
    return {
        "message": "Nộp bài thành công!",
        "code": existing_personality.code,
        "name": existing_personality.name,
        "description": existing_personality.description,
        "image_url": existing_personality.img_url,
        "music_url": existing_personality.music_url,
        "dimension1_nguoi_im_lang": silent,
        "dimension1_nguoi_hay_noi": talker,
        "dimension2_vibecoder": vibe,
        "dimension2_handmade": handmade,
        "dimension3_chua_lanh": healing,
        "dimension3_mutant": mutant,
    }


@router.get("/ranking")
async def ranking(db: AsyncSession = Depends(get_db)):
    global RANKING_CACHE
    current_time = time.time()

    # 1. Nếu Cache còn hiệu lực (trong vòng 5s), trả về ngay lập tức (Thời gian phản hồi ~2ms)
    if RANKING_CACHE["data"] and (current_time - RANKING_CACHE["last_updated"] < CACHE_TTL):
        return RANKING_CACHE["data"]

    # 2. Ngược lại, thực hiện query DB bất đồng bộ
    rank_query = (
        select(User_ans.p_code, Personality.name, Personality.description, func.count())
        .join(Personality, User_ans.p_code == Personality.code)
        .group_by(User_ans.p_code, Personality.name, Personality.description)
        .order_by(func.count().desc())
    )

    exec_result = await db.exec(rank_query)
    result = exec_result.all()

    total_count = sum(res[3] for res in result)

    ranking_list = [
        {
            "code": res[0],
            "name": res[1],
            "description": res[2],
            "count": res[3],
            "percentage": round((res[3] / total_count) * 100, 2) if total_count > 0 else 0,
            "rank": i,
        }
        for i, res in enumerate(result, start=1)
    ]

    response_data = {
        "message": "Ranking hiện tại",
        "ranking": ranking_list
    }

    # 3. Lưu vào Cache RAM cho các request tiếp theo dùng chung
    RANKING_CACHE["data"] = response_data
    RANKING_CACHE["last_updated"] = current_time

    return response_data

@router.post("/secret-submit/{code}", status_code=status.HTTP_201_CREATED)
@limiter.limit("5/minute")
async def submit_secret(request: Request, code: str, db: AsyncSession = Depends(get_db)):
    # 1. Chỉ nhận các mã Easter Egg đã định sẵn, và mã đó phải có trong bảng Personality
    existing_personality = None
    if code in SECRET_CODES:
        statement = select(Personality).where(Personality.code == code)
        existing_personality = (await db.exec(statement)).first()

    if not existing_personality:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Không tìm thấy mã Easter Egg '{code}' trong hệ thống"
        )

    # 2. Ghi nhận lượt làm bài với code tương ứng
    db.add(User_ans(p_code=code))
    await db.commit()

    # 3. Xóa Cache của Ranking để Bảng xếp hạng cập nhật
    RANKING_CACHE["data"] = None

    return {"message": f"Đã ghi nhận Easter Egg '{code}' thành công!"}
