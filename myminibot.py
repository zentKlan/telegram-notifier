import os, httpx, json, logging, sqlite3, hashlib, hmac
from dotenv import load_dotenv
from fastapi import FastAPI, Header, Request, HTTPException, BackgroundTasks


app = FastAPI()

load_dotenv()
tg_token = os.environ["TELEGRAM_TOKEN"]
chat_id = os.environ["TELEGRAM_CHAT_ID"]
git_user = os.environ["GITHUB_USERNAME"]
SECRET = os.environ["WEBHOOK_SECRET"]


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(name)s %(levelname)s %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.StreamHandler()        
    ]
)
log = logging.getLogger("stars")

db = sqlite3.connect(os.getenv("DB_PATH", "state.db"))
db.execute("""    
    CREATE TABLE IF NOT EXISTS repos (
    owner    NVARCHAR,
    name     NVARCHAR PRIMARY KEY,
    stars    INTEGER NOT NULL,
    forks    INTEGER NOT NULL DEFAULT 0,
    language NVARCHAR,
    url      NVARCHAR
    )      """)

db.execute("""
    CREATE TABLE IF NOT EXISTS star_history (
    id         INTEGER PRIMARY KEY,
    name       NVARCHAR NOT NULL,
    stars      INTEGER NOT NULL,
    checked_at NVARCHAR NOT NULL DEFAULT CURRENT_TIMESTAMP
    )      """)

db.execute("""
    CREATE TABLE IF NOT EXISTS meta (
    key   NVARCHAR PRIMARY KEY,
    value NVARCHAR NOT NULL
    )      """)

db.execute("CREATE TABLE IF NOT EXISTS deliveries (id TEXT PRIMARY KEY)")

headers = {
    "Authorization": f"Bearer {github_token}",
    "Accept": "application/vnd.github+json",    
}

def save_state(repo):
    with db:
        row = db.execute("SELECT stars FROM repos WHERE name = ?", (repo["name"],)).fetchone()
        old = row[0] if row else None        
        if old is None or old[0] != repo["stargazers_count"]:
            db.execute("INSERT INTO star_history(name, stars) VALUES (?, ?)",
                        (repo["name"], repo["stargazers_count"]))
        db.execute("""INSERT INTO repos(owner, name, stars, forks, language, url) VALUES(?, ?, ?, ?, ?, ?)
                    ON CONFLICT (name) DO UPDATE SET 
                    owner = excluded.owner, name = excluded.name, stars = excluded.stars,
                    forks=excluded.forks, language=excluded.language, url=excluded.url""",
                    (git_user, repo["name"], repo["stargazers_count"], repo["forks_count"], repo["language"], repo["html_url"]))        
        log.info("Data has been updated")
    return old



def send_telegram(text):
    try:
        r = httpx.post(
            f"https://api.telegram.org/bot{tg_token}/sendMessage",
            json={"chat_id": chat_id, "text": text},
            timeout=30,
        )
        r.raise_for_status()
        log.info("Notified")
    except httpx.HTTPError as e:
        log.error("telegram failed: %s", type(e).__name__)


def valid_signature(secret: str, body: bytes, header: str | None) -> bool:
    if not header:
        return False
    expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header)


@app.post("/webhook")
async def webhook(
    request: Request,
    background: BackgroundTasks,
    x_hub_signature_256: str | None = Header(None),
    x_github_event: str | None = Header(None),
    x_github_delivery: str | None = Header(None)
):
    body = await request.body()
    if not valid_signature(SECRET, body, x_hub_signature_256):
        raise HTTPException(status_code=401)
    
    try:
        with db:
            db.execute("INSERT INTO deliveries(id) VALUES (?)", (x_github_delivery,))
    except sqlite3.IntegrityError:
        return {"ok": True, "duplicate": True} 

    if x_github_event == "star":
        data = json.loads(body)
        name = data["repository"]["name"]
        stars = data["repository"]["stargazers_count"]    
        sender = data["sender"]["login"]    
        action = data["action"]
        repo = data["repository"]
        old = save_state(repo)
        if old is None:                      
           old = stars - 1 if data["action"] == "created" else stars + 1
        background.add_task(send_telegram, f"{sender} changed {name}: {old} --> {stars}")    
    return {"ok": True}


@app.get("/health")
def health():
    return {"status": "ok"}