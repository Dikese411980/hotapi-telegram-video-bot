"""Environment configuration for the HotAPI Telegram bot."""

from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv

from bot.i18n import DEFAULT_LANG, SUPPORTED_LANGS
from bot.models import (
    DEFAULT_IMAGE_MODEL,
    DEFAULT_VIDEO_MODEL,
    IMAGE_MODELS,
    VIDEO_MODELS,
)


def _parse_bool(raw: str | None, default: bool) -> bool:
    if raw is None or not raw.strip():
        return default
    value = raw.strip().lower()
    if value in {"1", "true", "yes", "on"}:
        return True
    if value in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"Invalid boolean value: {raw!r}")


def _parse_int(raw: str | None, default: int, *, minimum: int = 1) -> int:
    if raw is None or not raw.strip():
        return default
    value = int(raw.strip())
    if value < minimum:
        raise ValueError(f"Expected integer >= {minimum}, got {value}")
    return value


def _parse_float(raw: str | None, default: float, *, minimum: float = 0.0) -> float:
    if raw is None or not raw.strip():
        return default
    value = float(raw.strip())
    if value < minimum:
        raise ValueError(f"Expected number >= {minimum}, got {value}")
    return value


def _parse_optional_str(raw: str | None) -> str | None:
    if raw is None:
        return None
    cleaned = raw.strip()
    return cleaned or None


def _parse_user_ids(raw: str | None) -> frozenset[int]:
    if not raw or not raw.strip():
        return frozenset()
    ids: set[int] = set()
    for part in raw.split(","):
        item = part.strip()
        if not item:
            continue
        ids.add(int(item))
    return frozenset(ids)


@dataclass(frozen=True, slots=True)
class Settings:
    """Validated runtime settings loaded from environment variables."""

    telegram_bot_token: str
    hotapi_api_key: str
    hotapi_base_url: str = "https://api.hotapi.ai"
    bot_lang: str = DEFAULT_LANG
    default_video_model: str = DEFAULT_VIDEO_MODEL
    default_image_model: str = DEFAULT_IMAGE_MODEL
    default_video_duration: int = 5
    default_video_resolution: str = "480p"
    default_video_ratio: str = "16:9"
    default_generate_audio: bool = True
    default_image_size: str = "2K"
    poll_interval_seconds: float = 4.0
    task_timeout_seconds: float = 300.0
    request_timeout_seconds: float = 30.0
    status_update_interval_seconds: float = 12.0
    chat_action_interval_seconds: float = 4.5
    allowed_user_ids: frozenset[int] = frozenset()
    redis_url: str | None = None
    quota_db_path: str | None = None
    quota_daily_limit: int = 0
    quota_initial_credits: int = 0
    webhook_url: str | None = None
    webhook_path: str = "/webhook"
    webhook_host: str = "0.0.0.0"
    webhook_port: int = 8080
    webhook_secret: str | None = None
    log_level: str = "INFO"

    def __post_init__(self) -> None:
        if not self.telegram_bot_token.strip():
            raise ValueError("TELEGRAM_BOT_TOKEN is required")
        if not self.hotapi_api_key.strip():
            raise ValueError("HOTAPI_API_KEY is required")
        if not self.hotapi_base_url.startswith(("https://", "http://")):
            raise ValueError("HOTAPI_BASE_URL must start with https:// or http://")
        if self.bot_lang not in SUPPORTED_LANGS:
            supported = ", ".join(SUPPORTED_LANGS)
            raise ValueError(f"Unsupported BOT_LANG {self.bot_lang!r}. Supported: {supported}")
        if self.default_video_model not in VIDEO_MODELS:
            supported = ", ".join(VIDEO_MODELS)
            raise ValueError(
                f"Unsupported DEFAULT_VIDEO_MODEL {self.default_video_model!r}. "
                f"Supported: {supported}"
            )
        if self.default_image_model not in IMAGE_MODELS:
            supported = ", ".join(IMAGE_MODELS)
            raise ValueError(
                f"Unsupported DEFAULT_IMAGE_MODEL {self.default_image_model!r}. "
                f"Supported: {supported}"
            )
        if self.webhook_url and not self.webhook_url.startswith(("https://", "http://")):
            raise ValueError("WEBHOOK_URL must start with https:// or http://")
        if not self.webhook_path.startswith("/"):
            raise ValueError("WEBHOOK_PATH must start with '/'")

    @classmethod
    def from_env(cls, *, load_dotenv_file: bool = True) -> Settings:
        """Load settings from process environment (and optional `.env` file)."""
        if load_dotenv_file:
            load_dotenv()

        return cls(
            telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN", "").strip(),
            hotapi_api_key=os.getenv("HOTAPI_API_KEY", "").strip(),
            hotapi_base_url=os.getenv("HOTAPI_BASE_URL", "https://api.hotapi.ai")
            .strip()
            .rstrip("/"),
            bot_lang=os.getenv("BOT_LANG", DEFAULT_LANG).strip().lower(),
            default_video_model=os.getenv("DEFAULT_VIDEO_MODEL", DEFAULT_VIDEO_MODEL).strip(),
            default_image_model=os.getenv("DEFAULT_IMAGE_MODEL", DEFAULT_IMAGE_MODEL).strip(),
            default_video_duration=_parse_int(os.getenv("DEFAULT_VIDEO_DURATION"), 5, minimum=2),
            default_video_resolution=os.getenv("DEFAULT_VIDEO_RESOLUTION", "480p").strip(),
            default_video_ratio=os.getenv("DEFAULT_VIDEO_RATIO", "16:9").strip(),
            default_generate_audio=_parse_bool(os.getenv("DEFAULT_GENERATE_AUDIO"), True),
            default_image_size=os.getenv("DEFAULT_IMAGE_SIZE", "2K").strip(),
            poll_interval_seconds=_parse_float(
                os.getenv("HOTAPI_POLL_INTERVAL_SECONDS"), 4.0, minimum=0.1
            ),
            task_timeout_seconds=_parse_float(
                os.getenv("HOTAPI_TASK_TIMEOUT_SECONDS"), 300.0, minimum=5.0
            ),
            request_timeout_seconds=_parse_float(
                os.getenv("HOTAPI_REQUEST_TIMEOUT_SECONDS"), 30.0, minimum=1.0
            ),
            status_update_interval_seconds=_parse_float(
                os.getenv("STATUS_UPDATE_INTERVAL_SECONDS"), 12.0, minimum=1.0
            ),
            chat_action_interval_seconds=_parse_float(
                os.getenv("CHAT_ACTION_INTERVAL_SECONDS"), 4.5, minimum=1.0
            ),
            allowed_user_ids=_parse_user_ids(os.getenv("ALLOWED_TELEGRAM_USER_IDS")),
            redis_url=_parse_optional_str(os.getenv("REDIS_URL")),
            quota_db_path=_parse_optional_str(os.getenv("QUOTA_DB_PATH")),
            quota_daily_limit=_parse_int(os.getenv("QUOTA_DAILY_LIMIT"), 0, minimum=0),
            quota_initial_credits=_parse_int(os.getenv("QUOTA_INITIAL_CREDITS"), 0, minimum=0),
            webhook_url=_parse_optional_str(os.getenv("WEBHOOK_URL")),
            webhook_path=os.getenv("WEBHOOK_PATH", "/webhook").strip() or "/webhook",
            webhook_host=os.getenv("WEBHOOK_HOST", "0.0.0.0").strip() or "0.0.0.0",
            webhook_port=_parse_int(os.getenv("WEBHOOK_PORT"), 8080, minimum=1),
            webhook_secret=_parse_optional_str(os.getenv("WEBHOOK_SECRET")),
            log_level=os.getenv("LOG_LEVEL", "INFO").strip().upper(),
        )
