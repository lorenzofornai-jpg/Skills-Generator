"""LLM structured-output schemas must not be recursive: the API rejects self-references."""

import json

import pytest
from pydantic import BaseModel

from skillsgen.domain.schemas import ChunkExtraction, ExtractedRule, RuleStructure


def _self_referencing(schema_cls: type[BaseModel]) -> list[str]:
    defs = schema_cls.model_json_schema().get("$defs", {})
    return [name for name, body in defs.items() if f'"#/$defs/{name}"' in json.dumps(body)]


@pytest.mark.parametrize("schema_cls", [ChunkExtraction])
def test_llm_schemas_are_not_recursive(schema_cls: type[BaseModel]) -> None:
    assert _self_referencing(schema_cls) == []


def test_extracted_rule_dumps_to_valid_rule_structure() -> None:
    rule = ExtractedRule.model_validate(
        {
            "condition": {"all": [{"field": "tcv_eur", "op": "gt", "value": 5000}]},
            "outcome": "3 offerte",
        }
    )
    parsed = RuleStructure.model_validate(rule.model_dump(by_alias=True, exclude_none=True))
    assert parsed.condition.all is not None
    assert parsed.condition.all[0].field == "tcv_eur"
