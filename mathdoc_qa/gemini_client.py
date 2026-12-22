"""Minimal Gemini generateContent client (stdlib only).

Public path: set GEMINI_API_KEY and the key is sent in the
``x-goog-api-key`` header. The key is never printed or stored.

Local path (optional, only on the author's machine): if GEMINI_API_KEY is
unset but the registered ``custom.gemini`` connector helper is importable,
requests go through its surrogate-credential mechanism, so the real key
never appears in this process either. Anyone reproducing the demo just
uses GEMINI_API_KEY; nothing else changes.
"""

import json
import os
import time
import urllib.error
import urllib.request

BASE = "https://generativelanguage.googleapis.com/v1beta"
ALLOWED_HOSTS = ["generativelanguage.googleapis.com"]
DEFAULT_MODEL = "gemini-3.5-flash-lite"


class GeminiError(RuntimeError):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise GeminiError("redirect refused, verify the endpoint")


def _post(path: str, payload: dict, timeout: int = 120) -> dict:
    url = BASE + path
    body = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(url, data=body, method="POST")
    request.add_header("Content-Type", "application/json")

    api_key = os.environ.get("GEMINI_API_KEY")
    if api_key:
        request.add_header("x-goog-api-key", api_key)
    else:
        # Local-only fallback: registered connector surrogate. Imported
        # lazily so the public code path has no dependency on it.
        try:
            import sys
            sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
            from dynamic_credentials import (add_surrogate_to_request,
                                             ensure_allowed_url)
        except ImportError as exc:
            raise GeminiError(
                "GEMINI_API_KEY is not set and the local custom.gemini "
                "connector helper is not available") from exc
        ensure_allowed_url(url, ALLOWED_HOSTS)
        add_surrogate_to_request(request, "custom.gemini",
                                 allowed_hosts=ALLOWED_HOSTS)

    try:
        with urllib.request.build_opener(_NoRedirect()).open(
                request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:500]
        raise GeminiError(f"Gemini HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise GeminiError(f"Gemini request failed: {exc.reason}") from exc


def generate(prompt: str, model: str = None, max_output_tokens: int = 512,
             temperature: float = 0.0) -> dict:
    """One real model call. Returns text plus the API's own usageMetadata
    token counts and wall-clock latency. Raises GeminiError on failure."""
    model = model or os.environ.get("GEMINI_MODEL", DEFAULT_MODEL)
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": temperature,
            "maxOutputTokens": max_output_tokens,
        },
    }
    started = time.perf_counter()
    data = _post(f"/models/{model}:generateContent", payload)
    latency_ms = (time.perf_counter() - started) * 1000

    candidates = data.get("candidates") or []
    text = ""
    finish_reason = None
    if candidates:
        finish_reason = candidates[0].get("finishReason")
        text = "".join(
            part.get("text", "")
            for part in candidates[0].get("content", {}).get("parts", []))
    usage = data.get("usageMetadata") or {}
    return {
        "model": model,
        "text": text,
        "finish_reason": finish_reason,
        "latency_ms": round(latency_ms, 1),
        "input_tokens": usage.get("promptTokenCount"),
        "output_tokens": usage.get("candidatesTokenCount"),
        "thoughts_tokens": usage.get("thoughtsTokenCount"),
        "total_tokens": usage.get("totalTokenCount"),
    }
