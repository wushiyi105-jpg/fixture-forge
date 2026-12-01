# v0.1.2 发布说明

> 状态：**Release Candidate，未发布**。本文件记录已经完成的本地验证、本地 commit 和尚未发生的远端步骤；不要把本地截图、测试通过或本地 commit 当作 GitHub Release / GHCR 证据。

## 产品变化

Fixture Forge 从「按 schema 生成 CSV」升级为「字段合同 + 场景合同 → 可复核样本包」：

- 工作台：字段规格、边界场景、只预检、保存并生成；模板库、运行历史、运行详情。
- 六件套：CSV、JSON、期望表、manifest、SHA256SUMS、ZIP；下载全部从运行快照取。
- 期望校验：正常/边界必须无错误；故意无效必须只出现声明的错误码，否则生成失败。
- 运行留痕：模板 revision、种子、计数、测试目标、包哈希、生成时间。
- 冲突/缺失：409 revision 冲突不写库并保留输入；404 页面不抛堆栈。
- AI 边界：仅提出字段候选，用户确认；未配置/超时保留原文，不用本地规则假装 AI。

## 本地验证（2026-12-01，当前云主机工作副本）

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| 单元/集成测试 | `uv run pytest -q` | **29 passed** |
| 静态检查 | `uv run ruff check .` | **All checks passed** |
| 覆盖率 | `uv run pytest --cov=fixture_forge --cov-branch --cov-fail-under=75` | **77.11%**，阈值 75% |
| 空库迁移 | `FIXTURE_FORGE_DB=/tmp/ff-migrate.db uv run alembic upgrade head` | `0001 -> 0002`，表含 `fixture_schemas/scenarios/runs` |
| 构建 | `uv build` | wheel + sdist 成功；wheel 含 templates/static/migrations/data seed |
| 真实样例 | `uv run python -m fixture_forge demo` | 14 行：8 正常 / 2 边界 / 4 故意无效 |
| 样例包 | `examples/order-sample/` | ZIP 与 `SHA256SUMS.txt` 校验通过 |
| UI | Playwright + Chromium，1440 / 390 视口 | 11 张截图 + 5 帧关键帧 GIF，见 `docs/UI-EVIDENCE.md` |

样例包哈希：

```text
133f7fcf2e166f4f83eff6899e5be35f02c6aa00de7ef8f0ef617c97c26da458
```

真实产物在 [`examples/order-sample`](../examples/order-sample)。`fixture.csv` 1263 B、`fixture.json` 9398 B、`expectations.csv` 624 B、`manifest.json` 1094 B、`SHA256SUMS.txt` 240 B、`fixture-pack.zip` 3459 B。

样例 ZIP 的外层哈希为 Linux zlib 生成值；不同 zlib 构建可能产生不同 deflate 容器字节，但包内五个内容文件逐字节一致，`tests/test_examples.py` 会在所有平台核对成员内容。

## 已准备的发布自动化

- `.github/workflows/test.yml`：`uv sync --locked` → Ruff → Alembic 空库升级 → pytest + coverage + JUnit → artifacts。
- `.github/workflows/release.yml`：推送 `v*` tag 时构建并推送 GHCR 镜像。
- `Dockerfile`：Python 3.12-slim，启动前执行 `alembic upgrade head`，监听 8000。

## 尚未完成（阻塞项）

1. **未 push**：本地 commit 已创建；`gh auth status` 未登录；`GITHUB_TOKEN` / `GH_TOKEN` 为空；GitHub API 401；没有可用 SSH key。
2. **未 tag / Release / GHCR**：因此没有 v0.1.2 的远端发布链接，也没有远端 CI 运行结果。
3. **未回写任务表**：当前环境没有 `D:\agent-portfolio\TASKS.md` 与 Windows 交付清单路径。
4. **未做真实模型连接验收**：CI 不调用第三方模型；需要用户自己的 Key。
5. **未做真实用户试用 / 弱网 / Safari、Firefox 兼容测试**。

## 发布步骤（有凭据后执行）

```bash
git status --short          # 应为空；当前本地 commit 已包含 v0.1.2 改动
git tag -a v0.1.2 -m "Fixture Forge v0.1.2"
git push origin master --follow-tags

gh release create v0.1.2 \
  --title "Fixture Forge v0.1.2" \
  --notes-file docs/RELEASE_NOTES.md
```

发布前必须核对：

- `git status` 无未预期文件；`data/*.db`、`data/settings.json`、`.settings.key` 不进仓库。
- `uv run pytest -q` 与 `uv run ruff check .` 再次通过。
- GitHub Actions 的 `test` job 和目标 tag 的 `release` job 都绿。
- Release 附件只放发布说明/样例包，不把本地数据库或密钥打进附件。
