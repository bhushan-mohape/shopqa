@echo off
REM Double-click to start ShopQA locally. Keep this window open while you use the site.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Setting up Python environment for the first time...
  py -3.13 -m venv .venv 2>nul || python -m venv .venv
  .venv\Scripts\python -m pip install -r requirements-dev.txt
)
if not exist "shopqa.db" (
  echo Creating the database with sample data...
  .venv\Scripts\python -m scripts.setup_db
)
echo.
echo ShopQA is starting. Open:  http://localhost:8000/shopqa/
echo Press Ctrl+C or close this window to stop it.
echo.
start "" http://localhost:8000/shopqa/
.venv\Scripts\python -m uvicorn app.main:app --port 8000
pause
