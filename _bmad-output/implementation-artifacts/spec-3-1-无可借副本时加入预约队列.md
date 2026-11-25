---
title: 'Story 3.1：无可借副本时加入预约队列'
type: 'feature'
created: '2026-11-25'
status: 'in-review'
route: 'dispatch'
review_loop_iteration: 1
baseline_commit: 'f8632a6'
context:
  - '{project-root}/_bmad-output/implementation-artifacts/epic-3-context.md'
  - '{project-root}/_bmad-output/planning-artifacts/project-context.md'
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** 书目没有可借副本时，学生只能反复刷新页面，系统没有公平、可追溯的等待顺序。

**Approach:** 建立预约状态表和有效预约唯一部分索引；学生通过书目详情发起 POST，服务在 `BEGIN IMMEDIATE` 中验证学生、书目、可借副本、同书借阅和重复预约后创建 `queued` 预约，并按 `(created_at, id)` 返回队列位置。

## Boundaries & Constraints

**Always:** 只有学生可预约。创建时间为可注入的秒级 UTC。书目必须存在且当前没有启用、无有效借阅的公开可借副本。学生已有同书有效借阅或 `queued/held` 预约时拒绝。预约初始状态只能是 `queued`；队列按 `created_at ASC, id ASC`，位置动态计算。检查、插入和位置计算位于同一 `BEGIN IMMEDIATE` 事务。部分唯一索引保证同一学生和书目最多一条有效预约。

**Never:** 不在有可借副本时排队；不保存可漂移的队列位置；不接受客户端用户 ID、状态或创建时间；不提前创建保留或处理过期；不把其他排队学生身份返回页面；不在路由/模板写业务 SQL。

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| 无可借副本 | 书目存在且全部启用副本已借出，或无启用副本 | 创建 queued 预约并返回位置 | 303 |
| 有公开可借副本 | 至少一个启用且无有效借阅副本 | 拒绝，提示直接借阅 | 409 |
| 重复预约 | 同学生同书已有 queued/held | 不创建第二条有效预约 | 409 |
| 已借同书 | 学生已有同书有效借阅 | 拒绝且队列不变 | 409 |
| 不存在书目 | ID 无记录或超出范围 | 中文安全 404 | 不泄露数据库信息 |
| 匿名或管理员 | 直接请求预约入口 | 匿名登录回跳，管理员 403 | 数据不变 |
| GET 预约 | 对创建 URL 发 GET | 不改变数据库 | 405 |
| 相同创建秒 | 多名学生同秒入队 | 以较小预约 ID 决定先后 | 稳定位置 |
| 锁或唯一竞争 | 并发创建 | 转换为安全冲突，不重复 | 409 |
| 数据库故障 | 非锁 SQLite 异常 | 中文安全 500 | 不泄露细节 |

</frozen-after-approval>

## Code Map

- `library_app/schema.sql` — 预约表、五状态检查和有效预约唯一部分索引。
- `library_app/services.py` — 原子创建预约与稳定队列位置。
- `library_app/routes.py` — 学生预约 POST 和安全错误映射。
- `library_app/templates/book_detail.html` — 无可借时显示预约入口。
- `tests/test_reservations.py` — 覆盖资格、唯一性、排序、权限和事务。
- `README.md` — 说明预约创建规则和当前故事边界。

## Tasks & Acceptance

**Execution:**
- [x] 建立预约表、状态检查和有效预约唯一索引。
- [x] 实现原子预约创建与队列位置计算。
- [x] 接入学生 POST 和详情预约入口。
- [x] 自动化覆盖完整矩阵和同秒稳定排序。
- [x] 更新 README 与验证记录。

**Acceptance Criteria:**
- Given 书目没有可借副本，when 学生创建预约，then 事务创建 queued 预约并按 `created_at ASC, id ASC` 计算位置。
- Given 书目存在可借副本，when 学生尝试预约，then 系统拒绝并提示直接借阅。
- Given 学生已有该书有效预约，when 再次创建，then 唯一部分索引阻止重复且返回已在队列提示。
- Given 学生已有该书有效借阅，when 创建预约，then 系统拒绝且队列不变。

## Implementation Notes

- 新增 `reservations` 表，数据库检查约束固定五个状态；`uq_reservations_active_user_book` 只对 `queued/held` 生效，终态历史不会阻止后续重新预约。
- `create_reservation` 使用 `BEGIN IMMEDIATE`，依次重新检查学生角色、书目、同书有效借阅、公开可借副本和已有有效预约，再插入 `queued` 记录。
- 创建与更新时间使用同一秒级 UTC；队列位置在事务内按 `created_at` 与 `id` 动态计数，不保存易漂移位置。
- 学生详情仅在可借数量为 0 时显示预约 POST；管理员不显示，直接伪造请求仍由服务端资格检查拒绝。

## Spec Change Log

## Review Triage Log

- 2026-11-26，审查迭代 1：核对五状态检查、有效预约部分唯一索引、同秒 ID 次序和终态后重新预约，未发现未解决的高、中风险问题。
- 明确当前可借检查尚不包含预约保留，因为 `reservation_holds` 按计划在 Story 3.3 才建立；该边界已在规格与 README 说明，没有伪造占位状态。
- 数据库唯一索引直接测试阻止同一学生同书同时存在 queued 与 held，服务测试验证重复请求映射为统一领域冲突。

## Design Notes

- Story 3.1 尚无 `reservation_holds`，公开可借只排除有效借阅；Story 3.3 建立保留后会把有效保留加入同一检查。
- 没有实体副本或全部副本停用也属于“无可借副本”，允许预约；后续新增/启用副本如何触发分配不在当前范围。

## Verification

**Commands and results:**
- `uv run pytest tests/test_reservations.py -q` — passed: `16 passed in 6.14s`；资格、唯一性、排序、权限、锁冲突、事务和幂等初始化全部通过。
- `uv run pytest -q` — passed: `173 passed in 56.47s`；全部现有回归测试通过。
- `git diff --check` — passed: 故事差异无空白错误。
