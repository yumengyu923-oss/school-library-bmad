---
title: 'Story 2.3：归还自己的馆藏副本'
type: 'feature'
created: '2026-11-25'
status: 'in-review'
route: 'dispatch'
review_loop_iteration: 1
baseline_commit: '664d2597a291333a600190d734daf8963df098e6'
context:
  - '{project-root}/_bmad-output/implementation-artifacts/epic-2-context.md'
  - '{project-root}/_bmad-output/planning-artifacts/project-context.md'
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** 借阅一旦创建就无法结束，副本永久显示已借出，学生也无法释放借阅名额。

**Approach:** 增加学生专用归还 POST 和原子归还服务；服务在 `BEGIN IMMEDIATE` 中重新确认当前用户、借阅归属和 `returned_at IS NULL`，写入可注入的 UTC 归还时间。书目详情只为当前借阅人显示归还入口，成功后副本按现有状态推导自动恢复可借。

## Boundaries & Constraints

**Always:** 当前用户 ID 只来自会话并由服务重新检查学生角色。归还使用新连接和 `BEGIN IMMEDIATE`；归属、有效状态检查和更新位于同一事务。归还时间精确到秒、统一为 UTC 且不得早于借出时间。只有借阅者本人可归还；其他学生得到 403 且看不到借阅人信息。重复归还返回 409，原 `returned_at` 不变。成功以 303 返回所属书目详情。

**Never:** 不允许 GET 归还；不接受表单传入用户、归还时间或副本 ID；不新增状态列或删除借阅记录；不提前实现预约队列分配；不在模板或路由直接更新数据库；不因失败修改借阅、副本或名额。

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| 本人归还有效借阅 | `returned_at IS NULL` | 写入 UTC 归还时间，副本恢复可借 | 303 |
| 重复归还 | `returned_at` 已有值 | 保留原时间，不二次修改 | 409 |
| 归还他人借阅 | 当前用户不是 `loans.user_id` | 数据不变且不泄露他人信息 | 403 |
| 不存在借阅 | ID 无记录或超出 SQLite 范围 | 中文安全 404 | 不显示数据库信息 |
| 匿名或管理员 | 直接请求归还入口 | 匿名登录回跳，管理员 403 | 数据不变 |
| GET 归还 | 对归还 URL 发 GET | 不改变数据库 | 405 |
| 释放名额 | 原有 5 条有效借阅，归还 1 条 | 可再借其他书目 | 后续借阅成功 |
| 写锁超时 | 无法取得写锁 | 不留下部分写入 | 409 |
| 数据库故障 | 非锁 SQLite 异常 | 中文安全 500 | 不泄露异常细节 |

</frozen-after-approval>

## Code Map

- `library_app/services.py` — 实现可注入时间的原子归还服务。
- `library_app/catalog.py` — 详情模型携带内部有效借阅标识与借阅人 ID，用于安全决定归还入口。
- `library_app/routes.py` — 增加学生归还 POST 和安全错误映射。
- `library_app/templates/book_detail.html` — 仅当前借阅人看到归还按钮。
- `tests/test_returns.py` — 覆盖归属、幂等冲突、时间、名额释放和事务。
- `README.md` — 说明归还入口与当前无预约时的可借恢复行为。

## Tasks & Acceptance

**Execution:**
- [x] 实现原子归还服务与 UTC 时间注入。
- [x] 接入归还 POST、404/409/403/500 映射。
- [x] 详情页只为借阅人显示归还入口。
- [x] 自动化覆盖 I/O 矩阵和归还后重新借阅。
- [x] 更新 README 与验证记录。

**Acceptance Criteria:**
- Given 学生拥有有效借阅且当前书目没有预约，when 学生归还，then 同一事务写入归还时间，副本恢复可借。
- Given 借阅已经归还，when 再次归还，then 系统拒绝且原归还时间不改变。
- Given 借阅属于其他学生，when 当前学生尝试归还，then 系统拒绝且不泄露其他学生信息。
- Given 归还后有效借阅低于 5 本，when 再借其他符合条件的副本，then 借阅成功。

## Implementation Notes

- 新增 `return_loan` 服务和 `ReturnReceipt`；归还服务使用新连接与 `BEGIN IMMEDIATE`，重新确认学生角色、借阅归属和有效状态后才写入 `returned_at`。
- 借阅与归还共用 UTC 标准化函数，拒绝无时区测试时间和早于借出时间的归还时间；数据库仍以 `returned_at IS NULL` 作为唯一有效定义。
- 书目详情查询通过有效借阅左联接取得内部 `active_loan_id` 与 `borrower_user_id`；模板只在借阅人等于当前会话用户时输出归还表单，其他用户页面不包含借阅记录 ID。
- 当前无预约时，归还仅关闭借阅记录；启用副本因不再存在有效借阅而自动恢复可借，无需写第二个状态字段。

## Spec Change Log

## Review Triage Log

- 2026-11-25，审查迭代 1：复核归属检查早于重复归还反馈，避免其他学生获取借阅状态；页面仅向本人输出归还 URL，直接伪造 POST 仍由服务拒绝。
- 发现 README 仍写“归还规则将在后续实现”，已改为仅把借阅记录页、管理员筛选和预约留给后续 Story，避免文档与代码不一致。
- 复核显式事务、UTC 注入、重复归还不改时间、写锁冲突、名额释放及幂等初始化，未发现未解决的高、中风险问题。

## Design Notes

- 当前没有预约表，归还只关闭有效借阅；副本是否可借仍由“启用且无有效借阅”推导。Epic 3 将在同一归还事务中加入队首保留分配。
- 详情模型中的借阅人 ID 仅用于服务端模板比较，不输出到 HTML；非本人只看到“已借出”。

## Verification

**Commands and results:**
- `uv run pytest tests/test_returns.py -q` — passed: `15 passed in 5.80s`；归属、权限、时间、重复归还、锁冲突、名额释放和详情入口全部通过。
- `uv run pytest -q` — passed: `139 passed in 43.45s`；全部现有回归测试通过。
- `git diff --check` — passed: 故事差异无空白错误。
