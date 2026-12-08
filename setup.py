"""
Interactive first-run setup.

Asks for the Telegram bot token, finds your chat id, generates a webhook
secret and writes everything to the .env file.
Run by setup.sh when no config exists yet.
"""
import os, sys, secrets, getpass, httpx

# getpass hides the typed characters, so the token does not stay on the screen.
# It needs a real terminal (in Docker run the container with -it).
token = getpass.getpass("Telegram token: ").strip()
if not token:
    sys.exit("Token is empty.")
user = input("GitHub username: ").strip()
input("Send /start to your bot in Telegram, then press Enter...")

# Ask Telegram for the messages the bot has received. This only works if
# a Telegram webhook is not set for the bot (it is not in this project).
try:
    r = httpx.get(f"https://api.telegram.org/bot{token}/getUpdates", timeout=10)
    r.raise_for_status()
except httpx.HTTPError as e:
    # Print only the class name: the full error text contains the token
    sys.exit(f"Request failed ({type(e).__name__}). Check the token and internet connection.")

# Collect every chat that wrote to the bot: {chat_id: readable name}
chats = {}
for upd in r.json()["result"]:
    msg = upd.get("message") or upd.get("channel_post")   # channel_post = bot added to a channel
    if msg:
        c = msg["chat"]
        chats[c["id"]] = c.get("title") or c.get("first_name") or c.get("username")

if not chats:
    sys.exit("No messages. Send /start to the bot, then run the script again.")

chat_id = next(iter(chats))          # take the first chat found
secret = secrets.token_hex(32)       # random 64-character secret for the GitHub webhook

# ENV_FILE tells where to save the config: /data/.env in Docker (a volume), .env otherwise
path = os.getenv("ENV_FILE", ".env")
with open(path, "w") as f:
    f.write(f"TELEGRAM_TOKEN={token}\n")
    f.write(f"TELEGRAM_CHAT_ID={chat_id}\n")
    f.write(f"GITHUB_USERNAME={user}\n")
    f.write(f"WEBHOOK_SECRET={secret}\n")
os.chmod(path, 0o600)                # only the owner can read or write the file

print(f".env created (chat: {chats[chat_id]}, id: {chat_id}).")
# The same value must be pasted into the Secret field of the GitHub webhook
print(f"Webhook secret for GitHub: {secret}")
