# 变更记录

## 0.1.11 · 2026-12-04

- D2：`claim_attempt` 增加显式执行者 owner，执行者身份只来自本次执行令牌，不再从数据库快照的 `lease_owner` 继承；活跃租约下第二执行者直接冲突，过期才可接管。
- 执行者令牌不写入持久化 payload；paused/cancelled 清租约；`save_task` 用同一令牌做运行态回写门禁；`drive` 不再用进程内锁串行化租约判定。
- 新增 `tests/test_lease_owner.py`：A 持租约时 B 重载后零推进、到期接管与旧 owner 回写拒绝、失败/取消释放、attempts 预算。远端 CI 结果见本 tag JUnit。

## 0.1.7 · 2026-12-03

- R3 并发补证：两条独立 SQLite 连接以同一 revision 同时保存复核备忘录，只一条成功，另一条返回可恢复冲突；数据库保留成功内容。仅测试与证据变更，业务代码不变。
- 版本 0.1.7。

# 变更记录

## 0.1.10 · 2026-12-03

- D1 任务页暂停/失败表单改为提交 `/resume`，advance 在暂停态先做恢复状态转换，按钮不再静默无效。
- D2 模型调用前抢占改为带 owner 的租约 CAS：未到期租约拒绝第二个执行者，过期租约才可接管；只有持有者能续租或写运行态结果。
- D3 `/reconfirm` 绑定页面配置指纹并展示旧/新目的地与模型；页面打开后配置再变返回 409，不再自动采用最新配置。
- D4 复核结果 ID 改为由 task_id 决定的稳定值，column-map 完成态补写引用且保存幂等。
- D5 任务页截图改为同提交 uvicorn 真实路由 + SQLite 持久化任务 + Playwright 实际访问，记录 URL、任务 ID 与动作状态。
- 版本 0.1.10。## 0.1.9 · 2026-12-03

- C1 重放检查点新增工具名、规范化参数和源版本绑定；复用前逐项比对，参数不一致直接拒绝，避免跨任务或改参后误用旧结果。
- C10 完成态与固定结果 ID 按同一顺序落库；config-map 增加“结果已写、引用未写”恢复路径，任务页可补引用且不重跑模型；取消任务不再被复核入口自动改回运行。
- 回归覆盖重放元数据、暂停后真实 `/resume` 端点和完成态补引用；版本 0.1.9。

## 0.1.8 · 2026-12-03

- 按 Codex C1–C10 复验整改：工具执行改为显式注入，避免并发任务串线；模型调用前在数据库抢占执行权并预留 attempt，失败调用也计入 8 次预算；恢复、取消、配置指纹和确认页过期校验补齐。
- 复核完成时先落结果再写完成态，任务 ID 派生固定结果 ID，重复恢复不会重复生成复核单；任务页恢复真实产品用语和返回路由，补 1280/768/390/360 截图。
- 版本 0.1.8。

## 0.1.6 · 2026-12-03

- 按 R2 增加可恢复的 AI 复核任务：每次模型/工具调用成功即写 `records`（kind=`fixture-task`）检查点；进程退出或请求中断后从第一个未完成调用继续，已完成的工具步骤不重复执行。
- 任务支持暂停恢复、取消、幂等键（模板 id + 修订号）、并发 `version` 条件写、8 次模型调用/15 分钟预算；模板修订变化停在 `stale`，目的地/模型/Key 指纹变化停在 `config_changed`。
- 按 R3 把 `update_review` 改为带 revision 条件的原子 UPDATE，并发保存只允许一个写入者成功，冲突方拿到最新 revision。
- 按 R5 新增「同一决策器因 observation 改变下一步」的行为测试；按 R7 规划轨迹严格限制在 5 步内。
- 按 R8 在确认页和任务页显示本次请求目的地主机与模型名。
- 版本 `0.1.5 → 0.1.6`。

## 0.1.5 · 2026-12-03

- 新增 AI 样本规格复核台：规划（受限只读工具、最多 5 步）、判断（pydantic 校验 + 领域风险下限 + 引用白名单）、解释（领域统计作为首条解释点，模型不改数字）、生成（可编辑备忘录 + revision 乐观锁 + 409 回填 + Markdown 导出）。
- 四工具 `schema_context`/`pending_gaps`/`field_context`/`coverage_basis`；风险下限：关键字段（唯一/邮箱/日期/枚举/数值）未覆盖至少 high，仅有普通字段未覆盖至少 medium。
- 复核记录复用旧 `records` 表（kind=`fixture-review`）；新增 `ai_review.py`、四阶段提示词、本地桩、Playwright 采集脚本与 `test_ai_review.py`。
- 版本 `0.1.4 → 0.1.5`；测试 33 passed，coverage 79.55%，mypy 21 源文件 0 问题。
- 导出样本合同版本仍为 `0.1.2`；tag/Release/证据 ZIP 并入最终批量交付，本轮不打 tag。

## 0.1.4 · 2026-12-02

- 包级 mypy 进 CI：`uv run mypy fixture_forge` 作为独立 step，20 个源文件 0 问题。
- 修 18 个 mypy 类型错误：`PRODUCT` 显式 `dict[str, Any]`、`Decimal.as_tuple().exponent` 收窄为 `int`、生成器小数分支变量分离、`seen` 显式标注。
- 设置页 `POST /app/settings` 303 到 `?saved=1`，页面显示 `role="status"` 的「设置已保存。」；去掉查询串刷新后提示消失，显示名与单位保留。
- 新增 `test_settings_save_banner_and_refresh`，测试 29 → 30，coverage 77.50%。
- 补 1280/768/390/360 设置页保存/刷新截图与工作台 768/360 截图，全部检查 `scrollWidth <= innerWidth`。
- 导出样本合同版本仍为 `0.1.2`，既有六件套字节不变；v0.1.3 tag 与 Release 保持不动。

## 0.1.3 · 2026-12-01

- 署名补丁：按 `signature-map.md` 将作者从 `shiyi` 修正为 `罗之之`，补充联系方式 `15071889700`。
- 同步 `README.md`、帮助页、页脚、`PRODUCT` 配置、`pyproject.toml` 作者、`uv.lock` 和页面/CLI 版本断言。
- 导出样本合同版本仍为 `0.1.2`，避免改动既有样例包字节；业务逻辑、数据库迁移和六件套格式未变。
- v0.1.2 tag 与 Release 保持不动，v0.1.3 用新提交重新打包。

## 0.1.2 · 2026-12-01（已发布）

- 领域层重做为字段合同 + 场景合同：CSV/JSON 字段解析、9 种字段类型、min/max/enum/unique/nullable 校验、9 种边界场景。
- 生成器改为固定种子确定性生成：正常 `N-xx`、边界/无效 `B-xx`，每行带 `expected_code` / `actual_codes` / `row_status`。
- 生成后强制核对：正常/边界必须零错误；故意无效必须只出现声明错误码，否则整包失败。
- 六件套真实产物：`fixture.csv`、`fixture.json`、`expectations.csv`、`manifest.json`、`SHA256SUMS.txt`、`fixture-pack.zip`；ZIP 固定时间戳，同一 zlib 构建内同内容同字节。
- 加入 `.gitattributes` 固定示例文本行尾；ZIP 外层 deflate 容器可能随 zlib 版本不同，测试核对包内成员内容，示例固定哈希保留 Linux 生成值。
- Web 重做为完整工作台：落地页、`/app` 双栏编辑/预检、模板库、运行历史、运行详情、六类下载、旧记录 307 兼容。
- 新增 409 revision 冲突页、404 页；冲突不写库，并保留刚提交内容。
- SQLite 新表 `fixture_schemas` / `fixture_scenarios` / `fixture_runs`；Alembic `0002_fixture_workbench.py` 支持空库 `0001 -> 0002`。
- CLI 增加 `web` / `demo` / `seed` / `doctor`；`demo` 输出预检表、包哈希和真实包。
- 测试从旧 `reconcile` 用例切换到 `test_schema` / `test_generate` / `test_service` / `test_web` / `test_ai` / `test_cli`；当前 29 passed。
- 新增 `examples/order-sample/` 真实六件套、11 张 Playwright 截图、`docs/PAGES.md` / `docs/UI-EVIDENCE.md` / `docs/RELEASE_NOTES.md`。
- CI 工作流准备迁移、pytest + coverage、JUnit；新增 `Dockerfile` 与 GHCR release 工作流。
- 删除旧 `tests/test_domain.py`（仍指向已移除的 `reconcile.run`）。
- master 与 tag `v0.1.2` 的 CI 均通过；tag CI `46561878827` 为 29/29、coverage 77.12%。GitHub Release 已创建，GHCR `v0.1.2` 已推送。

## 0.1.1 · 2026-11-29

- 新增独立模型设置页 `/app/settings/ai`：OpenAI 兼容 Base URL、模型名、Key；Key 以 Fernet 密文本机保存，页面只显示末四位。
- 保存配置不请求模型；测试连接才发一次最小请求，失败码进页面。
- AI 助手改为真实模型适配器：只提出字段候选，每条标「待确认」；无模型/超时/JSON 错误保留原文，不再用本地规则假装 AI。
- 工作台顶部显示最近处理摘要，并加入「让 AI 帮我填」入口。
- CI 使用 `set -o pipefail`，pytest 失败码不被 `tee` 吞掉；同提交 JUnit 写入 job summary 和公开日志。
- 边界：真实模型连接与真实用户试用仍需用户用自己的 Key/真实任务验证；不以开发者 Key 代验。

## 0.1.0 · 2026-11-28

- 首个可运行版本：样本工坊主流程、Web 工作台、CLI、SQLite 持久化与导出。
- 样例：6 行。
