# Epic 2 Context：正确、可追溯的借阅与归还

<!-- Compiled from PRD, architecture, epics and project-context on 2026-11-24. -->

## Goal

建立不依赖预约功能的基础流通闭环：学生能够原子借阅和归还具体馆藏副本，遵守数量与同书限制并查看自己的记录；管理员能够按状态核对全部借阅记录。实现必须为 Epic 3 的预约保留预留一致的服务和状态语义，但不得提前伪造预约实体。

## Stories

- Story 2.1：原子借阅一个可借馆藏副本
- Story 2.2：执行借阅上限和重复借阅规则
- Story 2.3：归还自己的馆藏副本
- Story 2.4：查看个人借阅记录
- Story 2.5：管理员查看全部借阅记录

## Requirements & Constraints

- 借阅引用具体 `copy_id`；有效借阅的唯一含义是 `returned_at IS NULL`，不得新增独立 `loan.status`。
- 学生只能借阅启用、当前无有效借阅且未被他人有效预约保留的副本。Epic 2 尚无预约表，预约保留检查在 Epic 3 接入同一服务边界。
- 借阅、归还和所有资格检查使用新连接执行 `BEGIN IMMEDIATE`；数据库使用唯一部分索引保证每个副本最多一条有效借阅。
- 借阅成功记录精确到秒的 UTC `borrowed_at`，`due_at` 为 30 天后；领域服务允许注入时间，测试不得真实等待。
- 学生最多持有 5 条有效借阅，且同一书目最多持有一个副本；Story 2.1 先建立原子借阅与副本唯一性，Story 2.2 在同一事务中增加资格规则。
- 归还只允许借阅者本人执行；重复归还失败且不得改变原 `returned_at`。Epic 2 无预约时，归还后副本恢复公开可借。
- 学生借阅列表只按当前会话用户 ID 查询；管理员列表显示学生、书目、条码和各时间字段，逾期定义为 `returned_at IS NULL AND due_at < now`。
- SQLite 锁等待超过统一 `busy_timeout` 时转换为安全冲突，不留下部分写入；页面不得暴露 SQL、表名、路径或堆栈。
- NFR-1 必须使用 20 个独立连接竞争同一副本，结果恰好一个成功、数据库恰好一条有效借阅。

## Data Contract

`loans` 至少包含：`id`、`user_id`、`copy_id`、`borrowed_at`、`due_at`、`returned_at`。外键引用 `users` 与 `copies`；部分唯一索引约束 `copy_id WHERE returned_at IS NULL`。时间使用 UTC ISO-8601 字符串并保持词典序可比较。

## Service Contract

- 路由从 `g.user` 取得当前用户 ID，不接受表单或 URL 传入借阅人身份。
- 写服务自己重新检查副本、用户及业务资格；页面显示“可借”不能代替事务内检查。
- 预期失败使用 `NotFound`、`Forbidden`、`Conflict` 或 `ValidationError`；数据库唯一约束冲突转换成同一领域冲突。
- 管理员停用副本服务在 `loans` 表建立后必须拒绝存在有效借阅的副本，不能只依赖详情页隐藏按钮。

## UX & Interaction Patterns

- 学生在书目详情的具体可借副本上执行借阅；成功后看到应还日期和更新后的副本状态。
- 已借出、停用、无权限和竞争失败都给出明确且不泄露他人身份的信息。
- 个人借阅页区分当前与历史并提供空状态；管理员列表按有效、已归还、逾期筛选。

## Cross-Story Dependencies

- Story 2.1 首次建立 `loans` 模式、借阅服务、并发约束和“已借出”详情状态。
- Story 2.2 扩展同一借阅事务，不建立第二套借阅入口或资格逻辑。
- Story 2.3 首次写入 `returned_at`，为 Epic 3 的归还后预约分配保留扩展点。
- Story 2.4、2.5 只读复用统一状态和时间定义，不在模板中重新推导业务状态。
- Epic 3 将在借阅和归还服务中接入预约保留与过期处理；不得改变 Epic 2 已公开的有效借阅定义。

## Review Checklist

- 路由是否直接写 SQL或相信客户端用户 ID。
- `BEGIN IMMEDIATE` 是否覆盖资格检查和插入/更新。
- 有效借阅唯一部分索引是否存在且并发测试使用独立连接。
- 时间是否为 UTC 且可注入；`returned_at IS NULL` 语义是否唯一。
- 管理员停用是否在贷款表建立后增加有效借阅阻止条件。
- 锁冲突、唯一约束和不存在资源是否映射为安全响应。
- 测试是否写入临时数据库，是否有 20 连接 NFR-1 证据。
