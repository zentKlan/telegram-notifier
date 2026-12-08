"""
GitHub Star Notifier.

Receives GitHub "star" webhooks, verifies their signature, stores the repo
state in SQLite and sends a notification to Telegram.

Flow: GitHub -> POST /webhook -> verify signature -> skip duplicates
      -> save state -> send Telegram message in the background
"""
import os, httpx, json, logging, sqlite3, hashlib, hmac
from dotenv import load_dotenv
from fastapi import FastAPI, Header, Request, HTTPException, BackgroundTasks

# Read variables from .env (in Docker they come from the environment instead)
load_dotenv()

app = FastAPI()

# --- Settings (the app will not start if any of them is missing) ---
tg_token = os.environ["TELEGRAM_TOKEN"]      # bot token from @BotFather
chat_id = os.environ["TELEGRAM_CHAT_ID"]     # chat that receives messages
git_user = os.environ["GITHUB_USERNAME"]     # stored as repo owner
SECRET = os.environ["WEBHOOK_SECRET"]        # shared secret used to sign webhooks


# --- Logging: console only, Docker collects it with `docker logs` ---
# Note: never log exception text from Telegram calls, it contains the bot token.
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(name)s %(levelname)s %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.StreamHandler()
    ]
)
log = logging.getLogger("stars")


# --- Database ---
# DB_PATH is /data/state.db in Docker (a volume), state.db next to the script otherwise
db = sqlite3.connect(os.getenv("DB_PATH", "state.db"))

# Latest known state of each repository
db.execute("""
    CREATE TABLE IF NOT EXISTS repos (
    owner    NVARCHAR,
    name     NVARCHAR PRIMARY KEY,
    stars    INTEGER NOT NULL,
    forks    INTEGER NOT NULL DEFAULT 0,
    language NVARCHAR,
    url      NVARCHAR
    )      """)

# Every change of the star count, used for growth statistics
db.execute("""
    CREATE TABLE IF NOT EXISTS star_history (
    id         INTEGER PRIMARY KEY,
    name       NVARCHAR NOT NULL,
    stars      INTEGER NOT NULL,
    checked_at NVARCHAR NOT NULL DEFAULT CURRENT_TIMESTAMP
    )      """)

# Ids of processed webhook deliveries, used to ignore repeated deliveries
db.execute("CREATE TABLE IF NOT EXISTS deliveries (id TEXT PRIMARY KEY)")


def save_state(repo):
    """Store the repo from the webhook payload and return its previous star count.

    Returns None if the repository was not in the database yet.
    """
    with db:  # one transaction: commit on success, rollback on error
        row = db.execute("SELECT stars FROM repos WHERE name = ?", (repo["name"],)).fetchone()
        old = row[0] if row else None
        # Write a history row only when the number of stars actually changed
        if old != repo["stargazers_count"]:
            db.execute("INSERT INTO star_history(name, stars) VALUES (?, ?)",
                        (repo["name"], repo["stargazers_count"]))
        # UPSERT: insert a new repo or update the existing one
        db.execute("""INSERT INTO repos(owner, name, stars, forks, language, url) VALUES(?, ?, ?, ?, ?, ?)
                    ON CONFLICT (name) DO UPDATE SET
                    owner = excluded.owner, name = excluded.name, stars = excluded.stars,
                    forks=excluded.forks, language=excluded.language, url=excluded.url""",
                    (git_user, repo["name"], repo["stargazers_count"], repo["forks_count"], repo["language"], repo["html_url"]))
    log.info("Data has been updated")
    return old


def send_telegram(text):
    """Send a message through the Telegram Bot API. Failures are logged, not raised."""
    try:
        r = httpx.post(
            f"https://api.telegram.org/bot{tg_token}/sendMessage",
            json={"chat_id": chat_id, "text": text},
            timeout=30,
        )
        r.raise_for_status()
        log.info("Notified")
    except httpx.HTTPError as e:
        # Log only the exception class: its text would contain the URL with the token
        log.error("telegram failed: %s", type(e).__name__)


def valid_signature(secret: str, body: bytes, header: str | None) -> bool:
    """Check GitHub's X-Hub-Signature-256 header.

    GitHub sends "sha256=" + HMAC-SHA256(secret, raw request body).
    We compute the same value and compare in constant time.
    """
    if not header:
        return False
    expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header)


@app.post("/webhook")
async def webhook(
    request: Request,
    background: BackgroundTasks,
    x_hub_signature_256: str | None = Header(None),   # signature of the body
    x_github_event: str | None = Header(None),        # event type: star, ping, push...
    x_github_delivery: str | None = Header(None)      # unique id of this delivery
):
    # The signature must be computed over the raw bytes, not over parsed JSON
    body = await request.body()
    if not valid_signature(SECRET, body, x_hub_signature_256):
        log.warning("Bad signature")
        raise HTTPException(status_code=401)

    # Deduplication: inserting the same delivery id twice violates the PRIMARY KEY
    try:
        with db:
            db.execute("INSERT INTO deliveries(id) VALUES (?)", (x_github_delivery,))
    except sqlite3.IntegrityError:
        return {"ok": True, "duplicate": True}

    # Other events (for example "ping" sent when the webhook is created) are accepted and ignored
    if x_github_event == "star":
        data = json.loads(body)
        name = data["repository"]["name"]
        stars = data["repository"]["stargazers_count"]
        sender = data["sender"]["login"]
        action = data["action"]              # "created" (starred) or "deleted" (unstarred)
        repo = data["repository"]
        old = save_state(repo)
        # First time we see this repo: guess the old value from the action
        if old is None:
           old = stars - 1 if data["action"] == "created" else stars + 1
        # Reply to GitHub right away, the Telegram call runs after the response is sent
        background.add_task(send_telegram, f"{sender} changed {name}: {old} --> {stars}")
    return {"ok": True}


@app.get("/health")
def health():
    """Liveness check for Docker, monitoring or a quick manual test."""
    return {"status": "ok"}
