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

Add your Groq API key to `.env`:

```env
GROQ_API_KEY=your_groq_api_key_here
GROQ_MODEL=openai/gpt-oss-120b
```

Create a key from the Groq Console: https://console.groq.com/keys

Keep `.env` private. Never commit API keys.

The default model is `openai/gpt-oss-120b`, Groq's recommended production replacement
for the deprecated `llama-3.3-70b-versatile` model. If you set `GROQ_MODEL` explicitly
in your local `.env`, update it to the new model ID as well.

The backend uses Groq's OpenAI-compatible API endpoint, so the existing `openai`
Python SDK dependency is used as the client library. No separate Groq SDK is needed.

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

The API requires a Groq API key for analysis. The health endpoint works without one.
