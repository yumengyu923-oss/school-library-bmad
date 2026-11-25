---
title: 'Story 2.4：查看个人借阅记录'
type: 'feature'
created: '2026-11-25'
status: 'in-review'
route: 'dispatch'
review_loop_iteration: 1
baseline_commit: 'a309f2da6f6233ac063cce59d666a320d2bafe04'
context:
  - '{project-root}/_bmad-output/implementation-artifacts/epic-2-context.md'
  - '{project-root}/_bmad-output/planning-artifacts/project-context.md'
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** 学生只能在书目详情看到单个副本状态，无法集中查看自己当前持有的图书、应还时间和历史归还记录。

**Approach:** 增加学生专用“我的借阅”只读页面，查询条件中的用户 ID 固定来自 `g.user`；按 `returned_at IS NULL` 分为当前与历史两个视图，并显示明确空状态。

## Boundaries & Constraints

**Always:** 路由使用 `student_required`，查询只接受服务端当前用户 ID，不读取 query/form 中的用户标识。当前视图只含 `returned_at IS NULL`，历史视图只含非空 `returned_at`。当前记录显示书目、条码、借出时间和应还时间；历史记录还显示归还时间。结果按借出时间倒序、ID 倒序稳定排列。数据库异常返回安全 500。

**Never:** 不显示其他学生记录；不在模板重新定义有效状态；不改变借阅或归还数据；不提前实现管理员全量筛选；不把空结果渲染为空白表格。

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| 当前借阅 | 当前学生有有效借阅 | 显示书目、条码、借出和应还时间 | 200 |
| 历史借阅 | 当前学生有已归还记录 | 显示归还时间，不计入当前数量 | 200 |
| 无记录 | 当前筛选无结果 | 显示明确中文空状态 | 200 |
| 伪造用户参数 | URL 添加其他 `user_id` | 参数被忽略，只显示当前会话用户 | 200，不泄露 |
| 匿名或管理员 | 请求个人借阅页 | 匿名登录回跳，管理员 403 | 不返回记录 |
| 无效视图 | `view` 不是 current/history | 安全回落到 current | 200 |
| 数据库故障 | 查询抛出 SQLite 异常 | 中文安全 500 | 不泄露异常细节 |

</frozen-after-approval>

## Code Map

- `library_app/circulation.py` — 个人借阅只读模型和稳定查询。
- `library_app/routes.py` — 学生专用 GET，只传当前会话用户 ID。
- `library_app/templates/loans.html`、`base.html` — 当前/历史切换、导航和空状态。
- `tests/test_personal_loans.py` — 覆盖字段、筛选、隐私、排序和故障。
- `README.md` — 说明个人借阅入口。

## Tasks & Acceptance

**Execution:**
- [x] 建立个人借阅只读查询模型。
- [x] 增加学生专用路由和导航入口。
- [x] 提供当前/历史表格与空状态。
- [x] 自动化覆盖身份隔离和参数伪造。
- [x] 更新 README 与验证记录。

**Acceptance Criteria:**
- Given 学生有有效借阅，when 打开当前借阅页，then 显示书目、条码、借出日期和应还日期。
- Given 学生有已归还记录，when 切换历史，then 显示归还日期且该记录不计入当前数量。
- Given 学生伪造请求参数尝试查看他人记录，when 页面查询，then 仍只按当前会话用户 ID 返回。
- Given 学生没有对应记录，when 打开页面，then 显示明确空状态。

## Implementation Notes

- 新增 `circulation.py` 只读投影，当前与历史条件固定使用 `returned_at IS NULL/IS NOT NULL`，并按 `borrowed_at DESC, id DESC` 稳定排序。
- `/loans` 只从 `g.user['id']` 传递用户身份，忽略 URL 中任何 `user_id`；管理员由 `student_required` 拒绝。
- 当前页面显示书目、条码、借出和应还时间；历史页面额外显示归还时间；两个筛选都有独立中文空状态。
- 学生导航增加“我的借阅”，管理员不显示；数据库故障使用借阅记录专用安全 500 文案。

## Spec Change Log

## Review Triage Log

- 2026-11-25，审查迭代 1：发现借阅列表数据库故障复用了“暂时无法读取书目”，安全但反馈对象错误；已让 500 模板支持受控文案，个人页改为“暂时无法读取借阅记录”，旧书目错误页保持不变。
- 复核查询身份只来自会话、伪造 `user_id` 被忽略、当前/历史互斥、稳定排序和空状态，未发现未解决的高、中风险问题。
- 联合运行个人借阅和既有书目详情测试，确认通用错误模板参数化没有破坏旧验收文本。

## Design Notes

- 只读查询放在 `circulation.py`，避免把列表投影混入写事务服务；状态词汇仍复用 `returned_at IS NULL`。

## Verification

**Commands and results:**
- `uv run pytest tests/test_personal_loans.py -q` — passed: `8 passed in 2.78s`；字段、筛选、隐私、参数伪造、空状态和权限全部通过。
- `uv run pytest -q` — passed: `147 passed in 45.97s`；全部现有回归测试通过。
- `uv run pytest tests/test_personal_loans.py tests/test_book_detail.py -q` — passed: `22 passed in 6.75s`；500 文案修复及书目错误回归共同通过。
- `git diff --check` — passed: 故事差异无空白错误。
