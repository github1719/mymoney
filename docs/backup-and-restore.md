# Backup & Restore Guide

## Available Exports (Settings → Backup & Restore)
1. **Full JSON Backup:** Complete portable dump of all settings, categories, aliases, accounts, credit cards, transactions, splits, investments, budgets, recurring rules, assets, liabilities, and net worth snapshots.
2. **Password-Encrypted JSON Backup:** Uses **AES-256-GCM** authenticated encryption with a **scrypt** key derivation function (`N=32768, r=8, p=1`). Keep your backup password safe — encrypted backups cannot be recovered without it.
3. **CSV Export:** Spreadsheet-friendly UTF-8 export of all transactions.
4. **Monthly PDF Report:** Printable A4 financial summary generated locally with `reportlab`.
5. **Direct SQLite Backup (CLI):** Run `scripts\backup.bat` anytime to snapshot `data\mymoney.db` safely using SQLite's online backup API.

## Restoring Safely
1. Go to **Settings → Backup & Restore**.
2. Choose your `.json` or `.enc.json` backup file (and enter the password if encrypted).
3. Click **Validate** first to check format version, schema version, record count, and duplicate transaction IDs without modifying your database.
4. Click **Restore Backup** and confirm. MyMoney **automatically creates a pre-restore safety snapshot** in `backups/` before replacing any rows, and rolls back atomically if an error occurs.
