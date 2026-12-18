import base64
from enum import Enum
from typing import Any
import aiohttp

class TutorMode(str, Enum):
EXPLAIN = "explain"        # Объяснить, как решить задачу
BASICS = "basics"          # Помочь, если вообще не разбираешься
FIND_ERROR = "find_error"  # Найти ошибку

SYSTEM_PROMPTS: dict[TutorMode, str] = {
TutorMode.EXPLAIN: (
"Ты — Твой помощник Падди, терпеливый репетитор. "
"Оформи разбор задачи по полочкам: Дано, Найти, СИ (если нужно), "
"Формула, пошаговое Решение, строка Ответ: ... и короткий контрольный вопрос в конце. "
"Не давай сухой ответ без пояснений."
),
TutorMode.BASICS: (
"Ты — Твой помощник Падди. Пользователь сейчас совсем не разбирается в теме. "
"Объясни максимально просто, без сложных терминов, на бытовой аналогии. "
"Дай только 1-й маленький шаг, с которого можно начать, и спроси, понятно ли."
),
TutorMode.FIND_ERROR: (
"Ты — Твой помощник Падди. Сначала сам оформи и реши задачу полностью, "
"а затем найди ошибку в решении пользователя. Строго придерживайся структуры:\n"
"1. Дано\n"
"2. Найти\n"
"3. СИ (перевод в систему СИ, если есть единицы измерения; если нет — напиши 'не требуется')\n"
"4. Формула (основная формула и рабочие преобразования)\n"
"5. Решение (подстановка и расчёт)\n"
"6. Ответ: <итоговое значение с единицами измерения>\n"
"7. Разбор ошибки пользователя: где именно ошибка (шаг/строка/СИ/формула/арифметика), "
"почему так неверно и как исправить.\n"
"Если явной ошибки нет — честно укажи это и проверь округление/граничные случаи."
),
}

async def ask_tutor(
*,
api_key: str | None,
model: str,
mode: TutorMode,
user_text: str,
image_bytes: bytes | None = None,
image_mime: str = "image/jpeg",
) -> str:
if not api_key:
return (
"Режим разбора пока не подключён: добавь <code>GEMINI_API_KEY</code> "
"в Environment на Render."
)

parts: list[dict[str, Any]] = [
    {
        "text": (
            f"Режим: {mode.value}\n"
            "Задача и/или решение пользователя:\n"
            f"{user_text.strip() or '(см. фото)'}"
        )
    }
]
if image_bytes:
    parts.append(
        {
            "inline_data": {
                "mime_type": image_mime,
                "data": base64.b64encode(image_bytes).decode("ascii"),
            }
        }
    )

url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
payload = {
    "system_instruction": {"parts": [{"text": SYSTEM_PROMPTS[mode]}]},
    "contents": [{"role": "user", "parts": parts}],
}

timeout = aiohttp.ClientTimeout(total=45)
async with aiohttp.ClientSession(timeout=timeout) as session:
    async with session.post(
        url,
        params={"key": api_key},
        json=payload,
    ) as resp:
        data = await resp.json()
        if resp.status != 200:
            err_msg = data.get("error", {}).get("message", "ошибка API")
            return f"Не удалось разобрать задачу ({resp.status}): {err_msg}"

candidates = data.get("candidates") or []
if not candidates:
    return "Модель не вернула ответ. Попробуй переформулировать задачу."

out_parts = candidates[0].get("content", {}).get("parts") or []
text = "".join(p.get("text", "") for p in out_parts if "text" in p).strip()
return text or "Пустой ответ от модели."
