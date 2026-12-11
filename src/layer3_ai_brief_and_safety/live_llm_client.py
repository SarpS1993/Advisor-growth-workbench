"""
===============================================================================
PLAIN-ENGLISH LOGIC GUIDE — Multi-Vendor Live AI Connector (live_llm_client.py)
===============================================================================
WHAT THIS FILE DOES:
  Connects Layer 3 (`brief_engine.py`) to ANY major live AI vendor when an
  API key is provided — either temporarily in local memory via the Web UI's
  "Connect Live AI" modal OR via a git-ignored `.env` file:
    1. Anthropic Claude  (ANTHROPIC_API_KEY)
    2. Google Gemini     (GEMINI_API_KEY)
    3. OpenAI            (OPENAI_API_KEY)
    4. Custom / Azure / ING Private Cloud Gateway (CUSTOM_LLM_BASE_URL + KEY)

DOES IT USE AI?
  YES — strictly when a user configures a live provider key. Without a key,
  the workbench runs 100% offline in deterministic grounded mode.

SECURITY GUARANTEES:
  - Session keys entered in the UI live ONLY in local process RAM (never
    written to disk, never logged, never returned in any API response).
  - Every single live AI output STILL passes through Layer 2 rules and our
    deterministic Post-LLM Output Validator (`output_validator.py`) before
    an advisor can ever see or approve it.

SECTIONS IN THIS FILE:
  - SECTION 1: Temporary In-Memory Session Config & Local .env File Loader
  - SECTION 2: Multi-Vendor AI Clients (Claude, Gemini, OpenAI, Custom Cloud)
  - SECTION 3: Active Client Builder & Safe Status Reporter (Never Leaks Keys)
===============================================================================
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import httpx

PROJECT_ROOT = Path(__file__).resolve().parents[2]

DEFAULT_MODELS: dict[str, str] = {
    "anthropic": "claude-3-5-sonnet-latest",
    "gemini": "gemini-3.6-flash",
    "openai": "gpt-4o-mini",
    "custom": "gpt-4o-mini",
}


# =============================================================================
# SECTION 1: TEMPORARY IN-MEMORY SESSION CONFIG & LOCAL .ENV FILE LOADER
# Holds temporary UI keys strictly in RAM (never saved to disk or logged).
# =============================================================================


@dataclass(frozen=True)
class SessionLLMConfig:
    provider: str  # "anthropic" | "gemini" | "openai" | "custom"
    api_key: str
    model: str
    base_url: str = ""


# Strictly in-memory session store (cleared on restart or Disconnect; NEVER persisted to disk)
_SESSION_CONFIG: SessionLLMConfig | None = None


def set_session_llm_config(provider: str, api_key: str, model: str = "", base_url: str = "") -> dict[str, object]:
    """Store a temporary live AI configuration in local RAM for interactive testing."""
    global _SESSION_CONFIG
    prov = provider.strip().lower()
    if prov not in DEFAULT_MODELS:
        raise ValueError(f"Unsupported provider `{provider}`. Choose from: anthropic, gemini, openai, custom.")
    key = api_key.strip()
    if not key:
        raise ValueError("API key cannot be empty.")
    resolved_model = model.strip() or DEFAULT_MODELS[prov]
    resolved_url = base_url.strip()
    if prov == "custom" and not resolved_url:
        raise ValueError("Custom / Azure enterprise provider requires a Base Endpoint URL.")

    _SESSION_CONFIG = SessionLLMConfig(
        provider=prov,
        api_key=key,
        model=resolved_model,
        base_url=resolved_url,
    )
    return get_live_llm_status()


def clear_session_llm_config() -> dict[str, object]:
    """Remove any in-memory session key and revert to `.env` or offline mode."""
    global _SESSION_CONFIG
    _SESSION_CONFIG = None
    return get_live_llm_status()


def load_dotenv_if_present(env_path: Path | None = None, override: bool = False) -> None:
    """Minimal built-in .env loader (no extra dependency required)."""
    path = env_path or (PROJECT_ROOT / ".env")
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and (override or key not in os.environ):
            os.environ[key] = val


# =============================================================================
# SECTION 2: MULTI-VENDOR AI CLIENTS (CLAUDE, GEMINI, OPENAI, CUSTOM CLOUD)
# Standard HTTP adapters so ING can swap AI providers without rewriting Layer 3.
# =============================================================================


class AnthropicLLMClient:
    """Calls Anthropic Claude Messages API requesting strict JSON output."""

    def __init__(self, api_key: str, model: str = "claude-3-5-sonnet-latest", timeout_s: float = 25.0) -> None:
        self.api_key = api_key
        self.model = model
        self.timeout_s = timeout_s
        self.provider_name = f"anthropic:{model}"

    def generate_json(self, system_prompt: str, user_prompt: str) -> str:
        url = "https://api.anthropic.com/v1/messages"
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        body = {
            "model": self.model,
            "max_tokens": 1400,
            "temperature": 0.2,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
        }
        with httpx.Client(timeout=self.timeout_s) as client:
            resp = client.post(url, headers=headers, json=body)
            resp.raise_for_status()
            data = resp.json()
        return str(data["content"][0]["text"])


class GeminiLLMClient:
    """Calls Google Gemini REST API requesting strict JSON output."""

    def __init__(self, api_key: str, model: str = "gemini-3.6-flash", timeout_s: float = 25.0) -> None:
        self.api_key = api_key
        self.model = model
        self.timeout_s = timeout_s
        self.provider_name = f"gemini:{model}"

    def generate_json(self, system_prompt: str, user_prompt: str) -> str:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        body = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "temperature": 0.2,
            },
        }
        with httpx.Client(timeout=self.timeout_s) as client:
            resp = client.post(url, headers={"x-goog-api-key": self.api_key, "Content-Type": "application/json"}, json=body)
            resp.raise_for_status()
            data = resp.json()
        return str(data["candidates"][0]["content"]["parts"][0]["text"])


class OpenAILLMClient:
    """Calls OpenAI Chat Completions REST API requesting strict JSON output."""

    def __init__(self, api_key: str, model: str = "gpt-4o-mini", timeout_s: float = 25.0) -> None:
        self.api_key = api_key
        self.model = model
        self.timeout_s = timeout_s
        self.provider_name = f"openai:{model}"

    def generate_json(self, system_prompt: str, user_prompt: str) -> str:
        url = "https://api.openai.com/v1/chat/completions"
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        body = {
            "model": self.model,
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        with httpx.Client(timeout=self.timeout_s) as client:
            resp = client.post(url, headers=headers, json=body)
            resp.raise_for_status()
            data = resp.json()
        return str(data["choices"][0]["message"]["content"])


class CustomOpenAICompatibleClient:
    """Calls Azure OpenAI, ING Private Cloud Gateway, or any OpenAI-compatible chat endpoint."""

    def __init__(self, base_url: str, api_key: str, model: str, timeout_s: float = 25.0) -> None:
        self.base_url = base_url
        self.api_key = api_key
        self.model = model
        self.timeout_s = timeout_s
        self.provider_name = f"custom:{model}"

    def generate_json(self, system_prompt: str, user_prompt: str) -> str:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "api-key": self.api_key,  # Azure OpenAI compatibility
            "Content-Type": "application/json",
        }
        body = {
            "model": self.model,
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        with httpx.Client(timeout=self.timeout_s) as client:
            resp = client.post(self.base_url, headers=headers, json=body)
            resp.raise_for_status()
            data = resp.json()
        return str(data["choices"][0]["message"]["content"])


LiveClientType = AnthropicLLMClient | GeminiLLMClient | OpenAILLMClient | CustomOpenAICompatibleClient


# =============================================================================
# SECTION 3: ACTIVE CLIENT BUILDER & SAFE STATUS REPORTER (NEVER LEAKS KEYS)
# Chooses session key or .env key and reports connection status safely to UI.
# =============================================================================


def _build_client_from_parts(provider: str, api_key: str, model: str, base_url: str = "") -> LiveClientType:
    if provider == "anthropic":
        return AnthropicLLMClient(api_key=api_key, model=model or DEFAULT_MODELS["anthropic"])
    if provider == "gemini":
        return GeminiLLMClient(api_key=api_key, model=model or DEFAULT_MODELS["gemini"])
    if provider == "openai":
        return OpenAILLMClient(api_key=api_key, model=model or DEFAULT_MODELS["openai"])
    return CustomOpenAICompatibleClient(base_url=base_url, api_key=api_key, model=model or DEFAULT_MODELS["custom"])


def build_configured_live_client() -> LiveClientType | None:
    """Resolve live client in priority order: (1) UI Session RAM config -> (2) .env / environment."""
    if _SESSION_CONFIG is not None:
        return _build_client_from_parts(
            _SESSION_CONFIG.provider,
            _SESSION_CONFIG.api_key,
            _SESSION_CONFIG.model,
            _SESSION_CONFIG.base_url,
        )

    load_dotenv_if_present()
    anthropic_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    if anthropic_key:
        return AnthropicLLMClient(api_key=anthropic_key, model=os.getenv("ANTHROPIC_MODEL", DEFAULT_MODELS["anthropic"]).strip())

    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    if gemini_key:
        return GeminiLLMClient(api_key=gemini_key, model=os.getenv("GEMINI_MODEL", DEFAULT_MODELS["gemini"]).strip())

    openai_key = os.getenv("OPENAI_API_KEY", "").strip()
    if openai_key:
        return OpenAILLMClient(api_key=openai_key, model=os.getenv("OPENAI_MODEL", DEFAULT_MODELS["openai"]).strip())

    custom_url = os.getenv("CUSTOM_LLM_BASE_URL", "").strip()
    custom_key = os.getenv("CUSTOM_LLM_API_KEY", "").strip()
    if custom_url and custom_key:
        return CustomOpenAICompatibleClient(
            base_url=custom_url,
            api_key=custom_key,
            model=os.getenv("CUSTOM_LLM_MODEL", DEFAULT_MODELS["custom"]).strip(),
        )
    return None


def get_live_llm_status() -> dict[str, object]:
    """Return masked live AI connection metadata (NEVER exposes API keys)."""
    client = build_configured_live_client()
    source = "session" if _SESSION_CONFIG is not None else ("env" if client is not None else "none")
    mode = os.getenv("ING_LLM_MODE", "deterministic").strip().lower()
    return {
        "live_key_configured": client is not None,
        "provider": client.provider_name if client else "none",
        "source": source,
        "default_mode": "live" if (mode == "live" and client is not None) else "deterministic",
        "supported_providers": ["anthropic", "gemini", "openai", "custom"],
    }
