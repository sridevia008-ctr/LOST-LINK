@echo off
title LOST LINK - College Lost and Found
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Creating a local Python virtual environment...
  py -3 -m venv .venv
  if errorlevel 1 python -m venv .venv
)
call ".venv\Scripts\activate.bat"
python -m pip install --upgrade pip
pip install -r requirements.txt
if errorlevel 1 (
  echo.
  echo Package installation failed. Check your internet connection and Python installation.
  pause
  exit /b 1
)
echo.
echo LOST LINK is starting...
echo Open http://127.0.0.1:5000 in your browser.
echo Press CTRL+C to stop the server.
python app.py
pause
