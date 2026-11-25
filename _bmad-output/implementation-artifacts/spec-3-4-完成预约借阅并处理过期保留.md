---
title: 'Story 3.4：完成预约借阅并处理过期保留'
type: 'feature'
created: '2026-11-26'
status: 'in-review'
route: 'dispatch'
review_loop_iteration: 1
baseline_commit: 'dfe5b7c'
context:
  - '{project-root}/_bmad-output/implementation-artifacts/epic-3-context.md'
  - '{project-root}/_bmad-output/planning-artifacts/project-context.md'
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** 已分配的保留目前无法由保留学生完成借阅，也不会在 24 小时后释放或顺延，可能永久占用副本。

**Approach:** 抽取事务内的过期清理与同副本顺延函数；在相关预约/借阅入口先清理。有效期内由保留学生完成借阅时，同一事务创建借阅、将预约改为 completed 并释放保留；取消 held 时同副本顺延给队首。

## Boundaries & Constraints

**Always:** `now < expires_at` 才是尚未过期，边界 `now == expires_at` 已过期。过期预约改为 expired、原保留写入 released_at，再按 `(created_at, id)` 为同书下一条 queued 预约建立从处理时刻起 24 小时的保留。保留借阅仍执行角色、5 本上限、同书借阅和副本启用规则。状态、保留和借阅写入处于同一 `BEGIN IMMEDIATE` 事务。

**Never:** 不使用后台任务或真实等待；不延长旧保留；不让非保留学生借被保留副本；不因资格检查失败释放尚未到期的保留；不删除预约或保留历史；不泄露其他学生身份。

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| 保留人按期借阅 | `now < expires_at` 且资格有效 | loan 创建、预约 completed、保留 released | 303 |
| 非保留人借阅 | 有未过期有效保留 | 拒绝，保留不变 | 409 |
| 正好截止时刻 | `now == expires_at` | 原预约 expired，先顺延或公开可借 | 稳定边界 |
| 过期且有人排队 | 至少一条 queued | 同一副本顺延 24h | 原子事务 |
| 过期且无人排队 | 无 queued | 副本恢复公开可借 | 200/303 |
| 取消 held | 本人、未过期 | cancelled，释放并顺延同一副本 | 303 |
| 保留人达到上限 | 5 条有效借阅 | 拒绝，保留仍有效 | 409 |
| 并发使用同一保留 | 两个借阅请求 | 恰好一个成功 | 另一个 409 |

</frozen-after-approval>

## Code Map

- `library_app/services.py` — 过期清理/顺延、保留借阅、held 取消以及相关写入口。
- `library_app/routes.py` — 详情和个人预约读取前触发按需清理。
- `library_app/templates/reservations.html` — held 预约提供取消操作。
- `tests/test_reservation_completion.py` — 有效期、边界、顺延、资格和并发。
- `README.md` — 完整预约生命周期说明。

## Tasks & Acceptance

**Execution:**
- [x] 抽取事务内过期清理与稳定顺延。
- [x] 完成保留人借阅并关闭预约保留。
- [x] 支持 held 取消和同副本顺延。
- [x] 将清理接入相关预约/借阅读写入口。
- [x] 自动化覆盖时间边界、资格失败和并发。

**Acceptance Criteria:**
- Given 学生拥有尚未过期的保留且满足资格，when 借对应副本，then 同一事务创建借阅、预约 completed、保留 released。
- Given 保留到期且有 queued，when 相关操作开始，then 原预约 expired 且同副本按稳定队首顺延 24 小时。
- Given 保留到期且无 queued，when 清理完成，then 副本公开可借。
- Given 学生取消自己的 held 且有人排队，when 提交，then 当前预约 cancelled 且同副本顺延。
- Given 保留人达到 5 本上限，when 借阅，then 409 且尚未到期保留不变。
- Given 两个请求并发使用同一保留，when 完成，then 仅一条新借阅。

## Implementation Notes

- `_process_expired_holds` 在调用方的 `BEGIN IMMEDIATE` 内按 `expires_at, id` 处理到期保留，并复用 `_assign_next_reservation` 按 `(created_at, id)` 把同一副本顺延 24 小时。
- `borrow_copy` 在资格检查前清理同书过期保留；有效保留只允许所属学生借阅对应副本，成功后同一事务写入 loan、completed 预约和 released 保留。
- 学生若已有同书指定保留，不能改借另一公开副本，避免留下仍占用资源的孤立保留；5 本上限和同书借阅失败均保留尚未到期资格。
- `cancel_reservation` 现支持 queued 和 held；取消 held 时释放旧保留并把原副本稳定顺延。详情页和个人预约页读取前按需清理，保留人可见借阅操作，held 可见取消操作。
- 领域冲突发生在按需清理之后时，提交已经完成的维护状态再返回 409；数据库异常仍整体回滚，避免过期清理被业务拒绝反复撤销。

## Spec Change Log

## Review Triage Log

- Iteration 1：旧 Story 3.3 测试仍假设保留人不可借，已按 Story 3.4 的合法状态迁移为“仅非保留人受阻”，保留人完成路径由新测试覆盖。
- Iteration 1：时间注入可早于 `held_at`，最初会触发数据库检查约束；已增加服务层倒序时间校验，错误不再泄露数据库细节。
- Iteration 1：精确截止时刻测试发现“清理后 409”被通用回滚撤销；已将维护写入与主体操作拒绝区分，确保 `now == expires_at` 时 expired/顺延落库。
- Iteration 1：补充并发取消与归还验证，事务先后顺序不影响队列前两人各获得一个不同副本，且无重复有效保留。

## Design Notes

- 清理采用按需事务，不引入后台调度或通知，符合 ADR-007 与第一版范围。

## Verification

**Commands and results:**

- `uv run pytest -q tests/test_reservation_completion.py` → `15 passed in 6.37s`。
- `uv run pytest -q tests/test_reservation_completion.py tests/test_reservation_holds.py` → `28 passed in 12.04s`。
- `uv run pytest -q` → `216 passed in 75.75s`。
- `git diff --check` → 通过；仅有 Windows LF/CRLF 转换提示，无空白错误。
- 当前为实现和自动化审查后的 `review` 候选；尚未进行最终人工演示验收，因此不标记 `done`。
