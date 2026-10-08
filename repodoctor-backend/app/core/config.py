from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    github_token: str = ""
    app_host: str = "0.0.0.0"
    app_port: int = 8080
    database_url: str = "sqlite:///./data/repodoctor.db"

    class Config:
        env_file = ".env"
        case_sensitive = False


@lru_cache()
def get_settings() -> Settings:
    return Settings()
