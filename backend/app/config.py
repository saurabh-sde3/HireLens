"""Application settings, read from environment variables (prefix HIRELENS_)."""
from functools import lru_cache

from urllib.parse import quote_plus

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="HIRELENS_", env_file=".env", extra="ignore")

    env: str = "dev"  # dev | test | prod
    database_url: str = "postgresql+psycopg://postgres@localhost:5432/hirelens"
    # On AWS the database settings arrive as separate values (from Secrets Manager);
    # when db_host is set they replace database_url.
    db_host: str = ""
    db_port: int = 5432
    db_name: str = "hirelens"
    db_user: str = ""
    db_password: str = ""
    secret_key: str = "dev-only-secret-change-me-in-production-0000"
    access_token_minutes: int = 60 * 24
    public_app_url: str = "http://localhost:5173"
    cors_origins: str = "http://localhost:5173"

    # Accounts
    require_email_verification: bool = False

    # Storage: "local" (folder on disk) or "s3"
    storage_backend: str = "local"
    local_storage_dir: str = "./data/uploads"
    s3_bucket: str = ""
    aws_region: str = "ap-south-1"

    # AI: "heuristic" (no external calls; good for dev and tests) or "bedrock"
    ai_provider: str = "heuristic"
    bedrock_model_id: str = "anthropic.claude-opus-5-5"
    bedrock_region: str = ""  # defaults to aws_region
    bedrock_embedding_model_id: str = "amazon.titan-embed-text-v2:0"
    use_embeddings: bool = True

    # Email: "console" (prints links to the log) or "ses"
    email_backend: str = "console"
    email_from: str = "HireLens <no-reply@example.com>"

    # Background worker
    run_worker_in_process: bool = False
    worker_poll_seconds: float = 1.0

    # Free plan limits (per workspace, per calendar month)
    free_jobs_per_month: int = 10
    free_resumes_per_month: int = 300
    max_upload_mb: int = 5
    max_files_per_upload: int = 50

    @model_validator(mode="after")
    def _build_db_url(self):
        if self.db_host:
            self.database_url = (f"postgresql+psycopg://{quote_plus(self.db_user)}:{quote_plus(self.db_password)}"
                                 f"@{self.db_host}:{self.db_port}/{self.db_name}?sslmode=require")
        return self

    @property
    def is_prod(self) -> bool:
        return self.env == "prod"


@lru_cache
def get_settings() -> Settings:
    return Settings()
