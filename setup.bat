@echo off
rem Starts the whole project on Windows without Docker.
rem Steps: get cloudflared, install Python packages, create .env, start tunnel and server.
rem Not tested on a real Windows machine yet.
setlocal
rem Work from the folder where this file lives
cd /d "%~dp0"


rem --- 1. cloudflared: use the system one, otherwise download it into .bin ---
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


rem --- 2. Python virtual environment and dependencies ---
if not exist .venv\Scripts\python.exe (
    py -3 -m venv .venv || goto :fail
)
.venv\Scripts\python.exe -m pip install -q -r requirements.txt || goto :fail


rem --- 3. Ask for token and secrets only if .env does not exist yet ---
if not exist .env (
    .venv\Scripts\python.exe setup.py || goto :fail
)

rem --- 4. Start the tunnel in a separate minimized window, its output goes to tunnel.log ---
del tunnel.log 2>nul
start "tunnel" /min cmd /c ""%CF%" tunnel --url http://127.0.0.1:8000 > tunnel.log 2>&1"

rem Wait up to 30 seconds until the address appears in tunnel.log
echo Waiting for tunnel URL...
set "URL="
for /l %%i in (1,1,30) do if not defined URL (
    for /f "delims=" %%u in ('findstr /c:"trycloudflare.com" tunnel.log 2^>nul') do set "URL=%%u"
    if not defined URL timeout /t 1 >nul
)

rem The whole log line is printed because cutting out only the URL is awkward in cmd
if defined URL (
    echo.
    echo Payload URL for GitHub: look for https://....trycloudflare.com in this line, add /webhook
    echo %URL%
    echo.
) else (
    echo URL not found, see tunnel.log
    goto :fail
)


rem --- 5. Run the server in this window, Ctrl+C stops it ---
echo Press Ctrl+C to stop.
.venv\Scripts\python.exe -m uvicorn myminibot:app --host 127.0.0.1 --port 8000

rem After the server stops, close the tunnel too
taskkill /im cloudflared.exe /f >nul 2>&1
pause
exit /b 0

rem Any failed step above jumps here
:fail
echo Something went wrong, see the message above.
pause
exit /b 1
