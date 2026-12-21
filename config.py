
from dataclasses import dataclass
import os


def _get_env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def _require_env(name: str) -> str:
    value = _get_env(name)
    if not value:
        raise ValueError(
            f"Не задана обязательная переменная окружения: {name}"
        )
    return value


@dataclass(frozen=True)
class Config:
    bot_token: str
    gemini_api_key: str
    gemini_model: str
    webhook_base_url: str
    webhook_path: str
    webhook_secret: str
    host: str
    port: int


def load_config() -> Config:
    bot_token = _require_env("BOT_TOKEN")
    gemini_api_key = _require_env("GEMINI_API_KEY")

    # Новая модель Gemini
    gemini_model = _get_env(
        "GEMINI_MODEL",
        "gemini-3.8-flash"
    )

    webhook_base_url = (
        _get_env("WEBHOOK_BASE_URL")
        or _get_env("RENDER_EXTERNAL_URL")
    ).rstrip("/")

    webhook_path = _get_env("WEBHOOK_PATH", "/webhook")
    if not webhook_path.startswith("/"):
        webhook_path = f"/{webhook_path}"

    webhook_secret = _require_env("WEBHOOK_SECRET")
    host = _get_env("HOST", "0.0.0.0")
    port = int(_get_env("PORT", "10000"))

    return Config(
        bot_token=bot_token,
        gemini_api_key=gemini_api_key,
        gemini_model=gemini_model,
        webhook_base_url=webhook_base_url,
        webhook_path=webhook_path,
        webhook_secret=webhook_secret,
        host=host,
        port=port,
    )
