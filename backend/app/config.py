from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql://postgres:postgres@localhost:5432/knowledge_agent"
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    embedding_model: str = "deepseek-chat"
    llm_model: str = "deepseek-chat"
    upload_dir: str = "uploads"

    class Config:
        env_file = ".env"


settings = Settings()
