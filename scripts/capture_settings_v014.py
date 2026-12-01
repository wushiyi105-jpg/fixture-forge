"""Capture Fixture Forge v0.1.4 settings and 360/768 viewport evidence.

The server is the current working tree, launched on an isolated DB and
settings file. Screenshots are taken with Playwright driving Microsoft Edge
(fallback: bundled Chromium). No external model or network request is made.
"""

from __future__ import annotations

import hashlib
import json
import os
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
EVIDENCE = ROOT / "assets" / "evidence" / "fixture-forge-v0.1.4-settings-ui.json"
BASE = "http://127.0.0.1:8132"
DB = ROOT / "data" / "ui-v014.db"
SETTINGS = ROOT / "data" / "ui-v014-settings.json"
DISPLAY_NAME = "样本工坊值班"
UNIT = "份"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def post_form(path: str, values: dict[str, str]) -> tuple[int, str]:
    data = urllib.parse.urlencode(values).encode()
    request = urllib.request.Request(BASE + path, data=data, method="POST")
    opener = urllib.request.build_opener(NoRedirect)
    try:
        with opener.open(request, timeout=30) as response:
            return response.status, response.headers.get("Location", "")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.headers.get("Location", "")


def wait_ready(proc: subprocess.Popen[bytes]) -> None:
    for _ in range(80):
        if proc.poll() is not None:
            raise RuntimeError(f"server exited with {proc.returncode}")
        try:
            with urllib.request.urlopen(BASE + "/health", timeout=2) as response:
                if response.status == 200:
                    return
        except Exception:
            time.sleep(0.25)
    raise RuntimeError("server did not become ready")


def shot(page, name: str) -> dict[str, object]:
    target = SHOTS / name
    page.screenshot(path=str(target), full_page=False)
    metrics = page.evaluate(
        """() => ({
          innerWidth: window.innerWidth,
          clientWidth: document.documentElement.clientWidth,
          scrollWidth: document.documentElement.scrollWidth,
          bodyScrollWidth: document.body.scrollWidth
        })"""
    )
    return {
        "file": f"assets/shots/{name}",
        "bytes": target.stat().st_size,
        "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
        **metrics,
    }


def main() -> int:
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
        [sys.executable, "-m", "fixture_forge", "web", "--port", "8132"],
        cwd=ROOT,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    screenshots: list[dict[str, object]] = []
    checks: dict[str, bool] = {}
    browser_version = ""
    browser_name = ""
    try:
        wait_ready(proc)
        status, location = post_form(
            "/app/settings", {"display_name": DISPLAY_NAME, "unit": UNIT}
        )
        checks["post_303"] = status == 303
        checks["location_saved"] = location == "/app/settings?saved=1"
        saved_settings = json.loads(SETTINGS.read_text("utf-8"))
        checks["settings_file_matches"] = (
            saved_settings.get("display_name") == DISPLAY_NAME
            and saved_settings.get("unit") == UNIT
            and saved_settings.get("schema_version") == 2
        )

        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True, channel="msedge")
                browser_name = "Microsoft Edge"
            except Exception:
                browser = playwright.chromium.launch(headless=True)
                browser_name = "Playwright Chromium"
            browser_version = browser.version

            viewports = [
                ("1280", 1280, 1000, 1, 21),
                ("768", 768, 900, 1, 23),
                ("390", 390, 844, 2, 25),
                ("360", 360, 800, 2, 27),
            ]
            for label, width, height, dpr, prefix in viewports:
                context = browser.new_context(
                    viewport={"width": width, "height": height},
                    device_scale_factor=dpr,
                )
                page = context.new_page()
                page.goto(BASE + "/app/settings", wait_until="networkidle")
                checks[f"{label}_initial_no_banner"] = "设置已保存。" not in page.content()
                if label == "1280":
                    screenshots.append(shot(page, "21-settings-1280-initial.png"))

                page.goto(BASE + "/app/settings?saved=1", wait_until="networkidle")
                banner = page.locator('[role="status"]', has_text="设置已保存。")
                checks[f"{label}_saved_banner"] = banner.count() == 1
                checks[f"{label}_saved_values"] = (
                    page.locator('input[name="display_name"]').input_value() == DISPLAY_NAME
                    and page.locator('input[name="unit"]').input_value() == UNIT
                )
                screenshots.append(shot(page, f"{prefix + 1}-settings-{label}-saved.png"))

                page.goto(BASE + "/app/settings", wait_until="networkidle")
                checks[f"{label}_refresh_clears_banner"] = page.locator('[role="status"]', has_text="设置已保存。").count() == 0
                checks[f"{label}_refresh_keeps_values"] = (
                    page.locator('input[name="display_name"]').input_value() == DISPLAY_NAME
                    and page.locator('input[name="unit"]').input_value() == UNIT
                )
                current = screenshots[-1]
                checks[f"{label}_no_horizontal_overflow"] = (
                    current["scrollWidth"] <= current["clientWidth"]
                    and current["bodyScrollWidth"] <= current["clientWidth"]
                )
                screenshots.append(shot(page, f"{prefix + 2}-settings-{label}-refreshed.png"))
                refreshed = screenshots[-1]
                checks[f"{label}_refreshed_no_horizontal_overflow"] = (
                    refreshed["scrollWidth"] <= refreshed["clientWidth"]
                    and refreshed["bodyScrollWidth"] <= refreshed["clientWidth"]
                )
                context.close()

            for label, width, height, dpr in (("768", 768, 900, 1), ("360", 360, 800, 2)):
                context = browser.new_context(
                    viewport={"width": width, "height": height},
                    device_scale_factor=dpr,
                )
                page = context.new_page()
                page.goto(BASE + "/app", wait_until="networkidle")
                item = shot(page, f"{'30' if label == '768' else '31'}-workbench-{label}.png")
                screenshots.append(item)
                checks[f"workbench_{label}_no_horizontal_overflow"] = (
                    item["scrollWidth"] <= item["clientWidth"]
                    and item["bodyScrollWidth"] <= item["clientWidth"]
                )
                context.close()

            browser.close()

        payload = {
            "version": "0.1.4",
            "browser_name": browser_name,
            "browser_version": browser_version,
            "base": BASE,
            "settings_file": str(SETTINGS),
            "display_name": DISPLAY_NAME,
            "unit": UNIT,
            "screenshots": screenshots,
            "checks": checks,
        }
        EVIDENCE.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", "utf-8")
        print(f"captured {len(screenshots)} screenshots; all_checks={all(checks.values())}")
        for item in screenshots:
            print(
                f"{item['file']} {item['bytes']}B {item['innerWidth']}px "
                f"scroll={item['scrollWidth']} {item['sha256']}"
            )
        for name, ok in checks.items():
            print(f"check {name}={ok}")
        return 0 if all(checks.values()) else 1
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


if __name__ == "__main__":
    raise SystemExit(main())
