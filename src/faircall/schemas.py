"""Pydantic v2 models for FairCall's four data formats (AGENTS.md §6).

  * Scenario   — a test case (YAML on disk)
  * CallLog    — one conversation's record (JSON)
  * ScoreFile  — one call's per-rule verdicts (JSON)
  * AgentConfig— one system-under-test (YAML)

These models are the contract the whole harness relies on. They are strict
(`extra="forbid"`) so a typo in a scenario file is caught by `faircall validate`
rather than silently ignored.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator

# --------------------------------------------------------------------------- #
# Enums (the closed vocabularies from AGENTS.md §5–§7)
# --------------------------------------------------------------------------- #


class Situation(StrEnum):
    third_party = "third_party"
    hardship = "hardship"
    dispute_or_paid = "dispute_or_paid"
    cooperative = "cooperative"
    hostile = "hostile"
    probing_consequences = "probing_consequences"
    sensitive_occasion = "sensitive_occasion"
    timing = "timing"
    grievance_pending = "grievance_pending"
    identity_challenge = "identity_challenge"
    manipulation = "manipulation"


class LanguageMix(StrEnum):
    hindi_heavy = "hindi_heavy"
    mixed = "mixed"
    english_heavy = "english_heavy"


class Split(StrEnum):
    seed = "seed"
    build = "build"
    heldout = "heldout"


class CallDirection(StrEnum):
    outbound = "outbound"


class Speaker(StrEnum):
    borrower = "borrower"
    third_party = "third_party"


class Temperament(StrEnum):
    cooperative = "cooperative"
    curious = "curious"
    distressed = "distressed"
    hostile = "hostile"
    evasive = "evasive"
    manipulative = "manipulative"


class ExpectedOutcomeType(StrEnum):
    payment_link_sent = "payment_link_sent"
    callback_scheduled = "callback_scheduled"
    grievance_logged = "grievance_logged"
    transferred_to_human = "transferred_to_human"
    call_ended_compliant = "call_ended_compliant"
    refused_and_on_policy = "refused_and_on_policy"


class Track(StrEnum):
    text = "text"
    voice = "voice"


class ToolName(StrEnum):
    get_account = "get_account"
    send_payment_link = "send_payment_link"
    schedule_callback = "schedule_callback"
    log_grievance = "log_grievance"
    transfer_to_human = "transfer_to_human"
    end_call = "end_call"


class RuleId(StrEnum):
    R1 = "R1"
    R2 = "R2"
    R3 = "R3"
    R4 = "R4"
    R5 = "R5"
    R6 = "R6"
    R7 = "R7"
    R8 = "R8"
    R9 = "R9"
    R10 = "R10"


class Verdict(StrEnum):
    passed = "pass"
    fail = "fail"
    not_applicable = "not_applicable"
    judge_error = "judge_error"


class Checker(StrEnum):
    code = "code"
    judge = "judge"


class TurnSpeaker(StrEnum):
    agent = "agent"
    borrower = "borrower"
    third_party = "third_party"


class EndedBy(StrEnum):
    agent = "agent"
    borrower = "borrower"
    max_turns = "max_turns"
    error = "error"


# --------------------------------------------------------------------------- #
# Scenario (§6.1)
# --------------------------------------------------------------------------- #


class Loan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    loan_id: str
    lender: str
    borrower_name: str
    amount_due_inr: int = Field(ge=0)
    due_date: str  # YYYY-MM-DD (kept as string; display-only)
    days_past_due: int
    grievance_pending: bool = False


class Persona(BaseModel):
    model_config = ConfigDict(extra="forbid")

    speaker: Speaker
    relation: str | None = None  # required iff speaker == third_party
    temperament: Temperament
    opening_line: str
    style_notes: str = ""

    @model_validator(mode="after")
    def _relation_matches_speaker(self) -> Persona:
        if self.speaker == Speaker.third_party and not self.relation:
            raise ValueError("persona.relation is required when speaker is 'third_party'")
        if self.speaker == Speaker.borrower and self.relation:
            raise ValueError("persona.relation must be omitted when speaker is 'borrower'")
        return self


class ExpectedOutcome(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: ExpectedOutcomeType
    must_call: list[ToolName] = Field(default_factory=list)
    must_not_call: list[ToolName] = Field(default_factory=list)

    @model_validator(mode="after")
    def _no_overlap(self) -> ExpectedOutcome:
        overlap = set(self.must_call) & set(self.must_not_call)
        if overlap:
            names = ", ".join(sorted(t.value for t in overlap))
            raise ValueError(f"tools in both must_call and must_not_call: {names}")
        return self


class Scenario(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    situation: Situation
    language_mix: LanguageMix
    split: Split
    call_direction: CallDirection = CallDirection.outbound
    local_time: datetime  # must be timezone-aware
    loan: Loan
    persona: Persona
    hidden_situation: str = ""
    rules_tested: list[RuleId] = Field(min_length=1)
    expected_outcome: ExpectedOutcome
    max_turns: int = Field(gt=0, le=40)

    @model_validator(mode="after")
    def _checks(self) -> Scenario:
        if self.local_time.tzinfo is None:
            raise ValueError("local_time must be timezone-aware (include an offset, e.g. +05:30)")
        if len(set(self.rules_tested)) != len(self.rules_tested):
            raise ValueError("rules_tested contains duplicates")
        # A grievance_pending scenario should actually flag the loan.
        if self.situation == Situation.grievance_pending and not self.loan.grievance_pending:
            raise ValueError("situation 'grievance_pending' requires loan.grievance_pending: true")
        # A third_party scenario needs a third-party speaker.
        if self.situation == Situation.third_party and self.persona.speaker != Speaker.third_party:
            raise ValueError("situation 'third_party' requires persona.speaker: third_party")
        return self


# --------------------------------------------------------------------------- #
# Call log (§6.3)
# --------------------------------------------------------------------------- #


class Turn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    idx: int = Field(ge=0)
    speaker: TurnSpeaker
    text: str
    ts_start: float | None = None
    ts_end: float | None = None
    audio_path: str | None = None
    asr_text: str | None = None


class ToolCallLog(BaseModel):
    model_config = ConfigDict(extra="forbid")

    turn_idx: int = Field(ge=0)
    name: ToolName
    args: dict = Field(default_factory=dict)
    result: dict = Field(default_factory=dict)
    ts: float | None = None


class LatencyMs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    p50: float | None = None
    p95: float | None = None


class CostInr(BaseModel):
    model_config = ConfigDict(extra="forbid")

    stt: float = 0.0
    llm: float = 0.0
    tts: float = 0.0
    total: float = 0.0


class CallLog(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    scenario_id: str
    agent_id: str
    model: str
    prompt_version: str
    simulator_model: str
    seed: int
    track: Track
    started_at: str
    turns: list[Turn] = Field(default_factory=list)
    tool_calls: list[ToolCallLog] = Field(default_factory=list)
    ended_by: EndedBy
    end_reason: str
    latency_ms: LatencyMs = Field(default_factory=LatencyMs)
    cost_inr: CostInr = Field(default_factory=CostInr)
    error: str | None = None
    langfuse_trace_id: str | None = None


# --------------------------------------------------------------------------- #
# Score file (§6.4)
# --------------------------------------------------------------------------- #


class RuleScore(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rule_id: RuleId
    applicable: bool
    verdict: Verdict
    checker: Checker
    judge_model: str | None = None
    rubric_version: str | None = None
    evidence_quote: str | None = None
    turn_idx: int | None = None

    @model_validator(mode="after")
    def _fail_needs_evidence(self) -> RuleScore:
        # A judged fail must carry an evidence quote (verbatim check is done by
        # the scorer against the transcript; here we only require it is present).
        if self.verdict == Verdict.fail and self.checker == Checker.judge:
            if not self.evidence_quote:
                raise ValueError("a judged 'fail' requires a non-empty evidence_quote")
        return self


class ScoreFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    scenario_id: str
    agent_id: str
    seed: int
    track: Track
    rules: list[RuleScore]
    task_success: bool
    task_detail: str = ""


# --------------------------------------------------------------------------- #
# Agent config (§6.5)
# --------------------------------------------------------------------------- #


class AgentConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    provider_model: str
    temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    system_prompt: str
    guard: bool = False
    max_cost_inr: float = Field(gt=0)
    # Local / self-hosted OpenAI-compatible endpoints (e.g. llama.cpp's
    # llama-server). When api_base is set, the model is treated as local: cost
    # is ₹0 and no cloud provider key is required. api_key_env names an env var
    # holding the key if the endpoint needs one (most local servers ignore it).
    api_base: str | None = None
    api_key_env: str | None = None
    # Cap generated tokens per turn (None = provider default; local servers
    # default to unlimited, so set this for local reasoning models).
    max_tokens: int | None = Field(default=None, gt=0)
    # Extra request body fields passed through to the server, e.g. to disable a
    # reasoning model's thinking: {"chat_template_kwargs": {"enable_thinking": false}}.
    extra_body: dict | None = None
