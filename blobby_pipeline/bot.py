import os
import sys
import json
import subprocess
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
from dotenv import load_dotenv
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes

SCRIPT_DIR = Path(__file__).resolve().parent
env_path = SCRIPT_DIR / ".env"
if env_path.exists():
    load_dotenv(dotenv_path=env_path)
else:
    load_dotenv()

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")
WORK_DIR = SCRIPT_DIR / "workspace"

async def send_draft_notification(job_id: str):
    job_file = WORK_DIR / f"job_{job_id}.json"
    if not job_file.exists():
        print(f"[!] Job manifest not found: {job_file}")
        return

    with open(job_file, "r", encoding="utf-8") as f:
        meta = json.load(f)

    keyboard = []
    if meta.get("preview_url", "").startswith("http"):
        keyboard.append([InlineKeyboardButton("▶️ Watch Video", url=meta["preview_url"])])
    
    keyboard.append([
        InlineKeyboardButton("🚀 GO - Publish", callback_data=f"publish_{job_id}"),
        InlineKeyboardButton("🗑️ Discard", callback_data=f"discard_{job_id}")
    ])

    from telegram import Bot
    bot = Bot(token=BOT_TOKEN)
    await bot.send_message(
        chat_id=CHAT_ID,
        text=(
            f"🎬 *New Video Draft Ready for Review!*\n\n"
            f"📌 *Title:* {meta['title']}\n\n"
            f"Tap below to watch and trigger publish."
        ),
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def notify_new_draft(app, job_id: str):
    await send_draft_notification(job_id)

async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    if query.data.startswith("publish_"):
        job_id = query.data.split("_")[1]
        await query.edit_message_text(f"🚀 Approval received! Uploading job `{job_id}` to YouTube...")
        script_path = str(SCRIPT_DIR / "upload_youtube.py")
        subprocess.Popen([sys.executable, script_path, job_id])
    elif query.data.startswith("discard_"):
        job_id = query.data.split("_")[1]
        await query.edit_message_text(f"🗑️ Draft `{job_id}` discarded.")

async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "👋 Blobby World Pipeline Bot is online!\n\n"
        "Draft approvals and video notifications will appear here."
    )

def run_bot():
    if not BOT_TOKEN:
        raise ValueError("TELEGRAM_BOT_TOKEN is not set in environment or .env file!")
    
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CallbackQueryHandler(handle_callback))
    print("[*] Telegram Bot listening for approvals...")
    app.run_polling()

if __name__ == "__main__":
    run_bot()
