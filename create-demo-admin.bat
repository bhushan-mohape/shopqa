@echo off
REM Double-click to create a ready-made demo admin login on the online database.
cd /d "%~dp0"
.venv\Scripts\python -m scripts.create_demo_admin
echo.
pause
