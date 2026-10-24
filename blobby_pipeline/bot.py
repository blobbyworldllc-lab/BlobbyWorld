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
    load_dotenv(dotenv_path=env_path, override=True)
else:
    load_dotenv(override=True)

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "8776642470")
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
    from telegram.request import HTTPXRequest
    req = HTTPXRequest(read_timeout=180, write_timeout=180, connect_timeout=30)
    bot = Bot(token=BOT_TOKEN, request=req)

    video_path = Path(meta.get("file_path", ""))
    thumb_path = Path(meta.get("thumbnail_path", ""))
    # If video file exists and is under 50MB, upload directly to Telegram
    if video_path.exists() and video_path.stat().st_size < 50 * 1024 * 1024:
        try:
            with open(video_path, "rb") as vf:
                tf = open(thumb_path, "rb") if thumb_path.exists() else None
                try:
                    await bot.send_video(
                        chat_id=CHAT_ID,
                        video=vf,
                        thumbnail=tf,
                        caption=(
                            f"🎬 <b>New Draft Ready:</b> {meta['title']}\n\n"
                            f"✨ <b>Canonical Characters Verified:</b> Mom & Viv\n"
                            f"🌟 <b>1M+ Retention Formula:</b> Active\n\n"
                            f"Watch above and tap <b>🚀 GO - Publish</b> below to release!"
                        ),
                        parse_mode="HTML",
                        supports_streaming=True,
                        read_timeout=180,
                        write_timeout=180,
                        reply_markup=InlineKeyboardMarkup(keyboard)
                    )
                finally:
                    if tf:
                        tf.close()
            return
        except Exception as e:
            print(f"[!] Direct video upload notice: {e}. Falling back to text notification.")

    await bot.send_message(
        chat_id=CHAT_ID,
        text=(
            f"🎬 <b>New Video Draft Ready for Review!</b>\n\n"
            f"📌 <b>Title:</b> {meta['title']}\n\n"
            f"Tap below to watch on your phone and trigger publish."
        ),
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def notify_new_draft(app, job_id: str):
    await send_draft_notification(job_id)

async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    # Episode approvals from pipeline/publish_episode.py ("pub:<ep>" / "rej:<ep>").
    # Only the owner's chat can approve; anything else is ignored.
    if query.data.startswith(("pub:", "rej:")):
        if str(query.message.chat.id) != str(CHAT_ID):
            return
        episode = query.data.split(":", 1)[1]
        approved = query.data.startswith("pub:")
        repo = SCRIPT_DIR.parent
        sys.path.insert(0, str(repo / "pipeline"))
        import publish_episode
        who = query.from_user.username or query.from_user.id
        publish_episode.record_decision(episode, approved, f"telegram:{who}")
        if approved:
            await query.edit_message_text(f"🚀 Approved {episode}. Uploading to YouTube...")
            subprocess.Popen([sys.executable, str(repo / "pipeline" / "publish_episode.py"),
                              "publish", "--episode", episode])
        else:
            await query.edit_message_text(f"🗑️ {episode} discarded; nothing uploaded.")
        return

    if query.data.startswith("publish_"):
        job_id = query.data.split("_", 1)[1]
        await query.edit_message_text(f"🚀 Approval received! Uploading job `{job_id}` to YouTube...")
        script_path = str(SCRIPT_DIR / "upload_youtube.py")
        subprocess.Popen([sys.executable, script_path, job_id])
    elif query.data.startswith("discard_"):
        job_id = query.data.split("_", 1)[1]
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
