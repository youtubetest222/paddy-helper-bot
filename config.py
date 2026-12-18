import os
import re
from dataclasses import dataclass

def sanitize_secret(value: str | None) -> str | None:
if not value:
return None
cleaned = re.sub(r"[^A-Za-z0-9_-]", "", value.strip())
return cleaned[:256] if cleaned else None

@dataclass(frozen=True)
class Config:
bot_token: str
webhook_base_url: str | None
webhook_path: str
webhook_secret: str | None
gemini_api_key: str | None
gemini_model: str
host: str
port: int

def load_config() -> Config:
bot_token = os.getenv("BOT_TOKEN", "").strip()
if not bot_token:
raise RuntimeError("Не задан BOT_TOKEN в переменных окружения")

raw_base = os.getenv("RENDER_EXTERNAL_URL") or os.getenv("WEBHOOK_BASE_URL")
webhook_base_url = raw_base.strip().rstrip("/") if raw_base else None

raw_path = os.getenv("WEBHOOK_PATH", "/webhook/paddy").strip()
webhook_path = raw_path if raw_path.startswith("/") else f"/{raw_path}"

webhook_secret = sanitize_secret(os.getenv("WEBHOOK_SECRET"))

gemini_api_key = os.getenv("GEMINI_API_KEY", "").strip() or None
gemini_model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()

host = os.getenv("HOST", "0.0.0.0").strip()
port = int(os.getenv("PORT", "10000"))

return Config(
    bot_token=bot_token,
    webhook_base_url=webhook_base_url,
    webhook_path=webhook_path,
    webhook_secret=webhook_secret,
    gemini_api_key=gemini_api_key,
    gemini_model=gemini_model,
    host=host,
    port=port,
)
