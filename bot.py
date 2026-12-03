import asyncio
import json
import os
from datetime import datetime
from urllib.parse import urlencode

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (CallbackQuery, KeyboardButton, Message,
                           ReplyKeyboardMarkup, ReplyKeyboardRemove, WebAppInfo)
from aiogram.utils.keyboard import InlineKeyboardBuilder

# ---------- НАСТРОЙКИ (поменяй под себя) ----------
TOKEN = os.getenv("BOT_TOKEN", "9168587009:AAGXYWMljKVqlrBE80zTOWS4IlB-mS5DYpQ")
WEBAPP_URL = os.getenv("WEBAPP_URL", "https://Booksy.uz/index.html")  # ссылка на мини-приложение (HTTPS)
MASTER_CHAT_ID = int(os.getenv("MASTER_CHAT_ID", "0"))  # твой chat id, чтобы получать уведомления (0 = выключено)

SERVICES = {
    "Барбер": {"title": "Стрижка и борода", "price": 120000, "min": 45,
               "masters": {"Андрей": 10, "Кирилл": 7}},
    "Косметолог": {"title": "Чистка лица", "price": 250000, "min": 60,
                   "masters": {"Малика": 8, "Дилноза": 5}},
}
HOURS = ["14:00", "15:00", "16:00", "17:00", "18:00"]
BUSY = {("Андрей", "15:00"), ("Андрей", "16:00"), ("Кирилл", "14:00"), ("Малика", "17:00")}
MONTHS = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля",
          "августа", "сентября", "октября", "ноября", "декабря"]


class Form(StatesGroup):
    name = State()
    service = State()
    master = State()
    time = State()


dp = Dispatcher(storage=MemoryStorage())


def today_text() -> str:
    d = datetime.now()
    return f"{d.day} {MONTHS[d.month - 1]}"


@dp.message(CommandStart())
async def start(m: Message, state: FSMContext):
    await state.clear()
    await state.set_state(Form.name)
    await m.answer("Привет! 👋 Я помогу записаться за 10 секунд.\n\nКак вас зовут?",
                   reply_markup=ReplyKeyboardRemove())


@dp.message(Form.name, F.text)
async def got_name(m: Message, state: FSMContext):
    await state.update_data(name=m.text.strip()[:30])
    await state.set_state(Form.service)
    kb = InlineKeyboardBuilder()
    for s in SERVICES:
        kb.button(text=s, callback_data=f"svc:{s}")
    kb.adjust(2)
    await m.answer(f"Приятно познакомиться, {m.text.strip()}! ✨\nКакая услуга нужна?",
                   reply_markup=kb.as_markup())


@dp.callback_query(Form.service, F.data.startswith("svc:"))
async def got_service(c: CallbackQuery, state: FSMContext):
    svc = c.data.split(":", 1)[1]
    await state.update_data(svc=svc)
    await state.set_state(Form.master)
    kb = InlineKeyboardBuilder()
    for name, years in SERVICES[svc]["masters"].items():
        kb.button(text=f"{name} · стаж {years} лет", callback_data=f"m:{name}")
    kb.adjust(1)
    await c.message.edit_text(f"Услуга: {svc}\nВыберите мастера:", reply_markup=kb.as_markup())
    await c.answer()


def time_keyboard(master: str):
    kb = InlineKeyboardBuilder()
    for h in HOURS:
        free = (master, h) not in BUSY
        kb.button(text=f"{h}{'✅' if free else '❌'}", callback_data=f"t:{h}" if free else "busy")
    kb.adjust(3)
    return kb.as_markup()


@dp.callback_query(Form.master, F.data.startswith("m:"))
async def got_master(c: CallbackQuery, state: FSMContext):
    master = c.data.split(":", 1)[1]
    await state.update_data(master=master)
    await state.set_state(Form.time)
    await c.message.edit_text(f"Мастер: {master}\nВыберите время на сегодня:",
                              reply_markup=time_keyboard(master))
    await c.answer()


@dp.callback_query(F.data == "busy")
async def busy(c: CallbackQuery):
    await c.answer("Это время занято, выберите другое", show_alert=True)


@dp.callback_query(Form.time, F.data.startswith("t:"))
async def got_time(c: CallbackQuery, state: FSMContext):
    time = c.data.split(":", 1)[1]
    await state.update_data(time=time)
    d = await state.get_data()
    s = SERVICES[d["svc"]]
    kb = InlineKeyboardBuilder()
    kb.button(text="Записаться", callback_data="book")
    kb.button(text="Отменить", callback_data="cancel")
    kb.adjust(2)
    price = f"{s['price']:,}".replace(",", " ")
    await c.message.edit_text(
        f"Проверьте запись:\n\n👤 {d['name']}\n💈 {d['svc']}: {s['title']}\n"
        f"🧑‍🎨 Мастер: {d['master']}\n📅 {today_text()}, {time}\n💰 {price} сум",
        reply_markup=kb.as_markup())
    await c.answer()


@dp.callback_query(F.data == "cancel")
async def cancel(c: CallbackQuery, state: FSMContext):
    await state.clear()
    await c.message.edit_text("Запись отменена. Чтобы начать заново, нажмите /start")
    await c.answer()


@dp.callback_query(Form.time, F.data == "book")
async def book(c: CallbackQuery, state: FSMContext):
    d = await state.get_data()
    if (d["master"], d["time"]) in BUSY:
        await c.answer("Это время только что заняли", show_alert=True)
        return
    s = SERVICES[d["svc"]]
    params = urlencode({"name": d["name"], "svc": s["title"], "master": d["master"],
                        "time": d["time"], "date": today_text(), "price": s["price"],
                        "dur": s["min"]})
    kb = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="💳 Открыть оплату", web_app=WebAppInfo(url=f"{WEBAPP_URL}?{params}"))]],
        resize_keyboard=True, one_time_keyboard=True)
    await c.message.edit_text("Почти готово! Нажмите кнопку ниже, чтобы оплатить запись 👇")
    await c.message.answer("Оплата открывается внутри Telegram", reply_markup=kb)
    await c.answer()


@dp.message(F.web_app_data)
async def paid(m: Message, state: FSMContext, bot: Bot):
    d = json.loads(m.web_app_data.data)
    BUSY.add((d["master"], d["time"]))
    await state.clear()
    await m.answer(f"✅ Вы успешно записались!\n\n{d['svc']} у мастера {d['master']}\n"
                   f"📅 {d['date']}, {d['time']}\nМы напомним за час до визита.",
                   reply_markup=ReplyKeyboardRemove())
    if MASTER_CHAT_ID:
        await bot.send_message(MASTER_CHAT_ID,
                               f"🔔 Новая запись\n{d['name']} · {d['svc']}\n{d['date']}, {d['time']} (мастер {d['master']})")


async def main():
    await dp.start_polling(Bot(TOKEN))


if __name__ == "__main__":
    asyncio.run(main())

