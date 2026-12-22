#!/usr/bin/env python3
"""Run the MathDoc QA agent v1 vs v2 comparison and write metrics JSON.

Usage:
  GEMINI_API_KEY=... python3 run_demo.py              # both versions
  GEMINI_API_KEY=... python3 run_demo.py --version v2 --limit 1
  SENTRY_DSN=... GEMINI_API_KEY=... python3 run_demo.py   # + Sentry traces

Without SENTRY_DSN everything still runs; spans are recorded in the
metrics file. Without a model key the run fails loudly per question and
the errors land in the metrics (no fabricated numbers).
"""

import argparse
import datetime
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from mathdoc_qa import tracing
from mathdoc_qa.agent import run_question
from mathdoc_qa.data import QUESTIONS
from mathdoc_qa.tools import search_sections, tokenize_v1, tokenize_v2


def retrieval_probe():
    """Local (no model call) demonstration of the symbol-only query bug:
    the v1 tokenizer drops '√', so retrieval returns nothing; v2 expands
    the symbol to words and finds the radicals section."""
    query = "√"
    return {
        "query": query,
        "v1_tokenizer_hits": [h["id"] for h in
                              search_sections(query, tokenizer=tokenize_v1)],
        "v2_tokenizer_hits": [h["id"] for h in
                              search_sections(query, tokenizer=tokenize_v2)],
    }


def summarise(results):
    summary = {}
    for version in ("v1", "v2"):
        rows = [r for r in results if r["version"] == version]
        if not rows:
            continue
        def total(key):
            values = [r[key] for r in rows if r.get(key) is not None]
            return sum(values) if values else None
        summary[version] = {
            "questions": len(rows),
            "input_tokens_total": total("input_tokens"),
            "output_tokens_total": total("output_tokens"),
            "total_tokens_total": total("total_tokens"),
            "latency_ms_total": total("latency_ms"),
            "tool_calls_total": sum(len(r["tool_calls"]) for r in rows),
            "errors_total": sum(len(r["errors"]) for r in rows),
            "lint_findings_total": sum(len(r["lint_findings"]) for r in rows),
            "cost_usd_actual_free_tier": 0.0,
        }
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", choices=["v1", "v2", "both"],
                        default="both")
    parser.add_argument("--limit", type=int, default=None,
                        help="only run the first N questions")
    parser.add_argument("--model", default=None)
    parser.add_argument("--out", default=None,
                        help="metrics JSON path (default results/<ts>.json)")
    args = parser.parse_args()

    sentry_on = tracing.init_tracing()
    questions = QUESTIONS[:args.limit] if args.limit else QUESTIONS
    versions = ["v1", "v2"] if args.version == "both" else [args.version]

    results = []
    for version in versions:
        for question in questions:
            print(f"[{version}] {question['id']} ...", flush=True)
            row = run_question(version, question, model=args.model)
            results.append(row)
            print(f"    tokens in={row.get('input_tokens')} "
                  f"out={row.get('output_tokens')} "
                  f"latency={row['latency_ms']}ms "
                  f"lint={len(row['lint_findings'])} "
                  f"errors={row['errors']}")

    tracing.flush()
    payload = {
        "generated_at": datetime.datetime.now(
            datetime.timezone.utc).isoformat(),
        "sentry_enabled": sentry_on,
        "retrieval_probe_symbol_only_query": retrieval_probe(),
        "summary": summarise(results),
        "results": results,
        "local_span_log": tracing.LOCAL_SPANS,
    }
    out = args.out or os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "results",
        "metrics-" + datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        + ".json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)
    print(f"\nSummary: {json.dumps(payload['summary'], indent=2)}")
    print(f"Metrics written to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
