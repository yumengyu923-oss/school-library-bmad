# 学校图书馆借阅管理系统 · BMAD课程项目

项目采用BMAD Method完成需求、架构、Story实施、评审与验证。当前包含3 Epic、15 Story；本轮AI技术验收已完成，录屏由用户另行完成，实验B按教师允许免做。团队成员：于孟雨（2601027179）、胡颖（2601027180）；演示由胡颖讲解。交付状态见 [SUBMISSION.md](SUBMISSION.md)。

## 交付状态

项目已发布至 [于孟雨的GitHub仓库](https://github.com/yumengyu923-oss/school-library-bmad)。讲解视频已由团队录制，时长约9分05秒，见 [讲解视频](video/讲解视频.mp4)（可下载播放）。远端CI以最新提交的Actions运行结果为准。完整索引见[SUBMISSION.md](SUBMISSION.md)。

## 快速启动

前提：Python3.13、uv。依赖版本锁定在uv.lock。

```powershell
uv sync --frozen
uv run flask --app library_app init-db
uv run flask --app library_app run
```

打开 http://127.0.0.1:5000 。`init-db`可重复执行，不删除或覆盖已有业务数据。首次运行需下载依赖；本轮干净本地克隆安装、两次初始化与HTTP启动合计7.108秒（warm uv缓存），证据见 `docs/evidence/test-runs/clean-start.json`，缓存条件单独披露。

完成依赖安装后，也可使用虚拟环境运行：

```powershell
.\.venv\Scripts\python.exe -m flask --app library_app init-db
.\.venv\Scripts\python.exe -m flask --app library_app run
```

### 演示账户

| 角色 | 用户名 | 密码 |
|---|---|---|
| 学生 | student | student123 |
| 学生 | student2 | student2123 |
| 学生 | student3 | student3123 |
| 管理员 | admin | admin123 |

只用于本地课程演示；真实部署账户/校园SSO不在本项目范围。密码由Werkzeug哈希保存。未设置LIBRARY_SECRET_KEY时使用进程随机开发密钥，重启会失去旧会话；不要提交真实密钥。

## 实现范围

学生可检索书目、查看副本、借阅和归还、查看个人历史、加入/取消预约、领取24小时保留；管理员可维护书目和副本、查看借阅记录。30天借期、5本上限和24小时保留属于课程假设。所有时间使用UTC，队列按创建时间及ID排序。

同副本有效借阅由显式事务和数据库唯一部分索引保护。排队学生借到新增同书副本时同步完成排队预约，避免冗余保留。过期按相关操作触发清理，不依赖后台任务。采购、罚款、通知、真实SSO、多馆部署均不做。

## 验证与本轮结果

```powershell
uv run pytest -q
uv run python scripts/benchmark_search.py
uv run python scripts/verify_delivery.py
```

- 2026-11-30最终回归：218 passed in 483.84s；其中新增2项集成回归。
- 20个独立连接竞争同副本：连续10/10通过，每次1成功、19冲突、1有效借阅。
- 5000条书目，预热10次、测量100次登录态Flask测试客户端HTTP请求：p95=2.785ms，阈值300ms。该计时不包含真实网络/浏览器渲染。
- 62条AC逐条关联通过用例，实际浏览器验收截图10张。
- 接手首跑213通过3失败，固定测试时钟后闭环；原失败输出保留，不覆盖为成功。

CI配置在 `.github/workflows/verify.yml`，覆盖Windows与Ubuntu；尚未验证远端GitHub Actions运行，不能把配置文件当成CI已通过。

## 十类必交产物索引

| 产物 | 入口 |
|---|---|
| Product Brief | [_bmad-output/planning-artifacts/product-brief.md](_bmad-output/planning-artifacts/product-brief.md) |
| PRD | [16 FR、5 NFR](_bmad-output/planning-artifacts/PRD.md) |
| Architecture | [8 ADR及否决理由](_bmad-output/planning-artifacts/architecture.md) |
| Epics + Stories | [3 Epic / 15 Story](_bmad-output/planning-artifacts/epics.md)，[实现规格目录](_bmad-output/implementation-artifacts/) |
| Project Context | [14条实施规则](_bmad-output/planning-artifacts/project-context.md) |
| Sprint Status | [技术验收状态](_bmad-output/implementation-artifacts/sprint-status.yaml)，[本轮迁移账](docs/evidence/process/story-transitions.json) |
| 源码 + 测试 | [library_app](library_app/)、[tests](tests/)、[运行证据](docs/evidence/test-runs/) |
| Decision Log | [27条记录](decision-log.md)，[来源审计](docs/process/decision-provenance.md) |
| Retrospective | [项目复盘](retrospective.md)，[实验A](_bmad-output/implementation-artifacts/experiment-a-report.md) |
| README + 演示 | 本页；[演示脚本](_bmad-output/implementation-artifacts/demo-script.md)；[已录制的讲解视频](video/讲解视频.mp4) |

## 过程与协作

- [团队分工与真实贡献边界](docs/process/team-roles.md)
- [接手与原始基线](docs/process/handover.md)
- [真实历史时间线](docs/process/historical-timeline.md)
- [本轮收尾迭代](docs/process/sprint-plan.md)
- [工作项](docs/process/work-items.md)
- [62条AC验收](docs/process/acceptance-records.md)
- [FR/NFR→ADR→Story→测试](_bmad-output/implementation-artifacts/traceability-matrix.md)
- [当前就绪审查](docs/process/readiness-review.md)

原22次提交统一署名项目组，本轮新增提交署名Codex AI Integration。没有伪造个人历史提交、会议或签名；历史双Sprint仪式证据不足，不能由现在的整理替代。

## 实验A与B

实验A本轮使用完全相同任务和代码基线，X提供完整BMAD上下文，Y仅口述，干净会话实现后统一评审。X1轮、Y2轮；首轮无修改通过率100%对0%；等价规则命中0对2；实质ADR冲突0对0；done后返工0对0。各1样本，不作普遍/因果结论；协议搭建和共同评审器适配失误完整披露。

实验B：按教师允许免做，记为不适用。

## AI使用声明

详见 [AI-USAGE.md](AI-USAGE.md)。原项目BMad Method6.12.4、历史精确模型未知；本轮Codex系统标识GPT-6，更细子版本不可见。AI参与规划复核、代码修复、测试、独立评审、浏览器验收和文档整理。用户授权范围并确认免做与仓库地址。AI执行不冒充学生亲自执行，关键请求、回复摘录、测试、截图与事件账已保留。
