from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", env_ignore_empty=True)

    database_url: str = "postgresql+psycopg://opspilot:opspilot@localhost:5433/opspilot"

    llm_provider: Literal["gemini", "groq"] = "gemini"
    llm_model: str | None = None  # empty = the provider default
    gemini_api_key: str | None = None
    groq_api_key: str | None = None
    # USD per 1M tokens, used only to estimate cost
    llm_input_price: float | None = None
    llm_output_price: float | None = None

    min_confidence: float = 0.7
    refund_window_days: int = 30
    max_attempts: int = 3
    retry_base_delay: float = 1.0  # seconds, doubles each time
    tool_timeout_seconds: float = 5.0
    # Demo only, comma separated: error, timeout, lost_response, permanent
    simulate_faults: str = ""

settings = Settings()