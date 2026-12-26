
import os
import re
import asyncio
import tempfile
from pathlib import Path

import yt_dlp
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters,
)

TOKEN = os.getenv("BOT_TOKEN") or os.getenv("TELEGRAM_BOT_TOKEN")

URL_PATTERN = re.compile(r"^https?://\S+$")

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "👋 أهلاً بك في بوت تحميل الفيديوهات والصوتيات!\n\n"
        "أرسل رابط الفيديو من المنصة التي تريدها."
    )

async def receive_link(update: Update, context: ContextTypes.DEFAULT_TYPE):
    url = update.message.text.strip()

    if not URL_PATTERN.match(url):
        await update.message.reply_text("❌ أرسل رابطاً صحيحاً يبدأ بـ https://")
        return

    context.user_data["url"] = url

    keyboard = [
        [
            InlineKeyboardButton("🎬 فيديو", callback_data="video"),
            InlineKeyboardButton("🎵 MP3 صوت", callback_data="audio"),
        ]
    ]

    await update.message.reply_text(
        "اختر نوع التحميل:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def choose_type(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    if not context.user_data.get("url"):
        await query.message.reply_text("أرسل الرابط من جديد.")
        return

    if query.data == "audio":
        await download_media(update, context, "audio")
        return

    keyboard = [
        [
            InlineKeyboardButton("360p", callback_data="q360"),
            InlineKeyboardButton("480p", callback_data="q480"),
        ],
        [
            InlineKeyboardButton("720p", callback_data="q720"),
            InlineKeyboardButton("1080p", callback_data="q1080"),
        ],
    ]

    await query.message.reply_text(
        "اختر جودة الفيديو:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def choose_quality(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    quality = query.data.replace("q", "")
    await download_media(update, context, quality)

async def download_media(update, context, mode):
    query = update.callback_query
    chat_id = query.message.chat_id
    url = context.user_data.get("url")

    if not url:
        await context.bot.send_message(chat_id, "أرسل الرابط من جديد.")
        return

    status = await context.bot.send_message(
        chat_id, "⏳ جاري تحميل الملف، انتظر قليلاً..."
    )

    try:
        with tempfile.TemporaryDirectory() as folder:
            output = str(Path(folder) / "media.%(ext)s")

            if mode == "audio":
                options = {
                    "format": "bestaudio/best",
                    "outtmpl": output,
                    "noplaylist": True,
                    "quiet": True,
                    "postprocessors": [{
                        "key": "FFmpegExtractAudio",
                        "preferredcodec": "mp3",
                        "preferredquality": "192",
                    }],
                }
            else:
                height = int(mode)
                options = {
                    "format": (
                        f"best[height<={height}][ext=mp4]/"
                        f"best[height<={height}]/best"
                    ),
                    "outtmpl": output,
                    "noplaylist": True,
                    "quiet": True,
                    "merge_output_format": "mp4",
                }

            def download():
                with yt_dlp.YoutubeDL(options) as ydl:
                    ydl.download([url])

            await asyncio.to_thread(download)

            files = list(Path(folder).glob("media.*"))

            if not files:
                raise Exception("لم يتم العثور على الملف.")

            file_path = files[0]

            if file_path.stat().st_size > 49 * 1024 * 1024:
                raise Exception("حجم الملف أكبر من الحد المسموح به في البوت.")

            with open(file_path, "rb") as media:
                if mode == "audio":
                    await context.bot.send_audio(
                        chat_id=chat_id,
                        audio=media,
                        filename="audio.mp3"
                    )
                else:
                    await context.bot.send_video(
                        chat_id=chat_id,
                        video=media,
                        supports_streaming=True
                    )

        await status.delete()

    except Exception as error:
        await status.edit_text(
            "❌ تعذر التحميل.\n"
            "قد يكون الرابط غير متاح أو يحتاج تسجيل دخول، "
            "أو توجد مشكلة في خدمة التحميل.\n\n"
            "أرسل رابطاً آخر وجرب مجدداً."
        )

def main():
    if not TOKEN:
        raise RuntimeError("BOT_TOKEN غير موجود في إعدادات البيئة.")

    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(choose_type, pattern="^(video|audio)$"))
    app.add_handler(CallbackQueryHandler(choose_quality, pattern="^q(360|480|720|1080)$"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, receive_link))

    print("Bot is running...")
    app.run_polling()

if __name__ == "__main__":
    main()
