# Fixture Forge v0.1.4

在 v0.1.3 的样本工坊上，补包级 mypy、设置页保存提示与 360/768/390 视口证据；业务规则、数据库迁移和导出样本合同不变。

## 本次补件

- CI 新增 `uv run mypy fixture_forge`，20 个源文件 0 问题；修 18 个类型错误，不改变生成结果。
- 设置页 `POST /app/settings` 303 到 `/app/settings?saved=1`，页面显示 `role="status"` 的「设置已保存。」。
- 去掉查询串刷新后提示消失，显示名与默认单位保留；设置文件 `display_name=样本工坊值班`、`unit=份`、`schema_version=2`。
- 新增 `test_settings_save_banner_and_refresh`，测试 29 → 30。
- 11 张同提交 Edge 截图：设置页 1280 初始/保存/刷新、768 保存/刷新、390 保存/刷新、360 保存/刷新，工作台 768/360；33 项检查全 true，四个视口均无页面级横向溢出。

## 验证结果

- `uv run --frozen pytest ...`：30/30，0 失败、0 跳过，coverage 77.50%（1360 statements / 251 missed）。
- `uv run --frozen ruff check .`：通过。
- `uv run --frozen mypy fixture_forge`：20 个源文件，0 问题。
- 空库 `alembic upgrade head`：`0001 -> 0002`；`seed --reset` 创建订单验收样本 r1；`doctor` 返回 `version=0.1.4 status=ok schemas=1 runs=1`。
- `demo`：种子 `20261201` 生成 14 行（8 正常 / 2 边界 / 4 故意无效），包哈希 `30468ef03e936b224800c8127e25bb8146f65ba0f120ea6cdfd1109a58daaddd`。
- 导出样本合同版本仍为 `0.1.2`，既有 `examples/order-sample` 六件套字节不变。
- master CI [46709865811](https://github.com/wushiyi105-jpg/fixture-forge/actions/runs/46709865811)：30/30、0 失败、coverage 77.50%，`Mypy` step 20 源文件 0 问题；CI demo 包哈希 `133f7fcf2e166f4f83eff6899e5be35f02c6aa00de7ef8f0ef617c97c26da458`。
- tag CI [46711419192](https://github.com/wushiyi105-jpg/fixture-forge/actions/runs/46711419192)：30/30、coverage 77.50%；tag release CI [46711419184](https://github.com/wushiyi105-jpg/fixture-forge/actions/runs/46711419184) ghcr job success。
- GHCR：`ghcr.io/wushiyi105-jpg/fixture-forge:v0.1.4` digest `sha256:18d327e4b58b3077f8f9fbf07e5524e042afb2f0fe74d495285240b82b8a7ab7`。

## Release 资产

- `fixture-forge-v0.1.4-evidence.zip`：4,090,046 bytes，114 entries，SHA-256 `90473756467a59e7eaa7092c09918c49ea5dae62ad3b0e37b5c320245a3f9636`。
- `fixture-forge-v0.1.4-evidence.zip.sha256`：101 bytes，内容与 ZIP 摘要一致。
- 资产下载复算一致；ZIP 含 22 张截图、v0.1.4 UI JSON、tag CI 的 JUnit/log/coverage、v0.1.4 文档与样例六件套。

## 产物

- `assets/shots/21-31*.png`：11 张设置页/视口截图。
- `assets/evidence/fixture-forge-v0.1.4-settings-ui.json`：33 项检查和截图 SHA-256。
- `docs/V0.1.4-VERIFICATION.md`：代码、测试、空库、UI 与未验证项。
- `docs/UI-EVIDENCE.md`：v0.1.4 截图与 360/768 视口说明。

## 边界

- 真实用户 0；真实第三方模型 Key 未使用，AI 成功连接仍需用户自己的 Key 验证。
- 手机键盘、弱网、Safari/Firefox、旧安卓未真机实测。
- 截图是本机 Edge headless 实跑，不是 CI 产物；本机无 Docker，GHCR 只在 tag CI 构建。
- v0.1.3 tag 与 Release 保持不动，v0.1.4 用新提交重新打包。
