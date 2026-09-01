#!/bin/sh
set -eu

if [ "$(id -u)" -ne 0 ]; then
  echo "Run with sudo: sudo sh ./install.sh" >&2
  exit 1
fi

SOURCE_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
APP_DIR=/home/cat/flow-ring-app
AUTOSTART_DIR=/home/cat/.config/autostart

install -d -o cat -g cat "$APP_DIR/static" "$AUTOSTART_DIR"
install -m 0755 -o cat -g cat "$SOURCE_DIR/app.py" "$APP_DIR/app.py"
install -m 0644 -o cat -g cat "$SOURCE_DIR/static/index.html" "$APP_DIR/static/index.html"
install -m 0644 -o cat -g cat "$SOURCE_DIR/static/app.css" "$APP_DIR/static/app.css"
install -m 0644 -o cat -g cat "$SOURCE_DIR/static/app.js" "$APP_DIR/static/app.js"
install -m 0644 -o cat -g cat "$SOURCE_DIR/static/favicon.svg" "$APP_DIR/static/favicon.svg"
install -m 0644 "$SOURCE_DIR/flow-ring-app.service" /etc/systemd/system/flow-ring-app.service
install -m 0644 -o cat -g cat "$SOURCE_DIR/flow-ring-kiosk.desktop" "$AUTOSTART_DIR/flow-ring-kiosk.desktop"

systemctl daemon-reload
systemctl enable --now flow-ring-app.service

echo "Flow Ring App installed at http://127.0.0.1:8765"
echo "The kiosk opens automatically at the next GNOME login."
