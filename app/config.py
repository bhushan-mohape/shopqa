"""Application settings, read from environment variables (or a local .env file).

Every value has a safe local-development default so `uvicorn app.main:app`
works straight after cloning. Production refuses to start with unsafe values
(see `validate_for_production`).
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_SECRET = "dev-only-insecure-secret-change-me-0123456789"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "ShopQA"
    app_env: str = "development"  # development | test | production
    # Everything (pages, API, docs) is served under this path, so the app can
    # sit behind https://www.prashantqa.com/shopqa via a rewrite.
    base_path: str = "/shopqa"
    database_url: str = "sqlite:///./shopqa.db"
    db_null_pool: bool = False  # true on serverless hosting (Vercel) with a connection pooler
    secret_key: str = DEV_SECRET

    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7

    # Login rate limiting (BR-AUTH-009): failed attempts per email in a window.
    login_max_failed_attempts: int = 5
    login_window_minutes: int = 15

    cookie_secure: bool = False  # set true in production (HTTPS)
    log_level: str = "INFO"

    # Seeds demo customers/admin on `python -m scripts.setup_db`. Never in production.
    seed_demo_accounts: bool = True

    @property
    def api_prefix(self) -> str:
        return f"{self.base_path}/api/v1"

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    def validate_for_production(self) -> None:
        if not self.is_production:
            return
        problems = []
        if self.secret_key == DEV_SECRET or len(self.secret_key) < 32:
            problems.append("SECRET_KEY must be set to a random value of 32+ characters")
        if self.database_url.startswith("sqlite"):
            problems.append("DATABASE_URL must point to PostgreSQL in production")
        if not self.cookie_secure:
            problems.append("COOKIE_SECURE must be true in production")
        if problems:
            raise RuntimeError("Unsafe production configuration: " + "; ".join(problems))


@lru_cache
def get_settings() -> Settings:
    return Settings()
