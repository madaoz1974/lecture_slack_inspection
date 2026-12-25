import pytest

from common.bedrock_client import BedrockChatClient
from common.llm_client import build_llm_client


def test_bedrock_mode_returns_bedrock_client_and_model_id(monkeypatch):
    monkeypatch.setenv("DETECTION_MODE", "bedrock")
    monkeypatch.setenv("BEDROCK_MODEL_ID", "apac.amazon.nova-lite-v1:0")
    client, model = build_llm_client("sk-unused", "gpt-6-luna")
    assert isinstance(client, BedrockChatClient)
    assert model == "apac.amazon.nova-lite-v1:0"


def test_bedrock_mode_without_model_id_fails_fast(monkeypatch):
    monkeypatch.setenv("DETECTION_MODE", "bedrock")
    monkeypatch.delenv("BEDROCK_MODEL_ID", raising=False)
    with pytest.raises(RuntimeError):
        build_llm_client("sk-unused", "gpt-6-luna")


def test_other_modes_keep_openai(monkeypatch):
    monkeypatch.setenv("DETECTION_MODE", "decisions")
    client, model = build_llm_client("sk-test", "gpt-6-luna")
    assert type(client).__name__ == "OpenAI"
    assert model == "gpt-6-luna"
