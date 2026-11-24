---
title: 'Story 1.3：按题名、作者或 ISBN 检索书目'
type: 'feature'
created: '2026-11-24'
status: 'done'
route: 'dispatch'
review_loop_iteration: 0
baseline_commit: 'dfdbc330a9957261954baa9d2a3221da7758aacf'
context:
  - '{project-root}/_bmad-output/implementation-artifacts/epic-1-context.md'
  - '{project-root}/_bmad-output/planning-artifacts/project-context.md'
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** 登录后的首页仍是占位页，学生和管理员无法检索学校图书馆书目，也没有可供后续馆藏详情与维护故事复用的书目模式。

**Approach:** 增量创建书目表和幂等演示数据，建立独立目录查询层；首页提供题名、作者或完整 ISBN 检索和稳定分页。另用临时数据库与真实 HTTP 路径生成可复现的 5,000 条数据性能证据。

## Boundaries & Constraints

**Always:** 题名和作者按 Unicode `casefold` 后部分匹配；查询中的 `%`、`_`、反斜杠按普通字符处理。查询删除所有空白和 ASCII 连字符并转大写后，若形成 10 位 ISBN（前 9 位数字、末位数字或 `X`）或 13 位纯数字，则只按 `normalized_isbn` 精确匹配；其他非空查询按题名或作者匹配。结果固定按规范化题名、书目 ID 排序，每页最多 20 条；页码缺失、非整数或小于 1 时使用第 1 页。空查询返回全部书目的分页列表。检索必须复用同一查询函数，性能测试使用临时数据库且记录环境、数据量、次数和 p95。

**Never:** 不创建馆藏副本、借阅、预约或保留表；不提前实现书目详情、管理员新增/编辑；不把 5,000 条性能数据写入演示数据库；不通过字符串拼接构造 SQL；不把 SQLite 错误、路径或堆栈显示给用户。

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| 题名/作者检索 | 大小写不同的部分文本 | 返回匹配书目，稳定分页排序 | 无结果显示明确空状态 |
| ISBN 检索 | 含空格或连字符的完整 ISBN | 标准化后精确匹配唯一书目 | 不做部分 ISBN 匹配 |
| 空查询 | `q` 缺失或仅空白 | 返回第 1 页书目，每页最多 20 条 | 空库显示暂无书目 |
| 特殊字符 | 查询包含 `%`、`_` 或 `\\` | 将字符本身用于部分匹配 | 不扩大为 SQL 通配匹配 |
| 非法页码 | `page=abc`、`0` 或负数 | 回退第 1 页 | 页面继续正常响应 |
| 超出末页 | 合法页码但无结果 | 显示该页无结果并提供返回首页 | 不抛出数据库错误 |

</frozen-after-approval>

## Code Map

- `library_app/schema.sql` — 增量创建 `books` 表；`normalized_isbn` 唯一，检索字段和稳定排序字段建立索引，不改已有 `users`。
- `library_app/db.py` — `init_db()` 幂等插入少量明确标注的演示书目；不得生成性能数据。
- `library_app/catalog.py` — 新增 ISBN 标准化、文本折叠、LIKE 字面量转义和参数化分页查询；路由、测试与性能脚本共用。
- `library_app/routes.py` — 受保护首页解析 `q/page`，调用目录查询层并渲染分页结果；不直接写 SQL。
- `library_app/templates/index.html`、`library_app/static/style.css` — 替换占位页为可访问的检索表单、结果表、空状态和保持查询条件的分页链接。
- `tests/test_catalog.py` — 覆盖矩阵、稳定排序、每页上限、参数化特殊字符、登录边界和幂等种子。
- `scripts/benchmark_search.py` — 在临时数据库生成至少 5,000 条书目，登录后执行至少 100 次 HTTP 检索，计算最近秩 p95，超出 300ms 时非零退出。
- `_bmad-output/implementation-artifacts/search-performance-report.md` — 由性能脚本写入环境、数据量、测量方法、样本数和实测 p95。
- `README.md` — 增加检索用法和性能证据复现命令。

## Tasks & Acceptance

**Execution:**
- [x] `library_app/schema.sql`、`library_app/db.py` — 建立书目模式、索引和幂等演示书目，不破坏现有用户数据。
- [x] `library_app/catalog.py` — 实现统一的标准化、转义、稳定分页查询与 20 条上限。
- [x] `library_app/routes.py`、`library_app/templates/index.html`、`library_app/static/style.css` — 将受保护首页变为检索页，呈现查询结果、空状态与分页导航。
- [x] `tests/test_catalog.py` — 自动化覆盖完整 I/O 矩阵及书目初始化契约。
- [x] `scripts/benchmark_search.py`、性能报告 — 以真实 HTTP 路径产生 NFR-2 可复现证据。
- [x] `README.md` — 记录检索行为和性能脚本运行方法。

**Acceptance Criteria:**
- Given 书目题名或作者含大小写不同的目标片段，when 已登录用户检索，then 返回匹配项并按规范化题名、ID 稳定分页排序。
- Given 完整 ISBN 含空格或连字符，when 用户检索，then 只返回标准化 ISBN 精确相同的书目。
- Given 空查询和超过 20 条书目，when 打开首页或切换页码，then 每页不超过 20 条且分页链接保留原查询。
- Given 查询含 SQL LIKE 特殊字符，when 执行检索，then 只匹配含这些字面字符的题名或作者，SQL 保持参数化。
- Given 临时数据库含至少 5,000 条书目，when 性能脚本通过登录后的 HTTP 检索页执行至少 100 次测量，then 报告记录本机环境和最近秩 p95，且 p95 不超过 300ms。

## Implementation Notes

- 首次全量测试发现 Story 1.1 的管理员登录测试仍断言旧占位首页标题；检索页替换属于本故事预期行为，已将断言更新为新首页的稳定标题，未改变登录语义。
- `books` 表、8 条演示书目和索引均由原有 `init-db` 增量、幂等创建；没有修改或删除用户数据，也没有创建馆藏副本等后续故事实体。
- 查询层使用三条固定参数化 SQL，完整 ISBN 与文本检索互斥；文本先 `casefold` 并转义 LIKE 特殊字符，结果以 `search_title, id` 稳定排序，读取 21 行判断下一页。
- 页面覆盖结果表、无匹配、空书库、超出末页和移动端布局；分页链接保留清理后的查询词。
- 实施审计补充了“仅空白查询”和 ISBN-10 小写 `x` 两项回归测试；I/O 矩阵 6 行均有已运行且通过的自动化测试。
- 性能脚本使用临时 SQLite 数据库、5,000 条书目、10 次预热和 100 次登录态 HTTP 测量；审查修复后最近秩 p95 为 1.653 ms，低于 300 ms 阈值。
- 三层审查共报告 17 条意见；已逐条核实并记录。即时修复覆盖超页提示、ASCII ISBN、种子冲突语义、安全数据库错误、稳定排序和性能证据校验；书目写入派生字段与空白字段验证明确延期到 Story 1.5。

## Spec Change Log

## Review Triage Log

| ID | Verdict | Route | Evidence |
| --- | --- | --- | --- |
| BH-01 | false | reject | BMAD step-04 规定规格先进入 `in-review`，step-05 才把 sprint 状态同步为 `review`；审查进行中保留 `in-progress` 符合当前工作流时序。 |
| BH-02 | medium | patch | 非空查询超出末页时模板先判断查询词，确实会错误声称全局无匹配；调整分支顺序并补过滤超页测试。 |
| BH-03 | low | patch | Python `\\d` 会接受非 ASCII 十进制数字并误分流 ISBN 模式；改为 `[0-9]` 并补全角数字文本检索测试。 |
| BH-04 | medium | defer | 派生检索列可与可见字段漂移属实，但冻结范围禁止本故事实现书目编辑；Story 1.5 必须以统一写服务同步派生字段。 |
| BH-05 | medium | patch | `INSERT OR IGNORE` 会吞掉非唯一约束错误；改为只处理 `normalized_isbn` 冲突，并测试意外约束错误会抛出。 |
| BH-06 | medium | patch | 检索路径的 SQLite 异常在 debug 环境可能暴露内部信息，违反冻结 Never；捕获 `sqlite3.Error` 并返回不含异常细节的中文 500 页面。 |
| BH-07 | false | reject | 报告已明确写明 Flask 测试客户端、临时 SQLite 和计时范围，没有声称经过监听端口、网络栈或生产 WSGI。 |
| BH-08 | false | reject | 前导通配符会扫描数据属实，但已批准 NFR 只要求 5,000 条，本机真实路由 p95 远低于 300ms；没有出现范围内用户损害。 |
| BH-09 | medium | patch | 原排序测试按插入顺序构造数据，回退为 ID 排序仍可能通过；新增乱序题名、同名项和跨页完整 ID 顺序断言。 |
| VG-01 | medium | patch | 预验证证据确认稳定排序契约未被测试锁定；与 BH-09 同根因，新增空查询和文本查询的跨页排序测试。 |
| VG-02 | medium | patch | 性能脚本只检查 HTTP 200，可能测量错误的空结果快路径；计时前验证四类工作负载的预期内容，并加入自动化测试。 |
| VG-03 | medium | patch | 最近秩函数没有独立测试，索引偏移可改变阈值结论；新增第 95/96 位跨阈值样本测试。 |
| EC-01 | low | reject | 超过 SQLite LIKE 模式上限会失败属实，但需要超过正常本地检索数百倍的输入；新增长度策略会引入未批准的用户可见规则，收益不足。 |
| EC-02 | medium | patch | 与 BH-02 相同，非空查询超页提示错误已由模板分支和测试修复。 |
| EC-03 | low | patch | 与 BH-03 相同，非 ASCII 数字误分流已改为 ASCII ISBN 形状判定。 |
| EC-04 | false | reject | 已批准契约明确要求 Unicode `casefold`，未承诺 NFC/NFKC 规范化；代码与冻结边界一致。 |
| EC-05 | medium | defer | 制表符/换行组成的字段可通过当前 CHECK 属实，但本故事没有写入入口；与 BH-04 一并交由 Story 1.5 写服务做 `strip` 验证。 |

## Design Notes

- `books` 保存用户可见的 `title/author/isbn` 和写入时生成的 `search_title/search_author/normalized_isbn`；后续 Story 1.5 必须复用相同标准化函数。
- ISBN 模式只识别完整 10/13 位形状，不在检索阶段校验校验位；合法性校验属于 Story 1.5 的写入边界。
- 查询统一获取 `PAGE_SIZE + 1` 行判断下一页，避免额外 `COUNT(*)`；只向页面返回前 20 行。
- p95 使用最近秩定义：排序后取 `ceil(0.95 × n)` 的样本，报告毫秒值；预热请求不计入样本。

## Verification

**Commands:**
- `uv run pytest tests/test_catalog.py -q` — passed：26 项通过（7.21s）。
- `uv run pytest -q` — passed：49 项通过（13.13s）。
- `uv run python scripts/benchmark_search.py` — passed：5,000 条书目、100 个样本，最近秩 p95 为 1.653 ms；报告已更新。
