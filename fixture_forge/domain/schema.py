"""字段规格、边界场景与单格校验。

这里是纯函数：不读数据库、不启动 Web、不请求模型。Web、CLI、导出共用同一套
解析和校验规则，避免页面能提交、导出却失败。
"""
from __future__ import annotations

import csv
import io
import json
import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any, Iterable, Literal

from pydantic import BaseModel, ConfigDict, Field

from .errors import DomainError

FieldType = Literal["id", "text", "name", "email", "date", "decimal", "int", "bool", "enum"]

SUPPORTED_TYPES: tuple[str, ...] = (
    "id",
    "text",
    "name",
    "email",
    "date",
    "decimal",
    "int",
    "bool",
    "enum",
)

TYPE_LABELS = {
    "id": "编号",
    "text": "文本",
    "name": "姓名",
    "email": "邮箱",
    "date": "日期",
    "decimal": "小数",
    "int": "整数",
    "bool": "布尔",
    "enum": "枚举",
}

SCENARIO_KINDS: tuple[str, ...] = (
    "nullable_empty",
    "required_empty",
    "duplicate_value",
    "invalid_date",
    "over_max",
    "under_min",
    "bad_email",
    "long_text",
    "extreme_value",
)

KIND_LABELS = {
    "nullable_empty": "可空字段留空",
    "required_empty": "必填字段留空",
    "duplicate_value": "重复唯一值",
    "invalid_date": "不存在的日期",
    "over_max": "超过上限",
    "under_min": "低于下限",
    "bad_email": "非法邮箱",
    "long_text": "超长文本",
    "extreme_value": "极值边界",
}

KIND_CODES = {
    "nullable_empty": "",
    "required_empty": "required",
    "duplicate_value": "unique",
    "invalid_date": "date",
    "over_max": "max",
    "under_min": "min",
    "bad_email": "email",
    "long_text": "length",
    "extreme_value": "",
}

NUMERIC_TYPES = {"decimal", "int"}
FIELD_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,39}$")
ID_RE = re.compile(r"^[A-Z]{2,5}-\d{3,8}(?:-\d{1,8})?$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
TRUE_VALUES = {"1", "true", "yes", "y", "是"}
FALSE_VALUES = {"0", "false", "no", "n", "否", ""}


class FieldSpec(BaseModel):
    """一个字段的生成与校验合同。"""

    model_config = ConfigDict(extra="ignore")

    name: str
    type: FieldType
    nullable: bool = False
    unique: bool = False
    min: Decimal | None = None
    max: Decimal | None = None
    enum: list[str] = Field(default_factory=list)
    label: str = ""

    @property
    def display(self) -> str:
        return self.label.strip() or self.name

    @property
    def numeric(self) -> bool:
        return self.type in NUMERIC_TYPES


class Scenario(BaseModel):
    """一条要故意制造或刚好合法的边界场景。"""

    model_config = ConfigDict(extra="ignore")

    field: str
    kind: str
    label: str = ""
    expected_code: str = ""

    @property
    def display(self) -> str:
        return self.label.strip() or KIND_LABELS.get(self.kind, self.kind)


def _as_bool(value: Any, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    text = str(value or "").strip().lower()
    if text in TRUE_VALUES:
        return True
    if text in FALSE_VALUES:
        return False
    raise DomainError(f"布尔值无法识别：{value!r}；请写 yes/no 或 true/false")


def _as_decimal(value: Any, label: str) -> Decimal | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        number = Decimal(text)
    except (InvalidOperation, ValueError) as exc:
        raise DomainError(f"{label} 不是有效数字：{text}") from exc
    if not number.is_finite():
        raise DomainError(f"{label} 必须是有限数字")
    return number


def _enum_values(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        raw = [str(item).strip() for item in value]
    else:
        raw = re.split(r"[|;,]", str(value))
    values = [item for item in (part.strip() for part in raw) if item]
    if len(values) != len(set(values)):
        raise DomainError("枚举值不能重复")
    return values


def _spec_from_mapping(row: dict[str, Any], index: int) -> FieldSpec:
    normalized = {str(key or "").strip().lower(): value for key, value in row.items()}
    name = str(normalized.get("field") or normalized.get("name") or "").strip()
    type_name = str(normalized.get("type") or "").strip().lower()
    if not name:
        raise DomainError(f"第 {index} 个字段缺少字段名（field）")
    if not FIELD_NAME_RE.fullmatch(name):
        raise DomainError(f"字段名 {name!r} 不合法；使用字母开头的英文字母、数字或下划线")
    if not type_name:
        raise DomainError(f"字段 {name} 缺少 type")
    if type_name not in SUPPORTED_TYPES:
        raise DomainError(f"字段 {name} 的类型 {type_name!r} 不支持；可用：{', '.join(SUPPORTED_TYPES)}")

    nullable = _as_bool(normalized.get("nullable"), False)
    unique = _as_bool(normalized.get("unique"), False)
    label = str(normalized.get("label") or "").strip()[:40]
    enum_values = _enum_values(normalized.get("enum"))
    min_value = _as_decimal(normalized.get("min"), f"{name}.min")
    max_value = _as_decimal(normalized.get("max"), f"{name}.max")

    if type_name == "enum" and not enum_values:
        raise DomainError(f"字段 {name} 是 enum，但 enum 为空")
    if type_name != "enum" and enum_values:
        raise DomainError(f"字段 {name} 不是 enum，不能填 enum 值")
    if type_name not in NUMERIC_TYPES and (min_value is not None or max_value is not None):
        raise DomainError(f"字段 {name} 不是数值类型，不能填 min/max")
    if type_name == "int":
        if min_value is not None and min_value != min_value.to_integral_value():
            raise DomainError(f"字段 {name} 是整数，min 必须是整数")
        if max_value is not None and max_value != max_value.to_integral_value():
            raise DomainError(f"字段 {name} 是整数，max 必须是整数")
    if min_value is not None and max_value is not None and min_value > max_value:
        raise DomainError(f"字段 {name} 的 min 不能大于 max")
    if type_name == "decimal":
        for label_name, number in (("min", min_value), ("max", max_value)):
            if number is None:
                continue
            exponent = number.as_tuple().exponent
            if isinstance(exponent, int) and exponent < -2:
                raise DomainError(f"字段 {name} 的 {label_name} 最多两位小数")

    return FieldSpec(
        name=name,
        type=type_name,  # type: ignore[arg-type]
        nullable=nullable,
        unique=unique,
        min=min_value,
        max=max_value,
        enum=enum_values,
        label=label,
    )


def parse_schema_text(text: str) -> list[FieldSpec]:
    """接受 CSV（field,type,...）或 JSON 数组，返回去重后的字段规格。"""
    raw = (text or "").lstrip("\ufeff").strip()
    if not raw:
        raise DomainError("字段表为空；至少写一行 field,type")

    rows: list[dict[str, Any]]
    if raw.startswith("[") or raw.startswith("{"):
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise DomainError(f"字段 JSON 不合法：第 {exc.lineno} 行附近") from exc
        if isinstance(payload, dict):
            payload = payload.get("fields")
        if not isinstance(payload, list) or not payload:
            raise DomainError("字段 JSON 必须是非空数组，或包含 fields 数组")
        rows = [item for item in payload if isinstance(item, dict)]
        if len(rows) != len(payload):
            raise DomainError("字段 JSON 的每一项都必须是对象")
    else:
        reader = csv.DictReader(io.StringIO(raw))
        if not reader.fieldnames:
            raise DomainError("字段表缺少表头；需要 field,type")
        headers = {(name or "").strip().lower() for name in reader.fieldnames}
        if "field" not in headers and "name" not in headers:
            raise DomainError("字段表缺少 field 列")
        if "type" not in headers:
            raise DomainError("字段表缺少 type 列")
        rows = [dict(row) for row in reader]

    if not rows:
        raise DomainError("字段表没有数据行")
    if len(rows) > 40:
        raise DomainError("字段最多 40 个；超过时请拆成多张样本表")
    specs = [_spec_from_mapping(row, index + 1) for index, row in enumerate(rows)]
    names = [spec.name for spec in specs]
    duplicates = sorted({name for name in names if names.count(name) > 1})
    if duplicates:
        raise DomainError(f"字段名重复：{', '.join(duplicates)}")
    return specs


def _value_issue(spec: FieldSpec, code: str, message: str) -> dict[str, str]:
    return {"field": spec.name, "code": code, "message": f"{spec.display}：{message}"}


def value_issues(spec: FieldSpec, value: Any) -> list[dict[str, str]]:
    """校验一个单元格。返回可逐项展示的错误码，不给异常堆栈。"""
    text = "" if value is None else str(value).strip()
    if not text:
        if spec.nullable:
            return []
        return [_value_issue(spec, "required", "必填")]

    if spec.type == "id" and not ID_RE.fullmatch(text):
        return [_value_issue(spec, "format", "编号格式应为 OI-501-001 这样的大写前缀-数字")]
    if spec.type in {"text", "name"} and len(text) > 200:
        return [_value_issue(spec, "length", "不能超过 200 个字符")]
    if spec.type == "email" and not EMAIL_RE.fullmatch(text):
        return [_value_issue(spec, "email", "邮箱格式不合法")]
    if spec.type == "date":
        try:
            parsed = date.fromisoformat(text)
        except ValueError:
            return [_value_issue(spec, "date", "不是有效日期，格式应为 YYYY-MM-DD")]
        if not 1900 <= parsed.year <= 2100:
            return [_value_issue(spec, "date", "日期年份需在 1900–2100 之间")]
        return []
    if spec.type == "bool" and text.lower() not in {"true", "false", "yes", "no", "1", "0"}:
        return [_value_issue(spec, "format", "布尔值应写 true/false 或 yes/no")]
    if spec.type == "enum" and text not in spec.enum:
        return [_value_issue(spec, "enum", f"不在枚举范围内：{', '.join(spec.enum)}")]

    number: Decimal | None = None
    if spec.type == "decimal":
        try:
            number = Decimal(text)
        except (InvalidOperation, ValueError):
            return [_value_issue(spec, "format", "不是有效小数")]
        if not number.is_finite():
            return [_value_issue(spec, "format", "必须是有限小数")]
        exponent = number.as_tuple().exponent
        if isinstance(exponent, int) and exponent < -2:
            return [_value_issue(spec, "scale", "最多两位小数")]
    elif spec.type == "int":
        if not re.fullmatch(r"-?\d+", text):
            return [_value_issue(spec, "format", "不是整数")]
        number = Decimal(text)
    if number is not None:
        if spec.min is not None and number < spec.min:
            return [_value_issue(spec, "min", f"不能小于 {spec.min}")]
        if spec.max is not None and number > spec.max:
            return [_value_issue(spec, "max", f"不能大于 {spec.max}")]
    return []


def validate_rows(fields: Iterable[FieldSpec], rows: Iterable[dict[str, Any]]) -> list[list[dict[str, str]]]:
    """逐行校验，并把 unique 跨行重复挂到后出现的行。"""
    specs = list(fields)
    row_list = list(rows)
    issues: list[list[dict[str, str]]] = []
    seen: dict[str, set[str]] = {spec.name: set() for spec in specs if spec.unique}
    for row in row_list:
        row_issues: list[dict[str, str]] = []
        for spec in specs:
            value = row.get(spec.name)
            row_issues.extend(value_issues(spec, value))
            text = "" if value is None else str(value).strip()
            if spec.unique and text:
                if text in seen[spec.name]:
                    row_issues.append(_value_issue(spec, "unique", "与前面的行重复（unique）"))
                else:
                    seen[spec.name].add(text)
        issues.append(row_issues)
    return issues


def _scenario_error(line_no: int, message: str) -> DomainError:
    return DomainError(f"场景第 {line_no} 行：{message}")


def parse_scenarios(text: str, fields: Iterable[FieldSpec]) -> list[Scenario]:
    """解析 field|kind|label|expected；空行与 # 注释忽略。"""
    raw = (text or "").strip()
    if not raw:
        return []
    specs = {spec.name: spec for spec in fields}
    scenarios: list[Scenario] = []
    for line_no, line in enumerate(raw.splitlines(), start=1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "|" in line:
            parts = [part.strip() for part in line.split("|", 3)]
        else:
            parts = [part.strip() for part in next(csv.reader([line]))]
            parts += [""] * (4 - len(parts))
        if len(parts) < 2 or not parts[0] or not parts[1]:
            raise _scenario_error(line_no, "需要 field|kind，例如 email|nullable_empty")
        name, kind = parts[0], parts[1]
        if name not in specs:
            raise _scenario_error(line_no, f"字段 {name} 不在字段表中")
        if kind not in SCENARIO_KINDS:
            raise _scenario_error(line_no, f"未知场景 {kind}；可用：{', '.join(SCENARIO_KINDS)}")
        spec = specs[name]
        label = (parts[2] if len(parts) > 2 else "") or KIND_LABELS[kind]
        expected = (parts[3] if len(parts) > 3 else "") or KIND_CODES[kind]
        if kind == "nullable_empty" and not spec.nullable:
            raise _scenario_error(line_no, f"字段 {name} 不是 nullable，不能做可空留空")
        if kind == "required_empty" and spec.nullable:
            raise _scenario_error(line_no, f"字段 {name} 是 nullable，不能做必填留空")
        if kind == "duplicate_value" and not spec.unique:
            raise _scenario_error(line_no, f"字段 {name} 没有 unique，不能做重复唯一值")
        if kind == "invalid_date" and spec.type != "date":
            raise _scenario_error(line_no, f"字段 {name} 不是 date")
        if kind == "over_max" and (not spec.numeric or spec.max is None):
            raise _scenario_error(line_no, f"字段 {name} 没有数值上限，不能做 over_max")
        if kind == "under_min" and (not spec.numeric or spec.min is None):
            raise _scenario_error(line_no, f"字段 {name} 没有数值下限，不能做 under_min")
        if kind == "bad_email" and spec.type != "email":
            raise _scenario_error(line_no, f"字段 {name} 不是 email")
        if kind == "long_text" and spec.type not in {"text", "name"}:
            raise _scenario_error(line_no, f"字段 {name} 不是文本")
        if kind == "extreme_value" and spec.type not in {"decimal", "int", "date", "text", "name"}:
            raise _scenario_error(line_no, f"字段 {name} 不支持极值边界")
        scenarios.append(Scenario(field=name, kind=kind, label=label[:60], expected_code=expected.strip()[:40]))
    return scenarios


def schema_to_csv(fields: Iterable[FieldSpec]) -> str:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["field", "type", "nullable", "unique", "min", "max", "enum", "label"])
    for spec in fields:
        writer.writerow([
            spec.name,
            spec.type,
            "yes" if spec.nullable else "no",
            "yes" if spec.unique else "no",
            "" if spec.min is None else str(spec.min),
            "" if spec.max is None else str(spec.max),
            "|".join(spec.enum),
            spec.label,
        ])
    return out.getvalue()


def schema_to_records(fields: Iterable[FieldSpec]) -> list[dict[str, Any]]:
    return [
        {
            "name": spec.name,
            "type": spec.type,
            "nullable": spec.nullable,
            "unique": spec.unique,
            "min": None if spec.min is None else str(spec.min),
            "max": None if spec.max is None else str(spec.max),
            "enum": list(spec.enum),
            "label": spec.label,
        }
        for spec in fields
    ]


def scenarios_to_text(scenarios: Iterable[Scenario]) -> str:
    return "\n".join(f"{item.field}|{item.kind}|{item.label}|{item.expected_code}" for item in scenarios)


def scenario_counts(scenarios: Iterable[Scenario]) -> dict[str, int]:
    counts = {"boundary": 0, "invalid": 0}
    for item in scenarios:
        counts["boundary" if item.expected_code == "" else "invalid"] += 1
    return counts


__all__ = [
    "FieldSpec",
    "Scenario",
    "SUPPORTED_TYPES",
    "TYPE_LABELS",
    "SCENARIO_KINDS",
    "KIND_LABELS",
    "KIND_CODES",
    "value_issues",
    "validate_rows",
    "parse_schema_text",
    "parse_scenarios",
    "schema_to_csv",
    "schema_to_records",
    "scenarios_to_text",
    "scenario_counts",
]
