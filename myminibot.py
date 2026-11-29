import os, time, httpx, json, logging, sqlite3
from dotenv import load_dotenv

load_dotenv()
github_token = os.environ["GITHUB_TOKEN"]
tg_token = os.environ["TELEGRAM_TOKEN"]
chat_id = os.environ["TELEGRAM_CHAT_ID"]
git_user = os.environ["GITHUB_USERNAME"]
INTERVAL = int(os.environ["INTERVAL"])

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(name)s %(levelname)s %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("stars.log", encoding="utf-8")
    ]
)
log = logging.getLogger("stars")
loh = logging.getLogger("httpx").setLevel(logging.WARNING)

db = sqlite3.connect("state.db")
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



headers = {
    "Authorization": f"Bearer {github_token}",
    "Accept": "application/vnd.github+json",    
}

def save_state(user, repos, etag):
    with db:
        for r in repos:
            old = db.execute("SELECT stars FROM repos WHERE name = ?", (r["name"],)).fetchone()
            if old is None or old[0] != r["stargazers_count"]:
                db.execute("INSERT INTO star_history(name, stars) VALUES (?, ?)",
                            (r["name"], r["stargazers_count"]))
            db.execute("""INSERT INTO repos(owner, name, stars, forks, language, url) VALUES(?, ?, ?, ?, ?, ?)
                        ON CONFLICT (name) DO UPDATE SET 
                        owner = excluded.owner, name = excluded.name, stars = excluded.stars,
                        forks=excluded.forks, language=excluded.language, url=excluded.url""",
                        (user, r["name"], r["stargazers_count"], r["forks_count"], r["language"], r["html_url"]))
        db.execute("INSERT INTO meta(key, value) VALUES(?, ?) "
                   "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                   (f"etag:{user}", etag))
        log.info("Data has been updated")



def get_stars(user, etag=None):
    req_headers = dict(headers)
    if etag:
        req_headers["If-None-Match"] = etag
    r = httpx.get(
        f"https://api.github.com/users/{user}/repos",
        headers=req_headers,
        params={"per_page": 100},
        timeout=10,
    )

    if r.status_code == 304:    
        return None, etag, None
        
    r.raise_for_status() 
    stars = {repo["name"]: repo["stargazers_count"] for repo in r.json()}    
    body = r.json()
    return stars, r.headers.get("etag"), body

def send_telegram(text):
    r = httpx.post(
        f"https://api.telegram.org/bot{tg_token}/sendMessage",
        json={"chat_id": chat_id, "text": f"{git_user}: {str(text)}"},
        timeout=30,
    )
    r.raise_for_status()
    log.info("Notified")


def find_changes(old, new):
    changes = []
    for name, stars in new.items():
        if name not in old:
            changes.append(f"New repository {name}: {stars} stars")
        elif stars != old[name]:
            changes.append(f"{name}: {old[name]} --> {stars}")    
    return changes



log.info("Script started, press Ctrl+C to stop")
old, etag, body = get_stars(git_user)
try:
    while True:
        try:
            time.sleep(INTERVAL)
            new, etag, body = get_stars(git_user, etag)
            if new is None:
                log.info(old)
                log.info("304")
                continue                
                    
        except httpx.HTTPStatusError as e:
            r = e.response
            if r.status_code in (403, 429) and r.headers.get("x-ratelimit-remaining") == "0":
                wait = max(0, int(r.headers["x-ratelimit-reset"]) - time.time())
                loh.warning("limit, waiting %s s", int(wait))
                time.sleep(wait)
            else:
                loh.warning("server error: %s", r.status_code)
            continue
        except httpx.HTTPError as e:
            loh.warning("network or timeout: %s", type(e).__name__)
            continue
        
        for text in find_changes(old, new):
            send_telegram(text)
        save_state(git_user, body, etag)
        old = new
        
except KeyboardInterrupt:
    log.info("Script stopped")