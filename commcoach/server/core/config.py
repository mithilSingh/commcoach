"""Application settings, read once from environment variables at import time."""

import os
from dataclasses import dataclass
from pathlib import Path

# This file is server/core/config.py, so parents[2] is the project root (the folder
# that contains `server/`). The default data folder lives there.
BASE_DIR = Path(__file__).resolve().parents[2]


def _load_env_file(path: Path) -> None:
    """Load simple KEY=VALUE entries without requiring python-dotenv.

    Existing process environment variables always take precedence. The root .env is
    read first, then server/.env is used for projects that keep their configuration
    beside the server package. This deliberately does not print values or secrets.
    """
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return

    for raw_line in lines:
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()
        if "=" not in line:
            continue
        name, value = line.split("=", 1)
        name = name.strip()
        value = value.strip()
        if not name or not name.replace("_", "").isalnum():
            continue
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("\"", "'"):
            value = value[1:-1]
        elif " #" in value:
            value = value.split(" #", 1)[0].rstrip()
        os.environ.setdefault(name, value)


_load_env_file(BASE_DIR / ".env")
_load_env_file(BASE_DIR / "server" / ".env")


@dataclass(frozen=True)
class Settings:
    app_name: str
    api_prefix: str
    host: str
    port: int
    data_dir: Path
    database_url: str
    max_chunk_mb: int
    # Recording analysis: audio -> translated text -> LLM feedback.
    analysis_workers: int
    ffmpeg_path: str
    segment_seconds: int
    translation_api_key: str | None
    translation_target_language: str
    llm_provider: str
    llm_base_url: str
    llm_model: str
    llm_api_key: str | None

    @property
    def max_chunk_bytes(self) -> int:
        return self.max_chunk_mb * 1024 * 1024

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")


# Defaults per feedback LLM provider: (base URL, model).
_LLM_DEFAULTS = {
    "gemini": ("https://generativelanguage.googleapis.com/v1beta", "gemini-3.5-flash"),
    "anthropic": ("https://api.anthropic.com", "claude-sonnet-5-5"),
    "openai": ("https://api.openai.com/v1", "gpt-4o-mini"),
}

# Environment variables that hold each feedback provider's standard API key, in order of preference.
# LLM_API_KEY, when set, overrides all of them for feedback.
LLM_KEY_ENVS = {
    "gemini": ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
    "anthropic": ("ANTHROPIC_API_KEY",),
    "openai": ("OPENAI_API_KEY",),
}


def _first_env(*names: str) -> str | None:
    """The value of the first environment variable that is set and not empty."""
    for name in names:
        value = os.getenv(name)
        if value:
            return value
    return None


def load_settings() -> Settings:
    data_dir = Path(os.getenv("DATA_DIR", str(BASE_DIR / "data")))
    llm_provider = os.getenv("LLM_PROVIDER", "gemini").strip().lower()
    default_llm_url, default_llm_model = _LLM_DEFAULTS.get(llm_provider, ("", ""))

    # Translation always uses Gemini Live Translate. It deliberately does not read
    # STT_API_KEY, OPENAI_API_KEY, or a model override, so there is no OpenAI fallback.
    gemini_api_key = _first_env("GEMINI_API_KEY", "GOOGLE_API_KEY")
    if not gemini_api_key and llm_provider == "gemini":
        gemini_api_key = os.getenv("LLM_API_KEY") or None

    return Settings(
        app_name="CommCoach",
        api_prefix="/api",
        host=os.getenv("HOST", "127.0.0.1"),
        port=int(os.getenv("PORT", "8000")),
        data_dir=data_dir,
        # Local default is SQLite. For Azure/AWS set DATABASE_URL to a PostgreSQL
        # (or other SQLAlchemy-supported) URL; no code changes are needed.
        database_url=os.getenv(
            "DATABASE_URL", f"sqlite:///{(data_dir / 'commcoach.db').as_posix()}"
        ),
        max_chunk_mb=int(os.getenv("MAX_CHUNK_MB", "25")),
        analysis_workers=max(1, int(os.getenv("ANALYSIS_WORKERS", "2"))),
        ffmpeg_path=os.getenv("FFMPEG_PATH") or "ffmpeg",
        # Live API sessions are kept to five-minute audio segments by default.
        segment_seconds=max(30, int(os.getenv("SEGMENT_SECONDS", "300"))),
        translation_api_key=gemini_api_key,
        translation_target_language=(
            os.getenv("TRANSLATION_TARGET_LANGUAGE", "en").strip() or "en"
        ),
        # LLM that writes the communication feedback; separate from the translation step.
        llm_provider=llm_provider,
        llm_base_url=(os.getenv("LLM_BASE_URL") or default_llm_url).rstrip("/"),
        llm_model=os.getenv("LLM_MODEL") or default_llm_model,
        llm_api_key=os.getenv("LLM_API_KEY") or _first_env(*LLM_KEY_ENVS.get(llm_provider, ())),
    )


settings = load_settings()
