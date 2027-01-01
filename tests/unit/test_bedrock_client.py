import json
from unittest.mock import MagicMock

import pytest
from botocore.exceptions import ClientError

from common.bedrock_client import BedrockChatClient

SCHEMA_RF = {
    "type": "json_schema",
    "json_schema": {
        "name": "warn_decision_cands",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {"decision": {"type": "string", "enum": ["warn", "safe"]}},
            "required": ["decision"],
            "additionalProperties": False,
        },
    },
}


def _resp(content: list, in_tok: int = 100, out_tok: int = 20) -> dict:
    return {
        "output": {"message": {"role": "assistant", "content": content}},
        "usage": {"inputTokens": in_tok, "outputTokens": out_tok, "totalTokens": in_tok + out_tok},
    }


def _client(resp: dict | Exception) -> tuple[BedrockChatClient, MagicMock]:
    runtime = MagicMock()
    if isinstance(resp, Exception):
        runtime.converse.side_effect = resp
    else:
        runtime.converse.return_value = resp
    return BedrockChatClient(runtime=runtime), runtime


def test_json_schema_is_sent_as_forced_tool_and_tool_input_is_returned():
    client, runtime = _client(_resp([{"toolUse": {"toolUseId": "t1", "name": "warn_decision_cands",
                                                  "input": {"decision": "warn"}}}]))

    resp = client.chat.completions.create(
        model="apac.amazon.nova-lite-v1:0",
        messages=[{"role": "user", "content": "投稿"}],
        response_format=SCHEMA_RF,
    )

    assert json.loads(resp.choices[0].message.content) == {"decision": "warn"}
    kw = runtime.converse.call_args.kwargs
    assert kw["modelId"] == "apac.amazon.nova-lite-v1:0"
    assert kw["messages"] == [{"role": "user", "content": [{"text": "投稿"}]}]
    assert kw["toolConfig"]["toolChoice"] == {"tool": {"name": "warn_decision_cands"}}
    spec = kw["toolConfig"]["tools"][0]["toolSpec"]
    assert spec["inputSchema"]["json"] == SCHEMA_RF["json_schema"]["schema"]
    assert kw["inferenceConfig"]["temperature"] == 0.0


def test_usage_is_mapped_to_openai_names():
    client, _ = _client(_resp([{"text": "ok"}], in_tok=321, out_tok=7))
    resp = client.chat.completions.create(model="m", messages=[{"role": "user", "content": "x"}])
    assert resp.usage.prompt_tokens == 321
    assert resp.usage.completion_tokens == 7
    assert resp.usage.prompt_tokens_details.cached_tokens == 0


def test_without_schema_returns_text_and_strips_code_fence():
    client, runtime = _client(_resp([{"text": '```json\n{"a": 1}\n```'}]))
    resp = client.chat.completions.create(model="m", messages=[{"role": "user", "content": "x"}])
    assert json.loads(resp.choices[0].message.content) == {"a": 1}
    assert "toolConfig" not in runtime.converse.call_args.kwargs


def test_text_is_returned_when_model_does_not_use_the_tool():
    client, _ = _client(_resp([{"text": '{"decision": "safe"}'}]))
    resp = client.chat.completions.create(model="m", messages=[{"role": "user", "content": "x"}],
                                          response_format=SCHEMA_RF)
    assert json.loads(resp.choices[0].message.content) == {"decision": "safe"}


def test_system_messages_go_to_system_field():
    client, runtime = _client(_resp([{"text": "ok"}]))
    client.chat.completions.create(model="m", messages=[{"role": "system", "content": "規則"},
                                                        {"role": "user", "content": "投稿"}])
    kw = runtime.converse.call_args.kwargs
    assert kw["system"] == [{"text": "規則"}]
    assert kw["messages"] == [{"role": "user", "content": [{"text": "投稿"}]}]


def test_api_error_propagates_to_caller():
    err = ClientError({"Error": {"Code": "ThrottlingException", "Message": "slow down"}}, "Converse")
    client, _ = _client(err)
    with pytest.raises(ClientError):
        client.chat.completions.create(model="m", messages=[{"role": "user", "content": "x"}])


def test_temperature_can_be_set_per_call():
    client, runtime = _client(_resp([{"text": "ok"}]))

    client.chat.completions.create(
        model="apac.amazon.nova-lite-v1:0",
        messages=[{"role": "user", "content": "投稿"}],
        temperature=0.7,
    )

    assert runtime.converse.call_args.kwargs["inferenceConfig"]["temperature"] == 0.7
