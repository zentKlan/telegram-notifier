#!/usr/bin/env sh
# Starts the whole project on Linux/macOS (and inside the Docker image):
#   1. gets cloudflared  2. installs Python packages  3. creates the config
#   4. starts the server and the tunnel  5. prints the Payload URL for GitHub
#
# Usage: ./setup.sh            normal start
#        ./setup.sh --prepare  only prepare things (used while building the Docker image)

# Work from the folder where this script lives, wherever it was started from
cd "$(dirname "$0")" || exit 1

# --- 1. cloudflared: use the system one, otherwise download it into .bin/ ---
CF=cloudflared
if ! command -v cloudflared >/dev/null 2>&1; then
    CF=./.bin/cloudflared
    if [ ! -x "$CF" ]; then
        # Release files are named by CPU architecture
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


# --- 2. Python virtual environment with dependencies (created once) ---
if [ ! -d .venv ]; then
    python3 -m venv .venv || exit 1
    .venv/bin/pip install -q -r requirements.txt || exit 1;
fi

# During the Docker build we stop here: everything is downloaded, nothing is started
[ "$1" = "--prepare" ] && exit 0


# --- 3. Config: where the .env file lives ---
# ENV_FILE is /data/.env in Docker (a volume); "./" is needed because
# the "." command does not look in the current folder without a slash.
ENV_FILE="${ENV_FILE:-./.env}"
export ENV_FILE


# No config and no variables: ask the user (needs an interactive terminal)
if [ ! -f "$ENV_FILE" ] && [ -z "$TELEGRAM_TOKEN" ]; then
    [ -t 0 ] || { echo "No config and no terminal. Run the container with -it."; exit 1; }
    .venv/bin/python setup.py || exit 1
fi

# Load the config; "set -a" exports every variable so uvicorn can see them
if [ -f "$ENV_FILE" ]; then
    set -a
    . "$ENV_FILE"
    set +a
fi

# --- 4. Start the server and the tunnel in the background ---
# On exit (also on Ctrl+C) stop both processes so they do not keep the port busy
trap 'kill $SERVER_PID $TUNNEL_PID 2>/dev/null' EXIT
trap 'exit' INT TERM

.venv/bin/uvicorn myminibot:app --host 127.0.0.1 --port 8000 &
SERVER_PID=$!            # PID of the last background process

# The tunnel gives the local server a public HTTPS address; its output goes to tunnel.log
rm -f tunnel.log
"$CF" tunnel --url http://127.0.0.1:8000 > tunnel.log 2>&1 &
TUNNEL_PID=$!


# --- 5. Wait up to 30 seconds until the address appears in tunnel.log ---
echo "Waiting for tunnel URL..."
for i in $(seq 1 30); do
    url=$(grep -o 'https://[a-z0-9-]*\.trycloudflare\.com' tunnel.log | tail -1)
    if [ -n "$url" ]; then
        echo "Payload URL for GitHub: $url/webhook"
        echo "Press Ctrl+C to stop."
        wait             # keep the script (and both processes) alive until Ctrl+C
        exit 0
    fi
    sleep 1
done

echo "URL not found, see tunnel.log"
exit 1
