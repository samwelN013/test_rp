
import re
import subprocess
import requests
from pathlib import Path
from dotenv import load_dotenv
import os


# --------------------------------------------------
# 1. Load Telegram credentials
# --------------------------------------------------

env_file = Path(__file__).resolve().parent / "telegram_alert_bot1.env"
load_dotenv(env_file)

TOKEN = os.getenv("TOKEN")
CHAT_ID = os.getenv("CHAT_ID")

if not TOKEN or not CHAT_ID:
    raise RuntimeError("Telegram TOKEN or CHAT_ID is missing from the env file.")


# --------------------------------------------------
# 2. Telegram notification function
# --------------------------------------------------

def send_telegram(message: str):

    url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"

    response = requests.post(
        url,
        json={
            "chat_id": CHAT_ID,
            "text": message
        },
        timeout=15
    )

    response.raise_for_status()

    result = response.json()

    if not result.get("ok"):
        raise RuntimeError(f"Telegram API error: {result}")

    print("Telegram notification sent successfully.")


# --------------------------------------------------
# 3. Start Cloudflare and capture its URL
# --------------------------------------------------

command = [
    "cloudflared",
    "tunnel",
    "--protocol",
    "http2",
    "--url",
    "http://127.0.0.1:8000"
]

print("Starting WYNAN Cloudflare Tunnel...\n")

process = subprocess.Popen(
    command,
    stdout=subprocess.PIPE,
    stderr=subprocess.STDOUT,
    text=True,
    encoding="utf-8",
    errors="replace",
    bufsize=1
)

url_sent = False

try:

    for line in process.stdout:

        print(line, end="", flush=True)

        # Detect the generated Quick Tunnel URL
        if not url_sent:

            match = re.search(
                r"https://[a-zA-Z0-9-]+\.trycloudflare\.com",
                line
            )

            if match:

                dashboard_url = match.group(0)

                print("\nWYNAN Dashboard URL detected:")
                print(dashboard_url)

                message = (
                    "🚀 WYNAN DASHBOARD IS ONLINE\n\n"
                    f"Dashboard URL:\n{dashboard_url}\n\n"
                    "The dashboard tunnel has started successfully."
                )

                try:
                    send_telegram(message)
                    url_sent = True

                except Exception as error:
                    print(f"Telegram notification failed: {error}")

    exit_code = process.wait()
    print(f"\nCloudflared stopped. Exit code: {exit_code}")

except KeyboardInterrupt:

    print("\nStopping Cloudflare Tunnel...")

    process.terminate()
    process.wait()

    print("Cloudflare Tunnel stopped.")
