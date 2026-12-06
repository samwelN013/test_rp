
# 1. Create the systemd Service File
Open the service file in nano:

Bash
`sudo nano /etc/systemd/system/battery-monitor.service`
Paste this exact configuration inside:

-------------------------------
Ini, TOML
[Unit]
Description=Telegram Battery Level Monitor
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=samwelnyanjah
WorkingDirectory=/home/samwelnyanjah/test_rp/WYNAN
ExecStart=/home/samwelnyanjah/test_rp/WYNAN/.venv_wynan/bin/python -u /home/samwelnyanjah/test_rp/WYNAN/server_battery_monitor.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
-------------------------------

## `Save and exit nano`: press `Ctrl + O`, `hit Enter`, then press `Ctrl + X.`

2. Enable and Start the Service

Run these three commands to register, enable on boot, and launch it immediately:

Bash
`sudo systemctl daemon-reload`
`sudo systemctl enable battery-monitor.service`
`sudo systemctl start battery-monitor.service`

3. Verify It Is Running
Check the status:

Bash
`sudo systemctl status battery-monitor.service`

(Press `q` to leave the log view without stopping the script.)

You should see Active: active (running) in green and receive the "🟢 Battery Monitor Online" message on Telegram.

To watch the live terminal output anytime:

Bash
`journalctl -u battery-monitor.service -f`
(Press `Ctrl + C` to leave the log view without stopping the script.)