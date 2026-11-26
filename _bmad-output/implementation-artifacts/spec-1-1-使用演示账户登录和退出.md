---
title: 'Story 1.1：使用演示账户登录和退出'
type: 'feature'
created: '2026-11-24'
status: 'done'
route: 'dispatch'
review_loop_iteration: 0
baseline_commit: 'af0296d89fb71f559719adf50f6e537736a20d63'
context:
  - '{project-root}/_bmad-output/implementation-artifacts/epic-1-context.md'
  - '{project-root}/_bmad-output/planning-artifacts/project-context.md'
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** 项目尚无可运行应用、用户存储或身份会话，后续学生和管理员功能没有可信身份基础。

**Approach:** 建立最小 Flask 应用骨架、用户表和幂等演示数据初始化，使用 Werkzeug 密码哈希与服务端会话完成登录、退出和受保护首页。

## Boundaries & Constraints

**Always:** 会话只保存用户 ID；每次请求从数据库重新加载用户；密码只保存哈希；错误用户名和错误密码使用同一提示；退出后受保护页面必须重新登录；默认数据库在 `instance/`，测试使用临时数据库。

**Never:** 不实现注册、改密、真实校园 SSO、管理员授权页面、书目表、借阅表或预约表；不把角色或密码写入客户端会话；不在模板中判断安全权限。

**Demo credentials:** 学生账户使用 `student / student123`，管理员账户使用 `admin / admin123`。两组凭据只用于课程演示和自动化测试，README 与登录页必须明确标注演示用途。

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| 正确登录 | 有效学生或管理员凭据 | 建立会话并重定向到受保护首页 | 无 |
| 错误登录 | 不存在的用户名或错误密码 | 不建立会话，显示统一错误 | 返回 401，不能区分失败原因 |
| 未登录访问 | 请求受保护首页 | 重定向到登录页 | 保留安全的站内 next 路径 |
| 退出 | 已登录用户提交退出 | 清除会话并回到登录页 | 重复退出保持安全 |
| 重复初始化 | 已存在演示账户 | 不删除数据，不创建重复账户 | 初始化命令成功退出 |

</frozen-after-approval>

## Code Map

- `pyproject.toml` — 固定 Python、Flask、Werkzeug 和 pytest 版本，定义测试配置。
- `library_app/__init__.py` — 应用工厂、配置、请求前用户加载和蓝图注册。
- `library_app/db.py` — SQLite 连接、关闭、初始化命令和幂等演示账户种子。
- `library_app/schema.sql` — 本故事只创建 `users` 表及唯一用户名约束。
- `library_app/domain.py` — 预期领域异常的公共定义，后续故事复用。
- `library_app/auth.py` — 登录、退出、`login_required` 和当前用户加载。
- `library_app/routes.py` — 受保护首页壳，Story 1.3 再扩展为书目检索。
- `library_app/templates/base.html` — 页面骨架和提示消息。
- `library_app/templates/auth/login.html` — 登录表单和统一错误反馈。
- `library_app/templates/index.html` — 登录后首页壳，不提前实现书目功能。
- `library_app/static/style.css` — 最小可读样式，不引入前端框架。
- `tests/conftest.py` — 临时数据库应用与测试客户端夹具。
- `tests/test_auth.py` — 登录、失败、退出、未登录访问和重复初始化测试。
- `README.md` — 本地安装、初始化和启动的最小步骤，后续故事持续补充。

## Tasks & Acceptance

**Execution:**
- [x] `pyproject.toml` — 建立可复现依赖和 pytest 配置。
- [x] `library_app/schema.sql`、`library_app/db.py` — 创建用户模式、连接生命周期、幂等初始化和演示账户种子。
- [x] `library_app/__init__.py`、`library_app/domain.py`、`library_app/auth.py`、`library_app/routes.py` — 建立应用工厂、身份加载、登录退出和受保护首页。
- [x] `library_app/templates/`、`library_app/static/style.css` — 提供可操作页面、统一提示和登录表单。
- [x] `tests/conftest.py`、`tests/test_auth.py` — 覆盖 I/O 矩阵和 Story 1.1 验收标准。
- [x] `README.md` — 写明创建环境、安装依赖、初始化数据库、演示账户和启动命令。

**Acceptance Criteria:**
- Given 数据库已初始化演示账户，when 提交正确凭据，then 建立只含用户 ID 的会话并进入受保护首页，且数据库密码不是明文。
- Given 用户名不存在或密码错误，when 登录失败，then 两种情况都返回相同提示且不建立会话。
- Given 用户已退出或从未登录，when 访问受保护首页，then 重定向到登录页。
- Given 初始化命令已经执行过，when 再次执行，then 命令成功且用户数量和已有数据不重复。
- Given 测试运行，when 检查数据库路径，then 使用 pytest 临时目录而不是 `instance/library.db`。

## Implementation Notes

- 使用 Flask 应用工厂与蓝图搭建最小可运行骨架；会话仅保存 `user_id`，用户及角色在每个请求开始时从 SQLite 重新加载。
- `users` 表以唯一用户名约束配合 `INSERT OR IGNORE` 提供幂等演示数据；重复初始化不会删除或覆盖已有数据。
- 登录对未知用户使用虚拟密码哈希完成同类校验，并统一返回“用户名或密码错误”，避免直接泄露账户是否存在。
- `next` 只接受站内绝对路径，外部 URL 会被拒绝并回到首页。
- 最终演示准备阶段增补 `student2`、`student3` 两个幂等种子学生账号，使多人预约与保留链可以通过真实页面演示；不改变登录、角色或生产账号边界。
- 测试最初因项目根目录未加入 pytest 导入路径而无法收集；在 `pyproject.toml` 增加 `pythonpath = ["."]` 后恢复收集。
- 已在本地连续执行两次 `uv run flask --app library_app init-db`，两次均成功；自动化测试另验证重复初始化保留已有数据且不产生重复账户。
- 三层独立审查共报告 28 条意见；逐条核实后修复可预测开发密钥、检索查询串丢失、跳转边界和测试盲区，并同步 sprint 状态。重复意见和不成立/低收益意见均保留在 Review Triage Log 中。
- 审查修复后，Story 定向测试和全量测试均为 17 项通过；新增测试覆盖 CLI 注册、默认数据库、随机开发密钥、安全/危险 `next`、普通数据保留、管理员身份、删除用户清会话及角色即时重载。

## Spec Change Log

## Review Triage Log

| ID | Verdict | Route | Evidence |
| --- | --- | --- | --- |
| BH-01 | medium | patch | 默认 `dev-only-change-me` 可预测，按 README 启动会落入该分支；改为随机开发密钥并允许环境变量覆盖。 |
| BH-02 | false | reject | 冻结约束明确只禁止把角色或密码写入客户端会话，并要求会话只保存用户 ID；Flask 签名 Cookie 符合这项实际数据边界，不存在角色或密码下发。 |
| BH-03 | false | reject | 失败请求没有建立新会话；保留此前已验证会话不会提升权限，规格也未要求失败的再次登录必须注销已有身份。 |
| BH-04 | low | reject | 登录/退出均为本地课程演示端点，凭据公开且不承载真实身份；加入 CSRF 框架会扩大依赖和公共表单契约，日常演示收益很低。 |
| BH-05 | medium | patch | `request.path` 确实丢弃 Story 1.3 检索查询串；改用经安全校验的 `full_path`。 |
| BH-06 | medium | patch | 现有测试没有安全站内 `next` 正例，也只覆盖一种外部 URL；补站内查询串及协议相对 URL 用例。 |
| BH-07 | false | reject | 初始化契约明确不得覆盖已有数据；用户主动修改同名账户后保持修改是幂等要求，不应由初始化命令静默恢复凭据或角色。 |
| BH-08 | medium | patch | 现有幂等测试未插入普通用户，删除非演示数据的回归不会失败；补充完整保留断言。 |
| BH-09 | medium | patch | 管理员测试只搜索登录页也会出现的“管理员”，可能在错误重定向时误通过；补状态、页面独有内容和会话身份断言。 |
| BH-10 | medium | patch | 每请求重载用户/角色已实现但未被测试锁定；补删除用户清会话和角色变更即时生效用例。 |
| BH-11 | medium | patch | 故事规格为 `in-review`，sprint 状态仍为 `in-progress`，违反 CTX-11；同步为 `review`。 |
| BH-12 | false | reject | 仓库已有 `.gitignore`，且已排除 `.venv/`、`instance/`、`__pycache__/`、`.pytest_cache/` 与本地密钥。 |
| EC-01 | medium | patch | 与 BH-01 同一事实：缺少环境密钥时默认值公开可预测；采用随机回退。 |
| EC-02 | medium | patch | 空字符串环境变量会产生不可用密钥；使用 `env_value or random_value` 同时处理缺失和空值。 |
| EC-03 | low | reject | 规定的默认路径和 pytest 临时路径父目录都已存在；自动创建任意外部配置父目录会增加隐式文件系统副作用。 |
| EC-04 | low | reject | 本地课程演示没有公网部署或大请求入口；增加请求体上限属于未来部署加固，不影响本故事验收。 |
| EC-05 | low | reject | 无效 KDF 只在数据库被外部破坏时可达；正常初始化只写入 Werkzeug 生成的有效哈希，额外异常分支对日常演示价值很低。 |
| EC-06 | false | reject | 与 BH-03 相同：失败登录没有创建或提升会话，保留此前有效身份不违背当前契约。 |
| EC-07 | low | reject | SQLite 在超出超时后确会抛错，但本故事只承诺本地单进程演示；设计专用 503 页面和基础设施异常策略超出当前可达验收路径。 |
| EC-08 | low | reject | 本地演示注销的最坏后果只是重新登录，浏览器默认同站策略也降低跨站 POST 可达性；本故事不扩展 CSRF 表单契约。 |
| EC-09 | false | reject | 与 BH-07 相同：不覆盖已有同名数据是明确约束，冲突检测并失败反而破坏“重复初始化成功”的验收。 |
| EC-10 | medium | patch | `endswith('/')` 断言过弱，某些以斜杠结尾的外部地址可误通过；改为精确本地 Location。 |
| EC-11 | medium | patch | 两个失败响应只检查共同子串，额外账户特异信息不会失败；增加响应体完全一致断言。 |
| EC-12 | false | reject | 与 BH-02 相同；冻结边界允许客户端签名会话只含 `user_id`，未声称角色或密码存于服务端后端。 |
| EC-13 | medium | patch | “覆盖完整 I/O 矩阵”的声明缺少安全站内 `next` 正例；补测试后使声明成立。 |
| VG-01 | medium | patch | 已核实所有测试都直接调用 `init_db()`，删除 CLI 注册仍会全绿；新增 Flask CLI runner 测试。 |
| VG-02 | medium | patch | fixture 总是覆盖 `DATABASE`，默认 `instance/library.db` 可回归而不被发现；新增默认配置断言。 |
| VG-03 | medium | patch | 外部跳转测试只含完整 URL，`//host` 回归不会被当前断言发现；参数化完整 URL、协议相对 URL和反斜杠边界。 |

## Verification

**Commands:**
- `uv sync` — passed：依赖按 `uv.lock` 安装成功。
- `uv run flask --app library_app init-db`（连续执行两次）— passed：两次均成功，已有数据保持不变。
- `uv run pytest tests/test_auth.py -q` — passed：17 项通过（4.37s）。
- `uv run pytest -q` — passed：17 项通过（4.36s）。
- 2026-11-26 最终演示准备：认证定向测试重新通过；新增断言覆盖四个演示账户的哈希、角色和重复初始化稳定性，最终全量证据见 `final-acceptance-report.md`。
