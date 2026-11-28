from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    database_url: str = "postgresql://postgres:1234509876@localhost:5432/lecture_companion"
    openai_api_key: str = ""
    groq_api_key: str = ""
    backend_url: str = "http://localhost:8000"
    ffmpeg_path: str = ""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()
