"""Claude provider: request shape, structured outputs, refusals and cut-offs, cost, and the factory. No network: a fake
client stands in for the Anthropic SDK client."""

import json
from types import SimpleNamespace
from typing import Any, Dict, List

import pytest
from pydantic import create_model

from cdm.agent.loop import AgentActionProposal
from cdm.llm.anthropic_provider import AnthropicProvider, _has_open_object
from cdm.llm.base import LLMMessage, LLMProviderConfig
from cdm.llm.factory import get_llm_provider
from cdm.workflows.packs import Answer


def _response(text: str, stop_reason: str = "end_turn", in_tok: int = 120, out_tok: int = 40) -> Any:
    return SimpleNamespace(
        stop_reason=stop_reason,
        stop_details=SimpleNamespace(category="cyber") if stop_reason == "refusal" else None,
        content=[SimpleNamespace(type="thinking", thinking=""), SimpleNamespace(type="text", text=text)],
        usage=SimpleNamespace(input_tokens=in_tok, output_tokens=out_tok,
                              cache_read_input_tokens=0, cache_creation_input_tokens=0),
    )


class _Endpoint:
    def __init__(self, replies: List[Any]):
        self.replies = list(replies)
        self.calls: List[Dict[str, Any]] = []

    def create(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


class _FakeClient:
    def __init__(self, replies: List[Any]):
        self.messages = _Endpoint(replies)
        self.beta = SimpleNamespace(messages=self.messages)


def _provider(replies: List[Any], model: str = "claude-opus-5-5") -> AnthropicProvider:
    cfg = LLMProviderConfig(provider_type="anthropic", model_name=model, api_key="test-key-not-real")
    return AnthropicProvider(cfg, client=_FakeClient(replies))


FACT = create_model("_Fact", answer=(Answer, ...), evidence=(str, ""))
FACTS = create_model("_Facts", wants_refund=(FACT, ...))


def test_structured_fact_answer_uses_output_schema_and_no_temperature():
    body = {"wants_refund": {"answer": "yes", "evidence": "أريد استرداد المبلغ"}}
    p = _provider([_response(json.dumps(body, ensure_ascii=False))])
    resp = p.complete([LLMMessage(role="system", content="Answer questions."),
                       LLMMessage(role="user", content="MESSAGE")], schema=FACTS, tenant_id="t1")
    assert resp.parsed_json == body
    call = p.client.messages.calls[0]
    assert call["system"] == "Answer questions."
    assert call["messages"] == [{"role": "user", "content": "MESSAGE"}]
    assert call["output_config"]["format"]["type"] == "json_schema"
    assert "temperature" not in call
    # Opus 5.5 goes through the beta endpoint with the server-side refusal fallback
    assert call["betas"] == ["server-side-fallback-2026-07-01"] and call["fallbacks"] == "default"


def test_agent_proposal_schema_is_not_forced_so_tool_arguments_survive():
    assert _has_open_object(AgentActionProposal.model_json_schema())
    assert not _has_open_object(FACTS.model_json_schema())
    body = {"tool": "read_file", "arguments": {"path": "notes.txt"}, "reason": "look first", "claim_goal_met": False}
    p = _provider([_response(json.dumps(body))])
    resp = p.complete([LLMMessage(role="user", content="next step?")], schema=AgentActionProposal)
    assert resp.parsed_json["arguments"] == {"path": "notes.txt"}
    assert "output_config" not in p.client.messages.calls[0]


def test_haiku_has_no_fallback_and_cost_uses_its_price():
    p = _provider([_response("hello", in_tok=1_000_000, out_tok=1_000_000)], model="claude-haiku-5-5")
    resp = p.complete([LLMMessage(role="user", content="hi")], tenant_id="t2")
    assert resp.raw_text == "hello"
    assert "fallbacks" not in p.client.messages.calls[0]
    assert resp.cost_usd == pytest.approx(0.60)
    assert p.total_usage()["request_count"] == 1


@pytest.mark.parametrize("model, cost", [("claude-opus-5-6", 24.00), ("claude-sonnet-5-6", 12.00)])
def test_the_5_6_models_get_the_fallback_and_their_own_price(model, cost):
    p = _provider([_response("hello", in_tok=1_000_000, out_tok=1_000_000)], model=model)
    resp = p.complete([LLMMessage(role="user", content="hi")], tenant_id="t3")
    call = p.client.beta.messages.calls[0]
    assert call["betas"] == ["server-side-fallback-2026-07-01"] and call["fallbacks"] == "default"
    assert resp.cost_usd == pytest.approx(cost)


def test_refusal_and_cut_off_are_errors_not_answers():
    p = _provider([_response("", stop_reason="refusal")])
    with pytest.raises(RuntimeError, match="refused"):
        p.complete([LLMMessage(role="user", content="x")])
    p = _provider([_response('{"wants', stop_reason="max_tokens")])
    with pytest.raises(RuntimeError, match="cut off"):
        p.complete([LLMMessage(role="user", content="x")])


def test_effort_setting_is_checked_and_sent(monkeypatch):
    monkeypatch.setenv("CDM_LLM_REASONING_EFFORT", "low")
    p = _provider([_response("ok")])
    p.complete([LLMMessage(role="user", content="x")])
    assert p.client.messages.calls[0]["output_config"] == {"effort": "low"}
    monkeypatch.setenv("CDM_LLM_REASONING_EFFORT", "extreme")
    with pytest.raises(ValueError):
        _provider([])


def test_factory_picks_claude_by_name_and_refuses_without_a_key(monkeypatch):
    monkeypatch.setenv("CDM_LLM_PROVIDER", "anthropic")
    monkeypatch.delenv("CDM_LLM_MODEL", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY"):
        get_llm_provider()
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    provider = get_llm_provider()
    assert isinstance(provider, AnthropicProvider)
    assert provider.config.model_name == "claude-opus-5-5"
    monkeypatch.setenv("CDM_LLM_MODEL", "claude-haiku-5-5")
    assert get_llm_provider().config.model_name == "claude-haiku-5-5"


def test_unknown_claude_model_is_priced_at_the_highest_claude_price(monkeypatch):
    monkeypatch.delenv("CDM_LLM_PRICE_PER_MILLION", raising=False)
    assert _provider([]).calculate_cost("claude-new-model", 1_000_000, 1_000_000) == pytest.approx(24.0)
