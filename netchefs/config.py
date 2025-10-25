from pydantic_settings import BaseSettings
from pydantic import Field
class Settings(BaseSettings):
    database_url: str = Field(alias="DATABASE_URL", default="postgresql+psycopg://netchefs:netchefs@localhost:5432/netchefs")
    app_env: str = Field(alias="APP_ENV", default="dev")
    log_level: str = Field(alias="LOG_LEVEL", default="INFO")
    request_timeout_seconds: int = Field(alias="REQUEST_TIMEOUT_SECONDS", default=20)
    user_agent: str = Field(alias="USER_AGENT", default="NetChefsBot/0.1 (+https://netchefs.local)")
    model_config = {"env_file": ".env", "case_sensitive": False}
settings = Settings()
