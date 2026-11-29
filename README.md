# ElderShield Voice

Multilingual, voice-first elderly safety and family assistance platform designed to help seniors living alone communicate with their family members through simple voice interactions.

> **Project Status:** Initial Technical Foundation. Core architecture, frontend shell, FastAPI backend, SQLite/optional Supabase database layer, Docker Compose setup, and GitHub Actions CI are established. Business features listed under *Main Planned Features* are slated for future development.

---

## 1. Project Overview

ElderShield Voice bridges the communication and safety gap for elderly individuals aged 65+ living independently and their family caregivers. The platform prioritizes accessibility, high-contrast UI, large touch targets, and regional language support (**Telugu**, **Hindi**, **Tamil**, with **English** fallback).

## 2. Project Objectives

- Provide a zero-secret, hackathon-ready full-stack foundation that starts immediately in Demo Mode.
- Support regional Indian languages (Telugu, Hindi, Tamil) alongside English fallback.
- Ensure reliable local persistence via SQLite with optional Supabase PostgreSQL integration.
- Enable one-command containerized execution with Docker Compose and automated CI validation via GitHub Actions.
- Support independent cloud deployment for frontend (Vercel) and backend (Render).

## 3. Main Planned Features

*(Planned for future milestones — not yet implemented in this initial foundation)*

- Voice-based SOS
- Emergency contact escalation
- Medicine reminders
- Daily safety check-ins
- Family monitoring dashboard
- Incident timeline
- Demo SOS simulation

## 4. Technology Stack

- **Frontend:** React, Vite, JavaScript, Tailwind CSS v4, React Router, Axios
- **Backend:** Python 3.11+, FastAPI, Uvicorn, Pydantic, SQLAlchemy
- **Database:** SQLite (default local/demo), Supabase PostgreSQL (optional)
- **DevOps & Hosting:** Docker, Docker Compose, Nginx, GitHub Actions, Vercel (future frontend), Render (future backend)

## 5. Repository Structure

```text
eldershield-voice/
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── assets/
│   │   ├── components/
│   │   ├── context/
│   │   ├── hooks/
│   │   ├── layouts/
│   │   ├── pages/
│   │   ├── services/
│   │   ├── utils/
│   │   ├── App.jsx
│   │   ├── index.css
│   │   └── main.jsx
│   ├── Dockerfile
│   ├── nginx.conf
│   ├── .dockerignore
│   ├── package.json
│   ├── package-lock.json
│   └── vite.config.js
├── backend/
│   ├── app/
│   │   ├── core/
│   │   ├── database/
│   │   ├── models/
│   │   ├── routers/
│   │   ├── schemas/
│   │   ├── services/
│   │   ├── config.py
│   │   └── main.py
│   ├── tests/
│   │   └── test_health.py
│   ├── Dockerfile
│   ├── .dockerignore
│   └── requirements.txt
├── database/
│   ├── schema.sql
│   └── seed.sql
├── docs/
│   ├── architecture.md
│   └── deployment.md
├── .github/
│   └── workflows/
│       └── ci.yml
├── docker-compose.yml
├── .env.example
├── .gitignore
└── README.md
```

## 6. Prerequisites

- **Node.js** 20+ and **npm**
- **Python** 3.11+ and **pip**
- **Docker** and **Docker Compose** (for containerized setup)
- **Git**

## 7. Local Frontend Setup

```bash
cd frontend
npm install
npm run dev
```

- Runs on `http://localhost:5173`.
- Vite proxies `/api/*` requests to `http://localhost:8000`.
- Production build: `npm run build` (outputs to `frontend/dist`).

## 8. Local Backend Setup

```bash
cd backend
python -m venv .venv
# On Windows PowerShell: .venv\Scripts\Activate.ps1
# On macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1
```

- Runs on `http://localhost:8000` (run with a single worker `--workers 1` because the background scheduler and SSE event bus are in-process).
- Run backend tests:

```bash
cd backend
pytest -v
```

## 9. Docker Compose Setup

No `.env` file or API keys are required. From the repository root:

```bash
docker compose up --build
```

- **Frontend (React via Nginx):** `http://localhost:3000`
- **Backend Health via Nginx Proxy:** `http://localhost:3000/api/health`
- **SQLite Persistence:** Stored in the named Docker volume `eldershield_sqlite_data` mounted at `/app/data`.

## 10. Database Configuration

- **Default:** SQLite (`./data/eldershield.db` locally, `/app/data/eldershield.db` in Docker). Tables and sample demo records are initialized automatically on startup.
- **Optional PostgreSQL / Supabase:** Controlled by `DATABASE_MODE=auto` and `DATABASE_URL`.
  - If `DATABASE_URL` is empty or omitted, SQLite is used.
  - If `DATABASE_URL` is provided and reachable, PostgreSQL is used.
  - If `DATABASE_URL` is unreachable during startup, the backend logs a warning and falls back to SQLite automatically.
- Reference SQL files are located in `database/schema.sql` and `database/seed.sql`.

## 11. Demo Mode Explanation

By default, `APP_ENV=demo` and `DATABASE_MODE=auto`. The application starts cleanly without `.env` files, OpenAI/Gemini keys, Twilio credentials, or Supabase keys. The UI displays a **Demo Mode** badge and fetches runtime status from `/api/config/status` without exposing any secrets.

## 12. Environment Variable Reference

See `.env.example` for all supported variables:

| Variable | Default | Description |
| :--- | :--- | :--- |
| `APP_ENV` | `demo` | Application mode (`demo` or `production`) |
| `DEBUG` | `false` | Enable debug mode |
| `DATABASE_MODE` | `auto` | `auto`, `sqlite`, or `postgresql` |
| `DATABASE_URL` | *(empty)* | Optional PostgreSQL/Supabase connection string (backend only) |
| `SQLITE_PATH` | `./data/eldershield.db` | Local SQLite database file path |
| `CORS_ORIGINS` | `http://localhost:3000,http://localhost:5173` | Comma-separated allowed frontend origins |
| `VITE_API_URL` | *(empty)* | Frontend backend URL (empty uses Vite/Nginx `/api` proxy) |
| `OPENAI_API_KEY` | *(empty)* | Optional future integration |
| `GEMINI_API_KEY` | *(empty)* | Optional future integration |
| `SUPABASE_URL` | *(empty)* | Optional future integration |
| `SUPABASE_ANON_KEY` | *(empty)* | Optional future integration |
| `TWILIO_ACCOUNT_SID` | *(empty)* | Optional future integration |

## 13. API Endpoints

- `GET /` — Application welcome response and API metadata
- `GET /api/health` — Returns `{"status": "healthy", "application": "ElderShield Voice"}`
- `GET /api/config/status` — Returns sanitized runtime mode, active database mode, demo record count, and boolean integration flags (never returns secrets)

## 14. Swagger Documentation

Interactive OpenAPI/Swagger documentation is available when the backend is running:

- Local backend: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

## 15. GitHub Actions Workflow

`.github/workflows/ci.yml` defines the **ElderShield Voice CI** workflow (triggered on push to `main`, PRs to `main`, and manual dispatch) with three jobs:

1. **FRONTEND BUILD:** Node 20, `npm ci`, `npm run build`
2. **BACKEND VALIDATION:** Python 3.11, install requirements + `pytest`, `python -m compileall`, `pytest -v`
3. **DOCKER VALIDATION:** `docker compose config -q` and `docker compose build`

No GitHub secrets or external API keys are required.

## 16. Future Vercel Deployment

Deploy `frontend/` as a Vite project on Vercel and set `VITE_API_URL` to your deployed Render backend URL. See [docs/deployment.md](docs/deployment.md).

## 17. Future Render Deployment

Deploy `backend/` as a Python Web Service on Render (`pip install -r requirements.txt` and `uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1`; single worker required because the background scheduler and SSE bus run in-process). See [docs/deployment.md](docs/deployment.md).

## 18. Supabase Optional Setup

Set `DATABASE_MODE=auto` and `DATABASE_URL=<postgres-connection-string>` in Render backend environment variables. Never place database credentials in frontend environment variables. See [docs/deployment.md](docs/deployment.md).

## 19. Troubleshooting

- **Docker Compose fails to start:** Ensure Docker Desktop / Docker daemon is running, then run `docker compose up --build`.
- **Frontend shows "Frontend Preview Mode":** Verify the backend is running on port `8000` (local dev) or that Nginx can reach `backend:8000` (Docker).
- **CORS errors in browser:** Add your frontend origin to `CORS_ORIGINS` on the backend.
