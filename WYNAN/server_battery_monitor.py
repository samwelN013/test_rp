import os
import time
from datetime import datetime
from pathlib import Path

import psutil
import requests
from dotenv import load_dotenv

# Load environment variables from the same directory as this script
env_file = Path(__file__).resolve().parent / "telegram_alert_bot1.env"
load_dotenv(env_file)

TOKEN: str = os.getenv("TOKEN")
CHAT_ID: str = os.getenv("CHAT_ID")

# Target percentages to trigger alerts
THRESHOLDS = {100, 30, 20, 13, 7}
CHECK_INTERVAL = 30  # seconds between checks


def send_telegram_alert(message: str) -> bool:
    """Sends a message to the configured Telegram chat."""
    if not TOKEN or not CHAT_ID:
        print("[ERROR] Missing TOKEN or CHAT_ID in telegram_alert_bot1.env")
        return False

    url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    payload = {"chat_id": CHAT_ID, "text": message, "parse_mode": "Markdown"}

    try:
        response = requests.post(url, data=payload, timeout=10)
        response.raise_for_status()
        return True
    except requests.RequestException as e:
        print(f"[ERROR] Failed to send Telegram message: {e}")
        return False


def format_status(percent: int, plugged: bool) -> str:
    """Formats a clear status message based on battery level and power state."""
    state = "🔌 Charging" if plugged else "🔋 On Battery"

    if percent == 100 and plugged:
        return f"⚡ *Battery Full (100%)*\n{state} — You can unplug the charger now."
    elif percent <= 7 and not plugged:
        return f"🚨 *CRITICAL BATTERY ({percent}%)*\n{state} — Plug in immediately to avoid shutdown!"
    elif percent <= 20 and not plugged:
        return f"⚠️ *Low Battery ({percent}%)*\n{state} — Time to connect your charger."
    else:
        return f"ℹ️ *Battery Update ({percent}%)*\n{state}"


def monitor_battery():
    battery = psutil.sensors_battery()
    if battery is None:
        print("[ERROR] No battery detected on this system. Exiting.")
        return

    # Keeps track of alerts already sent so we only notify once per threshold crossing
    notified_levels = set()

    print("=" * 55)
    print("✅ Battery Monitor Started & Listening...")
    print(f"🎯 Target Levels : {sorted(THRESHOLDS, reverse=True)}%")
    print(f"⏱️  Check Interval: Every {CHECK_INTERVAL} seconds")
    print("=" * 55)

    # Send startup confirmation to Telegram
    initial_pct = round(battery.percent)
    initial_state = "Plugged In" if battery.power_plugged else "Discharging"
    send_telegram_alert(
        f"🟢 *Battery Monitor Online*\nCurrent level: *{initial_pct}%* ({initial_state})"
    )

    while True:
        battery = psutil.sensors_battery()
        current_pct = round(battery.percent)
        is_plugged = battery.power_plugged
        now = datetime.now().strftime("%H:%M:%S")

        # Live terminal assurance
        status_icon = "⚡" if is_plugged else "🔋"
        print(
            f"[{now}] Listening... Current Battery: {current_pct}% | {status_icon} {'Charging' if is_plugged else 'Discharging'}",
            end="\r",
            flush=True,
        )

        # Check if current percentage hits one of our target thresholds
        if current_pct in THRESHOLDS:
            # Avoid alerting at 100% if you just unplugged and it hasn't dropped to 99% yet,
            # or alerting on low thresholds (30, 20, 13, 7) if already plugged in and charging
            should_alert = (current_pct == 100 and is_plugged) or (
                current_pct < 100 and not is_plugged
            )

            if should_alert and current_pct not in notified_levels:
                print(f"\n[{now}] 📨 Threshold {current_pct}% reached! Sending Telegram alert...")
                msg = format_status(current_pct, is_plugged)
                if send_telegram_alert(msg):
                    notified_levels.add(current_pct)
                    print(f"[{now}] ✔️ Alert sent for {current_pct}%.")
        else:
            # Reset notified levels that no longer match current_pct so they can trigger again next cycle
            notified_levels.discard(100 if current_pct < 100 else None)
            for level in {30, 20, 13, 7}:
                if current_pct > level + 2:  # Reset once charged at least 3% above the threshold
                    notified_levels.discard(level)

        time.sleep(CHECK_INTERVAL)


if __name__ == "__main__":
    try:
        monitor_battery()
    except KeyboardInterrupt:
        print("\n🛑 Battery Monitor stopped by user.")

