@echo off
REM ============================================================
REM  serve_notes.bat - view the Brain Dump notes page locally
REM  AND enable the move buttons (Done / Back burner / Gave up).
REM  This launches serve_notes.py, a tiny local control server.
REM  Double-click this file, then leave the window open.
REM ============================================================
setlocal
cd /d "%~dp0"

set PORT=8000
set NOTE_BOT_PORT=%PORT%

echo.
echo   Brain Dump control panel at http://localhost:%PORT%/notes.html
echo   Move buttons are LIVE (they write to BigQuery).
echo   Keep this window OPEN while viewing. Close it (or press
echo   Ctrl+C) when you're done.
echo.

REM Open the browser after a 1s delay so the server is ready first.
start "" cmd /c "timeout /t 1 >nul & start http://localhost:%PORT%/notes.html"

python "%~dp0serve_notes.py"

REM If python isn't found, the window will show an error and stay
REM open so you can read it.
pause
