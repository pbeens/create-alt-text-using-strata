@echo off
rem Opens the web interface. Keep this window open while you use it.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo The tool is not set up yet. Follow "Set up" in README.md first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m create_alt_text web %*
if errorlevel 1 pause
