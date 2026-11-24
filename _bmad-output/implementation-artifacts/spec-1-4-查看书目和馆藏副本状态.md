---
title: 'Story 1.4：查看书目和馆藏副本状态'
type: 'feature'
created: '2026-11-24'
status: 'done'
route: 'dispatch'
review_loop_iteration: 0
baseline_commit: 'eca13a07c6ed7836240cf7bebe6bd70c474f512d'
context:
  - '{project-root}/_bmad-output/implementation-artifacts/epic-1-context.md'
  - '{project-root}/_bmad-output/planning-artifacts/project-context.md'
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** 检索页只显示出版物信息，用户无法看到学校实际持有的实体副本、可借数量或停用状态，因而不能判断当前是否有书可借。

**Approach:** 增量创建与书目分离的馆藏副本表和少量幂等演示副本；检索结果链接到受保护的书目详情页，详情展示书目信息、馆藏总数、可借数量及按稳定顺序列出的每个副本状态。

## Boundaries & Constraints

**Always:** `copies.book_id` 外键引用 `books.id`，`barcode` 全局唯一，`is_active` 只允许 0/1。馆藏总数包含启用和停用副本；本故事尚无借阅或预约实体，因此启用副本状态为 `available`（页面显示“可借”），停用副本为 `inactive`（页面显示“已停用”）且不计入可借数量。副本按条码大小写无关、再按 ID 稳定排序。无副本书目正常显示 0/0。不存在书目通过 `NotFound` 映射为中文 404；SQLite 异常返回安全 500，不泄露 SQL、表名、路径或堆栈。匿名请求先登录并保留安全 `next`。

**Never:** 不创建借阅、预约或预约保留表；不显示“已借出/已保留”等尚无数据依据的状态；不实现新增、停用或借阅按钮；不在 `books` 上缓存馆藏数量；不由路由直接修改馆藏状态；不删除或覆盖已有书目、用户或副本数据。

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| 多副本详情 | 同一书目含启用和停用副本 | 显示书目信息、总数、可借数、条码和每项状态 | 停用副本不计入可借数 |
| 无副本详情 | 书目存在但没有副本 | 总数与可借数均为 0，显示明确空状态 | 正常返回 200 |
| 不存在书目 | 正整数 ID 无对应书目 | 中文 404 页面 | 不显示数据库内部信息 |
| 匿名访问 | 未登录请求详情 URL | 跳转登录并保留详情路径 | 登录后可返回原详情 |
| 数据库故障 | 详情查询抛出 SQLite 异常 | 中文安全 500 | 不显示异常、SQL、路径或堆栈 |
| 重复初始化 | 演示副本已存在或被人工修改 | 不重复、不覆盖，仍成功 | 条码冲突只执行 `DO NOTHING` |

</frozen-after-approval>

## Code Map

- `library_app/schema.sql` — 增量创建 `copies`，包含书目外键、唯一条码、启用值域和按书目查询索引；不创建借阅相关表。
- `library_app/db.py` — 按演示书目的标准化 ISBN 查找 `book_id` 并幂等插入少量副本，明确包含停用样例。
- `library_app/catalog.py` — 新增不可变详情/副本视图与 `get_book_detail()`；使用固定参数化 SQL、稳定排序和 `NotFound`，不写数据库。
- `library_app/routes.py` — 新增 `/books/<int:book_id>` 受保护详情路由，映射 `NotFound` 为 404、SQLite 异常为安全 500。
- `library_app/templates/index.html` — 将结果题名链接到详情，不改变现有检索与分页语义。
- `library_app/templates/book_detail.html`、`library_app/templates/errors/404.html`、`library_app/static/style.css` — 展示汇总、逐副本状态、无副本空状态及安全错误页。
- `tests/test_book_detail.py` — 覆盖完整矩阵、稳定副本顺序、外键/唯一/值域约束及幂等种子。
- `README.md` — 说明详情页状态口径以及当前“可借”的边界。

## Tasks & Acceptance

**Execution:**
- [x] `library_app/schema.sql`、`library_app/db.py` — 创建馆藏副本模式、约束、索引和不覆盖已有数据的演示种子。
- [x] `library_app/catalog.py` — 实现只读详情模型、稳定副本列表、总数和可借数计算。
- [x] `library_app/routes.py` — 接入受保护详情路由及安全 404/500 转换。
- [x] `library_app/templates/index.html`、详情/错误模板和样式 — 提供可操作链接、汇总与逐副本状态。
- [x] `tests/test_book_detail.py` — 覆盖 I/O 矩阵、数据库约束和初始化契约。
- [x] `README.md` — 记录馆藏状态解释和故事边界。

**Acceptance Criteria:**
- Given 一个书目关联多个启用和停用副本，when 已登录用户打开详情，then 显示题名、作者、ISBN、全部副本数、仅启用副本的可借数，以及按条码和 ID 稳定排列的每个条码与状态。
- Given 书目没有任何副本，when 用户打开详情，then 返回 200、显示总数 0、可借数 0 和明确空状态。
- Given 用户请求不存在的书目，when 详情查询执行，then 返回不包含数据库内部信息的中文 404。
- Given 初始化命令已经创建演示副本，when 重复执行或副本已有人工修改，then 不创建重复条码、不覆盖已有状态且命令成功。
- Given 详情查询发生 SQLite 异常，when 路由处理失败，then 返回安全 500 且不显示异常、SQL、路径或堆栈。

## Implementation Notes

- 馆藏副本以独立 `copies` 表保存，详情查询使用不可变 `BookDetail` / `CopyView`，路由只负责身份与响应转换。
- Story 1.3 的测试和性能数据清理先删除临时 `copies` 再删除 `books`，以遵守新增外键；不影响演示数据库。
- 创建 6 条演示馆藏副本，其中含 1 条停用样例；重复初始化按条码忽略已有记录，保留人工修改和自建副本。
- `/books/<int:book_id>` 仅执行只读查询；检索结果题名链接到详情页，页面展示书目信息、0/0 空状态、汇总数量和稳定排序的逐副本状态。
- 新增 14 个 Story 1.4 定向测试；I/O 矩阵 6 行分别由多副本、无副本、缺失书目、匿名回跳、数据库故障和重复初始化测试覆盖，且均在本次定向测试运行中通过。
- 三层审查共记录 15 条 finding：9 条确认后以小补丁修复，6 条因调用路径不可达、流程时序正确或与既定排序语义不符而驳回；修复覆盖超大 ID、安全条码约束、Unicode 排序、错误文案和验证缺口。

## Spec Change Log

## Review Triage Log

| ID | Verdict | Route | Evidence |
| --- | --- | --- | --- |
| BH-01 | medium | patch | 已用登录态请求 `/books/9223372036854775808` 复现 `OverflowError`；该异常不属于 `sqlite3.Error`，会绕过安全 404/500 模板。 |
| BH-02 | false | reject | `BookDetail` 的唯一调用者立即把对象交给 Jinja 渲染；仓库中没有修改 `detail.copies` 的调用者，因此审查所述汇总与列表被后续代码改到不一致的结果并未发生。 |
| BH-03 | low | patch | 已直接插入 `"\t\n"` 复现约束放行，详情会得到视觉为空的条码；扩展数据库空白约束并增加回归测试即可直接修正。 |
| BH-04 | false | reject | `UNIQUE` 保证数据库字符串值全局唯一；规格另行要求大小写无关排序后以 ID 破同序，说明大小写变体可作为不同字符串存在。架构要求未来写入层先标准化，当前故事没有写入口。 |
| BH-05 | low | reject | 页面链接明确写“返回书目检索”而非“返回原结果”，浏览器后退可保留原查询；加入并校验返回 URL 会新增状态和安全分支，超过该轻微便利问题的必要复杂度。 |
| BH-06 | low | patch | 详情查询失败时确实复用含“无法完成检索”的文案；改为通用“无法读取书目信息”即可准确覆盖检索和详情。 |
| BH-07 | false | reject | BMAD step-04 明确要求规格先置 `in-review`；sprint 状态在 step-05 完成审查后才由 `in-progress` 同步为 `review`，当前是规定的中间状态。 |
| BH-08 | low | patch | `text.count("可借") >= 2` 会把“可借数量”标题计入，不能证明每个启用副本都渲染了标签；改为精确统计状态行和徽章。 |
| EC-01 | medium | patch | 与 BH-01 独立重复发现；超出 SQLite 有符号 64 位范围的 `book_id` 已复现为未捕获 `OverflowError`。 |
| EC-02 | false | reject | 当前应用没有删除书目的路由或服务，规格还禁止本故事删除已有书目；有副本书目另受 `ON DELETE RESTRICT` 保护，审查描述的并发删除路径在当前系统不可达。 |
| EC-03 | low | patch | SQLite `NOCASE` 只覆盖 ASCII，而模式允许 Unicode 字符串；改用 Python `casefold()` 排序可直接满足规格所写的大小写无关排序，并保留 ID 次级键。 |
| EC-04 | medium | patch | 与 BH-01/EC-01 为同一事实的 claim finding；超大但语法有效的正整数应视为不存在书目，而不是泄露默认 500。 |
| VG-01 | medium | patch | 现有测试只验证副本总数，没有验证 6 个演示条码与三个目标 ISBN 的关联；错误关联仍可使所有原测试通过。 |
| VG-02 | medium | patch | 幂等测试在首次读取前就把 `DEMO-001-C` 改成启用，因而没有验证新库中的初始停用样例。 |
| VG-03 | low | patch | 原排序测试的三个条码在 `NOCASE` 下均不相等，`id ASC` 即使反转也不会失败；需加入大小写折叠相同但 ID 不同的条码。 |

## Design Notes

- `CopyView.status` 固定使用 `available` / `inactive`，并由目录层提供中文标签；模板只呈现，不推导业务状态。
- `BookDetail.total_copies` 与 `available_copies` 从当前副本列表计算，不在 `books` 保存冗余计数。
- 后续借阅/预约故事必须扩展详情查询的状态来源；不得把当前 `is_active=1` 永久等同于可借。

## Verification

**Commands and results:**
- `uv run pytest tests/test_book_detail.py tests/test_catalog.py::test_catalog_database_error_returns_safe_message -q` — passed: `15 passed in 4.21s`；覆盖详情、状态、404/500、约束、匿名回跳、初始化契约及共享安全错误文案。
- `uv run pytest -q` — passed: `63 passed in 17.43s`；全部现有回归测试通过。
- `uv run flask --app library_app init-db`（连续两次）— passed: 两次均成功输出“数据库已初始化；已有数据保持不变。”；演示副本幂等性另由 `test_copy_seed_is_idempotent_and_preserves_existing_state` 验证。
- `git diff --check eca13a07c6ed7836240cf7bebe6bd70c474f512d -- .` — passed: 相对故事基线的完整差异无空白错误。
