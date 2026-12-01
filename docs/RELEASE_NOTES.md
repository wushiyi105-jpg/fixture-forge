# v0.1.2 发布说明

> 状态：**v0.1.2 已发布**。tag `v0.1.2` 指向 `736f3f5`；GitHub Release、GHCR 镜像和 tag CI 均已产生。

## 产品变化

Fixture Forge 从「按 schema 生成 CSV」升级为「字段合同 + 场景合同 → 可复核样本包」：

- 工作台：字段规格、边界场景、只预检、保存并生成；模板库、运行历史、运行详情。
- 六件套：CSV、JSON、期望表、manifest、SHA256SUMS、ZIP；下载全部从运行快照取。
- 期望校验：正常/边界必须无错误；故意无效必须只出现声明的错误码，否则生成失败。
- 运行留痕：模板 revision、种子、计数、测试目标、包哈希、生成时间。
- 冲突/缺失：409 revision 冲突不写库并保留输入；404 页面不抛堆栈。
- AI 边界：仅提出字段候选，用户确认；未配置/超时保留原文，不用本地规则假装 AI。

## 验证

| 检查 | 证据 | 结果 |
| --- | --- | --- |
| master CI | run `46561529877` / job `142349939127` | success |
| tag CI | run `46561878827` / job `142351110030` | success |
| JUnit（tag） | artifact `15445604384` | 29/29，0 failed / 0 error / 0 skipped |
| 覆盖率 | `coverage.xml`，branch | 77.12%，阈值 75% |
| 静态检查 | CI Ruff step | 通过 |
| 空库迁移 | CI `0001 -> 0002` | 通过 |
| CLI smoke | `demo.log` / `doctor.log` | 通过 |
| 真实样例 | `examples/order-sample/` | 六件套齐全 |
| UI | `docs/UI-EVIDENCE.md` | 11 张截图 + 5 帧关键帧 GIF |
| GitHub Release | `https://github.com/wushiyi105-jpg/fixture-forge/releases/tag/v0.1.2` | 已发布 |
| GHCR | `ghcr.io/wushiyi105-jpg/fixture-forge:v0.1.2` | `sha256:f450bcbb6f0581bb7cbbf48584e52c7c2629759adce88a0e32a088b272f8c011` |

样例包哈希：

```text
133f7fcf2e166f4f83eff6899e5be35f02c6aa00de7ef8f0ef617c97c26da458
```

真实产物在 [`examples/order-sample`](../examples/order-sample)。`fixture.csv` 1263 B、`fixture.json` 9398 B、`expectations.csv` 624 B、`manifest.json` 1094 B、`SHA256SUMS.txt` 240 B、`fixture-pack.zip` 3459 B。

样例 ZIP 的外层哈希为 Linux zlib 生成值；不同 zlib 构建可能产生不同 deflate 容器字节，但包内五个内容文件逐字节一致，`tests/test_examples.py` 会在所有平台核对成员内容。

## 发布自动化

- `.github/workflows/test.yml`：`uv sync --locked` → Ruff → Alembic 空库升级 → pytest + coverage + JUnit → CLI smoke → artifacts。
- `.github/workflows/release.yml`：推送 `v*` tag 时构建并推送 GHCR 镜像。
- `Dockerfile`：Python 3.12-slim，启动前执行 `alembic upgrade head`，监听 8000。

## 发布结果

1. tag `v0.1.2` 已推送；tag `test` workflow 成功，`release` workflow 成功并推送 GHCR。
2. GitHub Release 已创建；证据包与 `.sha256` 作为附件上传。
3. `TASKS.md` 与交付清单在发布完成后回写。

## 仍待验证

1. **未做真实模型连接验收**：CI 不调用第三方模型；需要用户自己的 Key。
2. **未做真实用户试用 / 弱网 / Safari、Firefox 兼容测试**。
3. 截图来自本地 Playwright + Chromium，不是 CI 生成；CI 只跑测试和 CLI smoke。

## 已执行的发布命令

```bash
git tag -a v0.1.2 -m "Fixture Forge v0.1.2"
git push origin v0.1.2
```

发布后核对：

- `git status` 无未预期文件；`data/*.db`、`data/settings.json`、`.settings.key` 不进仓库。
- master 与 tag 的 `test` job 都绿；tag 的 `release` workflow 推送 GHCR。
- GitHub Release 附件放证据包和校验文件，不把本地数据库或密钥打进附件。
