# Installation Guide (Windows 11)

## Prerequisites
- Python 3.14 (installed and available as `python` on `PATH`)
- Node.js 20+ and `npm`
- Git (optional, for version control)

## First-Time Setup
1. Open PowerShell or Command Prompt in the project root folder.
2. Run:
   ```bat
   scripts\setup.bat
   ```
   This creates `backend\.venv`, installs backend packages, runs `alembic upgrade head` against `data\mymoney.db`, installs frontend packages, and builds `frontend\dist`.

## Running MyMoney
- **Local mode (default, recommended):**
  ```bat
  scripts\start.bat
  ```
  Open `http://127.0.0.1:8000` in your browser. On first launch you will create your local owner username, password, and optional Quick PIN.
- **Home Wi-Fi mode (iPhone on same Wi-Fi):**
  ```bat
  scripts\start.bat --lan
  ```
  Allow Python through Windows Firewall on **Private networks only** (never Public networks).
- **Stopping the server:**
  ```bat
  scripts\stop.bat
  ```
- **Development mode (live reload):**
  ```bat
  scripts\start-dev.bat
  ```
