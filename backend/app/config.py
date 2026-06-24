from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import field_validator


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")
    database_url: str = "postgresql://postgres:postgres@localhost:5432/knowledge_agent"
    redis_url: str = "redis://localhost:6379/0"
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    embedding_model: str = "jinaai/jina-embeddings-v2-base-zh"
    llm_model: str = "deepseek-chat"
    upload_dir: str = "uploads"
    max_upload_size_mb: int = 15
    cors_origins: str = "http://localhost:3000"
    jwt_secret_key: str = "change-me-in-production"
    wecom_corp_id: str = ""
    wecom_agent_id: int = 0
    wecom_corp_secret: str = ""
    wecom_notify_enabled: bool = True
    wecom_oauth_enabled: bool = False
    wecom_oauth_callback_url: str = ""
    platform_url: str = "http://localhost:3000"
    cookie_domain: str = ""
    log_level: str = "INFO"
    search_api_key: str = ""  # Azure Bing Search API key for web search
    windchill_config_path: str = ""  # Windchill XML config file path
    windchill_host: str = "61.169.97.58"
    windchill_http_port: str = "7380"       # Windchill HTTP/Apache port (for OData REST API)
    windchill_ssh_port: str = "2222"        # Windchill SSH port (for WindchillAgent, if needed)
    windchill_ssh_host: str = ""            # Windchill SSH host (if different from windchill_host)
    windchill_user: str = "administrator"   # SSH user
    windchill_password: str = "Pisx@123"    # SSH password
    windchill_home: str = "D:/ptc/Windchill_12.1/Windchill"
    windchill_odata_user: str = "wcadmin"   # WRS OData API user
    windchill_odata_password: str = "wcadmin"  # WRS OData API password
    oracle_home: str = "D:/app/oracle/product/12.1.0/dbhome_1"  # Oracle home path
    material_code_rules_path: str = "app/drawing/material_code_rules.json"

    @field_validator("wecom_agent_id", mode="before")
    @classmethod
    def coerce_wecom_agent_id(cls, v):
        if v == "":
            return 0
        return v



settings = Settings()
