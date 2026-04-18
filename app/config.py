from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    app_name: str = "StudAid"
    database_url: str = "sqlite+aiosqlite:///./studaid.db"
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = ""
    session_secret: str = "change-this-to-a-secure-random-string"
    review_recent_questions_count: int = 5
    review_failed_qa_count: int = 3
    review_max_context_tokens: int = 8000

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


@lru_cache
def get_settings() -> Settings:
    return Settings()
