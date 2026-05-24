# Venta-Fetch Telegram Bot

A Telegram bot that downloads videos from paste links and offers quality options, audio extraction, thumbnail preview, branding, stats, and cooldown protection.

## Features

- Auto-detects best quality and offers buttons for 1080p / 720p / 480p
- Stylish branded captions and buttons
- Thumbnail preview with title, duration, and platform
- Audio extraction to MP3 (normal and HQ/320kbps)
- User download stats and `/stats` admin command
- Anti-spam cooldown support

## Usage

Just paste a video link to the bot and choose a quality or audio option from the buttons.

Supported platforms include YouTube, TikTok, Instagram, Facebook, and any site supported by `yt-dlp`.

## Search

Use the bot search command to lookup YouTube or TikTok content:

- `/search youtube <keywords>`
- `/search tiktok <keywords>`

## Admin

- `/stats` shows total downloads and user counts.

## Setup

1. Install Python 3.11+.
2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Set environment variables:

```bash
export BOT_TOKEN="YOUR_TELEGRAM_BOT_TOKEN"
export ADMIN_IDS="123456789,987654321"
export CHANNEL_URL="https://t.me/your_channel"
```

4. Run the bot:

```bash
python bot.py
```

## Notes

- Keep `yt-dlp` and `ffmpeg` installed and available in your PATH.
- The bot stores stats in `stats.json` and downloads in the `downloads/` folder.
