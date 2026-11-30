# 提交状态与索引

目标仓库：https://github.com/huy059916-lab/bmad-library-agile-project

## 当前结论

本地技术交付已完成验证：代码与修复、十类产物中的非视频部分、实验A、需求追溯、决策来源审计、15 Story技术验收及复盘。实验B允许免做，视频由用户另行完成。

**尚不能宣称全部课程交付已完成：** 未认证访问目标仓库返回404，普通推送实际失败，错误为无法交互取得GitHub凭据，尚未证明远端上传成功；历史课堂门禁与两次Sprint会议记录未完整归档。团队成员为于孟雨（2601027179）、胡颖（2601027180），实际贡献依据提交与成果认领。

## 交付复核表

| 项目 | 状态 | 入口 |
|---|---|---|
| Product Brief / PRD / Architecture / Epics / Context | 已核查及必要同步 | _bmad-output/planning-artifacts/ |
| 决策日志 | 原19+本轮8=27；来源等级分开 | decision-log.md、decision-provenance.md |
| 原始失败、修复与最终回归 | 218通过；失败保留 | docs/evidence/test-runs/ |
| 15 Story AC | 62条通过，AI执行 | docs/process/acceptance-records.md |
| Sprint状态 | 本轮逐Epic review→技术done | sprint-status.yaml、story-transitions.json |
| 实验A | 配对复跑完成，方法局限披露 | experiment-a-report.md |
| 实验B | 教师允许免做，用户确认来源 | 复盘范围说明 |
| Epic与项目复盘 | 已完成，外部缺口跟踪 | retrospective.md、epic-*-retro文件 |
| 本地启动与交付结构 | 可复现检查 | clean-start.json、verify_delivery.py |
| 团队分工 | 于孟雨、胡颖；职责与贡献归属见分工表 | team-roles.md |
| 录屏 | 本轮排除，未录制 | demo-script.md |
| GitHub发布/远端CI | 尚未验证成功 | 下方发布说明 |

## 发布

本地Git保留全部原历史及本轮分阶段提交，origin已配置为目标地址。请先确认仓库存在、账号有权限，使用Git正常登录；不要在聊天里提供密码或token。若远端为空，运行 `scripts/publish.ps1`；脚本只做普通推送，不强推、不覆盖已有分支。远端已有内容时先fetch并核对，脚本会停止。

交付ZIP是源码和证据副本，不含运行库、环境、缓存或密钥。独立Git bundle保留全部提交，可以用 `git clone bmad-library-agile-project.bundle bmad-library-agile-project` 恢复历史，再配置远端。不要以一次“上传全部文件”替代原Git历史。

## 团队实际需补的信息

成员工作认领、若存在的历史课堂/双Sprint记录。没有的历史保留缺失说明，不倒填签名、会议、教师截图或精确历史模型版本。


## 本轮最终验证摘要

干净本地克隆（不复制环境和运行数据库）安装、两次幂等初始化及HTTP启动合计7.108秒；使用warm uv缓存，不能代表冷网络下载耗时。21项交付结构检查通过，首版X/Y快照与清单SHA-256逐文件核对通过，当前交接文档链接无缺失。普通推送认证失败日志为 `docs/evidence/process/github-push-retry.log`；没有强推，也未改变远端。
