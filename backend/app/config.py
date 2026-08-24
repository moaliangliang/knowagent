"""Configuration — pydantic-settings with security checks."""

import os
import logging

from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import field_validator, model_validator

logger = logging.getLogger("knowagent.config")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    # ── Database ──
    database_url: str = "postgresql://postgres:postgres@localhost:5432/knowledge_agent"
    redis_url: str = "redis://localhost:6379/0"

    # ── LLM ──
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    llm_model: str = "deepseek-v4-pro"

    # ── Auth ──
    # WARNING: Must be overridden in production via JWT_SECRET_KEY env var
    jwt_secret_key: str = ""

    # ── Web ──
    upload_dir: str = "uploads"
    max_upload_size_mb: int = 15
    cors_origins: str = "http://localhost:3000"
    platform_url: str = "http://localhost:3000"
    cookie_domain: str = ""
    log_level: str = "INFO"

    # ── WeCom ──
    wecom_corp_id: str = ""
    wecom_agent_id: int = 0
    wecom_corp_secret: str = ""
    wecom_token: str = ""  # 回调验签 Token（需与企微后台配置一致）
    wecom_notify_enabled: bool = True
    wecom_oauth_enabled: bool = False
    wecom_oauth_callback_url: str = ""

    # ── Search ──
    search_api_key: str = ""  # Azure Bing Search API key

    # ── Embedding ──
    embedding_model: str = "BAAI/bge-small-en-v1.5"

    # ── Windchill ──
    windchill_config_path: str = ""
    windchill_host: str = ""
    windchill_http_port: str = "7380"
    windchill_ssh_port: str = "2222"
    windchill_ssh_host: str = ""
    windchill_user: str = "administrator"
    # Passwords from env vars only — no defaults
    windchill_password: str = ""
    windchill_home: str = "D:/ptc/Windchill_12.1/Windchill"
    windchill_odata_user: str = "wcadmin"
    windchill_odata_password: str = ""
    oracle_home: str = "D:/app/oracle/product/12.1.0/dbhome_1"
    material_code_rules_path: str = "app/drawing/material_code_rules.json"

    @field_validator("wecom_agent_id", mode="before")
    @classmethod
    def coerce_wecom_agent_id(cls, v):
        if v == "":
            return 0
        return v

    @model_validator(mode="after")
    def check_security(self):
        """启动时安全检查。"""
        if not self.jwt_secret_key or self.jwt_secret_key == "change-me-in-production":
            logger.warning(
                "⚠️  JWT_SECRET_KEY 使用默认值或为空！"
                " 请通过环境变量设置一个安全的随机密钥。"
                " 生产环境中任何人都可以伪造 JWT 令牌。"
            )
            # 在非开发模式下硬性阻止
            if os.environ.get("ENV", "development") != "development":
                raise ValueError(
                    "JWT_SECRET_KEY must be set to a secure random value in production. "
                    "Set the JWT_SECRET_KEY environment variable."
                )

        if not self.windchill_password and self.windchill_host:
            logger.warning(
                "⚠️  WINDCHILL_PASSWORD 未设置。"
                " 请通过环境变量 WINDCHILL_PASSWORD 设置 Windchill SSH 密码。"
            )

        if not self.windchill_odata_password and self.windchill_host:
            logger.warning(
                "⚠️  WINDCHILL_ODATA_PASSWORD 未设置。"
                " 请通过环境变量设置。"
            )

        return self


settings = Settings()
