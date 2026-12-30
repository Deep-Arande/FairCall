# Local / open-weight LLM support

**Goal:** let FairCall benchmark **local open-weight models** (served by
llama.cpp's `llama-server.exe`, or any OpenAI-compatible server) alongside cloud
API models — same scenarios, same scoring.

## Why it was easy

Every LLM call already goes through one wrapper (`llm.py`) built on LiteLLM, and
`llama-server` exposes an **OpenAI-compatible** `/v1/chat/completions` endpoint.
So a local model differs from a cloud model by just two fields: a base URL and a
(dummy) key. Nothing in the conversation loop, tools, logs, or scoring changes.

## What changed

- **`schemas.AgentConfig`** — two optional fields: `api_base` (local server URL)
  and `api_key_env` (env var holding a key, if the server needs one). When
  `api_base` is set, the model is treated as local.
- **`llm.complete`** — new `api_base` / `api_key` params, forwarded to LiteLLM.
  For local calls it injects a dummy key (`sk-local`) if none is given and
  **skips the pricing lookup (cost ₹0)**. Added `_strip_thinking()` to drop
  `<think>…</think>` blocks that reasoning models (e.g. Qwen) may inline
  (llama.cpp usually puts these in `reasoning_content`, so this is a fallback).
- **`simulator.py` / `agent/runner.py`** — thread `api_base`/`api_key` to both
  the agent and the simulator; the agent's key is resolved from
  `config.api_key_env`.
- **`runs.py` + `faircall run`** — pass a simulator endpoint through; the
  paid-run confirmation gate is **skipped when the run is fully local** (agent
  *and* simulator local ⇒ no API cost). New `--simulator-api-base` flag and
  `run_defaults.yaml` keys `simulator_api_base` / `simulator_api_key_env`.
- **`configs/agents/qwen-local.yaml`** — ready-to-use local Qwen agent config.

## VRAM-aware flow (RTX 3050, 6 GB)

The two models don't fit at once, and they don't need to:

- `faircall run`   → **Qwen agent (local, GPU)** + **Gemini borrower (cloud)** —
  one local model on the GPU.
- `faircall score` → stop Qwen, start **Llama-3.1-8B judge (local, GPU)** —
  one local model on the GPU. (Scoring is post-hoc, so agent and judge are never
  loaded together.) The judge wires in the same way in Phase 4.

Keep the **simulator on the cloud** for local-agent runs: a local agent + local
simulator would need two models loaded during the call.

## How to run a real local call

1. Start the Qwen server (see `Local_AI_Guide` / README):
   ```powershell
   & "F:\LLm Models\llamacpp\llama-server.exe" `
     -m "F:\LLm Models\Qwen3.5-4B-agent\Qwen3.5-4B-Q4_K_M.gguf" `
     -ngl 99 -c 8192 -np 1 -fa on --host 127.0.0.1 --port 8080
   ```
2. Run FairCall against it (Gemini simulator needs `GEMINI_API_KEY`):
   ```bash
   faircall run --agent configs/agents/qwen-local.yaml --scenarios seeds --runs 1
   ```

## Verification

- `pytest` → **46 passed** (4 new: endpoint forwarding + dummy key, pricing skip
  for local, `<think>` stripping, runner threads the local endpoint). No network.
- `ruff check` clean.
- Live run against the real llama.cpp server is a 🧑 step (needs the server
  running + `GEMINI_API_KEY` for the simulator).
