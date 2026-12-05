import os, sys, secrets, getpass, httpx

token = getpass.getpass("Telegram token: ").strip()   # ввод не отображается
if not token:
    sys.exit("Token is empty.")
user = input("GitHub username: ").strip()
input("Send /start to your bot in Telegram, then press Enter...")

try:
    r = httpx.get(f"https://api.telegram.org/bot{token}/getUpdates", timeout=10)
    r.raise_for_status()
except httpx.HTTPError as e:
    sys.exit(f"Request failed ({type(e).__name__}). Check the token and internet connection.")

chats = {}
for upd in r.json()["result"]:
    msg = upd.get("message") or upd.get("channel_post")
    if msg:
        c = msg["chat"]
        chats[c["id"]] = c.get("title") or c.get("first_name") or c.get("username")

if not chats:
    sys.exit("No messages. Send /start to the bot, then run the script again.")

chat_id = next(iter(chats))          # первый найденный чат
secret = secrets.token_hex(32)

with open(".env", "w") as f:
    f.write(f"TELEGRAM_TOKEN={token}\n")
    f.write(f"TELEGRAM_CHAT_ID={chat_id}\n")
    f.write(f"GITHUB_USERNAME={user}\n")
    f.write(f"WEBHOOK_SECRET={secret}\n")
os.chmod(".env", 0o600)              # читать может только владелец

print(f".env created (chat: {chats[chat_id]}).")
print(f"Webhook secret for GitHub: {secret}")
