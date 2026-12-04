from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    data_dir: Path = Path("/data")
    archive_dir: Path = Path("/archive")
    app_password: str = Field(min_length=8)
    secret_key: str = Field(min_length=16)
