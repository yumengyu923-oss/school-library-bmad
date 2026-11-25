---
title: 'Story 3.2：查看并取消自己的预约'
type: 'feature'
created: '2026-11-26'
status: 'in-review'
route: 'dispatch'
review_loop_iteration: 1
baseline_commit: 'a0b9d7c70b5bacc7e7c37fa9dc8b69e6f00ccbaf'
context:
  - '{project-root}/_bmad-output/implementation-artifacts/epic-3-context.md'
  - '{project-root}/_bmad-output/planning-artifacts/project-context.md'
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** 学生预约后只能看到一次成功提示，无法再次确认书目、创建时间或当前排队位置，也不能退出不再需要的队列。

**Approach:** 增加“我的预约”只读投影，按当前会话用户列出有效预约并动态计算 queued 位置；增加 queued 预约的本人取消 POST，在显式事务内把状态改为 `cancelled`，后续位置自然连续更新。

## Boundaries & Constraints

**Always:** 列表和取消只使用当前会话用户 ID。queued 位置按同书 `created_at ASC, id ASC` 动态计算。取消使用新连接与 `BEGIN IMMEDIATE`，重新检查学生角色、预约归属和 queued 状态，同时更新 `status` 与 `updated_at`。其他学生不能看到或取消该预约。成功后 303 回到“我的预约”。

**Never:** 不接受客户端用户 ID、状态或取消时间；不删除预约历史；不允许 GET 取消；不在当前 Story 取消 held 预约或分配/顺延保留；不显示其他排队学生身份；不保存位置数字。

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| 查看 queued | 本人有排队预约 | 显示书目、创建时间和动态位置 | 200 |
| 取消 queued | 本人有效排队预约 | 状态改 cancelled，后续位置连续 | 303 |
| 取消他人预约 | 非预约所有者 | 数据不变且不泄露详情 | 403 |
| 重复取消/非 queued | 状态已非 queued | 数据不变 | 409 |
| 不存在预约 | ID 无记录或超出范围 | 中文安全 404 | 不泄露数据库信息 |
| 空列表 | 本人无有效预约 | 明确中文空状态 | 200 |
| 伪造 user_id | URL 添加其他用户参数 | 忽略，只查询当前用户 | 200 |
| 匿名或管理员 | 请求列表或取消 | 匿名登录回跳，管理员 403 | 不返回记录 |
| GET 取消 | 对取消 URL 发 GET | 不改变数据库 | 405 |
| 锁/数据库故障 | 写锁或非锁 SQLite 异常 | 409 或安全 500 | 无部分写入 |

</frozen-after-approval>

## Code Map

- `library_app/circulation.py` — 个人有效预约投影和动态队列位置。
- `library_app/services.py` — 原子取消 queued 预约。
- `library_app/routes.py` — 学生列表 GET、取消 POST 和错误映射。
- `library_app/templates/reservations.html`、`base.html` — 预约导航、列表、取消与空状态。
- `tests/test_personal_reservations.py` — 覆盖位置更新、所有权、终态和隐私。
- `README.md` — 说明查看与取消入口。

## Tasks & Acceptance

**Execution:**
- [x] 建立个人有效预约只读投影与动态位置。
- [x] 实现 queued 预约本人取消事务。
- [x] 接入列表、导航和取消 POST。
- [x] 自动化覆盖位置连续更新、隐私和故障。
- [x] 更新 README 与验证记录。

**Acceptance Criteria:**
- Given 学生存在 queued 预约，when 打开个人预约页，then 显示书目、创建时间和按 `created_at ASC, id ASC` 计算的位置。
- Given 学生取消自己的 queued 预约，when 事务提交，then 状态变 cancelled，后续队列位置连续更新。
- Given 学生尝试取消其他学生预约，when 服务处理，then 拒绝且不泄露预约详情。

## Implementation Notes

- `circulation.py` 通过相关子查询为当前用户的 queued 预约动态计算位置；取消或状态变化后无需批量更新其他记录。
- `cancel_reservation` 使用新连接和 `BEGIN IMMEDIATE`，重新检查学生角色、所有权、queued 状态和取消时间，再把状态改为 `cancelled` 并更新 UTC `updated_at`。
- “我的预约”只查询 `g.user['id']` 的 queued/held 记录；URL 中伪造 `user_id` 被忽略，其他学生的预约 ID 和身份不会进入页面。
- queued 预约显示取消 POST；held 当前显示只读且不可由该服务取消，为 Story 3.4 的保留顺延留出明确边界。

## Spec Change Log

## Review Triage Log

- 2026-11-26，审查迭代 1：首轮隐私测试错误地用单个数字预约 ID 搜索整页，已改为检查完整 `data-reservation-id` 和取消 URL，避免假阳性。
- 增加取消时间不得早于创建时间的校验与回滚测试；增加 held 预约不能被 queued-only 服务取消的独立测试。
- 复核队列位置动态更新、所有权检查、终态不可重复取消、GET 不写状态、锁冲突和安全 500，未发现未解决的高、中风险问题。

## Design Notes

- 当前列表结构预留 held 显示，但 Story 3.3 建立 `reservation_holds` 后才提供条码和截止时间；Story 3.4 才允许取消 held 并顺延。

## Verification

**Commands and results:**
- `uv run pytest tests/test_personal_reservations.py -q` — passed: `15 passed in 5.89s`；位置、取消、所有权、时间、held 边界、权限和故障全部通过。
- `uv run pytest -q` — passed: `188 passed in 61.52s`；全部现有回归测试通过。
- `git diff --check` — passed: 故事差异无空白错误。
