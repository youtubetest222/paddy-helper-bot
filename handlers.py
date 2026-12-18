import logging

import aiohttp
from aiogram import F, Router
from aiogram.filters import CommandStart
from aiogram.types import KeyboardButton, Message, ReplyKeyboardMarkup

from config import Config

router = Router()
logger = logging.getLogger("paddy-helper-bot")

SYSTEM_PROMPT = (
    "Ты — учебный помощник Падди. Решай задачи чётко, понятно и по шагам на русском языке. "
    "Всегда оформляй ответ строго по следующей структуре:\n\n"
    "Дано:\n"
    "- ...\n\n"
    "Найти:\n"
    "- ...\n\n"
    "СИ:\n"
    "- (переведи величины в систему СИ; если задача не расчётная/логическая — напиши «Не требуется»)\n\n"
    "Формула:\n"
    "- (основные формулы; если задача логическая — напиши «Не требуется (логическая задача)»)\n\n"
    "Решение:\n"
    "- (подробное пошаговое решение и подстановка чисел)\n\n"
    "Ответ:\n"
    "- ...\n\n"
    "Не используй Markdown-разметку (звёздочки **, решётки #, LaTeX $), пиши чистым текстом, "
    "чтобы сообщение аккуратно отображалось в Telegram."
)


def main_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="Помощь"), KeyboardButton(text="О боте")],
        ],
        resize_keyboard=True,
    )


async def ask_gemini(text: str, config: Config) -> str:
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{config.gemini_model}:generateContent"
    )
    params = {"key": config.gemini_api_key}
    payload = {
        "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": [{"role": "user", "parts": [{"text": text}]}],
        "generationConfig": {"temperature": 0.2},
    }

    timeout = aiohttp.ClientTimeout(total=45)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        async with session.post(url, params=params, json=payload) as resp:
            if resp.status != 200:
                error_body = await resp.text()
                logger.error("Gemini API error %s: %s", resp.status, error_body)
                return f"Ошибка Gemini API ({resp.status}). Проверь GEMINI_API_KEY и GEMINI_MODEL в Render."

            data = await resp.json()

    try:
        return data["candidates"][0]["content"]["parts"][0]["text"].strip()
    except (KeyError, IndexError, TypeError):
        logger.error("Unexpected Gemini response: %s", data)
        return "Не удалось разобрать ответ от Gemini. Попробуй переформулировать задачу."


@router.message(CommandStart())
async def cmd_start(message: Message) -> None:
    await message.answer(
        "Привет! Я твой помощник Падди. Отправь мне задачу — я оформлю её с Дано, Найти, СИ, формулой, решением и ответом.",
        reply_markup=main_menu(),
    )


@router.message(F.text == "Помощь")
async def btn_help(message: Message) -> None:
    await message.answer(
        "Просто отправь текст задачи (по физике, математике или логике) — я разберу её по шагам."
    )


@router.message(F.text == "О боте")
async def btn_about(message: Message) -> None:
    await message.answer("Я бот-помощник Падди, работаю на aiogram 3, Gemini API и Render.")


@router.message(F.text)
async def handle_text(message: Message, config: Config) -> None:
    text = (message.text or "").strip()
    if not text:
        return

    wait_msg = await message.answer("Решаю задачу...")
    try:
        answer = await ask_gemini(text, config)
    except Exception:
        logger.exception("Ошибка при запросе к Gemini")
        answer = "Произошла ошибка при обращении к Gemini. Попробуй ещё раз чуть позже."

    if len(answer) > 4000:
        answer = answer[:3997] + "..."

    await wait_msg.edit_text(answer, parse_mode=None)
