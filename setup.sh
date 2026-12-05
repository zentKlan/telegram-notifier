#!/usr/bin/env sh
cd "$(dirname "$0")" || exit 1

command -v cloudflared >/dev/null 2>&1 || { echo "cloudflared is not installed"; exit 1; }

# 1. зависимости
if [ ! -d .venv ]; then
    python3 -m venv .venv || exit 1
    .venv/bin/pip install -r requirements.txt || { rm -rf .venv; exit 1; }
fi

# 2. токен, chat id, секрет (только если .env ещё нет)
if [ ! -f .env ]; then
    .venv/bin/python setup.py || exit 1
fi

# 3. сервер и туннель в фоне
trap 'kill $SERVER_PID $TUNNEL_PID 2>/dev/null' EXIT
trap 'exit' INT TERM

.venv/bin/uvicorn myminibot:app --host 127.0.0.1 --port 8000 &
SERVER_PID=$!

rm -f tunnel.log
cloudflared tunnel --url http://127.0.0.1:8000 > tunnel.log 2>&1 &
TUNNEL_PID=$!

# 4. адрес туннеля
echo "Waiting for tunnel URL..."
for i in $(seq 1 30); do
    url=$(grep -o 'https://[a-z0-9-]*\.trycloudflare\.com' tunnel.log | tail -1)
    if [ -n "$url" ]; then
        echo "Payload URL for GitHub: $url/webhook"
        echo "Press Ctrl+C to stop."
        wait
        exit 0
    fi
    sleep 1
done

echo "URL not found, see tunnel.log"
exit 1
