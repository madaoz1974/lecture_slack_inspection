"""Bedrock の判定の切り替え (多数決・2 段目のモデル・日本語訳) のテスト。

conftest.py の mock_env で、切り替えはすべて無効の状態から始まる。
"""
import json
from types import SimpleNamespace

from app_inspect.services.violation_detector import ViolationDetector

ARTICLES = [{"id": "11-xiii", "article": "第11条(xiii)", "content": "勧誘の禁止", "category": "勧誘"},
            {"id": "11-xvi", "article": "第11条(xvi)", "content": "その他", "category": "その他"}]


def _resp(content: str):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
        usage=SimpleNamespace(prompt_tokens=1, completion_tokens=1,
                              prompt_tokens_details=SimpleNamespace(cached_tokens=0)),
    )


def _decision(decision: str) -> str:
    return json.dumps({"decision": decision, "candidates": ["11-xiii"], "reason": decision})


class FakeClient:
    """呼ばれた順に answers を返し、呼び出しの引数を calls に残す"""

    def __init__(self, answers):
        self.answers = list(answers)
        self.calls = []
        self.api_key = None
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        self.calls.append(kw)
        return _resp(self.answers.pop(0))


ARTICLE_CHOICE = json.dumps({"article_id": "11-xiii", "reason": "外部への勧誘"})


def _detector(client):
    d = ViolationDetector(openai_client=client, judge_model="apac.amazon.nova-lite-v1:0", detection_mode="bedrock")
    d.articles = ARTICLES
    d._article_title_by_id = {a["id"]: a["article"] for a in ARTICLES}
    return d


def test_options_off_is_single_call_then_article():
    client = FakeClient([_decision("warn"), ARTICLE_CHOICE])
    res = _detector(client).detect("join my group")
    assert res.is_violation is True
    assert res.article_id == "11-xiii"
    assert len(client.calls) == 2
    assert "temperature" not in client.calls[0]


def test_votes_majority_safe(monkeypatch):
    monkeypatch.setenv("BEDROCK_VOTES", "3")
    client = FakeClient([_decision("warn"), _decision("safe"), _decision("safe")])
    res = _detector(client).detect("hello")
    assert res.is_violation is False
    assert "警告 1/3 票" in res.reason
    assert all(c["temperature"] == 0.7 for c in client.calls)


def test_votes_with_min_one_warns(monkeypatch):
    monkeypatch.setenv("BEDROCK_VOTES", "3")
    monkeypatch.setenv("BEDROCK_WARN_MIN_VOTES", "1")
    client = FakeClient([_decision("safe"), _decision("warn"), _decision("safe"), ARTICLE_CHOICE])
    res = _detector(client).detect("hello")
    assert res.is_violation is True
    assert res.article_id == "11-xiii"


def test_second_model_confirms_warn(monkeypatch):
    monkeypatch.setenv("BEDROCK_SECOND_MODEL", "apac.amazon.nova-pro-v1:0")
    client = FakeClient([_decision("warn"), _decision("safe")])
    res = _detector(client).detect("join")
    assert res.is_violation is False
    assert client.calls[1]["model"] == "apac.amazon.nova-pro-v1:0"


def test_second_model_not_called_when_first_is_safe(monkeypatch):
    monkeypatch.setenv("BEDROCK_SECOND_MODEL", "apac.amazon.nova-pro-v1:0")
    client = FakeClient([_decision("safe")])
    res = _detector(client).detect("hi")
    assert res.is_violation is False
    assert len(client.calls) == 1


def test_second_model_rechecks_safe(monkeypatch):
    monkeypatch.setenv("BEDROCK_SECOND_MODEL", "apac.amazon.nova-pro-v1:0")
    monkeypatch.setenv("BEDROCK_SECOND_WHEN", "safe")
    client = FakeClient([_decision("safe"), _decision("warn"), ARTICLE_CHOICE])
    res = _detector(client).detect("hi")
    assert res.is_violation is True


def test_translate_adds_japanese_for_non_japanese(monkeypatch):
    monkeypatch.setenv("BEDROCK_TRANSLATE", "1")
    client = FakeClient(["私のグループに参加して", _decision("warn"), ARTICLE_CHOICE])
    res = _detector(client).detect("Jiunge na kikundi changu")
    assert res.is_violation is True
    assert "response_format" not in client.calls[0]
    assert "[参考: 日本語訳]" in client.calls[1]["messages"][0]["content"]


def test_translate_skipped_for_japanese(monkeypatch):
    monkeypatch.setenv("BEDROCK_TRANSLATE", "1")
    client = FakeClient([_decision("safe")])
    _detector(client).detect("こんにちは")
    assert len(client.calls) == 1


def test_error_keeps_error_prefix():
    class Boom(FakeClient):
        def _create(self, **kw):
            raise RuntimeError("throttled")
    res = _detector(Boom([])).detect("x")
    assert res.is_violation is False
    assert res.reason.startswith("LLM判定エラー")
