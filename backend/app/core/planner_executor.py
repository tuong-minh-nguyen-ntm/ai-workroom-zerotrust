"""Planner–Executor Orchestrator with structured JSON plans & parallel read-only execution.

Inspired by Antigravity's Orchestrator pattern:
1. A reasoning-focused Planner decomposes a complex prompt into a validated JSON step list.
2. Independent read-only steps execute concurrently (`asyncio.gather`).
3. A fast Executor synthesizes the final response from step outputs.
"""
from __future__ import annotations

import asyncio
import json
import re
import time
from typing import Any, Awaitable, Callable

from pydantic import BaseModel, Field, ValidationError


class PlanStep(BaseModel):
    step_id: str = Field(..., min_length=1, max_length=32)
    title: str = Field(..., min_length=1, max_length=120)
    instruction: str = Field(..., min_length=1, max_length=1200)
    role: str = Field(default="executor", pattern="^(planner|executor|verifier)$")
    read_only: bool = True
    depends_on: list[str] = Field(default_factory=list)


class ExecutionPlan(BaseModel):
    goal: str = Field(..., min_length=1, max_length=400)
    thinking_level: str = Field(default="balanced", pattern="^(fast|balanced|deep)$")
    steps: list[PlanStep] = Field(..., min_length=1, max_length=6)


PLANNER_SYSTEM_PROMPT = (
    "You are the Planner in a Planner-Executor multi-agent orchestrator. "
    "Return ONLY valid JSON matching this schema (no markdown fences, no prose):\n"
    '{"goal":"...","thinking_level":"balanced","steps":[{"step_id":"s1","title":"...","instruction":"...","role":"executor","read_only":true,"depends_on":[]}]}\n'
    "Use 2 to 4 concise steps. Mark independent analysis/research steps with read_only=true and empty depends_on."
)


def _extract_json_block(raw: str) -> str:
    txt = (raw or "").strip()
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", txt, re.DOTALL | re.IGNORECASE)
    if m:
        return m.group(1)
    start = txt.find("{")
    end = txt.rfind("}")
    if start != -1 and end > start:
        return txt[start : end + 1]
    return txt


def parse_or_fallback_plan(raw_planner_output: str, user_prompt: str, thinking_level: str = "balanced") -> ExecutionPlan:
    try:
        data = json.loads(_extract_json_block(raw_planner_output))
        return ExecutionPlan.model_validate(data)
    except (ValueError, ValidationError):
        return ExecutionPlan(
            goal=user_prompt[:200],
            thinking_level=thinking_level if thinking_level in ("fast", "balanced", "deep") else "balanced",
            steps=[
                PlanStep(
                    step_id="s1",
                    title="Analyze requirements",
                    instruction=f"Break down the key technical requirements and constraints for: {user_prompt[:500]}",
                    role="executor",
                    read_only=True,
                ),
                PlanStep(
                    step_id="s2",
                    title="Draft solution & risks",
                    instruction=f"Propose a practical solution and identify edge cases/risks for: {user_prompt[:500]}",
                    role="verifier",
                    read_only=True,
                ),
            ],
        )


async def run_planner_executor(
    prompt: str,
    *,
    planner_fn: Callable[[str], Awaitable[str]],
    executor_fn: Callable[[str], Awaitable[str]],
    thinking_level: str = "balanced",
) -> dict[str, Any]:
    t0 = time.perf_counter()
    planner_prompt = f"{PLANNER_SYSTEM_PROMPT}\n\nUser request:\n{prompt}"
    raw_plan = await planner_fn(planner_prompt)
    plan = parse_or_fallback_plan(raw_plan, prompt, thinking_level=thinking_level)

    # Wave 1: run independent read-only steps in parallel
    wave1 = [s for s in plan.steps if s.read_only and not s.depends_on]
    remaining = [s for s in plan.steps if s not in wave1]

    step_results: dict[str, dict[str, Any]] = {}

    async def _exec_step(step: PlanStep, context_text: str = "") -> dict[str, Any]:
        st0 = time.perf_counter()
        sub_prompt = (
            f"Step [{step.step_id}] {step.title} ({step.role}):\n"
            f"{step.instruction}"
            + (f"\n\nPrior context:\n{context_text[:2500]}" if context_text else "")
        )
        out = await executor_fn(sub_prompt)
        return {
            "step_id": step.step_id,
            "title": step.title,
            "role": step.role,
            "read_only": step.read_only,
            "output": out,
            "latency_ms": round((time.perf_counter() - st0) * 1000.0, 1),
        }

    if wave1:
        w1_outputs = await asyncio.gather(*(_exec_step(s) for s in wave1))
        for r in w1_outputs:
            step_results[r["step_id"]] = r

    # Wave 2: dependent or non-read-only steps sequentially
    for step in remaining:
        dep_ctx = "\n\n".join(
            f"[{d}] {step_results[d]['output']}" for d in step.depends_on if d in step_results
        )
        res = await _exec_step(step, context_text=dep_ctx)
        step_results[res["step_id"]] = res

    ordered = [step_results[s.step_id] for s in plan.steps if s.step_id in step_results]
    synth_input = (
        f"Goal: {plan.goal}\n\n"
        + "\n\n".join(f"### {r['title']} ({r['role']})\n{r['output']}" for r in ordered)
        + "\n\nSynthesize a single, crisp, actionable final answer."
    )
    final_answer = await executor_fn(synth_input)

    return {
        "ok": True,
        "goal": plan.goal,
        "thinking_level": plan.thinking_level,
        "parallel_wave_size": len(wave1),
        "steps": ordered,
        "final_answer": final_answer,
        "total_latency_ms": round((time.perf_counter() - t0) * 1000.0, 1),
    }
