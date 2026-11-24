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

## 测试

```powershell
uv run pytest -q
```

测试数据库创建在 pytest 临时目录中，不会写入 `instance/library.db`。

## AI 使用声明

本项目允许并使用 AI 辅助。规划与实现基于 BMad Method 6.12.4；模型与工具版本、关键会话和人工否决记录将在最终 `decision-log.md` 与 `retrospective.md` 中统一列明。
