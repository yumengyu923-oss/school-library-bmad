# 学校图书馆借阅管理系统

本仓库是“软件项目管理”课程的 BMAD-Method 作业，选题为学校图书馆借阅管理系统。3 个 Epic、15 个 Story 的代码、自动化审查和实验 A 已完成；规划产物位于 `_bmad-output/`。所有 Story 暂时保持 `review`，因为最终人工演示验收和 10 分钟录屏尚未完成。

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
| 学生（预约演示） | `student2` | `student2123` |
| 学生（队列演示） | `student3` | `student3123` |
| 管理员 | `admin` | `admin123` |

数据库初始化命令可以重复执行，不会删除已有数据，也不会创建重复演示账户。三个学生账号用于在录屏中演示借阅、多人预约与保留顺延，不代表真实部署的账号方案。

登录后首页提供书目检索：题名和作者支持大小写无关的部分匹配，完整 ISBN 会先移除空格和连字符再精确匹配；空查询显示每页最多 20 条的书目列表。初始化会加入 8 条明确标注的课程演示书目。

点击检索结果中的题名可以查看书目详情和实体馆藏副本。启用且没有有效借阅的副本显示“可借”，存在有效借阅时显示“已借出”；停用副本显示“已停用”且不计入可借数量。

学生可在书目详情页借阅具体的“可借”副本。借阅在显式事务中完成，成功后副本显示“已借出”，应还时间为借出 UTC 时间后 30 天；已借出、已停用或为他人保留的副本不能借阅。每名学生最多同时持有 5 条有效借阅，且不能同时借阅同一书目的多个副本。

当前借阅人可在同一书目详情页归还副本。归还会写入 UTC 时间而不删除历史记录；没有预约时，启用副本立即恢复“可借”，并释放借阅上限和同书限制名额；存在预约队列时，同一事务为队首生成 24 小时保留。其他学生不会看到该借阅的归还入口。

学生登录后可从顶部“我的借阅”进入个人记录页，在“当前借阅”和“历史借阅”之间切换；页面只按当前会话用户查询，不接受客户端指定其他学生。

管理员可从管理首页进入“全部借阅记录”，按有效、已归还或逾期筛选。有效表示尚未归还；逾期表示尚未归还且应还时间严格早于页面查询时的当前 UTC 时间。

当书目没有可借副本时，学生可从详情页加入预约队列。系统按预约创建 UTC 时间、预约 ID 的升序计算位置；有可借副本、已有同书有效借阅或已有同书有效预约时会拒绝创建。学生可从顶部“我的预约”查看实时位置并取消自己的有效预约。副本归还时会在同一事务中为队首保留该副本 24 小时，页面显示条码与 UTC 截止时间；保留学生可在截止前借阅。相关预约或借阅操作会按需清理过期保留：原预约记为过期，并把同一副本顺延给下一位 24 小时；没有后续队列时副本恢复公开可借。

管理员可从“管理首页”新增书目，也可在任一书目详情页编辑书目、新增馆藏副本或停用当前启用的副本。题名、作者和 ISBN 必填；ISBN 可带空格或连字符，但必须是校验位正确且标准化后未被使用的 ISBN-10 或 ISBN-13。馆藏条码去除首尾空白后必填且全局唯一。系统不会删除副本；存在有效借阅或预约保留的副本不能停用。

## 测试

```powershell
uv run pytest -q
```

测试数据库创建在 pytest 临时目录中，不会写入 `instance/library.db`。

2026-11-26 增补多人演示账户后，216 项全量测试通过（117.48s），认证定向测试 17 项通过（8.90s）。20 个独立连接竞争同一副本的测试连续 10 次通过；详细证据见 [`final-acceptance-report.md`](_bmad-output/implementation-artifacts/final-acceptance-report.md)。

复现书目检索性能证据：

```powershell
uv run python scripts/benchmark_search.py
```

脚本使用临时数据库生成 5,000 条数据，预热后执行 100 次登录态 HTTP 检索，并将环境、测量方法和最近秩 p95 写入 `_bmad-output/implementation-artifacts/search-performance-report.md`；不会修改演示数据库。

## 课程交付证据

- [`decision-log.md`](decision-log.md)：19 条关键决策，其中 18 条明确修改或否决智能体输出。
- [`retrospective.md`](retrospective.md)：项目复盘、实验 A 度量表、三问结论和实验 B 教师豁免说明。
- [`experiment-a-report.md`](_bmad-output/implementation-artifacts/experiment-a-report.md)：干净对照组、首次失败复现、返工、五项指标和结论；X 的历史会话轮数无法可靠还原，明确标注而未猜测。
- [`experiment-a-control-y.zip`](_bmad-output/implementation-artifacts/experiment-a-control-y.zip)：Y 最终代码证据，SHA-256 为 `15E5AD2AEFF790158DAF5308CB7C12755ACD510D82C1E71092C63D5B700E6C09`。
- [`traceability-matrix.md`](_bmad-output/implementation-artifacts/traceability-matrix.md)：FR/NFR→ADR→Story→测试矩阵，含两条评分抽查链。
- [`demo-script.md`](_bmad-output/implementation-artifacts/demo-script.md)：10 分钟演示顺序、账号切换和录屏检查项。
- [`final-acceptance-report.md`](_bmad-output/implementation-artifacts/final-acceptance-report.md)：已完成验证、剩余人工门槛和最终完成判定。
- [`sprint-status.yaml`](_bmad-output/implementation-artifacts/sprint-status.yaml)：真实 Story 状态；人工验收前不批量改为 `done`。

实验 B 不实施：操作者明确说明已获老师批准豁免。仓库不生成虚假的变更请求或影响分析；最终提交时建议附教师批准截图。

## AI 使用声明

本项目允许并使用 AI 辅助。规划与实现基于 BMad Method 6.12.4，使用 OpenAI Codex 桌面环境、PowerShell、Git 与 pytest；AI 参与需求拆分、文档初稿、实现、测试设计和代码审查，操作者负责选题纠正、阶段批准、实验 B 豁免事实确认及最终人工验收。关键取舍记录在 [`decision-log.md`](decision-log.md)。当前仓库和命令行未暴露可核实的精确模型版本，最终提交前必须由操作者从产品界面填写真实版本，不能猜测或写成“最新版”。关键会话应以导出或截图形式随作业保留。

## 最终完成标志

只有同时满足以下条件才可把项目声明为完成：按照演示脚本完成并记录人工验收；10 分钟录屏可回放；精确模型版本和实验 B 豁免证明已附；15 个 Story 才从 `review` 转为 `done`，3 个 Epic 同步转为 `done`。实验 A、实现和自动化证据已就绪，但这些人工门槛尚未全部满足。
