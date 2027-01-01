# MyMoney — Architecture Overview

## Stack
- **Frontend:** React 18, TypeScript, Vite 6, Tailwind CSS, Recharts, React Router 6, TanStack Query 5, Lucide Icons, offline app-shell Service Worker (`public/sw.js`).
- **Backend:** Python 3.14, FastAPI, SQLAlchemy 2.0, Pydantic v2, Alembic, `argon2-cffi`, `cryptography`, `reportlab`.
- **Database:** Local SQLite (`data/mymoney.db`) with `WAL` mode, `PRAGMA foreign_keys = ON`, and `busy_timeout = 5000`.

## Exact Money Representation
- All INR amounts are stored as **exact integer paise** (`1 INR = 100 paise`) to eliminate floating-point rounding drift and enable fast exact SQL aggregations.
- Fractional investment quantities/prices (e.g., mutual fund units) use a custom SQLAlchemy `DecimalText` column returning `decimal.Decimal`.

## Financial Integrity Rules
- **Household expenses** include `expense` (including credit card purchases at purchase time) minus `refund` / `reimbursement`.
- **Internal transfers** move money between owned accounts without affecting income, household expenses, or net worth.
- **Credit card bill payments** use `transfer_subtype = 'cc_payment'` to reduce both bank balance and credit card outstanding liability without creating duplicate expenses.
- **Investments** are tracked separately (`transaction_type = 'investment'`) and excluded from ordinary household expense budgets and consumption charts.
- **Splits** store per-category lines in `transaction_splits` whose sum must equal the parent transaction total.

## Security Model
- First-run owner account hashed with **Argon2id** (plus optional 4–6 digit Argon2id Quick PIN).
- Server-side opaque 256-bit sessions (`user_sessions`) storing only **SHA-256 token hashes**.
- `HttpOnly`, `SameSite=Lax` cookies (`Secure` auto-enabled on HTTPS / `tailscale serve`).
- Synchronizer **CSRF token** (`X-CSRF-Token`) required on all state-changing API calls.
- Security headers include `Content-Security-Policy: default-src 'self'`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, and `Permissions-Policy: microphone=(), camera=(), geolocation=()`.
- Sensitive paths (`/data/*`, `/backups/*`, `/backend/*`, `/.env`) explicitly return `404`.
