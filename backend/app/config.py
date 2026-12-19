from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Local development keeps all settings in one .env at the project root.
# In production the file doesn't exist and real environment variables are used.
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    database_url: str


settings = Settings()
