"""Model clients (Gemini and DeepSeek — chosen per model string in config.yaml): call, retry, cache.

Both clients expose the same ``complete(prompt, system=None) -> str`` surface so the rest of the
pipeline is model-agnostic and easily mocked in tests. Generation is deterministic (temperature 0);
a content-hash disk cache makes re-runs a no-op when input + prompt version + model are unchanged.

Heavy SDKs (``openai``, ``google-genai``) are imported lazily so importing this module — and running
the test suite with mocked clients — needs neither installed nor any network.
"""

from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path
from typing import Protocol, runtime_checkable

from tenacity import retry, stop_after_attempt, wait_fixed

logger = logging.getLogger(__name__)


@runtime_checkable
class ModelClient(Protocol):
    """Anything the pipeline can generate with."""

    model: str

    def complete(self, prompt: str, *, system: str | None = None) -> str: ...


def content_hash(*parts: str) -> str:
    """Stable ``sha256:...`` digest over the given string parts (the cache + provenance key)."""
    digest = hashlib.sha256()
    for part in parts:
        digest.update(part.encode("utf-8"))
        digest.update(b"\x00")
    return f"sha256:{digest.hexdigest()}"


class DiskCache:
    """Tiny JSON-on-disk cache keyed by content hash. Keys are filesystem-safe (hash hex)."""

    def __init__(self, cache_dir: Path):
        self.cache_dir = Path(cache_dir)

    def _path(self, key: str) -> Path:
        safe = key.replace("sha256:", "")
        return self.cache_dir / f"{safe}.json"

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


class DeepSeekClient:
    """OpenAI-compatible client for DeepSeek (the distiller). Retries once on transient failure."""

    def __init__(self, *, api_key: str, model: str, base_url: str, temperature: float = 0.0):
        self.model = model
        self.temperature = temperature
        self._api_key = api_key
        self._base_url = base_url

    @retry(stop=stop_after_attempt(2), wait=wait_fixed(2), reraise=True)
    def complete(self, prompt: str, *, system: str | None = None) -> str:
        from openai import OpenAI

        client = OpenAI(api_key=self._api_key, base_url=self._base_url)
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        response = client.chat.completions.create(
            model=self.model, messages=messages, temperature=self.temperature
        )
        return response.choices[0].message.content or ""


class GeminiClient:
    """Google Gemini client (the generator). Temperature 0; retries once on transient failure."""

    def __init__(self, *, api_key: str, model: str, temperature: float = 0.0):
        self.model = model
        self.temperature = temperature
        self._api_key = api_key

    @retry(stop=stop_after_attempt(2), wait=wait_fixed(2), reraise=True)
    def complete(self, prompt: str, *, system: str | None = None) -> str:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=self._api_key)
        config = types.GenerateContentConfig(
            temperature=self.temperature,
            system_instruction=system,
        )
        response = client.models.generate_content(model=self.model, contents=prompt, config=config)
        return response.text or ""


def build_client(config, model: str) -> ModelClient:
    """Construct the right client for a model name: Gemini for ``gemini-*``, else DeepSeek.

    This lets distiller and generator be the same provider (single-LLM run) or different ones, chosen
    purely by the model strings in config.yaml.
    """
    if model.lower().startswith("gemini"):
        return GeminiClient(
            api_key=config.gemini_api_key(),
            model=model,
            temperature=config.generation.temperature,
        )
    return DeepSeekClient(
        api_key=config.deepseek_api_key(),
        model=model,
        base_url=config.deepseek.base_url,
        temperature=config.generation.temperature,
    )


def build_distiller(config) -> ModelClient:
    """Construct the distiller client from ``config.models.distiller``."""
    return build_client(config, config.models.distiller)


def build_generator(config) -> ModelClient:
    """Construct the generator client from ``config.models.generator``."""
    return build_client(config, config.models.generator)
