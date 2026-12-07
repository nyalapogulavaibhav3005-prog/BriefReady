import json
import os
from typing import Any

from openai import OpenAI
from pydantic import ValidationError

from app.analyzer import _dedupe_questions, _normalize_llm_output, _validate_evidence
from app.schemas import AnalysisResult


REVISION_PROMPT = """
You are BriefReady's careful project-brief editor.
Revise the existing structured project brief in response to the user's edit instruction.

Rules:
- Treat the original client request as the source of truth. The user's edit instruction tells
  you how to edit the document; it does not authorize inventing client requirements.
- Preserve every confirmed requirement unless the original request supports a correction.
- Never turn an assumption, suggestion, or missing detail into a confirmed fact.
- Keep unknown information explicitly marked "To be confirmed" or "Not specified".
- Incorporate the user's requested wording, organization, clarity, and emphasis wherever safe.
- If the user asks to add a detail that the client never supplied, include it as a clearly
  labelled proposed item or mark it "To be confirmed"; do not present it as agreed scope.
- Keep exact evidence quotes unchanged and verbatim from the original request.
- Keep questions concise and non-duplicative. Keep deliverables limited to explicitly requested outputs.
- Return a JSON object with: analysis_result (the complete AnalysisResult structure),
  change_summary (a short description of edits made), proofreading_notes (an array of
  important points the user should verify). proofreading_notes should call out unresolved
  assumptions or client decisions, not generic advice.
"""


def revise_request(original_text: str, current_result: dict[str, Any], instruction: str) -> dict:
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise RuntimeError("GROQ_API_KEY is not configured. Add it to backend/.env.")

    client = OpenAI(api_key=api_key, base_url="https://api.groq.com/openai/v1")
    model = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b").strip()
    response = client.chat.completions.create(
        model=model,
        temperature=0.2,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": REVISION_PROMPT},
            {"role": "user", "content": (
                "ORIGINAL CLIENT REQUEST (source of truth):\n"
                + original_text
                + "\n\nCURRENT DRAFT (JSON):\n"
                + json.dumps(current_result, ensure_ascii=False)
                + "\n\nUSER'S EDIT INSTRUCTION:\n"
                + instruction
            )},
        ],
    )
    content = response.choices[0].message.content
    if not content:
        raise RuntimeError("The AI provider returned an empty revision.")
    try:
        payload = json.loads(content)
        result_data = _normalize_llm_output(payload.get("analysis_result"))
        result = AnalysisResult.model_validate(result_data)
        result = _dedupe_questions(_validate_evidence(result, original_text))
    except (json.JSONDecodeError, ValidationError, TypeError, AttributeError) as exc:
        raise RuntimeError(f"The AI revision did not match the required schema: {exc}") from exc

    return {
        "result": result.model_dump(),
        "change_summary": str(payload.get("change_summary") or "The draft was revised based on your instruction."),
        "proofreading_notes": [str(note) for note in (payload.get("proofreading_notes") or [])][:5],
    }
