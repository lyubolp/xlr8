"""Application settings loaded from the environment and .env."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Settings read from env vars / .env."""

    model_config = SettingsConfigDict(env_file=".env")

    root_dir: Path


settings = Settings()
