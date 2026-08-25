"""Small OpenAI-only response layer with deterministic offline fallback."""
from __future__ import annotations

import os
import json
import re
import time
from typing import Any

from dotenv import load_dotenv

from logger_config import log_event

load_dotenv()

UNSUPPORTED_INFERENCE_PATTERNS = [
    r"\bconvenien(?:t|ce)\b", r"guest satisfaction", r"quality accommodation",
    r"scenic views?", r"reasonable for the distance", r"proceed with (?:the )?booking",
    r"(?:proceed|continue) to book", r"book this (?:option|stay|hotel|trip)",
]


def contains_unsupported_inference(text: str) -> bool:
    """Detect presentation claims that are not supplied by TripFlow tools."""
    return any(re.search(pattern, text, re.I) for pattern in UNSUPPORTED_INFERENCE_PATTERNS)


def openai_available() -> bool:
    return bool(os.getenv("OPENAI_API_KEY"))


def _verified_fallback(agent: str, facts: str, evidence: list[dict[str, Any]]) -> str:
    """Readable, detailed response when the LLM is unavailable."""
    try:
        plan = json.loads(facts)
    except Exception:
        return facts
    title = plan.get("name") or plan.get("mode") or plan.get("destination") or plan.get("status") or "Verified option"
    lines = [f"## Recommendation", f"- **{title}**", "", "## Why this fits"]
    lines.extend(f"- {item}" for item in plan.get("why", ["Selected from verified TripFlow catalogue data."]))
    lines.extend(["", "## Preferences considered"])
    lines.extend(f"- {item}" for item in plan.get("preferences_considered", ["The preferences supplied with this request."]))
    lines.extend(["", "## Key verified details"])
    skip = {"why", "preferences_considered", "explanation", "rejected", "days"}
    for key, value in plan.items():
        if key in skip or value in (None, "") or isinstance(value, (dict, list)):
            continue
        display = (f"₹{value:,.0f}" if isinstance(value, (int, float))
                   and any(word in key for word in ["cost", "budget", "remaining", "contingency"])
                   else value)
        lines.append(f"- **{key.replace('_', ' ').title()}:** {display}")
    if isinstance(plan.get("days"), list):
        lines.extend(["", "## Day-by-day plan"])
        for day in plan["days"]:
            activities = ", ".join(x.get("name", "Activity") for x in day.get("activities", []))
            lines.append(f"- **Day {day.get('day')}:** {activities} (estimated activities cost: ₹{day.get('daily_cost', 0):,.0f})")
    lines.extend(["", "## Evidence used"])
    seen = set()
    for item in evidence:
        name = item.get("document", "TripFlow knowledge base")
        if name not in seen:
            lines.append(f"- {name}")
            seen.add(name)
    lines.extend(["", "## Human decision", f"- Review this {agent.replace(' Agent', '').lower()} recommendation. Accept it or request another option with specific feedback."])
    return "\n".join(lines)


def compose_response(agent: str, query: str, facts: str, evidence: list[dict[str, Any]] | None = None) -> str:
    """Ask OpenAI to explain verified travel facts without inventing operational values."""
    evidence = evidence or []
    if not openai_available():
        return _verified_fallback(agent, facts, evidence)
    started = time.perf_counter()
    try:
        from langchain_openai import ChatOpenAI
        model_name = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")
        llm = ChatOpenAI(model=model_name, temperature=0.1)
        source_text = "\n".join(
            f"- {item.get('document')} p.{item.get('page')}: {item.get('text')}" for item in evidence
        ) or "No policy evidence was required."
        message = llm.invoke([
            ("system", "You are a TripFlow AI specialist. Produce a clear, substantial and decision-ready explanation. "
             "Use only verified facts and evidence; never invent prices, availability, dates, ratings or policy rules. "
             "Discuss only the current agent's decision. Preferences belonging to later agents must be described as "
             "retained constraints, never as already selected travel, stays, meals or accessibility guarantees. "
             "Do not call estimated_destination_cost the complete trip cost. Do not claim that food, accessibility, "
             "weather or provider amenities are available unless the verified facts explicitly confirm them; instead "
             "state that they require verification by the responsible later agent or provider. "
             "The option named in Recommendation must exactly match the current verified plan name, mode or destination. "
             "Never recommend a different item merely because it appears in feedback, query text or rejection history. "
             "If a requested option is unavailable, clearly explain the mismatch while keeping the verified selected option consistent. "
             "TripFlow provides planning recommendations only: never claim that it can book, reserve, purchase or confirm an option. "
             "Do not infer that an area is central, convenient, scenic, comfortable or suitable merely from its name, mode, rating or location. "
             "Do not translate a rating into guest satisfaction unless the verified facts explicitly say so. "
             "For stay recommendations, state the verified duration_source whenever explaining the number of nights, and compare a nightly price "
             "only with a nightly budget; do not imply that the complete stay total meets an unspecified total-trip budget. "
             "Use these exact Markdown sections with concise bullet points: Recommendation, Why this fits, "
             "Preferences considered, Key verified details, Evidence used, Human decision. For an itinerary, "
             "also include a Day-by-day plan. Explicitly connect the recommendation to every supplied preference, "
             "mention any limitation or mismatch, and explain how revision feedback changed the option. Aim for "
             "roughly 180-320 words, while keeping calculated facts unchanged."),
            ("human", f"Agent: {agent}\nTraveller question: {query}\nVerified facts:\n{facts}\nEvidence:\n{source_text}"),
        ])
        usage = getattr(message, "usage_metadata", None) or {}
        input_tokens = usage.get("input_tokens", 0)
        output_tokens = usage.get("output_tokens", 0)
        estimated_cost = (
            input_tokens * float(os.getenv("OPENAI_INPUT_COST_PER_1M", "0")) / 1_000_000
            + output_tokens * float(os.getenv("OPENAI_OUTPUT_COST_PER_1M", "0")) / 1_000_000
        )
        content = str(message.content)
        log_event("llm_call", {
            "agent": agent, "model": model_name,
            "latency_ms": round((time.perf_counter() - started) * 1000, 2),
            "input_tokens": input_tokens, "output_tokens": output_tokens,
            "estimated_cost_usd": round(estimated_cost, 8), "success": True,
        })
        if contains_unsupported_inference(content):
            log_event("output_guardrail", {
                "agent": agent, "action": "structured_fallback",
                "reason": "unsupported descriptive or booking claim", "success": True,
            })
            return _verified_fallback(agent, facts, evidence)
        return content
    except Exception as exc:
        log_event("llm_call", {
            "agent": agent, "latency_ms": round((time.perf_counter() - started) * 1000, 2),
            "success": False, "error": str(exc),
        })
        return _verified_fallback(agent, facts, evidence) + "\n\n_OpenAI was unavailable; a structured verified explanation is shown._"
