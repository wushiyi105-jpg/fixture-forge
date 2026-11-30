import json

import pytest

from fixture_forge.domain.errors import DomainError
from fixture_forge.domain.schema import (
    FieldSpec,
    parse_scenarios,
    parse_schema_text,
    schema_to_csv,
    validate_rows,
)
from fixture_forge.iface.config import PRODUCT


def _fields():
    return parse_schema_text(PRODUCT["sample"]["schema_text"])


def test_sample_schema_and_scenarios_parse():
    fields = _fields()
    assert [f.name for f in fields] == [
        "order_id",
        "customer",
        "email",
        "amount",
        "ordered_on",
        "status",
        "note",
    ]
    assert fields[0].unique is True
    assert fields[3].min is not None and str(fields[3].min) == "0.01"
    assert fields[5].enum == ["new", "paid", "refunded"]
    scenarios = parse_scenarios(PRODUCT["sample"]["scenario_text"], fields)
    assert len(scenarios) == 6
    assert [s.expected_code for s in scenarios] == ["", "unique", "date", "", "max", "required"]


def test_json_schema_is_equivalent():
    fields = json.loads(json.dumps({
        "fields": [
            {"field": "id", "type": "id", "nullable": False, "unique": True},
            {"field": "amount", "type": "decimal", "min": "0.01", "max": "10.00"},
            {"field": "status", "type": "enum", "enum": ["new", "paid"]},
        ]
    }, ensure_ascii=False))
    parsed = parse_schema_text(json.dumps(fields, ensure_ascii=False))
    assert [f.name for f in parsed] == ["id", "amount", "status"]
    assert schema_to_csv(parsed).startswith("field,type,nullable")


def test_schema_rejects_duplicate_unknown_and_bad_range():
    with pytest.raises(DomainError, match="重复"):
        parse_schema_text("field,type\nid,id\nid,text")
    with pytest.raises(DomainError, match="不支持"):
        parse_schema_text("field,type\nx,wat")
    with pytest.raises(DomainError, match="min"):
        parse_schema_text("field,type,min,max\nx,decimal,10,1")


def test_cell_validation_has_stable_codes():
    specs = {f.name: f for f in _fields()}
    assert [i["code"] for i in __import__("fixture_forge.domain.schema", fromlist=["value_issues"]).value_issues(specs["email"], "bad")] == ["email"]
    assert [i["code"] for i in __import__("fixture_forge.domain.schema", fromlist=["value_issues"]).value_issues(specs["ordered_on"], "2026-02-30")] == ["date"]
    assert [i["code"] for i in __import__("fixture_forge.domain.schema", fromlist=["value_issues"]).value_issues(specs["amount"], "1.234")] == ["scale"]
    assert [i["code"] for i in __import__("fixture_forge.domain.schema", fromlist=["value_issues"]).value_issues(specs["amount"], "1000000")] == ["max"]


def test_unique_is_attached_to_later_row():
    fields = [FieldSpec(name="code", type="id", unique=True)]
    issues = validate_rows(fields, [{"code": "AA-001-001"}, {"code": "AA-001-001"}])
    assert issues[0] == []
    assert issues[1][0]["code"] == "unique"


def test_scenario_rejects_incompatible_field():
    fields = _fields()
    with pytest.raises(DomainError, match="不是 date"):
        parse_scenarios("amount|invalid_date", fields)
    with pytest.raises(DomainError, match="没有数值上限"):
        parse_scenarios("customer|over_max", fields)
