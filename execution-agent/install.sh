#!/bin/sh
set -eu
DOMAIN="${1:-execution.taichi-os.org}"
BASE="https://raw.githubusercontent.com/kutaiyi656-sudo/taichi-continuity-system/main/execution-agent"

apt-get update
apt-get install -y curl gnupg debian-keyring debian-archive-keyring apt-transport-https python3 openssl
if ! command -v caddy >/dev/null 2>&1; then
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' > /etc/apt/sources.list.d/caddy-stable.list
  apt-get update
  apt-get install -y caddy
fi

id execution >/dev/null 2>&1 || useradd -m -s /bin/bash execution
mkdir -p /opt/execution-agent /etc/execution-agent /home/execution/workspace
curl -fsSL "$BASE/server.py" -o /opt/execution-agent/server.py
if [ ! -s /etc/execution-agent/token ]; then
  openssl rand -hex 32 > /etc/execution-agent/token
fi
chown -R execution:execution /home/execution/workspace /etc/execution-agent
chmod 600 /etc/execution-agent/token
chmod 755 /opt/execution-agent/server.py

cat > /etc/systemd/system/execution-agent.service <<'UNIT'
[Unit]
Description=execution-01 MCP agent
After=network.target

[Service]
User=execution
Group=execution
WorkingDirectory=/home/execution/workspace
ExecStart=/usr/bin/python3 /opt/execution-agent/server.py
Restart=always
RestartSec=3
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=full
ReadWritePaths=/home/execution

[Install]
WantedBy=multi-user.target
UNIT

cat > /etc/caddy/Caddyfile <<CADDY
$DOMAIN {
    reverse_proxy 127.0.0.1:8765
}
CADDY

rm -f /etc/systemd/system/ssh.socket.d/override.conf /etc/ssh/sshd_config.d/99-miggy.conf
systemctl daemon-reload
systemctl restart ssh.socket || true
systemctl enable --now execution-agent
systemctl restart caddy
sleep 2
curl -fsS http://127.0.0.1:8765/health || true
echo
echo "MCP URL: https://$DOMAIN/mcp"
echo "TOKEN: $(cat /etc/execution-agent/token)"
