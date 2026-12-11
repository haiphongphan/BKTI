from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlmodel import text
from sqlmodel.ext.asyncio.session import AsyncSession

# Import async_engine và get_db từ database đã nâng cấp async
from app.database import get_db, async_engine
from app.models import SQLModel
from app.routers import quiz, questions
from app.config import settings
from app.ban import ban_store, BAN_DURATION
from app.limiter import limiter, resolve_client_ip
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

import logging
from fastapi.responses import JSONResponse


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Tạo bảng bất đồng bộ khi ứng dụng vừa khởi động (chỉ chạy 1 lần)
    async with async_engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)
    yield

# Khởi tạo backend

IS_PRODUCTION = settings.ENVIRONMENT == "production"
app = FastAPI(title="BKTI API", lifespan=lifespan,
    docs_url=None if IS_PRODUCTION else "/docs",
    redoc_url=None if IS_PRODUCTION else "/redoc",
    openapi_url=None if IS_PRODUCTION else "/openapi.json",
)

# Khai báo danh sách các địa chỉ fe được phép gọi vào be
origins = [
    "http://localhost:5173",
    "https://bkti-flax.vercel.app",
    "https://bkti.id.vn",
    "https://bkti-test-deploy.vercel.app",
    "https://bkti-test.vercel.app"
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"], # Cho phép tất cả các lệnh GET, POST, PUT, DELETE...
    allow_headers=["*"], # Cho phép tất cả các loại dữ liệu truyền lên
)

app.include_router(questions.router)
app.include_router(quiz.router)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# Ghi log ra màn hình console của Render để bạn đọc debug
logger = logging.getLogger("uvicorn.error")


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response

@app.middleware("http")
async def ban_and_log_middleware(request: Request, call_next):
    client_ip = resolve_client_ip(request)

    remaining = ban_store.remaining_ban_seconds(client_ip)
    if remaining is not None:
        return JSONResponse(
            status_code=403,
            content={
                "detail": f"Thiết bị của bạn đã bị tạm khóa do thao tác quá nhanh. Vui lòng thử lại sau {remaining} giây."
            },
        )

    response = await call_next(request)

    if request.method == "POST" or response.status_code == 429:
        logger.info(f"🌐 [CLIENT]: {client_ip} | {request.method} {request.url.path} | Status: {response.status_code}")

    if response.status_code == 429 and ban_store.record_violation(client_ip):
        logger.warning(f"🚫 [BANNED]: {client_ip} bị khóa trong {BAN_DURATION} giây.")

    return response

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"Lỗi không xác định tại {request.url.path}: {str(exc)}")
    return JSONResponse(
        status_code=500,
        content={"detail": "Máy chủ đang bận hoặc có lỗi xảy ra. Vui lòng thử lại sau!"},
    )

@app.get("/")
@app.head("/")
async def read_root():
    return {"message": "Chào mừng đến với BKTI"}

@app.get("/api/health")
async def health():
    return {"status": "ok"}


@app.get("/api/health/db")
async def health_db(db: AsyncSession = Depends(get_db)):
    # Chạy một câu lệnh thật; DB hỏng thì trả 503 thay vì báo "thành công" giả.
    try:
        await db.exec(text("SELECT 1"))
    except Exception:
        logger.exception("Health check DB thất bại")
        return JSONResponse(status_code=503, content={"status": "db_unavailable"})
    return {"status": "ok"}

