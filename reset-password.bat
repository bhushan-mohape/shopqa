@echo off
REM Double-click to set a new password for a ShopQA account on the online database.
cd /d "%~dp0"
.venv\Scripts\python -m scripts.reset_password
echo.
pause
