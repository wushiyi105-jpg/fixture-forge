# 交接：任务表与交付清单回写

当前云主机 `vm` 看不到以下两个 Windows 路径，因此**没有回写**：

- `D:\agent-portfolio\TASKS.md`
- `C:\Users\罗盛斓\Doubao\chats\2026-11-24\new-chat-1\24个英文项目-交付清单.md`

不要把本文件当作任务表已经更新。以下内容只是给能访问 Windows 的会话复制用的准确状态。

## 建议写回 `TASKS.md` 的 fixture-forge 行

```text
fixture-forge｜v0.1.2 本地 commit 完成：完整工作台、六件套真实产物、11 张 UI/409/404 证据、examples；本地 29 passed、ruff 通过、Alembic 空库 0001→0002、coverage 77.11%、wheel/sdist 构建通过。未 push/tag/Release/GHCR；当前环境无 GitHub 凭据，不能标已发布或可复验。
```

## 建议写回交付清单的 fixture-forge 行

```text
fixture-forge｜v0.1.2 工作副本：本地测试/静态检查/迁移/UI 证据完成；远端 CI 与 Release 未发生（无凭据）｜待推送后复核
```

## 当前剩余

- `fixture-forge`：本地 commit 已创建；push / tag `v0.1.2` / GitHub Release / GHCR 未执行。
- `config-map`：尚未开始。
- 发布步骤见 `docs/RELEASE_NOTES.md`；本地证据见 `README.md`、`docs/UI-EVIDENCE.md`、`examples/order-sample/`。
- 当前环境没有 `D:` 盘，也没有 GitHub 登录态；在 Windows 恢复后先核对本地 `D:\agent-portfolio\_new24\fixture-forge` 与云主机工作副本的差异，不要直接覆盖。
