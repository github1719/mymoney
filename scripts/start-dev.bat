@echo off
setlocal

REM Starts FastAPI (reload) and Vite dev server in separate windows for local development.
set "PROJECT_ROOT=%~dp0.."

start "MyMoney Backend (8000)" cmd /k "cd /d ""%PROJECT_ROOT%\backend"" && .venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000"
start "MyMoney Frontend (5173)" cmd /k "npm --prefix ""%PROJECT_ROOT%\frontend"" run dev"

echo Started dev servers: Backend (http://127.0.0.1:8000) and Frontend (http://localhost:5173)
endlocal
