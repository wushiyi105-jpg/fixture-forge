"""AI 样本规格复核：判断、解释、复核备忘录，以及读取工具结果的有限规划。

模型只读应用层整理过的字段规格、边界场景、覆盖统计和工具返回。模型 Key、
设置和原始表单不进模型；样本包能否导出由领域规则按未覆盖的关键字段和
前置条件判定，工具不接受任意字段名、文件路径、SQL 或网络地址。
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Callable, Literal

from pydantic import BaseModel, Field, ValidationError

from fixture_forge.ports.model_client import ModelClient, ModelError

MAX_STEPS = 5
MAX_TEXT = 6000
LIMITS = (
    "只核对本次模板的字段类型、可空/唯一/上下限/枚举和边界场景覆盖；"
    "不核对真实业务数据真伪，也不替未录入的字段补造场景。"
)
ALLOWED_TOOLS = {
    "schema_context": "读取模板名称、版本、修订号、字段与场景整体统计；无参数。",
    "pending_gaps": "读取缺少场景覆盖的字段及缺口原因；无参数。",
    "field_context": "读取一个字段的公开规格与其关联场景；参数只能是本模板内的字段名。",
    "coverage_basis": "按领域规则汇总导出前置条件、覆盖缺口和可导出条件；无参数。",
}

# 需要场景覆盖才能验证校验规则的关键字段类型。
CRITICAL_TYPES = {"email", "date", "enum", "decimal", "int"}


class ReviewError(ValueError):
    """用户可读的复核失败；页面保留当前模板并给重试/手工处理入口。"""


class Citation(BaseModel):
    source: str = Field(default="", max_length=120)
    label: str = Field(default="", max_length=160)
    value: str = Field(default="", max_length=240)


class Judgment(BaseModel):
    severity: Literal["none", "low", "medium", "high"]
    categories: list[str] = Field(default_factory=list, max_length=8)
    rationale: str = Field(min_length=1, max_length=2000)
    citations: list[Citation] = Field(default_factory=list, max_length=12)
    uncertainties: list[str] = Field(default_factory=list, max_length=8)


class Explanation(BaseModel):
    summary: str = Field(min_length=1, max_length=2000)
    points: list[str] = Field(default_factory=list, max_length=8)
    citations: list[Citation] = Field(default_factory=list, max_length=12)
    uncertainty: str = Field(default="", max_length=600)


class Memo(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    body: str = Field(min_length=1, max_length=MAX_TEXT)
    citations: list[Citation] = Field(default_factory=list, max_length=12)


class PlanDecision(BaseModel):
    action: str = Field(min_length=1, max_length=40)
    args: dict[str, Any] = Field(default_factory=dict)
    reason: str = Field(default="", max_length=600)


def _text(value: Any, limit: int = 240) -> str:
    return str(value if value is not None else "")[:limit]


def _public_field(field: dict[str, Any]) -> dict[str, Any]:
    return {
        "name": _text(field.get("name"), 40),
        "type": _text(field.get("type"), 16),
        "nullable": bool(field.get("nullable", False)),
        "unique": bool(field.get("unique", False)),
        "min": None if field.get("min") is None else _text(field.get("min"), 24),
        "max": None if field.get("max") is None else _text(field.get("max"), 24),
        "enum": [str(item) for item in field.get("enum", [])],
        "label": _text(field.get("label"), 80),
    }


def _public_scenario(scenario: dict[str, Any]) -> dict[str, Any]:
    return {
        "field": _text(scenario.get("field"), 40),
        "kind": _text(scenario.get("kind"), 40),
        "label": _text(scenario.get("label"), 80),
        "expected_code": _text(scenario.get("expected_code"), 40),
    }


def _is_critical(field: dict[str, Any]) -> bool:
    return bool(field.get("unique")) or str(field.get("type")) in CRITICAL_TYPES


def build_context(schema: dict[str, Any]) -> dict[str, Any]:
    """只发送复核所需的公开业务字段；模型 Key、设置和原始表单不进模型。"""
    raw_fields = schema.get("fields") or []
    raw_scenarios = schema.get("scenarios") or []
    fields = [_public_field(row) for row in raw_fields]
    scenarios = [_public_scenario(row) for row in raw_scenarios]
    covered = {scenario["field"] for scenario in scenarios}
    critical_fields = [field for field in fields if _is_critical(field)]
    uncovered_critical = [field for field in critical_fields if field["name"] not in covered]
    uncovered_other = [field for field in fields if field["name"] not in covered and not _is_critical(field)]
    boundary = sum(1 for scenario in scenarios if scenario["expected_code"] == "")
    invalid = len(scenarios) - boundary
    counts = {
        "field_count": len(fields),
        "scenario_count": len(scenarios),
        "boundary": boundary,
        "invalid": invalid,
        "covered": len(covered),
        "critical_count": len(critical_fields),
        "uncovered_critical": len(uncovered_critical),
        "uncovered_other": len(uncovered_other),
    }
    metrics = [
        {"label": "字段总数", "value": str(counts["field_count"])},
        {"label": "场景总数", "value": str(counts["scenario_count"])},
        {"label": "边界场景", "value": str(boundary)},
        {"label": "故意无效", "value": str(invalid)},
        {"label": "未覆盖关键字段", "value": str(counts["uncovered_critical"])},
        {"label": "未覆盖普通字段", "value": str(counts["uncovered_other"])},
    ]
    return {
        "schema": {
            "id": _text(schema.get("id"), 24),
            "name": _text(schema.get("name"), 120),
            "description": _text(schema.get("description"), 300),
            "version": schema.get("version"),
            "revision": schema.get("revision"),
        },
        "fields": fields,
        "scenarios": scenarios,
        "uncovered_critical": uncovered_critical,
        "uncovered_other": uncovered_other,
        "counts": counts,
        "metrics": metrics,
        "allowed_tools": ALLOWED_TOOLS,
        "limits": LIMITS,
    }


def _tool_schema_context(context: dict[str, Any]) -> dict[str, Any]:
    schema = context["schema"]
    counts = context["counts"]
    return {
        "schema": schema,
        "counts": counts,
        "metrics": context["metrics"],
        "quick_summary": (
            f"模板 {schema['name']}（rev {schema['revision']}）；共 {counts['field_count']} 个字段、"
            f"{counts['scenario_count']} 条场景（边界 {counts['boundary']}、故意无效 {counts['invalid']}）；"
            f"{counts['uncovered_critical']} 个关键字段、{counts['uncovered_other']} 个普通字段缺少场景覆盖。"
        ),
    }


def _tool_pending_gaps(context: dict[str, Any]) -> dict[str, Any]:
    gaps = [
        {"field": field["name"], "critical": True, "reason": "关键字段没有对应边界或无效场景，校验规则未被样本覆盖"}
        for field in context["uncovered_critical"]
    ] + [
        {"field": field["name"], "critical": False, "reason": "普通字段没有对应场景，可按需要补充"}
        for field in context["uncovered_other"]
    ]
    return {
        "gaps": gaps,
        "count": len(gaps),
        "summary": f"{len(gaps)} 个字段缺少场景覆盖。" if gaps else "所有字段都已有场景覆盖。",
    }


def _tool_field_context(context: dict[str, Any], args: dict[str, Any]) -> dict[str, Any]:
    if set(args) - {"field_name"}:
        raise ReviewError("field_context 只接受 field_name 参数")
    field_name = _text(args.get("field_name"), 60).strip()
    if not field_name:
        raise ReviewError("field_context 需要本模板内的字段名")
    item = next((row for row in context["fields"] if row["name"] == field_name), None)
    if item is None:
        raise ReviewError("该字段不在本次模板中，不能读取任意字段")
    related = [scenario for scenario in context["scenarios"] if scenario["field"] == field_name]
    return {
        **item,
        "scenarios": related,
        "summary": (
            f"{item['name']}（{item['type']}，{'可空' if item['nullable'] else '必填'}，"
            f"{'唯一' if item['unique'] else '非唯一'}）；关联 {len(related)} 条场景。"
        ),
    }


def _tool_coverage_basis(context: dict[str, Any]) -> dict[str, Any]:
    counts = context["counts"]
    actions: list[str] = []
    if counts["uncovered_critical"]:
        actions.append("关键字段缺少场景覆盖：先为唯一/邮箱/日期/枚举/数值字段补充边界或无效场景，再导出样本包。")
    if counts["uncovered_other"]:
        actions.append("普通字段缺少场景：按测试目标决定是否补充可空或长文本场景。")
    if counts["uncovered_critical"] == 0:
        actions.append("关键字段均已有场景覆盖；仍需按导出前置条件核对字段规格与期望错误码。")
    return {
        "can_export": counts["uncovered_critical"] == 0,
        "uncovered_critical": counts["uncovered_critical"],
        "uncovered_other": counts["uncovered_other"],
        "actions": actions,
        "limits": LIMITS,
        "summary": (
            f"还有 {counts['uncovered_critical']} 个关键字段、{counts['uncovered_other']} 个普通字段未覆盖；"
            "不能直接认为样本包覆盖完整。"
            if counts["uncovered_critical"] or counts["uncovered_other"]
            else "字段均已有场景覆盖；可进入导出前置条件复核。"
        ),
        "note": "能否导出由领域规则按关键字段覆盖情况计算；模型只解释和起草建议。",
    }


def execute_tool(name: str, args: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    if name not in ALLOWED_TOOLS:
        raise ReviewError(f"未登记的工具：{name}")
    if not isinstance(args, dict):
        raise ReviewError("工具参数必须是对象")
    if name != "field_context" and args:
        raise ReviewError(f"{name} 不接受参数")
    if name == "schema_context":
        return _tool_schema_context(context)
    if name == "pending_gaps":
        return _tool_pending_gaps(context)
    if name == "field_context":
        return _tool_field_context(context, args)
    if name == "coverage_basis":
        return _tool_coverage_basis(context)
    raise ReviewError(f"未登记的工具：{name}")


def _resolve_source(
    context: dict[str, Any],
    history: list[dict[str, Any]],
    source: str,
) -> tuple[str, str] | None:
    source = source.strip()
    if source == "summary":
        return "模板摘要", context["schema"]["name"]
    if source.startswith("metric:"):
        label = source.split(":", 1)[1]
        metric = next((item for item in context["metrics"] if item["label"] == label), None)
        if metric is None:
            return None
        return f"指标 · {label}", metric["value"]
    if source.startswith("field:"):
        rest = source.split(":", 1)[1]
        if "." not in rest:
            return None
        field_name, field = rest.split(".", 1)
        item = next((row for row in context["fields"] if row["name"] == field_name), None)
        if item is None or field not in item:
            return None
        return f"字段 {item['name']} · {field}", str(item[field])
    if source.startswith("tool:"):
        try:
            step_no = int(source.split(":", 1)[1])
        except ValueError:
            return None
        step = next((item for item in history if int(item.get("step", 0)) == step_no), None)
        if step is None or step.get("error"):
            return None
        return f"工具 {step['tool']} 第 {step_no} 步", str(step.get("summary") or "")[:200]
    return None


def _normalize_citations(
    context: dict[str, Any],
    history: list[dict[str, Any]],
    raw: list[Citation],
) -> tuple[list[dict[str, str]], list[str]]:
    citations: list[dict[str, str]] = []
    dropped: list[str] = []
    seen: set[str] = set()
    for citation in raw:
        source = citation.source.strip()
        if not source or source in seen:
            continue
        resolved = _resolve_source(context, history, source)
        if resolved is None:
            dropped.append(source)
            continue
        label, value = resolved
        citations.append({"source": source, "label": label, "value": value})
        seen.add(source)
    return citations, dropped


SEVERITY_RANK = {"none": 0, "low": 1, "medium": 2, "high": 3}


def _floor_severity(counts: dict[str, Any]) -> str:
    if counts["uncovered_critical"]:
        return "high"
    if counts["uncovered_other"]:
        return "medium"
    return "none"


def _parse_judgment(
    payload: dict[str, Any],
    context: dict[str, Any],
    history: list[dict[str, Any]],
) -> dict[str, Any]:
    try:
        judgment = Judgment.model_validate(payload)
    except ValidationError as exc:
        raise ReviewError(f"模型判断字段不符合约定：{exc.errors()[0].get('msg', '校验失败')}") from None
    citations, dropped = _normalize_citations(context, history, judgment.citations)
    counts = context["counts"]
    floor = _floor_severity(counts)
    severity: str = judgment.severity
    if counts["uncovered_critical"] or counts["uncovered_other"]:
        if SEVERITY_RANK[severity] < SEVERITY_RANK[floor]:
            severity = floor
    uncertainties = [str(item)[:400] for item in judgment.uncertainties] + [f"来源未定位：{item}" for item in dropped]
    if counts["uncovered_critical"]:
        note = f"本次有 {counts['uncovered_critical']} 个关键字段缺少场景覆盖"
        if not any("关键字段" in item or "覆盖" in item for item in uncertainties):
            uncertainties.append(note)
    if not any("业务数据" in item or "补造" in item for item in uncertainties):
        uncertainties.append(LIMITS)
    return {
        "severity": severity,
        "categories": [str(item)[:60] for item in judgment.categories],
        "rationale": judgment.rationale,
        "citations": citations,
        "uncertainties": uncertainties,
    }


def _parse_explanation(
    payload: dict[str, Any],
    context: dict[str, Any],
    history: list[dict[str, Any]],
) -> dict[str, Any]:
    try:
        explanation = Explanation.model_validate(payload)
    except ValidationError as exc:
        raise ReviewError(f"模型解释字段不符合约定：{exc.errors()[0].get('msg', '校验失败')}") from None
    citations, dropped = _normalize_citations(context, history, explanation.citations)
    counts = context["counts"]
    fact = (
        f"领域层结果：共 {counts['field_count']} 个字段、{counts['scenario_count']} 条场景，"
        f"边界 {counts['boundary']}、故意无效 {counts['invalid']}；"
        f"{counts['uncovered_critical']} 个关键字段、{counts['uncovered_other']} 个普通字段未覆盖。"
    )
    points = [fact] + [str(item)[:500] for item in explanation.points]
    uncertainty = explanation.uncertainty
    if dropped:
        uncertainty = (uncertainty + "；" if uncertainty else "") + f"来源未定位：{', '.join(dropped)}"
    if not uncertainty:
        uncertainty = LIMITS
    return {
        "summary": explanation.summary,
        "points": points,
        "citations": citations,
        "uncertainty": uncertainty,
    }


def _parse_memo(
    payload: dict[str, Any],
    context: dict[str, Any],
    history: list[dict[str, Any]],
) -> dict[str, Any]:
    try:
        memo = Memo.model_validate(payload)
    except ValidationError as exc:
        raise ReviewError(f"模型生成字段不符合约定：{exc.errors()[0].get('msg', '校验失败')}") from None
    citations, dropped = _normalize_citations(context, history, memo.citations)
    body = memo.body.strip()
    if not body:
        raise ReviewError("模型没有生成可保存的样本复核备忘录")
    counts = context["counts"]
    pending_notice = ""
    if counts["uncovered_critical"] or counts["uncovered_other"]:
        pending_notice = (
            f"待核实：{counts['uncovered_critical']} 个关键字段、{counts['uncovered_other']} 个普通字段缺少场景覆盖；"
            "未补齐前不要认为样本包覆盖完整。"
        )
        if pending_notice not in body:
            body = (body[: MAX_TEXT - len(pending_notice) - 2].rstrip() + "\n\n" + pending_notice).strip()
    boundary = f"复核边界：{LIMITS}"
    if boundary not in body:
        body = (body[: MAX_TEXT - len(boundary) - 2].rstrip() + "\n\n" + boundary).strip()
    return {
        "title": memo.title,
        "body": body,
        "citations": citations,
        "dropped_sources": dropped,
        "pending_notice": pending_notice,
        "saved_at": "",
        "edited_at": "",
    }


def run_review(
    schema: dict[str, Any], client: ModelClient, model_label: str = "", tool_executor: Callable[..., Any] | None = None
) -> dict[str, Any]:
    tool_call = tool_executor or execute_tool

    context = build_context(schema)
    first = tool_call("schema_context", {}, context)
    history: list[dict[str, Any]] = [
        {
            "step": 1,
            "tool": "schema_context",
            "args": {},
            "summary": first["quick_summary"],
            "result": first,
        }
    ]
    stop_reason = "step_limit"
    for step_no in range(2, MAX_STEPS + 1):
        try:
            raw = client.plan_trace(context, history)
            decision = PlanDecision.model_validate(raw)
        except ModelError:
            raise
        except ValidationError:
            stop_reason = "invalid_action"
            break
        if decision.action == "finish":
            stop_reason = "finished"
            history.append(
                {
                    "step": step_no,
                    "tool": "finish",
                    "args": {},
                    "summary": decision.reason or "模型判断资料已足够，结束规划",
                    "result": {},
                }
            )
            break
        key = (decision.action, json.dumps(decision.args, ensure_ascii=False, sort_keys=True))
        if any(
            item["tool"] == decision.action
            and json.dumps(item.get("args", {}), ensure_ascii=False, sort_keys=True) == key[1]
            for item in history
        ):
            stop_reason = "duplicate_action"
            history.append(
                {
                    "step": step_no,
                    "tool": decision.action,
                    "args": decision.args,
                    "error": "重复调用同一工具和参数，已停止",
                    "summary": "重复动作，已停止",
                }
            )
            break
        try:
            tool_result = tool_call(decision.action, decision.args, context)
        except ReviewError as exc:
            stop_reason = "tool_error"
            history.append(
                {
                    "step": step_no,
                    "tool": decision.action,
                    "args": decision.args,
                    "error": str(exc),
                    "summary": f"工具失败：{exc}",
                }
            )
            continue
        history.append(
            {
                "step": step_no,
                "tool": decision.action,
                "args": decision.args,
                "summary": str(tool_result.get("summary") or "工具返回结果"),
                "result": tool_result,
            }
        )
        stop_reason = "max_steps"
    if stop_reason == "step_limit":
        stop_reason = "max_steps"

    judgment = _parse_judgment(client.judge_trace(context, history), context, history)
    explanation = _parse_explanation(client.explain_trace(context, history, judgment), context, history)
    memo = _parse_memo(client.generate_memo(context, history, judgment, explanation), context, history)
    severity_label = {
        "none": "无风险",
        "low": "低风险",
        "medium": "中风险",
        "high": "高风险",
    }.get(judgment["severity"], judgment["severity"])
    counts = context["counts"]
    return {
        "mode": "fixture-review",
        "source_schema_id": context["schema"]["id"],
        "schema": context["schema"],
        "title": f"样本规格复核 · {context['schema']['name']}",
        "status": "draft",
        "revision": 1,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "model_label": model_label,
        "sent_scope": {
            "fields": "模板名称/版本/修订号、字段类型/可空/唯一/上下限/枚举、边界场景、覆盖统计和工具返回",
            "excluded": "模型 Key、设置、原始表单和未录入的业务数据",
        },
        "judgment": judgment,
        "explanation": explanation,
        "memo": memo,
        "tool_trace": history,
        "stop_reason": stop_reason,
        "severity_label": severity_label,
        "counts": counts,
        "summary": f"{severity_label} · {judgment['rationale'][:80]}",
    }


def review_markdown(review: dict[str, Any]) -> str:
    result = review.get("result") or {}
    memo = result.get("memo") or {}
    judgment = result.get("judgment") or {}
    explanation = result.get("explanation") or {}
    lines = [
        f"# {memo.get('title', '样本复核备忘录')}",
        "",
        f"- 模板：{result.get('source_schema_id', '')}",
        f"- 判断：{result.get('severity_label', '')}",
        "",
        "## 判断",
        "",
        str(judgment.get("rationale", "")),
        "",
    ]
    for item in judgment.get("uncertainties", []):
        lines.append(f"- 待核实：{item}")
    lines += ["", "### 判断引用", ""]
    for item in judgment.get("citations", []):
        lines.append(f"- `{item['source']}` · {item['label']}：{item['value']}")
    lines += ["", "## 解释", "", str(explanation.get("summary", "")), ""]
    for item in explanation.get("points", []):
        lines.append(f"- {item}")
    if explanation.get("uncertainty"):
        lines += ["", f"待核实：{explanation['uncertainty']}"]
    lines += ["", "## 工具轨迹", "", "| 步 | 工具 | 返回摘要 | 错误 |", "| --- | --- | --- | --- |"]
    for step in result.get("tool_trace", []):
        lines.append(
            f"| {step.get('step', '')} | `{step.get('tool', '')}` | "
            f"{str(step.get('summary', '')).replace('|', '/')} | {str(step.get('error', '') or '').replace('|', '/')} |"
        )
    lines += ["", "## 样本复核备忘录", "", str(memo.get("body", "")), ""]
    if memo.get("edited_at"):
        lines.append(f"最后编辑：{memo['edited_at']}")
    return "\n".join(lines).rstrip() + "\n"


__all__ = [
    "ALLOWED_TOOLS",
    "Citation",
    "Explanation",
    "Judgment",
    "Memo",
    "PlanDecision",
    "ReviewError",
    "build_context",
    "execute_tool",
    "review_markdown",
    "run_review",
]
