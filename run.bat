@echo off
chcp 65001 >nul
title AI 自學與 PDF 課件解構 App

echo ========================================
echo  AI 自學與 PDF 課件解構 App (Phase 1 MVP)
echo ========================================
echo.

cd /d "%~dp0"

if not exist ".venv\Scripts\activate.bat" (
    echo [錯誤] 找不到虛擬環境 .venv，請先執行：
    echo   python -m venv .venv
    echo   .venv\Scripts\Activate.ps1
    echo   pip install -r requirements.txt
    echo.
    pause
    exit /b 1
)

echo [1/2] 啟動虛擬環境...
call ".venv\Scripts\activate.bat"

echo [2/2] 啟動 Streamlit App...
streamlit run app.py

echo.
pause