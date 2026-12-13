"""The Anthropic adapter against a mocked HTTP transport: catches SDK interface changes without network."""

import json

import anthropic
import httpx2

from skillsgen.domain.schemas import ChunkExtraction
from skillsgen.llm import AnthropicClient
from skillsgen.skills import SkillMeta


def _client(handler) -> AnthropicClient:
    client = AnthropicClient("test-key")
    client._client = anthropic.Anthropic(
        api_key="test-key", http_client=httpx2.Client(transport=httpx2.MockTransport(handler))
    )
    return client


def _reply(payload: dict) -> httpx2.Response:
    return httpx2.Response(
        200,
        json={
            "id": "msg_1",
            "type": "message",
            "role": "assistant",
            "model": "claude-sonnet-5-5",
            "content": [{"type": "text", "text": json.dumps(payload)}],
            "stop_reason": "end_turn",
            "stop_sequence": None,
            "usage": {"input_tokens": 1, "output_tokens": 1},
        },
    )


def test_structured_extraction_round_trip():
    sent = {}

    def handler(request):
        sent.update(json.loads(request.content))
        return _reply(
            {
                "elements": [
                    {
                        "section": "rules",
                        "kind": "threshold",
                        "text": "Oltre € 50.000 approva il CFO",
                        "activity": "Approvare richiesta di acquisto",
                        "structured": {
                            "condition": {"field": "pr_net_value_eur", "op": "gt", "value": 50000},
                            "outcome": "CFO",
                        },
                    }
                ]
            }
        )

    result = _client(handler).structured("prompt", ChunkExtraction, model="claude-sonnet-5-5")
    assert result.elements[0].structured is not None
    assert result.elements[0].structured.condition.value == 50000
    assert sent["output_config"]["format"]["type"] == "json_schema"
    assert sent["model"] == "claude-sonnet-5-5"


def test_meta_schema_is_accepted():
    result = _client(
        lambda r: _reply(
            {"title": "T", "trigger_description": "Usa questa skill quando...", "trigger_tests": []}
        )
    ).structured("prompt", SkillMeta, model="claude-haiku-5-5")
    assert result.title == "T"


def test_truncated_answer_is_retried_with_twice_the_budget():
    """An answer cut by max_tokens is invalid JSON (seen on SOP-FIN-001): one retry with a larger budget."""
    budgets: list[int] = []

    def handler(request):
        budgets.append(json.loads(request.content)["max_tokens"])
        if len(budgets) == 1:
            reply = _reply({})
            body = json.loads(reply.content)
            body["content"][0]["text"] = '{"title":"Gestire l\'acq'
            body["stop_reason"] = "max_tokens"
            return httpx2.Response(200, json=body)
        return _reply(
            {"title": "T", "trigger_description": "Usa questa skill quando...", "trigger_tests": []}
        )

    result = _client(handler).structured("prompt", SkillMeta, model="claude-haiku-5-5", max_tokens=1000)
    assert result.title == "T" and budgets == [1000, 2000]
