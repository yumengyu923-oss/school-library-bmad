---
name: 学校图书馆借阅管理系统
type: architecture-spine
purpose: build-substrate
altitude: feature
paradigm: layered-modular-monolith
scope: FR-1 至 FR-16，NFR-1 至 NFR-5
status: final
created: 2026-11-24
updated: 2026-11-24
binds: [FR-1..FR-16, NFR-1..NFR-5]
sources: [_bmad-output/planning-artifacts/PRD.md]
companions: [architecture.md]
---

# Architecture Spine：学校图书馆借阅管理系统

## 设计范式

采用分层模块化单体。HTTP 路由只负责输入、身份和响应；领域服务拥有业务状态变更；数据库模块拥有连接、事务和模式。依赖方向固定如下：

```mermaid
flowchart LR
    Browser --> Routes
    Routes --> Services
    Services --> Database
    Routes --> Templates
    Tests --> Routes
    Tests --> Services
```

## 不变量与规则

### AD-1 — 单体内按业务边界分层

- **Binds:** 全部 FR
- **Prevents:** 路由、模板和测试各自复制业务规则。
- **Rule:** 路由不得直接执行状态变更 SQL；借阅、归还、预约和馆藏变更必须调用领域服务。

### AD-2 — 实体馆藏副本是借阅最小单位

- **Binds:** FR-4 至 FR-16
- **Prevents:** 书目级库存计数与实际借阅记录不一致。
- **Rule:** `books` 与 `copies` 分离；每条 `loans` 记录必须引用唯一 `copy_id`，每条 `reservations` 引用 `book_id`。

### AD-3 — 数据库约束与写事务共同保证一致性

- **Binds:** FR-5、FR-8、FR-10 至 FR-13、NFR-1
- **Prevents:** 并发请求通过应用层检查后重复借出或破坏预约顺序。
- **Rule:** 状态变更使用独立连接执行 `BEGIN IMMEDIATE`；有效借阅、有效预约和有效预约保留使用唯一部分索引兜底；出现锁竞争时按统一策略重试或返回冲突。

### AD-4 — 服务层返回领域结果，路由统一映射响应

- **Binds:** FR-1 至 FR-16
- **Prevents:** 不同页面对同一失败条件给出不同状态和提示。
- **Rule:** 服务层只抛出定义在 `domain.py` 的领域异常；路由将它们映射为统一错误信息和 HTTP 状态，不暴露数据库异常。

### AD-5 — 会话身份与服务端角色检查

- **Binds:** FR-1、FR-2、FR-9、FR-14 至 FR-16、NFR-3
- **Prevents:** 仅隐藏页面按钮但未保护管理接口。
- **Rule:** 密码使用 Werkzeug 哈希接口；受保护路由必须使用登录或管理员装饰器；服务不得相信客户端提交的用户角色。

### AD-6 — UTC 时间与按需过期处理

- **Binds:** FR-5、FR-11 至 FR-13、FR-16
- **Prevents:** 不同模块使用本地时间或后台任务缺失导致预约保留永久有效。
- **Rule:** 数据库存储 UTC ISO-8601 时间；涉及预约状态的读写在同一事务中先清理过期预约保留，再计算队列和可借状态；队列固定按 `created_at ASC, id ASC` 排序。

### AD-7 — 配置与运行数据分离

- **Binds:** NFR-2、NFR-4
- **Prevents:** 测试、开发和演示共用数据库或把密钥提交到仓库。
- **Rule:** 数据库路径和密钥从应用配置读取；默认数据库位于 `instance/`；测试必须使用临时数据库。

### AD-8 — 测试从领域约束向外覆盖

- **Binds:** NFR-1 至 NFR-5
- **Prevents:** 只验证页面能打开，却没有验证并发、权限和数据约束。
- **Rule:** 领域服务测试覆盖状态机和事务；HTTP 测试覆盖身份与权限；并发测试使用多个独立连接；性能测试记录数据量、环境和百分位。

## 一致性约定

| 关注点 | 约定 |
| --- | --- |
| 命名 | Python 文件和函数使用 `snake_case`；表名使用英文复数；领域术语与 PRD 保持一致。 |
| 标识 | 数据库内部主键使用整数；ISBN 和馆藏副本条码使用字符串并在写入前标准化。 |
| 时间 | UTC ISO-8601 字符串，精确到秒；比较前统一解析。 |
| 状态 | 有效借阅只由 `returned_at IS NULL` 定义；预约状态限定为 `queued`、`held`、`completed`、`cancelled`、`expired`。 |
| 事务 | 每个领域命令自行开启和结束事务，不把连接保存在全局变量中。 |
| 错误 | 预期业务失败使用领域异常；意外异常记录后返回通用错误。 |
| 配置 | 环境变量覆盖应用默认值；测试显式传入临时数据库路径。 |
| 身份 | 会话只保存用户 ID；每次请求从数据库加载角色。 |

## 技术栈

| 名称 | 固定版本 |
| --- | --- |
| Python | 3.13.5 |
| Flask | 3.1.3 |
| Werkzeug | 3.1.9 |
| SQLite | 3.49.1（随本机 Python） |
| pytest | 9.2.0 |
| BMad Method | 6.12.4 |

## 结构种子

```text
library_app/
  __init__.py       # 应用工厂与配置
  db.py             # 连接、事务、初始化
  schema.sql        # 模式、约束与索引
  domain.py         # 领域异常与结果类型
  services.py       # 馆藏、借阅、归还、预约服务
  auth.py           # 登录、会话与角色装饰器
  routes.py         # 学生和管理员 HTTP 路由
  templates/        # 服务端渲染页面
  static/           # 样式
scripts/
  benchmark_search.py
tests/
  test_auth.py
  test_catalog.py
  test_circulation.py
  test_reservations.py
  test_admin.py
  test_nfr.py
```

核心关系：

```mermaid
erDiagram
    USERS ||--o{ LOANS : borrows
    USERS ||--o{ RESERVATIONS : queues
    BOOKS ||--o{ COPIES : owns
    BOOKS ||--o{ RESERVATIONS : requested
    COPIES ||--o{ LOANS : loaned_as
    RESERVATIONS ||--o| HOLDS : becomes
    COPIES ||--o{ HOLDS : reserved_as
```

部署范围仅包含一个本地 Flask 进程和一个 SQLite 文件。开发、测试和演示使用不同数据库文件；生产多实例部署不属于第一版。

## 能力到架构映射

| 能力 | 实现位置 | 约束 |
| --- | --- | --- |
| 身份与权限（FR-1、FR-2） | `auth.py`、`routes.py` | AD-4、AD-5、AD-7 |
| 检索与馆藏（FR-3、FR-4） | `services.py`、`routes.py` | AD-1、AD-2 |
| 借阅与归还（FR-5 至 FR-9） | `services.py`、`db.py` | AD-2、AD-3、AD-6 |
| 预约队列（FR-10 至 FR-13） | `services.py`、`db.py` | AD-3、AD-6 |
| 管理功能（FR-14 至 FR-16） | `services.py`、`routes.py` | AD-1、AD-5 |
| 质量验证（NFR-1 至 NFR-5） | `tests/`、`scripts/` | AD-7、AD-8 |

## 延后决策

- 真实校园统一身份认证：等待学校协议和属性契约。
- PostgreSQL 或其他服务端数据库：只有多实例或更高写并发需求出现时再评估。
- 后台任务和外部通知：第一版使用按需过期处理且不发送通知。
- 多校区、灾备和云部署：不属于课程演示的运行边界。

