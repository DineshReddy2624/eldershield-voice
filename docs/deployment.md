# Deployment Guide — ElderShield Voice

This guide explains how to deploy the **same GitHub repository** (`https://github.com/DineshReddy2624/eldershield-voice`) independently to **Render** (Backend) and **Vercel** (Frontend), with optional **Supabase PostgreSQL**.

Deploy the **Backend first**, then deploy the **Frontend** so you have the backend URL ready for `VITE_API_URL`.

---

## 1. Backend Deployment (Render)

1. Log in to [Render](https://render.com/) and create a new **Web Service**.
2. Connect the GitHub repository:
   - **Repository:** `https://github.com/DineshReddy2624/eldershield-voice`
   - **Branch:** `main`
3. Configure service settings:
   - **Root Directory:** `backend`
   - **Runtime:** Python 3.11+
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
4. Configure Environment Variables on Render:
   - `APP_ENV=demo`
   - `DATABASE_MODE=auto`
   - `CORS_ORIGINS=https://your-vercel-app.vercel.app` (update this once your Vercel domain is created)
   - *(Optional)* `DATABASE_URL=postgresql://postgres:<password>@<host>:5432/postgres` (only if using Supabase PostgreSQL; if omitted, SQLite is used automatically)
5. Deploy and verify:
   - `https://<your-render-service>.onrender.com/api/health`
   - `https://<your-render-service>.onrender.com/docs`

---

## 2. Frontend Deployment (Vercel)

1. Log in to [Vercel](https://vercel.com/) and click **Add New → Project**.
2. Import the same GitHub repository:
   - **Repository:** `https://github.com/DineshReddy2624/eldershield-voice`
   - **Branch:** `main`
3. Configure project settings:
   - **Root Directory:** `frontend`
   - **Framework Preset:** `Vite`
   - **Build Command:** `npm run build`
   - **Output Directory:** `dist`
4. Configure Environment Variables on Vercel:
   - `VITE_API_URL=https://<your-render-service>.onrender.com`
5. Deploy and note your Vercel production URL (e.g., `https://eldershield-voice.vercel.app`).

---

## 3. Connecting Frontend & Backend (CORS)

1. Copy your deployed Vercel URL.
2. In Render → **Environment**, set `CORS_ORIGINS` to your Vercel URL (comma-separated if you have multiple domains):
   ```text
   CORS_ORIGINS=https://eldershield-voice.vercel.app
   ```
3. Redeploy or restart the Render service so CORS headers allow requests from Vercel.
4. Never put database credentials or privileged API keys in Vercel (`VITE_*`) environment variables.

---

## 4. Optional Supabase PostgreSQL Setup

By default, ElderShield Voice runs with **SQLite** and requires no external database. To connect Supabase PostgreSQL later:

1. Create a Supabase project and copy the PostgreSQL connection string (Transaction/Session pooler or direct connection).
2. In Render environment variables, set:
   - `DATABASE_MODE=auto` (or `postgresql`)
   - `DATABASE_URL=<your-supabase-postgres-connection-string>`
3. Keep `DATABASE_URL` strictly on the backend (Render). Never expose it to `frontend/` or `VITE_*`.
4. If Supabase is temporarily unreachable, `DATABASE_MODE=auto` automatically falls back to SQLite and logs a warning.
