---
title: 'Story 2.5：管理员查看全部借阅记录'
type: 'feature'
created: '2026-11-25'
status: 'in-review'
route: 'dispatch'
review_loop_iteration: 1
baseline_commit: '51706e983b86fde5a74264189d395711e14d7469'
context:
  - '{project-root}/_bmad-output/implementation-artifacts/epic-2-context.md'
  - '{project-root}/_bmad-output/planning-artifacts/project-context.md'
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** 管理员目前无法集中核对全校借阅人、书目、实体副本和借还时间，也无法识别逾期记录。

**Approach:** 在管理员工作台增加只读借阅记录页，以可注入的当前 UTC 时间执行 `active/returned/overdue` 三类服务端筛选，并按借出时间倒序稳定展示。

## Boundaries & Constraints

**Always:** 路由使用 `admin_required`。记录字段包含学生标识、书目、馆藏条码、借出时间、应还时间和归还时间。`active` 为全部 `returned_at IS NULL`，`returned` 为全部非空归还时间，`overdue` 为 `returned_at IS NULL AND due_at < now`；等于当前时间不算逾期。查询时间统一 UTC 且可注入。结果按 `borrowed_at DESC, id DESC`。无结果显示明确空状态，数据库故障返回借阅记录专用安全 500。

**Never:** 不允许学生读取任何全校借阅数据；不把逾期保存为独立状态；不使用浏览器本地时间筛选；不修改借阅记录；不显示密码哈希或其他用户字段。

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| 有效筛选 | `returned_at IS NULL` | 显示全部未归还记录，包括已逾期 | 200 |
| 已归还筛选 | `returned_at IS NOT NULL` | 只显示历史记录及归还时间 | 200 |
| 逾期筛选 | 未归还且 `due_at < now` | 只显示严格早于当前 UTC 的记录 | 200 |
| 边界时间 | `due_at == now` | 不计入逾期 | 200 |
| 无效筛选 | 未知 status | 安全回落 active | 200 |
| 无记录 | 筛选结果为空 | 明确中文空状态 | 200 |
| 学生或匿名 | 请求管理员借阅页 | 学生 403，匿名登录回跳 | 不返回记录 |
| 数据库故障 | 查询抛出 SQLite 异常 | 中文安全 500 | 不泄露异常细节 |

</frozen-after-approval>

## Code Map

- `library_app/circulation.py` — 管理员借阅投影、UTC 当前时间和三类筛选。
- `library_app/admin.py` — 管理员专用 GET 和安全错误映射。
- `library_app/templates/admin/loans.html`、`admin/index.html` — 筛选、表格和空状态。
- `tests/test_admin_loans.py` — 覆盖状态语义、时间边界、字段和权限。
- `README.md` — 说明管理员记录入口与筛选定义。

## Tasks & Acceptance

**Execution:**
- [x] 建立管理员全量借阅只读查询。
- [x] 增加管理员路由、工作台入口和筛选页面。
- [x] 自动化验证有效、已归还、逾期及时间边界。
- [x] 验证学生和匿名不能读取记录。
- [x] 更新 README 与验证记录。

**Acceptance Criteria:**
- Given 管理员登录，when 打开借阅记录页，then 显示学生标识、书目、条码、借出、应还和归还时间。
- Given 未归还且当前 UTC 晚于应还时间，when 筛选逾期，then 该记录出现在结果中。
- Given 管理员筛选有效或已归还，when 查询完成，then 只返回对应状态并按借出时间倒序。
- Given 学生直接请求管理员借阅页，when 权限检查执行，then 返回 403 且不返回他人数据。

## Implementation Notes

- `circulation.py` 新增管理员借阅投影，查询只联接所需的用户名、书目、条码和借还时间，不读取密码哈希或其他用户字段。
- `active`、`returned`、`overdue` 使用三段受控 SQL 条件；逾期比较使用注入后标准化的 UTC 秒级字符串，等于当前时间不计入逾期。
- 管理员工作台增加全量记录入口；筛选页显示六项必需字段、稳定倒序、逾期判断时点和明确空状态。
- `/admin/loans` 继续由 `admin_required` 保护，学生 403 响应在执行查询前产生，不包含借阅数据。

## Spec Change Log

## Review Triage Log

- 2026-11-25，审查迭代 1：复核 `active` 包含全部未归还记录（包括逾期），`overdue` 是其严格子集，未引入独立状态列。
- 验证 `due_at == now` 边界不算逾期，返回结果按 `borrowed_at DESC, id DESC` 稳定排序；无效筛选安全回落 active。
- 检查权限、字段最小化、安全 500 和空状态，未发现未解决的高、中风险问题。

## Design Notes

- `overdue` 是 `active` 的子集，不改变有效借阅定义；同一条逾期记录会出现在 active 和 overdue 两个视图，这是预期语义。

## Verification

**Commands and results:**
- `uv run pytest tests/test_admin_loans.py -q` — passed: `10 passed in 2.94s`；三类筛选、UTC 边界、排序、字段、权限和故障全部通过。
- `uv run pytest -q` — passed: `157 passed in 48.40s`；全部现有回归测试通过。
- `git diff --check` — passed: 故事差异无空白错误。
