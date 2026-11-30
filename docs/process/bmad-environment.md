# BMAD执行环境与复现边界

原项目携带BMAD Method6.12.4安装文件，核心为bmm。安装器工具目录_bmad和.agents按原.gitignore忽略，课程产物_bmad-output全部进入版本控制。

本轮实际使用本地bmad-build渲染快照处理集成修复的oneshot实施/独立盲审，采用干净实施代理交接补做实验A；bmad-retrospective按headless模式显式复盘Epic1/2/3，调用其git_evidence.py和sprint_status.py生成Git统计、detect结果与retro状态更新。配置解析的prepend/append/persistent_facts均为空；不声称执行了不可用的bmad-review入口，代码镜头按有界独立审查替代并披露。

工作流原文件SHA-256与调用入口见 `docs/evidence/process/bmad-workflow-ledger.json`，这些摘要用于识别本轮使用的版本，不是完整聊天导出或历史人类审批证明。项目本身按README运行不依赖BMAD安装器。继续开发时使用同版本BMAD并载入当前PRD、架构和project-context；日期目录内旧规划为原始快照，根规范文件为当前版本。

未使用bmb自定义工作流加分项，不虚构加分产物。实验B按用户确认免做；视频由用户另行完成。
