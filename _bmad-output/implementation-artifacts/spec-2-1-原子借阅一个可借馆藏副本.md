---
title: 'Story 2.1：原子借阅一个可借馆藏副本'
type: 'feature'
created: '2026-11-24'
status: 'in-review'
route: 'dispatch'
review_loop_iteration: 1
baseline_commit: 'e4350f4e9b72549c59912bfd4a49622ccfa3a19d'
context:
  - '{project-root}/_bmad-output/implementation-artifacts/epic-2-context.md'
  - '{project-root}/_bmad-output/planning-artifacts/project-context.md'
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** 启用馆藏副本目前始终显示“可借”，系统没有借阅记录、应还日期或并发保护；多个学生同时操作时无法证明只有一个成功。

**Approach:** 建立借阅记录和有效借阅唯一部分索引，由学生专用 POST 入口调用原子借阅服务；服务在 `BEGIN IMMEDIATE` 中重新检查用户、副本和有效借阅，写入可注入的 UTC 借出/应还时间，并让详情页依据数据库记录显示“已借出”。

## Boundaries & Constraints

**Always:** 会话只提供当前用户 ID，服务端重新确认用户存在且角色为学生。借阅使用新的数据库连接执行 `BEGIN IMMEDIATE`；副本检查和借阅插入位于同一事务。借阅成功记录精确到秒的 UTC `borrowed_at` 和 30 天后的 `due_at`。有效借阅定义只能是 `returned_at IS NULL`，数据库唯一部分索引保证每个副本最多一条有效借阅。锁超时和竞争冲突返回安全 409，其他 SQLite 故障返回安全 500。成功后以 303 回到书目详情。

**Never:** 不相信表单中的用户 ID、可借状态或应还日期；不允许 GET 借阅；不在路由/模板写状态变更 SQL；不提前实现 5 本上限、同书限制、归还、借阅列表或预约保留；不新增 `loan.status`；不泄露当前借阅人身份、SQL、路径或堆栈。

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| 借阅可借副本 | 学生、副本启用且无有效借阅 | 创建一条有效借阅，应还时间为 30 天后，详情显示已借出 | 303 重定向 |
| 副本已借出 | 存在 `returned_at IS NULL` 借阅 | 不创建第二条记录 | 409 |
| 副本已停用 | `is_active = 0` | 不创建借阅 | 409 |
| 不存在副本 | ID 无记录或超出 SQLite 范围 | 中文安全 404 | 不显示数据库信息 |
| 非学生调用 | 匿名、管理员或伪造用户身份 | 匿名登录回跳；管理员 403；服务拒绝非学生 ID | 数据库不变 |
| GET 借阅 | 对借阅 URL 发 GET | 不改变数据库 | 405 |
| 管理员停用已借副本 | 有有效借阅时直接 POST 停用 | 拒绝停用，副本仍启用 | 409 |
| 20 连接竞争 | 20 个独立连接同时借同一副本 | 恰好 1 成功、19 冲突且仅 1 条有效借阅 | NFR-1 |
| 写锁超时 | 无法在 `busy_timeout` 内取得写锁 | 不留下部分写入 | 409 |
| 其他数据库故障 | 查询或写入抛出非锁 SQLite 异常 | 中文安全 500 | 不泄露异常细节 |

</frozen-after-approval>

## Code Map

- `library_app/schema.sql` — 建立借阅表、时间约束和有效借阅唯一部分索引。
- `library_app/services.py` — 实现可注入时间的原子借阅服务，并扩展副本停用保护。
- `library_app/auth.py` — 增加学生角色装饰器。
- `library_app/routes.py` — 增加学生借阅 POST，只映射身份、领域结果和响应。
- `library_app/catalog.py` — 详情读取有效借阅并映射“可借/已借出/已停用”。
- `library_app/templates/book_detail.html`、错误模板 — 显示学生借阅入口和安全冲突反馈。
- `tests/test_borrowing.py` — 覆盖完整矩阵、UTC 时间、事务和 20 连接并发。
- `README.md` — 说明借阅入口、30 天期限和当前故事边界。

## Tasks & Acceptance

**Execution:**
- [x] 建立 `loans` 模式和唯一部分索引。
- [x] 实现原子借阅服务、锁冲突映射及停用保护。
- [x] 接入学生权限、借阅 POST 和详情状态/入口。
- [x] 自动化覆盖 I/O 矩阵及 20 连接并发证据。
- [x] 更新 README 和 Story 验证记录。

**Acceptance Criteria:**
- Given 学生借阅启用且未被借出的副本，when 原子事务提交，then 只创建一条 `returned_at IS NULL` 的借阅、应还日期为借出后 30 天且详情显示已借出。
- Given 已借出或停用副本，when 学生直接或并发提交借阅，then 系统拒绝且不创建第二条有效借阅。
- Given 20 个独立连接竞争同一副本，when 全部调用结束，then 恰好一个成功、十九个领域冲突且数据库恰好一条有效借阅。
- Given 副本存在有效借阅，when 管理员直接请求停用，then 服务端拒绝并保持副本启用。

## Implementation Notes

- 新增 `loans` 表和 `uq_loans_active_copy` 部分唯一索引；有效借阅完全由 `returned_at IS NULL` 定义，没有增加重复状态字段。
- `borrow_copy` 使用新连接与 `BEGIN IMMEDIATE`，在同一事务中重新读取用户角色、副本启用状态和有效借阅，再写入精确到秒的 UTC 借出时间与 30 天后应还时间。
- SQLite `BUSY/LOCKED` 扩展错误码转换为可重试领域冲突；有效借阅唯一约束竞争转换为统一“当前不可借”，其他数据库错误仍由安全 500 处理。
- 详情页通过有效借阅记录推导“已借出”并从可借数量排除；学生只能对可借副本发 POST，管理员不显示借阅入口。
- Story 1.6 的停用服务已在同一显式事务内增加有效借阅检查，直接伪造 POST 也无法停用已借副本。

## Spec Change Log

## Review Triage Log

- 2026-11-25，审查迭代 1：全量回归发现新的通用 403 文案覆盖了 Story 1.2 固定的管理员提示；已让 `admin_required` 与 `student_required` 分别传递中文权限原因，并由统一 403 模板安全呈现。
- 首轮身份泄露测试错误地把当前会话用户名当成泄露；已改为由第二个学生持有借阅，再验证冲突页面不出现对方用户名或借阅人信息。
- 复核路由不接受用户 ID、事务覆盖检查与写入、唯一部分索引兜底、UTC 时间可注入、GET 不写状态、锁超时映射和 20 个独立连接测试，未发现未解决的高、中风险问题。

## Design Notes

- Story 2.1 只建立“每副本最多一条有效借阅”；5 本上限和同一书目限制属于 Story 2.2，不能提前写死在当前验收中。
- Epic 3 建立预约保留后，必须在同一借阅事务内先处理过期保留并检查当前保留人；当前无预约表，不生成虚假占位字段。

## Verification

**Commands and results:**
- `uv run pytest tests/test_borrowing.py -q` — passed: `18 passed in 6.76s`；原子借阅、UTC 时间、权限、不可借冲突、停用保护、锁超时和 20 连接竞争全部通过。
- `uv run pytest tests/test_admin_auth.py tests/test_borrowing.py -q` — passed: `24 passed in 8.41s`；权限文案回归与借阅定向用例共同通过。
- `uv run pytest -q` — passed: `118 passed in 35.81s`；全部现有回归测试通过。
- `git diff --check` — passed: 故事差异无空白错误。
