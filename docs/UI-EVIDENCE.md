# UI 证据 · v0.1.4

以下 11 张静态截图由 Playwright 驱动 Microsoft Edge `158.0.4370.45`，在本机 `python -m fixture_forge web --port 8132` 实跑后截取；采集脚本为 `scripts/capture_settings_v014.py`，隔离数据库 `data/ui-v014.db`、设置文件 `data/ui-v014-settings.json`。指标、检查项与 SHA-256 见 `assets/evidence/fixture-forge-v0.1.4-settings-ui.json`（4,833 bytes，33 项检查全 true）。截图来自当前工作副本，不是效果图。

| 文件 | 视口 | 页面 | 说明 |
| --- | --- | --- | --- |
| `assets/shots/21-settings-1280-initial.png` | 1280×1000 | 设置 `/app/settings` | 初始态，无保存提示 |
| `assets/shots/22-settings-1280-saved.png` | 1280×1000 | 设置 `?saved=1` | 保存后 `role="status"` 显示「设置已保存。」，显示名/单位已写入 |
| `assets/shots/23-settings-1280-refreshed.png` | 1280×1000 | 设置 `/app/settings` | 去掉查询串刷新，提示消失，显示名/单位保留；与初始态字节相同 |
| `assets/shots/24-settings-768-saved.png` | 768×900 | 设置 `?saved=1` | 768 视口保存提示可见，无横向溢出 |
| `assets/shots/25-settings-768-refreshed.png` | 768×900 | 设置 `/app/settings` | 768 刷新后提示消失，值保留 |
| `assets/shots/26-settings-390-saved.png` | 390×844（DPR 2） | 设置 `?saved=1` | 手机保存提示可见，无横向溢出 |
| `assets/shots/27-settings-390-refreshed.png` | 390×844（DPR 2） | 设置 `/app/settings` | 手机刷新后提示消失，值保留 |
| `assets/shots/28-settings-360-saved.png` | 360×800（DPR 2） | 设置 `?saved=1` | 360 视口保存提示可见，无横向溢出 |
| `assets/shots/29-settings-360-refreshed.png` | 360×800（DPR 2） | 设置 `/app/settings` | 360 刷新后提示消失，值保留 |
| `assets/shots/30-workbench-768.png` | 768×900 | 工作台 `/app` | 768 视口工作台，字段表与场景表无页面级横溢 |
| `assets/shots/31-workbench-360.png` | 360×800（DPR 2） | 工作台 `/app` | 360 视口工作台，字段表与场景表无页面级横溢 |

真实 HTTP 断言：`POST /app/settings` 返回 303、`Location: /app/settings?saved=1`；设置文件写入 `display_name=样本工坊值班`、`unit=份`、`schema_version=2`。所有 4 个视口的 `scrollWidth` 与 `bodyScrollWidth` 均不大于 `clientWidth`。

## v0.1.3 历史

以下 11 张静态截图由 Playwright 驱动 Chromium，在本机 `python -m fixture_forge web --port 8131` 实跑后截取；采集脚本为 `scripts/capture_ui.py`，指标与 SHA-256 见 `assets/evidence/fixture-forge-v0.1.3-ui.json`。截图来自当前工作副本，不是效果图。

| 文件 | 视口 | 页面 | 说明 |
| --- | --- | --- | --- |
| `assets/shots/landing-desktop.png` | 1440×1000（full page 2244） | 落地页 `/` | 真实 14 行样例、预检表、最近模板 |
| `assets/shots/workbench-desktop.png` | 1440×1000（full page 1614） | 工作台 `/app` | 填入样例后的字段合同、场景、预检 |
| `assets/shots/run-detail-desktop.png` | 1440×1000（full page 2909） | 运行详情 | 六件套、预检、生成预览、字段快照 |
| `assets/shots/landing-mobile.png` | 390×844（DPR 2） | 落地页 | 手机首屏；无页面级横向溢出 |
| `assets/shots/run-detail-mobile.png` | 390×844（DPR 2） | 运行详情 | 指标、哈希换行、下载入口 |
| `assets/shots/workbench-mobile.png` | 390×844（DPR 2） | 工作台 | 单列表单与当前模板 |
| `assets/shots/schemas-desktop.png` | 1440×1000 | 模板库 `/app/schemas` | 模板与 revision |
| `assets/shots/assistant-desktop.png` | 1440×1000 | AI 助手 `/app/assistant` | 模型未配置时的原文/候选边界 |
| `assets/shots/settings-desktop.png` | 1440×1000 | 设置 `/app/settings` | 本机身份、数据位置、模型入口 |
| `assets/shots/stale-409.png` | 1440×1000 | 409 冲突页 | 实际 POST `/app/run` 返回 409 后截取 |
| `assets/shots/not-found-404.png` | 1440×1000 | 404 页 | 实际访问不存在的运行 ID 后截取 |
| `assets/demo.gif` | 960×600，5 帧 | 主流程关键帧 | v0.1.2 的交互关键帧；本轮未改交互，未重录 |

## 已核对的交互

- 工作台「填入样例」→「保存并生成」：落运行详情，生成 14 行（8 正常 / 2 边界 / 4 故意无效）。
- 运行详情六类下载：`fixture.csv`、`fixture.json`、`expectations.csv`、`manifest.json`、`SHA256SUMS.txt`、`fixture-pack.zip` 均返回 200；测试 `test_web.py` 覆盖。
- `POST /app/preview` 只预检，不写数据库；`POST /app/run` 才保存模板并写运行。
- 409：用旧 `base_revision=999` 提交，页面明确「没有写入任何数据」；`test_web.py` 覆盖状态码与文案。
- 404：不存在的运行 ID 返回 404 页面，不抛堆栈。
- 390px 视口：三张手机截图的 `document.documentElement.scrollWidth == 390`；表格在 `.tablewrap` 内横滑。
- 截图中的样例包哈希是本机 Windows/zlib 生成的 `30468ef03e936b224800c8127e25bb8146f65ba0f120ea6cdfd1109a58daaddd`；仓内 `examples/order-sample` 保留 Linux 生成值 `133f7fcf2e166f4f83eff6899e5be35f02c6aa00de7ef8f0ef617c97c26da458`。两者包内五个内容文件逐字节一致，仅 deflate 容器字节不同。

## 当前证据边界

- 截图是本机当前工作副本的实跑，不是 GitHub Actions 产物；CI 只运行测试、迁移与 CLI smoke，不重生成截图。
- 未做真实用户试用、真实手机键盘、弱网、Safari/Firefox 兼容测试。
- AI 助手只验证了未配置/失败保留原文的边界，没有用真实第三方 Key 做成功连接验收。
- 旧 v0.1.2 截图已被 v0.1.3 的 11 张截图覆盖；v0.1.4 另加 11 张设置页/视口截图，当前共 22 张静态截图；v0.1.1 及更早历史仍可从 git 历史查看。

## 真实路由截图（D5）

- 截图不是离线模板渲染：同提交启动 uvicorn，SQLite 中创建真实暂停任务，Playwright 访问 `/app/review-tasks/{task_id}`。
- 宽度：1280 / 768 / 390 / 360；证据 JSON 同时记录取消 POST、恢复 POST 与完成态页面检查。
