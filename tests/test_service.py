import json

import pytest

from fixture_forge.app.service import decode_export, execute, form_values, prepare
from fixture_forge.domain.errors import DomainError
from fixture_forge.iface.config import PRODUCT


def test_prepare_rejects_empty_schema_and_bad_numbers():
    with pytest.raises(DomainError, match="字段表为空"):
        prepare({})
    with pytest.raises(DomainError, match="种子"):
        prepare({**PRODUCT["sample"], "seed": "abc"})
    with pytest.raises(DomainError, match="1–100"):
        prepare({**PRODUCT["sample"], "count": "0"})


def test_execute_is_json_serializable_and_has_inputs():
    result = execute(PRODUCT["sample"])["result"]
    json.dumps(result, ensure_ascii=False)
    assert result["input"]["schema_name"] == "订单验收样本"
    assert result["encoded_files"]["fixture.csv"]
    assert result["file_meta"][0]["sha256"]


def test_form_values_from_schema_and_run():
    run = execute(PRODUCT["sample"])
    schema = {
        "name": "回填模板",
        "fields": [
            {"name": "id", "type": "id", "nullable": False, "unique": True, "min": None, "max": None, "enum": [], "label": ""}
        ],
        "scenarios": [{"field": "id", "kind": "duplicate_value", "label": "重复", "expected_code": "unique"}],
    }
    values = form_values(schema, {"result": run["result"]})
    assert values["schema_name"] == "回填模板"
    assert values["schema_text"].startswith("field,type")
    assert values["scenario_text"].startswith("id|duplicate_value")
    assert values["seed"] == "20261201"
    assert decode_export({"result": run["result"]}, "manifest.json").startswith(b"{")
