# 学校图书馆借阅管理系统

本仓库是“软件项目管理”课程的 BMAD-Method 作业。当前实现从 Story 1.1 开始逐步构建，规划产物位于 `_bmad-output/`。

## 环境

- Python 3.13
- [uv](https://docs.astral.sh/uv/)

## 安装与启动

```powershell
uv sync
uv run flask --app library_app init-db
uv run flask --app library_app run --debug
```

浏览器打开 `http://127.0.0.1:5000`。

未设置 `LIBRARY_SECRET_KEY` 时，应用会为当前进程生成随机开发密钥。若希望重启后保留登录会话，可在启动前设置一个本地环境变量；不要把真实密钥提交到仓库。

## 课程演示账户

以下凭据只用于本地课程演示，不能用于真实部署：

| 角色 | 用户名 | 密码 |
| --- | --- | --- |
| 学生 | `student` | `student123` |
| 管理员 | `admin` | `admin123` |

数据库初始化命令可以重复执行，不会删除已有数据，也不会创建重复演示账户。

登录后首页提供书目检索：题名和作者支持大小写无关的部分匹配，完整 ISBN 会先移除空格和连字符再精确匹配；空查询显示每页最多 20 条的书目列表。初始化会加入 8 条明确标注的课程演示书目。

点击检索结果中的题名可以查看书目详情和实体馆藏副本。当前尚未实现借阅和预约，因此启用副本显示“可借”，停用副本显示“已停用”且不计入可借数量；后续借阅故事会扩展状态来源。

管理员可从“管理首页”新增书目，也可在任一书目详情页编辑书目、新增馆藏副本或停用当前启用的副本。题名、作者和 ISBN 必填；ISBN 可带空格或连字符，但必须是校验位正确且标准化后未被使用的 ISBN-10 或 ISBN-13。馆藏条码去除首尾空白后必填且全局唯一。系统不会删除副本；借阅或预约期间的停用限制将在对应流通故事建立数据模型后加入。

## 测试

```powershell
uv run pytest -q
```

测试数据库创建在 pytest 临时目录中，不会写入 `instance/library.db`。

复现书目检索性能证据：

```powershell
uv run python scripts/benchmark_search.py
```

脚本使用临时数据库生成 5,000 条数据，预热后执行 100 次登录态 HTTP 检索，并将环境、测量方法和最近秩 p95 写入 `_bmad-output/implementation-artifacts/search-performance-report.md`；不会修改演示数据库。

## AI 使用声明

本项目允许并使用 AI 辅助。规划与实现基于 BMad Method 6.12.4；关键人机决策、实验 B 教师豁免说明和当前可核实的工具信息记录在 [`_bmad-output/decision-log.md`](_bmad-output/decision-log.md)。当前会话未向仓库暴露可核实的精确模型版本，最终提交前须由操作者从产品界面核对补入，不能猜测。最终复盘将记录在 `retrospective.md`。
