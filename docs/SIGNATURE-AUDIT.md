# 署名路径与摘要 · Fixture Forge v0.1.3

映射来源：`D:\agent-portfolio\signature-map.md`。
本仓署名：罗之之 / Luo Zhizhi，手机号 `15071889700`，GitHub `@wushiyi105-jpg`。

## 署名与版本

| 路径 | 处理 | SHA-256 |
|---|---|---|
| `README.md` | 作者块改为罗之之 / 15071889700；版本 0.1.3 | `14da56a74072d345a160882865121b4c8d8f4b4341bcea7d32af1022959adb68` |
| `templates/base.html` | 页脚作者改为链接到帮助页作者区 | `aebfdccd77f0d0b6aaac6d6cf7763e34359b6f16831b6f8ae8a56833b6bf2839` |
| `templates/help.html` | 新增「作者与支持」区：姓名与 15071889700 | `d4cebf2b3b72943d14c06e5ec43f9a8c482395c8e64d8c622fd3308aae84f5e1` |
| `pyproject.toml` | 版本 0.1.3；authors 改为罗之之 | `57fca88ad23cbdd0e9c2b916af7cfa7e1b5303d98ff5a3fb1d3a2d74dccda35e` |
| `uv.lock` | editable 包版本同步 0.1.3，保持原镜像源 | `19fbff648f2bcd67a3d18a734ab0bc21684837b181411fd01ab81b4efa0bf1f9` |
| `fixture_forge/iface/config.py` | `version=0.1.3`，作者与作者电话字段 | `9faca0ad831ae35742e2cce2e461c5d533e9709944f088c1c1d9e8f833ccff17` |
| `fixture_forge/domain/generate.py` | 明确导出样本合同版本仍是 0.1.2 | `47d6abc96343de289cc88914ee65e510fab989b624f96bf6a1aa66847826938f` |
| `tests/test_cli.py` | doctor 版本断言 0.1.3 | `49f400a5d9117c43835ab6ba14ccd066bf3246bbcfb87e222335100d23962d7e` |
| `tests/test_web.py` | health 版本断言 0.1.3 | `a21488239a2c23bcd8973270299df0603105770da0284b2fea3e7eeeb563e6db` |

## 证据

- `/help` 实跑 HTTP 200、3,795 bytes；作者区为 `罗之之 · 15071889700`，旧署名 `shiyi` 与旧号 `18384198104` 未出现。
- 原始响应：`docs/SIGNATURE-HELP-0.1.3.html`，SHA-256 `78be1e1d0d91ec0644ad938937b81322a946a0e72fe609a0bf73ec75edfd9114`。
- 11 张截图用 `scripts/capture_ui.py` 在真实本机服务上重拍，已覆盖旧 v0.1.2 页脚；指标 JSON SHA-256 `5b4f5b145d317f2818f2c10e7b1170d4d1eefb80d625881871fa11bda35acd8d`。
- 采集脚本 SHA-256 `243aa6b8834ff757c8a6666a43570c8f08a350b9bd0472d60d258bf9bb85d49a`。
- 390px 视口三张手机截图 `scrollWidth=390`，无页面级横向溢出。

## 说明

- v0.1.2 tag 与 Release 保持不动；v0.1.3 从新提交重新打包。
- 导出样本合同版本仍为 `0.1.2`，既有 `examples/order-sample` 不改字节；本机截图显示 Windows/zlib 包哈希，Linux 样例哈希仍以仓库内 `133f7f...` 为准。
- 未做真实手机键盘、弱网、Safari/Firefox 兼容和真实模型 Key 验收。
