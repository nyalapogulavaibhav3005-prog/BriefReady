import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException

from app import main, reviser
from app import analyzer
from app.reviser import _parse_analysis
from app.schemas import AnalyzeRequest


def valid_payload():
    return {
        "project_brief": {
            "project_title": "Appointment Booking Platform",
            "objective": "Allow customers to book appointments.",
            "target_users": "Customers",
            "scope_summary": "Appointment booking; payment and reminder details remain undefined.",
            "constraints": [],
        },
        "confirmed_requirements": [{
            "title": "Appointment booking",
            "description": "Customers can book appointments.",
            "evidence": {
                "quote": "customers can book appointments",
                "explanation": "The request explicitly asks for booking.",
            },
        }],
        "unclear_requirements": [{
            "phrase": "easy to use",
            "why_unclear": "The expected experience is not defined.",
            "question": "",
        }],
        "missing_decisions": [{
            "decision": "Payment method",
            "why_it_matters": "The payment flow depends on the chosen method.",
            "suggested_question": "",
        }],
        "deliverables": [],
        "client_questions": [{
            "question": "Which payment methods should customers use?",
            "priority": "High",
            "reason": "This determines the checkout flow.",
        }],
        "notes": [],
    }


def fake_completion(content):
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])


class ReliabilityTests(unittest.TestCase):
    REQUEST = (
        "Build an appointment platform where customers can book appointments. "
        "It should be easy to use."
    )

    def test_confirmed_requirement_requires_verbatim_evidence(self):
        payload = valid_payload()
        payload["confirmed_requirements"][0]["evidence"]["quote"] = (
            "customers can book and pay instantly"
        )
        result = _parse_analysis(payload, self.REQUEST)
        self.assertEqual(result.confirmed_requirements, [])
        self.assertTrue(any("unsupported AI-generated requirement" in note for note in result.notes))

    def test_exact_evidence_remains_confirmed(self):
        result = _parse_analysis(valid_payload(), self.REQUEST)
        self.assertEqual(len(result.confirmed_requirements), 1)
        self.assertEqual(
            result.confirmed_requirements[0].evidence.quote,
            "customers can book appointments",
        )

    def test_questions_are_deduplicated_and_gaps_are_not_questions(self):
        payload = valid_payload()
        payload["client_questions"].append({
            "question": "Which payment methods should customers use?",
            "priority": "Medium",
            "reason": "Duplicate question.",
        })
        payload["unclear_requirements"][0]["question"] = "What does easy mean?"
        result = _parse_analysis(payload, self.REQUEST)
        self.assertEqual(len(result.client_questions), 1)
        self.assertEqual(result.unclear_requirements[0].question, "")

    def test_relevant_partial_answer_is_preserved(self):
        answer = {
            "question": "Which payment methods should customers use?",
            "answer": "UPI",
        }
        output = {"results": [{
            "index": 0,
            "question": answer["question"],
            "answer": answer["answer"],
            "status": "accepted_partial",
            "useful_information": ["UPI"],
            "unresolved_details": ["Whether cards or net banking are also supported"],
            "reason": "A payment method is identified, but the full payment scope is open.",
        }]}
        fake_client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(
            create=lambda **kwargs: fake_completion(json.dumps(output))
        )))
        with patch.object(reviser, "_client", return_value=fake_client):
            result = reviser.validate_clarification_answers(
                self.REQUEST, valid_payload(), [answer]
            )
        self.assertEqual(result["results"][0]["status"], "accepted_partial")
        self.assertEqual(result["results"][0]["useful_information"], ["UPI"])
        self.assertTrue(result["results"][0]["unresolved_details"])

    def test_irrelevant_answer_is_rejected_without_being_applied(self):
        answer = {
            "question": "Which payment methods should customers use?",
            "answer": "The weather is sunny today.",
        }
        output = {"results": [{
            "index": 0,
            "status": "rejected",
            "useful_information": [],
            "unresolved_details": ["Payment method"],
            "reason": "The answer is unrelated to payment methods.",
        }]}
        fake_client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(
            create=lambda **kwargs: fake_completion(json.dumps(output))
        )))
        with patch.object(reviser, "_client", return_value=fake_client):
            result = reviser.validate_clarification_answers(
                self.REQUEST, valid_payload(), [answer]
            )
        self.assertEqual(result["results"][0]["status"], "rejected")
        self.assertEqual(result["results"][0]["answer"], answer["answer"])

    def test_malformed_validation_json_fails_closed(self):
        fake_client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(
            create=lambda **kwargs: fake_completion("{not valid json")
        )))
        answer = {"question": "Who will use it?", "answer": "Customers"}
        with patch.object(reviser, "_client", return_value=fake_client):
            with self.assertRaisesRegex(RuntimeError, "could not interpret"):
                reviser.validate_clarification_answers(
                    self.REQUEST, valid_payload(), [answer]
                )

    def test_incomplete_validation_response_fails_closed(self):
        fake_client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(
            create=lambda **kwargs: fake_completion('{"results": []}')
        )))
        answer = {"question": "Who will use it?", "answer": "Customers"}
        with patch.object(reviser, "_client", return_value=fake_client):
            with self.assertRaisesRegex(RuntimeError, "incomplete"):
                reviser.validate_clarification_answers(
                    self.REQUEST, valid_payload(), [answer]
                )


    def test_generic_stack_tradeoff_note_is_removed_when_client_selected_stack(self):
        payload = valid_payload()
        payload["notes"] = [
            "The development team should propose implementation details and trade-offs while respecting the client-selected technology stack."
        ]
        request = (
            "Build a task app using React, FastAPI, PostgreSQL, JWT, Tailwind CSS, "
            "Vercel and Render."
        )
        result = _parse_analysis(payload, request)
        self.assertEqual(result.notes, [])

    def test_generic_stack_recommendation_note_is_not_added_for_unspecified_stack(self):
        payload = valid_payload()
        payload["notes"] = [
            "The team should propose a suitable technology stack with trade-offs."
        ]
        result = _parse_analysis(payload, self.REQUEST)
        self.assertEqual(result.notes, [])

    def test_unrelated_validation_note_is_preserved(self):
        payload = valid_payload()
        payload["notes"] = ["One unsupported AI-generated requirement was excluded."]
        result = _parse_analysis(payload, self.REQUEST)
        self.assertEqual(result.notes, payload["notes"])

    def test_malformed_analysis_json_is_rejected(self):
        fake_client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(
            create=lambda **kwargs: fake_completion("{broken json")
        )))
        with patch.dict("os.environ", {"GROQ_API_KEY": "test-key"}):
            with patch.object(analyzer, "OpenAI", return_value=fake_client):
                with self.assertRaisesRegex(RuntimeError, "did not match the required schema"):
                    analyzer.analyze_request(self.REQUEST)

    def test_groq_client_uses_explicit_retry_and_timeout_policy(self):
        with patch.dict("os.environ", {"GROQ_API_KEY": "test-key"}):
            with patch.object(reviser, "OpenAI") as openai_constructor:
                reviser._client()
        openai_constructor.assert_called_once_with(
            api_key="test-key",
            base_url="https://api.groq.com/openai/v1",
            max_retries=2,
            timeout=45.0,
        )


    def test_untraceable_unclear_phrase_is_not_shown_as_client_evidence(self):
        payload = valid_payload()
        payload["unclear_requirements"][0]["phrase"] = "magically intelligent workflow"
        result = _parse_analysis(payload, self.REQUEST)
        self.assertEqual(result.unclear_requirements, [])

    def test_malformed_revision_response_is_rejected(self):
        fake_client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(
            create=lambda **kwargs: fake_completion("not-json")
        )))
        with patch.object(reviser, "_client", return_value=fake_client):
            with self.assertRaisesRegex(RuntimeError, "did not match the required schema"):
                reviser.revise_draft(self.REQUEST, valid_payload(), "Make the brief clearer.")

    def test_malformed_proofread_response_keeps_valid_revised_draft(self):
        draft = valid_payload()
        fake_client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(
            create=lambda **kwargs: fake_completion("{malformed")
        )))
        with patch.object(reviser, "_client", return_value=fake_client):
            result = reviser.proofread_revision(self.REQUEST, draft)
        self.assertFalse(result["proofreading_completed"])
        self.assertEqual(result["result"]["project_brief"]["project_title"], draft["project_brief"]["project_title"])
        self.assertTrue(result["proofreading_notes"])

    def test_api_reports_missing_groq_key_as_service_unavailable(self):
        with patch.object(main, "analyze_request", side_effect=RuntimeError("GROQ_API_KEY is missing")):
            with self.assertRaises(HTTPException) as raised:
                main.analyze(AnalyzeRequest(request_text=self.REQUEST))
        self.assertEqual(raised.exception.status_code, 503)

    def test_api_does_not_leak_unexpected_provider_details(self):
        with patch.object(main, "analyze_request", side_effect=RuntimeError("provider internal detail")):
            with self.assertRaises(HTTPException) as raised:
                main.analyze(AnalyzeRequest(request_text=self.REQUEST))
        self.assertEqual(raised.exception.status_code, 502)
        self.assertNotIn("provider internal detail", raised.exception.detail)


if __name__ == "__main__":
    unittest.main()
