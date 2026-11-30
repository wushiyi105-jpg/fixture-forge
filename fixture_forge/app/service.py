"""应用用例：校验表单、生成样本、编码导出。"""
from __future__ import annotations

import base64
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Mapping
from uuid import uuid4

from fixture_forge.domain.errors import DomainError
from fixture_forge.domain.generate import generate
from fixture_forge.domain.schema import (
    FieldSpec,
    Scenario,
    parse_scenarios,
    parse_schema_text,
    scenarios_to_text,
    schema_to_csv,
)

FORM_KEYS = ("schema_name", "schema_text", "scenario_text", "seed", "count", "test_goal")


@dataclass(frozen=True)
class Prepared:
    schema_name: str
    schema_text: str
    scenario_text: str
    seed: int
    count: int
    test_goal: str
    fields: list[FieldSpec]
    scenarios: list[Scenario]


def _text(values: Mapping[str, Any], key: str, default: str = "") -> str:
    value = values.get(key, default)
    return "" if value is None else str(value).strip()


def prepare(values: Mapping[str, Any]) -> Prepared:
    """把不可信表单值变成可执行的领域输入。"""
    schema_name = _text(values, "schema_name") or "未命名字段表"
    schema_text = _text(values, "schema_text") or _text(values, "schema")
    scenario_text = _text(values, "scenario_text")
    if not schema_text:
        raise DomainError("字段表为空；请先写 field,type,nullable")
    fields = parse_schema_text(schema_text)
    scenarios = parse_scenarios(scenario_text, fields)
    try:
        seed = int(_text(values, "seed") or "0")
    except ValueError as exc:
        raise DomainError("随机种子必须是整数") from exc
    if seed < 0 or seed > 2_147_483_647:
        raise DomainError("随机种子需在 0–2147483647 之间")
    try:
        count = int(_text(values, "count") or "0")
    except ValueError as exc:
        raise DomainError("正常行数必须是整数") from exc
    if not 1 <= count <= 100:
        raise DomainError("正常行数需在 1–100 之间")
    test_goal = _text(values, "test_goal")[:300]
    return Prepared(
        schema_name=schema_name[:80],
        schema_text=schema_text,
        scenario_text=scenario_text,
        seed=seed,
        count=count,
        test_goal=test_goal,
        fields=fields,
        scenarios=scenarios,
    )


def execute(values: Mapping[str, Any], prepared: Prepared | None = None) -> dict[str, Any]:
    """执行一次生成；结果可直接持久化，files 被替换成 base64 编码。"""
    item = prepared or prepare(values)
    generated = generate(
        item.fields,
        item.scenarios,
        item.seed,
        item.count,
        item.test_goal,
        item.schema_name,
    )
    files: dict[str, bytes] = generated.pop("files")
    result = dict(generated)
    result["input"] = {
        "schema_name": item.schema_name,
        "schema_text": item.schema_text,
        "scenario_text": item.scenario_text,
        "seed": item.seed,
        "count": item.count,
        "test_goal": item.test_goal,
    }
    result["encoded_files"] = {
        name: base64.b64encode(content).decode("ascii") for name, content in sorted(files.items())
    }
    result["file_stats"] = [
        {"name": name, "bytes": len(content), "sha256": _sha256(content)} for name, content in sorted(files.items())
    ]
    return {
        "id": uuid4().hex[:12],
        "kind": "fixture-forge",
        "status": "ok",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "fields": dict(values),
        "summary": result["summary"],
        "result": result,
    }


def _sha256(content: bytes) -> str:
    import hashlib

    return hashlib.sha256(content).hexdigest()


def decode_export(run: Mapping[str, Any], name: str) -> bytes:
    """从已存运行中还原导出文件；未知文件给出可读错误。"""
    result = run.get("result") if isinstance(run, Mapping) else None
    encoded = result.get("encoded_files", {}) if isinstance(result, dict) else {}
    if name not in encoded:
        raise DomainError(f"运行中没有导出文件：{name}")
    try:
        return base64.b64decode(encoded[name], validate=True)
    except (ValueError, TypeError) as exc:
        raise DomainError(f"导出文件已损坏：{name}") from exc


def form_values(schema: Mapping[str, Any] | None = None, run: Mapping[str, Any] | None = None) -> dict[str, str]:
    """给编辑页回填：优先模板，其次最近一次运行的输入。"""
    values = {key: "" for key in FORM_KEYS}
    if run:
        result = run.get("result", {})
        source = result.get("input", {}) if isinstance(result, dict) else {}
        if isinstance(source, dict):
            for key in FORM_KEYS:
                if key in source:
                    values[key] = str(source.get(key) or "")
    if schema:
        values["schema_name"] = str(schema.get("name") or "")
        fields = schema.get("fields") or []
        try:
            specs = [FieldSpec.model_validate(item) for item in fields]
            values["schema_text"] = schema_to_csv(specs)
        except (ValueError, TypeError):
            values["schema_text"] = str(schema.get("schema_text") or "")
        values["scenario_text"] = scenarios_to_text(
            [Scenario.model_validate(item) for item in schema.get("scenarios") or []]
        )
    return values


__all__ = ["FORM_KEYS", "Prepared", "prepare", "execute", "decode_export", "form_values"]
