@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo ========================================================
echo   Framemint - Automated Video Editing System (Local)
echo ========================================================

if not exist "venv\Scripts\python.exe" (
    echo [1/3] Chua thay venv. Dang tao moi truong ao Python...
    python -m venv venv
    if errorlevel 1 (
        echo [LOI] Khong the tao venv. Hay kiem tra Python 3.10+ da duoc cai dat.
        pause
        exit /b 1
    )
    echo [2/3] Dang cai dat thu vien tu requirements.txt...
    venv\Scripts\python.exe -m pip install --upgrade pip
    venv\Scripts\python.exe -m pip install -r requirements.txt
    if errorlevel 1 (
        echo [LOI] Cai dat requirements.txt that bai.
        pause
        exit /b 1
    )
)

if not exist ".env" (
    if exist ".env.example" (
        echo [INFO] Sao chep .env.example sang .env...
        copy /y ".env.example" ".env" >nul
    )
)

echo [3/3] Dang khoi dong Framemint Studio...
venv\Scripts\python.exe main.py
pause
