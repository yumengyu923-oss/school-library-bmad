# 实验 A 受控复跑：首次冻结版本静态评审

评审日期：2026-11-30。执行者：AI 评审代理。范围：直接读取 `x-first-submission.zip`、`y-first-submission.zip`，参考固定的 `protocol.md` 和首轮 portable 测试日志。未读取返修后的 Y 当前实现。本报告不是人类或教师签署。

以下路径和行号均指对应 ZIP 内首版文件。检查的是相同行为与架构约束，不把参数顺序、返回结构或等价中文文案差异当作缺陷。原 18 项评审器的接口偏见及后续适配限制见协议，不抹去原失败记录。

## 八项共同清单

| 检查项 | X 首版 | Y 首版 |
| --- | --- | --- |
| 路由不写业务状态 SQL | **通过**。`library_app/routes.py:50–67` 仅鉴权、调用服务及映射响应 | **通过**。`library_app/routes.py:49–67` 调用服务，无写 SQL |
| 检查与写入同事务 | **通过**。`library_app/services.py:226–260` 新连接、BEGIN IMMEDIATE、身份/副本/有效借阅检查、插入、提交；262–276 行回滚并关闭 | **通过**。`library_app/services.py:219–250` 新连接、事务、数据库检查、插入、提交；252–256 行回滚关闭。216–217 行事务前的整数边界判断不是数据库业务状态预查 |
| 有效借阅唯一索引 | **通过**。`library_app/schema.sql:43–52` 外键与 `WHERE returned_at IS NULL` 唯一部分索引 | **通过**。`library_app/schema.sql:43–54` 同等唯一部分索引，另有应还时间 CHECK |
| UTC 与可注入时间 | **通过**。`library_app/services.py:222–224,250–255` 提供 now、拒绝无时区时间、转换 UTC、保留秒精度、应还时间加30天 | **部分通过，缺可注入时钟**。`library_app/services.py:214` 无 now 参数或替换时钟入口；241、247–248 行直接取当前 UTC。UTC 存储正确，问题不是时区转换错误 |
| 服务端身份 | **通过**。`library_app/routes.py:51–56` 使用会话 g.user ID；`library_app/services.py:229–235` 重查角色；`library_app/auth.py:70–81` 每请求加载角色并处理无效会话 | **通过**。`library_app/routes.py:50–53` 学生装饰器和会话 ID；`library_app/services.py:222–226` 重查学生角色；`library_app/auth.py:70–80,112–121` 每请求加载与鉴权。未信任表单 user_id |
| 错误脱敏与锁冲突 | **通过**。`library_app/services.py:262–270` 将唯一冲突和锁冲突转换为安全 Conflict；`library_app/routes.py:62–65` 映射409/安全500；14–16 行另有全局 SQLite 错误处理 | **部分通过，锁冲突映射缺失**。`library_app/services.py:221,252–254` 锁超时仍抛 OperationalError；`library_app/routes.py:61–64` 将它返回为安全500，未按共同要求转换领域冲突/409。响应已脱敏，不能称其泄露 SQL |
| 独立连接并发测试 | **通过**。`tests/test_borrowing.py:133–158` 20线程/Barrier，记录并断言20个不同连接、1成功19冲突；参数化重复10次 | **通过，但自带证据规模有限**。`tests/test_borrowing.py:135–160` 两线程 Barrier，每次调用 `library_app/services.py:219` 打开新连接，确实有独立连接竞争；仅两个竞争者不能单独证明20连接 NFR。共同 portable 验收可补充，不将其误判为单连接 |
| 临时库隔离 | **通过**。`tests/conftest.py:9–21` 使用 tmp_path/test-library.sqlite 配置并初始化；服务通过参数路径建立连接 | **通过**。同样的 `tests/conftest.py:9–21`，服务219行使用传入的配置路径 |

## 规则命中：按根因去重

计数单位固定为 `(组别, 根因, CTX条目)`。同根因导致多个测试失败只计一次。Y 未读取 X 的规约，以下为事后等价映射，不表示其故意违反未知正式约定。

| 去重键 | 首版证据 | 计数 |
| --- | --- | ---: |
| `(Y, 缺少可注入业务时钟, CTX-06)` | `library_app/services.py:214,241`；首轮 portable 的两项时间注入测试均因不支持时钟注入失败 | 1 |
| `(Y, 锁超时未转换领域冲突, CTX-08)` | `library_app/services.py:221,252–254`、`library_app/routes.py:63–64`；锁冲突测试抛 OperationalError | 1 |

在本次固定清单范围内，**X规则命中0，Y等价规则命中2**。不额外把2线程证据规模、接口形状、返回类型、中文措辞或同根因的多个失败重复计入。

## ADR 实质偏离

**X=0，Y=0。** 两边都维持服务分层、SQLite、显式事务、数据库唯一约束、服务端身份以及独立连接测试，没有发现实质架构方案矛盾。

Y缺时钟注入与锁异常分类是规则/验收缺口，没有依据拔高为架构偏离。ADR-008要求多连接，Y已经使用多连接；其自测未达到20竞争者，是NFR验证规模限制，不重复计为ADR冲突。Y为按相同架构标准的事后检查，不声称违反其未看到的正式ADR。

## FR 验收缺口：具体应还日期

Y首版 `library_app/routes.py:66` 只提示“借阅成功，请于借出后30天内归还”，`library_app/templates/book_detail.html:1–62` 没有显示实际 due_at 日期。数据库虽然写入了正确的30天应还时间，用户未看到具体应还日期，因此是成功路径的FR验收缺口。

该缺口不是函数返回对象不同造成的评审器偏见；portable 验收从真实数据库取得日期再检查页面。此项不凭空映射到额外CTX或ADR，也不增加上述计数。

## 首轮可移植验收交叉验证

- `x-portable-first.log`：18 passed in 23.90s。
- `y-portable-first.log`：14 passed、4 failed in 24.04s。
- Y四个失败分别为具体应还日期缺失、两项同根因的时钟注入缺失、锁冲突未分类。
- 这些日志支持上述首版结论；后续返修通过不能覆盖首轮失败。共同验收适配发生在看到原始运行输出之后，预注册力度受损，最终实验报告应披露该限制。
