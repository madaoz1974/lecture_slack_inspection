"""判定に使う LLM のクライアントとモデル名を、環境変数 DETECTION_MODE に応じて作る。"""
from __future__ import annotations

import os
from typing import Any

from openai import OpenAI

from common.bedrock_client import BedrockChatClient


def build_llm_client(openai_api_key: str, openai_model: str) -> tuple[Any, str]:
    mode = (os.environ.get("DETECTION_MODE") or "").strip().lower()
    if mode == "bedrock":
        model_id = (os.environ.get("BEDROCK_MODEL_ID") or "").strip()
        if not model_id:
            raise RuntimeError("DETECTION_MODE=bedrock なのに BEDROCK_MODEL_ID がありません")
        return BedrockChatClient(region_name=os.environ.get("BEDROCK_REGION") or None), model_id
    return OpenAI(api_key=openai_api_key), openai_model
