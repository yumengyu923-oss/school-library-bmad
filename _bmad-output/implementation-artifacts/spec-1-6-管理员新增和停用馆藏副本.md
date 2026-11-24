---
title: 'Story 1.6：管理员新增和停用馆藏副本'
type: 'feature'
created: '2026-11-24'
status: 'in-review'
route: 'dispatch'
review_loop_iteration: 1
baseline_commit: 'bc80f4579d805ed82efb5c8ba6c7ad904000293d'
context:
  - '{project-root}/_bmad-output/implementation-artifacts/epic-1-context.md'
  - '{project-root}/_bmad-output/planning-artifacts/project-context.md'
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** 管理员已经能维护书目，但还不能登记实体副本或停用不可用副本，详情页的馆藏总数与可借数量只能依赖初始化数据。

**Approach:** 在书目详情页提供管理员专用的新增副本入口和停用操作，由馆藏写服务验证条码并在独立显式事务中创建或幂等停用副本；成功后返回同一书目详情以显示最新数量和状态。

## Boundaries & Constraints

**Always:** 所有副本写入口使用 `admin_required`；匿名保留安全 `next`，学生返回 403。条码去除首尾空白后必填并保持原有大小写，数据库全局唯一。创建前验证书目存在，创建副本默认启用。每次写入使用新连接执行 `BEGIN IMMEDIATE`，检查和写入位于同一事务，失败回滚并关闭连接。停用已停用副本必须幂等。成功后提示并以 303 跳转书目详情。

**Never:** 不删除副本或书目；不修改既有副本条码或 `book_id`；不允许 GET 改变状态；不提前创建借阅、预约或保留表；路由/模板不写 SQL；页面隐藏不能代替服务端权限检查；不把 SQLite 异常、路径或堆栈返回给用户。

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| 新增有效副本 | 管理员对存在书目提交未使用条码 | 创建启用副本，总数与可借数各增加 1 | 303 重定向 |
| 重复条码 | 条码已被任意书目副本使用 | 不写入，显示“条码已存在”并保留输入 | 409，事务回滚 |
| 空条码 | 空字符串或仅含 Unicode 空白 | 显示条码必填错误并保留输入 | 400，不写入 |
| 不存在书目 | 新增 URL 的书目 ID 无记录或超出 SQLite 范围 | 中文安全 404 | 不显示数据库信息 |
| 停用启用副本 | 副本当前 `is_active = 1` | 改为停用，可借数减少 1，总数不变 | 303 重定向 |
| 重复停用 | 副本当前 `is_active = 0` | 保持停用，数量不再变化 | 303 重定向 |
| 不存在副本 | 停用 URL 的副本 ID 无记录或超出 SQLite 范围 | 中文安全 404 | 不显示数据库信息 |
| 越权访问 | 匿名或学生访问新增/停用入口 | 匿名登录回跳；学生 403 | 数据库不变 |
| 数据库故障 | 读写抛出 SQLite 异常 | 中文安全 500 | 不泄露异常、SQL、路径或堆栈 |

</frozen-after-approval>

## Code Map

- `library_app/services.py` — 增加副本创建与停用服务，拥有验证、事务和唯一冲突转换。
- `library_app/admin.py` — 增加受保护的新增表单和 POST 停用路由，只映射输入和响应。
- `library_app/templates/admin/copy_form.html` — 新增可保值的条码表单。
- `library_app/templates/book_detail.html` — 管理员可发现新增和停用入口，学生只看状态。
- `tests/test_copy_management.py` — 覆盖完整矩阵、事务边界、数量更新和权限。
- `README.md` — 说明副本维护入口、条码规则和后续借阅约束边界。

## Tasks & Acceptance

**Execution:**
- [x] `library_app/services.py` — 实现新增和幂等停用副本服务。
- [x] `library_app/admin.py` — 接入管理员副本写入口及安全错误映射。
- [x] 模板与样式 — 提供新增表单、停用操作和明确状态反馈。
- [x] `tests/test_copy_management.py` — 自动化覆盖 I/O 矩阵和详情数量集成。
- [x] `README.md` — 记录操作入口和当前边界。

**Acceptance Criteria:**
- Given 管理员为存在书目新增唯一条码副本，when 保存成功后返回详情，then 新副本显示为可借且馆藏总数、可借数量各增加 1。
- Given 管理员停用启用副本或再次停用同一副本，when 返回书目详情，then 副本保持停用、总数不变且可借数量只减少一次。
- Given 学生或匿名用户直接调用任何副本维护入口，when 请求被处理，then 权限边界阻止数据库变更。

## Implementation Notes

- 新增 `create_copy` 和 `deactivate_copy` 服务；二者均使用独立连接与 `BEGIN IMMEDIATE`，书目/副本存在性检查和写入处于同一事务。
- 新增副本默认启用；条码首尾清理后依靠数据库唯一约束防止跨书目重复，约束竞争统一转换为字段冲突。
- 停用只执行 `is_active = 1 → 0`，重复 POST 保持幂等；成功后回到所属书目详情并立即反映数量与状态。
- 管理员详情页显示新增与停用入口，学生页面不显示；GET 停用请求返回 405，服务端仍由 `admin_required` 强制鉴权。

## Spec Change Log

## Review Triage Log

- 2026-11-24，审查迭代 1：发现不存在副本复用了“书目不存在”页面，虽未泄露信息但反馈对象错误；已改为可配置安全 404，并增加“馆藏副本不存在”响应。
- 增加伪造 POST 场景：书目不存在且条码无效时仍优先返回 404，避免对不存在资源渲染可提交表单。
- 复核路由无写 SQL、权限检查不依赖页面隐藏、事务覆盖检查与写入、唯一约束兜底、幂等停用和测试数据库隔离，未发现未解决的高、中风险问题。

## Design Notes

- Story 1.6 尚无借阅、预约和保留实体，因此本故事仅停用当前启用副本；后续 Story 2.1 和 3.3 必须在同一服务边界中增加有效借阅与有效保留阻止条件。
- 条码只去除首尾空白，不自行改变大小写或内部字符；唯一性按现有数据库约束执行，避免引入未批准的条码格式规则。

## Verification

**Commands and results:**
- `uv run pytest tests/test_copy_management.py -q` — passed: `17 passed in 5.17s`；权限、校验、冲突、404/500、POST 限制、事务、幂等和详情数量全部通过。
- `uv run pytest -q` — passed: `100 passed in 28.25s`；全部现有回归测试通过。
- `git diff --check` — passed: 故事差异无空白错误。
