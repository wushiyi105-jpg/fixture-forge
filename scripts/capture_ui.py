"""Capture Fixture Forge v0.1.3 UI evidence with a real local server.

Requires Playwright in the current virtualenv. Chromium is expected in the
default Playwright browser cache; no browser is downloaded by this script.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SHOTS = ROOT / "assets" / "shots"
EVIDENCE = ROOT / "assets" / "evidence" / "fixture-forge-v0.1.3-ui.json"
BASE = "http://127.0.0.1:8131"
DB = ROOT / "data" / "ui-capture-v013.db"
SETTINGS = ROOT / "data" / "ui-capture-v013-settings.json"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def post_form(path: str, values: dict[str, str]) -> tuple[int, bytes, str]:
    data = urllib.parse.urlencode(values).encode()
    req = urllib.request.Request(BASE + path, data=data, method="POST")
    opener = urllib.request.build_opener(NoRedirect)
    try:
        with opener.open(req, timeout=30) as response:
            return response.status, response.read(), response.headers.get("Location", "")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(), exc.headers.get("Location", "")


def wait_ready(proc: subprocess.Popen[bytes]) -> None:
    for _ in range(60):
        if proc.poll() is not None:
            raise RuntimeError(f"server exited with {proc.returncode}")
        try:
            with urllib.request.urlopen(BASE + "/health", timeout=2) as response:
                if response.status == 200:
                    return
        except Exception:
            time.sleep(0.25)
    raise RuntimeError("server did not become ready")


def screenshot(page, name: str, *, full_page: bool) -> dict[str, object]:
    target = SHOTS / name
    page.screenshot(path=str(target), full_page=full_page)
    width = page.evaluate("document.documentElement.scrollWidth")
    viewport = page.evaluate("window.innerWidth")
    return {
        "file": f"assets/shots/{name}",
        "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
        "bytes": target.stat().st_size,
        "viewport": viewport,
        "scroll_width": width,
        "full_page": full_page,
    }


def main() -> int:
    from fixture_forge.iface.config import PRODUCT

    SHOTS.mkdir(parents=True, exist_ok=True)
    EVIDENCE.parent.mkdir(parents=True, exist_ok=True)
    DB.unlink(missing_ok=True)
    SETTINGS.unlink(missing_ok=True)
    env = {
        **os.environ,
        "FIXTURE_FORGE_DB": str(DB),
        "FIXTURE_FORGE_SETTINGS": str(SETTINGS),
    }
    proc = subprocess.Popen(
        [sys.executable, "-m", "fixture_forge", "web", "--port", "8131"],
        cwd=ROOT,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    records: list[dict[str, object]] = []
    try:
        wait_ready(proc)
        sample = {key: str(value) for key, value in PRODUCT["sample"].items()}
        status, _, location = post_form("/app/run", sample)
        if status != 303 or not location:
            raise RuntimeError(f"sample run failed: {status} {location}")
        run_id = location.rstrip("/").rsplit("/", 1)[-1]

        with urllib.request.urlopen(BASE + "/app", timeout=10) as response:
            page_html = response.read().decode("utf-8")
        match = re.search(r'name="schema_id" value="([^"]+)"', page_html)
        schema_id = match.group(1) if match else ""
        if not schema_id:
            raise RuntimeError("schema id not found on workbench")

        stale_status, stale_html, _ = post_form(
            "/app/run",
            {**sample, "schema_id": schema_id, "base_revision": "999"},
        )
        if stale_status != 409:
            raise RuntimeError(f"stale form did not return 409: {stale_status}")
        stale_path = ROOT / "data" / "ui-capture-stale-409.html"
        stale_path.write_text(stale_html.decode("utf-8"), encoding="utf-8")

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)

            desktop = browser.new_context(viewport={"width": 1440, "height": 1000})
            page = desktop.new_page()
            for path, name, full in [
                ("/", "landing-desktop.png", True),
                ("/app", "workbench-desktop.png", True),
                (f"/app/runs/{run_id}", "run-detail-desktop.png", True),
                ("/app/schemas", "schemas-desktop.png", False),
                ("/app/assistant", "assistant-desktop.png", False),
                ("/app/settings", "settings-desktop.png", False),
                ("/app/runs/missing", "not-found-404.png", False),
            ]:
                page.goto(BASE + path, wait_until="networkidle")
                records.append(screenshot(page, name, full_page=full))

            page.goto(BASE + "/", wait_until="networkidle")
            page.set_content(
                f'<base href="{BASE}/">' + stale_path.read_text(encoding="utf-8"),
                wait_until="networkidle",
            )
            records.append(screenshot(page, "stale-409.png", full_page=False))

            mobile = browser.new_context(
                viewport={"width": 390, "height": 844},
                device_scale_factor=2,
            )
            mobile_page = mobile.new_page()
            for path, name in [
                ("/", "landing-mobile.png"),
                ("/app", "workbench-mobile.png"),
                (f"/app/runs/{run_id}", "run-detail-mobile.png"),
            ]:
                mobile_page.goto(BASE + path, wait_until="networkidle")
                records.append(screenshot(mobile_page, name, full_page=False))

            browser.close()

        EVIDENCE.write_text(
            json.dumps(
                {
                    "version": "0.1.3",
                    "source": "local real server at 127.0.0.1:8131",
                    "run_id": run_id,
                    "screenshots": records,
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        print(f"captured {len(records)} screenshots; run={run_id}")
        for item in records:
            print(
                f"{item['file']} {item['bytes']}B {item['viewport']}x? scroll={item['scroll_width']} {item['sha256']}"
            )
        return 0
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
        for path in (DB, SETTINGS, ROOT / "data" / "ui-capture-stale-409.html"):
            path.unlink(missing_ok=True)


if __name__ == "__main__":
    raise SystemExit(main())
