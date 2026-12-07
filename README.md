# BriefReady

**Turn vague project requests into clear, evidence-backed project briefs.**

BriefReady helps freelancers, developers, agencies, and startup teams clarify client expectations before work begins.

## The problem

Project requests often contain vague wording, incomplete requirements, and unstated decisions. This can lead to miscommunication, delays, and scope confusion.

## What BriefReady does

A user pastes a project request. BriefReady analyses it and produces:

- **Confirmed requirements** — requirements directly supported by the client's wording, with the original text quoted.
- **Unclear requirements** — statements that need clarification, with the original wording shown.
- **Missing decisions** — important details that are not specified and should not be assumed.
- **Draft project brief** — a structured, editable summary.
- **Deliverables checklist** — an actionable list of expected outputs.
- **Client questions** — prioritised questions to resolve ambiguity before work begins.

Users can review, edit, and copy the generated result.

## Core product principle

**Never disguise an assumption as a client requirement.**

The system should preserve traceability to the original request. A requirement must not be marked as confirmed unless its supporting evidence exists in the user's input.

## Planned technology

- **Frontend:** React, Vite, Tailwind CSS
- **Backend:** Python, FastAPI
- **AI:** LLM API for structured requirement extraction
- **Validation:** Pydantic and deterministic Python checks
- **Version control:** Git and GitHub
- **Deployment:** Vercel (frontend) and Render (backend), or equivalent

## High-level workflow

1. User submits a project request.
2. FastAPI sends the request for structured analysis.
3. The LLM extracts candidate requirements and clarification needs.
4. Backend validation checks the response schema and verifies evidence quotes against the original request.
5. The API returns the structured brief, checklist, and prioritised questions.
6. User reviews, edits, and copies the result.

## MVP scope

The first version focuses on one complete workflow: **input → analysis → evidence-backed results → edit → copy**.

Authentication, team collaboration, external project-management integrations, automatic cost estimation, and contract generation are outside the initial MVP.

## Team

- **Sai Vaibhav:** Python backend, AI integration, requirement extraction, and validation.
- **Anushka Nimbalkar:** UI/UX and frontend implementation, informed by her freelance UI/UX experience with startups.

## Project status

Round 2 build in progress. Features will be marked complete only after they are implemented and tested.

## Local development

Setup instructions will be added as the frontend and backend applications are implemented.
