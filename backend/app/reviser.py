import ast
import json
import os
import re
from typing import Any

from openai import OpenAI
from pydantic import ValidationError

from app.analyzer import (
    _dedupe_questions,
    _normalize_llm_output,
    _remove_generic_stack_notes,
    _validate_evidence,
)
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
- Keep the brief concise and client-ready.
- Preserve client-selected technologies exactly; do not recommend, replace, or ask the client
  to reselect them.
- Do not add generic notes suggesting that the development team propose implementation
  details, technology choices, or trade-offs.
- Treat semantically validated partial answers as useful client-provided information.
- Incorporate only what a partial answer explicitly conveys; do not infer missing details
  or mark the whole question resolved. Preserve unanswered sub-decisions as open questions
  or missing decisions. A multi-part question is resolved only for the parts actually answered. Avoid speculative technology, integrations,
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
9. Preserve client-selected technologies and remove generic notes asking the team to propose
   implementation details, technology choices, or trade-offs.
If target_users is known, do not ask who the intended users are. If no deliverables were
explicitly requested, keep deliverables empty. Keep the result concise and client-ready.

Return only JSON with one key: analysis_result, containing the complete AnalysisResult.
"""


def _client() -> OpenAI:
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise RuntimeError("GROQ_API_KEY is not configured. Add it to backend/.env.")
    return OpenAI(api_key=api_key, base_url="https://api.groq.com/openai/v1", max_retries=2, timeout=45.0)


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
    result = _validate_evidence(result, original_text)
    result = _remove_generic_stack_notes(result, original_text)
    result = _dedupe_questions(result)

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


def validate_clarification_answers(
    original_text: str,
    current_result: dict[str, Any],
    answers: list[dict[str, str]],
) -> dict[str, Any]:
    """
    Semantically assess each answer against its own question and project context.
    Relevant partial answers are accepted; only unintelligible or genuinely
    unrelated/non-responsive answers are rejected.
    """
    client = _client()
    model = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b").strip()
    validation_prompt = """
You are BriefReady's semantic clarification-answer evaluator.

Evaluate EACH submitted answer independently against:
1. Its exact client question.
2. The original client request.
3. The current project brief and other submitted answers, for context.

For each answer, decide:
- accepted_complete: understandable, relevant, and sufficiently answers the question.
- accepted_partial: understandable and relevant, but answers only part of the question,
  is broad/vague, or leaves important sub-details unresolved.
- rejected: unintelligible/nonsensical, or genuinely unrelated/non-responsive to the
  question and project context.

CRITICAL RULES:
- Do not require an answer to be comprehensive to accept it.
- A relevant fragment, short phrase, example, user group, technology name, format,
  payment method, or broad description is useful information and must be accepted_partial
  when it does not fully resolve the question.
- Do not reject an answer merely because it omits another part of a multi-part question.
  Record the omitted part in unresolved_details.
- Do not use a fixed list of forbidden words or phrases. Judge meaning in context.
- Do not mistake unusual wording, grammar errors, or concise language for nonsense if
  the intended meaning can reasonably be understood.
- Reject only when the answer has no reasonably interpretable connection to the question
  or communicates no usable meaning.
- Do not invent what the client meant. Extract only information explicitly conveyed.
- Each answer is evaluated independently. One rejected answer must not invalidate others.
- For accepted_partial, state the useful information and what remains unanswered.
- For accepted_complete, unresolved_details should be an empty array.
- For rejected, explain briefly why it cannot be used.

Return ONLY valid JSON in this shape:
{
  "results": [
    {
      "index": 0,
      "question": "exact question",
      "answer": "exact submitted answer",
      "status": "accepted_complete | accepted_partial | rejected",
      "useful_information": ["only information explicitly conveyed"],
      "unresolved_details": ["details still not answered"],
      "reason": "brief explanation"
    }
  ]
}
Return exactly one result for every submitted answer, preserving its index and order.
"""
    response = client.chat.completions.create(
        model=model,
        temperature=0,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": validation_prompt},
            {"role": "user", "content": (
                "ORIGINAL CLIENT REQUEST:\n"
                + original_text
                + "\n\nCURRENT PROJECT BRIEF AND OPEN QUESTIONS:\n"
                + json.dumps(current_result, ensure_ascii=False)
                + "\n\nANSWERS TO EVALUATE (preserve indices):\n"
                + json.dumps(answers, ensure_ascii=False)
            )},
        ],
    )
    content = response.choices[0].message.content
    if not content:
        raise RuntimeError("The semantic answer validator returned an empty response.")
    try:
        payload = json.loads(content)
    except json.JSONDecodeError as exc:
        raise RuntimeError("BriefReady could not interpret the answer-validation response. Please retry.") from exc

    results = payload.get("results") if isinstance(payload, dict) else None
    if not isinstance(results, list) or len(results) != len(answers):
        raise RuntimeError("BriefReady received an incomplete answer-validation result. No answers were applied.")

    normalized = []
    seen_indices = set()
    for item in results:
        if not isinstance(item, dict):
            raise RuntimeError("BriefReady received an invalid answer-validation item. No answers were applied.")
        index = item.get("index")
        if not isinstance(index, int) or index < 0 or index >= len(answers) or index in seen_indices:
            raise RuntimeError("BriefReady received mismatched answer-validation results. No answers were applied.")
        status = item.get("status")
        if status not in {"accepted_complete", "accepted_partial", "rejected"}:
            raise RuntimeError("BriefReady received an unknown answer-validation status. No answers were applied.")
        seen_indices.add(index)
        normalized.append({
            "index": index,
            "question": answers[index]["question"],
            "answer": answers[index]["answer"],
            "status": status,
            "useful_information": item.get("useful_information", []) if isinstance(item.get("useful_information"), list) else [],
            "unresolved_details": item.get("unresolved_details", []) if isinstance(item.get("unresolved_details"), list) else [],
            "reason": str(item.get("reason") or "").strip(),
        })
    if len(seen_indices) != len(answers):
        raise RuntimeError("BriefReady could not validate every submitted answer. No answers were applied.")
    normalized.sort(key=lambda item: item["index"])
    return {"results": normalized}


def revise_draft(original_text: str, current_result: dict[str, Any], instruction: str) -> dict:
    """Generate and validate a revised draft without starting proofreading."""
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
        revision_data = _extract_analysis_payload(payload, "revision")
        first_result = _parse_analysis(revision_data, original_text)
    except (json.JSONDecodeError, ValidationError, TypeError, AttributeError, RuntimeError) as exc:
        raise RuntimeError(f"The AI revision did not match the required schema: {exc}") from exc
    return {
        "result": first_result.model_dump(),
        "change_summary": str(payload.get("change_summary") or "The draft has been revised."),
    }


def proofread_revision(original_text: str, revised_result: dict[str, Any]) -> dict:
    """Independently proofread a valid revised draft and retain it on malformed output."""
    first_result = AnalysisResult.model_validate(revised_result)
    client = _client()
    model = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b").strip()
    response = client.chat.completions.create(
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
    proofread_content = response.choices[0].message.content
    if not proofread_content:
        return {
            "result": first_result.model_dump(),
            "proofreading_completed": False,
            "proofreading_notes": [
                "The proofreader returned an empty response. The valid revised draft was retained without proofreading."
            ],
        }

    proofreading_completed = True
    try:
        proofread_payload = json.loads(proofread_content)
        final_data = _extract_analysis_payload(proofread_payload, "proofreading")
        if not final_data.get("client_clarifications"):
            final_data["client_clarifications"] = first_result.client_clarifications
        final_result = _parse_analysis(final_data, original_text)
    except (json.JSONDecodeError, ValidationError, TypeError, AttributeError, RuntimeError):
        final_result = first_result
        proofreading_completed = False

    notes = [
        (
            "A separate proofreading pass checked grammar, consistency, duplicate questions, and unanswered details."
            if proofreading_completed
            else "The proofreading response had an unexpected format, so BriefReady kept the valid revised draft. Review it manually."
        ),
        *[f"Client clarification retained: {item}" for item in final_result.client_clarifications],
    ]
    return {
        "result": final_result.model_dump(),
        "proofreading_completed": proofreading_completed,
        "proofreading_notes": notes[:5],
    }


def revise_request(original_text: str, current_result: dict[str, Any], instruction: str) -> dict:
    """Backward-compatible combined revision and proofreading operation."""
    draft = revise_draft(original_text, current_result, instruction)
    proofread = proofread_revision(original_text, draft["result"])
    return {
        "result": proofread["result"],
        "change_summary": draft["change_summary"],
        "proofreading_notes": proofread["proofreading_notes"],
    }
