from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "development"
    database_url: str = "postgresql+psycopg://bizchat:bizchat@localhost:5432/bizchat"
    openai_api_key: str = ""
    openai_chat_model: str = "gpt-5-mini"
    openai_embedding_model: str = "text-embedding-3-large"
    openai_moderation_model: str = "omni-moderation-latest"
    google_service_account_file: str = ""
    google_sheets_spreadsheet_id: str = ""
    google_sheets_tab: str = "faq_items"
    kb_sync_interval_seconds: int = 600
    internal_api_token: str = "change-me"
    answer_min_confidence: float = Field(default=0.65, ge=0.0, le=1.0)
    retrieval_min_score: float = Field(default=0.75, ge=0.0, le=1.0)
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_email: str = ""
    support_email: str = ""
    rate_limit_per_minute: int = 60
    max_chat_history_messages: int = 8
    disable_scheduler: bool = False
    disable_startup_sync: bool = False

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def openai_enabled(self) -> bool:
        return bool(self.openai_api_key)

    @property
    def google_sheets_enabled(self) -> bool:
        return bool(self.google_service_account_file and self.google_sheets_spreadsheet_id)

    @property
    def smtp_enabled(self) -> bool:
        return bool(self.smtp_host and self.smtp_from_email and self.support_email)


@lru_cache
def get_settings() -> Settings:
    return Settings()

