"""
应用配置管理
从 .env 文件读取配置，提供类型安全的配置访问
"""

import secrets
from typing import Optional

from loguru import logger
from pydantic_settings import BaseSettings


def generate_secret_key() -> str:
    """生成安全的随机密钥，用于 JWT 签名等场景"""
    return secrets.token_urlsafe(32)


class Settings(BaseSettings):
    """应用配置"""

    ENVIRONMENT: str = "dev"

    DATABASE_URL: str = "sqlite:///./lead_finder.db"
    DATABASE_POOL_SIZE: int = 5
    DATABASE_MAX_OVERFLOW: int = 10
    DATABASE_POOL_RECYCLE: int = 1800

    SENTRY_DSN: Optional[str] = None

    TIANYANCHA_API_KEY: Optional[str] = None

    QICHACHA_API_KEY: Optional[str] = None

    AIQICHA_ENABLED: bool = True

    SCRAPEGRAPH_API_BASE: str = "https://api.deepseek.com/v1"
    SCRAPEGRAPH_API_KEY: Optional[str] = None
    SCRAPEGRAPH_MODEL: str = "deepseek-chat"

    GROQ_API_KEY: Optional[str] = None

    ALIYUN_ACCESS_KEY: Optional[str] = None
    ALIYUN_ACCESS_SECRET: Optional[str] = None

    APP_HOST: str = "127.0.0.1"
    APP_PORT: int = 8000
    DEBUG: bool = False
    API_KEY: Optional[str] = None
    API_KEY_ENABLED: bool = False

    CORS_ORIGINS: list[str] = ["http://localhost:3000", "http://localhost:8000"]

    CACHE_TTL: int = 300

    RETRY_MAX_ATTEMPTS: int = 3
    RETRY_BACKOFF_BASE: float = 2.0

    LOG_LEVEL: str = "INFO"

    RATE_LIMIT_PER_MINUTE: int = 60

    SESSION_SECRET: str = "change-me-in-production"

    JWT_SECRET: str = ""
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 60
    JWT_ENABLED: bool = False

    CSRF_SECRET: str = ""
    CSRF_ENABLED: bool = True
    SECURE_COOKIES: bool = False

    MAX_CONCURRENT_SCRAPERS: int = 10
    REQUEST_DELAY: float = 2.0
    USER_AGENT: str = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"

    SCHEDULER_AUTO_VERIFY: bool = False
    SCHEDULER_STATUS_MONITOR: bool = False
    SCHEDULER_CONTACT_REFRESH: bool = False

    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/1"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/2"
    WEBSOCKET_ENABLED: bool = True
    GRAPHQL_ENABLED: bool = True
    TELEMETRY_ENABLED: bool = False
    OTEL_EXPORTER_OTLP_ENDPOINT: Optional[str] = None
    DEFAULT_LOCALE: str = "zh"
    RBAC_ENABLED: bool = False
    ALEMBIC_DATABASE_URL: Optional[str] = None

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT == "prod"

    @property
    def is_development(self) -> bool:
        return self.ENVIRONMENT == "dev"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}

    def model_post_init(self, __context: object) -> None:
        if not self.JWT_SECRET:
            if self.is_production:
                raise ValueError(
                    "生产环境必须设置 JWT_SECRET 环境变量，"
                    "可用: python -c \"import secrets; print(secrets.token_urlsafe(32))\""
                )
            self.JWT_SECRET = generate_secret_key()
            logger.warning("JWT_SECRET 未设置，已自动生成（重启后失效，生产环境必须配置）")
        if not self.CSRF_SECRET:
            self.CSRF_SECRET = generate_secret_key()
        if self.SESSION_SECRET == "change-me-in-production":
            self.SESSION_SECRET = generate_secret_key()
            if self.is_production:
                logger.warning("SESSION_SECRET 未设置，已自动生成（重启后失效）")


settings = Settings()
