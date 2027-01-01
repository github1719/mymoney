# MyMoney — Personal Finance Management Application

Private, offline-first personal finance management application built for **Windows 11** with responsive **iPhone 15 Plus PWA** access (local Wi-Fi or private Tailscale HTTPS).

## Status
**All 12 phases complete.** Zero cloud services, zero analytics/telemetry, zero external AI/finance APIs, and zero microphone/voice features.

## Quick Start (Windows)
```bat
scripts\setup.bat     # First-time setup (venv, deps, migrations, PWA build)
scripts\start.bat     # Launch locally at http://127.0.0.1:8000
scripts\start.bat --lan   # Optional: bind 0.0.0.0:8000 for home Wi-Fi
scripts\backup.bat    # Safe online SQLite backup to backups\
scripts\stop.bat      # Stop the MyMoney server cleanly
```

## Documentation
- [Architecture Overview](docs/architecture.md)
- [Installation Guide](docs/installation.md)
- [Remote Access (Tailscale HTTPS)](docs/remote-access-tailscale.md)
- [Backup & Restore Guide](docs/backup-and-restore.md)
- [User Guide](docs/user-guide.md)

## Testing
```bat
:: Backend (pytest)
cd backend && .venv\Scripts\pytest.exe -v

:: Frontend (Vitest)
npm --prefix frontend run test

:: Production Build
npm --prefix frontend run build
```
