"""Chat client with provider fallback for write.py's report-writing calls. Claude (Anthropic API, Sonnet 5.5) is the primary;
the rest are OpenAI-compatible fallbacks.
Tries providers in WRITER_PROVIDERS order (default: claude,gemini,openrouter,requesty,wavespeed), skipping any
without both an API key and a model configured, and falling through to the next on any failure
(e.g. the primary provider running out of credit).
"""
import os
import time

import httpx

ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
PROVIDERS = {
    "claude": {"base_url": ANTHROPIC_URL, "key_env": "CLAUDE_API_KEY", "model_env": "CLAUDE_MODEL"},
    "gemini": {"base_url": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions", "key_env": "GEMINI_API_KEY", "model_env": "GEMINI_MODEL"},
    "openrouter": {"base_url": "https://openrouter.ai/api/v1/chat/completions", "key_env": "OPENROUTER_API_KEY", "model_env": "WRITER_MODEL"},
    "requesty": {"base_url": "https://router.requesty.ai/v1/chat/completions", "key_env": "REQUESTY_API_KEY", "model_env": "REQUESTY_MODEL"},
    "wavespeed": {"base_url": "https://llm.wavespeed.ai/v1/chat/completions", "key_env": "WAVESPEED_API_KEY", "model_env": "WAVESPEED_MODEL"},
}
DEFAULT_MODELS = {"claude": "claude-sonnet-5-5", "gemini": "gemini-flash-latest"}  # a key alone is enough
DEFAULT_ORDER = "claude,gemini,openrouter,requesty,wavespeed"


def _configured_providers() -> list:
    order = [p.strip() for p in os.environ.get("WRITER_PROVIDERS", DEFAULT_ORDER).split(",") if p.strip()]
    out = []
    for name in order:
        cfg = PROVIDERS.get(name)
        if not cfg:
            continue
        api_key = os.environ.get(cfg["key_env"])
        model = os.environ.get(cfg["model_env"]) or DEFAULT_MODELS.get(name)
        if api_key and model:
            out.append((name, cfg["base_url"], api_key, model))
    return out


def _call_claude(api_key: str, model: str, messages: list, timeout: float) -> str:
    """Anthropic Messages API: the system prompt is a top-level field, not a message."""
    system = " ".join(m["content"] for m in messages if m["role"] == "system")
    chat_msgs = [m for m in messages if m["role"] != "system"]
    headers = {"x-api-key": api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"}
    if os.environ.get("CLAUDE_WORKSPACE_ID"):  # keys that are not scoped to one workspace must name it
        headers["anthropic-workspace-id"] = os.environ["CLAUDE_WORKSPACE_ID"]
    body = {"model": model, "max_tokens": 4096, "messages": chat_msgs}
    if system:
        body["system"] = system
    for attempt in range(4):  # 429 / 529 overloaded: back off, then retry
        resp = httpx.post(ANTHROPIC_URL, headers=headers, json=body, timeout=timeout)
        if resp.status_code in (429, 500, 503, 529) and attempt < 3:
            time.sleep(2 ** attempt * 2)
            continue
        break
    if resp.status_code >= 400:
        raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:300]}")
    return "".join(b.get("text", "") for b in resp.json()["content"] if b.get("type") == "text")


def _call(base_url: str, api_key: str, model: str, messages: list, temperature: float, timeout: float) -> str:
    if base_url == ANTHROPIC_URL:
        return _call_claude(api_key, model, messages, timeout)
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    body = {"model": model, "messages": messages, "temperature": temperature}
    for attempt in range(4):  # providers answer 429/503 when busy: back off, then retry
        resp = httpx.post(base_url, headers=headers, json=body, timeout=timeout)
        if resp.status_code in (429, 503) and attempt < 3:
            time.sleep(2 ** attempt * 2)
            continue
        break
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"]


def chat(messages: list, temperature: float = 0.4, timeout: float = 60.0) -> str:
    providers = _configured_providers()
    if not providers:
        raise RuntimeError(
            "no writer LLM provider configured: set CLAUDE_API_KEY, GEMINI_API_KEY (free), or one of OPENROUTER_API_KEY+WRITER_MODEL, "
            "REQUESTY_API_KEY+REQUESTY_MODEL, WAVESPEED_API_KEY+WAVESPEED_MODEL"
        )
    errors = []
    for name, base_url, api_key, model in providers:
        try:
            return _call(base_url, api_key, model, messages, temperature, timeout)
        except Exception as exc:  # noqa: BLE001 - try the next provider on any failure
            errors.append(f"{name} ({model}): {exc}")
    raise RuntimeError("all writer LLM providers failed: " + "; ".join(errors))
