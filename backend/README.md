# BriefReady Backend

FastAPI service for analysing vague client project requests.

## Setup (Windows PowerShell)

From the repository root:

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Add your API key to `.env`:

```env
OPENAI_API_KEY=your_api_key_here
OPENAI_MODEL=gpt-4o-mini
```

Keep `.env` private. Never commit API keys.

## Run

From the `backend` directory:

```powershell
uvicorn app.main:app --reload
```

- Health check: http://127.0.0.1:8000/health
- Interactive API docs: http://127.0.0.1:8000/docs

## Endpoint

`POST /api/analyze`

Request body:

```json
{
  "request_text": "I need a modern website for my bakery where customers can see products and contact us."
}
```

The response separates confirmed requirements, unclear phrases, missing decisions,
deliverables, and client questions. Confirmed requirements must include exact quotes
from the original request; server-side validation demotes unverified claims.

The API requires an OpenAI API key for analysis. The health endpoint works without one.
