"""Application settings for backend services and model providers.
Configuration values are read from the backend environment file or process environment.
"""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env",
        extra="ignore",
    )

    APP_ENV: str = "dev"
    DATABASE_URL: str
    REDIS_URL: str = "redis://localhost:6379/0"

    LLM_PROVIDER: str
    LLM_MODEL: str
    EMBEDDING_PROVIDER: str = "openai"
    VECTOR_STORE: str = "pgvector"
    SPARSE_EMBEDDING_MODEL: str = "Qdrant/bm25"
    CLUSTER_ENDPOINT: str = ""
    QDRANT_API_KEY: str = ""
    COLLECTION_NAME: str = ""
    OPENROUTER_API_KEY: str = ""
    OPENROUTER_RERANK_MODEL: str = "nvidia/nemotron-3.5-rerank-8b:free"

    OPENAI_API_KEY: str = ""
    ANTHROPIC_API_KEY: str = ""
    COHERE_API_KEY: str = ""
    EMBEDDING_DIM: int = 1536
    EXTRACTION_MAX_UPLOAD_MB: int = 20
    EXTRACTION_MAX_PDF_PAGES: int = 100
    EXTRACTION_MAX_OCR_UNITS: int = 20
    EXTRACTION_MAX_IMAGE_FRAMES: int = 20
    EXTRACTION_OCR_MIN_TEXT_CHARS: int = 30


settings = Settings()
