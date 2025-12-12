"""Application configuration using Pydantic Settings."""

from __future__ import annotations

import json
from functools import lru_cache
from typing import List

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_env: str = Field(default="development")
    debug: bool = Field(default=False)

    # Database
    database_url: str = Field(
        default="postgresql+asyncpg://localhost/rental_agent"
    )
    
    @field_validator("database_url", mode="after")
    @classmethod
    def ensure_asyncpg_driver(cls, v: str) -> str:
        """Ensure the database URL uses the asyncpg driver and fix SSL params."""
        if v.startswith("postgresql://"):
            v = v.replace("postgresql://", "postgresql+asyncpg://", 1)
        # asyncpg uses ssl=require instead of sslmode=require
        v = v.replace("sslmode=require", "ssl=require")
        # Remove channel_binding param (not supported by asyncpg)
        if "channel_binding=" in v:
            import re
            v = re.sub(r'[&?]channel_binding=[^&]*', '', v)
        return v

    # CORS
    cors_origins: List[str] = Field(
        default=["http://localhost:5173", "http://localhost:3000"]
    )

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, v: str | List[str]) -> List[str]:
        if isinstance(v, str):
            try:
                return json.loads(v)
            except json.JSONDecodeError:
                return [origin.strip() for origin in v.split(",")]
        return v

    # Deepgram (ASR)
    deepgram_api_key: str = Field(default="")

    # ElevenLabs (TTS)
    elevenlabs_api_key: str = Field(default="")
    elevenlabs_voice_id: str = Field(default="21m00Tcm4TlvDq8ikWAM")  # Rachel
    elevenlabs_model_id: str = Field(default="eleven_turbo_v2_5")

    # Groq (LLM) - Fast and free
    groq_api_key: str = Field(default="")
    groq_model: str = Field(default="llama-3.3-70b-versatile")  # Best for function calling

    # Session
    session_ttl_seconds: int = Field(default=900)  # 15 minutes

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


settings = get_settings()
