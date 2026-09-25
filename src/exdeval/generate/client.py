"""Provider-neutral model clients: call, retry, cache, and provenance metadata.

The pipeline depends only on :class:`ModelClient`. The Google SDK is imported lazily, while
DeepSeek uses the project's existing ``httpx`` dependency. Tests inject mock clients/transports,
so the offline suite contacts neither provider.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Protocol, runtime_checkable

import httpx
from tenacity import retry, stop_after_attempt, wait_fixed


@runtime_checkable
class ModelClient(Protocol):
    """Anything the pipeline can generate with."""

    model: str

    def complete(self, prompt: str, *, system: str | None = None) -> str: ...


def content_hash(*parts: str) -> str:
    """Stable ``sha256:...`` digest over the given string parts."""
    digest = hashlib.sha256()
    for part in parts:
        digest.update(part.encode("utf-8"))
        digest.update(b"\x00")  # NUL delimiter so ("ab","c") and ("a","bc") can't collide
    return f"sha256:{digest.hexdigest()}"


class DiskCache:
    """Tiny JSON-on-disk cache keyed by content hash."""

    def __init__(self, cache_dir: Path):
        self.cache_dir = Path(cache_dir)

    def _path(self, key: str) -> Path:
        # Drop the "sha256:" prefix so the hex digest is a plain, filesystem-safe filename.
        return self.cache_dir / f"{key.replace('sha256:', '')}.json"

    def get(self, key: str) -> dict | None:
        path = self._path(key)
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8"))
        return None

    def set(self, key: str, value: dict) -> None:
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._path(key).write_text(
            json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8"
        )


class GeminiClient:
    """Google Gemini client. Temperature 0 in the reported experiment."""

    def __init__(self, *, api_key: str, model: str, temperature: float = 0.0):
        self.model = model
        self.temperature = temperature
        self._api_key = api_key

    # One retry (2 attempts total) on any raised exception; reraise=True surfaces the real error
    # rather than tenacity's RetryError. Transient transport hiccups shouldn't sink a whole run.
    @retry(stop=stop_after_attempt(2), wait=wait_fixed(2), reraise=True)
    def complete(self, prompt: str, *, system: str | None = None) -> str:
        # Lazy import: the Google SDK is only needed when a Gemini model is actually selected.
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=self._api_key)
        config = types.GenerateContentConfig(
            temperature=self.temperature,
            system_instruction=system,
        )
        response = client.models.generate_content(model=self.model, contents=prompt, config=config)
        return response.text or ""


class DeepSeekClient:
    """DeepSeek chat-completions client with non-thinking JSON output.

    Thinking is explicitly disabled because current DeepSeek reasoning mode ignores temperature.
    Empty assistant content is treated as transient and retried once.
    """

    base_url = "https://api.deepseek.com"

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        temperature: float = 0.0,
        max_tokens: int = 4096,
        json_mode: bool = False,
        transport: httpx.BaseTransport | None = None,
    ):
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.json_mode = json_mode
        self._api_key = api_key
        self._transport = transport
        self.last_response_metadata: dict = {}

    @retry(stop=stop_after_attempt(2), wait=wait_fixed(2), reraise=True)
    def complete(self, prompt: str, *, system: str | None = None) -> str:
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "thinking": {"type": "disabled"},
        }
        # json_mode nudges the API toward a well-formed JSON object; the generator sets it, the
        # distiller doesn't. We still JSON-repair downstream since the constraint isn't a guarantee.
        if self.json_mode:
            payload["response_format"] = {"type": "json_object"}
        with httpx.Client(
            base_url=self.base_url,
            headers={"Authorization": f"Bearer {self._api_key}"},
            timeout=120.0,
            transport=self._transport,
        ) as client:
            response = client.post("/chat/completions", json=payload)
            response.raise_for_status()
            data = response.json()

        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise RuntimeError("DeepSeek response did not contain assistant content") from exc
        if not content or not content.strip():
            raise RuntimeError("DeepSeek returned empty assistant content")

        self.last_response_metadata = {
            "provider": "deepseek",
            "response_model": data.get("model", self.model),
            "system_fingerprint": data.get("system_fingerprint"),
            "usage": data.get("usage", {}),
        }
        return content


def build_client(config, model: str, *, json_mode: bool = False) -> ModelClient:
    """Construct the provider client selected by an explicit model prefix."""
    lowered = model.lower()
    if lowered.startswith("gemini"):
        return GeminiClient(
            api_key=config.api_key_for_model(model),
            model=model,
            temperature=config.generation.temperature,
        )
    if lowered.startswith("deepseek"):
        return DeepSeekClient(
            api_key=config.api_key_for_model(model),
            model=model,
            temperature=config.generation.temperature,
            json_mode=json_mode,
        )
    raise ValueError(f"unsupported model {model!r}: expected a 'gemini-*' or 'deepseek-*' model")


def build_distiller(config) -> ModelClient:
    """Construct the distiller client from ``config.models.distiller``."""
    return build_client(config, config.models.distiller)


def build_generator(config) -> ModelClient:
    """Construct the generator client from ``config.models.generator``."""
    return build_client(config, config.models.generator, json_mode=True)
