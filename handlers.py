import base64
import logging
import re
from typing import Any

import aiohttp
from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
)

from config import Config

router = Router()
logger = logging.getLogger("paddy-helper-bot")

SYSTEM_PROMPT = r"""
Ты — Падди, доброжелательный и точный помощник по физике для ученика 7 класса.
Отвечай на русском языке простыми словами, на уровне 7 класса.
Для расчётной задачи обязательно используй структуру:

Дано:
(величины и значения)

Найти:
(что требуется найти)

СИ:
(перевод всех величин в СИ; если перевод не нужен, так и напиши)

Формула:
(формула и, если нужно, её преобразование)

Решение:
(подстановка чисел, вычисления с единицами измерения и понятные шаги)

Ответ:
(краткий итог с единицами измерения)

Не придумывай отсутствующие данные. Если условие неполное или неоднозначное,
сначала задай уточняющий вопрос. Проверяй размерности, арифметику и единицы.
Если задача не относится к физике, вежливо объясни, что этот бот предназначен
для физики 7 класса, но можешь помочь с близким школьным вопросом.
Не используй Markdown-заголовки и LaTeX-разметку. Пиши формулы обычными
символами, чтобы они корректно отображались в Telegram.

СТРОГОЕ ОФОРМЛЕНИЕ:
- Никогда не используй LaTeX-команды: \frac, \rho, \sqrt, \cdot,
  \times, \text и любые другие команды с обратной косой чертой.
- Не используй delimiters LaTeX: $, $$, \[ \], \( \).
- Не создавай горизонтальные линии и разделители из дефисов, подчёркиваний
  или звёздочек.
- Формулы пиши обычным текстом: ρ, Δ, √, ×, ÷, =; дроби — через /.
- Для цифровых индексов используй символы ₀ ₁ ₂ ₃ ₄ ₅ ₆ ₇ ₈ ₉.
- Не добавляй в конце ответа пояснения о правилах оформления.
- Сохраняй разделы Дано, Найти, СИ, Формула, Решение, Ответ.
""".strip()

PHOTO_SOLVE_PROMPT = """
Реши физическую задачу, изображённую на фотографии. Сначала внимательно
перепиши условие и числовые данные. Если фото размыто или часть условия
не читается, не угадывай — попроси прислать более чёткое фото.
Если условие читается, оформи решение для 7 класса строго так:
Дано, Найти, СИ, Формула, Решение, Ответ.
Проверь вычисления и единицы измерения. Пиши на русском языке.
Не используй LaTeX-команды, знаки $, математические блоки или горизонтальные
разделители. Формулы записывай обычными символами (например: V₁ = (mл + mг) / ρв).
""".strip()

PHOTO_CHECK_PROMPT = """
Проверь рукописное решение ученика по физике за 7 класс на фотографии.
Прочитай условие и запись ученика. Проверь:
1) правильно ли выписано «Дано» и «Найти»;
2) верно ли выполнен перевод в СИ;
3) правильно ли выбрана и преобразована формула;
4) верны ли подстановка, вычисления и единицы;
5) совпадает ли итоговый ответ с решением.
Не выдумывай нечитаемые фрагменты. Если фото неразборчиво, попроси переснять.
Если всё правильно, прямо напиши, что решение верное. Если есть ошибки,
укажи конкретный шаг, объясни почему и покажи исправление.
Отвечай доброжелательно и понятно, без оценивания личности ученика.
""".strip()


class UserStates(StatesGroup):
    waiting_for_check_photo = State()
    waiting_for_topic = State()
    waiting_for_practice_answer = State()


def main_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🧮 Решить задачу")],
            [
                KeyboardButton(text="📝 Доп. задание"),
                KeyboardButton(text="📸 Проверить решение"),
            ],
            [KeyboardButton(text="💡 Теория"), KeyboardButton(text="ℹ️ О боте")],
        ],
        resize_keyboard=True,
        input_field_placeholder="Напиши задачу или выбери раздел",
    )


def practice_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="📝 Решить дополнительное задание",
                    callback_data="paddy:practice",
                )
            ]
        ]
    )


def _read_braced(text: str, start: int) -> tuple[str, int]:
    """Read a balanced {...} group, returning its content and next position."""
    if start >= len(text) or text[start] != "{":
        return "", start
    depth = 0
    for index in range(start, len(text)):
        if text[index] == "{":
            depth += 1
        elif text[index] == "}":
            depth -= 1
            if depth == 0:
                return text[start + 1:index], index + 1
    return text[start + 1:], len(text)


def _plain_latex(text: str) -> str:
    """Convert common accidental LaTeX output into Telegram-safe plain text."""
    result = []
    i = 0
    commands = {
        r"\rho": "ρ", r"\mu": "μ", r"\Delta": "Δ",
        r"\pi": "π", r"\cdot": "·", r"\times": "×",
        r"\div": "÷", r"\le": "≤", r"\ge": "≥",
        r"\neq": "≠", r"\approx": "≈", r"\rightarrow": "→",
        r"\pm": "±", r"\infty": "∞",
    }
    while i < len(text):
        if text.startswith(r"\frac", i):
            j = i + len(r"\frac")
            while j < len(text) and text[j].isspace():
                j += 1
            numerator, after_num = _read_braced(text, j)
            j = after_num
            while j < len(text) and text[j].isspace():
                j += 1
            denominator, after_den = _read_braced(text, j)
            if after_num > i + len(r"\frac") and after_den > j:
                result.append(f"({ _plain_latex(numerator).strip() }) / ({ _plain_latex(denominator).strip() })")
                i = after_den
                continue
        if text.startswith(r"\sqrt", i):
            j = i + len(r"\sqrt")
            while j < len(text) and text[j].isspace():
                j += 1
            value, after = _read_braced(text, j)
            if after > j:
                result.append(f"√({_plain_latex(value).strip()})")
                i = after
                continue
        matched = False
        if text[i] == "\\":
            for command, replacement in commands.items():
                if text.startswith(command, i):
                    result.append(replacement)
                    i += len(command)
                    matched = True
                    break
            if matched:
                continue
            # Remove unknown LaTeX command names but retain their readable text.
            j = i + 1
            while j < len(text) and text[j].isalpha():
                j += 1
            if j > i + 1:
                command_name = text[i + 1:j]
                if command_name in {"text", "mathrm", "mathbf", "operatorname"}:
                    while j < len(text) and text[j].isspace():
                        j += 1
                    value, after = _read_braced(text, j)
                    if after > j:
                        result.append(_plain_latex(value))
                        i = after
                        continue
                i = j
                continue
        result.append(text[i])
        i += 1

    cleaned = "".join(result)
    cleaned = cleaned.replace("\\[", "").replace("\\]", "")
    cleaned = cleaned.replace("\\(", "").replace("\\)", "")
    cleaned = cleaned.replace("$$", "").replace("$", "")
    # Common physical subscripts: remove underscore before Cyrillic labels.
    for subscript in ("л", "г", "в", "ст", "воды", "льда"):
        cleaned = cleaned.replace("_" + subscript, subscript)
    # Convert numeric indices to Unicode subscripts.
    for digit, sub in zip("0123456789", "₀₁₂₃₄₅₆₇₈₉"):
        cleaned = cleaned.replace("_" + digit, sub)
    cleaned = cleaned.replace("_{", "").replace("}", "")
    # Remove horizontal Markdown separators, while preserving ordinary hyphens.
    lines = [line for line in cleaned.splitlines()
             if not re.fullmatch(r"\s*(?:-{3,}|_{3,}|\*{3,})\s*", line)]
    cleaned = "\n".join(lines)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    return cleaned.strip()


async def ask_gemini(
    parts: list[dict[str, Any]],
    config: Config,
    system_prompt: str = SYSTEM_PROMPT,
) -> str:
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"{config.gemini_model}:generateContent"
    )
    payload = {
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {
            "temperature": 0.2,
            "maxOutputTokens": 1800,
        },
    }

    timeout = aiohttp.ClientTimeout(total=60)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        async with session.post(
            url,
            params={"key": config.gemini_api_key},
            json=payload,
        ) as response:
            if response.status != 200:
                # Не записываем API-ключ в логи и не показываем ответ API целиком ученику.
                error_body = await response.text()
                logger.error(
                    "Gemini API вернул HTTP %s. Ответ: %s",
                    response.status,
                    error_body[:1200],
                )
                if response.status in (401, 403):
                    return (
                        "Не удалось подключиться к Gemini: ключ API недействителен "
                        "или у него нет доступа. Проверь GEMINI_API_KEY в Render."
                    )
                if response.status == 404:
                    return (
                        "Gemini не нашёл указанную модель. Проверь GEMINI_MODEL "
                        "в Render. Можно удалить эту переменную, чтобы использовалась "
                        "модель по умолчанию."
                    )
                if response.status == 429:
                    return (
                        "Сейчас превышен лимит запросов Gemini. Подожди немного "
                        "и попробуй ещё раз."
                    )
                return (
                    f"Gemini временно вернул ошибку {response.status}. "
                    "Попробуй ещё раз позже."
                )

            data = await response.json()

    candidates = data.get("candidates") or []
    if not candidates:
        logger.warning("Gemini не вернул candidates: %s", data)
        return (
            "Gemini не смог сформировать ответ. Попробуй переформулировать "
            "условие или отправить более чёткую фотографию."
        )

    content = candidates[0].get("content") or {}
    response_parts = content.get("parts") or []
    answer = "\n".join(
        part.get("text", "")
        for part in response_parts
        if isinstance(part, dict) and part.get("text")
    ).strip()

    if not answer:
        logger.warning("Gemini вернул пустой текст. finishReason=%s",
                       candidates[0].get("finishReason"))
        return (
            "Не получилось прочитать ответ Gemini. Попробуй отправить задачу "
            "ещё раз или немного изменить формулировку."
        )
    return _plain_latex(answer)


async def answer_in_chunks(
    message: Message,
    answer: str,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> None:
    # Telegram ограничивает длину одного сообщения примерно 4096 символами.
    chunks = [answer[i:i + 3900] for i in range(0, len(answer), 3900)] or [answer]
    for index, chunk in enumerate(chunks):
        markup = reply_markup if index == len(chunks) - 1 else None
        await message.answer(chunk, parse_mode=None, reply_markup=markup)


async def get_photo_parts(message: Message) -> list[dict[str, Any]]:
    photo = message.photo[-1]
    telegram_file = await message.bot.get_file(photo.file_id)
    file_data = await message.bot.download_file(telegram_file.file_path)
    image_bytes = file_data.read()
    encoded = base64.b64encode(image_bytes).decode("ascii")
    return [
        {
            "inline_data": {
                "mime_type": "image/jpeg",
                "data": encoded,
            }
        }
    ]


@router.message(F.text == "🧮 Решить задачу")
async def choose_solve(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(
        "Отправь условие задачи текстом или фотографией. "
        "Я оформлю решение: Дано, Найти, СИ, Формула, Решение, Ответ.",
        reply_markup=main_menu(),
    )


@router.message(F.text == "📸 Проверить решение")
async def choose_check(message: Message, state: FSMContext) -> None:
    await state.set_state(UserStates.waiting_for_check_photo)
    await message.answer(
        "Пришли фотографию тетради целиком, чтобы были хорошо видны условие "
        "и все шаги решения. Я проверю формулы, СИ и вычисления.",
        reply_markup=main_menu(),
    )


@router.message(F.text == "💡 Теория")
async def choose_theory(message: Message, state: FSMContext) -> None:
    await state.set_state(UserStates.waiting_for_topic)
    await message.answer(
        "Напиши тему по физике за 7 класс, например: «плотность», "
        "«скорость», «масса» или «давление». Я объясню её простыми словами."
    )


@router.message(F.text == "📝 Доп. задание")
async def choose_practice(message: Message, state: FSMContext, config: Config) -> None:
    data = await state.get_data()
    last_task = data.get("last_task", "")
    prompt = (
        "Составь одну новую самостоятельную задачу по физике для 7 класса, "
        "похожую по теме и сложности на задачу ниже. Не показывай решение и ответ. "
        "В конце попроси ученика прислать ход решения и ответ.\n\n"
        f"Исходная задача:\n{last_task or 'Выбери базовую тему физики 7 класса.'}"
    )
    wait_msg = await message.answer("Подбираю задание для тренировки...")
    try:
        answer = await ask_gemini([{"text": prompt}], config, SYSTEM_PROMPT)
    except Exception:
        logger.exception("Ошибка при создании дополнительного задания")
        answer = "Не получилось создать задание. Попробуй ещё раз немного позже."
    await state.set_state(UserStates.waiting_for_practice_answer)
    await state.update_data(practice_task=answer)
    await wait_msg.edit_text(answer, parse_mode=None)


@router.callback_query(F.data == "paddy:practice")
async def practice_callback(
    callback: CallbackQuery,
    state: FSMContext,
    config: Config,
) -> None:
    await callback.answer()
    data = await state.get_data()
    last_task = data.get("last_task", "")
    prompt = (
        "Составь одну новую задачу по физике за 7 класс, похожую по теме "
        "и сложности на исходную. Не давай решение и ответ. Попроси ученика "
        "прислать своё решение.\n\n"
        f"Исходная задача:\n{last_task or 'Базовая задача по физике 7 класса.'}"
    )
    if callback.message:
        wait_msg = await callback.message.answer("Готовлю дополнительное задание...")
        try:
            answer = await ask_gemini([{"text": prompt}], config)
        except Exception:
            logger.exception("Ошибка при создании задания")
            answer = "Не получилось создать задание. Попробуй ещё раз позже."
        await state.set_state(UserStates.waiting_for_practice_answer)
        await state.update_data(practice_task=answer)
        await wait_msg.edit_text(answer, parse_mode=None)


@router.message(UserStates.waiting_for_topic, F.text)
async def explain_topic(message: Message, state: FSMContext, config: Config) -> None:
    topic = (message.text or "").strip()
    wait_msg = await message.answer("Готовлю объяснение...")
    prompt = (
        f"Объясни тему «{topic}» для ученика 7 класса: дай простое определение, "
        "объясни физический смысл, приведи основные формулы с обозначениями и "
        "единицами СИ, а затем один короткий пример. Не усложняй."
    )
    try:
        answer = await ask_gemini([{"text": prompt}], config)
    except Exception:
        logger.exception("Ошибка при объяснении темы")
        answer = "Не получилось подготовить объяснение. Попробуй ещё раз позже."
    await state.clear()
    await answer_in_chunks(message, answer)
    await wait_msg.delete()


@router.message(UserStates.waiting_for_practice_answer, F.text)
async def check_practice_answer(
    message: Message,
    state: FSMContext,
    config: Config,
) -> None:
    data = await state.get_data()
    task = data.get("practice_task", "")
    student_answer = (message.text or "").strip()
    wait_msg = await message.answer("Проверяю твоё решение...")
    prompt = (
        "Проверь ответ ученика на тренировочную задачу. Не считай ответ верным "
        "только по совпадению числа: оцени ход решения, формулу, единицы и вычисления. "
        "Если ученик прислал только число, проверь его и попроси при необходимости "
        "показать решение. Объясни ошибки и покажи правильный ход решения.\n\n"
        f"Задание:\n{task}\n\nОтвет ученика:\n{student_answer}"
    )
    try:
        answer = await ask_gemini([{"text": prompt}], config)
    except Exception:
        logger.exception("Ошибка проверки тренировочного ответа")
        answer = "Не получилось проверить ответ. Попробуй ещё раз позже."
    await state.clear()
    await answer_in_chunks(message, answer)
    await wait_msg.delete()


@router.message(UserStates.waiting_for_check_photo, F.photo)
async def check_solution_photo(
    message: Message,
    state: FSMContext,
    config: Config,
) -> None:
    wait_msg = await message.answer("Изучаю фотографию и проверяю решение...")
    try:
        parts = await get_photo_parts(message)
        parts.insert(0, {"text": PHOTO_CHECK_PROMPT})
        answer = await ask_gemini(parts, config, PHOTO_CHECK_PROMPT)
    except Exception:
        logger.exception("Ошибка проверки фотографии решения")
        answer = (
            "Не получилось обработать фотографию. Попробуй отправить её ещё раз "
            "в хорошем качестве, без бликов и обрезанных строк."
        )
    await state.clear()
    await answer_in_chunks(message, answer)
    await wait_msg.delete()


@router.message(F.photo)
async def solve_photo(message: Message, state: FSMContext, config: Config) -> None:
    wait_msg = await message.answer("Читаю условие на фотографии и решаю задачу...")
    try:
        parts = await get_photo_parts(message)
        if message.caption:
            parts.insert(0, {"text": f"Дополнительный текст к фотографии: {message.caption}"})
        answer = await ask_gemini(parts, config, PHOTO_SOLVE_PROMPT)
        await state.update_data(last_task=message.caption or "Задача по фотографии по физике 7 класса")
    except Exception:
        logger.exception("Ошибка решения задачи по фотографии")
        answer = (
            "Не получилось прочитать фотографию. Пришли более чёткое фото: "
            "лист целиком, хорошее освещение, текст без размытия."
        )
    await wait_msg.delete()
    await answer_in_chunks(message, answer, practice_keyboard())


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(
        "Привет! Я Падди — твой помощник по физике за 7 класс. ⚛️\n\n"
        "Отправь условие текстом или фотографией. Я оформлю решение с Дано, "
        "Найти, СИ, формулой, решением и ответом.\n\n"
        "Также я могу проверить фотографию твоей тетради, объяснить тему "
        "и дать дополнительное задание для тренировки.",
        reply_markup=main_menu(),
    )




@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(
        "Чем я могу помочь? ⚛️\\n\\n"
        "🧮 Решить задачу — отправь условие текстом или фотографией.\\n"
        "📸 Проверить решение — пришли фото своей тетради.\\n"
        "💡 Теория — выбери тему по физике за 7 класс.\\n"
        "📝 Доп. задание — получи задачу для тренировки.\\n\\n"
        "Команды: /start — открыть меню, /help — показать эту справку.",
        reply_markup=main_menu(),
    )


@router.message(F.text == "ℹ️ О боте")
async def btn_about(message: Message) -> None:
    await message.answer(
        "Я Падди — учебный помощник по физике за 7 класс.\n"
        "Умею решать задачи по тексту и фото, проверять фотографии решений, "
        "объяснять темы и создавать дополнительные задания.",
        reply_markup=main_menu(),
    )


@router.message(F.text)
async def handle_text(message: Message, state: FSMContext, config: Config) -> None:
    text = (message.text or "").strip()
    if not text:
        return

    # Если ученик находится в сценарии тренировки или теории, эти состояния
    # обработают отдельные handlers выше. Остальной текст считаем условием задачи.
    wait_msg = await message.answer("Решаю задачу...")
    try:
        answer = await ask_gemini([{"text": text}], config)
        await state.update_data(last_task=text)
    except Exception:
        logger.exception("Ошибка при решении текстовой задачи")
        answer = (
            "Произошла ошибка при обращении к Gemini. Проверь настройки "
            "GEMINI_API_KEY и GEMINI_MODEL в Render, затем попробуй ещё раз."
        )

    await wait_msg.delete()
    await answer_in_chunks(message, answer, practice_keyboard())


@router.message()
async def unsupported_message(message: Message) -> None:
    await message.answer(
        "Я пока умею работать с текстом и фотографиями. "
        "Отправь условие задачи текстом или фотографией."
    )
