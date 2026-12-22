"""Manual Sentry Agent Tracing spans (gen_ai.* semantic conventions).

Span tree per question:

    gen_ai.invoke_agent            (transaction, one per question)
    ├── gen_ai.execute_tool        (search_sections / calculate / lint)
    ├── gen_ai.execute_tool
    └── gen_ai.chat                (the Gemini call, with token usage)

If SENTRY_DSN is set and sentry-sdk is installed, spans go to Sentry.
Otherwise the agent still runs and every span is recorded in a local list
that lands in the metrics JSON, so the demo is reproducible with no
account at all. Nothing is faked either way: the local log is written by
the same code path that creates the Sentry spans.
"""

import contextlib
import os
import time

try:
    import sentry_sdk
except ImportError:  # public repro without the SDK still runs
    sentry_sdk = None

LOCAL_SPANS = []
_sentry_enabled = False


def init_tracing() -> bool:
    """Initialise Sentry when SENTRY_DSN is present. Returns True when
    spans will actually be sent."""
    global _sentry_enabled
    dsn = os.environ.get("SENTRY_DSN")
    if not dsn:
        print("[tracing] SENTRY_DSN not set: local span log only")
        return False
    if sentry_sdk is None:
        print("[tracing] SENTRY_DSN set but sentry-sdk is not installed; "
              "run: pip install -r requirements.txt")
        return False
    sentry_sdk.init(
        dsn=dsn,
        traces_sample_rate=1.0,
        environment=os.environ.get("SENTRY_ENVIRONMENT", "demo"),
        release=os.environ.get("SENTRY_RELEASE", "mathdoc-qa@0.1.0"),
        send_default_pii=False,
    )
    _sentry_enabled = True
    print("[tracing] Sentry enabled (traces_sample_rate=1.0)")
    return True


def flush(timeout: float = 30.0) -> None:
    if _sentry_enabled and sentry_sdk is not None:
        sentry_sdk.flush(timeout=timeout)


class _Span:
    """Handle handed to the caller so it can attach result attributes
    (token counts, tool outcome) after the work is done."""

    def __init__(self, record, sentry_span):
        self.record = record
        self._sentry_span = sentry_span

    def set(self, key, value):
        if value is None:
            return
        self.record["attributes"][key] = value
        if self._sentry_span is not None:
            self._sentry_span.set_data(key, value)


@contextlib.contextmanager
def _span(op, name, attributes, transaction=False):
    record = {"op": op, "name": name, "attributes": dict(attributes),
              "status": "ok"}
    LOCAL_SPANS.append(record)
    started = time.perf_counter()
    sentry_cm = contextlib.nullcontext(None)
    if _sentry_enabled and sentry_sdk is not None:
        if transaction:
            sentry_cm = sentry_sdk.start_transaction(op=op, name=name)
        else:
            sentry_cm = sentry_sdk.start_span(op=op, name=name)
    with sentry_cm as sentry_span:
        handle = _Span(record, sentry_span)
        if sentry_span is not None:
            for key, value in attributes.items():
                if value is not None:
                    sentry_span.set_data(key, value)
        try:
            yield handle
        except Exception as exc:
            record["status"] = "error"
            record["error"] = f"{type(exc).__name__}: {exc}"
            if sentry_span is not None:
                sentry_span.set_status("internal_error")
            raise
        finally:
            record["duration_ms"] = round(
                (time.perf_counter() - started) * 1000, 1)


def invoke_agent_span(agent_name: str, version: str, question_id: str):
    return _span(
        "gen_ai.invoke_agent", f"invoke_agent {agent_name}",
        {"gen_ai.operation.name": "invoke_agent",
         "gen_ai.agent.name": agent_name,
         "agent.version": version,
         "question.id": question_id},
        transaction=True)


def chat_span(model: str):
    return _span(
        "gen_ai.chat", f"chat {model}",
        {"gen_ai.operation.name": "chat",
         "gen_ai.system": "gemini",
         "gen_ai.request.model": model})


def tool_span(tool_name: str, arguments: dict):
    return _span(
        "gen_ai.execute_tool", f"execute_tool {tool_name}",
        {"gen_ai.operation.name": "execute_tool",
         "gen_ai.tool.name": tool_name,
         "gen_ai.tool.call.arguments": str(arguments)[:500]})
