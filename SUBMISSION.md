# 提交状态与索引

本次提交仓库：[学校图书馆借阅管理系统](https://github.com/yumengyu923-oss/school-library-bmad)

## 当前结论

项目已发布至于孟雨账号仓库；用户提供的PowerShell输出确认2026-11-30已将main从 `52b00fe` 更新至 `438bb23`，本地与origin/main同步。本地技术交付已有验证，涵盖代码与修复、BMAD规划和实施产物、实验A、需求追溯、决策来源审计、15 Story技术验收及复盘。实验B按教师允许免做。

团队成员：于孟雨（2601027179）、胡颖（2601027180）。于孟雨负责GitHub发布；胡颖负责GitHub内容打包整理和录屏讲解。详细职责见[团队分工](docs/process/team-roles.md)。

讲解视频已由团队录制，时长约9分05秒，存放于 [video/讲解视频.mp4](video/讲解视频.mp4)；远端CI结果需单独核对。历史课堂门禁和两次Sprint会议记录未完整归档，技术完成不替代课堂验收。

## 交付复核表

| 项目 | 状态 | 入口 |
|---|---|---|
| Product Brief / PRD / Architecture / Epics / Context | 已核查及同步 | [规划产物](_bmad-output/planning-artifacts/) |
| 决策日志 | 27条；来源分级说明 | [决策日志](decision-log.md)、[来源审计](docs/process/decision-provenance.md) |
| 回归测试 | 218通过；保留原始失败及修复证据 | [测试日志](docs/evidence/test-runs/) |
| 15 Story AC | 62条通过，AI执行 | [验收记录](docs/process/acceptance-records.md) |
| Sprint状态 | 按Epic完成技术验收迁移 | [状态](_bmad-output/implementation-artifacts/sprint-status.yaml)、[事件账](docs/evidence/process/story-transitions.json) |
| 实验A | 配对复跑完成，披露方法局限 | [实验报告](_bmad-output/implementation-artifacts/experiment-a-report.md) |
| 实验B | 教师允许免做 | [复盘](retrospective.md) |
| Epic及项目复盘 | 已完成技术复盘 | [项目复盘](retrospective.md)、[实现产物](_bmad-output/implementation-artifacts/) |
| 本地启动与交付结构 | 可复现检查通过 | [启动证据](docs/evidence/test-runs/clean-start.json)、[检查脚本](scripts/verify_delivery.py) |
| 团队分工 | 两人职责及贡献归属说明 | [团队分工](docs/process/team-roles.md) |
| GitHub发布 | 已完成；文档修正提交438bb23已推送 | [仓库](https://github.com/yumengyu923-oss/school-library-bmad) |
| 远端CI | 配置已提供，运行结果待核对 | [CI配置](.github/workflows/verify.yml) |
| 讲解录屏 | 已录制，约9分05秒；视频随项目发布 | [讲解视频](video/讲解视频.mp4)、[演示脚本](_bmad-output/implementation-artifacts/demo-script.md) |

## 后续提交

视频已放入仓库video目录，README已添加入口；将视频和文档普通提交后推送即可发布。远端CI是否通过以Actions实际运行结果为准。

本地已从随包bundle恢复原有main分支历史；上传时进入项目子目录，保留历史，采用普通推送，不强推。`scripts/publish.ps1`仅适用于首次发布空仓库。发布账号与历史提交作者分别记录，贡献以实际成果与提交认领。

## 证据范围

干净本地克隆安装、两次幂等初始化及HTTP启动合计7.108秒；使用warm uv缓存，不代表冷网络下载耗时。21项交付结构检查通过，实验X/Y首版快照与清单逐文件SHA-256核对通过。

历史认证失败日志保留为当时的过程证据，不表示当前发布仍受阻。个人贡献认领、历史课堂与双Sprint资料以已有真实记录为准，不补造历史事件或签署。技术验收执行者、AI工具和模型可见范围见[AI使用声明](AI-USAGE.md)。
