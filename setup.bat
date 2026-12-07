@echo off
setlocal
cd /d "%~dp0"


set "CF=cloudflared"
where cloudflared >nul 2>&1
if errorlevel 1 (
    set "CF=.bin\cloudflared.exe"
    if not exist ".bin\cloudflared.exe" (
        mkdir .bin 2>nul
        echo Downloading cloudflared...
        curl -fL -o ".bin\cloudflared.exe" "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe" || goto :fail
    )
)


if not exist .venv\Scripts\python.exe (
    py -3 -m venv .venv || goto :fail
)
.venv\Scripts\python.exe -m pip install -q -r requirements.txt || goto :fail


if not exist .env (
    .venv\Scripts\python.exe setup.py || goto :fail
)

del tunnel.log 2>nul
start "tunnel" /min cmd /c ""%CF%" tunnel --url http://127.0.0.1:8000 > tunnel.log 2>&1"

echo Waiting for tunnel URL...
set "URL="
for /l %%i in (1,1,30) do if not defined URL (
    for /f "delims=" %%u in ('findstr /c:"trycloudflare.com" tunnel.log 2^>nul') do set "URL=%%u"
    if not defined URL timeout /t 1 >nul
)

if defined URL (
    echo.
    echo Payload URL for GitHub: look for https://....trycloudflare.com in this line, add /webhook
    echo %URL%
    echo.
) else (
    echo URL not found, see tunnel.log
    goto :fail
)


echo Press Ctrl+C to stop.
.venv\Scripts\python.exe -m uvicorn myminibot:app --host 127.0.0.1 --port 8000

taskkill /im cloudflared.exe /f >nul 2>&1
pause
exit /b 0

:fail
echo Something went wrong, see the message above.
pause
exit /b 1
