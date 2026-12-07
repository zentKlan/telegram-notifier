#!/usr/bin/env sh
cd "$(dirname "$0")" || exit 1

CF=cloudflared
if ! command -v cloudflared >/dev/null 2>&1; then
    CF=./.bin/cloudflared
    if [ ! -x "$CF" ]; then
        case "$(uname -m)" in
            x86_64)  arch=amd64 ;;
            aarch64) arch=arm64 ;;
            *) echo "Unknown CPU: $(uname -m)"; exit 1 ;;
        esac
        mkdir -p .bin
        echo "Downloading cloudflared..."
        curl -fL -o "$CF" "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-$arch" || exit 1
        chmod +x "$CF"
    fi
fi


if [ ! -d .venv ]; then
    python3 -m venv .venv || exit 1
    .venv/bin/pip install -q -r requirements.txt || exit 1;
fi

[ "$1" = "--prepare" ] && exit 0


ENV_FILE="${ENV_FILE:-./.env}"
export ENV_FILE


if [ ! -f "$ENV_FILE" ] && [ -z "$TELEGRAM_TOKEN" ]; then
    [ -t 0 ] || { echo "No config and no terminal. Run the container with -it."; exit 1; }
    .venv/bin/python setup.py || exit 1
fi

if [ -f "$ENV_FILE" ]; then
    set -a
    . "$ENV_FILE"
    set +a
fi

trap 'kill $SERVER_PID $TUNNEL_PID 2>/dev/null' EXIT
trap 'exit' INT TERM

.venv/bin/uvicorn myminibot:app --host 127.0.0.1 --port 8000 &
SERVER_PID=$!

rm -f tunnel.log
"$CF" tunnel --url http://127.0.0.1:8000 > tunnel.log 2>&1 &
TUNNEL_PID=$!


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
