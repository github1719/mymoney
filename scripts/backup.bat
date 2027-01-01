@echo off
setlocal

REM Creates a timestamped copy of data\mymoney.db safely using SQLite backup API.
set "PROJECT_ROOT=%~dp0.."
set "VENV_PYTHON=%PROJECT_ROOT%\backend\.venv\Scripts\python.exe"

if not exist "%VENV_PYTHON%" (
    echo [ERROR] Python venv not found at %VENV_PYTHON%
    exit /b 1
)

"%VENV_PYTHON%" -c "import datetime, pathlib, sqlite3; src = pathlib.Path(r'%PROJECT_ROOT%\data\mymoney.db'); dst_dir = pathlib.Path(r'%PROJECT_ROOT%\backups'); dst_dir.mkdir(parents=True, exist_ok=True); ts = datetime.datetime.now().strftime('%%Y%%m%%d_%%H%%M%%S'); dst = dst_dir / f'mymoney_sqlite_{ts}.db'; s = sqlite3.connect(src); d = sqlite3.connect(dst); s.backup(d); d.close(); s.close(); print('Saved SQLite backup:', dst)"
endlocal
