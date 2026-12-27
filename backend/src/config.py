from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://krikbuzz:krikbuzz_dev_password@localhost:55432/krikbuzz"

    jwt_secret: str = "development-only-change-me"
    jwt_expire_minutes: int = 10080

    gemini_api_key: str = ""
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-20b"
    gemini_model: str = "gemini-3.5-flash-lite"

    redis_url: str = ""
    run_simulator: bool = True

    cors_origins: str = "http://localhost:5173"
    simulator_interval_seconds: float = 2.5

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore"
    )


settings = Settings()