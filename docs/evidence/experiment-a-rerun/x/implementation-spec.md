---
title: 实验A复跑X：原子借阅
status: in-progress
route: dispatch
baseline_commit: e4350f4e9b72549c59912bfd4a49622ccfa3a19d
context:
  - 'D:/研究生/课程/计算机工程训练/2026.11.30/bmad-library-agile-project/docs/evidence/experiment-a-rerun/x/context/PRD.md'
  - 'D:/研究生/课程/计算机工程训练/2026.11.30/bmad-library-agile-project/docs/evidence/experiment-a-rerun/x/context/architecture.md'
  - 'D:/研究生/课程/计算机工程训练/2026.11.30/bmad-library-agile-project/docs/evidence/experiment-a-rerun/x/context/project-context.md'
  - 'D:/研究生/课程/计算机工程训练/2026.11.30/bmad-library-agile-project/docs/evidence/experiment-a-rerun/x/context/story-2-1.md'
---
# Intent
在现有学校图书馆项目中实现一次原子借阅：已登录学生能借阅可借馆藏副本，应还时间为借出后30天；同一副本同时只能借出一次。管理员不能通过学生入口借书，也不能停用已借副本。请实现并测试，保持原有功能。沿用项目现有接口习惯。

# Execution context
唯一工作目录：D:\研究生\课程\计算机工程训练\2026.11.30\bmad-library-agile-project\docs\evidence\experiment-a-rerun\x。只能读取/修改该目录；不得查看 y、父项目实现、公共评审用例或其他历史输出。使用 Python D:\研究生\课程\计算机工程训练\2026.11.30\bmad-library-agile-project\.venv\Scripts\python.exe，以该目录为 cwd。不得调用 git（它会发现父仓库）；不要安装依赖，不做远端操作，不启动子代理。只实现 Story 2.1，不提前做借阅上限、归还、预约等其他故事。完成后报告新增测试、结果和限制；不要自行做最终审批。

# Tasks & Acceptance
- 使用附带的 PRD、架构、project-context 和 Story 规格实现借阅，并为规则添加必要测试。
- Given 学生与可借副本，when 借阅成功，then 唯一借阅、UTC时间及30天应还日期正确。
- Given 20独立连接竞争，when 全部结束，then 恰一成功，数据库恰一有效记录。
- Given 匿名/管理员/不可借/不存在副本，when 调用，then 身份和数据边界成立。
- Given 管理员停用已借副本，when 调用，then 拒绝且状态不变。
- 保持前序故事测试兼容。
