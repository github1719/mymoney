@echo off
setlocal

REM MyMoney First-Time Windows Setup Script
set "PROJECT_ROOT=%~dp0.."

echo ==================================================
echo  MyMoney - First-Time Setup
echo ==================================================

if not exist "%PROJECT_ROOT%\backend\.venv\Scripts\python.exe" (
    echo [1/4] Creating Python virtual environment...
    python -m venv "%PROJECT_ROOT%\backend\.venv"
    if errorlevel 1 exit /b 1
)

echo [2/4] Installing backend dependencies...
"%PROJECT_ROOT%\backend\.venv\Scripts\python.exe" -m pip install -r "%PROJECT_ROOT%\backend\requirements.txt"
if errorlevel 1 exit /b 1

echo [3/4] Running database migrations...
pushd "%PROJECT_ROOT%\backend"
"%PROJECT_ROOT%\backend\.venv\Scripts\python.exe" -m alembic upgrade head
if errorlevel 1 (
    popd
    exit /b 1
)
popd

echo [4/4] Installing frontend dependencies and building PWA...
call npm --prefix "%PROJECT_ROOT%\frontend" install
if errorlevel 1 exit /b 1
call npm --prefix "%PROJECT_ROOT%\frontend" run build
if errorlevel 1 exit /b 1

echo.
echo Setup complete! Run scripts\start.bat to launch MyMoney at http://127.0.0.1:8000
endlocal
