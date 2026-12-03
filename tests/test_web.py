from fastapi.testclient import TestClient

from fixture_forge.adapters.db import workspace
from fixture_forge.iface import web
from fixture_forge.iface.config import PRODUCT
from fixture_forge.iface.settings_store import SettingsStore
from fixture_forge.iface.web import app


def _client():
    return TestClient(app)


def test_landing_and_workbench_render_real_sample():
    client = _client()
    home = client.get("/")
    assert home.status_code == 200
    assert "把失败样本" in home.text
    assert "订单验收样本" in home.text
    workbench = client.get("/app")
    assert workbench.status_code == 200
    assert "字段规格" in workbench.text
    assert "保存并生成" in workbench.text
    assert "seed" in workbench.text.lower()


def test_preview_does_not_create_run_then_save_does():
    client = _client()
    before = len(workspace.list_runs(100))
    preview = client.post("/app/preview", data=PRODUCT["sample"])
    assert preview.status_code == 200
    assert "预检结果" in preview.text
    assert len(workspace.list_runs(100)) == before
    saved = client.post("/app/run", data=PRODUCT["sample"], follow_redirects=False)
    assert saved.status_code == 303
    location = saved.headers["location"]
    assert location.startswith("/app/runs/")
    detail = client.get(location)
    assert detail.status_code == 200
    assert "下载与复核" in detail.text
    assert "fixture-pack.zip" in detail.text
    run_id = location.rsplit("/", 1)[-1]
    for path in (
        f"/app/runs/{run_id}.csv",
        f"/app/runs/{run_id}.json",
        f"/app/runs/{run_id}/expectations.csv",
        f"/app/runs/{run_id}/manifest.json",
        f"/app/runs/{run_id}/checksums.txt",
        f"/app/runs/{run_id}/pack.zip",
    ):
        response = client.get(path)
        assert response.status_code == 200, (path, response.status_code, response.text[:200])
        assert response.headers["x-fixture-pack-sha256"] == workspace.get_run(run_id)["result"]["pack_sha256"]


def test_legacy_record_links_redirect_and_export():
    client = _client()
    saved = client.post("/app/run", data=PRODUCT["sample"], follow_redirects=False)
    run_id = saved.headers["location"].rsplit("/", 1)[-1]
    assert client.get(f"/app/records/{run_id}", follow_redirects=False).status_code == 307
    assert client.get(f"/app/records/{run_id}.csv").status_code == 200
    assert client.get(f"/app/records/{run_id}.md").status_code == 200


def test_bad_input_returns_400_with_specific_error():
    client = _client()
    response = client.post("/app/run", data={**PRODUCT["sample"], "schema_text": "field,type\nx,wat"})
    assert response.status_code == 400
    assert "不支持" in response.text


def test_stale_revision_returns_409_and_says_no_write():
    client = _client()
    client.post("/app/run", data=PRODUCT["sample"], follow_redirects=False)
    schema = workspace.list_schemas(1)[0]
    response = client.post(
        "/app/run",
        data={**PRODUCT["sample"], "schema_id": schema["id"], "base_revision": "0"},
        follow_redirects=False,
    )
    assert response.status_code == 409
    assert "没有写入任何数据" in response.text or "没有覆盖" in response.text


def test_missing_run_is_404_not_traceback():
    assert _client().get("/app/runs/does-not-exist").status_code == 404
    assert _client().get("/app?schema=does-not-exist").status_code == 404


def test_other_pages_and_health():
    client = _client()
    for path in ("/app/schemas", "/app/runs", "/app/assistant", "/app/me", "/app/settings", "/app/settings/ai", "/help"):
        assert client.get(path).status_code == 200, path
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["version"] == "0.1.10"
    assert "schemas" in health.json()


def test_stale_after_real_update_keeps_no_write_and_shows_both_revisions():
    client = _client()
    client.post("/app/run", data=PRODUCT["sample"], follow_redirects=False)
    schema = workspace.list_schemas(1)[0]
    updated = client.post(
        "/app/run",
        data={**PRODUCT["sample"], "schema_id": schema["id"], "base_revision": "1"},
        follow_redirects=False,
    )
    assert updated.status_code == 303
    current = workspace.get_schema(schema["id"])
    assert current["revision"] == 2
    before_runs = len(workspace.list_runs(100))
    stale = client.post(
        "/app/run",
        data={**PRODUCT["sample"], "schema_id": schema["id"], "base_revision": "1"},
        follow_redirects=False,
    )
    assert stale.status_code == 409
    assert "revision 1" in stale.text
    assert "revision 2" in stale.text
    assert "没有写入任何数据" in stale.text or "没有覆盖" in stale.text
    assert len(workspace.list_runs(100)) == before_runs


def test_settings_save_banner_and_refresh(tmp_path, monkeypatch):
    store = SettingsStore(tmp_path / "settings.json")
    monkeypatch.setattr(web, "settings_store", store)
    client = TestClient(web.app)
    saved = client.post(
        "/app/settings",
        data={"display_name": "样本工坊值班", "unit": "份"},
        follow_redirects=False,
    )
    assert saved.status_code == 303
    assert saved.headers["location"] == "/app/settings?saved=1"
    saved_page = client.get("/app/settings?saved=1")
    assert saved_page.status_code == 200
    assert 'role="status"' in saved_page.text
    assert "设置已保存。" in saved_page.text
    assert "样本工坊值班" in saved_page.text
    assert 'value="份"' in saved_page.text
    refreshed = client.get("/app/settings")
    assert refreshed.status_code == 200
    assert "设置已保存。" not in refreshed.text
    assert "样本工坊值班" in refreshed.text
    assert 'value="份"' in refreshed.text
    stored = store.read()
    assert stored["display_name"] == "样本工坊值班"
    assert stored["unit"] == "份"
