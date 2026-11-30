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

