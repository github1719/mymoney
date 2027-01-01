# Cloud Deployment Guide (Supabase + Render + Vercel)

MyMoney supports both **local-first Windows mode** (SQLite + offline Whisper) and **cloud deployment** (Supabase PostgreSQL + Render FastAPI + Vercel React PWA).

> **Privacy note:** Deploying to Supabase/Render/Vercel stores your financial records in your Supabase cloud Postgres database rather than only on your laptop.

---

## 1. Supabase (PostgreSQL Database)
1. Create a new project in [Supabase](https://supabase.com/dashboard).
2. Click **Connect** (top bar) → **Connection String** → choose **Session pooler** (IPv4-compatible, port `5432`, user `postgres.<project-ref>`).
3. Copy the URI and replace `[YOUR-PASSWORD]` with your database password:
   ```text
   postgresql://postgres.<project-ref>:<YOUR-PASSWORD>@aws-0-<region>.pooler.supabase.com:5432/postgres
   ```

---

## 2. Render (FastAPI Backend)
1. Go to [Render Dashboard](https://dashboard.render.com/) → **New +** → **Blueprint** (or **Web Service** connected to your GitHub repo `MyMoney`).
2. Render automatically detects `render.yaml` (`rootDir: backend`, `requirements-cloud.txt`, `alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT`).
   - *Note:* `VOICE_ENABLED=false` on Render Free tier so it stays well within the 512 MB RAM limit.
3. Set these two Environment Variables in Render:
   - `DATABASE_URL` = your Supabase Session Pooler URI from Step 1
   - `ALLOWED_ORIGINS` = `https://<your-vercel-app>.vercel.app` *(update right after Step 3)*

---

## 3. Vercel (React PWA Frontend)
1. Go to [Vercel Dashboard](https://vercel.com/new) → import your GitHub repo.
2. Set **Root Directory** to `frontend` (Framework Preset: **Vite**).
3. **Recommended for iPhone Safari (Same-Origin Cookies):**
   Instead of cross-origin cookies (which iPhone Safari ITP can block), add your Render URL to `frontend/vercel.json` **before** `/((?!api/).*)`:
   ```json
   {
     "rewrites": [
       { "source": "/api/:path*", "destination": "https://<your-render-service>.onrender.com/api/:path*" },
       { "source": "/((?!api/).*)", "destination": "/index.html" }
     ]
   }
   ```
   Leave `VITE_API_BASE_URL` empty when using this proxy rewrite, and push to GitHub (Vercel auto-redeploys).
4. **Alternative (without `vercel.json` proxy):**
   Set Vercel Environment Variable `VITE_API_BASE_URL=https://<your-render-service>.onrender.com` and ensure Render has `COOKIE_SAMESITE=none`, `COOKIE_SECURE=true`, and `ALLOWED_ORIGINS=https://<your-vercel-app>.vercel.app`.

---

## Free-Tier Notes
- **Render Free** sleeps after 15 min of inactivity (first request takes ~30–60s to wake up).
- **Supabase Free** pauses after 7 days of inactivity (resume from Supabase dashboard).
- **First visit:** Open your Vercel URL and complete the one-time **Create Local Account** setup — it writes directly to your Supabase Postgres database.
