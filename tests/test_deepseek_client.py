"""Offline provider tests; no DeepSeek request leaves the process."""

from __future__ import annotations

import json

import httpx
import pytest

from exdeval.generate.client import DeepSeekClient, build_client


def test_deepseek_payload_json_mode_and_metadata():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["authorization"] = request.headers["authorization"]
        seen["payload"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "model": "deepseek-v4-flash-202608",
                "system_fingerprint": "fp_test",
                "usage": {"prompt_tokens": 20, "completion_tokens": 10},
                "choices": [{"message": {"role": "assistant", "content": '{"ok": true}'}}],
            },
        )

    client = DeepSeekClient(
        api_key="secret-test-key",
        model="deepseek-v4-flash",
        temperature=0,
        json_mode=True,
        transport=httpx.MockTransport(handler),
    )
    assert client.complete("Return JSON", system="System instruction") == '{"ok": true}'

    assert seen["authorization"] == "Bearer secret-test-key"
    payload = seen["payload"]
    assert payload["temperature"] == 0
    assert payload["thinking"] == {"type": "disabled"}
    assert payload["response_format"] == {"type": "json_object"}
    assert payload["messages"] == [
        {"role": "system", "content": "System instruction"},
        {"role": "user", "content": "Return JSON"},
    ]
    assert client.last_response_metadata["response_model"] == "deepseek-v4-flash-202608"
    assert client.last_response_metadata["system_fingerprint"] == "fp_test"


def test_build_client_selects_deepseek_and_requires_its_key(tmp_config, monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="DEEPSEEK_API_KEY"):
        build_client(tmp_config, "deepseek-v4-flash")

    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")
    client = build_client(tmp_config, "deepseek-v4-flash")
    assert isinstance(client, DeepSeekClient)
    assert client.model == "deepseek-v4-flash"


def test_build_client_rejects_unknown_provider(tmp_config):
    with pytest.raises(ValueError, match="unsupported model"):
        build_client(tmp_config, "unknown-model")
