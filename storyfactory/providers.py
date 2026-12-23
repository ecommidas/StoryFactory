from __future__ import annotations

import json
import os
from pathlib import Path

from storyfactory.secrets import delete_secret, get_secret, set_secret

APP_DIR = Path(os.environ.get("STORY_FACTORY_HOME", Path(__file__).resolve().parents[1]))
KEYS_PATH = APP_DIR / "data" / "provider_keys.json"

# IDs are stable; model IDs/endpoints can be edited as providers evolve.
PROVIDERS = {
    "gemini": {"label": "Google Gemini", "kind": "gemini", "models": ["gemini-3.8-flash"], "free_first": True},
    "groq": {"label": "Groq", "kind": "openai", "base_url": "https://api.groq.com/openai/v1", "models": ["openai/gpt-oss-20b", "llama-3.3-70b-versatile"], "free_first": True},
    "openrouter": {"label": "OpenRouter", "kind": "openai", "base_url": "https://openrouter.ai/api/v1", "models": ["meta-llama/llama-3.3-70b-instruct:free"], "free_first": True},
    "deepseek": {"label": "DeepSeek", "kind": "openai", "base_url": "https://api.deepseek.com", "models": ["deepseek-chat"], "free_first": False},
    "qwen": {"label": "Qwen / Alibaba", "kind": "openai", "base_url": "https://dashscope-intl.aliyuncs.com/compatible-mode/v1", "models": ["qwen-flash"], "free_first": True},
    "openai": {"label": "OpenAI", "kind": "openai", "base_url": "https://api.openai.com/v1", "models": ["gpt-4.1-mini"], "free_first": False},
    "anthropic": {"label": "Anthropic Claude", "kind": "anthropic", "models": ["claude-3-5-haiku-latest"], "free_first": False},
    "xai": {"label": "xAI Grok", "kind": "openai", "base_url": "https://api.x.ai/v1", "models": ["grok-3-mini"], "free_first": False},
    "ollama": {"label": "Ollama Local", "kind": "openai", "base_url": "http://localhost:11434/v1", "models": ["qwen3.5:9b"], "free_first": True},
}


def _load_legacy_keys():
    if not KEYS_PATH.exists():
        return {}
    try:
        payload = json.loads(KEYS_PATH.read_text(encoding="utf-8"))
        return payload if isinstance(payload, dict) else {}
    except (ValueError, OSError):
        return {}


def load_keys():
    """Load protected credentials first, retaining legacy JSON read compatibility."""
    legacy = _load_legacy_keys()
    keys = {}
    for provider_id in PROVIDERS:
        protected = get_secret(f"provider:{provider_id}")
        value = protected or legacy.get(provider_id, "")
        if isinstance(value, str) and value.strip():
            keys[provider_id] = value.strip()
    return keys


def save_keys(keys):
    """Persist every non-empty key to the OS credential store.

    The legacy plaintext file is removed only after every credential write succeeds.
    This makes interrupted migrations recoverable: the old file remains available.
    """
    if not isinstance(keys, dict):
        raise TypeError("Cấu hình API key phải là dictionary.")
    pending = {}
    for provider_id in PROVIDERS:
        value = keys.get(provider_id, "")
        if value is None or not str(value).strip():
            continue
        pending[provider_id] = str(value).strip()

    for provider_id, value in pending.items():
        set_secret(f"provider:{provider_id}", value)

    # Verify writes before deleting the legacy source.
    for provider_id, value in pending.items():
        if get_secret(f"provider:{provider_id}") != value:
            raise RuntimeError(f"Không xác minh được API key của provider: {provider_id}")

    if KEYS_PATH.exists():
        KEYS_PATH.unlink()


def _read_usage(response, kind):
    usage = getattr(response, "usage", None)
    if kind == "gemini":
        usage = getattr(response, "usage_metadata", None)
        if usage is None:
            return None
        values = {
            "input_tokens": getattr(usage, "prompt_token_count", None),
            "output_tokens": getattr(usage, "candidates_token_count", None),
            "total_tokens": getattr(usage, "total_token_count", None),
        }
    elif kind == "anthropic":
        if usage is None:
            return None
        values = {
            "input_tokens": getattr(usage, "input_tokens", None),
            "output_tokens": getattr(usage, "output_tokens", None),
        }
    else:
        if usage is None:
            return None
        values = {
            "input_tokens": getattr(usage, "prompt_tokens", None),
            "output_tokens": getattr(usage, "completion_tokens", None),
            "total_tokens": getattr(usage, "total_tokens", None),
        }
    values = {key: int(value) for key, value in values.items() if value is not None}
    return values or None


def generate(provider_id, model, prompt, api_key="", temperature=0.8, max_tokens=6000,
             return_metadata=False):
    if provider_id not in PROVIDERS:
        raise ValueError(f"Provider chưa được hỗ trợ: {provider_id}")
    cfg = PROVIDERS[provider_id]
    kind = cfg["kind"]
    if kind == "gemini":
        key = api_key or os.environ.get("GEMINI_API_KEY", "")
        if not key:
            raise ValueError("Chưa nhập Gemini API key.")
        from google import genai
        client = genai.Client(api_key=key)
        response = client.models.generate_content(
            model=model, contents=prompt,
            config={"temperature": temperature, "max_output_tokens": max_tokens})
        result = (getattr(response, "text", None) or "").strip()
    elif kind == "anthropic":
        if not api_key:
            raise ValueError("Chưa nhập Anthropic API key.")
        from anthropic import Anthropic
        response = Anthropic(api_key=api_key).messages.create(
            model=model, max_tokens=max_tokens, temperature=temperature,
            messages=[{"role": "user", "content": prompt}])
        result = "".join(block.text for block in response.content if getattr(block, "type", "") == "text").strip()
    else:
        key = api_key or ("ollama" if provider_id == "ollama" else "")
        if provider_id != "ollama" and not key:
            raise ValueError(f"Chưa nhập API key cho {cfg['label']}.")
        from openai import OpenAI
        client = OpenAI(api_key=key, base_url=cfg["base_url"])
        response = client.chat.completions.create(
            model=model, messages=[{"role": "user", "content": prompt}],
            temperature=temperature, max_tokens=max_tokens)
        result = (response.choices[0].message.content or "").strip()
    if not result:
        raise RuntimeError(f"{cfg['label']} không trả về nội dung.")
    if return_metadata:
        return result, {
            "usage": _read_usage(response, kind),
            "cost": None,
            "model_version": (getattr(response, "model", None)
                              or getattr(response, "model_version", None)
                              or model),
        }
    return result
