"""复核任务：检查点重放、取消、幂等、并发与预算。"""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor

from test_ai_review import FakeReviewModel, _schema

from fixture_forge.app import ai_review as review_mod
from fixture_forge.app import review_task
from fixture_forge.ports.model_client import ModelError

CONFIG = {"base_url": "https://api.example.com/v1", "model": "fake-model", "api_key": "sk-test"}


class FlakyModel(FakeReviewModel):
    def __init__(self, fail_times: int = 1) -> None:
        super().__init__()
        self.fail_times = fail_times
        self.plan_calls = 0

    def plan_trace(self, context, history):
        self.plan_calls += 1
        if self.plan_calls <= self.fail_times:
            raise ModelError("timeout", "模型请求超时")
        return super().plan_trace(context, history)


class CountingModel(FakeReviewModel):
    def __init__(self) -> None:
        super().__init__()
        self.calls = 0

    def plan_trace(self, context, history):
        self.calls += 1
        return super().plan_trace(context, history)

    def judge_trace(self, context, history):
        self.calls += 1
        return super().judge_trace(context, history)

    def explain_trace(self, context, history, judgment):
        self.calls += 1
        return super().explain_trace(context, history, judgment)

    def generate_memo(self, context, history, judgment, explanation):
        self.calls += 1
        return super().generate_memo(context, history, judgment, explanation)


def _drive(state: dict, schema: dict, client) -> dict:
    state = review_task.drive(state, schema, client, CONFIG,
                              lambda st, expected: review_task.save_task(st, expected))
    expected = int(state["version"])
    state["version"] = expected + 1
    review_task.save_task(state, expected)
    return state


def _task(key: str) -> dict:
    schema = _schema()
    state = review_task.new_task(schema, CONFIG, key, str(schema["revision"]))
    created, _ = review_task.create_task(state)
    return created


def test_failure_resumes_without_replaying_finished_tool(monkeypatch):
    schema = _schema()
    executed: list[str] = []
    real = review_mod.execute_tool

    def spy(name, args, context):
        executed.append(name)
        return real(name, args, context)

    monkeypatch.setattr(review_mod, "execute_tool", spy)
    model = FlakyModel(fail_times=1)
    state = _task("resume-key")
    state = _drive(state, schema, model)
    assert state["status"] == "paused"
    assert executed == ["schema_context"]

    state["status"] = "running"
    state["last_error"] = ""
    state = _drive(state, schema, model)
    assert state["status"] == "done"
    assert executed == ["schema_context"]
    assert model.plan_calls == 2


def test_cancel_stops_before_next_call():
    schema = _schema()
    state = _task("cancel-key")
    state = _drive(state, schema, FlakyModel(fail_times=1))
    cancelled = review_task.cancel_task(state, int(state["version"]))
    model = CountingModel()
    after = _drive(cancelled, schema, model)
    assert after["status"] == "cancelled"
    assert model.calls == 0


def test_idempotency_key_reuses_task():
    first = _task("same-key")
    schema = _schema()
    again, is_new = review_task.create_task(
        review_task.new_task(schema, CONFIG, "same-key", str(schema["revision"]))
    )
    assert is_new is False
    assert again["task_id"] == first["task_id"]


def test_concurrent_checkpoint_single_writer():
    schema = _schema()
    state = _task("concurrent-key")
    state = review_task.drive(state, schema, FlakyModel(fail_times=1), CONFIG,
                              lambda st, expected: review_task.save_task(st, expected))
    expected = int(state["version"])

    def write(mark: str):
        copy = json.loads(json.dumps(state))
        copy["last_error"] = mark
        copy["version"] = expected + 1
        try:
            review_task.save_task(copy, expected)
            return "ok"
        except review_task.TaskConflict:
            return "conflict"

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(write, ["a", "b"])) == ["conflict", "ok"]


def test_budget_stops_before_model_call():
    schema = _schema()
    state = _task("budget-key")
    state["model_calls"] = review_task.MAX_MODEL_CALLS
    model = CountingModel()
    state = _drive(state, schema, model)
    assert state["status"] == "paused"
    assert model.calls == 0
