# 需求—架构—Story—验证追溯矩阵

生成日期：2026-11-26；本轮复核：2026-11-30

本矩阵把 `PRD.md` 的 FR/NFR、`architecture.md` 的 ADR、`epics.md` 的 Story 与实际测试证据连接起来。测试名称均可在仓库中直接检索，未用“功能正常”代替可验证断言。

## 功能需求覆盖

| 需求 | 主要 ADR | Story | 主要自动化证据 | 结论 |
| --- | --- | --- | --- | --- |
| FR-1 登录与退出 | ADR-006 | 1.1 | `test_student_can_log_in_and_session_only_contains_user_id`、`test_logout_clears_session_and_protected_page_requires_login` | 通过 |
| FR-2 角色保护 | ADR-005、ADR-006 | 1.2 | `test_student_cannot_execute_admin_write_view`、`test_admin_role_downgrade_takes_effect_on_next_request` | 通过 |
| FR-3 书目检索 | ADR-001、ADR-008 | 1.3 | `test_title_and_author_search_are_casefolded_and_stably_sorted`、`test_complete_formatted_isbn_uses_exact_isbn_mode`、`test_empty_query_is_paginated_to_twenty_and_links_keep_query`、性能脚本 | 通过 |
| FR-4 详情与副本状态 | ADR-003、ADR-005 | 1.4 | `test_detail_shows_book_summary_and_stably_sorted_copy_states`、`test_book_without_copies_has_zero_counts_and_empty_state`、`test_detail_marks_held_copy_reserved_and_excludes_it_from_available` | 通过 |
| FR-5 原子借阅 | ADR-003、ADR-004、ADR-005、ADR-008 | 2.1 | `test_student_borrows_available_copy_and_detail_shows_due_date`、`test_twenty_independent_connections_compete_for_one_copy`、`test_active_loan_unique_index_is_database_backstop` | 通过 |
| FR-6 借阅上限 | ADR-004、ADR-005 | 2.2 | `test_student_with_five_active_loans_cannot_borrow_sixth`、`test_return_releases_fifth_slot_for_another_book`、`test_two_connections_compete_for_last_student_slot` | 通过 |
| FR-7 同书限制 | ADR-003、ADR-004、ADR-005 | 2.2 | `test_student_cannot_borrow_second_copy_of_same_book`、`test_returned_history_does_not_count_toward_limit_or_same_book` | 通过 |
| FR-8 归还 | ADR-004、ADR-005、ADR-007 | 2.3、3.3 | `test_student_returns_own_active_loan_and_copy_becomes_available`、`test_repeated_return_is_conflict_and_keeps_original_timestamp`、`test_return_assigns_first_reservation_and_exact_24_hour_hold` | 通过 |
| FR-9 个人借阅记录 | ADR-001、ADR-005、ADR-006 | 2.4 | `test_current_loans_show_required_fields_in_stable_order`、`test_history_shows_returned_record_and_current_excludes_it`、`test_forged_user_parameter_is_ignored_and_other_student_is_not_exposed` | 通过 |
| FR-10 加入预约 | ADR-004、ADR-005、ADR-007 | 3.1 | `test_student_reserves_book_without_available_copy`、`test_available_copy_rejects_reservation_and_suggests_borrowing`、`test_duplicate_active_reservation_is_rejected` | 通过 |
| FR-11 查看/取消预约 | ADR-004、ADR-005、ADR-006、ADR-007 | 3.2、3.4 | `test_personal_reservation_shows_dynamic_queue_position`、`test_cancelling_queue_head_updates_next_position`、`test_cancelling_held_reservation_reassigns_same_copy_for_24_hours` | 通过 |
| FR-12 归还后保留 | ADR-003、ADR-004、ADR-007、ADR-008 | 3.3 | `test_return_assigns_first_reservation_and_exact_24_hour_hold`、`test_active_hold_unique_indexes_are_database_backstops`、`test_concurrent_returns_allocate_distinct_reservations_and_copies` | 通过 |
| FR-13 保留借阅与过期 | ADR-004、ADR-007、ADR-008 | 3.4 | `test_holder_borrows_before_expiry_and_completes_reservation`、`test_exact_expiry_expires_original_and_assigns_same_copy_to_next`、`test_concurrent_use_of_same_hold_creates_exactly_one_loan` | 通过 |
| FR-14 维护书目 | ADR-003、ADR-004、ADR-005 | 1.5 | `test_admin_creates_book_and_search_and_detail_use_derived_values`、`test_admin_edit_updates_search_and_detail_without_moving_copies`、`test_duplicate_isbn_edit_rolls_back_all_fields` | 通过 |
| FR-15 维护副本 | ADR-003、ADR-004、ADR-005 | 1.6、2.1、3.3 | `test_admin_creates_active_copy_and_detail_counts_update`、`test_duplicate_barcode_is_global_and_rolls_back`、`test_admin_cannot_deactivate_copy_with_active_hold` | 通过 |
| FR-16 全部借阅记录 | ADR-001、ADR-005、ADR-006 | 2.5 | `test_admin_active_filter_shows_all_unreturned_with_required_fields`、`test_admin_overdue_filter_uses_current_utc_and_excludes_returned`、`test_admin_loans_rejects_anonymous_and_student_without_data` | 通过 |

## 非功能需求覆盖

| 需求 | 方法与证据 | 2026-11-30 结果 | 结论 |
| --- | --- | --- | --- |
| NFR-1 并发一致性 | `test_twenty_independent_connections_compete_for_one_copy`；每个线程使用独立连接；连续执行 10 次 | 10/10 通过，每次恰好 1 个成功 | 通过 |
| NFR-2 检索性能 | `scripts/benchmark_search.py`；临时数据库 5,000 条，预热 10 次，登录态 HTTP 测量 100 次，最近秩 p95 | p95=2.785ms，阈值≤300ms | 通过 |
| NFR-3 身份与数据保护 | `test_demo_passwords_are_hashed`、统一登录错误、学生越权、角色降级、删除用户、安全 404/500 | 全量测试通过 | 通过 |
| NFR-4 可运行性 | 全新临时 Git 克隆；按 README 执行 `uv sync`、`init-db`、`flask run`；HTTP 访问 `/` | 依赖同步+初始化 2.85s；首页 302 到 `/auth/login?next=/`，最终 200 | 通过 |
| NFR-5 可验证性 | 本矩阵、15 份 Story 规格、218 项自动化测试、性能报告、演示脚本 | FR-1～FR-16 均有测试；NFR-1～4 均有证据 | 自动化覆盖通过；委托AI浏览器验收已执行 |

## 评分抽查链 1：FR-3 书目检索

1. **PRD：** FR-3 定义题名/作者大小写无关部分匹配、完整 ISBN 标准化精确匹配、每页最多 20 条；NFR-2 定义 5,000 条、100 次、p95≤300ms。
2. **架构：** ADR-001 选服务端渲染单体；ADR-008 要求 HTTP 性能测量并记录数据量和百分位。
3. **Story：** Story 1.3 把输入/输出矩阵、稳定排序、分页、特殊字符和安全失败翻译为验收标准。
4. **实现：** `catalog.py` 读取派生检索列；路由保留查询参数；模板呈现分页和空状态；脚本建立隔离临时数据库。
5. **验证：** `tests/test_catalog.py` 覆盖搜索、排序、分页、特殊字符、故障与最近秩；`search-performance-report.md` 记录 p95=2.785ms。

## 评分抽查链 2：FR-12 归还后生成预约保留

1. **PRD：** FR-12 要求归还时按队列顺序给第一条有效预约生成保留、非保留学生不可借、并发下队列稳定；NFR-1 要求跨连接一致性。
2. **架构：** ADR-003 把书目与具体副本分开；ADR-004 要求 `BEGIN IMMEDIATE` 与唯一部分索引；ADR-007 固定 `(created_at, id)` 队列和按需过期。
3. **Story：** Story 3.3 明确 24 小时保留、同一事务关闭借阅/切换预约/插入 hold，并禁止停用或他人借阅。
4. **实现：** `return_loan` 在一个事务中完成三项写入；`reservation_holds` 对活动 copy 与 reservation 建唯一部分索引；目录查询把有效 hold 推导为 reserved。
5. **验证：** `test_return_assigns_first_reservation_and_exact_24_hour_hold`、`test_hold_insert_failure_rolls_back_return_and_queue_transition`、`test_concurrent_returns_allocate_distinct_reservations_and_copies` 直接验证正常、回滚和并发路径。

## 说明

- “通过”仅表示实现、自动化和可复现测量达标，不代替课堂人工演示。
- 本轮逐条AC、实验A受控复跑已完成；10分钟录屏由用户另行完成，详情由 `final-acceptance-report.md` 单独跟踪。

## 2026-11-30集成与验收补充

- FR-13/ADR-007/Story3.4：排队学生借到新增同书副本，同事务完成本人queued预约，避免冗余保留。`tests/test_reservation_completion.py::test_queued_student_borrowing_added_copy_completes_queue_and_frees_next` 与 `test_queue_completion_failure_rolls_back_new_loan_and_queue_state` 已通过。
- CTX-02维护提交例外：对应原D-015与精确截止/故障回滚用例，文档已同步既有实现。
- 全部62条AC→本轮通过测试的机器可读账位于 `docs/evidence/process/acceptance-index.json`；完整验收说明见 `docs/process/acceptance-records.md`。
- 2026-11-30：218通过；独立连接20竞争连续10/10；检索p95=2.785ms；本轮10张截图。历史性能1.699ms保存在historical报告，不能混用环境数字。
- 本轮技术验收执行者为委托AI，不能视作组员签名或教师课堂认可。录像明确未完成，属于用户排除项。
