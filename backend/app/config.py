from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    database_url: str = "sqlite:///./lecture_companion.db"
    openai_api_key: str = ""
    groq_api_key: str = ""
    gemini_api_key: str = ""
    gemini_video_model: str = "gemini-4-hydrogen"
    groq_chat_model: str = "openai/gpt-oss-120b"
    jwt_secret_key: str = ""
    backend_url: str = "http://localhost:8000"
    frontend_origins: str = "http://localhost:3000"
    ffmpeg_path: str = ""
    google_client_id: str = ""
    google_client_secret: str = ""
    google_oauth_redirect_uri: str = "http://localhost:3000/google/callback"
    google_token_encryption_key: str = ""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()
