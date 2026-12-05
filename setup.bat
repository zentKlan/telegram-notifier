@echo off
cd /d "%~dp0"

if not exist .venv py -m venv .venv
.venv\Scripts\python.exe -m pip install -q -r requirements.txt

if not exist .env .venv\Scripts\python.exe setup.py

if not exist .bin\cloudflared.exe (
    mkdir .bin 2>nul
    echo Downloading cloudflared...
    curl -fL -o .bin\cloudflared.exe https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe
)

start "tunnel" /min cmd /c ".bin\cloudflared.exe tunnel --url http://127.0.0.1:8000 > tunnel.log 2>&1"
echo Starting server. The tunnel URL will be in tunnel.log
echo Look for the line with trycloudflare.com
.venv\Scripts\python.exe -m uvicorn myminibot:app --host 127.0.0.1 --port 8000

taskkill /im cloudflared.exe /f >nul 2>&1
pause
