"""固定种子样本生成与可复核导出。

生成器只做一件事：把字段规格和场景变成可重复的样本包，并在导出前重新用
同一套规则校验。正常/边界行必须没有错误，故意无效行必须只出现声明的错误码，
否则本函数直接失败，不把“看起来像失败”的数据交出去。
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import random
import zipfile
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Iterable

from .errors import DomainError
from .schema import (
    FieldSpec,
    Scenario,
    schema_to_csv,
    schema_to_records,
    validate_rows,
)

CASE_LABELS = {"normal": "正常", "boundary": "边界", "invalid": "故意无效"}
CONTENT_FILES = ("fixture.csv", "fixture.json", "expectations.csv")
NAME_POOL = (
    "章艳", "刘志强", "齐凯", "李明", "陶帆", "戴玉英", "吴丹丹", "林丽丽",
    "陈晨", "王倩", "赵磊", "周敏", "徐浩然", "孙悦", "马超", "朱婷",
    "胡波", "郭静", "何平", "高雅",
)


@dataclass
class _Row:
    row_id: str
    case_type: str
    scenario: Scenario | None
    values: dict[str, str]
    expected_code: str = ""
    actual_codes: list[str] = field(default_factory=list)
    row_status: str = "pass"


def _prefix(name: str) -> str:
    parts = [part for part in name.split("_") if part]
    letters = "".join(part[0] for part in parts if part[0].isalpha()).upper()
    if len(letters) < 2:
        letters = "ID"
    return letters[:5]


def _decimal_text(number: Decimal) -> str:
    return format(number.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), "f")


def _base_value(spec: FieldSpec, seed: int, index: int, rng: random.Random) -> str:
    if spec.nullable and rng.random() < 0.08:
        return ""
    if spec.type == "id":
        return f"{_prefix(spec.name)}-{seed % 1000:03d}-{index:03d}"
    if spec.type == "email":
        return f"fixture{seed % 1000000:06d}{index:03d}@example.com"
    if spec.type == "name":
        value = NAME_POOL[(seed + index * 7) % len(NAME_POOL)]
        return f"{value}-{index:03d}" if spec.unique else value
    if spec.type == "text":
        return f"{spec.label or spec.name} 示例 {index:02d}"
    if spec.type == "date":
        base = date(2026, 1, 1)
        return (base + timedelta(days=(seed + index * 17) % 365)).isoformat()
    if spec.type == "bool":
        return "true" if (seed + index) % 2 else "false"
    if spec.type == "enum":
        return spec.enum[(seed + index) % len(spec.enum)]
    if spec.type == "int":
        low = int(spec.min) if spec.min is not None else 0
        high = int(spec.max) if spec.max is not None else 9999
        if low > high:
            raise DomainError(f"{spec.name} 的整数上下限不成立")
        return str(rng.randint(low, high))
    if spec.type == "decimal":
        low_dec = spec.min if spec.min is not None else Decimal("0.01")
        high_dec = spec.max if spec.max is not None else Decimal("999999.99")
        if low_dec > high_dec:
            raise DomainError(f"{spec.name} 的小数上下限不成立")
        span = high_dec - low_dec
        value_dec = low_dec + (span * Decimal(str(rng.random()))).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        if value_dec > high_dec:
            value_dec = high_dec
        return _decimal_text(value_dec)
    raise DomainError(f"字段 {spec.name} 的类型 {spec.type} 没有生成器")


def _unique_value(
    spec: FieldSpec,
    seed: int,
    index: int,
    rng: random.Random,
    seen: dict[str, set[str]],
) -> str:
    value = _base_value(spec, seed, index, rng)
    if not spec.unique or not value:
        return value
    if value not in seen[spec.name]:
        seen[spec.name].add(value)
        return value
    for attempt in range(1, 80):
        value = _base_value(spec, seed, index + attempt * 1000, rng)
        if value and value not in seen[spec.name]:
            seen[spec.name].add(value)
            return value
    raise DomainError(f"{spec.name} 无法生成足够多的唯一值；请减少行数或缩小范围")


def _normal_rows(
    fields: list[FieldSpec],
    count: int,
    seed: int,
    rng: random.Random,
    seen: dict[str, set[str]],
) -> list[_Row]:
    rows: list[_Row] = []
    for number in range(1, count + 1):
        values = {
            spec.name: _unique_value(spec, seed, number, rng, seen)
            for spec in fields
        }
        rows.append(_Row(row_id=f"N-{number:02d}", case_type="normal", scenario=None, values=values))
    return rows


def _over_max(spec: FieldSpec) -> str:
    if spec.max is None:
        raise DomainError(f"{spec.name} 没有 max，不能生成 over_max")
    if spec.type == "decimal":
        return _decimal_text(spec.max + Decimal("1"))
    return str(int(spec.max) + 1)


def _under_min(spec: FieldSpec) -> str:
    if spec.min is None:
        raise DomainError(f"{spec.name} 没有 min，不能生成 under_min")
    if spec.type == "decimal":
        return _decimal_text(spec.min - Decimal("1"))
    return str(int(spec.min) - 1)


def _extreme(spec: FieldSpec) -> str:
    if spec.type == "date":
        return "2100-12-31"
    if spec.type in {"text", "name"}:
        return "极" * 200
    if spec.max is not None:
        return _decimal_text(spec.max) if spec.type == "decimal" else str(int(spec.max))
    if spec.min is not None:
        return _decimal_text(spec.min) if spec.type == "decimal" else str(int(spec.min))
    return "0"


def _scenario_row(
    scenario: Scenario,
    template: _Row,
    normal_rows: list[_Row],
    fields: list[FieldSpec],
    seed: int,
    index: int,
    rng: random.Random,
    seen: dict[str, set[str]],
) -> _Row:
    spec_by_name = {spec.name: spec for spec in fields}
    target = spec_by_name[scenario.field]
    values = dict(template.values)
    if scenario.kind == "nullable_empty" or scenario.kind == "required_empty":
        values[target.name] = ""
    elif scenario.kind == "duplicate_value":
        candidates = [row.values.get(target.name, "") for row in normal_rows if row.values.get(target.name, "")]
        if not candidates:
            raise DomainError(f"{target.name} 没有非空正常值可复制，无法生成重复值")
        values[target.name] = candidates[0]
    elif scenario.kind == "invalid_date":
        values[target.name] = "2026-02-30"
    elif scenario.kind == "over_max":
        values[target.name] = _over_max(target)
    elif scenario.kind == "under_min":
        values[target.name] = _under_min(target)
    elif scenario.kind == "bad_email":
        values[target.name] = "not-an-email"
    elif scenario.kind == "long_text":
        values[target.name] = "长" * 201
    elif scenario.kind == "extreme_value":
        values[target.name] = _extreme(target)
    else:
        raise DomainError(f"未知场景：{scenario.kind}")

    # 边界/无效行只允许目标字段出现预期错误；其他 unique 字段重新取值，避免
    # 因为复制了正常行而额外撞出 unique。
    for spec in fields:
        if spec.name == target.name or not spec.unique:
            continue
        values[spec.name] = _unique_value(spec, seed, index + 100, rng, seen)
    return _Row(
        row_id=f"B-{index:02d}",
        case_type="boundary" if scenario.expected_code == "" else "invalid",
        scenario=scenario,
        values=values,
        expected_code=scenario.expected_code,
    )


def _csv_bytes(header: list[str], rows: Iterable[dict[str, str]]) -> bytes:
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=header, lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({name: row.get(name, "") for name in header})
    return out.getvalue().encode("utf-8")


def _expectations_bytes(rows: list[_Row]) -> bytes:
    out = io.StringIO(newline="")
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["row_no", "row_id", "case_type", "scenario", "field", "expected_code", "actual_codes", "row_status"])
    for number, row in enumerate(rows, start=1):
        writer.writerow([
            number,
            row.row_id,
            row.case_type,
            row.scenario.display if row.scenario else "",
            row.scenario.field if row.scenario else "",
            row.expected_code,
            "|".join(row.actual_codes),
            row.row_status,
        ])
    return out.getvalue().encode("utf-8")


def _json_bytes(
    fields: list[FieldSpec],
    scenarios: list[Scenario],
    rows: list[_Row],
    seed: int,
    test_goal: str,
    schema_name: str,
    counts: dict[str, int],
) -> bytes:
    payload = {
        "contract": "fixture-forge.v1",
        "schema_name": schema_name,
        "seed": seed,
        "counts": counts,
        "schema": schema_to_records(fields),
        "scenarios": [
            {"field": item.field, "kind": item.kind, "label": item.display, "expected_code": item.expected_code}
            for item in scenarios
        ],
        "test_goal": test_goal,
        "rows": [
            {
                "row_no": number,
                "row_id": row.row_id,
                "case_type": row.case_type,
                "scenario": row.scenario.display if row.scenario else "",
                "field": row.scenario.field if row.scenario else "",
                "expected_code": row.expected_code,
                "actual_codes": row.actual_codes,
                "row_status": row.row_status,
                "values": row.values,
            }
            for number, row in enumerate(rows, start=1)
        ],
    }
    return (json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=False) + "\n").encode("utf-8")


def _sha(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _manifest_bytes(
    fields: list[FieldSpec],
    scenarios: list[Scenario],
    seed: int,
    test_goal: str,
    schema_name: str,
    counts: dict[str, int],
    content: dict[str, bytes],
) -> bytes:
    payload = {
        "contract": "fixture-forge.v1",
        "product": "Fixture Forge",
        # 这是导出样本合同版本，不随应用署名补丁变化。
        "version": "0.1.2",
        "schema_name": schema_name,
        "schema": schema_to_csv(fields),
        "seed": seed,
        "normal_rows": counts["normal"],
        "boundary_rows": counts["boundary"],
        "invalid_rows": counts["invalid"],
        "total_rows": counts["total"],
        "scenario_count": len(scenarios),
        "test_goal": test_goal,
        "files": {name: {"sha256": _sha(content[name]), "bytes": len(content[name])} for name in CONTENT_FILES},
    }
    return (json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def _zip_bytes(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name in sorted(files):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            # Fix the "version made by" host byte so Linux and Windows produce
            # byte-identical archives, not just equal extracted contents.
            info.create_system = 3
            info.external_attr = 0o644 << 16
            archive.writestr(info, files[name])
    return buffer.getvalue()


def _file_meta(files: dict[str, bytes], sizes: dict[str, int] | None = None) -> list[dict[str, Any]]:
    labels = {
        "fixture.csv": "样本 CSV",
        "fixture.json": "样本 JSON + 期望",
        "expectations.csv": "期望结果表",
        "manifest.json": "清单 / 哈希",
        "SHA256SUMS.txt": "校验和",
        "fixture-pack.zip": "完整样本包",
    }
    content_types = {
        "fixture.csv": "text/csv; charset=utf-8",
        "fixture.json": "application/json; charset=utf-8",
        "expectations.csv": "text/csv; charset=utf-8",
        "manifest.json": "application/json; charset=utf-8",
        "SHA256SUMS.txt": "text/plain; charset=utf-8",
        "fixture-pack.zip": "application/zip",
    }
    return [
        {
            "name": name,
            "label": labels.get(name, name),
            "content_type": content_types.get(name, "application/octet-stream"),
            "bytes": sizes[name] if sizes and name in sizes else len(files[name]),
            "sha256": _sha(files[name]),
        }
        for name in sorted(files)
    ]


def generate(
    fields: list[FieldSpec],
    scenarios: list[Scenario],
    seed: int,
    count: int,
    test_goal: str = "",
    schema_name: str = "未命名字段表",
) -> dict[str, Any]:
    """生成一整套样本，返回可直接给 UI/服务层的结果。"""
    if not fields:
        raise DomainError("字段表为空")
    if not 1 <= count <= 100:
        raise DomainError("正常行数需在 1–100 之间")
    if seed < 0 or seed > 2_147_483_647:
        raise DomainError("随机种子需在 0–2147483647 之间")
    rng = random.Random(seed)
    seen: dict[str, set[str]] = {spec.name: set() for spec in fields if spec.unique}
    normal_rows = _normal_rows(fields, count, seed, rng, seen)
    scenario_rows: list[_Row] = []
    for index, scenario in enumerate(scenarios, start=1):
        scenario_rows.append(
            _scenario_row(scenario, normal_rows[0], normal_rows, fields, seed, index, rng, seen)
        )

    rows = normal_rows + scenario_rows
    issues = validate_rows(fields, [row.values for row in rows])
    for row, row_issues in zip(rows, issues):
        codes = [issue["code"] for issue in row_issues]
        row.actual_codes = codes
        if row.case_type in {"normal", "boundary"}:
            if codes:
                raise DomainError(
                    f"{row.row_id} 本应合法，却出现 {', '.join(codes)}；"
                    f"{row_issues[0]['message']}"
                )
            row.row_status = "pass"
        else:
            expected = row.expected_code
            if not expected:
                raise DomainError(f"{row.row_id} 是故意无效行，但没有 expected_code")
            if set(codes) != {expected}:
                actual = ", ".join(codes) or "无错误"
                raise DomainError(
                    f"{row.row_id} 期望只有 {expected}，实际为 {actual}；"
                    "请修正场景或字段规格，不能把未命中的样本当作通过"
                )
            row.row_status = "expected_error"

    counts = {
        "normal": len(normal_rows),
        "boundary": sum(1 for row in scenario_rows if row.case_type == "boundary"),
        "invalid": sum(1 for row in scenario_rows if row.case_type == "invalid"),
        "total": len(rows),
    }
    header = [spec.name for spec in fields]
    fixture_csv = _csv_bytes(header, [row.values for row in rows])
    fixture_json = _json_bytes(fields, scenarios, rows, seed, test_goal, schema_name, counts)
    expectations_csv = _expectations_bytes(rows)
    content = {
        "fixture.csv": fixture_csv,
        "fixture.json": fixture_json,
        "expectations.csv": expectations_csv,
    }
    manifest_json = _manifest_bytes(fields, scenarios, seed, test_goal, schema_name, counts, content)
    checksums = "".join(
        f"{_sha(content[name])}  {name}\n" for name in CONTENT_FILES
    ).encode("utf-8")
    files: dict[str, bytes] = {
        **content,
        "manifest.json": manifest_json,
        "SHA256SUMS.txt": checksums,
    }
    pack = _zip_bytes(files)
    files["fixture-pack.zip"] = pack
    file_meta = _file_meta(files)
    pack_sha256 = _sha(pack)

    preflight = []
    for number, row in enumerate(rows, start=1):
        preflight.append([
            str(number),
            CASE_LABELS.get(row.case_type, row.case_type),
            row.row_id,
            row.scenario.display if row.scenario else "正常生成",
            row.scenario.field if row.scenario else "—",
            row.expected_code or "无错误",
            "|".join(row.actual_codes) if row.actual_codes else "无错误",
            "通过" if row.row_status == "pass" else "按预期失败",
        ])
    preview_rows = [
        [str(number), CASE_LABELS.get(row.case_type, row.case_type), *[row.values.get(name, "") for name in header]]
        for number, row in enumerate(rows[:12], start=1)
    ]
    if len(rows) > 12:
        preview_rows.append(["…", f"其余 {len(rows) - 12} 行", *["" for _ in header]])

    summary = (
        f"种子 {seed} 生成 {counts['total']} 行：{counts['normal']} 条正常、"
        f"{counts['boundary']} 条边界、{counts['invalid']} 条故意无效；全部期望已核对。"
    )
    metrics = [
        {"label": "正常行", "value": str(counts["normal"])},
        {"label": "边界行", "value": str(counts["boundary"])},
        {"label": "故意无效", "value": str(counts["invalid"])},
        {"label": "种子", "value": str(seed)},
        {"label": "总行数", "value": str(counts["total"])},
    ]
    sections = [
        {
            "heading": "预检结果",
            "type": "table",
            "columns": ["#", "类型", "行号", "场景", "字段", "期望错误", "实际错误", "结论"],
            "rows": preflight,
        },
        {
            "heading": "生成预览",
            "type": "table",
            "columns": ["#", "类型", *header],
            "rows": preview_rows,
        },
    ]
    return {
        "status": "ok",
        "title": f"样本包 · {schema_name}",
        "summary": summary,
        "metrics": metrics,
        "sections": sections,
        "stats": counts,
        "schema_name": schema_name,
        "test_goal": test_goal,
        "seed": seed,
        "count": count,
        "schema": schema_to_records(fields),
        "scenarios": [
            {"field": item.field, "kind": item.kind, "label": item.display, "expected_code": item.expected_code}
            for item in scenarios
        ],
        "rows": [
            {
                "row_no": number,
                "row_id": row.row_id,
                "case_type": row.case_type,
                "scenario": row.scenario.display if row.scenario else "",
                "field": row.scenario.field if row.scenario else "",
                "expected_code": row.expected_code,
                "actual_codes": row.actual_codes,
                "row_status": row.row_status,
                "values": row.values,
            }
            for number, row in enumerate(rows, start=1)
        ],
        "files": files,
        "file_meta": file_meta,
        "pack_sha256": pack_sha256,
        "counts": counts,
        "levels": {
            "normal": counts["normal"],
            "boundary": counts["boundary"],
            "invalid": counts["invalid"],
        },
    }


__all__ = ["generate", "CASE_LABELS", "CONTENT_FILES"]
