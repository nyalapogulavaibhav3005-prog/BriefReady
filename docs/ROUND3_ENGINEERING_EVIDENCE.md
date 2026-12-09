# BriefReady — Round 3 Engineering Evidence

## Automated backend tests

The backend test suite runs through GitHub Actions on pushes and pull requests affecting `backend/**`.

- Result: **15 tests passed**
- Runtime: Python 3.12
- Test command: `python -m unittest discover -s tests -v`
- Successful run: https://github.com/nyalapogulaibh3005-prog/BriefReady/actions/runs/48302942632

Coverage includes:

- Exact quote validation for confirmed requirements.
- Exclusion of unsupported AI-generated requirements.
- Exact source-phrase validation for unclear items.
- Deduplication of client questions.
- Acceptance and preservation of relevant partial answers.
- Rejection of irrelevant answers.
- Fail-closed handling of malformed and incomplete validation output.
- Malformed analysis and revision response handling.
- Retention of a valid revised draft when proofreading output is malformed.
- Safe API error responses.
- Explicit Groq retry and timeout configuration.
- Three realistic sample requests with expected evidence and open decisions.

## Frontend production build

The frontend production build is checked through GitHub Actions.

- Result: **Build passed**
- Command: `npm run build`
- Successful run: https://github.com/nyalapogulaibh3005-prog/BriefReady/actions/runs/48303919426

## Important test limitation

The automated tests use mocked AI responses. This makes them repeatable and avoids depending on live model availability, but it does not prove that every real Groq response will be correct. The separate user-testing plan in [ROUND3_USER_TESTING.md](./ROUND3_USER_TESTING.md) is intended to collect real-world feedback and expose issues that deterministic tests cannot catch.

Only report user-testing numbers after the sessions have actually happened.
