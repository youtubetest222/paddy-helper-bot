import logging

from aiogram import F, Router
from aiogram.filters import CommandStart
from aiogram.types import KeyboardButton, Message, ReplyKeyboardMarkup

router = Router()
logger = logging.getLogger("paddy-helper-bot")


def main_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="Помощь"), KeyboardButton(text="О боте")],
        ],
        resize_keyboard=True,
    )


@router.message(CommandStart())
async def cmd_start(message: Message) -> None:
    await message.answer(
        "Привет! Я твой помощник Падди. Напиши любой вопрос — помогу разобраться.",
        reply_markup=main_menu(),
    )


@router.message(F.text == "Помощь")
async def btn_help(message: Message) -> None:
    await message.answer("Просто отправь сообщение с задачей или вопросом.")


@router.message(F.text == "О боте")
async def btn_about(message: Message) -> None:
    await message.answer("Я бот-помощник Падди, работаю на aiogram 3 и Render.")


@router.message(F.text)
async def handle_text(message: Message) -> None:
    text = (message.text or "").strip()
    if not text:
        return
    await message.answer(f"Принял сообщение: {text}")
