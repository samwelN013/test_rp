import requests
from pathlib import Path
# loading the env
from dotenv import load_dotenv
import os

env_file = Path(__file__).resolve().parent/'telegram_alert_bot1.env'
load_dotenv(env_file)
# Read environment variables
token: str = os.getenv('TOKEN')
chat_id: str = os.getenv('CHAT_ID')

text = "the bot is working"

url = f"https://api.telegram.org/bot{token}/sendMessage"
params = {"chat_id": chat_id, "text": text}

requests.get(url, params=params)
