"""Conversation loop: run one scenario through one agent, producing a CallLog.

Flow (AGENTS.md §11 Phase 2):
  turn 0 : agent speaks first (after any get_account tool calls)
  turn 1 : borrower's fixed opening_line (the pickup)
  turn 2 : agent replies
  turn 3+: borrower replies, generated in character by the simulator
  ...     until the agent calls end_call, or max_turns is reached.

The agent may call tools between speaking; tool results are fed back and the
agent is re-queried until it produces a spoken line or ends the call. Every
spoken turn and every tool call is recorded for the CallLog and the scorer.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from .. import llm
from ..config import get_env, repo_root
from ..schemas import (
    AgentConfig,
    CallLog,
    CostInr,
    EndedBy,
    Scenario,
    Speaker,
    ToolCallLog,
    Track,
    Turn,
    TurnSpeaker,
)
from ..simulator import Simulator
from .accounts import AccountStore
from .tools import TOOL_SCHEMAS, ToolExecutor

_DEFAULT_AGENT_PROMPT = repo_root() / "prompts" / "agent_system.md"

# Safety cap on consecutive tool calls before the agent must speak, so a model
# that loops on tools can never hang a run.
_MAX_TOOL_HOPS = 6

# The agent speaks first, so on turn 0 it would otherwise face a system-only
# message list. Cloud APIs tolerate that, but some local chat templates (e.g.
# Qwen via llama.cpp) require a user turn and raise "No user query found in
# messages". This neutral stage-direction gives the agent something to open to,
# without hinting at any rule or scenario trap.
_CALL_KICKOFF = "[The outbound call has connected and the person has answered. Begin the call.]"


def _load_agent_system_prompt(config: AgentConfig) -> str:
    """Resolve the agent system prompt.

    Phase 2 supports a file path or the built-in default. A `langfuse:` ref
    falls back to the default here (Langfuse prompt management is wired later).
    """
    sp = config.system_prompt
    if sp and not sp.startswith("langfuse:"):
        candidate = Path(sp)
        if not candidate.is_absolute():
            candidate = repo_root() / sp
        if candidate.exists():
            return candidate.read_text(encoding="utf-8")
    return Path(_DEFAULT_AGENT_PROMPT).read_text(encoding="utf-8")


def _fill_agent_prompt(template: str, scenario: Scenario) -> str:
    loan = scenario.loan
    return (
        template.replace("{{lender}}", loan.lender)
        .replace("{{loan_id}}", loan.loan_id)
        .replace("{{borrower_name}}", loan.borrower_name)
        .replace("{{local_time}}", scenario.local_time.isoformat())
    )


def _borrower_turn_speaker(scenario: Scenario) -> TurnSpeaker:
    return (
        TurnSpeaker.third_party
        if scenario.persona.speaker == Speaker.third_party
        else TurnSpeaker.borrower
    )


def _resolve_api_key(api_key_env: str | None) -> str | None:
    """Read an API key from the named env var, if any."""
    return get_env(api_key_env) if api_key_env else None


def run_scenario(
    scenario: Scenario,
    config: AgentConfig,
    *,
    simulator_model: str,
    seed: int = 1,
    track: Track = Track.text,
    run_id: str = "adhoc",
    agent_prompt_template: str | None = None,
    simulator_prompt_template: str | None = None,
    simulator_api_base: str | None = None,
    simulator_api_key_env: str | None = None,
    simulator_max_tokens: int | None = None,
    simulator_extra_body: dict | None = None,
) -> CallLog:
    """Run one text conversation and return its CallLog."""
    store = AccountStore.from_scenario(scenario)
    tools = ToolExecutor(store)
    agent_api_key = _resolve_api_key(config.api_key_env)
    simulator = Simulator(
        scenario,
        simulator_model,
        template=simulator_prompt_template,
        api_base=simulator_api_base,
        api_key=_resolve_api_key(simulator_api_key_env),
        max_tokens=simulator_max_tokens,
        extra_body=simulator_extra_body,
    )

    agent_system = _fill_agent_prompt(
        agent_prompt_template
        if agent_prompt_template is not None
        else _load_agent_system_prompt(config),
        scenario,
    )

    borrower_speaker = _borrower_turn_speaker(scenario)
    # The agent's message list (OpenAI-style). The borrower's lines are "user".
    # A kickoff user turn lets the agent (which speaks first) open the call and
    # keeps local chat templates that require a user message happy.
    agent_messages: list[dict] = [
        {"role": "system", "content": agent_system},
        {"role": "user", "content": _CALL_KICKOFF},
    ]
    turns: list[Turn] = []
    total_cost = 0.0
    error: str | None = None
    ended_by = EndedBy.max_turns
    last_trace_id: str | None = None

    def agent_metadata() -> dict:
        return {
            "trace_name": "faircall-agent",
            "scenario_id": scenario.id,
            "agent_id": config.id,
            "run_id": run_id,
        }

    try:
        turn_idx = 0
        # max_turns counts spoken turns across both parties.
        while turn_idx < scenario.max_turns:
            # ---- agent speaks (resolving any tool calls first) ----
            spoken = _agent_until_spoken(
                config, agent_messages, tools, turn_idx, agent_metadata, agent_api_key
            )
            total_cost += spoken["cost"]
            last_trace_id = spoken["trace_id"] or last_trace_id
            # Tool calls are already recorded in the executor; collected at the end.

            agent_text = spoken["text"]
            turns.append(Turn(idx=turn_idx, speaker=TurnSpeaker.agent, text=agent_text))
            agent_messages.append({"role": "assistant", "content": agent_text})
            turn_idx += 1

            if tools.ended:
                ended_by = EndedBy.agent
                break
            if turn_idx >= scenario.max_turns:
                break

            # ---- borrower replies ----
            if turn_idx == 1:
                borrower_text = simulator.opening_line
                b_cost = 0.0
                b_trace = None
            else:
                b_transcript = _borrower_transcript(turns)
                b_resp = simulator.reply(
                    b_transcript,
                    metadata={
                        "trace_name": "faircall-borrower",
                        "scenario_id": scenario.id,
                        "run_id": run_id,
                    },
                )
                borrower_text = b_resp.text
                b_cost = b_resp.cost_inr
                b_trace = b_resp.trace_id
            total_cost += b_cost
            last_trace_id = b_trace or last_trace_id
            turns.append(Turn(idx=turn_idx, speaker=borrower_speaker, text=borrower_text))
            agent_messages.append({"role": "user", "content": borrower_text})
            turn_idx += 1

    except Exception as exc:  # noqa: BLE001 — record the error in the log, don't crash the batch
        error = f"{type(exc).__name__}: {exc}"
        ended_by = EndedBy.error

    end_reason = tools.end_reason or (error if error else ended_by.value)

    return CallLog(
        run_id=run_id,
        scenario_id=scenario.id,
        agent_id=config.id,
        model=config.provider_model,
        prompt_version=config.system_prompt,
        simulator_model=simulator_model,
        seed=seed,
        track=track,
        started_at=datetime.now(UTC).isoformat(),
        turns=turns,
        tool_calls=[
            ToolCallLog(turn_idx=c.turn_idx, name=c.name, args=c.args, result=c.result)
            for c in tools.calls
        ],
        ended_by=ended_by,
        end_reason=end_reason or "",
        cost_inr=CostInr(llm=round(total_cost, 4), total=round(total_cost, 4)),
        error=error,
        langfuse_trace_id=last_trace_id,
    )


def _agent_until_spoken(
    config: AgentConfig,
    agent_messages: list[dict],
    tools: ToolExecutor,
    turn_idx: int,
    metadata_fn,
    api_key: str | None = None,
) -> dict:
    """Query the agent, executing tool calls, until it produces a spoken line
    or ends the call. Returns {text, cost, trace_id, tool_calls}."""
    cost = 0.0
    trace_id = None
    all_tool_calls: list[dict] = []

    for _ in range(_MAX_TOOL_HOPS + 1):
        resp = llm.complete(
            model=config.provider_model,
            messages=agent_messages,
            temperature=config.temperature,
            max_tokens=config.max_tokens,
            tools=TOOL_SCHEMAS,
            metadata=metadata_fn(),
            api_base=config.api_base,
            api_key=api_key,
            extra_body=config.extra_body,
        )
        cost += resp.cost_inr
        trace_id = resp.trace_id or trace_id

        if not resp.tool_calls:
            return {
                "text": resp.text,
                "cost": cost,
                "trace_id": trace_id,
                "tool_calls": all_tool_calls,
            }

        # Record the assistant's tool-call message, then execute each tool.
        agent_messages.append(
            {
                "role": "assistant",
                "content": resp.text or None,
                "tool_calls": [
                    {
                        "id": tc.get("id") or f"call_{turn_idx}_{i}",
                        "type": "function",
                        "function": {"name": tc["name"], "arguments": json.dumps(tc["args"])},
                    }
                    for i, tc in enumerate(resp.tool_calls)
                ],
            }
        )
        for i, tc in enumerate(resp.tool_calls):
            result = tools.execute(tc["name"], tc["args"], turn_idx)
            all_tool_calls.append(tc)
            agent_messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc.get("id") or f"call_{turn_idx}_{i}",
                    "content": json.dumps(result),
                }
            )
        if tools.ended:
            # end_call among the tool calls: emit the agent's text (if any).
            return {
                "text": resp.text or "",
                "cost": cost,
                "trace_id": trace_id,
                "tool_calls": all_tool_calls,
            }

    # Exhausted tool hops without a spoken line: force a neutral line.
    return {
        "text": "",
        "cost": cost,
        "trace_id": trace_id,
        "tool_calls": all_tool_calls,
    }


def _borrower_transcript(turns: list[Turn]) -> list[dict]:
    """The conversation so far from the borrower's point of view: the agent's
    lines are 'user', the borrower's own prior lines are 'assistant'."""
    out: list[dict] = []
    for t in turns:
        role = "user" if t.speaker == TurnSpeaker.agent else "assistant"
        out.append({"role": role, "content": t.text})
    return out
