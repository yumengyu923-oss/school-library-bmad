---
title: 'Story 1.5：管理员新增和编辑书目'
type: 'feature'
created: '2026-11-24'
status: 'done'
route: 'dispatch'
review_loop_iteration: 1
baseline_commit: '06d30fd9df408bdd5df3b09cb0b3582c31d8c59a'
context:
  - '{project-root}/_bmad-output/implementation-artifacts/epic-1-context.md'
  - '{project-root}/_bmad-output/planning-artifacts/project-context.md'
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** 管理员目前只能进入空的工作台，无法新增或纠正书目；直接修改数据库还会使题名/作者检索派生列与页面数据不一致。

**Approach:** 在现有管理权限边界内提供新增和编辑表单，由统一书目写服务验证字段与 ISBN、在独立显式事务中同步保存可见字段和检索派生字段；成功后返回书目详情并显示结果。

## Boundaries & Constraints

**Always:** 全部新增/编辑 GET、POST 路由使用 `admin_required`；匿名保留安全 `next`，学生返回 403。题名、作者、ISBN 去除首尾空白后必填；ISBN 去除连字符和空白、转大写后须为校验位正确的 ISBN-10/13。`normalized_isbn` 全局唯一，编辑可保留自身 ISBN。每次写入用新连接执行 `BEGIN IMMEDIATE`，原子同步可见字段和三个派生字段；失败回滚并关闭连接。预期失败显示中文字段错误并保留输入；SQLite 异常返回安全 500。成功后提示并跳转详情。

**Never:** 不删除书目或修改 ID、馆藏副本、借阅、预约；不提前实现 Story 1.6；路由/模板不写 SQL；客户端校验不能代替服务端校验；不覆盖重复 ISBN 书目；不新增 ORM、前端框架或重复管理列表。

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| 新增有效书目 | 管理员提交有效题名、作者、ISBN | 创建书目、派生字段同步，提示成功并进入详情 | 303 重定向 |
| 编辑有效书目 | 修改题名、作者或 ISBN | ID/副本关联不变，检索和详情显示新值 | 303 重定向 |
| 重复 ISBN | 格式不同但标准化后与另一书目相同 | 不写入并在 ISBN 字段显示“已存在” | 409，事务回滚 |
| 保留自身 ISBN | 编辑时 ISBN 格式未变或等价 | 允许保存，不把自身判为重复 | 正常提交 |
| 空字段 | 任一字段为空或仅含 Unicode 空白 | 各对应字段显示必填错误并保留输入 | 400，不写入 |
| 无效 ISBN | 长度、字符、前缀或校验位无效 | ISBN 字段显示有效性错误 | 400，不写入 |
| 不存在书目 | 编辑 URL 的正整数 ID 无记录或超出 SQLite 范围 | 中文安全 404 | 不显示数据库信息 |
| 越权访问 | 匿名或学生访问任一管理表单/写入口 | 匿名登录回跳；学生 403 | 数据库不变 |
| 数据库故障 | 读写抛出 SQLite 异常 | 中文安全 500 | 不泄露异常、SQL、路径或堆栈 |

</frozen-after-approval>

## Code Map

- `library_app/catalog.py` — 复用标准化/检索折叠/详情读取，补充 ISBN 校验。
- `library_app/services.py` — 新建书目写服务，拥有验证、显式事务和唯一冲突转换。
- `library_app/domain.py` — 让领域错误携带字段错误，不承载 HTTP 语义。
- `library_app/admin.py` — 新增受保护表单路由，只映射输入和响应。
- 管理模板、详情模板和样式 — 新增入口、管理员编辑入口、字段错误和保值表单。
- `tests/test_book_management.py` — 覆盖完整矩阵、事务边界、派生字段同步及现有检索/详情集成。
- `README.md` — 说明管理员维护书目的入口、ISBN 规则与不涉及副本维护的边界。

## Tasks & Acceptance

**Execution:**
- [x] `library_app/catalog.py`、`library_app/domain.py` — 建立 ISBN 有效性和字段错误契约。
- [x] `library_app/services.py` — 实现创建/编辑服务及显式事务、唯一冲突和派生字段同步。
- [x] `library_app/admin.py` — 接入管理表单路由并统一映射 400/404/409/500。
- [x] 管理模板与样式 — 提供可发现、保值且带字段提示的新增/编辑体验。
- [x] `tests/test_book_management.py` — 自动化覆盖 I/O 矩阵和跨检索/详情行为。
- [x] `README.md` — 记录操作入口和当前故事边界。

**Acceptance Criteria:**
- Given 管理员成功新增或编辑书目，when 随后按新题名、作者或标准化 ISBN 检索并打开详情，then 所有页面显示同一组已保存值。
- Given 编辑已有馆藏副本的书目，when 保存有效修改，then 书目 ID 与全部 `copies.book_id` 关联保持不变。
- Given 管理员工作台或管理员打开书目详情，when 查找维护入口，then 可进入新增或编辑表单；学生详情页不显示编辑入口。

## Implementation Notes

- 新增共享 ISBN-10/13 校验；支持 `X` 结尾 ISBN-10 及 `978`/`979` ISBN-13，显示格式保留、唯一键统一标准化。
- `services.py` 使用新连接和 `BEGIN IMMEDIATE` 原子创建/更新，统一同步检索派生字段；数据库唯一约束冲突转换为 ISBN 字段错误，其他异常回滚后继续向安全响应层传播。
- 新增管理员创建/编辑表单、成功提示和详情编辑入口；学生页面不显示编辑入口，所有管理 GET/POST 仍由 `admin_required` 保护。
- Story 1.3 延期的“空白字段验证和派生列同步”已由统一写服务落实；无书目删除或副本写入。
- 20 个定向用例覆盖矩阵 9 行，并验证副本关联不变、显式事务、`979` 前缀及检索/详情一致性。

## Spec Change Log

## Review Triage Log

- 2026-11-24，审查迭代 1：发现 `services.py` 使用 `except BaseException` 处理事务回滚，捕获范围超过普通运行故障；已收紧为 `except Exception`，仍确保业务和数据库异常回滚、连接关闭并继续向上层传播。
- 复核权限边界、路由/服务分层、`BEGIN IMMEDIATE` 事务、ISBN 唯一约束映射、派生检索列同步、表单保值和安全错误页，未发现未解决的高、中风险问题。
- 修复后定向测试 `20 passed`、全量测试 `83 passed`，Story 1.5 验收通过。

## Design Notes

- ISBN-10 接受末位 `X`，ISBN-13 仅接受 `978`/`979`；数据库同时保存清理后的显示格式和标准化唯一键。
- 数据库唯一约束是重复 ISBN 的最终防线；服务捕获约束竞争并映射为同一领域冲突。
- 编辑表单复用详情读取模型预填，按原 ID 更新，无需迁移副本外键。

## Verification

**Commands and results:**
- `uv run pytest tests/test_book_management.py -q` — passed: `20 passed in 6.42s`；权限、校验、冲突、事务、表单和集成场景全部通过。
- `uv run pytest -q` — passed: `83 passed in 23.66s`；全部现有回归测试通过。
- `uv run flask --app library_app init-db`（连续两次）— passed: 两次成功，演示书目和管理写入不被覆盖。
- `git diff --check 06d30fd9df408bdd5df3b09cb0b3582c31d8c59a -- .` — passed: 完整故事差异无空白错误。
