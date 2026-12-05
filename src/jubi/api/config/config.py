from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import SecretStr
from pathlib import Path

ENV_DIR = Path(__file__).resolve().parents[4] / ".env"


class Settings(BaseSettings):
    webhook: str
    database: str
    testdatabase: str
    gemini_api: SecretStr
    env_dir: Path = ENV_DIR

    model_config = SettingsConfigDict(env_file=ENV_DIR)


@lru_cache
def get_config() -> Settings:
    settings = Settings()  # pyright: ignore[reportCallIssue]
    return settings
