# ElderShield Voice Architecture

## Overview

ElderShield Voice uses a modular monorepo architecture designed for independent local development, containerized execution via Docker Compose, and decoupled cloud deployment (Vercel for frontend, Render for backend, optional Supabase PostgreSQL for database).

## Components

1. **Frontend (`frontend/`)**
   - Built with React, Vite, JavaScript, Tailwind CSS v4, React Router, and Axios.
   - Communicates with the backend through `src/services/api.js` using `VITE_API_URL` (empty in local dev/Docker so `/api/*` routes through Vite proxy or Nginx).
   - Provides accessible, high-contrast views for Elder Home (`/elder`), Family Dashboard placeholder (`/family`), and Welcome/Language selection (`/`).

2. **Backend (`backend/`)**
   - Built with Python 3.11+, FastAPI, Uvicorn, Pydantic, and SQLAlchemy.
   - Modular layout under `app/`: `routers/`, `services/`, `database/`, `models/`, `schemas/`, `core/`, `config.py`, and `main.py`.
   - Exposes `GET /`, `GET /api/health`, `GET /api/config/status`, and Swagger UI at `/docs`.

3. **Database Layer (`backend/app/database/session.py` & `database/`)**
   - Defaults to local SQLite (`./data/eldershield.db` locally or `/app/data/eldershield.db` in Docker).
   - Supports optional Supabase PostgreSQL when `DATABASE_URL` is configured and `DATABASE_MODE` is `auto` or `postgresql`.
   - Automatically falls back to SQLite with a warning log if PostgreSQL is unreachable at startup.

4. **Reverse Proxy & Containers (`docker-compose.yml`, `frontend/nginx.conf`)**
   - Nginx serves the built React static bundle on port `80` (mapped to host `3000`), handles React Router SPA fallback, and proxies `/api/` requests to `http://backend:8000`.
   - Backend container runs Uvicorn on `0.0.0.0:${PORT:-8000}` with a named Docker volume (`eldershield_sqlite_data`) for SQLite persistence.
