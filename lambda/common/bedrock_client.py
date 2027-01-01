"""Amazon Bedrock の Converse API を、OpenAI の chat.completions と同じ呼び方で使うためのアダプター。

ViolationDetector の経路 B は client.chat.completions.create(model=..., messages=..., response_format=...)
だけを使う。この呼び方をそのまま受け、response_format の JSON Schema を Bedrock の tool use に置き換えて、
必ずその形の JSON を返させる。戻り値は OpenAI の応答と同じ属性（choices[0].message.content・usage）を持つ。
"""
from __future__ import annotations

import json
import re
from types import SimpleNamespace
from typing import Any, Optional

import boto3
from botocore.config import Config

# スロットリング（429 相当）と一時的なエラーは boto3 が待ちながら再試行する（adaptive は送る速さも自動で落とす）
DEFAULT_BOTO_CONFIG = Config(
    connect_timeout=3,
    read_timeout=20,
    retries={"max_attempts": 4, "mode": "adaptive"},
)

_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.S)


class BedrockChatClient:
    def __init__(
        self,
        region_name: Optional[str] = None,
        runtime: Any = None,
        temperature: float = 0.0,
        max_tokens: int = 512,
    ):
        self._runtime = runtime or boto3.client(
            "bedrock-runtime", region_name=region_name, config=DEFAULT_BOTO_CONFIG
        )
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.api_key = None  # 評価のハーネス（RecordingClient）が参照する属性
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(
        self,
        *,
        model: str,
        messages: list[dict],
        response_format: Optional[dict] = None,
        temperature: Optional[float] = None,
        **_: Any,
    ):
        system = [{"text": m["content"]} for m in messages if m.get("role") == "system"]
        conversation = [
            {"role": m["role"], "content": [{"text": m["content"]}]}
            for m in messages
            if m.get("role") != "system"
        ]
        kwargs: dict[str, Any] = {
            "modelId": model,
            "messages": conversation,
            "inferenceConfig": {
                "temperature": self.temperature if temperature is None else temperature,
                "maxTokens": self.max_tokens,
            },
        }
        if system:
            kwargs["system"] = system

        schema = _json_schema_of(response_format)
        if schema:
            kwargs["toolConfig"] = {
                "tools": [{
                    "toolSpec": {
                        "name": schema["name"],
                        "description": "判定の結果を、この形で返す",
                        "inputSchema": {"json": schema["schema"]},
                    }
                }],
                "toolChoice": {"tool": {"name": schema["name"]}},
            }

        resp = self._runtime.converse(**kwargs)
        usage = resp.get("usage", {}) or {}
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=_content_of(resp, bool(schema))))],
            usage=SimpleNamespace(
                prompt_tokens=usage.get("inputTokens", 0) or 0,
                completion_tokens=usage.get("outputTokens", 0) or 0,
                prompt_tokens_details=SimpleNamespace(cached_tokens=usage.get("cacheReadInputTokens", 0) or 0),
            ),
        )


def _json_schema_of(response_format: Optional[dict]) -> Optional[dict]:
    if isinstance(response_format, dict) and response_format.get("type") == "json_schema":
        return response_format.get("json_schema")
    return None


def _content_of(resp: dict, want_tool: bool) -> str:
    blocks = (((resp.get("output") or {}).get("message") or {}).get("content")) or []
    if want_tool:
        for b in blocks:
            if "toolUse" in b:
                return json.dumps(b["toolUse"].get("input", {}), ensure_ascii=False)
    text = "".join(b.get("text", "") for b in blocks)
    return _FENCE_RE.sub("", text.strip())
