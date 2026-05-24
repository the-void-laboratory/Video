import json
import logging
import os
import re
import shlex
import shutil
import subprocess
import time
import uuid
from pathlib import Path
from urllib.parse import quote_plus

import requests
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, InputFile, Update
from telegram.ext import (
    ApplicationBuilder,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)
from youtubesearchpython import VideosSearch

from config import ADMIN_IDS, BOT_TOKEN, CHANNEL_URL, COOLDOWN_SEC, DOWNLOAD_DIR, STATS_FILE

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

URL_RE = re.compile(r"https?://\S+")
DOWNLOAD_PATH = Path(DOWNLOAD_DIR)
PENDING_REQUESTS = {}
PENDING_SEARCHES = {}
USER_LAST_REQUEST = {}
USER_LANG = {}
STATS = {
    "total_downloads": 0,
    "users": {},
}

QUALITY_LABELS = {
    1080: "1080p HD",
    720: "720p",
    480: "480p",
}

LANGUAGES = {
    "en": "English",
    "es": "Español",
    "fr": "Français",
}

PLATFORM_OPTIONS = [
    "Instagram",
    "Pinterest",
    "Tiktok",
    "Twitter",
    "Vk",
    "Reddit",
    "Twitch",
    "Vimeo",
    "Ok",
    "Tumblr",
    "Dailymotion",
    "Likee",
    "Soundcloud",
    "Apple Music",
    "Spotify",
]


def ensure_environment() -> None:
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN is not set. Use environment variable or config.py.")

    if not shutil.which("yt-dlp"):
        raise RuntimeError("yt-dlp is required but was not found in PATH.")

    DOWNLOAD_PATH.mkdir(exist_ok=True)
    if not Path(STATS_FILE).exists():
        save_stats()


def load_stats() -> None:
    global STATS
    if Path(STATS_FILE).exists():
        with open(STATS_FILE, "r", encoding="utf-8") as f:
            STATS = json.load(f)


def save_stats() -> None:
    with open(STATS_FILE, "w", encoding="utf-8") as f:
        json.dump(STATS, f, indent=2)


def update_stats(user_id: int, username: str | None) -> None:
    user_key = str(user_id)
    if user_key not in STATS["users"]:
        STATS["users"][user_key] = {
            "name": username or "Unknown",
            "downloads": 0,
        }
    STATS["users"][user_key]["downloads"] += 1
    STATS["total_downloads"] += 1
    save_stats()


def parse_url(text: str) -> str | None:
    match = URL_RE.search(text)
    return match.group(0) if match else None


def safe_filename(value: str) -> str:
    cleaned = re.sub(r"[<>:/\\|?*\"']", "", value)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:120] if len(cleaned) > 120 else cleaned


def format_duration(seconds: int) -> str:
    if seconds is None:
        return "Unknown"
    minutes, sec = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:d}:{minutes:02d}:{sec:02d}" if hours else f"{minutes:d}:{sec:02d}"


def build_caption(title: str, quality_label: str, speed_label: str = "Ultra Fast") -> str:
    return (
        "╭━━━〔 VENTA-FETCH 〕━━━⬣\n"
        f"┃ 📥 Video Ready\n"
        f"┃ 🎞 Quality: {quality_label}\n"
        f"┃ ⚡ Speed: {speed_label}\n"
        f"┃ 👑 By Ken Tech\n"
        "┃ ⚡ Powered by Venta-Fetch\n"
        "╰━━━━━━━━━━━━━━━━━━⬣"
    )


def build_preview_text(info: dict) -> str:
    title = info.get("title", "Unknown title")
    duration = format_duration(info.get("duration"))
    extractor = info.get("extractor_key", "video")
    platform = extractor.replace("_", " ").title()
    return (
        f"╭━━━〔 VENTA-FETCH 〕━━━⬣\n"
        f"┃ 📌 Title: {title}\n"
        f"┃ ⏱ Duration: {duration}\n"
        f"┃ 🌐 Platform: {platform}\n"
        f"┃ ⚡ Powered by Venta-Fetch\n"
        f"╰━━━━━━━━━━━━━━━━━━⬣"
    )


def get_quality_options(info: dict) -> list[int]:
    formats = info.get("formats", [])
    available_heights = {fmt.get("height") for fmt in formats if fmt.get("height")}
    options = [q for q in (1080, 720, 480) if any(h and h >= q for h in available_heights)]
    if not options:
        return [480]
    return options


def get_video_info(url: str) -> dict:
    command = [
        "yt-dlp",
        "-j",
        "--no-warnings",
        "--no-playlist",
        url,
    ]
    process = subprocess.run(command, capture_output=True, text=True)
    if process.returncode != 0:
        raise RuntimeError(process.stderr.strip() or "Failed to fetch video info.")
    return json.loads(process.stdout)


def download_video(url: str, title: str, quality: int) -> Path:
    safe_title = safe_filename(title)
    output_path = DOWNLOAD_PATH / f"{safe_title}_{quality}p.mp4"
    temp_path = DOWNLOAD_PATH / f"{uuid.uuid4().hex}.mp4"
    if output_path.exists():
        output_path.unlink()

    command = [
        "yt-dlp",
        "--no-warnings",
        "--no-playlist",
        "-f",
        f"bestvideo[height<={quality}]+bestaudio/best[height<={quality}]",
        "--merge-output-format",
        "mp4",
        "-o",
        str(temp_path),
        url,
    ]
    process = subprocess.run(command, capture_output=True, text=True)
    if process.returncode != 0:
        raise RuntimeError(process.stderr.strip() or "Video download failed.")

    if not temp_path.exists():
        raise RuntimeError("Download completed but file was not created.")

    temp_path.replace(output_path)
    return output_path


def download_audio(url: str, title: str, quality: str) -> Path:
    safe_title = safe_filename(title)
    output_path = DOWNLOAD_PATH / f"{safe_title} - Venta Fetch.mp3"
    temp_path = DOWNLOAD_PATH / f"{uuid.uuid4().hex}.mp3"
    if output_path.exists():
        output_path.unlink()

    ydl_quality = "0" if quality == "hq" else "5"
    command = [
        "yt-dlp",
        "--no-warnings",
        "--no-playlist",
        "-x",
        "--audio-format",
        "mp3",
        "--audio-quality",
        ydl_quality,
        "-o",
        str(temp_path),
        url,
    ]
    process = subprocess.run(command, capture_output=True, text=True)
    if process.returncode != 0:
        raise RuntimeError(process.stderr.strip() or "Audio extraction failed.")

    if not temp_path.exists():
        raise RuntimeError("Audio extraction succeeded but file was not created.")

    temp_path.replace(output_path)
    return output_path


def build_keyboard(request_id: str, qualities: list[int]) -> InlineKeyboardMarkup:
    keyboard = []
    row = []
    for quality in qualities:
        label = QUALITY_LABELS.get(quality, f"{quality}p")
        row.append(
            InlineKeyboardButton(label, callback_data=f"download:{request_id}:{quality}")
        )
    keyboard.append(row)
    keyboard.append(
        [
            InlineKeyboardButton("🔊 Extract Audio", callback_data=f"audio:{request_id}:mp3"),
            InlineKeyboardButton("🎧 HQ Audio", callback_data=f"audio:{request_id}:hq"),
        ]
    )
    keyboard.append(
        [
            InlineKeyboardButton("📥 Download Again", callback_data=f"again:{request_id}"),
        ]
    )
    keyboard.append(
        [
            InlineKeyboardButton("👉 Join Developer Channel", url=CHANNEL_URL),
            InlineKeyboardButton("🎁 Donate Stars", url=DONATE_URL),
        ]
    )
    return InlineKeyboardMarkup(keyboard)


def build_start_keyboard() -> InlineKeyboardMarkup:
    keyboard = []
    keyboard.append([
        InlineKeyboardButton(f"🇺🇸 {LANGUAGES['en']}", callback_data="language:en"),
        InlineKeyboardButton(f"🇪🇸 {LANGUAGES['es']}", callback_data="language:es"),
        InlineKeyboardButton(f"🇫🇷 {LANGUAGES['fr']}", callback_data="language:fr"),
    ])
    for i in range(0, len(PLATFORM_OPTIONS), 3):
        row = [
            InlineKeyboardButton(opt, callback_data=f"platform:{opt.lower()}")
            for opt in PLATFORM_OPTIONS[i : i + 3]
        ]
        keyboard.append(row)
    keyboard.append([
        InlineKeyboardButton("🔎 Search Video", callback_data="help_search"),
    ])
    keyboard.append([
        InlineKeyboardButton("🎁 Donate Stars", url=DONATE_URL),
    ])
    return InlineKeyboardMarkup(keyboard)


def format_start_message(user_name: str | None) -> str:
    name = user_name or "Friend"
    return (
        f"🌟 Hello {name}! Welcome to Venta-Fetch.\n\n"
        "Choose your language and platform from the menu below.\n"
        "You can also paste any video link directly to download it.\n"
        "Use /search for YouTube or TikTok search results."
    )


def search_youtube(query: str) -> list[dict]:
    search = VideosSearch(query, limit=3)
    results = []
    for item in search.result().get("result", []):
        results.append(
            {
                "title": item.get("title", "Unknown title"),
                "url": item.get("link"),
                "duration": item.get("duration", "Unknown"),
                "thumbnail": item.get("thumbnails", [{}])[-1].get("url", ""),
            }
        )
    return results


def search_tiktok(query: str) -> list[dict]:
    search_url = f"https://www.tiktok.com/search?q={quote_plus(query)}"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0 Safari/537.36",
    }
    response = requests.get(search_url, headers=headers, timeout=15)
    if response.status_code != 200:
        raise RuntimeError("TikTok search failed")

    matches = re.findall(r"https?://www\.tiktok\.com/@[\w\-.]+/video/\d+", response.text)
    unique = []
    for link in matches:
        if link not in unique:
            unique.append(link)
        if len(unique) >= 3:
            break
    return [
        {
            "title": f"TikTok result {idx + 1}",
            "url": link,
            "duration": "Unknown",
            "thumbnail": "",
        }
        for idx, link in enumerate(unique)
    ]


def build_search_results_text(service: str, query: str, results: list[dict]) -> str:
    lines = [
        f"🔎 Search results for {query} ({service.title()})",
        "\n",
    ]
    for idx, item in enumerate(results, start=1):
        lines.append(f"{idx}. {item['title']} ({item['duration']})")
    return "\n".join(lines)


def build_search_keyboard(request_id: str, results: list[dict]) -> InlineKeyboardMarkup:
    keyboard = []
    for idx, item in enumerate(results):
        keyboard.append(
            [
                InlineKeyboardButton(
                    f"{idx + 1}. {item['title'][:24]}",
                    callback_data=f"search_select:{request_id}:{idx}",
                )
            ]
        )
    keyboard.append([
        InlineKeyboardButton("🔁 New Search", callback_data="help_search"),
    ])
    keyboard.append([
        InlineKeyboardButton("🎁 Donate Stars", url=DONATE_URL),
    ])
    return InlineKeyboardMarkup(keyboard)


def build_platform_response(platform: str) -> str:
    return (
        f"📌 You selected *{platform.title()}*.\n"
        "Send a link from this platform or use /search to find a video.\n"
        "Example: paste a TikTok or YouTube link and choose quality."
    )


async def prepare_link_message(message, url: str, user_id: int) -> None:
    preview_message = await message.reply_text("Preparing link preview... ⚡")
    try:
        info = get_video_info(url)
    except Exception as exc:
        logger.exception("Failed to get video info")
        await preview_message.edit_text(f"❌ Could not fetch link details: {exc}")
        return

    request_id = uuid.uuid4().hex
    PENDING_REQUESTS[request_id] = {
        "url": url,
        "info": info,
        "user_id": user_id,
    }
    qualities = get_quality_options(info)
    keyboard = build_keyboard(request_id, qualities)
    caption = build_preview_text(info)
    thumbnail_url = info.get("thumbnail")

    if thumbnail_url:
        try:
            await preview_message.delete()
            await message.reply_photo(
                photo=thumbnail_url,
                caption=caption,
                reply_markup=keyboard,
            )
            return
        except Exception:
            pass

    await preview_message.edit_text(caption, reply_markup=keyboard)


async def search_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.message
    if not message:
        return

    if not context.args:
        await message.reply_text(
            "🔎 Use /search youtube <keywords> or /search tiktok <keywords>.\n"
            "Example: /search youtube lo-fi beats"
        )
        return

    args = context.args
    service = "youtube"
    if args[0].lower() in ("yt", "youtube"):
        service = "youtube"
        query = " ".join(args[1:])
    elif args[0].lower() in ("tt", "tiktok"):
        service = "tiktok"
        query = " ".join(args[1:])
    else:
        query = " ".join(args)

    if not query.strip():
        await message.reply_text("Please provide search terms after the command.")
        return

    loading = await message.reply_text(f"🔎 Searching {service.title()} for '{query}'...")
    try:
        results = search_youtube(query) if service == "youtube" else search_tiktok(query)
    except Exception as exc:
        logger.exception("Search failed")
        await loading.edit_text(f"❌ Search failed: {exc}")
        return

    if not results:
        await loading.edit_text("No search results found.")
        return

    request_id = uuid.uuid4().hex
    PENDING_SEARCHES[request_id] = {
        "service": service,
        "query": query,
        "results": results,
        "user_id": update.effective_user.id,
    }
    text = build_search_results_text(service, query, results)
    keyboard = build_search_keyboard(request_id, results)
    await loading.edit_text(text, reply_markup=keyboard)


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        format_start_message(update.effective_user.first_name),
        reply_markup=build_start_keyboard(),
        parse_mode=None,
    )


async def stats_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id
    if ADMIN_IDS and user_id not in ADMIN_IDS:
        await update.message.reply_text("🚫 You are not authorized to use this command.")
        return

    load_stats()
    unique_users = len(STATS["users"])
    total_downloads = STATS["total_downloads"]
    lines = [
        "📊 Venta-Fetch Stats",
        f"Total downloads: {total_downloads}",
        f"Unique users: {unique_users}",
        "Top users:",
    ]
    sorted_users = sorted(
        STATS["users"].items(),
        key=lambda item: item[1]["downloads"],
        reverse=True,
    )[:5]
    for user_key, record in sorted_users:
        lines.append(f"- {record['name']}: {record['downloads']}")

    await update.message.reply_text("\n".join(lines))


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.message
    if not message or not message.text:
        return

    url = parse_url(message.text)
    if not url:
        await message.reply_text(
            "Please paste a valid video link from YouTube, TikTok, Instagram, Facebook, or another supported site."
        )
        return

    user_id = update.effective_user.id
    now = time.time()
    last = USER_LAST_REQUEST.get(user_id, 0)
    if now - last < COOLDOWN_SEC:
        wait = int(COOLDOWN_SEC - (now - last))
        await message.reply_text(
            f"⏳ Chill… wait {wait} second(s) before next download."
        )
        return

    USER_LAST_REQUEST[user_id] = now
    await prepare_link_message(message, url, user_id)


async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query or not query.data:
        return
    await query.answer()

    parts = query.data.split(":")
    action = parts[0]

    if action == "language":
        if len(parts) < 2:
            await query.edit_message_text("Invalid language selection.")
            return
        choice = parts[1]
        USER_LANG[query.from_user.id] = choice
        await query.edit_message_text(
            f"✅ Language set to {LANGUAGES.get(choice, 'Unknown')}.\n"
            "Now choose a platform or paste a link to continue."
        )
        return

    if action == "platform":
        if len(parts) < 2:
            await query.edit_message_text("Invalid platform selection.")
            return
        platform = parts[1]
        await query.edit_message_text(
            build_platform_response(platform),
            parse_mode="Markdown",
        )
        return

    if action == "help_search":
        await query.edit_message_text(
            "🔎 Use /search youtube <keywords> or /search tiktok <keywords>.\n"
            "Example: /search youtube lo-fi beats"
        )
        return

    if action == "search_select":
        if len(parts) < 3:
            await query.edit_message_text("Invalid search selection.")
            return
        request_id = parts[1]
        index = int(parts[2])
        search_data = PENDING_SEARCHES.get(request_id)
        if not search_data:
            await query.edit_message_text("This search has expired. Please try again.")
            return
        results = search_data["results"]
        if index < 0 or index >= len(results):
            await query.edit_message_text("Invalid search result index.")
            return
        result = results[index]
        await query.edit_message_text(f"Opening result #{index + 1}... ⚡")
        await prepare_link_message(query.message, result["url"], query.from_user.id)
        return

    if len(parts) < 3:
        await query.edit_message_text("Invalid callback payload.")
        return

    request_id = parts[1]
    value = parts[2]
    request = PENDING_REQUESTS.get(request_id)
    if not request:
        await query.edit_message_text("This request has expired or is no longer available. Send the link again.")
        return

    url = request["url"]
    info = request["info"]
    title = info.get("title", "video")
    user_id = request["user_id"]

    if action == "download":
        quality = int(value)
        await query.edit_message_text(f"Downloading {quality}p... Please wait ⚡")
        try:
            file_path = download_video(url, title, quality)
            text = build_caption(title, QUALITY_LABELS.get(quality, f"{quality}p"))
            update_stats(user_id, update.effective_user.username)
            await send_media(update, file_path, text, is_audio=False)
        except Exception as exc:
            logger.exception("Video download failed")
            await query.edit_message_text(f"❌ Download failed: {exc}")
        finally:
            PENDING_REQUESTS.pop(request_id, None)

    elif action == "audio":
        await query.edit_message_text(f"Extracting audio... Please wait ⚡")
        try:
            file_path = download_audio(url, title, value)
            quality_title = "HQ Audio (320kbps)" if value == "hq" else "MP3 (normal)"
            text = build_caption(title, quality_title)
            update_stats(user_id, update.effective_user.username)
            await send_media(update, file_path, text, is_audio=True)
        except Exception as exc:
            logger.exception("Audio extraction failed")
            await query.edit_message_text(f"❌ Audio extraction failed: {exc}")
        finally:
            PENDING_REQUESTS.pop(request_id, None)

    elif action == "again":
        await query.edit_message_text("Send the link again and choose another quality or audio option.")

    else:
        await query.edit_message_text("Unknown action.")


async def send_media(update: Update, file_path: Path, caption: str, is_audio: bool) -> None:
    chat_id = update.effective_chat.id
    file_size = file_path.stat().st_size
    try:
        if is_audio:
            with open(file_path, "rb") as audio_file:
                await update.effective_chat.send_audio(
                    audio=audio_file,
                    caption=caption,
                    title=file_path.name,
                )
        else:
            if file_size < 50 * 1024 * 1024:
                with open(file_path, "rb") as video_file:
                    await update.effective_chat.send_video(
                        video=video_file,
                        caption=caption,
                        supports_streaming=True,
                    )
            else:
                with open(file_path, "rb") as doc_file:
                    await update.effective_chat.send_document(
                        document=doc_file,
                        caption=caption,
                    )
    finally:
        try:
            file_path.unlink()
        except Exception:
            pass


def main() -> None:
    ensure_environment()
    load_stats()
    app = ApplicationBuilder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("search", search_command))
    app.add_handler(CommandHandler("stats", stats_command))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    app.add_handler(CallbackQueryHandler(handle_callback))
    app.run_polling()


if __name__ == "__main__":
    main()
