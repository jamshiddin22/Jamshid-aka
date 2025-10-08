# bot.py
# Python 3.9+ tavsiya etiladi (zoneinfo uchun)
import logging
import sqlite3
import os
from datetime import time, datetime
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from telegram import Update
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
    ConversationHandler,
)

# Yengil logger
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)

load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN")
if not BOT_TOKEN:
    raise SystemExit("Siz .env faylga BOT_TOKEN ni qoʻymagansiz.")

DB_PATH = "onepercent_bot.db"
TZ = ZoneInfo("Asia/Tashkent")  # Foydalanuvchi soʻrovi asosida Tashkent

# --- 7 kunlik topshiriqlar (siz xohlasangiz o'zgartirishingiz mumkin) ---
DAILY_TASKS = [
    "1-kun: Fikringizni yozing — bugun sizni eng ko‘p xavotirga solgan 3 fikrni yozing.",
    "2-kun: 10 daqiqa jismoniy mashq qiling (yurish, plank yoki push-up).",
    "3-kun: Oylik daromadingizdan MAYDA bir summa (1%) tejang — hatto kichik bo‘lsa ham.",
    "4-kun: Har bir salbiy fikr paydo bo‘lsa ichingizdan: 'Bu — men emas, bu signal' deb ayting.",
    "5-kun: Kichik vazifa: 1 sahifa o‘qish yoki 1 daqiqa meditatsiya yoki 1 email yuboring.",
    "6-kun: 'Nega men buni qilaman?' deb o‘ylang va 3 sabab yozing (pul emas).",
    "7-kun: Haftani refleksiya qiling: nimalar yaxshilandi, qayerda turg‘unlik? Keyingi hafta reja."
]

# --- SQLite helper funksiyalari ---
def init_db():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            chat_id INTEGER PRIMARY KEY,
            first_name TEXT,
            username TEXT,
            registered_at TEXT
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS reflections (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id INTEGER,
            created_at TEXT,
            q1 TEXT,
            q2 TEXT,
            q3 TEXT
        )
        """
    )
    conn.commit()
    conn.close()


def add_user(chat_id: int, first_name: str, username: str | None):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute(
        "INSERT OR IGNORE INTO users (chat_id, first_name, username, registered_at) VALUES (?, ?, ?, ?)",
        (chat_id, first_name or "", username or "", datetime.utcnow().isoformat()),
    )
    conn.commit()
    conn.close()


def get_all_users():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT chat_id FROM users")
    rows = cur.fetchall()
    conn.close()
    return [r[0] for r in rows]


def save_reflection(chat_id: int, q1: str, q2: str, q3: str):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO reflections (chat_id, created_at, q1, q2, q3) VALUES (?, ?, ?, ?, ?)",
        (chat_id, datetime.utcnow().isoformat(), q1, q2, q3),
    )
    conn.commit()
    conn.close()


# --- Conversation states for /reflect ---
Q1, Q2, Q3 = range(3)


# --- Handlers ---
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    add_user(user.id, user.first_name, user.username)
    text = (
        f"Assalomu alaykum, {user.first_name or 'Do'st'}!\n\n"
        "Men — OnePercentBot. Har kuni sizga 1% yaxshilanish uchun kichik topshiriq yuboraman.\n\n"
        "Komandalar:\n"
        "/today - bugungi topshiriqni ko‘ring\n"
        "/reflect - kechqurun 3 savolga javob bering (refleksiya)\n"
        "/quote - tasodifiy motivatsion iqtibos\n\n"
        "Agar ro‘yxatdan o‘tgan bo‘lsangiz, har kuni soat 08:00 (Tashkent) sizga avtomatik topshiriq keladi."
    )
    await update.message.reply_text(text)


async def today(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # Kun raqamini aniqlaymiz (1-7)
    day_index = (datetime.now(TZ).isoweekday() - 1) % 7  # 0..6
    task = DAILY_TASKS[day_index]
    await update.message.reply_text(f"Bugungi topshiriq:\n\n{task}")


import random

QUOTES = [
    "Kichik qadamlar — katta farq yaratadi.",
    "Bugun qilgan 1% — ertangi siz uchun poydevor.",
    "Doimiylik — talay ishlarning kaliti.",
    "Harakat — g‘alabaning boshlanishi.",
    "Sabr va izchillik — muvaffaqiyatni yetaklaydi.",
]


async def quote(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(random.choice(QUOTES))


# --- /reflect conversation ---
async def reflect_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Refleksiya boshlanadi. Iltimos, qisqacha javob bering.\n\n1) Bugun men nimani yaxshiladim?"
    )
    return Q1


async def reflect_q1(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["r_q1"] = update.message.text.strip()
    await update.message.reply_text("2) Bugun qayerda turg‘unlik bo‘ldi yoki qiyinchilik bo‘ldi?")
    return Q2


async def reflect_q2(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["r_q2"] = update.message.text.strip()
    await update.message.reply_text("3) Ertaga nimani 1% yaxshilashni reja qilasiz?")
    return Q3


async def reflect_q3(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q1 = context.user_data.get("r_q1", "")
    q2 = context.user_data.get("r_q2", "")
    q3 = update.message.text.strip()
    save_reflection(update.effective_user.id, q1, q2, q3)
    await update.message.reply_text("Rahmat! Refleksiyangiz saqlandi. Yaxshi dam oling.")
    context.user_data.pop("r_q1", None)
    context.user_data.pop("r_q2", None)
    return ConversationHandler.END


async def reflect_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Refleksiya bekor qilindi.")
    return ConversationHandler.END


# --- Daily sender (har kuni soat 08:00 Tashkent) ---
async def send_daily_task(context: ContextTypes.DEFAULT_TYPE):
    day_index = (datetime.now(TZ).isoweekday() - 1) % 7
    task = DAILY_TASKS[day_index]
    users = get_all_users()
    logger.info(f"Kunlik topshiriq yuborilmoqda {len(users)} foydalanuvchiga.")
    for chat_id in users:
        try:
            await context.bot.send_message(
                chat_id=chat_id,
                text=f"Xayrli tong! Bugungi 1% topshiriq:\n\n{task}\n\nKechqurun /reflect bilan reflexão qoldiring.",
            )
        except Exception as e:
            logger.warning(f"Xabar yuborilmadi {chat_id}: {e}")


# --- main ---
def main():
    init_db()
    app = ApplicationBuilder().token(BOT_TOKEN).build()

    # Handlers
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("today", today))
    app.add_handler(CommandHandler("quote", quote))

    # Reflect conversation
    conv_handler = ConversationHandler(
        entry_points=[CommandHandler("reflect", reflect_start)],
        states={
            Q1: [MessageHandler(filters.TEXT & ~filters.COMMAND, reflect_q1)],
            Q2: [MessageHandler(filters.TEXT & ~filters.COMMAND, reflect_q2)],
            Q3: [MessageHandler(filters.TEXT & ~filters.COMMAND, reflect_q3)],
        },
        fallbacks=[CommandHandler("cancel", reflect_cancel)],
    )
    app.add_handler(conv_handler)

    # JobQueue: har kuni soat 08:00 (Tashkent)
    job_time = time(hour=8, minute=0, tzinfo=TZ)
    app.job_queue.run_daily(send_daily_task, time=job_time)

    logger.info("Bot ishga tushmoqda...")
    app.run_polling(allowed_updates=["message", "edited_message", "callback_query"])


if __name__ == "__main__":
    main()
