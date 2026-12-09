from typing import Literal

from pydantic import BaseModel, Field


class AnalyzeRequest(BaseModel):
    request_text: str = Field(
        min_length=20,
        max_length=12000,
        description="The original client project request.",
    )


class Evidence(BaseModel):
    quote: str = Field(description="An exact, verbatim quote from the original request.")
    explanation: str


class Requirement(BaseModel):
    title: str
    description: str
    evidence: Evidence


class UnclearItem(BaseModel):
    phrase: str = Field(description="The exact vague phrase from the request.")
    why_unclear: str
    question: str


class MissingDecision(BaseModel):
    decision: str
    why_it_matters: str
    suggested_question: str


class Deliverable(BaseModel):
    item: str
    details: str = ""


class ClientQuestion(BaseModel):
    question: str
    priority: Literal["High", "Medium", "Low"]
    reason: str


class ProjectBrief(BaseModel):
    project_title: str
    objective: str
    target_users: str
    scope_summary: str
    constraints: list[str] = Field(default_factory=list)


class RevisionRequest(BaseModel):
    request_text: str = Field(min_length=20, max_length=12000)
    current_result: dict
    edit_instruction: str = Field(min_length=3, max_length=8000)


class AnalysisResult(BaseModel):
    project_brief: ProjectBrief
    confirmed_requirements: list[Requirement] = Field(default_factory=list)
    unclear_requirements: list[UnclearItem] = Field(default_factory=list)
    missing_decisions: list[MissingDecision] = Field(default_factory=list)
    deliverables: list[Deliverable] = Field(default_factory=list)
    client_questions: list[ClientQuestion] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
    client_clarifications: list[str] = Field(default_factory=list)



class AnswerItem(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    answer: str = Field(min_length=1, max_length=4000)


class AnswerValidationRequest(BaseModel):
    request_text: str = Field(min_length=20, max_length=12000)
    current_result: dict
    answers: list[AnswerItem] = Field(min_length=1, max_length=20)

class ProofreadRequest(BaseModel):
    request_text: str = Field(min_length=20, max_length=12000)
    revised_result: dict
