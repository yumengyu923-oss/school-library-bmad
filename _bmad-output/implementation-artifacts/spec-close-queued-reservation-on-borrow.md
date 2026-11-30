---
title: '借阅成功时关闭同书排队预约'
type: 'bugfix'
created: '2026-11-30'
status: 'done'
route: 'oneshot'
baseline_commit: '88493f600064b852a73909eb99606de67417e450'
---

<frozen-after-approval reason="用户授权完成除录屏外的作业；依据现有 FR-7、FR-10、FR-13 修复已复现边界">

## Intent

**Problem:** 学生排队后管理员新增同书副本，学生借阅新副本成功，原 queued 预约却仍留在队列。原副本归还时会给已持有同书的学生生成无法领取的保留，阻塞其他排队者。

**Approach:** 成功借阅任何同书可借副本时，在同一事务中把本人该书 queued 预约置为 completed。保留人仍必须借指定副本；借阅失败不得完成预约，数据库异常须整体回滚。不改变新增副本的分配策略，不增加新功能或迁移。

</frozen-after-approval>

## Implementation Notes

- 采用项目 `bmad-build` 6.12.4 oneshot 路径；修复范围为借阅事务与跨 Story 集成回归测试，没有未决意图或不可逆操作。
- 独立 AI 复核已在临时数据库复现：queued 学生借新副本后仍 queued，旧副本归还后错误变 held，再借被同书限制拒绝。
- 先增加回归用例并保存失败输出，再修复；评审、定向回归、最终全量结果随后追加。
- 回归首跑因用例遗漏 Flask app_context 失败；该搭建错误保留于 `docs/evidence/test-runs/queue-test-harness-error.log`。修正搭建后两条业务回归均失败，见 `queue-regression-red.log`。
- 最小实现只在借阅事务内更新本人的同书 queued 预约，没有新增副本自动优先分配策略；后续队首分配与故障回滚均有断言。
- 定向测试发现原有三个保留用例依赖真实日历：固定了测试默认时钟，显式注入时间仍原样处理；未修改运行时的过期规则。
- 独立审查 `/root/queue_fix_review` 检查改动及上下文，无可复现的未解决问题。审查要求的数量下限未凑造，保留其说明。
- 验证：`queue-and-clock-green.log` 为30通过；`pytest-final-2026-11-30.log` 为218通过（483.84s）；原始基线213通过3失败及首次定向27通过3失败均保留。
- 同步 FR-13、ADR-007、CTX-02，并修正浏览器发现的管理首页“后续故事提供”旧提示；本轮为 AI 执行，未冒充组员人工签署。

## Review Triage Log

- 独立盲审：未发现可行动缺陷；新更新限定本人/同书/queued，并与新借阅共用事务，测试覆盖顺延与回滚。没有为了达到发现数量而编造问题。
