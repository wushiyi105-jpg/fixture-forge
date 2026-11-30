# 真实产物

`order-sample/` 由当前 `fixture_forge.domain.generate` 生成，不是手工拼的静态文件：

- 种子 `20261201`
- 14 行：8 正常 / 2 边界 / 4 故意无效
- 六件套：CSV、JSON、期望表、manifest、SHA256SUMS、ZIP
- 包哈希：`133f7fcf2e166f4f83eff6899e5be35f02c6aa00de7ef8f0ef617c97c26da458`

复现：

```bash
uv sync --locked
uv run python -m fixture_forge demo
```

`tests/test_examples.py` 会把仓库里的文件与当前生成器逐字节比对，防止样例漂移。
