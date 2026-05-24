# Pterodactyl Deployment Guide

Your Python Telegram bot is crashing because Pterodactyl is configured for **Node.js** but your bot is **Python**. Here's how to fix it:

## Option 1: Configure Pterodactyl Startup (Recommended)

In your **Pterodactyl Panel** → **Servers** → **Startup**:

1. **Change the Docker Image** to a Python image:
   - Click the Docker image dropdown
   - Select: `python:3.11` or `python:3.12`

2. **Set the Startup Command** to:
   ```bash
   pip install -r requirements.txt --quiet && python bot.py
   ```

3. **Set Environment Variables** in the panel:
   ```
   BOT_TOKEN=YOUR_TELEGRAM_BOT_TOKEN_HERE
   ADMIN_IDS=1234567890,0987654321
   CHANNEL_URL=https://t.me/your_channel
   ```

4. Click **Save** and **Start** the server.

---

## Option 2: Use the Provided start.sh

1. Ensure `start.sh` is in your root directory (it's included).
2. Set **Startup Command** in Pterodactyl to:
   ```bash
   bash start.sh
   ```

---

## Option 3: Direct Python Command

If your Pterodactyl supports direct Python execution:

**Startup Command:**
```bash
cd /home/container && pip install -r requirements.txt && python bot.py
```

---

## Troubleshooting

**Still getting Node.js errors?**
- Go to **Admin Panel** → **Nests** → **Egg Configuration**
- Make sure the egg is set to use **Python** image, not Node.js
- Or contact your Pterodactyl host to switch the image

**Missing dependencies?**
- Add `ffmpeg` to your Docker image (some hosts support this)
- Or ensure `yt-dlp` is installed: `pip install -U yt-dlp`

---

## Quick Test (Local)

Before deploying, test locally:
```bash
export BOT_TOKEN="YOUR_TOKEN_HERE"
export ADMIN_IDS="123456789"
python bot.py
```

Your bot should now run without crashing!
