# GitHub Star Notifier

A small self-hosted service that sends a **Telegram message every time someone stars (or unstars) your GitHub repository**. It receives GitHub webhooks, verifies their signature, stores state in SQLite and runs in a single Docker container together with a public HTTPS tunnel.

```
GitHub -- webhook --> Cloudflare tunnel --> FastAPI --> SQLite
                                              |
                                               --> Telegram Bot API
```

**Example notification:**

```
someuser changed my-repo: 41 --> 42
```

Screenshot of example in repository

---

## Features

- **Instant notifications** through GitHub webhooks instead of polling.
- **Signature verification** (`X-Hub-Signature-256`, HMAC-SHA256, constant-time comparison). Forged requests get `401`.
- **Idempotency**: every delivery is stored by `X-GitHub-Delivery`, so a repeated delivery never produces a second message.
- **Fast response**: the endpoint answers GitHub immediately, the Telegram call runs in a background task.
- **History**: every change is written to a `star_history` table, so you can query growth over time.
- **Safe logging**: secrets never reach the logs (HTTP client logs are silenced, only exception class names are logged).
- **One-command setup**: an interactive script asks for the bot token, finds your chat id, generates the webhook secret and prints the Payload URL.
- **Runs anywhere**: Docker image, or plain Python on Linux/macOS/Windows.

## Tech stack

| Area | Tools |
|---|---|
| Language | Python 3 |
| Web framework | FastAPI, Uvicorn |
| HTTP client | httpx |
| Storage | SQLite (`sqlite3` from the standard library) |
| Tunnel | Cloudflare Quick Tunnel (`cloudflared`) |
| Packaging | Docker, Docker Compose, shell / batch launchers |


## Quick start (Docker)

You only need Docker. Python and `cloudflared` are already inside the image.

### 1. Create a Telegram bot

1. Open [@BotFather](https://t.me/BotFather) in Telegram and send `/newbot`.
2. Choose a name and a username (it must end with `bot`).
3. Copy the token BotFather gives you. Keep it secret.
4. Open your new bot and send it `/start`. The setup script needs this message to find your chat id.

### 2. Run the container

```bash
docker run -it --init --name star-notifier \
  -v star-data:/data \
  zentarklan/github-stars-telegram-notifier:latest
```

On the first run the script asks for:

- your Telegram bot token (input is hidden);
- your GitHub username.

It then finds your chat id, generates a webhook secret, saves everything to the `star-data` volume, starts the server and the tunnel and prints:

```
Webhook secret for GitHub: <random hex string>
Payload URL for GitHub: https://<random-name>.trycloudflare.com/webhook
```

Next runs do not ask anything:

```bash
docker start star-notifier
docker logs star-notifier | grep "Payload URL"
```

### 3. Create the webhook on GitHub

Repository → **Settings → Webhooks → Add webhook**:

| Field | Value |
|---|---|
| Payload URL | the URL printed by the script (ends with `/webhook`) |
| Content type | `application/json` |
| Secret | the webhook secret printed by the script |
| Events | **Let me select individual events → Stars** |

Now star your repository. A message should arrive in Telegram within a couple of seconds.

> The tunnel address changes every time the container is recreated. Update the Payload URL on GitHub after a restart of the tunnel.

---

## Other ways to run

### Docker Compose

```yaml
services:
  bot:
    image: zentarklan/github-stars-notifier:latest
    init: true
    volumes:
      - star-data:/data
    restart: unless-stopped

volumes:
  star-data:
```

First run (interactive setup), then background mode:

```bash
docker compose run --rm bot
docker compose up -d
```

### Without Docker

Requirements: Python 3.10+ and `curl`.

```bash
# Linux / macOS
./setup.sh
```

```bat
:: Windows
setup.bat
```

The script creates a virtual environment, installs dependencies, downloads `cloudflared` into `.bin/` if it is not installed, asks for the settings, starts the server and the tunnel and prints the Payload URL. Press `Ctrl+C` to stop.

> The Windows scripts have not been tested on a real Windows machine yet.

---

## Configuration

Settings live in a `.env` file (created by the setup script). See `.env.example`.

| Variable | Description |
|---|---|
| `TELEGRAM_TOKEN` | Bot token from @BotFather |
| `TELEGRAM_CHAT_ID` | Chat that receives notifications (found automatically) |
| `GITHUB_USERNAME` | Your GitHub username |
| `WEBHOOK_SECRET` | Shared secret used to sign webhooks (generated automatically) |
| `DB_PATH` | Path to the SQLite file (default `state.db`; `/data/state.db` in Docker) |
| `ENV_FILE` | Where the setup script stores `.env` (`/data/.env` in Docker) |

Generate a secret manually if you need one:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

## API

| Endpoint | Description |
|---|---|
| `POST /webhook` | Receives GitHub events. Requires a valid `X-Hub-Signature-256` and an `X-GitHub-Delivery` header. |
| `GET /health` | Liveness check, returns `{"status": "ok"}`. |

Status codes of `/webhook`: `200` accepted (also for duplicates), `400` missing delivery id, `401` invalid signature.

## Database

```sql
repos(owner, name, stars, forks, language, url)
star_history(id, name, stars, checked_at)
deliveries(id)            -- processed webhook deliveries
```

Example: which repository grew the most in the last 7 days.

```sql
SELECT name, MAX(stars) - MIN(stars) AS growth
FROM star_history
WHERE checked_at >= datetime('now', '-7 days')
GROUP BY name
ORDER BY growth DESC;
```

## Security notes

- Never commit `.env`. It is listed in `.gitignore` and `.dockerignore`.
- Secrets are never baked into the Docker image: they are stored in a volume.
- If a token leaks, revoke it in @BotFather with `/revoke`. If the webhook secret leaks, generate a new one and update it in `.env` and in the GitHub webhook settings.

## Limitations

- A webhook is attached to a single repository, not to the whole account.
- GitHub does not redeliver events automatically while the service is offline. Use **Recent Deliveries → Redeliver** on GitHub.
- If Telegram is unreachable at the moment of the event, the notification is lost (it is logged as an error).
- The Quick Tunnel URL is random and changes on restart. For a permanent address use a named Cloudflare tunnel with your own domain.
- SQLite is used, so run a single Uvicorn worker.

## License

MIT. See `LICENSE`.
