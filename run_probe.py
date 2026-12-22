#!/usr/bin/env python3
"""Traced retrieval probe: run the real search_sections tool with the
symbol-only query '√' under the v1 and v2 tokenizers, wrapped in the
same gen_ai spans the agent uses, so the empty v1 result is visible in
Sentry as a real trace (clearly labelled probe-v1 / probe-v2).
DSN comes from the environment; never printed."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mathdoc_qa import tracing  # noqa: E402
from mathdoc_qa.tools import search_sections, tokenize_v1, tokenize_v2  # noqa: E402


def main():
    if not tracing.init_tracing():
        print("SENTRY_DSN not set; aborting probe")
        return 1
    for version, tokenizer in (("probe-v1", tokenize_v1),
                               ("probe-v2", tokenize_v2)):
        with tracing.invoke_agent_span("mathdoc-qa", version,
                                       "probe-symbol-only-query"):
            with tracing.tool_span(
                    "search_sections",
                    {"query": "√", "tokenizer": tokenizer.__name__}) as span:
                hits = search_sections("√", tokenizer=tokenizer)
                span.set("tool.result.count", len(hits))
                span.set("tool.result.section_ids",
                         ",".join(h["id"] for h in hits))
        print(version, "hits:", [h["id"] for h in hits])
    tracing.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
