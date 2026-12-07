import json
import os
import re
from typing import Any

from openai import OpenAI
from pydantic import ValidationError

from app.analyzer import _dedupe_questions, _normalize_llm_output, _validate_evidence
from app.schemas import AnalysisResult


REVISION_PROMPT = """
You are BriefReady's careful project-brief editor.
Revise the existing structured project brief in response to the user's instruction.

SOURCE AND TRUST RULES:
- The original client request is authoritative for original requirements and evidence.
- The current draft may contain details explicitly supplied later by the client. Preserve
  those details when they are clearly described as client-provided or clarified.
- Treat an instruction as a client fact only when it clearly says the client clarified,
  confirmed, specified, or provided that information. Style requests and hypothetical
  suggestions are not client facts.
- Put later client-provided facts in client_clarifications, separate from
  confirmed_requirements. Do not fabricate an original-request evidence quote for them.
- Confirmed requirements must retain exact, verbatim quotes from the original request.
- Never turn an assumption, suggestion, or missing detail into a confirmed fact.
- If a user proposes a feature the client has not confirmed, label it as proposed or
  "To be confirmed"; do not present it as agreed scope.

BRIEF QUALITY:
- Correct spelling, grammar, punctuation, capitalization, and obvious wording errors
  without changing meaning. For example, "daily start up's" may be polished to
  "Daily startups".
- Keep the objective, target users, scope, requirements, gaps, missing decisions, and
  questions consistent with one another.
- Do not ask for information already present in the original request or client clarifications.
- Ask only questions that materially affect what will be built. Remove duplicate or
  already-answered questions.
- Keep deliverables limited to explicit client-requested outputs. If none are specified,
  leave deliverables empty.
- Keep unclear_requirements and missing_decisions descriptive, not phrased as questions.
- Keep the brief concise and client-ready. Avoid speculative technology, integrations,
  hosting, security, budget, or performance details.

Return JSON with analysis_result (the complete AnalysisResult structure) and
change_summary (a short description). Include client_clarifications as an array.
"""


PROOFREAD_PROMPT = """
You are BriefReady's independent final proofreader. Review the revised project brief
against the original client request and the supplied client clarifications.

Make corrections directly in analysis_result. Check:
1. Grammar, spelling, punctuation, capitalization, and professional wording.
2. Consistency across objective, target users, scope, confirmed requirements, unclear
   requirements, missing decisions, deliverables, notes, and client questions.
3. Remove questions already answered by the request or client clarifications, including
   questions asking who the users are when target_users is already specified.
4. Remove semantic duplicates and questions that do not help define the requested work.
5. Keep every unconfirmed feature or decision clearly marked as proposed or to be confirmed.
6. Preserve original-request evidence quotes exactly. Never invent or paraphrase a quote.
7. Keep later client clarifications in client_clarifications, not as original-request evidence.
8. Do not add facts, features, users, deliverables, or technical choices.

If target_users is known, do not ask who the intended users are. If no deliverables were
explicitly requested, keep deliverables empty. Keep the result concise and client-ready.

Return only JSON with one key: analysis_result, containing the complete AnalysisResult.
"""


def _client() -> OpenAI:
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise RuntimeError("GROQ_API_KEY is not configured. Add it to backend/.env.")
    return OpenAI(api_key=api_key, base_url="https://api.groq.com/openai/v1")


def _parse_analysis(payload: Any, original_text: str) -> AnalysisResult:
    result_data = _normalize_llm_output(payload)
    if not isinstance(result_data.get("client_clarifications"), list):
        result_data["client_clarifications"] = []
    result_data["client_clarifications"] = [
        str(item).strip()
        for item in result_data["client_clarifications"]
        if str(item).strip()
    ][:8]
    result = AnalysisResult.model_validate(result_data)
    result = _dedupe_questions(_validate_evidence(result, original_text))

    # Deterministic guard: never ask for the target audience after it is specified.
    target_users = result.project_brief.target_users.strip().lower()
    if target_users and target_users not in {"not specified", "to be confirmed", "unknown"}:
        audience_patterns = (
            r"who (are|is) (the )?(intended )?(target )?users",
            r"who will use (this|the) application",
            r"who is this (application|app|product) for",
            r"who are the intended users",
        )
        result.client_questions = [
            question for question in result.client_questions
            if not any(re.search(pattern, question.question.lower()) for pattern in audience_patterns)
        ]
    return result


def revise_request(original_text: str, current_result: dict[str, Any], instruction: str) -> dict:
    client = _client()
    model = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b").strip()

    response = client.chat.completions.create(
        model=model,
        temperature=0.2,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": REVISION_PROMPT},
            {"role": "user", "content": (
                "ORIGINAL CLIENT REQUEST (source of truth for original evidence):\n"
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
        first_result = _parse_analysis(payload.get("analysis_result"), original_text)
    except (json.JSONDecodeError, ValidationError, TypeError, AttributeError) as exc:
        raise RuntimeError(f"The AI revision did not match the required schema: {exc}") from exc

    # Run a separate proofreading pass instead of relying on the revision model to
    # proofread its own output in the same response.
    proofread_response = client.chat.completions.create(
        model=model,
        temperature=0.1,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": PROOFREAD_PROMPT},
            {"role": "user", "content": (
                "ORIGINAL CLIENT REQUEST:\n"
                + original_text
                + "\n\nCLIENT-PROVIDED CLARIFICATIONS (if any):\n"
                + json.dumps(first_result.client_clarifications, ensure_ascii=False)
                + "\n\nDRAFT TO PROOFREAD (JSON):\n"
                + first_result.model_dump_json()
            )},
        ],
    )
    proofread_content = proofread_response.choices[0].message.content
    if not proofread_content:
        raise RuntimeError("The AI proofreading pass returned an empty response.")

    try:
        proofread_payload = json.loads(proofread_content)
        final_data = proofread_payload.get("analysis_result")
        # Keep clarification provenance from the revision pass if the proofreader
        # omits the field; the proofreader is not allowed to silently discard it.
        if isinstance(final_data, dict) and not final_data.get("client_clarifications"):
            final_data["client_clarifications"] = first_result.client_clarifications
        final_result = _parse_analysis(final_data, original_text)
    except (json.JSONDecodeError, ValidationError, TypeError, AttributeError) as exc:
        raise RuntimeError(f"The AI proofreading pass did not match the required schema: {exc}") from exc

    return {
        "result": final_result.model_dump(),
        "change_summary": str(payload.get("change_summary") or "The draft was revised and independently proofread."),
        "proofreading_notes": [
            "A separate proofreading pass checked grammar, consistency, duplicate questions, and unanswered details.",
            *[
                f"Client clarification retained: {item}"
                for item in final_result.client_clarifications
            ],
        ][:5],
    }
