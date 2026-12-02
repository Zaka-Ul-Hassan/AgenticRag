from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    APP_ENV: str = "dev"
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/agentic_rag"
    REDIS_URL: str = "redis://localhost:6379/0"

    LLM_PROVIDER: str = "anthropic"
    EMBEDDING_PROVIDER: str = "openai"
    VECTOR_STORE: str = "pgvector"

    OPENAI_API_KEY: str = ""
    ANTHROPIC_API_KEY: str = ""
    EMBEDDING_DIM: int = 1536


settings = Settings()
