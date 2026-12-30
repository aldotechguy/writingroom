from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60
    stripe_webhook_secret: str = "whsec_test_local_secret"
    cors_origins: list[str] = ["http://localhost:3000", "http://localhost:8080"]


settings = Settings()
