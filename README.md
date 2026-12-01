# Fixture Forge

**样本工坊。把字段规格和边界场景，变成一包可复验的验收样本。**

Fixture Forge 只解决一个明确时刻：同一个种子，永远生成同一批测试数据。输入是字段合同和边界场景，输出是正常行、边界行、故意无效行，以及每行的期望错误和实际错误。样本、期望表、manifest、校验和与 ZIP 一起交付，失败点不用靠口头解释。

当前版本：`0.1.4`（补包级 mypy、设置页保存提示与 360/768/390 视口证据；导出样本合同版本仍为 `0.1.2`）。

## 真实样例

内置样例是一张订单表，种子 `20261201`，生成 **14 行**：

- 8 条正常行：`N-01..N-08`
- 2 条边界行：邮箱可空、金额取上限
- 4 条故意无效行：重复订单号、不存在的日期、超过金额上限、必填客户为空

样例不是效果图。落地页、工作台预检、运行详情和六件套下载使用同一份 `generate()` 返回值；真实文件在 [`examples/order-sample`](examples/order-sample)。

- 包哈希：`133f7fcf2e166f4f83eff6899e5be35f02c6aa00de7ef8f0ef617c97c26da458`
- `fixture.csv` 1263 B / `fixture.json` 9398 B / `expectations.csv` 624 B
- `manifest.json` 1094 B / `SHA256SUMS.txt` 240 B / `fixture-pack.zip` 3459 B

同一份代码、同一个种子、同一份字段与场景，在同一 Python/zlib 平台上 ZIP 内容同字节；ZIP 内部固定时间戳，生成结果不依赖当前时间、网络或随机 UUID。不同 zlib 构建的 deflate 容器字节可能不同，但包内五个内容文件逐字节一致；示例包哈希是 Linux 生成值。包内 `manifest.json` 的 `version` 是导出样本合同版本，仍为 `0.1.2`，不随本次署名补丁变化。

## 跑起来

```bash
uv sync --locked
uv run python -m fixture_forge demo
uv run python -m fixture_forge web --port 8000
```

打开 `http://127.0.0.1:8000`。

数据库默认 `data/fixture-forge.db`，可用 `FIXTURE_FORGE_DB` 覆盖；设置默认 `data/settings.json`，可用 `FIXTURE_FORGE_SETTINGS` 覆盖。首次启动会从 `data/seed.json` 建一张订单样例，不覆盖已有模板。

## 主流程

1. **写字段合同**：CSV 或 JSON，支持 `id/text/name/email/date/decimal/int/bool/enum`。
2. **写边界场景**：每行 `field|kind|label|expected_code`；`expected` 为空表示这条应当合法通过。
3. **只预检**：不写数据库，先看 14 行预检表和字段摘要。
4. **保存并生成**：新建或更新模板，写入一条运行，开放六件套下载。
5. **交付**：把 `fixture-pack.zip`、包哈希和 `expectations.csv` 一起贴进 PR / 工单 / 验收单。

### 字段格式

```csv
field,type,nullable,unique,min,max,enum,label
order_id,id,no,yes,,,订单号
customer,name,no,no,,,客户
email,email,yes,no,,,邮箱
amount,decimal,no,no,0.01,999999.99,,金额
ordered_on,date,no,no,,,下单日期
status,enum,no,no,,,new|paid|refunded,状态
note,text,yes,no,,,备注
```

### 场景格式

```text
email|nullable_empty|邮箱可空
order_id|duplicate_value|重复订单号|unique
ordered_on|invalid_date|不存在的日期|date
amount|extreme_value|上限金额
amount|over_max|超过上限|max
customer|required_empty|必填客户为空|required
```

可用场景：`nullable_empty`、`required_empty`、`duplicate_value`、`invalid_date`、`over_max`、`under_min`、`bad_email`、`long_text`、`extreme_value`。

生成后会统一跑 `validate_rows()`：

- 正常/边界行必须没有错误；
- 故意无效行必须只出现声明的错误码；
- 实际错误不匹配时整包失败，不会把「看起来像失败」的数据交出去。

## 页面

| 页面 | 路径 | 用途 |
| --- | --- | --- |
| 落地页 | `/` | 真实样例、预检表、能力说明 |
| 工作台 | `/app` | 字段合同、边界场景、预检、保存运行 |
| 模板库 | `/app/schemas` | 已有模板与 revision |
| 运行历史 | `/app/runs` | 全部运行 |
| 运行详情 | `/app/runs/{id}` | 六件套下载、预检、字段快照、场景说明 |
| AI 助手 | `/app/assistant` | 原文 → 字段候选，用户确认后回填 |
| 设置 | `/app/settings` | 身份、数据位置、模型入口 |
| 模型设置 | `/app/settings/ai` | OpenAI 兼容 Base URL / 模型 / Key，测试连接 |
| 帮助 | `/help` | 字段、场景、失败恢复 |
| 健康检查 | `/health` | 版本、模板数 |

旧 `/app/records` 与 `/app/records/{id}` 保留 307 跳转，旧 `.csv/.json/.md` 下载仍可用。

### 六件套

运行详情直接下载：

- `fixture.csv`：样本数据
- `fixture.json`：样本、字段快照、场景、逐行期望
- `expectations.csv`：逐行期望错误 / 实际错误 / 状态
- `manifest.json`：字段合同、种子、计数、测试目标、三个内容文件哈希
- `SHA256SUMS.txt`：三个内容文件的 SHA-256
- `fixture-pack.zip`：以上五个文件打包，固定时间戳

`manifest.json` 不引用包自身哈希；包哈希显示在运行详情页和 `README`/Release 说明里，避免自引用。

## AI 边界

助手通过 OpenAI 兼容的 `/chat/completions` 提取字段候选，每条标「待确认」；保存仍走表单校验。未配置、鉴权失败、限流、超时或 JSON 不合法时保留原文，用户可手填继续；**不用本地规则假装 AI**。模型设置页支持保存、替换、删除 Key 和主动测试连接；Key 以 Fernet 密文本机保存，页面只显示末四位。CI 不调用第三方模型。

## 工程

FastAPI + Jinja + SQLite + SQLAlchemy + Alembic + Pydantic + Typer，Python ≥3.10。

```text
fixture_forge/
  domain/     字段规格、场景、生成、校验（纯函数）
  app/        service / workspace / bootstrap
  adapters/   SQLite 与模型适配器
  iface/      Web 路由、CLI、模板与主题
migrations/   Alembic 0001 -> 0002
tests/        领域、服务、Web、AI、CLI
examples/     当前代码生成的真实六件套
assets/shots  Playwright 实跑截图
```

本地检查：

```bash
uv run ruff check .
uv run pytest -q                 # 29 passed
FIXTURE_FORGE_DB=/tmp/ff.db uv run alembic upgrade head
```

CI 在 `.github/workflows/test.yml` 中执行同样的锁依赖、Ruff、迁移、pytest + coverage、JUnit 与 artifacts；`Dockerfile` 和 `.github/workflows/release.yml` 已准备好同提交 GHCR 发布流程。

## 界面证据

以下为本机实跑、Playwright + Chromium 无头截图，不是效果图。完整清单与视口见 [`docs/UI-EVIDENCE.md`](docs/UI-EVIDENCE.md)。

![落地页](assets/shots/landing-desktop.png)

![工作台](assets/shots/workbench-desktop.png)

![运行详情](assets/shots/run-detail-desktop.png)

![主流程关键帧](assets/demo.gif)

手机工作台与运行详情见 [`assets/shots`](assets/shots)。

## 已知边界

- 本地单机版，无多用户登录；身份与偏好存 `data/settings.json`。
- 真实模型连接需要用户自己的 Key；CI 不做第三方模型验收。
- 附件上传入口只保留字段，当前不保存原始文件。
- ZIP 的 deflate 容器字节受 zlib 构建影响；包内五个内容文件逐字节一致，`examples/order-sample` 的固定哈希是 Linux 生成值。

## 许可

MIT。

## 作者

罗之之 · GitHub [@wushiyi105-jpg](https://github.com/wushiyi105-jpg) · 15071889700

v0.1.3 仅修正署名、联系方式和版本元数据；业务逻辑、导出样本合同与 v0.1.2 相同。

v0.1.4 补包级 mypy 与设置页保存/刷新证据：修复 18 个类型错误、CI 增加 `uv run mypy fixture_forge`（20 源文件 0 问题）；设置页保存后显示「设置已保存。」，去掉查询串刷新提示消失且显示名/单位保留；新增 1280/768/390/360 设置页与 768/360 工作台共 11 张同提交 Edge 截图。业务逻辑、导出样本合同和既有六件套字节不变。
