"""固定种子样本生成：字段类型与边界行。"""
from __future__ import annotations

import random
from typing import Any

from ._base import DomainError, finish, list_section, rows, table_section


def run(fields: dict[str, Any]) -> dict[str, Any]:
    schema = rows(str(fields.get("schema", "")), ("field", "type", "nullable"), "字段")
    if not schema:
        raise DomainError("字段表为空")
    try:
        seed = int(str(fields.get("seed", "")).strip())
        count = int(str(fields.get("count", "")).strip())
    except ValueError:
        raise DomainError("种子和行数必须是整数")
    if count <= 0 or count > 500:
        raise DomainError("行数需在 1–500 之间")
    rng = random.Random(seed)
    out = []
    for i in range(count):
        row = []
        for f in schema:
            kind, nullable = f["type"], f["nullable"].lower() in {"yes", "y", "true"}
            if nullable and rng.random() < 0.2:
                row.append("")
            elif kind == "id":
                row.append(f"ID-{seed}-{i + 1:03d}")
            elif kind == "amount":
                row.append(f"{rng.randrange(100, 100000) / 100:.2f}")
            elif kind == "date":
                row.append(f"2026-{rng.randrange(1, 13):02d}-{rng.randrange(1, 29):02d}")
            elif kind == "email":
                row.append(f"user{seed}{i + 1}@example.com")
            else:
                row.append(f"{f['field']} sample {i + 1}")
        out.append(row)
    status = "ok"
    summary = f"{count} 行由种子 {seed} 生成，可复现。"
    sections = [table_section("生成预览", [f["field"] for f in schema], out),
                list_section("边界提示", ["空值按 nullable 列随机出现；无效行需另选场景。", "同一 schema 与种子输出一致。"])]
    return finish(status, "测试样本", summary,
                  [{"label": "行数", "value": str(count)}, {"label": "字段", "value": str(len(schema))}, {"label": "种子", "value": str(seed)}],
                  sections, "fixture.csv", [f["field"] for f in schema], out)
