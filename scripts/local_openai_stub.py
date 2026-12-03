"""Local OpenAI-compatible test double for Fixture Forge v0.1.5 evidence only.

It is NOT a language model. It exercises the real HTTP adapter, tool planning,
judgment, explanation, memo save and revision-conflict paths without a key.
"""

from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def _review_response(system: str, payload: dict) -> dict | None:
    if "Fixture Forge 复核规划" in system:
        history = payload.get("history") or []
        context = payload.get("context") or {}
        gaps = context.get("uncovered_critical") or context.get("uncovered_other") or []
        tools = [step.get("tool") for step in history]
        if "pending_gaps" not in tools and gaps:
            action = "pending_gaps"
            args: dict[str, object] = {}
        elif "field_context" not in tools and gaps:
            action = "field_context"
            args = {"field_name": gaps[0]["name"]}
        elif "coverage_basis" not in tools:
            action = "coverage_basis"
            args = {}
        else:
            action = "finish"
            args = {}
        return {"action": action, "args": args, "reason": "根据上一步真实返回继续"}

    if "Fixture Forge 复核判断" in system:
        context = payload.get("context") or {}
        counts = context.get("counts") or {}
        if counts.get("uncovered_critical"):
            severity = "high"
        elif counts.get("uncovered_other"):
            severity = "medium"
        else:
            severity = "none"
        return {
            "severity": severity,
            "categories": ["覆盖缺口"],
            "rationale": (
                f"字段 {counts.get('field_count', 0)} 个、场景 {counts.get('scenario_count', 0)} 条，"
                f"未覆盖关键字段 {counts.get('uncovered_critical', 0)}、普通字段 {counts.get('uncovered_other', 0)}。"
                + (
                    "关键字段缺少场景覆盖，补齐边界或无效场景前不要认为样本包覆盖完整。"
                    if counts.get("uncovered_critical") or counts.get("uncovered_other")
                    else "字段均已有场景覆盖，可进入导出前置条件复核。"
                )
            ),
            "citations": [
                {"source": "summary", "label": "模板摘要", "value": context.get("schema", {}).get("name", "")},
                {"source": "metric:未覆盖关键字段", "label": "未覆盖关键字段", "value": str(counts.get("uncovered_critical", 0))},
                {"source": "tool:2", "label": "缺口清单工具"},
            ],
            "uncertainties": ["真实业务数据真伪不在本次复核范围内"],
        }

    if "Fixture Forge 复核解释" in system:
        context = payload.get("context") or {}
        counts = context.get("counts") or {}
        return {
            "summary": "字段与场景覆盖由领域层按字段类型、可空/唯一/上下限/枚举和场景关联计算；缺口先补齐再导出样本包。",
            "points": [
                f"字段 {counts.get('field_count', 0)} 个，场景 {counts.get('scenario_count', 0)} 条，"
                f"边界 {counts.get('boundary', 0)}、故意无效 {counts.get('invalid', 0)}。",
                "导出前先为未覆盖的关键字段补充边界或无效场景；普通字段按测试目标决定是否补充。",
            ],
            "citations": [{"source": "summary", "label": "模板摘要", "value": context.get("schema", {}).get("name", "")}],
            "uncertainty": "",
        }

    if "Fixture Forge 复核备忘录生成" in system:
        context = payload.get("context") or {}
        counts = context.get("counts") or {}
        return {
            "title": "样本复核备忘录（草稿）",
            "body": (
                f"一、当前模板状态：{context.get('schema', {}).get('name', '')}（rev {context.get('schema', {}).get('revision', '')}），"
                f"字段 {counts.get('field_count', 0)} 个、场景 {counts.get('scenario_count', 0)} 条。\n"
                "二、导出前必须先处理：未覆盖的关键字段补充边界或无效场景；普通字段按测试目标补充可空或长文本场景。\n"
                "三、交接给下一班：导出前逐条核对字段规格、期望错误码和场景覆盖情况。\n"
                "四、边界：只核对本次公开业务字段，不包含真实业务数据真伪核验。"
            ),
            "citations": [{"source": "metric:未覆盖关键字段", "label": "未覆盖关键字段"}],
        }
    return None


class Handler(BaseHTTPRequestHandler):
    server_version = "FixtureForgeLocalStub/0.0"
    log_path: Path | None = None

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw.decode("utf-8"))
            messages = payload.get("messages") or []
            system = next((m.get("content", "") for m in messages if m.get("role") == "system"), "")
            user = next((m.get("content", "") for m in reversed(messages) if m.get("role") == "user"), "")
        except (json.JSONDecodeError, AttributeError):
            self.send_error(400, "bad json")
            return
        if "只回复 ok" in user:
            content = "ok"
        else:
            try:
                review = _review_response(system, json.loads(user))
            except (json.JSONDecodeError, AttributeError):
                review = None
            content = json.dumps(
                review if review is not None else {"fields": {}, "missing": [], "notes": []},
                ensure_ascii=False,
            )
        body = json.dumps({"choices": [{"message": {"content": content}}]}, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        if self.log_path:
            with self.log_path.open("a", encoding="utf-8") as out:
                out.write(json.dumps({"user": user, "returned": json.loads(content)}, ensure_ascii=False) + "\n")

    def log_message(self, format: str, *args: object) -> None:
        return


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8799)
    parser.add_argument("--log", default="")
    args = parser.parse_args()
    Handler.log_path = Path(args.log) if args.log else None
    if Handler.log_path:
        Handler.log_path.parent.mkdir(parents=True, exist_ok=True)
        Handler.log_path.write_text("", encoding="utf-8")
    ThreadingHTTPServer(("127.0.0.1", args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
