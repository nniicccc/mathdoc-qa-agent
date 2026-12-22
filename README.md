# MathDoc QA — a small agent, traced with Sentry

A reproducible demo built for the DEV × Sentry Agent Tracing Challenge
(`#sentrychallenge`). It answers questions about a **synthetic** math
worksheet (invented data, no real students) and traces every step —
agent invocation, tool calls, model call, token usage — as Sentry
`gen_ai.*` spans.

## The agent

For each question the agent:

1. builds context — **v1** sends the entire worksheet to the model;
   **v2** first retrieves only the relevant sections (`search_sections`),
2. lints the notation of the section in question (`symbol_lint`),
3. grounds the numeric claim with a safe AST-whitelist calculator
   (`calculate`),
4. asks Gemini to answer from the context + tool results.

Both versions run the same questions, same model, same generation
settings, so the metrics isolate the context strategy.

## Bugs the traces (and tests) expose

- **Symbol-only retrieval returned nothing.** The v1 tokenizer kept only
  ASCII letters, so the query `√` produced zero tokens and retrieval
  silently returned an empty context. v2 expands math symbols to words
  (`√` → `sqrt radical root`) and scores by term frequency.
- **The v1 linter missed an unclosed radical.** It only compared total
  `{` vs `}` counts; a stray `}` elsewhere in the section compensated for
  `\sqrt{2` never closing, so it reported "no findings". v2 tracks brace
  depth per construct and reports `unclosed-sqrt` with its character
  position, plus nested fractions and ambiguous chained division
  (`1/2/3`).

Both are covered by offline tests, and the run metrics include a
`retrieval_probe_symbol_only_query` section showing v1 vs v2 hits.

## Setup

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt        # only sentry-sdk; agent is stdlib
cp .env.example .env                   # then fill in your keys
export GEMINI_API_KEY=...              # https://aistudio.google.com/apikey
export SENTRY_DSN=...                  # optional; omit to run locally only
```

## Run

```bash
python3 run_demo.py                    # v1 + v2, all 4 questions (8 model calls)
python3 run_demo.py --version v2 --limit 1   # one question, one model call
python3 run_probe.py                   # traced √ retrieval probe (v1 empty vs v2 hits)
python3 -m unittest discover -s tests -v     # offline tests, no key needed
```

Output: a timestamped JSON in `results/` with per-question latency,
input/output/total tokens (from the API's own `usageMetadata`), tool
calls, lint findings, errors, the local span log, and a v1-vs-v2 summary.
With `SENTRY_DSN` set, the same spans are sent to Sentry
(`gen_ai.invoke_agent` transaction → `gen_ai.execute_tool` /
`gen_ai.chat` child spans, token usage attached to the chat span).

## Cost honesty

The demo runs on the Gemini free tier, so actual spend is **$0** and the
metrics say so. A dollar estimate is only produced if you explicitly set
`GEMINI_PRICE_INPUT_PER_1M_USD`, `GEMINI_PRICE_OUTPUT_PER_1M_USD` and
`GEMINI_PRICING_SOURCE` (name where the prices came from); otherwise the
estimate field is `null` rather than an invented number.

## Layout

```
mathdoc_qa/data.py           synthetic worksheet + questions
mathdoc_qa/tools.py          retrieval, calculator, linter (v1 + v2)
mathdoc_qa/gemini_client.py  stdlib Gemini client, usageMetadata capture
mathdoc_qa/tracing.py        manual gen_ai spans, local log fallback
mathdoc_qa/agent.py          v1/v2 orchestration + metrics
run_demo.py                  CLI + comparison summary
run_probe.py                 traced symbol-only retrieval probe
tests/test_tools.py          offline tests
DEV_ARTICLE_DRAFT.md         article skeleton (placeholders for real runs)
```
