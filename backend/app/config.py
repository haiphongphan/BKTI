# pyrefly: ignore [missing-import]
from pathlib import Path
# pyrefly: ignore [missing-import]
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# BASE_DIR = Path(__file__).resolve().parent
BASE_DIR = Path(__file__).resolve().parent.parent
ENV_FILE_PATH = BASE_DIR / ".env"

class Settings(BaseSettings):
    DATABASE_URL: str
    ENVIRONMENT: str = "development"
    # Số proxy tin cậy đứng giữa internet và app (nginx, Render...). Mỗi proxy nối IP mà nó
    # thấy vào CUỐI X-Forwarded-For, nên IP thật là phần tử thứ N tính từ bên phải.
    #   0 = không có proxy (dev/local): dùng IP của socket, bỏ qua X-Forwarded-For.
    #   1 = một proxy (docker compose + nginx), v.v.
    # Đặt thấp hơn thực tế -> mọi người dùng chung IP của proxy; cao hơn -> bị giả mạo IP.
    TRUSTED_PROXY_HOPS: int = Field(default=0, ge=0, le=5)

    model_config = SettingsConfigDict(
        env_file=ENV_FILE_PATH if ENV_FILE_PATH.exists() else None,
        env_file_encoding="utf-8",
        extra="ignore",
    )

settings = Settings()