import re
from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandStart
from aiogram.types import KeyboardButton, Message, ReplyKeyboardMarkup

from ai_tutor import TutorMode, ask_tutor
from config import Config

router = Router()

USER_MODES: dict[int, TutorMode] = {}

BTN_EXPLAIN = "Объяснить задачу"
BTN_BASICS = "Не разбираюсь"
BTN_ERROR = "Найти ошибку"

MAX_TG_LEN = 3900

def mode_keyboard() -> ReplyKeyboardMarkup:
return ReplyKeyboardMarkup(
keyboard=[
[KeyboardButton(text=BTN_EXPLAIN), KeyboardButton(text=BTN_BASICS)],
[KeyboardButton(text=BTN_ERROR)],
],
resize_keyboard=True,
)

def _mode_label(mode: TutorMode) -> str:
return {
TutorMode.EXPLAIN: BTN_EXPLAIN,
TutorMode.BASICS: BTN_BASICS,
TutorMode.FIND_ERROR: BTN_ERROR,
}[mode]

def _split_text(text: str, limit: int = MAX_TG_LEN) -> list[str]:
if len(text) <= limit:
return [text]
chunks: list[str] = []
rest = text
while rest:
if len(rest) <= limit:
chunks.append(rest)
break
split_at = rest.rfind("\n", 0, limit)
if split_at <= 0:
split_at = limit
chunks.append(rest[:split_at].strip())
rest = rest[split_at:].lstrip()
return [c for c in chunks if c]

async def _send_safe(message: Message, text: str) -> None:
for chunk in _split_text(text):
try:
await message.answer(chunk)
except TelegramBadRequest:
plain = re.sub(r"<[^>]+>", "", chunk)
await message.answer(plain, parse_mode=None)

@router.message(CommandStart())
async def cmd_start(message: Message) -> None:
user_id = message.from_user.id if message.from_user else 0
mode = USER_MODES.get(user_id, TutorMode.EXPLAIN)
await message.answer(
"Привет! Я — <b>Твой помощник Падди</b>.\n"
"Выбери режим кнопкой или командой:\n"
"• /explain — объяснить, как решить задачу\n"
"• /basics — помочь, если вообще не разбираешься\n"
"• /error — найти ошибку (с Дано, Найти, СИ, формулой, решением и ответом)\n\n"
f"Текущий режим: <b>{_mode_label(mode)}</b>",
reply_markup=mode_keyboard(),
)

@router.message(Command("explain"))
@router.message(F.text == BTN_EXPLAIN)
async def set_explain(message: Message) -> None:
if message.from_user:
USER_MODES[message.from_user.id] = TutorMode.EXPLAIN
await message.answer("Режим: <b>Объяснить задачу</b>. Присылай условие (текстом или фото).")

@router.message(Command("basics"))
@router.message(F.text == BTN_BASICS)
async def set_basics(message: Message) -> None:
if message.from_user:
USER_MODES[message.from_user.id] = TutorMode.BASICS
await message.answer("Режим: <b>Не разбираюсь</b>. Расскажу простыми словами и с первого шага.")

@router.message(Command("error"))
@router.message(F.text == BTN_ERROR)
async def set_error(message: Message) -> None:
if message.from_user:
USER_MODES[message.from_user.id] = TutorMode.FIND_ERROR
await message.answer(
"Режим: <b>Найти ошибку</b>. Скинь задачу и своё решение — "
"сделаю разбор (Дано, Найти, СИ, формула, решение, Ответ) и найду ошибку."
)

@router.message(F.photo | F.text)
async def handle_task(message: Message, config: Config) -> None:
user_id = message.from_user.id if message.from_user else 0
mode = USER_MODES.get(user_id, TutorMode.EXPLAIN)

image_bytes: bytes | None = None
if message.photo and message.bot:
    largest = message.photo[-1]
    file = await message.bot.get_file(largest.file_id)
    if file.file_path:
        buf = await message.bot.download_file(file.file_path)
        if buf:
            image_bytes = buf.read()

caption_or_text = message.caption or message.text or ""
await message.chat.do("typing")

answer = await ask_tutor(
    api_key=config.gemini_api_key,
    model=config.gemini_model,
    mode=mode,
    user_text=caption_or_text,
    image_bytes=image_bytes,
)
await _send_safe(message, answer)
