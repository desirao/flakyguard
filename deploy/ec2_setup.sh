#!/usr/bin/env bash
# FlakyGuard-AI AWS EC2 One-Shot Bootstrap Script
# Supports Amazon Linux 2023 (ec2-user) and Ubuntu 22.04/24.04 (ubuntu)
set -euo pipefail

APP_DIR="/opt/flakyguard"
REPO_URL="${REPO_URL:-https://github.com/desirao/flakyguard.git}"
SERVICE_USER="${SUDO_USER:-$(whoami)}"

echo "==> [1/6] Configuring 2 GB swap (prevents OOM on t3.micro 1 GB RAM instances)..."
if [ ! -f /swapfile ]; then
  sudo dd if=/dev/zero of=/swapfile bs=128M count=16
  sudo chmod 600 /swapfile
  sudo mkswap /swapfile
  sudo swapon /swapfile
  echo '/swapfile swap swap defaults 0 0' | sudo tee -a /etc/fstab >/dev/null
fi

echo "==> [2/6] Installing git, Python 3.11+, and Docker..."
PYTHON_BIN="python3"
if command -v dnf >/dev/null 2>&1; then
  # Amazon Linux 2023 (default python3 is 3.9; langchain/langgraph require >=3.10)
  sudo dnf update -y
  sudo dnf install -y git python3.11 python3.11-pip docker
  PYTHON_BIN="python3.11"
  sudo systemctl enable --now docker
  sudo usermod -aG docker "$SERVICE_USER" || true
elif command -v apt-get >/dev/null 2>&1; then
  # Ubuntu / Debian
  sudo apt-get update -y
  sudo apt-get install -y git python3 python3-pip python3-venv docker.io docker-compose-plugin curl
  sudo systemctl enable --now docker
  sudo usermod -aG docker "$SERVICE_USER" || true
else
  echo "Unsupported OS package manager. Install git, python3 (>=3.10), pip, and docker manually."
  exit 1
fi

echo "==> [3/6] Cloning FlakyGuard-AI into $APP_DIR..."
if [ ! -d "$APP_DIR/.git" ]; then
  sudo mkdir -p "$APP_DIR"
  sudo chown -R "$SERVICE_USER":"$SERVICE_USER" "$APP_DIR"
  git clone "$REPO_URL" "$APP_DIR"
else
  cd "$APP_DIR"
  git pull origin main
fi

cd "$APP_DIR"
if [ ! -f .env ]; then
  cp .env.example .env
fi

echo "==> [4/6] Setting up Python virtual environment ($PYTHON_BIN) and installing dependencies..."
"$PYTHON_BIN" -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

echo "==> [5/6] Running core unit & guardrail tests..."
pytest -v tests/test_security.py tests/test_responsible_ai.py tests/test_workflow.py

echo "==> [6/6] Installing systemd service (flakyguard.service)..."
sudo tee /etc/systemd/system/flakyguard.service >/dev/null <<EOF
[Unit]
Description=FlakyGuard-AI FastAPI Server
After=network.target

[Service]
Type=simple
User=$SERVICE_USER
WorkingDirectory=$APP_DIR
EnvironmentFile=$APP_DIR/.env
ExecStart=$APP_DIR/.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now flakyguard.service

PUBLIC_IP=$(curl -s --max-time 3 http://169.254.169.254/latest/meta-data/public-ipv4 || echo "<EC2_PUBLIC_IP>")
echo ""
echo "=========================================================="
echo "FlakyGuard-AI deployed and running!"
echo "  Web Console : http://$PUBLIC_IP:8000"
echo "  Swagger UI  : http://$PUBLIC_IP:8000/docs"
echo "  Health Check: http://$PUBLIC_IP:8000/health"
echo "  Logs        : sudo journalctl -u flakyguard.service -f"
echo "=========================================================="
