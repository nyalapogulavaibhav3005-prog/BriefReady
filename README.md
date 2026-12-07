# BriefReady

**Turn vague project requests into clear, evidence-backed project briefs.**

BriefReady helps freelancers, developers, agencies, and startup teams clarify client expectations before work begins.

## The problem

Project requests often contain vague wording, incomplete requirements, and unstated decisions. This can lead to miscommunication, delays, and scope confusion.

## What BriefReady does

A user pastes a project request. BriefReady analyses it and produces:
- **Confirmed requirements** — directly supported by the client's wording, with the original text quoted.
- **Unclear requirements** — vague phrases that need clarification.
- **Missing decisions** — important details that have not been specified.
- **Draft project brief** — a structured, editable summary.
- **Deliverables** — only outputs explicitly requested by the client.
- **Client questions** — prioritised questions to resolve ambiguity.

Users can review, edit, and copy the generated result.

## Core product principle

**Never disguise an assumption as a client requirement.**

A requirement must not be marked as confirmed unless its supporting evidence exists in the user's input.

## Technology

- **Frontend:** React, Vite, CSS, Lucide icons
- **Backend:** Python, FastAPI, Pydantic
- **AI:** Groq API using the OpenAI-compatible Python SDK
- **Validation:** Schema validation and exact evidence checks
- **Deployment target:** Vercel (frontend) and Render (backend)

## Run locally (Windows PowerShell)

### 1. Start the backend

Open a terminal at the repository root:

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Add your Groq key to `backend/.env`:

```env
GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=openai/gpt-oss-120b
```

Start the API:

```powershell
uvicorn app.main:app --reload
```

Backend health check: http://127.0.0.1:8000/health

### 2. Start the frontend

Open a **second terminal** at the repository root:

```powershell
cd frontend
npm install
npm run dev
```

Open the app at http://localhost:5173.

Vite proxies API requests to the local FastAPI server. Keep both terminals running while using BriefReady.

## API

`POST /api/analyze`

```json
{
  "request_text": "Build an agentic web application for data analysis"
}
```

The response separates confirmed requirements, unclear phrases, missing decisions, deliverables, and client questions. The backend checks confirmed evidence against the original request.

## Production configuration

Set `VITE_API_URL` to the deployed FastAPI base URL when building the frontend. The backend must allow the deployed frontend origin through CORS.

## MVP workflow

**Input → Analysis → Evidence-backed results → Edit → Copy**

Authentication, team collaboration, integrations, cost estimation, and contract generation are outside the initial MVP.

## Team

- **Sai Vaibhav:** Python backend, AI integration, requirement extraction, and validation.
- **Anushka Nimbalkar:** UI/UX and frontend implementation, informed by freelance UI/UX experience with startups.
