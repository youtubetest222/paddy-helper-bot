from dataclasses import dataclass
import os


def _get_env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def _require_env(name: str) -> str:
    value = _get_env(name)
    if not value:
        raise ValueError(f"Не задана обязательная переменная окружения: {name}")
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
    # В Render названия переменных должны совпадать с этими именами.
    bot_token = _require_env("BOT_TOKEN")
    gemini_api_key = _require_env("GEMINI_API_KEY")
    gemini_model = _get_env("GEMINI_MODEL", "gemini-2.5-flash")

    webhook_base_url = (
        _get_env("WEBHOOK_BASE_URL") or _get_env("RENDER_EXTERNAL_URL")
    ).rstrip("/")

    webhook_path = _get_env("WEBHOOK_PATH", "/webhook")
    if not webhook_path.startswith("/"):
        webhook_path = f"/{webhook_path}"

    webhook_secret = _require_env("WEBHOOK_SECRET")
    host = _get_env("HOST", "0.0.0.0")
    try:
        port = int(_get_env("PORT", "10000"))
    except ValueError as exc:
        raise ValueError("Переменная PORT должна быть целым числом.") from exc
    if not 1 <= port <= 65535:
        raise ValueError("Переменная PORT должна быть в диапазоне 1–65535.")
    if not webhook_secret or len(webhook_secret) > 256:
        raise ValueError("WEBHOOK_SECRET должен содержать от 1 до 256 символов.")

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
