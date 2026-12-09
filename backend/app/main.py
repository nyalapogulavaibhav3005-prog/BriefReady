import logging

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.analyzer import analyze_request
from app.reviser import proofread_revision, revise_draft, revise_request, validate_clarification_answers
from app.schemas import AnalysisResult, AnalyzeRequest, AnswerValidationRequest, ProofreadRequest, RevisionRequest


logger = logging.getLogger("briefready.api")

app = FastAPI(
    title="BriefReady API",
    description="Turn vague project requests into evidence-backed project briefs.",
    version="0.1.1",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health_check():
    return {"status": "ok", "service": "BriefReady API"}


@app.post("/api/validate-answers")
def validate_answers(payload: AnswerValidationRequest):
    try:
        return validate_clarification_answers(
            payload.request_text.strip(),
            payload.current_result,
            [item.model_dump() for item in payload.answers],
        )
    except RuntimeError as exc:
        message = str(exc)
        if "GROQ_API_KEY" in message:
            raise HTTPException(status_code=503, detail=message) from exc
        logger.exception("BriefReady answer validation failed: %s", message)
        raise HTTPException(status_code=502, detail="Could not validate the client answers. Please retry; no rejected answer was applied.") from exc
    except Exception as exc:
        logger.exception("Unexpected error while validating client answers")
        raise HTTPException(status_code=502, detail="Could not validate the client answers. No answers were applied.") from exc


@app.post("/api/revise")
def revise(payload: RevisionRequest):
    try:
        return revise_request(
            payload.request_text.strip(),
            payload.current_result,
            payload.edit_instruction.strip(),
        )
    except RuntimeError as exc:
        message = str(exc)
        if "GROQ_API_KEY" in message:
            raise HTTPException(status_code=503, detail=message) from exc
        logger.exception("BriefReady revision failed: %s", message)
        raise HTTPException(status_code=502, detail="The AI could not revise this draft. Please retry; your current brief is unchanged.") from exc
    except Exception as exc:
        logger.exception("Unexpected error while revising the brief")
        raise HTTPException(status_code=502, detail="The AI could not revise this draft. Check backend logs and try again.") from exc


@app.post("/api/analyze", response_model=AnalysisResult)
def analyze(payload: AnalyzeRequest):
    try:
        return analyze_request(payload.request_text.strip())
    except RuntimeError as exc:
        message = str(exc)
        # The provider configuration is Groq; checking the old OpenAI variable
        # caused missing-key errors to be incorrectly reported as HTTP 502.
        if "GROQ_API_KEY" in message:
            raise HTTPException(status_code=503, detail=message) from exc
        logger.exception("BriefReady analysis failed: %s", message)
        raise HTTPException(status_code=502, detail="The AI analysis could not be completed. Please retry or check backend logs.") from exc
    except Exception as exc:
        # Keep provider diagnostics in the backend terminal without exposing
        # credentials or internal stack traces to the browser.
        logger.exception("Unexpected error while calling the Groq analysis provider")
        status_code = 502
        detail = "Groq could not complete the analysis. Check the backend terminal logs for the exact provider error."
        try:
            from openai import APIConnectionError, APITimeoutError, AuthenticationError, RateLimitError

            if isinstance(exc, AuthenticationError):
                status_code = 502
                detail = "Groq rejected the API key. Verify GROQ_API_KEY in backend/.env and restart the backend."
            elif isinstance(exc, RateLimitError):
                status_code = 429
                detail = "Groq rate limit or quota reached. Wait and try again, or check your Groq account limits."
            elif isinstance(exc, (APIConnectionError, APITimeoutError)):
                status_code = 504
                detail = "Could not reach Groq before the request timed out. Check your connection and retry."
        except ImportError:
            pass
        raise HTTPException(status_code=status_code, detail=detail) from exc


@app.post("/api/revise-draft")
def revise_draft_endpoint(payload: RevisionRequest):
    """Return the validated revised draft before the independent proofread pass."""
    try:
        return revise_draft(
            payload.request_text.strip(),
            payload.current_result,
            payload.edit_instruction.strip(),
        )
    except RuntimeError as exc:
        message = str(exc)
        if "GROQ_API_KEY" in message:
            raise HTTPException(status_code=503, detail=message) from exc
        logger.exception("BriefReady draft revision failed: %s", message)
        raise HTTPException(status_code=502, detail="The AI could not revise this draft. Please retry; your current brief is unchanged.") from exc
    except Exception as exc:
        logger.exception("Unexpected error while revising the brief")
        raise HTTPException(status_code=502, detail="The AI could not revise this draft. Check backend logs and try again.") from exc


@app.post("/api/proofread")
def proofread_endpoint(payload: ProofreadRequest):
    """Run the proofreading pass as a separate, observable API stage."""
    try:
        return proofread_revision(payload.request_text.strip(), payload.revised_result)
    except RuntimeError as exc:
        message = str(exc)
        if "GROQ_API_KEY" in message:
            raise HTTPException(status_code=503, detail=message) from exc
        logger.exception("BriefReady proofreading failed: %s", message)
        raise HTTPException(status_code=502, detail="The proofreading pass failed. The revised draft is still available for review.") from exc
    except Exception as exc:
        logger.exception("Unexpected error while proofreading the brief")
        raise HTTPException(status_code=502, detail="The proofreading pass could not be completed. The revised draft can still be reviewed.") from exc
