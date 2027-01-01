@echo off
setlocal EnableDelayedExpansion

REM MyMoney Windows Launcher
REM Default: http://127.0.0.1:8000 (local + Tailscale serve HTTPS)
REM Option : scripts\start.bat --lan   (binds 0.0.0.0:8000 for home Wi-Fi)

set "PROJECT_ROOT=%~dp0.."
set "BACKEND_DIR=%PROJECT_ROOT%\backend"
set "VENV_PYTHON=%BACKEND_DIR%\.venv\Scripts\python.exe"
set "HOST=127.0.0.1"
set "PORT=8000"
set "MODE=local"

if /I "%~1"=="--lan" (
    set "HOST=0.0.0.0"
    set "MODE=lan"
)

if not exist "%VENV_PYTHON%" (
    echo [ERROR] Python virtual environment not found at: %VENV_PYTHON%
    echo Create it and install backend\requirements.txt first.
    exit /b 1
)

echo ==================================================
echo  MyMoney - Personal Finance (Mode: %MODE%)
echo ==================================================
echo Applying database migrations...
pushd "%BACKEND_DIR%"
"%VENV_PYTHON%" -m alembic upgrade head
if errorlevel 1 (
    popd
    echo [ERROR] Database migration failed.
    exit /b 1
)

if "%MODE%"=="lan" (
    echo.
    echo Local Wi-Fi mode enabled ^(0.0.0.0:%PORT%^).
    echo Open http://^<your-laptop-LAN-IP^>:%PORT% on your iPhone.
    echo Keep Windows Firewall scoped to Private network only.
    echo.
) else (
    echo.
    echo Local URL : http://127.0.0.1:%PORT%
    echo Remote    : Use "tailscale serve http://127.0.0.1:%PORT%" for private HTTPS.
    echo Home Wi-Fi: Run "scripts\start.bat --lan" to bind to LAN.
    echo.
)

"%VENV_PYTHON%" -m uvicorn app.main:app --host %HOST% --port %PORT%
set "EXIT_CODE=%ERRORLEVEL%"
popd
exit /b %EXIT_CODE%
