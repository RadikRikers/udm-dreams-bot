import asyncio
import logging
from datetime import datetime
import os
import json
from tempfile import NamedTemporaryFile

from aiogram import Bot, Dispatcher, Router, F
from aiogram.types import Message, ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove
from aiogram.filters import CommandStart
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage

import gspread
from oauth2client.service_account import ServiceAccountCredentials

# 🔑 Получаем токен и JSON из переменных окружения
BOT_TOKEN = os.getenv("BOT_TOKEN")
if not BOT_TOKEN:
    raise ValueError("Переменная BOT_TOKEN не задана!")

# Получаем JSON-строку сервисного аккаунта
google_creds_json_str = os.getenv("GOOGLE_CREDENTIALS_JSON")
if not google_creds_json_str:
    raise ValueError("Переменная GOOGLE_CREDENTIALS_JSON не задана!")

# Создаём временный файл для gspread
with NamedTemporaryFile(mode='w+', delete=False, suffix='.json') as f:
    json.dump(json.loads(google_creds_json_str), f)
    GOOGLE_CREDENTIALS_FILE = f.name

# 📊 Подключение к Google Sheets
def get_sheet():
    scope = [
        "https://spreadsheets.google.com/feeds",
        "https://www.googleapis.com/auth/drive"
    ]
    creds = ServiceAccountCredentials.from_json_keyfile_name(GOOGLE_CREDENTIALS_FILE, scope)
    client = gspread.authorize(creds)
    sheet = client.open("Мечты отрядов Удмуртии").sheet1  # ← Замените, если нужно
    return sheet

# 🧭 FSM состояния — ДОБАВЛЕНО СОСТОЯНИЕ REPEAT
class DreamForm(StatesGroup):
    dream = State()
    role = State()
    repeat = State()  # <-- Новое: спрашиваем, хочет ли пользователь повторить

# 🤖 Инициализация
router = Router()

# 🎛️ Клавиатуры
def get_start_kb():
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="Озвучить свою мечту")]],
        resize_keyboard=True,
        one_time_keyboard=True
    )

def get_role_kb():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="Кандидат")],
            [KeyboardButton(text="Боец")],
            [KeyboardButton(text="Старик")],
            [KeyboardButton(text="Ветеран")],
            [KeyboardButton(text="Друг движения")],
        ],
        resize_keyboard=True,
        one_time_keyboard=True
    )

def get_repeat_kb():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="Да"), KeyboardButton(text="Нет")]
        ],
        resize_keyboard=True,
        one_time_keyboard=True
    )

# 🚀 /start
@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "<b>Привет, отряды Удмуртии!</b>\n"
        "Я бот, который собирает мечты отрядников из Удмуртии, чтобы они точно сбылись!"
        "\n"
        "\n"
        "Мы готовим стратегию развития организации. Хотим, чтобы мнение каждого было учтено." 
       "\n"
       "\n"
        "Чтобы приступить, нажми на кнопку ниже",
        parse_mode="HTML",
        reply_markup=get_start_kb()
    )

# 🌟 Обработка кнопки "Озвучить свою мечту"
@router.message(F.text == "Озвучить свою мечту")
async def start_dream_form(message: Message, state: FSMContext):
    await state.set_state(DreamForm.dream)
    await message.answer(
        "Какая у тебя мечта для студенческих отрядов Удмуртии?",
        reply_markup=ReplyKeyboardRemove()
    )

# 📝 Обработка мечты
@router.message(DreamForm.dream)
async def process_dream(message: Message, state: FSMContext):
    if not message.text or not message.text.strip():
        await message.answer("Пожалуйста, введи текст мечты.")
        return
    await state.update_data(dream=message.text)
    await state.set_state(DreamForm.role)
    await message.answer(
        "Твой статус в отрядах?",
        reply_markup=get_role_kb()
    )

# 👤 Обработка роли
@router.message(DreamForm.role)
async def process_role(message: Message, state: FSMContext):
    valid_roles = { "Кандидат", "Боец", "Старик", "Ветеран", "Друг движения"}
    if message.text not in valid_roles:
        await message.answer("Пожалуйста, выбери одну из кнопок: Кандидат, Боец, Старик, Ветеран, Друг движения.")
        return

    user_data = await state.get_data()
    dream = user_data["dream"]
    role = message.text

    # 📥 Сохранение в Google Sheets
    try:
        sheet = get_sheet()
        row = [
            dream,
            role,
            message.from_user.id,
            message.from_user.username or "не указан",
            datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        ]
        sheet.append_row(row)
    except Exception as e:
        logging.error(f"Ошибка записи в таблицу: {e}")
        await message.answer("Произошла ошибка при сохранении. Попробуй позже.")
        return

    # ✅ Сообщение благодарности
    await message.answer(
        "Спасибо за участие в опросе! Верим, что твоя мечта для отрядов Удмуртии обязательно реализуется!"
    )

    # ➡️ Спрашиваем, хочет ли пользователь повторить
    await state.set_state(DreamForm.repeat)
    await message.answer(
        "Хочешь оставить ещё одну мечту?",
        reply_markup=get_repeat_kb()
    )

# 🔄 Обработка повтора
@router.message(DreamForm.repeat)
async def process_repeat(message: Message, state: FSMContext):
    if message.text == "Да":
        # 🔄 Начинаем опрос заново
        await state.clear()
        await state.set_state(DreamForm.dream)
        await message.answer(
            "Какая у тебя мечта для студенческих отрядов Удмуртии?",
            reply_markup=ReplyKeyboardRemove()
        )
    elif message.text == "Нет":
        # 👋 Завершаем
        await state.clear()
        await message.answer(
            "Спасибо! Возвращайся, когда появится новая мечта 😊."
            "\n"
            "\n"
            "Чтобы снова запустить бота нажми /start",
            reply_markup=ReplyKeyboardRemove()
        )
    else:
        # ❗ Неверный ввод — просим выбрать кнопку
        await message.answer(
            "Пожалуйста, выбери: Да или Нет",
            reply_markup=get_repeat_kb()
        )

# 🔄 Обработка любых других сообщений (возврат к текущему шагу)
@router.message()
async def fallback_handler(message: Message, state: FSMContext):
    current_state = await state.get_state()
    if current_state == DreamForm.dream:
        await message.answer("Пожалуйста, введи свою мечту текстом.")
    elif current_state == DreamForm.role:
        await message.answer("Пожалуйста, выбери свою роль, используя кнопки ниже.", reply_markup=get_role_kb())
    elif current_state == DreamForm.repeat:
        await message.answer("Пожалуйста, выбери: Да или Нет", reply_markup=get_repeat_kb())
    else:
        await message.answer("Начни с команды /start", reply_markup=get_start_kb())

# 🚦 Запуск бота
async def main():
    logging.basicConfig(level=logging.INFO)
    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(router)

    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())