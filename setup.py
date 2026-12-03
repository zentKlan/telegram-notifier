import os, sys, httpx
from dotenv import load_dotenv

load_dotenv()
token = input("Enter your telegram token: ").strip()
if not token:
    sys.exit("Enter TELEGRAM_TOKEN in .env first")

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
    sys.exit("No messages. Type /start to the Telegram bot, then launch the script again.")
for cid, name in chats.items(): 
    print(f"TELEGRAM_CHAT_ID={cid}    # {name}")