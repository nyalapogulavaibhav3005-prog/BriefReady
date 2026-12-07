import ast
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


def _extract_analysis_payload(response_payload: Any, stage: str) -> dict:
    """Accept the wrapped response format or a direct AnalysisResult object."""
    if not isinstance(response_payload, dict):
        raise RuntimeError(
            f"The AI {stage} response must be a JSON object, but received "
            f"{type(response_payload).__name__}."
        )

    nested = response_payload.get("analysis_result")
    if isinstance(nested, dict):
        return nested

    # Some model responses omit the wrapper and return the AnalysisResult directly.
    if isinstance(response_payload.get("project_brief"), dict):
        return response_payload

    raise RuntimeError(
        f"The AI {stage} response did not contain a valid analysis_result object."
    )


def _parse_analysis(payload: Any, original_text: str) -> AnalysisResult:
    result_data = _normalize_llm_output(payload)
    if not isinstance(result_data.get("client_clarifications"), list):
        result_data["client_clarifications"] = []
    normalized_clarifications = []
    for item in result_data["client_clarifications"]:
        if isinstance(item, str):
            candidate = item.strip()
            # Older revisions sometimes stored Python dictionary representations as strings.
            if candidate.startswith("{") and candidate.endswith("}"):
                try:
                    parsed = ast.literal_eval(candidate)
                    if isinstance(parsed, dict):
                        item = parsed
                except (ValueError, SyntaxError):
                    pass
        if isinstance(item, dict):
            question = str(item.get("question") or item.get("prompt") or "").strip()
            answer = str(item.get("answer") or item.get("response") or "").strip()
            text = f"**{question}** — {answer}" if question and answer else answer or question
        else:
            text = str(item).strip()
        if text:
            normalized_clarifications.append(text)
    result_data["client_clarifications"] = normalized_clarifications[:8]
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


class ClarificationValidationError(ValueError):
    """Raised when one or more submitted client answers are not usable."""


def _validate_clarification_answers(
    client: OpenAI,
    model: str,
    original_text: str,
    current_result: dict[str, Any],
    instruction: str,
) -> None:
    """Reject empty-in-meaning, irrelevant, or non-responsive answers before revision."""
    validation_prompt = """
You are BriefReady's strict clarification-answer validator.
Evaluate each submitted answer against the exact client question it answers.

Reject an answer when it is:
- Nonsense, random characters, gibberish, or an unintelligible phrase.
- Unrelated to the question or does not answer what was asked.
- A generic filler/non-answer such as "anything", "whatever", "abc", "test",
  "blah", "idk", "I don't know", "not sure", or "no idea".
- Too vague to use as a client clarification.
- A bare "yes"/"no" when the question is not a yes/no question.

Do NOT reject a concise but meaningful answer. Context matters:
- "No preference" is valid for a question asking about preferences.
- "No payment gateway preference" is valid for a gateway preference question.
- "UPI and credit cards" is valid for a payment-method question.
- "No" is valid when it directly answers a yes/no question.
- A clear answer can be short; do not demand unnecessary detail.

If the client genuinely does not know, that is not a resolved clarification.
Reject it and tell the user to leave the answer blank so the question stays open.
Do not guess what the client meant and do not revise the brief.

Return ONLY JSON in this exact shape:
{"rejected_answers":[{"question":"the original question","answer":"the submitted answer","reason":"brief, actionable explanation"}]}
Return an empty array only if every submitted answer is relevant and meaningful.
"""
    response = client.chat.completions.create(
        model=model,
        temperature=0,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": validation_prompt},
            {"role": "user", "content": (
                "ORIGINAL CLIENT REQUEST:\\n" + original_text
                + "\\n\\nCURRENT OPEN CLIENT QUESTIONS:\\n"
                + json.dumps(current_result.get("client_questions", []), ensure_ascii=False)
                + "\\n\\nSUBMITTED ANSWERS AND REVISION INSTRUCTION:\\n"
                + instruction
            )},
        ],
    )
    content = response.choices[0].message.content
    if not content:
        raise RuntimeError("The answer-validation step returned an empty response.")
    try:
        validation = json.loads(content)
    except json.JSONDecodeError as exc:
        raise RuntimeError("BriefReady could not validate the submitted answers. Please retry.") from exc
    if not isinstance(validation, dict) or not isinstance(validation.get("rejected_answers"), list):
        raise RuntimeError("BriefReady received an invalid answer-validation response. Please retry.")
    rejected = validation["rejected_answers"]
    if rejected:
        messages = []
        for item in rejected:
            if not isinstance(item, dict):
                messages.append("One or more answers could not be validated.")
                continue
            question = str(item.get("question") or "Client question").strip()
            reason = str(item.get("reason") or "This answer does not clearly answer the question.").strip()
            messages.append(f"{question}: {reason}")
        raise ClarificationValidationError(
            "Some answers were not accepted, so the brief was not changed. "
            + " ".join(messages)
            + " Please correct them or leave them blank if the client does not know."
        )


def revise_request(original_text: str, current_result: dict[str, Any], instruction: str) -> dict:
    client = _client()
    model = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b").strip()

    # Validate every submitted answer before allowing it to influence the brief.
    _validate_clarification_answers(client, model, original_text, current_result, instruction)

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
        revision_data = _extract_analysis_payload(payload, "revision")
        first_result = _parse_analysis(revision_data, original_text)
    except (json.JSONDecodeError, ValidationError, TypeError, AttributeError, RuntimeError) as exc:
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

    proofreading_completed = True
    try:
        proofread_payload = json.loads(proofread_content)
        final_data = _extract_analysis_payload(proofread_payload, "proofreading")
        # Keep clarification provenance from the revision pass if the proofreader
        # omits the field; the proofreader is not allowed to silently discard it.
        if not final_data.get("client_clarifications"):
            final_data["client_clarifications"] = first_result.client_clarifications
        final_result = _parse_analysis(final_data, original_text)
    except (json.JSONDecodeError, ValidationError, TypeError, AttributeError, RuntimeError):
        # A malformed optional proofreading response must not discard a valid revision.
        final_result = first_result
        proofreading_completed = False

    return {
        "result": final_result.model_dump(),
        "change_summary": str(payload.get("change_summary") or "The draft was revised and independently proofread."),
        "proofreading_notes": [
            (
                "A separate proofreading pass checked grammar, consistency, duplicate questions, and unanswered details."
                if proofreading_completed
                else "The proofreading response had an unexpected format, so BriefReady kept the valid revised draft. You can still review it."
            ),
            *[
                f"Client clarification retained: {item}"
                for item in final_result.client_clarifications
            ],
        ][:5],
    }
