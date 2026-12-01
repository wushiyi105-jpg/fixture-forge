# v0.1.3 发布说明

> 状态：**v0.1.3 已发布**。tag `v0.1.3` 指向 `5358b08`；v0.1.2 tag 与 Release 保持不动。

## 本次变更

- 按 `signature-map.md` 将作者从 `shiyi` 修正为 `罗之之`，补充联系方式 `15071889700`。
- 同步 `README.md`、页脚、帮助页、`PRODUCT` 配置、`pyproject.toml` 作者和 `uv.lock`。
- 帮助页新增「作者与支持」区，页脚作者链接到该区。
- 版本断言更新为 `0.1.3`；导出样本合同版本仍为 `0.1.2`，不改变既有样例包字节。
- 业务规则、数据库迁移、六件套格式和全部 29 个测试未变。

## 验证

| 检查 | 证据 | 结果 |
| --- | --- | --- |
| master CI | run `46585409607` / job `142429966308` | success |
| tag CI | run `46585569796` / job `142430509153` | success |
| JUnit（tag） | artifact `15456683369` | 29/29，0 failed / 0 error / 0 skipped |
| 覆盖率（CI） | 行 81.03%，分支 63.82%，合计 77.12% | 阈值 75% 通过 |
| 静态检查 | CI Ruff step | 通过 |
| GHCR | `ghcr.io/wushiyi105-jpg/fixture-forge:0.1.3` | `sha256:68b1f5f265c3d928a5bad6ed485e511c5762979c09bce868edef3c6ea4485fa3` |
| 帮助页 | `/help` 200，3,795 bytes | 罗之之 / 15071889700 |
| 健康检查 | `/health` 200 | `0.1.3`，1 个 schema |

- 本机：29 passed，coverage 81%，ruff 通过。
- `/health` 实跑返回 `{"status":"ok","version":"0.1.3","schemas":1}`。
- `/help` 实跑返回 HTTP 200、3,795 bytes；作者区为 `罗之之 · 15071889700`，旧署名 `shiyi` 与旧号 `18384198104` 未出现。
- 11 张新截图由 `scripts/capture_ui.py` 在本机真实服务上截取；390px 视口 `scrollWidth=390`。指标与哈希见 `assets/evidence/fixture-forge-v0.1.3-ui.json`、`docs/UI-EVIDENCE.md`。
- 本机 ZIP 包哈希为 `30468ef03e936b224800c8127e25bb8146f65ba0f120ea6cdfd1109a58daaddd`；仓内 Linux 样例仍为 `133f7fcf2e166f4f83eff6899e5be35f02c6aa00de7ef8f0ef617c97c26da458`，包内五个内容文件逐字节一致。

## 产物

- `README.md`、`CHANGELOG.md`、`pyproject.toml`、`uv.lock`
- `templates/base.html`、`templates/help.html`
- `fixture_forge/iface/config.py`、`fixture_forge/domain/generate.py`
- `docs/SIGNATURE-AUDIT.md`、`docs/SIGNATURE-HELP-0.1.3.html`
- `assets/shots/*.png`（11 张）、`assets/evidence/fixture-forge-v0.1.3-ui.json`
- `scripts/capture_ui.py`

## 已知边界

- 本地单机版，无多用户登录；身份与偏好存 `data/settings.json`。
- 真实模型连接需要用户自己的 Key；CI 不做第三方模型验收。
- 截图是本机 Windows/Chromium 实跑，不是 GitHub Actions 产物；未做真实手机键盘、弱网、Safari/Firefox 兼容测试。
- 附件上传入口只保留字段，当前不保存原始文件。
- ZIP 的 deflate 容器字节受 zlib 构建影响；包内五个内容文件逐字节一致。
