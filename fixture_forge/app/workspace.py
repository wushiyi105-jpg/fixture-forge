"""模板与运行的应用编排；不直接依赖 Web 或 SQLAlchemy。"""
from __future__ import annotations

from typing import Any, Mapping

from fixture_forge.domain.schema import schema_to_records

from .service import execute, prepare


def save_run(
    api: Any,
    values: Mapping[str, Any],
    schema_id: str | None = None,
    base_revision: int | None = None,
) -> dict[str, Any]:
    """先校验并生成，再在一个明确流程里写模板和运行。

    生成失败时不会留下半条模板。模板更新带 revision 检查；冲突由适配器
    抛 StaleRevision，调用方负责展示，不会覆盖原记录。
    """
    prepared = prepare(values)
    data = execute(values, prepared)
    fields = schema_to_records(prepared.fields)
    scenarios = [
        {
            "field": item.field,
            "kind": item.kind,
            "label": item.display,
            "expected_code": item.expected_code,
        }
        for item in prepared.scenarios
    ]
    if schema_id:
        schema = api.update_schema(
            schema_id,
            prepared.schema_name,
            prepared.test_goal,
            fields,
            scenarios,
            base_revision,
        )
    else:
        schema = api.create_schema(
            prepared.schema_name,
            prepared.test_goal,
            fields,
            scenarios,
        )
    result = dict(data["result"])
    result["schema_id"] = schema["id"]
    result["schema_revision"] = schema["revision"]
    result["schema_name"] = schema["name"]
    run = api.save_run(
        schema_id=schema["id"],
        schema_version=schema["revision"],
        seed=prepared.seed,
        row_count=result.get("counts", {}).get("total", 0),
        scenario_count=len(prepared.scenarios),
        test_goal=prepared.test_goal,
        status=data["status"],
        result=result,
    )
    return {"run": run, "schema": schema}


def ensure_seed(api: Any, seed_path: Any) -> dict[str, Any] | None:
    """首次启动时从 data/seed.json 建样例；已有模板绝不覆盖。"""
    if api.list_schemas(limit=1):
        return None
    import json
    from pathlib import Path

    path = Path(seed_path)
    try:
        payload = json.loads(path.read_text("utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict):
        return None
    return save_run(api, payload)


__all__ = ["save_run", "ensure_seed"]
