"""AI 样本规格复核：上下文隔离、风险下限、工具轨迹与 Web 存取/冲突/导出。"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient

from fixture_forge.adapters.db import ReviewConflict, store, workspace
from fixture_forge.app import ai_review
from fixture_forge.iface import web
from fixture_forge.iface.config import PRODUCT
from fixture_forge.iface.settings_store import SettingsStore


def _fp() -> str:
    from fixture_forge.iface import web
    return web.review_task.config_fingerprint(web.settings_store.ai_config() or {})


class FakeReviewModel:
    def __init__(self, severity: str = "low", drop_source: str = "field:ghost.label") -> None:
        self.severity = severity
        self.drop_source = drop_source

    def plan_trace(self, context, history):
        return {"action": "finish", "args": {}, "reason": "摘要已足够"}

    def judge_trace(self, context, history):
        return {
            "severity": self.severity,
            "categories": ["覆盖缺口"],
            "rationale": "关键字段缺少场景覆盖。",
            "citations": [
                {"source": "summary", "label": "模板", "value": context["schema"]["name"]},
                {"source": "metric:字段总数", "label": "字段总数", "value": str(context["counts"]["field_count"])},
                {"source": self.drop_source, "label": "定位不到", "value": "不应保留"},
            ],
            "uncertainties": ["字段场景是否齐全需人工核对"],
        }

    def explain_trace(self, context, history, judgment):
        return {
            "summary": "当前模板字段与场景覆盖情况如下。",
            "points": ["领域层统计已在首条给出。"],
            "citations": [{"source": "tool:1", "label": "工具 1", "value": "上下文摘要"}],
            "uncertainty": "",
        }

    def generate_memo(self, context, history, judgment, explanation):
        return {
            "title": "样本复核备忘录",
            "body": "导出前先补齐关键字段的边界或无效场景。",
            "citations": [{"source": "summary", "label": "模板", "value": context["schema"]["name"]}],
        }

    def test_connection(self) -> None:
        return None


def _schema() -> dict:
    return {
        "id": "SCH-TEST",
        "name": "订单验收样本",
        "description": "用于复核的合成模板",
        "version": "0.1.5",
        "revision": 1,
        "fields": [
            {
                "name": "order_id",
                "type": "int",
                "nullable": False,
                "unique": True,
                "min": 1,
                "max": None,
                "enum": [],
                "label": "订单号",
            },
            {
                "name": "customer",
                "type": "text",
                "nullable": True,
                "unique": False,
                "min": None,
                "max": None,
                "enum": [],
                "label": "客户",
            },
        ],
        "scenarios": [
            {"field": "customer", "kind": "nullable_empty", "label": "可空留空", "expected_code": ""},
        ],
    }


def test_build_context_separates_public_fields_and_counts():
    context = ai_review.build_context(_schema())
    assert context["counts"]["field_count"] == 2
    assert context["counts"]["scenario_count"] == 1
    assert context["counts"]["uncovered_critical"] == 1
    assert context["counts"]["uncovered_other"] == 0
    assert context["limits"]
    assert "api_key" not in str(context).lower()


def test_run_review_floor_severity_and_drops_unresolved_citation():
    schema = _schema()
    result = ai_review.run_review(schema, FakeReviewModel(severity="low"), "fake-model")
    # 关键字段未覆盖，领域下限至少 high，模型给 low 被抬升。
    assert result["judgment"]["severity"] == "high"
    assert result["severity_label"] == "高风险"
    sources = [c["source"] for c in result["judgment"]["citations"]]
    assert "field:ghost.label" not in sources
    assert any("来源未定位" in item for item in result["judgment"]["uncertainties"])
    assert result["tool_trace"][0]["tool"] == "schema_context"
    assert result["counts"]["uncovered_critical"] == 1


def test_web_review_save_conflict_recovery_and_md(tmp_path, monkeypatch):
    store = SettingsStore(tmp_path / "settings.json")
    store.save_ai("https://example.com/v1", "fake-model", "sk-test-1234")
    monkeypatch.setattr(web, "settings_store", store)
    monkeypatch.setattr(web, "build_model_client", lambda config: FakeReviewModel())
    client = TestClient(web.app)

    created = client.post("/app/run", data=PRODUCT["sample"], follow_redirects=False)
    assert created.status_code == 303
    schema_id = workspace.list_schemas(1)[0]["id"]

    consent = client.get(f"/app/schemas/{schema_id}/ai-review")
    assert consent.status_code == 200
    assert "复核前确认" in consent.text

    started = client.post(
        f"/app/schemas/{schema_id}/ai-review",
        data={"confirm": "yes", "config_fingerprint": _fp()},
        follow_redirects=False,
    )
    assert started.status_code == 303
    review_id = started.headers["location"].rsplit("/", 1)[-1]

    page = client.get(f"/app/reviews/{review_id}")
    assert page.status_code == 200
    assert "判断" in page.text
    assert "工具轨迹" in page.text

    saved = client.post(
        f"/app/reviews/{review_id}/memo",
        data={"memo_body": "人工复核：先补齐关键字段场景。", "revision": "1"},
    )
    assert saved.status_code == 200
    assert "备忘录已保存" in saved.text

    conflict = client.post(
        f"/app/reviews/{review_id}/memo",
        data={"memo_body": "旧页面这次编辑不能丢。", "revision": "1"},
    )
    assert conflict.status_code == 409
    assert "旧页面这次编辑不能丢" in conflict.text
    assert "当前内容为准" in conflict.text

    recovered = client.post(
        f"/app/reviews/{review_id}/memo",
        data={"memo_body": "旧页面这次编辑不能丢。", "revision": "2"},
    )
    assert recovered.status_code == 200
    assert "旧页面这次编辑不能丢" in recovered.text

    md = client.get(f"/app/reviews/{review_id}.md")
    assert md.status_code == 200
    assert "旧页面这次编辑不能丢" in md.text


class ObservationModel(FakeReviewModel):
    """同一个决策器，只根据上一步 observation 决定下一步。"""

    def plan_trace(self, context, history):
        result = history[-1].get("result") or {}
        counts = result.get("counts") or {}
        if int(counts.get("uncovered_critical", 0)) > 0:
            return {"action": "pending_gaps", "args": {}, "reason": "先看缺口明细"}
        return {"action": "finish", "args": {}, "reason": "覆盖已足够"}


def test_same_planner_changes_action_when_observation_changes():
    covered = _schema()
    covered["scenarios"].append(
        {"field": "order_id", "kind": "boundary_min", "label": "最小值边界", "expected_code": ""}
    )
    gap_result = ai_review.run_review(_schema(), ObservationModel(), "fake-model")
    covered_result = ai_review.run_review(covered, ObservationModel(), "fake-model")

    gap_tools = [step["tool"] for step in gap_result["tool_trace"]]
    covered_tools = [step["tool"] for step in covered_result["tool_trace"]]
    assert gap_tools[:2] == ["schema_context", "pending_gaps"]
    assert covered_tools[:2] == ["schema_context", "finish"]
    assert gap_tools != covered_tools


class FeedbackModel(FakeReviewModel):
    """同一份模板里按首步工具计数和后续工具错误改选动作。"""

    def plan_trace(self, context, history):
        last = history[-1]
        if last["tool"] == "schema_context":
            counts = last.get("result", {}).get("counts") or {}
            if int(counts.get("uncovered_critical", 0)) > 0:
                return {"action": "pending_gaps", "args": {}, "reason": "读到关键缺口，读明细"}
            return {"action": "finish", "args": {}, "reason": "工具返回无关键缺口，结束"}
        if last["tool"] == "pending_gaps":
            if last.get("error"):
                return {"action": "coverage_basis", "args": {}, "reason": "缺口明细读取失败，改看覆盖依据"}
            return {"action": "coverage_basis", "args": {}, "reason": "按缺口明细核对导出依据"}
        return {"action": "finish", "args": {}, "reason": "资料足够"}


def test_same_planner_branches_on_controlled_tool_result(monkeypatch):
    schema = _schema()
    real = ai_review.execute_tool
    mode = {"value": "dirty"}

    def controlled(name, args, context):
        if name == "schema_context":
            result = real(name, args, context)
            if mode["value"] == "clean":
                result["counts"] = {**result["counts"], "uncovered_critical": 0}
            return result
        if name == "pending_gaps":
            if mode["value"] == "error":
                raise ai_review.ReviewError("缺口明细暂时不可读")
            if mode["value"] == "clean":
                return {"gaps": [], "count": 0, "summary": "所有字段都已有场景覆盖。"}
        return real(name, args, context)

    monkeypatch.setattr(ai_review, "execute_tool", controlled)
    model = FeedbackModel()

    dirty = ai_review.run_review(schema, model, "fake-model")
    assert dirty["tool_trace"][0]["result"]["counts"]["uncovered_critical"] > 0
    assert dirty["tool_trace"][1]["tool"] == "pending_gaps"
    assert dirty["tool_trace"][2]["tool"] == "coverage_basis"

    mode["value"] = "clean"
    clean = ai_review.run_review(schema, model, "fake-model")
    assert clean["tool_trace"][0]["result"]["counts"]["uncovered_critical"] == 0
    assert clean["tool_trace"][1]["tool"] == "finish"

    mode["value"] = "error"
    failed = ai_review.run_review(schema, model, "fake-model")
    assert failed["tool_trace"][1]["tool"] == "pending_gaps"
    assert "不可读" in failed["tool_trace"][1]["error"]
    assert failed["tool_trace"][2]["tool"] == "coverage_basis"

def test_concurrent_memo_save_same_revision_only_one_wins():
    review_id = store.save_review({"source_schema_id": "s", "memo": {"title": "t", "body": "b"}})

    def save(body: str) -> str:
        try:
            store.update_review(review_id, 1, body, "2026-12-03T00:00:00+00:00")
            return "ok"
        except ReviewConflict:
            return "conflict"

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(save, ["first", "second"]))
    assert sorted(results) == ["conflict", "ok"]
    latest = store.get_review(review_id)
    assert latest is not None
    assert latest["revision"] == 2
    assert latest["result"]["memo"]["body"] in ("first", "second")
