@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" open_all_creators.py %*
echo.
pause
