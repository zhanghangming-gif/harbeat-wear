#!/usr/bin/env bash
set -euo pipefail

source_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
install_root="/opt/flow-wear/gateway"

getent group flow-wear >/dev/null || groupadd --system flow-wear
id flow-wear-gateway >/dev/null 2>&1 || useradd \
  --system --gid flow-wear --home-dir /var/lib/flow-wear --shell /usr/sbin/nologin \
  flow-wear-gateway
if id cat >/dev/null 2>&1; then
  usermod -a -G flow-wear cat
fi

install -d -o root -g root -m 0755 "$install_root"
python3 -m venv "$install_root/venv"
"$install_root/venv/bin/pip" install --upgrade pip
"$install_root/venv/bin/pip" install "$source_dir"
ln -sfn "$install_root/venv/bin/flow-wearctl" /usr/local/bin/flow-wearctl

install -D -o root -g root -m 0644 \
  "$source_dir/packaging/flow-wear-gateway.service" \
  /etc/systemd/system/flow-wear-gateway.service
install -D -o root -g root -m 0644 \
  "$source_dir/packaging/flow-wear-fake-engine.service" \
  /etc/systemd/system/flow-wear-fake-engine.service
install -D -o root -g root -m 0644 \
  "$source_dir/packaging/flow-wear-cypher-adapter.service" \
  /etc/systemd/system/flow-wear-cypher-adapter.service
install -D -o root -g root -m 0644 \
  "$source_dir/packaging/flow-wear-tmpfiles.conf" \
  /etc/tmpfiles.d/flow-wear.conf
install -D -o root -g root -m 0644 \
  "$source_dir/packaging/flow-wear-logrotate" \
  /etc/logrotate.d/flow-wear

if [[ ! -e /etc/flow-wear/gateway.env ]]; then
  install -D -o root -g flow-wear -m 0640 \
    "$source_dir/packaging/gateway.env.example" /etc/flow-wear/gateway.env
fi
install -D -o root -g flow-wear -m 0640 \
  "$source_dir/config/music-catalog.example.json" \
  /etc/flow-wear/music-catalog.example.json

systemd-tmpfiles --create /etc/tmpfiles.d/flow-wear.conf
systemctl daemon-reload

echo "Installed. Services were not enabled or started automatically."
