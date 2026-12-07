# BriefReady Frontend

React + Vite interface for the BriefReady FastAPI backend.

## Requirements

- Node.js 18+
- The BriefReady backend running on port 8000

## Run locally (Windows PowerShell)

From the repository root:

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:5173.

Vite proxies `/api` and `/health` to `http://127.0.0.1:8000` during local development.

## Backend

In a second terminal:

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload
```

Add a valid `GROQ_API_KEY` to `backend/.env` before analysing requests.

## Production API URL

Set `VITE_API_URL` to the deployed FastAPI base URL when building the frontend, for example:

```env
VITE_API_URL=https://your-backend.example.com
```

The API must allow the deployed frontend origin through CORS.
