@echo off
REM ============================================================
REM  start_all.bat - launch BOTH pieces at once:
REM    1) the Telegram note bot  (braindump.py)
REM    2) the web dashboard + control server (serve_notes.py)
REM  Each opens in its OWN window so you can read its logs and
REM  stop it independently. Closing a window stops that piece.
REM
REM  NOTE: run only ONE copy of the bot. If a bot window is
REM  already open, close it before using this, or Telegram will
REM  refuse the second connection.
REM ============================================================
setlocal
cd /d "%~dp0"

set PORT=8000
set NOTE_BOT_PORT=%PORT%

echo Starting the note bot and the web dashboard in separate windows...

REM 1) Telegram bot
start "note_bot - Telegram" cmd /k python "%~dp0braindump.py"

REM 2) Web dashboard + control server (auto-refreshes every 60s)
start "note_bot - Web dashboard" cmd /k python "%~dp0serve_notes.py"

REM Open the dashboard once the server has had a moment to bind the port.
start "" cmd /c "timeout /t 2 >nul & start http://localhost:%PORT%/notes.html"

echo Done. Two windows opened; the dashboard will open in your browser.
echo (You can close this window.)
