# AI 使用声明与执行记录

## 工具与模型

原项目记载使用OpenAI Codex与BMad Method 6.12.4；历史精确模型版本未归档，不猜测。本轮为Codex环境中的GPT-6（系统标识），更细服务版本未公开。实验X/Y均为无历史上下文的新实现子代理，未指定模型覆盖，继承相同父模型配置。

本轮使用PowerShell、Git、Python3.13.5、SQLite3.49.1、Flask3.1.3、Werkzeug3.1.9、pytest9.2.0、uv0.13.10及浏览器控制工具。依赖由uv.lock锁定。实际机器信息见 `docs/evidence/test-runs/environment.json`。

## AI参与范围

AI读取作业和已有材料、复核需求/架构/决策、实现边界修复、编写回归测试、运行命令与浏览器验收、补做实验A、整理过程和复盘。用户负责授权范围、确认实验B免做与提供仓库地址。团队分工见团队说明；AI工作不冒充学生亲自执行。

## 独立上下文与评审

| 标识 | 工作 | 留存材料 |
|---|---|---|
| `/root/architecture_audit` | 跨Story架构/状态机只读复核 | 集成回归及spec-close-queued-reservation-on-borrow |
| `/root/process_audit` | 决策来源、历史时间线和实验首版静态检查 | docs/process三份审计、experiment-a-rerun/static-review.md |
| `/root/queue_fix_review` | 修复的独立盲审 | 修复spec中的逐项结论 |
| `/root/experiment_x` | 完整BMAD上下文实现 | x-invocation、首版ZIP、回复和事件账 |
| `/root/experiment_y` | 仅业务口述实现及一轮返修 | y-invocation、首版/最终ZIP、返修请求/回复和事件账 |

不同AI上下文不等于不同真人，未把子代理计为学生组员。实验目录隔离依赖指令，不是OS级隔离。

## 会话证据与诚实边界

本轮保存实际实施请求、关键回复摘录、独立审查结果、原始命令输出、机器可读事件账和截图；这些是本轮留存材料，不声称拥有完整产品级聊天导出。原项目未附的历史原始会话仍缺失。决策标签数量与有原始finding支持的案例分开，见 `docs/process/decision-provenance.md`。

不编造精确模型版本、组员签名、老师截图、历史双Sprint会议、GitHub推送或CI成功。此前AI未执行录屏；团队现已录制并提供video/讲解视频.mp4，录制成果归团队。
