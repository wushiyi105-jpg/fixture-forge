# 订单验收样本 · v0.1.2 真实产物

由 `python -m fixture_forge demo` 同源生成，种子 `20261201`，共 `14` 行：8 条正常、2 条边界、4 条故意无效。

- 包哈希：`133f7fcf2e166f4f83eff6899e5be35f02c6aa00de7ef8f0ef617c97c26da458`
- 字段：`订单验收样本`，7 个字段 / 6 个场景
- 测试目标：验证金额上限、重复订单号和非法日期会被期望捕获。

## 文件

| 文件 | 字节 | SHA-256 |
| --- | ---: | --- |
| `SHA256SUMS.txt` | 240 | `91182eeb72a5eda2e3b26f8efa1597c223799047da5ef36160b8c81f8a3098a9` |
| `expectations.csv` | 624 | `a54af3dd65c6d38cb866770675633acfdbdb00bc9dbcbc6000ac1c54ce52451a` |
| `fixture-pack.zip` | 3459 | `133f7fcf2e166f4f83eff6899e5be35f02c6aa00de7ef8f0ef617c97c26da458` |
| `fixture.csv` | 1263 | `b71981cc49c05f7e4b2ecd8371f5bd978b195b1d344a7b5e73ae005ffcca01eb` |
| `fixture.json` | 9398 | `8fd084a2db08ec8748788b60f6810920a1bb5d28e9920b5a0a4bdfe67f151d4d` |
| `manifest.json` | 1094 | `d44399306d83506ee2b1dd9a423490533b52765a0d570937060258ebf8a4756c` |

## 复现

```bash
uv sync --locked
uv run python -m fixture_forge demo
```

同一份 `data/seed.json` 与当前代码会生成同字节的 `fixture-pack.zip`；`manifest.json` 记录三个内容文件的哈希，包本身不自我引用。

## 预期结果

`expectations.csv` 标记每条场景的期望错误码；正常/边界行应无错误，故意无效行必须只出现声明的错误码。实际错误不匹配时生成器直接失败，不会把包交出去。
