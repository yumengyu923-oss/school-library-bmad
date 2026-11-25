---
title: 'Story 3.3：归还后为队首生成预约保留'
type: 'feature'
created: '2026-11-26'
status: 'in-review'
route: 'dispatch'
review_loop_iteration: 1
baseline_commit: '4b2ff6b4dd0c0727dbb129947aaea45a8c2625ca'
context:
  - '{project-root}/_bmad-output/implementation-artifacts/epic-3-context.md'
  - '{project-root}/_bmad-output/planning-artifacts/project-context.md'
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** 预约目前只是队列；副本归还后会立刻公开可借，后加入者可能抢在队首前借走。

**Approach:** 建立独立预约保留表；归还服务在关闭借阅的同一 `BEGIN IMMEDIATE` 事务中选择 `(created_at, id)` 最小的 queued 预约，改为 held，并为归还副本创建 24 小时有效保留。详情和个人预约页显示保留状态、条码与截止时间。

## Boundaries & Constraints

**Always:** 保留开始和截止为秒级 UTC，截止正好 24 小时后。归还、队首选择、预约转 held 和保留插入同一事务。有效保留定义为 `released_at IS NULL`；部分唯一索引保证每个副本和每条预约最多一个有效保留。详情把有效保留显示为“已保留”且不计入公开可借。非保留学生不能借；管理员不能停用。个人预约页仅向保留学生显示具体条码和截止时间。

**Never:** 不在归还提交后另开事务分配；不按用户名或仅按时间选队首；不允许一个副本多重保留；不提前处理过期、完成保留借阅或取消 held，这些属于 Story 3.4；不泄露保留学生身份。

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| 有 queued 预约归还 | 队列至少一人 | 队首转 held，归还副本保留 24h | 303 |
| 同秒多预约 | created_at 相同 | ID 较小者获得保留 | 稳定顺序 |
| 无队列归还 | 无 queued | 只关闭借阅，副本公开可借 | 303 |
| 非保留人借阅 | 副本有有效保留 | 拒绝，保留不变 | 409 |
| 管理员停用 | 副本有有效保留 | 拒绝停用 | 409 |
| 查看详情 | 有有效保留 | 状态已保留，可借数排除 | 200 |
| 查看我的预约 | 本人 held | 显示条码和 UTC 截止 | 200 |
| 并发归还 | 两副本、多个 queued | 每副本最多一保留，每预约最多一保留 | 无重复 |
| 数据库故障 | 任一步失败 | 全事务回滚 | 安全错误 |

</frozen-after-approval>

## Code Map

- `library_app/schema.sql` — 预约保留表及两个有效唯一部分索引。
- `library_app/services.py` — 扩展归还、借阅与停用服务。
- `library_app/catalog.py` — 详情推导 reserved 状态。
- `library_app/circulation.py`、`reservations.html` — held 条码与截止时间。
- `tests/test_reservation_holds.py` — 覆盖分配、排序、保护与并发。
- `README.md` — 说明保留语义和 Story 3.4 边界。

## Tasks & Acceptance

**Execution:**
- [x] 建立保留表与有效唯一索引。
- [x] 在归还事务中为队首生成 24 小时保留。
- [x] 阻止非保留借阅和管理员停用。
- [x] 更新详情与个人预约展示。
- [x] 自动化覆盖顺序、约束和并发。

**Acceptance Criteria:**
- Given 同书至少一条 queued 预约，when 副本归还，then 同一事务关闭借阅、选择队首、创建 24 小时保留并把预约改为 held。
- Given 多条预约创建时间相同，when 选择队首，then 使用较小预约 ID。
- Given 副本已保留，when 非保留学生借阅或管理员停用，then 拒绝且保留有效。
- Given 学生拥有有效保留，when 打开个人预约页，then 显示馆藏条码和 UTC 截止时间。

## Implementation Notes

- 新增 `reservation_holds`，使用两个 `released_at IS NULL` 部分唯一索引分别约束有效副本保留和有效预约保留。
- `return_loan` 在原有 `BEGIN IMMEDIATE` 内关闭借阅、按 `(created_at, id)` 选择队首、转为 held 并插入精确 24 小时保留；任一步失败由同一异常路径整体回滚。
- 详情页把未释放保留推导为 reserved，个人预约页仅通过当前用户过滤后的记录显示条码和 UTC 截止时间。
- Story 3.3 阶段对保留副本的借阅一律拒绝，包括保留人本人；完成借阅、取消 held 和过期顺延留给 Story 3.4。
- 统一创建预约服务的可借判断，使有效保留副本不再误计为公开可借。

## Spec Change Log

## Review Triage Log

- Iteration 1：检查发现 `_add_hours` 初次插入破坏了 `_loan_times` 函数边界，已在测试前修复，既有 30 天应还规则保持不变。
- Iteration 1：全量测试后人工核对发现 `create_reservation` 的可借查询遗漏有效保留，已增加 `NOT EXISTS reservation_holds` 和对应回归测试。
- Iteration 1：数据库故障触发器验证保留插入失败时，借阅关闭与预约状态转换均回滚；并发双归还验证副本和预约均不重复分配。

## Design Notes

- Story 3.3 只创建保留；即使当前时间超过 `expires_at` 也仍视为有效，直到 Story 3.4 在相关操作开始时统一执行过期清理和顺延。

## Verification

**Commands and results:**

- `uv run pytest -q tests/test_reservation_holds.py` → `14 passed in 6.19s`。
- `uv run pytest -q tests/test_reservation_holds.py tests/test_reservations.py tests/test_returns.py` → `45 passed in 18.02s`。
- `uv run pytest -q` → `202 passed in 69.56s`。
- `git diff --check` → 通过；仅报告 Windows 下的 LF/CRLF 转换提示，无空白错误。
- 当前为自动化与实现审查完成后的 `review` 候选；按项目规则，尚未进行最终人工演示验收，故不标记 `done`。
