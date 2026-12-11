from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    env: str = "development"
    secret_key: str = "dev-only-change-me-dev-only-change-me"
    token_hours: int = 12

    # MySQL 8 only (utf8mb4). No ORM: PyMySQL + parameterised SQL.
    mysql_host: str = "127.0.0.1"
    mysql_port: int = 3306
    mysql_user: str = "appuser"
    mysql_password: str = ""
    mysql_database: str = "instaveda"
    db_pool_size: int = 10

    upload_dir: str = "uploads"
    max_upload_mb: int = 60
    cors_origins: str = "http://localhost:5173"

    admin_email: str = "admin@example.com"
    admin_password: str = "ChangeMe!123"
    admin_name: str = "Admin"

    # LLM (one interface, swappable). Without a key the offline HeuristicClient is used.
    llm_provider: str = "claude"            # claude | heuristic
    anthropic_api_key: str = ""
    llm_bulk_model: str = "claude-haiku-5-5"      # cheap model for bulk classification
    llm_analysis_model: str = "claude-sonnet-5-5"  # stronger model for gaps + concepts
    llm_batch_size: int = 15
    auto_enrich_after_ingest: bool = True

    # YouTube Data API v3
    youtube_api_key: str = ""
    youtube_daily_quota: int = 10000

    config_dir: str = str(ROOT / "config")


settings = Settings()

if settings.env == "production" and settings.secret_key.startswith("dev-only-change-me"):
    raise RuntimeError("SECRET_KEY must be set when ENV=production")
