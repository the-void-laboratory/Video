#!/bin/bash
# Pterodactyl Python Bot Startup Script

# Install Python dependencies
pip install -r requirements.txt --quiet

# Start the bot
python bot.py
