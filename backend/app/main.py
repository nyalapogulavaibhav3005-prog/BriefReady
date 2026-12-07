from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.analyzer import analyze_request
from app.schemas import AnalysisResult, AnalyzeRequest


app = FastAPI(
    title="BriefReady API",
    description="Turn vague project requests into evidence-backed project briefs.",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health_check():
    return {"status": "ok", "service": "BriefReady API"}


@app.post("/api/analyze", response_model=AnalysisResult)
def analyze(payload: AnalyzeRequest):
    try:
        return analyze_request(payload.request_text.strip())
    except RuntimeError as exc:
        message = str(exc)
        status_code = 503 if "OPENAI_API_KEY" in message else 502
        raise HTTPException(status_code=status_code, detail=message) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail="The analysis provider could not complete the request. Please try again.",
        ) from exc
