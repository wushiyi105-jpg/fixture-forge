"""FastAPI + Jinja 工作台装配。"""
from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from fixture_forge.adapters.db import ReviewConflict, init_db, store, workspace
from fixture_forge.adapters.model_api import OpenAICompatibleClient
from fixture_forge.app import review_task
from fixture_forge.app.ai_review import review_markdown
from fixture_forge.app.assistant import generate_draft
from fixture_forge.app.bootstrap import ensure_seed
from fixture_forge.app.service import FORM_KEYS, decode_export, execute, form_values
from fixture_forge.app.workspace import save_run
from fixture_forge.domain.errors import DomainError, NotFound, StaleRevision
from fixture_forge.domain.schema import (
    KIND_LABELS,
    TYPE_LABELS,
    FieldSpec,
    Scenario,
    parse_scenarios,
    parse_schema_text,
)
from fixture_forge.iface.config import PRODUCT
from fixture_forge.iface.settings_store import SettingsError, SettingsStore
from fixture_forge.ports.model_client import ModelClient, ModelError

ROOT = Path(__file__).resolve().parents[2]
SETTINGS_PATH = Path(os.getenv("FIXTURE_FORGE_SETTINGS", str(ROOT / "data" / "settings.json")))
SLUG = PRODUCT.get("slug") or "fixture-forge"
settings_store = SettingsStore(SETTINGS_PATH)
TEMPLATES = Jinja2Templates(directory=str(ROOT / "templates"))
TEMPLATES.env.globals["config_fingerprint"] = (
    lambda: review_task.config_fingerprint(settings_store.ai_config() or {})
)
TEMPLATES.env.globals["current_destination"] = lambda: review_task.destination_label(settings_store.ai_config() or {})
TEMPLATES.env.globals["current_model"] = lambda: (settings_store.ai_config() or {}).get("model", "")
TEMPLATES.env.globals.update(
    p=PRODUCT,
    kind_labels=KIND_LABELS,
    type_labels=TYPE_LABELS,
    case_labels={"normal": "正常", "boundary": "边界", "invalid": "故意无效"},
    form_keys=FORM_KEYS,
)

app = FastAPI(title=PRODUCT["name"])
app.mount("/static", StaticFiles(directory=str(ROOT / "static")), name="static")
init_db()
ensure_seed(workspace)


@app.exception_handler(NotFound)
async def not_found_handler(request: Request, exc: NotFound):
    return TEMPLATES.TemplateResponse(request, "not_found.html", {"title": "没有找到"}, status_code=404)


def load_settings() -> dict[str, Any]:
    return settings_store.read()


def save_settings(display_name: str, unit: str) -> None:
    settings_store.save_profile(display_name, unit)


def build_model_client(config: dict[str, str]) -> ModelClient:
    return OpenAICompatibleClient(
        config["base_url"],
        config["model"],
        config["api_key"],
        ROOT / "prompts" / f"{SLUG}_extract.md",
    )


def _save_draft(text: str) -> dict[str, Any]:
    config = settings_store.ai_config()
    if config is None:
        raise SettingsError("尚未保存完整的 Base URL、模型名和 Key")
    draft = generate_draft(text, build_model_client(config), PRODUCT["fields"], config["model"])
    draft_id = uuid4().hex[:12]
    store.save("assistant-draft", "draft", draft["fields"], draft, draft_id)
    draft["draft_id"] = draft_id
    return draft


def _form_values(form: Any) -> dict[str, str]:
    return {key: str(form.get(key, "") or "") for key in FORM_KEYS}


def _specs(schema_text: str) -> tuple[list[FieldSpec], str]:
    try:
        return parse_schema_text(schema_text), ""
    except DomainError as exc:
        return [], str(exc)


def _scenarios(scenario_text: str, specs: list[FieldSpec]) -> tuple[list[Scenario], str]:
    try:
        return parse_scenarios(scenario_text, specs), ""
    except DomainError as exc:
        return [], str(exc)


def _current_schema(request: Request) -> dict[str, Any] | None:
    schema_id = request.query_params.get("schema", "").strip()
    if schema_id:
        item = workspace.get_schema(schema_id)
        if item is None:
            raise NotFound("模板不存在")
        return item
    if request.query_params.get("new") == "1":
        return None
    latest = workspace.latest_schema_id()
    return workspace.get_schema(latest) if latest else None


def _render_index(
    request: Request,
    *,
    values: dict[str, str] | None = None,
    schema: dict[str, Any] | None = None,
    error: str = "",
    preview: dict[str, Any] | None = None,
    status_code: int = 200,
):
    if schema is None and values is None:
        schema = _current_schema(request)
    latest_run = None
    if schema:
        runs = workspace.list_runs(1, schema["id"])
        latest_run = runs[0] if runs else None
    values = values or form_values(schema, latest_run)
    if not values.get("schema_text"):
        values = {**PRODUCT["sample"], **values}
    specs, parse_error = _specs(values.get("schema_text", ""))
    scenario_list, scenario_error = _scenarios(values.get("scenario_text", ""), specs)
    draft = None
    draft_id = request.query_params.get("draft", "")
    if draft_id:
        rec = store.get(draft_id)
        if rec and rec["kind"] == "assistant-draft":
            draft = rec
            values = {**values, **{key: str(rec["fields"].get(key, "")) for key in FORM_KEYS if rec["fields"].get(key)}}
    context = {
        "schema": schema,
        "values": values,
        "fields": specs,
        "fields_json": [f.model_dump(mode="json") for f in specs],
        "scenarios": scenario_list,
        "parse_error": parse_error,
        "scenario_error": scenario_error,
        "error": error,
        "preview": preview,
        "draft": draft,
        "runs": workspace.list_runs(8),
        "schemas": workspace.list_schemas(8),
        "latest_run": latest_run,
        "is_new": schema is None and request.query_params.get("new") == "1",
        "title": "工作台",
    }
    return TEMPLATES.TemplateResponse(request, "index.html", context, status_code=status_code)


@app.get("/", response_class=HTMLResponse)
def landing(request: Request):
    sample = execute(PRODUCT["sample"])["result"]
    return TEMPLATES.TemplateResponse(
        request,
        "landing.html",
        {
            "sample": sample,
            "schemas": workspace.list_schemas(3),
            "runs": workspace.list_runs(3),
            "title": "固定种子，交付可复核的失败样本",
        },
    )


@app.get("/app", response_class=HTMLResponse)
def workbench(request: Request):
    return _render_index(request)


@app.post("/app/preview", response_class=HTMLResponse)
async def preview(request: Request):
    form = await request.form()
    values = _form_values(form)
    try:
        data = execute(values)
    except DomainError as exc:
        return _render_index(request, values=values, error=str(exc), status_code=400)
    return _render_index(request, values=values, preview=data["result"])


@app.post("/app/run")
async def run_product(request: Request):
    form = await request.form()
    values = _form_values(form)
    schema_id = str(form.get("schema_id", "") or "").strip()
    revision_raw = str(form.get("base_revision", "") or "").strip()
    base_revision = int(revision_raw) if revision_raw.isdigit() else None
    try:
        data = save_run(workspace, values, schema_id=schema_id or None, base_revision=base_revision)
    except StaleRevision as exc:
        current = workspace.get_schema(schema_id)
        return TEMPLATES.TemplateResponse(
            request,
            "stale.html",
            {
                "values": values,
                "schema": current,
                "current_revision": exc.current_revision,
                "submitted_revision": exc.submitted_revision,
                "base_revision": base_revision,
                "title": "模板已被更新",
            },
            status_code=409,
        )
    except NotFound:
        return TEMPLATES.TemplateResponse(request, "not_found.html", {"title": "模板不存在"}, status_code=404)
    except DomainError as exc:
        schema = workspace.get_schema(schema_id) if schema_id else None
        return _render_index(request, values=values, schema=schema, error=str(exc), status_code=400)
    return RedirectResponse(f"/app/runs/{data['run']['id']}", status_code=303)


@app.get("/app/schemas", response_class=HTMLResponse)
def schemas_page(request: Request):
    return TEMPLATES.TemplateResponse(
        request,
        "schemas.html",
        {"schemas": workspace.list_schemas(100), "title": "模板库"},
    )


@app.get("/app/templates")
def templates_page():
    return RedirectResponse("/app/schemas", status_code=307)


@app.get("/app/runs", response_class=HTMLResponse)
def runs_page(request: Request):
    return TEMPLATES.TemplateResponse(
        request,
        "runs.html",
        {"runs": workspace.list_runs(100), "title": "运行历史"},
    )


def _download(run_id: str, name: str, filename: str | None = None):
    run = workspace.get_run(run_id)
    if run is None:
        return PlainTextResponse("运行不存在", status_code=404)
    try:
        content = decode_export(run, name)
    except DomainError as exc:
        return PlainTextResponse(str(exc), status_code=404)
    media_types = {
        "fixture.csv": "text/csv; charset=utf-8",
        "fixture.json": "application/json; charset=utf-8",
        "expectations.csv": "text/csv; charset=utf-8",
        "manifest.json": "application/json; charset=utf-8",
        "SHA256SUMS.txt": "text/plain; charset=utf-8",
        "fixture-pack.zip": "application/zip",
    }
    headers = {
        "Content-Disposition": f'attachment; filename="{filename or f"{run_id}-{name}"}"',
        "X-Fixture-Pack-SHA256": str(run["result"].get("pack_sha256", "")),
    }
    return Response(content=content, media_type=media_types.get(name, "application/octet-stream"), headers=headers)


# 具体后缀路由必须放在 /app/runs/{run_id} 之前：Starlette 的普通路径参数会匹配点号。
@app.get("/app/runs/{run_id}.csv")
def download_csv(run_id: str):
    return _download(run_id, "fixture.csv", f"{run_id}-fixture.csv")


@app.get("/app/runs/{run_id}.json")
def download_json(run_id: str):
    return _download(run_id, "fixture.json", f"{run_id}-fixture.json")


@app.get("/app/runs/{run_id}/expectations.csv")
def download_expectations(run_id: str):
    return _download(run_id, "expectations.csv", f"{run_id}-expectations.csv")


@app.get("/app/runs/{run_id}/manifest.json")
def download_manifest(run_id: str):
    return _download(run_id, "manifest.json", f"{run_id}-manifest.json")


@app.get("/app/runs/{run_id}/checksums.txt")
def download_checksums(run_id: str):
    return _download(run_id, "SHA256SUMS.txt", f"{run_id}-SHA256SUMS.txt")


@app.get("/app/runs/{run_id}/pack.zip")
def download_pack(run_id: str):
    return _download(run_id, "fixture-pack.zip", f"{run_id}-fixture-pack.zip")


@app.get("/app/runs/{run_id}/fixture.csv")
def download_fixture_alt(run_id: str):
    return download_csv(run_id)


@app.get("/app/runs/{run_id}", response_class=HTMLResponse)
def run_detail(request: Request, run_id: str):
    run = workspace.get_run(run_id)
    if run is None:
        return TEMPLATES.TemplateResponse(request, "not_found.html", {"title": "运行不存在"}, status_code=404)
    schema = workspace.get_schema(run["schema_id"])
    return TEMPLATES.TemplateResponse(
        request,
        "run_detail.html",
        {"run": run, "schema": schema, "result": run["result"], "title": "运行详情"},
    )


@app.get("/app/records")
def old_records():
    return RedirectResponse("/app/runs", status_code=307)


@app.get("/app/records/{record_id}.csv")
def old_csv(record_id: str):
    return download_csv(record_id)


@app.get("/app/records/{record_id}.json")
def old_json(record_id: str):
    return download_json(record_id)


@app.get("/app/records/{record_id}.md")
def old_markdown(record_id: str):
    run = workspace.get_run(record_id)
    if run is None:
        return PlainTextResponse("运行不存在", status_code=404)
    text = _markdown(run["result"])
    return PlainTextResponse(
        text,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{record_id}.md"'},
    )


@app.get("/app/records/{record_id}")
def old_record(record_id: str):
    return RedirectResponse(f"/app/runs/{record_id}", status_code=307)


def _markdown(result: dict[str, Any]) -> str:
    lines = [f"# {result.get('title', '样本包')}", "", result.get("summary", ""), ""]
    for metric in result.get("metrics", []):
        lines.append(f"- **{metric['label']}**：{metric['value']}")
    for section in result.get("sections", []):
        lines += ["", f"## {section['heading']}"]
        if section.get("type") == "table":
            lines.append("| " + " | ".join(section["columns"]) + " |")
            lines.append("| " + " | ".join("---" for _ in section["columns"]) + " |")
            for row in section["rows"]:
                lines.append("| " + " | ".join(str(value) for value in row) + " |")
        elif section.get("type") == "list":
            for item in section.get("items", []):
                lines.append(f"- {item}")
        else:
            lines.append(section.get("text", ""))
    return "\n".join(lines) + "\n"


@app.get("/app/assistant")
def assistant_page(request: Request):
    return TEMPLATES.TemplateResponse(
        request,
        "assistant.html",
        {
            "p": PRODUCT,
            "ai": settings_store.ai_view(),
            "text": "",
            "proposal": None,
            "draft_id": "",
            "error": "",
            "title": "AI 助手",
        },
    )


@app.post("/app/assistant")
def assistant_run(request: Request, text: str = Form("")):
    ai = settings_store.ai_view()
    try:
        draft = _save_draft(text)
    except SettingsError as exc:
        return TEMPLATES.TemplateResponse(
            request,
            "assistant.html",
            {"p": PRODUCT, "ai": ai, "text": text, "proposal": None, "draft_id": "", "error": str(exc), "title": "AI 助手"},
        )
    except ModelError as exc:
        return TEMPLATES.TemplateResponse(
            request,
            "assistant.html",
            {"p": PRODUCT, "ai": ai, "text": text, "proposal": None, "draft_id": "", "error": exc.message, "title": "AI 助手"},
        )
    return TEMPLATES.TemplateResponse(
        request,
        "assistant.html",
        {"p": PRODUCT, "ai": ai, "text": text, "proposal": draft, "draft_id": draft["draft_id"], "error": "", "title": "AI 助手"},
    )


@app.get("/app/me", response_class=HTMLResponse)
def me(request: Request):
    return TEMPLATES.TemplateResponse(
        request,
        "me.html",
        {"settings": load_settings(), "runs": workspace.list_runs(5), "title": "个人主页"},
    )


@app.get("/app/settings")
def settings_page(request: Request, saved: int = 0):
    return TEMPLATES.TemplateResponse(
        request,
        "settings.html",
        {
            "p": PRODUCT,
            "settings": load_settings(),
            "ai": settings_store.ai_view(),
            "notice": "设置已保存。" if saved else "",
            "title": "设置",
        },
    )


@app.post("/app/settings")
def save_profile(display_name: str = Form("本机用户"), unit: str = Form("份")):
    save_settings(display_name, unit)
    return RedirectResponse("/app/settings?saved=1", status_code=303)


@app.get("/app/settings/ai")
def ai_settings_page(request: Request, saved: int = 0):
    return TEMPLATES.TemplateResponse(
        request,
        "settings_ai.html",
        {"p": PRODUCT, "ai": settings_store.ai_view(), "error": "", "saved": bool(saved), "title": "模型接入"},
    )


@app.post("/app/settings/ai")
def save_ai(base_url: str = Form(""), model: str = Form(""), api_key: str = Form("")):
    settings_store.save_ai(base_url, model, api_key)
    return RedirectResponse("/app/settings/ai?saved=1", status_code=303)


@app.post("/app/settings/ai/test")
def test_ai(request: Request):
    config = settings_store.ai_config()
    if config is None:
        return TEMPLATES.TemplateResponse(
            request,
            "settings_ai.html",
            {"p": PRODUCT, "ai": settings_store.ai_view(), "error": "先保存 Base URL、模型名和 Key，再测试", "saved": False, "title": "模型接入"},
        )
    try:
        build_model_client(config).test_connection()
    except (ModelError, SettingsError) as exc:
        message = exc.message if isinstance(exc, ModelError) else str(exc)
        settings_store.mark_test(False, message)
        return TEMPLATES.TemplateResponse(
            request,
            "settings_ai.html",
            {"p": PRODUCT, "ai": settings_store.ai_view(), "error": message, "saved": False, "title": "模型接入"},
        )
    settings_store.mark_test(True)
    return RedirectResponse("/app/settings/ai?saved=1", status_code=303)


@app.post("/app/settings/ai/delete-key")
def delete_ai_key():
    settings_store.delete_key()
    return RedirectResponse("/app/settings/ai?saved=1", status_code=303)


def _review_page(
    request: Request,
    *,
    review: dict[str, Any] | None = None,
    schema: dict[str, Any] | None = None,
    ai: dict[str, Any] | None = None,
    error: str = "",
    memo_body: str = "",
    conflict: dict[str, Any] | None = None,
    saved: bool = False,
    status_code: int = 200,
):
    return TEMPLATES.TemplateResponse(
        request,
        "ai_review.html",
        {
            "ai": ai or settings_store.ai_view(),
            "review": review,
            "schema": schema,
            "error": error,
            "memo_body": memo_body,
            "conflict": conflict,
            "saved": saved,
            "destination": review_task.destination_label(settings_store.ai_config() or {}),
        },
        status_code=status_code,
    )


def _schema_token(schema: dict[str, Any]) -> str:
    return str(schema.get("updated_at") or schema.get("revision") or schema.get("id") or "")


def _drive_task(state: dict[str, Any], schema: dict[str, Any], config: dict[str, str]) -> dict[str, Any]:
    state = review_task.drive(state, schema, build_model_client(config), config,
                              lambda st, expected: review_task.save_task(st, expected))
    expected = int(state["version"])
    state["version"] = expected + 1
    if state["status"] == "done" and not state.get("review_id"):
        state["result"]["review_id"] = f"review-{state['task_id']}"
        state["review_id"] = store.save_review(state["result"])
    review_task.save_task(state, expected)
    return state


def _load_review(review_id: str) -> dict[str, Any]:
    record = store.get_review(review_id)
    if record is None:
        raise NotFound("复核记录不存在")
    return record


@app.get("/app/schemas/{schema_id}/ai-review", response_class=HTMLResponse)
def review_consent(request: Request, schema_id: str):
    schema = workspace.get_schema(schema_id)
    if schema is None:
        return TEMPLATES.TemplateResponse(request, "not_found.html", {"title": "模板不存在"}, status_code=404)
    return _review_page(request, schema=schema)


@app.post("/app/schemas/{schema_id}/ai-review", response_class=HTMLResponse)
def review_run(request: Request, schema_id: str, confirm: str = Form(""), config_fingerprint: str = Form("")):
    ai = settings_store.ai_view()
    schema = workspace.get_schema(schema_id)
    if schema is None:
        return TEMPLATES.TemplateResponse(request, "not_found.html", {"title": "模板不存在"}, status_code=404)
    if confirm != "yes":
        return _review_page(
            request, schema=schema, ai=ai, error="请先核对发送范围并勾选确认，再发送给模型。"
        )
    config = settings_store.ai_config()
    if config is None or config_fingerprint != review_task.config_fingerprint(config):
        return PlainTextResponse("确认页已过期；请重新打开确认页后再发送。", status_code=409)
    if config is None:
        return _review_page(
            request, schema=schema, ai=ai, error="尚未保存完整的 Base URL、模型名和 Key。"
        )
    token = _schema_token(schema)
    state = review_task.new_task(schema, config, f"review:{schema_id}:{token}", token)
    state, _created = review_task.create_task(state)
    if state["status"] == "done" and state.get("review_id"):
        return RedirectResponse(f"/app/reviews/{state['review_id']}", status_code=303)
    state = _drive_task(state, schema, config)
    if state["status"] == "done" and state.get("review_id"):
        return RedirectResponse(f"/app/reviews/{state['review_id']}", status_code=303)
    return RedirectResponse(f"/app/review-tasks/{state['task_id']}", status_code=303)


@app.get("/app/review-tasks/{task_id}", response_class=HTMLResponse)
def review_task_page(request: Request, task_id: str):
    state = review_task.get_task(task_id)
    if state is None:
        return TEMPLATES.TemplateResponse(request, "not_found.html", {"title": "任务不存在"}, status_code=404)
    return TEMPLATES.TemplateResponse(request, "review_task.html", {
        "task": state, "schema": workspace.get_schema(str(state.get("run_id", ""))),
        "ai": settings_store.ai_view(), "error": "",
        "destination": state.get("destination", ""),
    })

@app.post("/app/review-tasks/{task_id}/advance")
def review_task_advance(request: Request, task_id: str):
    state = review_task.get_task(task_id)
    if state is None:
        return RedirectResponse("/app", status_code=303)
    schema = workspace.get_schema(str(state.get("run_id", "")))
    config = settings_store.ai_config()
    if schema is None or config is None:
        return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)
    if state["status"] in ("done", "cancelled"):
        return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)
    if state["source_version"] != _schema_token(schema):
        expected = int(state["version"])
        state["version"] = expected + 1
        state["status"] = "stale"
        state["last_error"] = "源模板在任务开始后发生变化；请重新发起复核"
        review_task.save_task(state, expected)
        return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)
    if state["status"] in ("paused", "failed"):
        expected = int(state["version"])
        state["version"] = expected + 1
        state["status"] = "running"
        state["last_error"] = ""
        state["deadline_at"] = (datetime.now(timezone.utc) + review_task.TASK_TTL).isoformat()
        review_task.save_task(state, expected)
    state = _drive_task(state, schema, config)
    return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)

@app.post("/app/review-tasks/{task_id}/cancel")
def review_task_cancel(request: Request, task_id: str):
    state = review_task.get_task(task_id)
    if state is not None:
        try:
            review_task.cancel_task(state, int(state["version"]))
        except review_task.TaskConflict:
            pass
    return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)

@app.post("/app/review-tasks/{task_id}/resume")
def review_task_resume(request: Request, task_id: str):
    state = review_task.get_task(task_id)
    if state is None:
        return RedirectResponse("/app", status_code=303)
    config = settings_store.ai_config()
    if config is None:
        return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)
    if review_task.config_fingerprint(config) != state["config_fingerprint"]:
        return TEMPLATES.TemplateResponse(request, "review_task.html", {
            "task": state, "schema": workspace.get_schema(str(state.get("run_id", ""))),
            "ai": settings_store.ai_view(),
            "error": "模型目的地或模型名已改变；请确认新目的地后再继续。",
            "destination": state.get("destination", ""),
        }, status_code=409)
    expected = int(state["version"])
    state["version"] = expected + 1
    state["status"] = "running"
    state["last_error"] = ""
    state["deadline_at"] = (datetime.now(timezone.utc) + review_task.TASK_TTL).isoformat()
    review_task.save_task(state, expected)
    schema = workspace.get_schema(str(state.get("run_id", "")))
    if schema is not None:
        state = _drive_task(state, schema, config)
    return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)

@app.post("/app/review-tasks/{task_id}/reconfirm")
def review_task_reconfirm(request: Request, task_id: str, config_fingerprint: str = Form("")):
    state = review_task.get_task(task_id)
    if state is None:
        return RedirectResponse("/app", status_code=303)
    config = settings_store.ai_config()
    if config is None:
        return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)
    state["config_fingerprint"] = review_task.config_fingerprint(config)
    state["destination"] = review_task.destination_label(config)
    state["model_label"] = config["model"]
    if state["status"] != "config_changed":
        return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)
    if config_fingerprint != review_task.config_fingerprint(config):
        return PlainTextResponse("确认页已过期；请重新打开任务页后再确认。", status_code=409)
    expected = int(state["version"])
    state["version"] = expected + 1
    state["status"] = "running"
    state["last_error"] = ""
    state["deadline_at"] = (datetime.now(timezone.utc) + review_task.TASK_TTL).isoformat()
    review_task.save_task(state, expected)
    return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)


@app.get("/app/reviews/{review_id}.md")
def review_export_md(request: Request, review_id: str):
    try:
        record = _load_review(review_id)
    except NotFound:
        return PlainTextResponse("复核记录不存在", status_code=404)
    return PlainTextResponse(review_markdown(record), media_type="text/markdown; charset=utf-8")


@app.get("/app/reviews/{review_id}", response_class=HTMLResponse)
def review_result(request: Request, review_id: str, saved: int = 0):
    try:
        record = _load_review(review_id)
    except NotFound:
        return TEMPLATES.TemplateResponse(request, "not_found.html", {"title": "复核记录不存在"}, status_code=404)
    return _review_page(request, review=record, saved=bool(saved))


@app.post("/app/reviews/{review_id}/memo", response_class=HTMLResponse)
def review_save_memo(
    request: Request,
    review_id: str,
    memo_body: str = Form(""),
    revision: int = Form(0),
):
    try:
        record = _load_review(review_id)
    except NotFound:
        return TEMPLATES.TemplateResponse(request, "not_found.html", {"title": "复核记录不存在"}, status_code=404)
    body = memo_body.strip()
    if not body:
        return _review_page(request, review=record, error="备忘录正文为空，未保存。", memo_body=body)
    edited_at = datetime.now(timezone.utc).isoformat()
    try:
        store.update_review(review_id, revision, body, edited_at)
    except ReviewConflict as exc:
        current = getattr(exc, "current", revision)
        fresh = store.get_review(review_id)
        return _review_page(
            request,
            review=fresh,
            error="复核备忘录已被其他会话保存，请核对后以当前版本为准。",
            memo_body=body,
            conflict={"current": current, "submitted": revision},
            status_code=409,
        )
    fresh = store.get_review(review_id)
    return _review_page(request, review=fresh, saved=True)


@app.get("/health")
def health():
    return {"status": "ok", "version": PRODUCT["version"], "schemas": len(workspace.list_schemas(1000))}


@app.get("/help", response_class=HTMLResponse)
def help_page(request: Request):
    return TEMPLATES.TemplateResponse(request, "help.html", {"title": "帮助"})
