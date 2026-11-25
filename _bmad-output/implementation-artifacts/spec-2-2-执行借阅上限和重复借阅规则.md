---
title: 'Story 2.2：执行借阅上限和重复借阅规则'
type: 'feature'
created: '2026-11-25'
status: 'in-review'
route: 'dispatch'
review_loop_iteration: 1
baseline_commit: '0a1b29f652723e31641918bb4c0a9645a13f151c'
context:
  - '{project-root}/_bmad-output/implementation-artifacts/epic-2-context.md'
  - '{project-root}/_bmad-output/planning-artifacts/project-context.md'
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** Story 2.1 只保证同一实体副本不被重复借出；学生目前仍可持有超过 5 本，或同时借阅同一书目的多个副本。

**Approach:** 扩展现有 `borrow_copy` 事务，在插入前按 `returned_at IS NULL` 统计当前学生有效借阅，并通过 `loans → copies` 检查目标书目是否已被该学生借阅；继续依赖 `BEGIN IMMEDIATE` 串行化同一数据库内的并发资格判断。

## Boundaries & Constraints

**Always:** 借阅上限为 5 条有效借阅；有效定义仍只有 `returned_at IS NULL`。同书限制按 `copies.book_id` 判断，不按题名、ISBN 或副本条码猜测。资格检查与插入必须在 Story 2.1 的同一个 `BEGIN IMMEDIATE` 事务内，不能在路由或事务前预查。达到上限和重复书目均返回明确但不泄露其他借阅详情的 409。并发争夺最后名额时，事务顺序执行检查，最终有效借阅不得超过 5。

**Never:** 不新增 `loan.status`、冗余 `loans.book_id` 或进程内互斥锁；不把页面按钮隐藏当作规则执行；不提前实现归还或借阅列表；不改变每副本有效借阅唯一索引；不把失败尝试写入数据库。

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| 少于 5 本且未借同书 | 学生有 0～4 条其他书目有效借阅 | 按 Story 2.1 创建借阅 | 303 |
| 已有 5 本 | 目标为其他书目且副本可借 | 拒绝，不创建第 6 条 | 409，提示达到上限 |
| 已借同一书目 | 目标是同书另一可借副本 | 拒绝，不创建重复书目借阅 | 409，提示同书限制 |
| 历史借阅不计数 | 同书或其他书目的记录 `returned_at` 非空 | 不计入上限或重复限制 | 可正常借阅 |
| 恰有 4 本并发两个请求 | 两个不同书目的可借副本同时请求 | 最多一个成功，最终恰好 5 条 | 一个 303、一个 409 |
| 规则失败回滚 | 任一资格检查失败 | 目标副本和既有借阅均不变 | 无部分写入 |

</frozen-after-approval>

## Code Map

- `library_app/services.py` — 在现有原子借阅事务内增加上限与同书查询。
- `library_app/schema.sql` — 增加有效用户借阅查询索引，不改变状态模型。
- `tests/test_borrowing_rules.py` — 覆盖规则、历史记录和最后名额并发。
- `README.md` — 更新当前已实现的借阅规则。

## Tasks & Acceptance

**Execution:**
- [x] 在 `borrow_copy` 事务中增加 5 本上限检查。
- [x] 按目标 `book_id` 增加同书有效借阅检查。
- [x] 增加有效用户借阅查询索引。
- [x] 自动化覆盖规则和两个独立连接争夺最后名额。
- [x] 更新 README 与验证记录。

**Acceptance Criteria:**
- Given 学生已有 5 条有效借阅，when 借阅另一可借书目，then 系统拒绝且有效借阅仍为 5 条。
- Given 学生已借目标书目的一个副本，when 借同书另一副本，then 系统拒绝且不创建第二条有效借阅。
- Given 学生少于 5 本且未借目标书目，when 目标副本可借，then 借阅按 Story 2.1 成功。
- Given 学生已有 4 条有效借阅且两个请求并发使用最后名额，when 两个事务完成，then 最多一个成功且有效借阅不超过 5。

## Implementation Notes

- `borrow_copy` 在验证目标副本可借之后，通过 `loans → copies` 联接检查当前学生是否已有目标 `book_id` 的有效借阅，再统计其全部有效借阅数量。
- 同书和 5 本上限检查与最终插入保持在 Story 2.1 的同一个 `BEGIN IMMEDIATE` 事务中；第二个并发写事务只能在第一个提交后重新读取数量。
- 新增 `idx_loans_user_active (user_id, copy_id) WHERE returned_at IS NULL`，同时服务同书联接和有效数量查询；没有增加冗余 `book_id` 或新的状态列。
- 历史记录只要 `returned_at` 非空就不参与两项限制，保持与 CTX-04 的有效借阅定义一致。

## Spec Change Log

## Review Triage Log

- 2026-11-25，审查迭代 1：核对规则执行顺序、事务边界、历史记录排除和并发最后名额场景；未发现未解决的高、中风险问题。
- 明确否决在路由预查数量、添加进程互斥锁或向 `loans` 冗余 `book_id`；现有实现继续以数据库写事务串行化资格检查。
- 两连接并发用例得到 1 成功、1 上限冲突，最终有效借阅恰好 5 条；失败目标没有任何借阅记录。

## Design Notes

- SQLite 的 `BEGIN IMMEDIATE` 在写事务开始时取得保留写锁；两个请求不能同时基于相同的“当前 4 本”快照完成插入，因此不需要不可靠的进程锁。
- 同书规则必须通过 `copies.book_id` 联接判断；`loans` 继续只引用实体 `copy_id`，遵守 ADR-003。

## Verification

**Commands and results:**
- `uv run pytest tests/test_borrowing_rules.py -q` — passed: `6 passed in 1.55s`；上限、同书限制、历史排除、索引和最后名额并发全部通过。
- `uv run pytest -q` — passed: `124 passed in 37.56s`；全部现有回归测试通过。
- `git diff --check` — passed: 故事差异无空白错误。
