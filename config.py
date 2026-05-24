import os

BOT_TOKEN = os.getenv('8737546447:AAGpnxgzqcwSnjMKI0fsr4y1CzHOsnXoSOk', '8737546447:AAGpnxgzqcwSnjMKI0fsr4y1CzHOsnXoSOk')
ADMIN_IDS = [int(x.strip()) for x in os.getenv('8219930646', '').split(',') if x.strip()]
CHANNEL_URL = os.getenv('CHANNEL_URL', 'https://t.me/kanekitech2')
DONATE_URL = os.getenv('DONATE_URL', CHANNEL_URL)
DOWNLOAD_DIR = 'downloads'
STATS_FILE = 'stats.json'
COOLDOWN_SEC = 5
