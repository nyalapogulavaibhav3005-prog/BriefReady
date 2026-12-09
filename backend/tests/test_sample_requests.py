import json
from pathlib import Path
import unittest

from app.analyzer import _parse_analysis


FIXTURES = Path(__file__).with_name("sample_requests.json")


class SampleRequestTests(unittest.TestCase):
    def test_realistic_requests_keep_expected_evidence_traceable(self):
        cases = json.loads(FIXTURES.read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(cases), 3)

        for case in cases:
            with self.subTest(case=case["name"]):
                payload = {
                    "project_brief": {
                        "project_title": case["confirmed_title"],
                        "objective": "Describe only the requested outcome.",
                        "target_users": "Not specified",
                        "scope_summary": "Further scope decisions remain open.",
                        "constraints": [],
                    },
                    "confirmed_requirements": [{
                        "title": case["confirmed_title"],
                        "description": "A requirement supported by the request.",
                        "evidence": {
                            "quote": case["evidence_quote"],
                            "explanation": "Verbatim evidence from the request.",
                        },
                    }],
                    "unclear_requirements": [{
                        "phrase": case["unclear_phrase"],
                        "why_unclear": "The phrase does not define a specific behaviour.",
                        "question": "",
                    }],
                    "missing_decisions": [{
                        "decision": case["missing_decision"],
                        "why_it_matters": "This affects the agreed scope.",
                        "suggested_question": "",
                    }],
                    "deliverables": case["deliverables"],
                    "client_questions": [],
                    "notes": [],
                }

                result = _parse_analysis(payload, case["request"])
                self.assertEqual(len(result.confirmed_requirements), 1)
                self.assertIn(
                    result.confirmed_requirements[0].evidence.quote,
                    case["request"],
                )
                self.assertEqual(result.unclear_requirements[0].phrase, case["unclear_phrase"])
                self.assertEqual(result.missing_decisions[0].decision, case["missing_decision"])
                self.assertEqual(len(result.deliverables), 0)


if __name__ == "__main__":
    unittest.main()
