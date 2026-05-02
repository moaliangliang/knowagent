from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql://postgres:postgres@localhost:5432/knowledge_agent"
    redis_url: str = "redis://localhost:6379/0"
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    llm_model: str = "deepseek-chat"
    upload_dir: str = "uploads"
    max_upload_size_mb: int = 15
    jwt_secret_key: str = "change-me-in-production"

    class Config:
        env_file = ".env"


settings = Settings()
