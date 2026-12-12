@echo off
REM ===== SpendWise - double-click to start the website =====
cd /d "%~dp0"
title SpendWise

if not exist "venv\Scripts\python.exe" (
    echo First start: preparing SpendWise. This takes 1-2 minutes, only the first time...
    py -3 -m venv venv 2>nul || python -m venv venv
    if not exist "venv\Scripts\python.exe" (
        echo.
        echo Python was not found. Please install Python from https://www.python.org/downloads/
        echo and tick "Add python.exe to PATH" during the installation. Then run this file again.
        pause
        exit /b 1
    )
    "venv\Scripts\python.exe" -m pip install --quiet --upgrade pip
    "venv\Scripts\python.exe" -m pip install --quiet -r requirements.txt
    if errorlevel 1 (
        echo Could not install the required packages. Check your internet connection and try again.
        pause
        exit /b 1
    )
    echo Creating the demo account demo@spendwise.app / demo1234 ...
    "venv\Scripts\python.exe" seed_demo.py
)

echo.
echo SpendWise is running. Your browser will open at http://127.0.0.1:5000
echo To stop SpendWise, close this window.
echo.
start "" /min cmd /c "timeout /t 4 /nobreak >nul & start "" http://127.0.0.1:5000"
"venv\Scripts\python.exe" app.py
pause
