#!/usr/bin/env python3
"""
DAS Barber Bot — система онлайн-записи к барберу
"""

import logging
from datetime import datetime, timedelta
from telegram import (
    Update, ReplyKeyboardMarkup, ReplyKeyboardRemove,
    KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton
)
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    ConversationHandler, CallbackQueryHandler,
    filters, ContextTypes
)

from database import (
    init_db, get_client, create_client,
    get_active_appointments_count, get_client_active_appointments,
    create_appointment, get_appointment, cancel_appointment,
    complete_appointment, noshow_appointment, reschedule_appointment,
    get_today_appointments, get_future_appointments,
    add_work_interval, get_work_intervals,
    mark_first_haircut_used
)
from services import SERVICES, get_duration, calc_price_with_discount
from schedule import get_available_slots, get_available_dates, format_date

# ========================
# НАСТРОЙКИ
# ========================
BOT_TOKEN = "8820385909:AAET7CQX0Xd8hO-6cPSISYNzBfkSd6Uhk4Q"
ADMIN_ID = 928268964

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# ========================
# СОСТОЯНИЯ
# ========================
# Регистрация
REG_NAME, REG_PHONE, REG_DAS = range(3)
# Запись
BOOK_SERVICE, BOOK_DATE, BOOK_TIME, BOOK_CONFIRM = range(10, 14)
# Мои записи
MY_APPTS = 20
# Отмена
CANCEL_CONFIRM = 30
# Перенос
RESCHEDULE_DATE, RESCHEDULE_TIME, RESCHEDULE_CONFIRM = range(40, 43)
# Панель мастера
ADMIN_MENU = 50
ADMIN_INTERVAL_DATE, ADMIN_INTERVAL_TIME = range(51, 53)
ADMIN_APPT_ACTION = 60
ADMIN_RESCHEDULE_DATE, ADMIN_RESCHEDULE_TIME = range(61, 63)


# ========================
# КЛАВИАТУРЫ
# ========================

def main_keyboard():
    return ReplyKeyboardMarkup([
        ["📅 Записаться"],
        ["📋 Мои записи"],
        ["💬 Связаться с мастером"]
    ], resize_keyboard=True)


def admin_keyboard():
    return ReplyKeyboardMarkup([
        ["📅 Сегодня", "🗓 Расписание"],
        ["➕ Открыть запись"],
        ["👤 Режим клиента"]
    ], resize_keyboard=True)


# ========================
# СТАРТ
# ========================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user = update.effective_user
    client = get_client(user.id)

    if client:
        # Уже зарегистрирован
        if user.id == ADMIN_ID:
            await update.message.reply_text(
                f"С возвращением, мастер! 👋",
                reply_markup=admin_keyboard()
            )
        else:
            await update.message.reply_text(
                f"С возвращением, {client['name']}! 👋\n\nЧем могу помочь?",
                reply_markup=main_keyboard()
            )
        return ConversationHandler.END

    # Новый пользователь — регистрация
    await update.message.reply_text(
        "Привет! 👋 Добро пожаловать в барбершоп ДАС.\n\n"
        "Для записи нужно пройти быструю регистрацию.\n\n"
        "Как тебя зовут?",
        reply_markup=ReplyKeyboardRemove()
    )
    return REG_NAME


async def reg_name(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data["reg_name"] = update.message.text.strip()
    keyboard = [[KeyboardButton("📱 Отправить номер", request_contact=True)]]
    await update.message.reply_text(
        "Отлично! Теперь поделись номером телефона — мастер сможет связаться если нужно.",
        reply_markup=ReplyKeyboardMarkup(keyboard, one_time_keyboard=True, resize_keyboard=True)
    )
    return REG_PHONE


async def reg_phone(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if update.message.contact:
        phone = update.message.contact.phone_number
    else:
        phone = update.message.text.strip()
    context.user_data["reg_phone"] = phone

    keyboard = [["✅ Да, живу в ДАСе", "❌ Нет, не живу"]]
    await update.message.reply_text(
        "Живёшь в ДАСе?",
        reply_markup=ReplyKeyboardMarkup(keyboard, one_time_keyboard=True, resize_keyboard=True)
    )
    return REG_DAS


async def reg_das(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    is_das = 1 if "Да" in update.message.text else 0
    user = update.effective_user
    data = context.user_data

    create_client(
        telegram_id=user.id,
        username=user.username,
        name=data["reg_name"],
        phone=data["reg_phone"],
        is_das=is_das
    )

    das_text = "живёшь в ДАСе ✅" if is_das else "не живёшь в ДАСе"
    await update.message.reply_text(
        f"Готово, {data['reg_name']}! 🎉\n\n"
        f"Ты зарегистрирован как {das_text}.\n\n"
        "Теперь можешь записаться на стрижку!",
        reply_markup=main_keyboard()
    )
    return ConversationHandler.END


# ========================
# ЗАПИСЬ
# ========================

async def book_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user = update.effective_user
    client = get_client(user.id)

    if not client:
        await update.message.reply_text("Сначала нужно зарегистрироваться. Напиши /start")
        return ConversationHandler.END

    # Проверка лимита активных записей
    count = get_active_appointments_count(client["id"])
    if count >= 2:
        await update.message.reply_text(
            "⚠️ У тебя уже 2 активные записи — это максимум.\n\n"
            "Отмени одну из них чтобы создать новую.",
            reply_markup=main_keyboard()
        )
        return ConversationHandler.END

    context.user_data["client"] = client
    services_buttons = [[s[0]] for s in SERVICES]
    services_buttons.append(["❌ Отмена"])

    await update.message.reply_text(
        "Выбери услугу:",
        reply_markup=ReplyKeyboardMarkup(services_buttons, resize_keyboard=True)
    )
    return BOOK_SERVICE


async def book_service(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if update.message.text == "❌ Отмена":
        await update.message.reply_text("Отменено.", reply_markup=main_keyboard())
        return ConversationHandler.END

    service_name = update.message.text
    service = next((s for s in SERVICES if s[0] == service_name), None)
    if not service:
        await update.message.reply_text("Выбери услугу из списка.")
        return BOOK_SERVICE

    client = context.user_data["client"]
    is_das = client["is_das"]
    duration = get_duration(service_name, is_das)
    base_price, discount, final_price, discount_label = calc_price_with_discount(service_name, client)

    context.user_data["service_name"] = service_name
    context.user_data["service_duration"] = duration
    context.user_data["service_price"] = final_price
    context.user_data["service_discount"] = discount

    # Ищем доступные даты
    dates = get_available_dates(duration)
    if not dates:
        await update.message.reply_text(
            "😔 К сожалению, сейчас нет доступных слотов.\n"
            "Попробуй позже — мастер откроет запись.",
            reply_markup=main_keyboard()
        )
        return ConversationHandler.END

    price_text = f"{final_price} ₽"
    if discount:
        price_text = f"~~{base_price} ₽~~ → {final_price} ₽ ({discount_label})"

    date_buttons = [[format_date(d) + f"|{d}"] for d in dates]
    context.user_data["available_dates"] = dates

    buttons = [[format_date(d)] for d in dates]
    buttons.append(["❌ Отмена"])

    await update.message.reply_text(
        f"Услуга: <b>{service_name}</b>\n"
        f"Длительность: {duration} мин\n"
        f"Цена: <b>{final_price} ₽</b>"
        + (f"\n🎁 {discount_label}" if discount else "") +
        "\n\nВыбери дату:",
        reply_markup=ReplyKeyboardMarkup(buttons, resize_keyboard=True),
        parse_mode="HTML"
    )
    return BOOK_DATE


async def book_date(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if update.message.text == "❌ Отмена":
        await update.message.reply_text("Отменено.", reply_markup=main_keyboard())
        return ConversationHandler.END

    selected = update.message.text
    dates = context.user_data.get("available_dates", [])
    date = next((d for d in dates if format_date(d) == selected), None)

    if not date:
        await update.message.reply_text("Выбери дату из списка.")
        return BOOK_DATE

    context.user_data["selected_date"] = date
    duration = context.user_data["service_duration"]
    slots = get_available_slots(date, duration)

    if not slots:
        await update.message.reply_text(
            "На эту дату нет доступного времени. Выбери другую дату."
        )
        return BOOK_DATE

    context.user_data["available_slots"] = slots
    time_buttons = [[f"{s[0]} – {s[1]}"] for s in slots]
    time_buttons.append(["❌ Отмена"])

    await update.message.reply_text(
        f"📅 {selected}\n\nВыбери время:",
        reply_markup=ReplyKeyboardMarkup(time_buttons, resize_keyboard=True)
    )
    return BOOK_TIME


async def book_time(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if update.message.text == "❌ Отмена":
        await update.message.reply_text("Отменено.", reply_markup=main_keyboard())
        return ConversationHandler.END

    selected = update.message.text
    slots = context.user_data.get("available_slots", [])
    slot = next((s for s in slots if f"{s[0]} – {s[1]}" == selected), None)

    if not slot:
        await update.message.reply_text("Выбери время из списка.")
        return BOOK_TIME

    context.user_data["selected_start"] = slot[0]
    context.user_data["selected_end"] = slot[1]

    date = context.user_data["selected_date"]
    service = context.user_data["service_name"]
    price = context.user_data["service_price"]

    await update.message.reply_text(
        f"Проверь запись:\n\n"
        f"💈 <b>{service}</b>\n"
        f"📅 {format_date(date)}\n"
        f"🕐 {slot[0]} – {slot[1]}\n"
        f"💵 {price} ₽\n\n"
        "Подтверждаешь?",
        reply_markup=ReplyKeyboardMarkup(
            [["✅ Подтвердить", "❌ Отмена"]], resize_keyboard=True
        ),
        parse_mode="HTML"
    )
    return BOOK_CONFIRM


async def book_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if "Отмена" in update.message.text:
        await update.message.reply_text("Отменено.", reply_markup=main_keyboard())
        return ConversationHandler.END

    client = context.user_data["client"]
    service_name = context.user_data["service_name"]
    date = context.user_data["selected_date"]
    start = context.user_data["selected_start"]
    end = context.user_data["selected_end"]
    price = context.user_data["service_price"]
    duration = context.user_data["service_duration"]
    discount = context.user_data["service_discount"]

    # Финальная проверка слота
    slots = get_available_slots(date, duration)
    if (start, end) not in slots:
        await update.message.reply_text(
            "⚠️ К сожалению этот слот только что заняли. Выбери другое время.",
            reply_markup=main_keyboard()
        )
        return ConversationHandler.END

    create_appointment(
        client_id=client["id"],
        service_name=service_name,
        service_price=price,
        service_duration=duration,
        date=date,
        start_time=start,
        end_time=end,
        discount=discount
    )

    # Отмечаем использование скидки на первую стрижку
    if discount > 0 and service_name == "✂️ Стрижка":
        mark_first_haircut_used(client["id"])

    # Уведомление мастеру
    das_text = "ДАС ✅" if client["is_das"] else "Не ДАС"
    await context.bot.send_message(
        chat_id=ADMIN_ID,
        text=f"🔔 <b>Новая запись!</b>\n\n"
             f"👤 {client['name']} (@{client.get('username') or 'нет'})\n"
             f"📱 {client['phone']} | {das_text}\n"
             f"💈 {service_name}\n"
             f"📅 {format_date(date)}, {start} – {end}\n"
             f"💵 {price} ₽",
        parse_mode="HTML"
    )

    await update.message.reply_text(
        f"✅ <b>Запись создана!</b>\n\n"
        f"💈 {service_name}\n"
        f"📅 {format_date(date)}, {start} – {end}\n"
        f"💵 {price} ₽\n\n"
        "Ждём тебя! Если нужно отменить — зайди в «Мои записи».",
        reply_markup=main_keyboard(),
        parse_mode="HTML"
    )
    return ConversationHandler.END


# ========================
# МОИ ЗАПИСИ
# ========================

async def my_appointments(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    client = get_client(user.id)
    if not client:
        await update.message.reply_text("Сначала зарегистрируйся — напиши /start")
        return

    appts = get_client_active_appointments(client["id"])
    if not appts:
        await update.message.reply_text(
            "У тебя нет активных записей.\n\nЗапишись через «📅 Записаться»",
            reply_markup=main_keyboard()
        )
        return

    for appt in appts:
        # Проверка можно ли отменить (минимум 1 час)
        appt_dt = datetime.strptime(f"{appt['date']} {appt['start_time']}", "%Y-%m-%d %H:%M")
        can_cancel = (appt_dt - datetime.now()).total_seconds() >= 3600

        text = (
            f"💈 <b>{appt['service_name']}</b>\n"
            f"📅 {format_date(appt['date'])}, {appt['start_time']} – {appt['end_time']}\n"
            f"💵 {appt['service_price']} ₽"
        )

        buttons = []
        if can_cancel:
            buttons.append([InlineKeyboardButton(
                "❌ Отменить", callback_data=f"cancel_{appt['id']}"
            )])
        else:
            buttons.append([InlineKeyboardButton(
                "⚠️ Отмена через мастера", url=f"tg://user?id={ADMIN_ID}"
            )])
        buttons.append([InlineKeyboardButton(
            "💬 Связаться с мастером", url=f"tg://user?id={ADMIN_ID}"
        )])

        await update.message.reply_text(
            text,
            reply_markup=InlineKeyboardMarkup(buttons),
            parse_mode="HTML"
        )


async def cancel_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    appt_id = int(query.data.split("_")[1])
    appt = get_appointment(appt_id)

    if not appt:
        await query.edit_message_text("Запись не найдена.")
        return

    appt_dt = datetime.strptime(f"{appt['date']} {appt['start_time']}", "%Y-%m-%d %H:%M")
    if (appt_dt - datetime.now()).total_seconds() < 3600:
        await query.edit_message_text(
            "⚠️ До записи меньше часа. Для отмены свяжись с мастером."
        )
        return

    cancel_appointment(appt_id)

    # Уведомление мастеру
    await context.bot.send_message(
        chat_id=ADMIN_ID,
        text=f"❌ <b>Клиент отменил запись</b>\n\n"
             f"👤 {appt['client_name']}\n"
             f"💈 {appt['service_name']}\n"
             f"📅 {format_date(appt['date'])}, {appt['start_time']}",
        parse_mode="HTML"
    )

    await query.edit_message_text(
        f"✅ Запись отменена.\n\n"
        f"💈 {appt['service_name']}\n"
        f"📅 {format_date(appt['date'])}, {appt['start_time']}"
    )


# ========================
# ПАНЕЛЬ МАСТЕРА
# ========================

async def admin_today(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.effective_user.id != ADMIN_ID:
        return

    appts = get_today_appointments()
    if not appts:
        await update.message.reply_text("Сегодня записей нет.", reply_markup=admin_keyboard())
        return

    await update.message.reply_text(
        f"📅 <b>Сегодня — {len(appts)} запис(ей):</b>",
        parse_mode="HTML",
        reply_markup=admin_keyboard()
    )

    for appt in appts:
        das = "ДАС ✅" if appt["is_das"] else "Не ДАС"
        text = (
            f"🕐 <b>{appt['start_time']} – {appt['end_time']}</b>\n"
            f"💈 {appt['service_name']} — {appt['service_price']} ₽\n"
            f"👤 {appt['client_name']} | {das}\n"
            f"📱 {appt['phone']}"
            + (f" | @{appt['username']}" if appt.get('username') else "")
        )
        buttons = [
            [
                InlineKeyboardButton("✅ Завершено", callback_data=f"adm_done_{appt['id']}"),
                InlineKeyboardButton("❌ Не пришёл", callback_data=f"adm_noshow_{appt['id']}")
            ],
            [
                InlineKeyboardButton("🚫 Отменить", callback_data=f"adm_cancel_{appt['id']}"),
                InlineKeyboardButton("🔄 Перенести", callback_data=f"adm_reschedule_{appt['id']}")
            ]
        ]
        await update.message.reply_text(
            text,
            reply_markup=InlineKeyboardMarkup(buttons),
            parse_mode="HTML"
        )


async def admin_schedule(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.effective_user.id != ADMIN_ID:
        return

    appts = get_future_appointments()
    if not appts:
        await update.message.reply_text("Нет предстоящих записей.", reply_markup=admin_keyboard())
        return

    await update.message.reply_text(
        f"🗓 <b>Предстоящие записи — {len(appts)} шт:</b>",
        parse_mode="HTML",
        reply_markup=admin_keyboard()
    )

    for appt in appts:
        das = "ДАС ✅" if appt["is_das"] else "Не ДАС"
        text = (
            f"📅 <b>{format_date(appt['date'])}, {appt['start_time']} – {appt['end_time']}</b>\n"
            f"💈 {appt['service_name']} — {appt['service_price']} ₽\n"
            f"👤 {appt['client_name']} | {das}\n"
            f"📱 {appt['phone']}"
            + (f" | @{appt['username']}" if appt.get('username') else "")
        )
        buttons = [
            [
                InlineKeyboardButton("✅ Завершено", callback_data=f"adm_done_{appt['id']}"),
                InlineKeyboardButton("❌ Не пришёл", callback_data=f"adm_noshow_{appt['id']}")
            ],
            [
                InlineKeyboardButton("🚫 Отменить", callback_data=f"adm_cancel_{appt['id']}"),
                InlineKeyboardButton("🔄 Перенести", callback_data=f"adm_reschedule_{appt['id']}")
            ]
        ]
        await update.message.reply_text(
            text,
            reply_markup=InlineKeyboardMarkup(buttons),
            parse_mode="HTML"
        )


async def admin_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()

    if update.effective_user.id != ADMIN_ID:
        return

    data = query.data
    parts = data.split("_")
    action = "_".join(parts[:2])
    appt_id = int(parts[-1])
    appt = get_appointment(appt_id)

    if not appt:
        await query.edit_message_text("Запись не найдена.")
        return

    if action == "adm_done":
        complete_appointment(appt_id)
        await query.edit_message_text(f"✅ Завершено: {appt['client_name']}, {appt['service_name']}")
        await context.bot.send_message(
            chat_id=appt["telegram_id"],
            text=f"✅ Спасибо за визит, {appt['client_name']}! Ждём снова 💈"
        )

    elif action == "adm_noshow":
        noshow_appointment(appt_id)
        await query.edit_message_text(f"❌ Неявка: {appt['client_name']}, {appt['service_name']}")

    elif action == "adm_cancel":
        cancel_appointment(appt_id)
        await query.edit_message_text(f"🚫 Отменено: {appt['client_name']}, {appt['service_name']}")
        await context.bot.send_message(
            chat_id=appt["telegram_id"],
            text=f"⚠️ Твоя запись на {format_date(appt['date'])}, {appt['start_time']} была отменена мастером.\n"
                 f"Для уточнений свяжись с мастером."
        )

    elif action == "adm_reschedule":
        context.user_data["reschedule_appt_id"] = appt_id
        context.user_data["reschedule_duration"] = appt["service_duration"]
        await query.edit_message_text(
            f"Перенос записи: {appt['client_name']}, {appt['service_name']}\n\n"
            f"Напиши новую дату в формате <b>ДД.ММ.ГГГГ</b>\nНапример: <b>15.07.2026</b>",
            parse_mode="HTML"
        )


# ========================
# ОТКРЫТИЕ ЗАПИСИ МАСТЕРОМ
# ========================

async def admin_open_interval_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if update.effective_user.id != ADMIN_ID:
        return ConversationHandler.END

    await update.message.reply_text(
        "На какую дату открыть запись?\n"
        "Формат: <b>ДД.ММ.ГГГГ</b>\nНапример: <b>15.07.2026</b>",
        reply_markup=ReplyKeyboardRemove(),
        parse_mode="HTML"
    )
    return ADMIN_INTERVAL_DATE


async def admin_interval_date(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    try:
        date = datetime.strptime(update.message.text.strip(), "%d.%m.%Y").strftime("%Y-%m-%d")
        context.user_data["interval_date"] = date
    except:
        await update.message.reply_text("Неверный формат. Введи дату в формате ДД.ММ.ГГГГ")
        return ADMIN_INTERVAL_DATE

    await update.message.reply_text(
        "Введи рабочий интервал в формате <b>ЧЧ:ММ-ЧЧ:ММ</b>\n"
        "Например: <b>17:00-23:00</b>",
        parse_mode="HTML"
    )
    return ADMIN_INTERVAL_TIME


async def admin_interval_time(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    try:
        parts = update.message.text.strip().split("-")
        start = parts[0].strip()
        end = parts[1].strip()
        datetime.strptime(start, "%H:%M")
        datetime.strptime(end, "%H:%M")
        if start >= end:
            raise ValueError
    except:
        await update.message.reply_text(
            "Неверный формат. Введи интервал как ЧЧ:ММ-ЧЧ:ММ, например 17:00-23:00"
        )
        return ADMIN_INTERVAL_TIME

    date = context.user_data["interval_date"]
    add_work_interval(date, start, end)

    await update.message.reply_text(
        f"✅ Интервал добавлен: {format_date(date)}, {start} – {end}\n\n"
        "Добавить ещё один интервал на эту или другую дату?",
        reply_markup=ReplyKeyboardMarkup(
            [["➕ Добавить ещё", "✅ Готово"]], resize_keyboard=True
        )
    )
    return ADMIN_INTERVAL_DATE


async def admin_interval_done(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.message.reply_text(
        "Запись открыта! Клиенты могут записываться.",
        reply_markup=admin_keyboard()
    )
    return ConversationHandler.END


# ========================
# ГЛАВНАЯ ФУНКЦИЯ
# ========================

def main():
    init_db()
    app = Application.builder().token(BOT_TOKEN).build()

    # Регистрация
    reg_handler = ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={
            REG_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, reg_name)],
            REG_PHONE: [
                MessageHandler(filters.CONTACT, reg_phone),
                MessageHandler(filters.TEXT & ~filters.COMMAND, reg_phone)
            ],
            REG_DAS: [MessageHandler(filters.TEXT & ~filters.COMMAND, reg_das)],
        },
        fallbacks=[CommandHandler("start", start)]
    )

    # Запись клиента
    book_handler = ConversationHandler(
        entry_points=[MessageHandler(filters.Regex("^📅 Записаться$"), book_start)],
        states={
            BOOK_SERVICE: [MessageHandler(filters.TEXT & ~filters.COMMAND, book_service)],
            BOOK_DATE: [MessageHandler(filters.TEXT & ~filters.COMMAND, book_date)],
            BOOK_TIME: [MessageHandler(filters.TEXT & ~filters.COMMAND, book_time)],
            BOOK_CONFIRM: [MessageHandler(filters.TEXT & ~filters.COMMAND, book_confirm)],
        },
        fallbacks=[MessageHandler(filters.Regex("^❌ Отмена$"), lambda u, c: ConversationHandler.END)]
    )

    # Открытие интервала мастером
    interval_handler = ConversationHandler(
        entry_points=[MessageHandler(filters.Regex("^➕ Открыть запись$"), admin_open_interval_start)],
        states={
            ADMIN_INTERVAL_DATE: [
                MessageHandler(filters.Regex("^➕ Добавить ещё$"), admin_open_interval_start),
                MessageHandler(filters.TEXT & ~filters.COMMAND, admin_interval_date)
            ],
            ADMIN_INTERVAL_TIME: [
                MessageHandler(filters.Regex("^✅ Готово$"), admin_interval_done),
                MessageHandler(filters.TEXT & ~filters.COMMAND, admin_interval_time)
            ],
        },
        fallbacks=[]
    )

    app.add_handler(reg_handler)
    app.add_handler(book_handler)
    app.add_handler(interval_handler)

    # Простые команды
    app.add_handler(MessageHandler(filters.Regex("^📋 Мои записи$"), my_appointments))
    app.add_handler(MessageHandler(filters.Regex("^📅 Сегодня$"), admin_today))
    app.add_handler(MessageHandler(filters.Regex("^🗓 Расписание$"), admin_schedule))

    # Callback кнопки
    app.add_handler(CallbackQueryHandler(cancel_callback, pattern="^cancel_"))
    app.add_handler(CallbackQueryHandler(admin_callback, pattern="^adm_"))

    print("✅ DAS Barber Bot запущен!")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
