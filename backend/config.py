import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")


def _bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int = 0) -> int:
    raw = os.getenv(name)
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    database_path: str = os.getenv("DATABASE_PATH") or "agent_black_box.db"
    demo_mode: bool = _bool("DEMO_MODE", True)
    flagsmith_server_key: str | None = os.getenv("FLAGSMITH_SERVER_KEY") or None
    flagsmith_admin_token: str | None = (
        os.getenv("FLAGSMITH_ADMIN_TOKEN") or None
    )
    flagsmith_environment_key: str | None = (
        os.getenv("FLAGSMITH_ENVIRONMENT_KEY") or None
    )
    flagsmith_write_feature_id: int = _int("FLAGSMITH_WRITE_FEATURE_ID", 0)
    flagsmith_beta_segment_id: int = _int("FLAGSMITH_BETA_SEGMENT_ID", 0)
    flagsmith_api_url: str = (
        os.getenv("FLAGSMITH_API_URL") or "http://localhost:8009/api/v1/"
    )

    @property
    def use_flagsmith(self) -> bool:
        return bool(
            self.flagsmith_server_key
            and self.flagsmith_admin_token
            and self.flagsmith_environment_key
            and self.flagsmith_write_feature_id
            and self.flagsmith_beta_segment_id
        )
    use_model_proposer: bool = _bool("USE_MODEL_PROPOSER", False)
    openai_base_url: str | None = os.getenv("OPENAI_BASE_URL") or None
    openai_api_key: str | None = (
        os.getenv("OPENAI_API_KEY") or ("local" if os.getenv("OPENAI_BASE_URL") else None)
    )
    openai_model: str = (
        os.getenv("OPENAI_MODEL")
        or "C:\\Workspace\\inkling-local\\models\\Inkling-2-Mini-GSQ-RCO-Q2_K_XL.gguf"
    )


def load_settings() -> Settings:
    return Settings()
