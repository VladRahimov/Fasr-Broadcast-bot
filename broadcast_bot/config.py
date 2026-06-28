import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_IDS = [
    int(admin_id.strip())
    for admin_id in os.getenv("ADMIN_IDS", "").replace(";", ",").split(",")
    if admin_id.strip()
]
DB_PATH = os.getenv("DB_PATH", str(BASE_DIR / "bot.db"))
BROADCAST_DELAY = float(os.getenv("BROADCAST_DELAY", "0.2"))

if not BOT_TOKEN:
    raise RuntimeError("Укажи BOT_TOKEN в файле .env")

if not ADMIN_IDS:
    raise RuntimeError("Укажи ADMIN_IDS в файле .env, например: ADMIN_IDS=123456789")
