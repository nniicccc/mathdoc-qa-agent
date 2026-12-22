"""MathDoc QA agent, two versions, same questions.

v1 (baseline): sends the ENTIRE worksheet to the model on every question
    and uses the naive linter.
v2 (fixed):    retrieves only the relevant sections first, uses the
    symbol-aware tokenizer and the construct-aware linter.

Both versions call the same local tools (calculator, linter; v2 adds
retrieval) and the same model with the same generation settings, so the
token/latency difference in the metrics is attributable to the context
strategy, not to a model change. Tool orchestration is deterministic
code; the model answers grounded in tool output. Every step is wrapped
in a gen_ai span (see tracing.py).
"""

import os
import time

from . import tracing
from .data import full_worksheet, section_by_id
from .gemini_client import DEFAULT_MODEL, GeminiError, generate
from .tools import calculate, lint_v1, lint_v2, search_sections

SYSTEM = (
    "You are a QA assistant for a math worksheet. Answer using only the "
    "worksheet text and tool results provided. Be concise (under 120 "
    "words). State the numeric result, then state any typesetting defect "
    "the lint tool reported, or say none was reported."
)


def _cost_estimate(input_tokens, output_tokens):
    """Dollar estimate ONLY when the operator supplies explicit pricing
    via env vars with a named source. Default: no invented numbers --
    the demo runs on the Gemini free tier, so actual spend is $0."""
    price_in = os.environ.get("GEMINI_PRICE_INPUT_PER_1M_USD")
    price_out = os.environ.get("GEMINI_PRICE_OUTPUT_PER_1M_USD")
    source = os.environ.get("GEMINI_PRICING_SOURCE")
    if not (price_in and price_out and source):
        return None, None
    if input_tokens is None or output_tokens is None:
        return None, source
    estimate = (input_tokens * float(price_in)
                + output_tokens * float(price_out)) / 1_000_000
    return round(estimate, 6), source


def run_question(version: str, question: dict, model: str = None) -> dict:
    model = model or os.environ.get("GEMINI_MODEL", DEFAULT_MODEL)
    result = {
        "version": version,
        "question_id": question["id"],
        "model": model,
        "tool_calls": [],
        "errors": [],
    }
    started = time.perf_counter()
    with tracing.invoke_agent_span("mathdoc-qa", version, question["id"]):

        # --- context: full worksheet (v1) vs retrieved sections (v2) ---
        retrieved_ids = []
        if version == "v2":
            with tracing.tool_span(
                    "search_sections",
                    {"query": question["question"], "top_k": 2}) as span:
                hits = search_sections(question["question"], top_k=2)
                retrieved_ids = [h["id"] for h in hits]
                span.set("tool.result.count", len(hits))
                span.set("tool.result.section_ids", ",".join(retrieved_ids))
            result["tool_calls"].append("search_sections")
            if hits:
                context = "\n\n".join(
                    f"## {h['title']} [{h['id']}]\n{h['body']}" for h in hits)
            else:
                # Honest failure path: retrieval found nothing, the model
                # is told so, and the empty result is in the trace.
                context = "(retrieval returned no sections)"
                result["errors"].append("retrieval_empty")
        else:
            context = full_worksheet()
        result["retrieved_section_ids"] = retrieved_ids
        result["context_chars"] = len(context)

        # --- lint the section the question asks about ---
        lint_fn = lint_v1 if version == "v1" else lint_v2
        section = section_by_id(question["lint_section"])
        with tracing.tool_span(
                "symbol_lint",
                {"section": section["id"], "linter": lint_fn.__name__}) as span:
            findings = lint_fn(section["body"])
            span.set("tool.result.finding_count", len(findings))
            span.set("tool.result.finding_kinds",
                     ",".join(f["kind"] for f in findings))
        result["tool_calls"].append("symbol_lint")
        result["lint_findings"] = findings

        # --- calculator grounds the numeric claim ---
        with tracing.tool_span(
                "calculate",
                {"expression": question["check_expr"]}) as span:
            try:
                value = calculate(question["check_expr"])
                span.set("tool.result.value", value)
            except (ValueError, ZeroDivisionError) as exc:
                value = None
                result["errors"].append(f"calculator: {exc}")
                span.set("tool.result.error", str(exc))
        result["tool_calls"].append("calculate")
        result["calculator"] = {"expression": question["check_expr"],
                                "value": value}

        # --- model call ---
        prompt = (
            f"{SYSTEM}\n\nWORKSHEET CONTEXT:\n{context}\n\n"
            f"TOOL RESULTS:\n"
            f"- calculator: {question['check_expr']} = {value}\n"
            f"- lint ({lint_fn.__name__}) on section "
            f"'{section['id']}': {findings if findings else 'no findings'}\n\n"
            f"QUESTION: {question['question']}"
        )
        try:
            with tracing.chat_span(model) as span:
                completion = generate(prompt, model=model)
                span.set("gen_ai.usage.input_tokens",
                         completion["input_tokens"])
                span.set("gen_ai.usage.output_tokens",
                         completion["output_tokens"])
                span.set("gen_ai.response.finish_reason",
                         completion["finish_reason"])
            result["answer"] = completion["text"]
            result["finish_reason"] = completion["finish_reason"]
            result["model_latency_ms"] = completion["latency_ms"]
            result["input_tokens"] = completion["input_tokens"]
            result["output_tokens"] = completion["output_tokens"]
            result["thoughts_tokens"] = completion["thoughts_tokens"]
            result["total_tokens"] = completion["total_tokens"]
        except GeminiError as exc:
            result["errors"].append(f"model: {exc}")
            result["answer"] = None

    result["latency_ms"] = round((time.perf_counter() - started) * 1000, 1)
    estimate, source = _cost_estimate(result.get("input_tokens"),
                                      result.get("output_tokens"))
    result["cost_usd_actual_free_tier"] = 0.0
    result["cost_usd_estimate"] = estimate
    result["cost_pricing_source"] = source
    return result
