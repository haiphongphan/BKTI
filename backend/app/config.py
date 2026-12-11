# pyrefly: ignore [missing-import]
from pathlib import Path
# pyrefly: ignore [missing-import]
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# BASE_DIR = Path(__file__).resolve().parent
BASE_DIR = Path(__file__).resolve().parent.parent
ENV_FILE_PATH = BASE_DIR / ".env"

class Settings(BaseSettings):
    DATABASE_URL: str
    ENVIRONMENT: str = "development"
    # Chuỗi bí mật mà Cloudflare gắn vào header X-Origin-Secret của mọi request tới origin.
    # Có giá trị -> chỉ tin CF-Connecting-IP khi con dấu khớp, request thiếu con dấu bị từ chối.
    ORIGIN_SECRET: str | None = None

    @model_validator(mode="after")
    def _require_origin_secret_in_production(self):
        # Không có con dấu thì phía sau proxy mọi người dùng chung 1 IP -> rate limit/ban
        # sẽ khóa cả hệ thống. Thà không khởi động còn hơn chạy sai.
        if self.ENVIRONMENT == "production" and not self.ORIGIN_SECRET:
            raise ValueError("ORIGIN_SECRET là bắt buộc khi ENVIRONMENT=production")
        return self

    model_config = SettingsConfigDict(
        env_file=ENV_FILE_PATH if ENV_FILE_PATH.exists() else None,
        env_file_encoding="utf-8",
        extra="ignore",
    )

settings = Settings()