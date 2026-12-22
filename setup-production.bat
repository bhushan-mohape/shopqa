@echo off
REM Double-click once to set up the online (Supabase) database for ShopQA.
cd /d "%~dp0"
.venv\Scripts\python -m scripts.setup_production
echo.
pause
