@echo off
title note_bot - voice note bot (close this window or press Ctrl+C to stop)
cd /d "C:\_repo\note_bot"

echo ============================================
echo   Starting note_bot...
echo   Keep this window OPEN while you use the bot.
echo   Press Ctrl+C or close the window to stop.
echo ============================================
echo.

python braindump.py

echo.
echo note_bot has stopped.
pause
