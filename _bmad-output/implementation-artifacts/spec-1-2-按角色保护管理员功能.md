---
title: 'Story 1.2：按角色保护管理员功能'
type: 'feature'
created: '2026-11-24'
status: 'done'
route: 'oneshot'
review_loop_iteration: 0
baseline_commit: '311c9d3e0bfc66e3b3f1db70ff1d7fe454204eea'
context:
  - '{project-root}/_bmad-output/implementation-artifacts/epic-1-context.md'
  - '{project-root}/_bmad-output/planning-artifacts/project-context.md'
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** 当前系统能识别学生和管理员角色，但没有统一的服务端管理员权限边界；后续管理页面若各自判断角色，容易遗漏或分叉。

**Approach:** 新增可复用的 `admin_required` 装饰器和受保护的 `/admin/` 首页。未登录请求先进入登录流程，学生请求返回 403，管理员正常访问；导航入口只向管理员显示，但不作为安全控制。

</frozen-after-approval>

## Implementation Notes

- 复用 `library_app/auth.py` 每请求加载的 `g.user`，装饰器不得相信表单、查询参数或客户端会话中的角色。
- 新建 `library_app/admin.py` 蓝图和 `library_app/templates/admin/index.html`，只提供管理功能入口壳，不提前实现书目或馆藏写入。
- 更新 `library_app/__init__.py` 注册管理员蓝图；更新 `base.html` 仅为管理员显示管理入口。
- 新建 `tests/test_admin_auth.py` 覆盖：匿名访问先登录、学生 GET 返回 403 且不泄露页面、管理员 GET 返回 200、学生调用测试专用受保护写路由时视图不执行且数据库不变。
- 验证命令：`uv run pytest tests/test_admin_auth.py -q` 与 `uv run pytest -q`。
- 实现采用单一 `admin_required` 装饰器：匿名用户保留安全的原始路径进入登录，已登录非管理员统一 `abort(403)`，角色只读取 `g.user`。
- 管理员首页只提供权限边界的可见证据；测试通过专用写路由证明学生请求在进入视图函数前被拒绝，数据库角色保持不变。
- 盲审后抽取匿名跳转共享函数，新增中文 403 页面，并补管理员被降权或删除后的下一请求行为测试；管理员空状态不再暴露内部 Story 编号。
- 审查修复后 `uv run pytest tests/test_admin_auth.py -q` 为 6 项通过，`uv run pytest -q` 为 23 项通过。

## Review Triage Log

| ID | Verdict | Route | Evidence |
| --- | --- | --- | --- |
| BH-01 | medium | patch | `login_required` 与 `admin_required` 复制匿名跳转逻辑，未来修复安全跳转时可能再次分叉；抽取 `_redirect_to_login` 统一处理。 |
| BH-02 | medium | patch | 学生越权实际落入 Flask 默认英文 403 页，不符合项目中文反馈和统一错误页面要求；增加应用级中文 403 模板。 |
| BH-03 | medium | patch | 通用测试已证明每请求重载用户，但没有锁定管理员路由在降权/删除后的行为；补两个管理员边界回归测试。 |
| BH-04 | false | reject | 本故事按 BMAD `oneshot` 路由生成，流程明确要求删除 Boundaries、I/O、Tasks 等章节；冻结 Intent 与 Implementation Notes 已覆盖小变更契约。 |
| BH-05 | false | reject | one-shot 流程规定实现和审查期间保持 `in-progress`，只有审查分类与修复完成后才设置规格 `done`、sprint `review`，当前状态符合顺序。 |
| BH-06 | low | patch | 管理员空状态向最终用户暴露 Story 编号且容易失效；直接改为稳定的“功能正在建设中”。 |
