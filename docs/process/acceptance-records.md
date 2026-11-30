# 15 Story 技术验收记录

日期：2026-11-30；执行者：受用户委托的Codex AI。依据为原Story冻结AC、本轮218项回归、独立审查和实际浏览器链路。这里没有三位学生、教师或真人的验收签名。技术完成与录屏/课堂最终验收分开。

本轮全量结果：218 passed in 483.84s；20独立连接竞争连续10/10通过；检索5000条/100次，p95=2.785ms。原基线213通过3失败、两条业务回归失败及所有修复输出保留。

## 逐条AC与通过证据

### Story 1.1

规格：[spec-1-1-使用演示账户登录和退出.md](../../_bmad-output/implementation-artifacts/spec-1-1-使用演示账户登录和退出.md)。

| AC | 预期结果 | 实际证据 | 结论 |
|---|---|---|---|
| AC-1 | Given 数据库已初始化演示账户，when 提交正确凭据，then 建立只含用户 ID 的会话并进入受保护首页，且数据库密码不是明文。 | `test_auth.py::test_student_can_log_in_and_session_only_contains_user_id`<br>`test_auth.py::test_demo_passwords_are_hashed` | 通过 |
| AC-2 | Given 用户名不存在或密码错误，when 登录失败，then 两种情况都返回相同提示且不建立会话。 | `test_auth.py::test_unknown_user_and_wrong_password_share_the_same_error` | 通过 |
| AC-3 | Given 用户已退出或从未登录，when 访问受保护首页，then 重定向到登录页。 | `test_auth.py::test_logout_clears_session_and_protected_page_requires_login` | 通过 |
| AC-4 | Given 初始化命令已经执行过，when 再次执行，then 命令成功且用户数量和已有数据不重复。 | `test_auth.py::test_initialization_is_idempotent` | 通过 |
| AC-5 | Given 测试运行，when 检查数据库路径，then 使用 pytest 临时目录而不是 `instance/library.db`。 | `test_auth.py::test_tests_use_temporary_database` | 通过 |

Story1.2采用oneshot规格，无单列AC；以下由冻结Intent及原6项测试提炼，明确为接手验收拆解。
### Story 1.2

规格：[spec-1-2-按角色保护管理员功能.md](../../_bmad-output/implementation-artifacts/spec-1-2-按角色保护管理员功能.md)。

| AC | 预期结果 | 实际证据 | 结论 |
|---|---|---|---|
| AC-1 | Given 匿名用户，when访问管理页面，then先进入登录流程。 | `test_admin_auth.py::test_anonymous_user_is_sent_to_login_before_admin_page` | 通过 |
| AC-2 | Given 学生，when直接GET/POST管理功能，then403且数据库不变。 | `test_admin_auth.py::test_student_cannot_view_admin_page_or_navigation`<br>`test_admin_auth.py::test_student_cannot_execute_admin_write_view` | 通过 |
| AC-3 | Given 管理员，when访问管理页，then成功并显示导航入口。 | `test_admin_auth.py::test_admin_can_view_admin_page_and_navigation` | 通过 |
| AC-4 | Given 管理员降权或删除，when下一请求，then权限立即更新。 | `test_admin_auth.py::test_admin_role_downgrade_takes_effect_on_next_request`<br>`test_admin_auth.py::test_deleted_admin_is_logged_out_before_admin_page` | 通过 |

### Story 1.3

规格：[spec-1-3-按题名-作者或-isbn-检索书目.md](../../_bmad-output/implementation-artifacts/spec-1-3-按题名-作者或-isbn-检索书目.md)。

| AC | 预期结果 | 实际证据 | 结论 |
|---|---|---|---|
| AC-1 | Given 书目题名或作者含大小写不同的目标片段，when 已登录用户检索，then 返回匹配项并按规范化题名、ID 稳定分页排序。 | `test_catalog.py::test_title_and_author_search_are_casefolded_and_stably_sorted`<br>`test_catalog.py::test_results_are_sorted_by_folded_title_then_id_across_pages` | 通过 |
| AC-2 | Given 完整 ISBN 含空格或连字符，when 用户检索，then 只返回标准化 ISBN 精确相同的书目。 | `test_catalog.py::test_complete_formatted_isbn_uses_exact_isbn_mode` | 通过 |
| AC-3 | Given 空查询和超过 20 条书目，when 打开首页或切换页码，then 每页不超过 20 条且分页链接保留原查询。 | `test_catalog.py::test_empty_query_is_paginated_to_twenty_and_links_keep_query` | 通过 |
| AC-4 | Given 查询含 SQL LIKE 特殊字符，when 执行检索，then 只匹配含这些字面字符的题名或作者，SQL 保持参数化。 | `test_catalog.py::test_like_special_characters_are_literal` | 通过 |
| AC-5 | Given 临时数据库含至少 5,000 条书目，when 性能脚本通过登录后的 HTTP 检索页执行至少 100 次测量，then 报告记录本机环境和最近秩 p95，且 p95 不超过 300ms。 | `test_catalog.py::test_benchmark_workload_validates_expected_results`<br>`test_catalog.py::test_percentile_nearest_rank_uses_one_based_ceiling_rank`；本轮性能报告p95=2.785ms | 通过 |

### Story 1.4

规格：[spec-1-4-查看书目和馆藏副本状态.md](../../_bmad-output/implementation-artifacts/spec-1-4-查看书目和馆藏副本状态.md)。

| AC | 预期结果 | 实际证据 | 结论 |
|---|---|---|---|
| AC-1 | Given 一个书目关联多个启用和停用副本，when 已登录用户打开详情，then 显示题名、作者、ISBN、全部副本数、仅启用副本的可借数，以及按条码和 ID 稳定排列的每个条码与状态。 | `test_book_detail.py::test_detail_shows_book_summary_and_stably_sorted_copy_states` | 通过 |
| AC-2 | Given 书目没有任何副本，when 用户打开详情，then 返回 200、显示总数 0、可借数 0 和明确空状态。 | `test_book_detail.py::test_book_without_copies_has_zero_counts_and_empty_state` | 通过 |
| AC-3 | Given 用户请求不存在的书目，when 详情查询执行，then 返回不包含数据库内部信息的中文 404。 | `test_book_detail.py::test_missing_book_returns_safe_chinese_404`<br>`test_book_detail.py::test_oversized_book_id_returns_safe_chinese_404` | 通过 |
| AC-4 | Given 初始化命令已经创建演示副本，when 重复执行或副本已有人工修改，then 不创建重复条码、不覆盖已有状态且命令成功。 | `test_book_detail.py::test_copy_seed_is_idempotent_and_preserves_existing_state` | 通过 |
| AC-5 | Given 详情查询发生 SQLite 异常，when 路由处理失败，then 返回安全 500 且不显示异常、SQL、路径或堆栈。 | `test_book_detail.py::test_detail_database_error_returns_safe_500` | 通过 |

### Story 1.5

规格：[spec-1-5-管理员新增和编辑书目.md](../../_bmad-output/implementation-artifacts/spec-1-5-管理员新增和编辑书目.md)。

| AC | 预期结果 | 实际证据 | 结论 |
|---|---|---|---|
| AC-1 | Given 管理员成功新增或编辑书目，when 随后按新题名、作者或标准化 ISBN 检索并打开详情，then 所有页面显示同一组已保存值。 | `test_book_management.py::test_admin_creates_book_and_search_and_detail_use_derived_values` | 通过 |
| AC-2 | Given 编辑已有馆藏副本的书目，when 保存有效修改，then 书目 ID 与全部 `copies.book_id` 关联保持不变。 | `test_book_management.py::test_admin_edit_updates_search_and_detail_without_moving_copies` | 通过 |
| AC-3 | Given 管理员工作台或管理员打开书目详情，when 查找维护入口，then 可进入新增或编辑表单；学生详情页不显示编辑入口。 | `test_book_management.py::test_admin_entry_points_are_visible_only_to_admin` | 通过 |

### Story 1.6

规格：[spec-1-6-管理员新增和停用馆藏副本.md](../../_bmad-output/implementation-artifacts/spec-1-6-管理员新增和停用馆藏副本.md)。

| AC | 预期结果 | 实际证据 | 结论 |
|---|---|---|---|
| AC-1 | Given 管理员为存在书目新增唯一条码副本，when 保存成功后返回详情，then 新副本显示为可借且馆藏总数、可借数量各增加 1。 | `test_copy_management.py::test_admin_creates_active_copy_and_detail_counts_update` | 通过 |
| AC-2 | Given 管理员停用启用副本或再次停用同一副本，when 返回书目详情，then 副本保持停用、总数不变且可借数量只减少一次。 | `test_copy_management.py::test_deactivate_copy_updates_available_once_and_is_idempotent` | 通过 |
| AC-3 | Given 学生或匿名用户直接调用任何副本维护入口，when 请求被处理，then 权限边界阻止数据库变更。 | `test_copy_management.py::test_anonymous_and_student_cannot_manage_copies` | 通过 |

### Story 2.1

规格：[spec-2-1-原子借阅一个可借馆藏副本.md](../../_bmad-output/implementation-artifacts/spec-2-1-原子借阅一个可借馆藏副本.md)。

| AC | 预期结果 | 实际证据 | 结论 |
|---|---|---|---|
| AC-1 | Given 学生借阅启用且未被借出的副本，when 原子事务提交，then 只创建一条 `returned_at IS NULL` 的借阅、应还日期为借出后 30 天且详情显示已借出。 | `test_borrowing.py::test_student_borrows_available_copy_and_detail_shows_due_date` | 通过 |
| AC-2 | Given 已借出或停用副本，when 学生直接或并发提交借阅，then 系统拒绝且不创建第二条有效借阅。 | `test_borrowing.py::test_borrowed_copy_rejects_second_loan_without_leaking_borrower`<br>`test_borrowing.py::test_inactive_copy_cannot_be_borrowed` | 通过 |
| AC-3 | Given 20 个独立连接竞争同一副本，when 全部调用结束，then 恰好一个成功、十九个领域冲突且数据库恰好一条有效借阅。 | `test_borrowing.py::test_twenty_independent_connections_compete_for_one_copy` | 通过 |
| AC-4 | Given 副本存在有效借阅，when 管理员直接请求停用，then 服务端拒绝并保持副本启用。 | `test_borrowing.py::test_admin_cannot_deactivate_copy_with_active_loan` | 通过 |

### Story 2.2

规格：[spec-2-2-执行借阅上限和重复借阅规则.md](../../_bmad-output/implementation-artifacts/spec-2-2-执行借阅上限和重复借阅规则.md)。

| AC | 预期结果 | 实际证据 | 结论 |
|---|---|---|---|
| AC-1 | Given 学生已有 5 条有效借阅，when 借阅另一可借书目，then 系统拒绝且有效借阅仍为 5 条。 | `test_borrowing_rules.py::test_student_with_five_active_loans_cannot_borrow_sixth` | 通过 |
| AC-2 | Given 学生已借目标书目的一个副本，when 借同书另一副本，then 系统拒绝且不创建第二条有效借阅。 | `test_borrowing_rules.py::test_student_cannot_borrow_second_copy_of_same_book` | 通过 |
| AC-3 | Given 学生少于 5 本且未借目标书目，when 目标副本可借，then 借阅按 Story 2.1 成功。 | `test_borrowing_rules.py::test_student_with_four_other_books_can_borrow_fifth` | 通过 |
| AC-4 | Given 学生已有 4 条有效借阅且两个请求并发使用最后名额，when 两个事务完成，then 最多一个成功且有效借阅不超过 5。 | `test_borrowing_rules.py::test_two_connections_compete_for_last_student_slot` | 通过 |

### Story 2.3

规格：[spec-2-3-归还自己的馆藏副本.md](../../_bmad-output/implementation-artifacts/spec-2-3-归还自己的馆藏副本.md)。

| AC | 预期结果 | 实际证据 | 结论 |
|---|---|---|---|
| AC-1 | Given 学生拥有有效借阅且当前书目没有预约，when 学生归还，then 同一事务写入归还时间，副本恢复可借。 | `test_returns.py::test_student_returns_own_active_loan_and_copy_becomes_available` | 通过 |
| AC-2 | Given 借阅已经归还，when 再次归还，then 系统拒绝且原归还时间不改变。 | `test_returns.py::test_repeated_return_is_conflict_and_keeps_original_timestamp` | 通过 |
| AC-3 | Given 借阅属于其他学生，when 当前学生尝试归还，then 系统拒绝且不泄露其他学生信息。 | `test_returns.py::test_student_cannot_return_another_students_loan_or_see_button` | 通过 |
| AC-4 | Given 归还后有效借阅低于 5 本，when 再借其他符合条件的副本，then 借阅成功。 | `test_returns.py::test_return_releases_fifth_slot_for_another_book` | 通过 |

### Story 2.4

规格：[spec-2-4-查看个人借阅记录.md](../../_bmad-output/implementation-artifacts/spec-2-4-查看个人借阅记录.md)。

| AC | 预期结果 | 实际证据 | 结论 |
|---|---|---|---|
| AC-1 | Given 学生有有效借阅，when 打开当前借阅页，then 显示书目、条码、借出日期和应还日期。 | `test_personal_loans.py::test_current_loans_show_required_fields_in_stable_order` | 通过 |
| AC-2 | Given 学生有已归还记录，when 切换历史，then 显示归还日期且该记录不计入当前数量。 | `test_personal_loans.py::test_history_shows_returned_record_and_current_excludes_it` | 通过 |
| AC-3 | Given 学生伪造请求参数尝试查看他人记录，when 页面查询，then 仍只按当前会话用户 ID 返回。 | `test_personal_loans.py::test_forged_user_parameter_is_ignored_and_other_student_is_not_exposed` | 通过 |
| AC-4 | Given 学生没有对应记录，when 打开页面，then 显示明确空状态。 | `test_personal_loans.py::test_empty_current_and_history_views_have_explicit_messages` | 通过 |

### Story 2.5

规格：[spec-2-5-管理员查看全部借阅记录.md](../../_bmad-output/implementation-artifacts/spec-2-5-管理员查看全部借阅记录.md)。

| AC | 预期结果 | 实际证据 | 结论 |
|---|---|---|---|
| AC-1 | Given 管理员登录，when 打开借阅记录页，then 显示学生标识、书目、条码、借出、应还和归还时间。 | `test_admin_loans.py::test_admin_active_filter_shows_all_unreturned_with_required_fields` | 通过 |
| AC-2 | Given 未归还且当前 UTC 晚于应还时间，when 筛选逾期，then 该记录出现在结果中。 | `test_admin_loans.py::test_admin_overdue_filter_uses_current_utc_and_excludes_returned` | 通过 |
| AC-3 | Given 管理员筛选有效或已归还，when 查询完成，then 只返回对应状态并按借出时间倒序。 | `test_admin_loans.py::test_admin_returned_filter_only_shows_history_and_return_time`<br>`test_admin_loans.py::test_admin_results_sort_by_borrowed_time_then_id_desc` | 通过 |
| AC-4 | Given 学生直接请求管理员借阅页，when 权限检查执行，then 返回 403 且不返回他人数据。 | `test_admin_loans.py::test_admin_loans_rejects_anonymous_and_student_without_data` | 通过 |

### Story 3.1

规格：[spec-3-1-无可借副本时加入预约队列.md](../../_bmad-output/implementation-artifacts/spec-3-1-无可借副本时加入预约队列.md)。

| AC | 预期结果 | 实际证据 | 结论 |
|---|---|---|---|
| AC-1 | Given 书目没有可借副本，when 学生创建预约，then 事务创建 queued 预约并按 `created_at ASC, id ASC` 计算位置。 | `test_reservations.py::test_student_reserves_book_without_available_copy` | 通过 |
| AC-2 | Given 书目存在可借副本，when 学生尝试预约，then 系统拒绝并提示直接借阅。 | `test_reservations.py::test_available_copy_rejects_reservation_and_suggests_borrowing` | 通过 |
| AC-3 | Given 学生已有该书有效预约，when 再次创建，then 唯一部分索引阻止重复且返回已在队列提示。 | `test_reservations.py::test_duplicate_active_reservation_is_rejected`<br>`test_reservations.py::test_active_reservation_unique_index_is_database_backstop` | 通过 |
| AC-4 | Given 学生已有该书有效借阅，when 创建预约，then 系统拒绝且队列不变。 | `test_reservations.py::test_active_loan_of_same_book_rejects_reservation` | 通过 |

### Story 3.2

规格：[spec-3-2-查看并取消自己的预约.md](../../_bmad-output/implementation-artifacts/spec-3-2-查看并取消自己的预约.md)。

| AC | 预期结果 | 实际证据 | 结论 |
|---|---|---|---|
| AC-1 | Given 学生存在 queued 预约，when 打开个人预约页，then 显示书目、创建时间和按 `created_at ASC, id ASC` 计算的位置。 | `test_personal_reservations.py::test_personal_reservation_shows_dynamic_queue_position` | 通过 |
| AC-2 | Given 学生取消自己的 queued 预约，when 事务提交，then 状态变 cancelled，后续队列位置连续更新。 | `test_personal_reservations.py::test_student_cancels_own_queued_reservation`<br>`test_personal_reservations.py::test_cancelling_queue_head_updates_next_position` | 通过 |
| AC-3 | Given 学生尝试取消其他学生预约，when 服务处理，then 拒绝且不泄露预约详情。 | `test_personal_reservations.py::test_other_student_cannot_cancel_or_see_reservation` | 通过 |

### Story 3.3

规格：[spec-3-3-归还后为队首生成预约保留.md](../../_bmad-output/implementation-artifacts/spec-3-3-归还后为队首生成预约保留.md)。

| AC | 预期结果 | 实际证据 | 结论 |
|---|---|---|---|
| AC-1 | Given 同书至少一条 queued 预约，when 副本归还，then 同一事务关闭借阅、选择队首、创建 24 小时保留并把预约改为 held。 | `test_reservation_holds.py::test_return_assigns_first_reservation_and_exact_24_hour_hold`<br>`test_reservation_holds.py::test_return_transaction_contains_loan_queue_and_hold_writes` | 通过 |
| AC-2 | Given 多条预约创建时间相同，when 选择队首，then 使用较小预约 ID。 | `test_reservation_holds.py::test_same_second_queue_uses_lower_reservation_id` | 通过 |
| AC-3 | Given 副本已保留，when 非保留学生借阅或管理员停用，then 拒绝且保留有效。 | `test_reservation_holds.py::test_active_hold_blocks_other_student_borrowing`<br>`test_reservation_holds.py::test_admin_cannot_deactivate_copy_with_active_hold` | 通过 |
| AC-4 | Given 学生拥有有效保留，when 打开个人预约页，then 显示馆藏条码和 UTC 截止时间。 | `test_reservation_holds.py::test_holder_personal_page_shows_barcode_and_utc_expiry_only_to_owner` | 通过 |

### Story 3.4

规格：[spec-3-4-完成预约借阅并处理过期保留.md](../../_bmad-output/implementation-artifacts/spec-3-4-完成预约借阅并处理过期保留.md)。

| AC | 预期结果 | 实际证据 | 结论 |
|---|---|---|---|
| AC-1 | Given 学生拥有尚未过期的保留且满足资格，when 借对应副本，then 同一事务创建借阅、预约 completed、保留 released。 | `test_reservation_completion.py::test_holder_borrows_before_expiry_and_completes_reservation` | 通过 |
| AC-2 | Given 保留到期且有 queued，when 相关操作开始，then 原预约 expired 且同副本按稳定队首顺延 24 小时。 | `test_reservation_completion.py::test_exact_expiry_expires_original_and_assigns_same_copy_to_next` | 通过 |
| AC-3 | Given 保留到期且无 queued，when 清理完成，then 副本公开可借。 | `test_reservation_completion.py::test_expired_hold_without_queue_no_longer_blocks_public_borrow` | 通过 |
| AC-4 | Given 学生取消自己的 held 且有人排队，when 提交，then 当前预约 cancelled 且同副本顺延。 | `test_reservation_completion.py::test_cancelling_held_reservation_reassigns_same_copy_for_24_hours` | 通过 |
| AC-5 | Given 保留人达到 5 本上限，when 借阅，then 409 且尚未到期保留不变。 | `test_reservation_completion.py::test_five_loan_limit_rejects_completion_but_preserves_hold` | 通过 |
| AC-6 | Given 两个请求并发使用同一保留，when 完成，then 仅一条新借阅。 | `test_reservation_completion.py::test_concurrent_use_of_same_hold_creates_exactly_one_loan` | 通过 |

## 浏览器验收实际观察

| 顺序 | 操作与实际结果 | 截图 |
|---|---|---|
| 1 | student登录成功，目录8条；检索Python得到1条 | 01-student-catalog.png |
| 2 | 借DEMO-003-A成功，应还时间2026-12-30T08:15:43Z，个人当前借阅有记录 | 02-borrow-success.png |
| 3 | student2预约位置1；student3预约位置2 | 03-queue-position.png |
| 4 | student归还，student2得到该条码24小时UTC保留 | 04-reservation-hold.png |
| 5 | student2取消，student3得到同一副本保留 | 05-hold-reassigned.png |
| 6 | student3点击“借阅保留副本”，成功且应还时间显示 | 06-held-loan-completed.png |
| 7 | 学生直接访问/admin/，显示无权访问 | 07-student-admin-denied.png |
| 8 | admin新增、编辑验收书目，新增QA-20261130-001再停用，可借数归0 | 08-admin-copy-maintenance.png |
| 9 | admin有效/已归还/逾期筛选正确，已归还显示归还时间，逾期为空 | 09-admin-returned-record.png |
| 10 | 重启并重新登录，管理首页显示当前馆藏维护入口说明 | 10-admin-current-copy.png |

截图位于 `docs/evidence/browser/`。过期边界、5本上限、独立连接并发、故障回滚和分页等复杂断言由本轮通过测试验证，不谎称在浏览器中等待24小时或手工触发全部故障。

## 发现、修复与复核

- 新增副本后queued预约残留：复现→两条回归先失败→事务内完成预约→独立盲审→30项定向通过→218项全量通过。
- 三个历史保留测试：真实日历已超过写死保留期，固定测试默认时钟，显式时间仍可注入；运行时过期语义不变。
- 浏览器首次对保留按钮使用普通“借阅”定位失败，读取实际页面后改用“借阅保留副本”；保留此操作说明，不当作软件缺陷。
- 管理首页“后续故事提供馆藏维护”的旧提示与实际功能不符，已更新并在浏览器复核。

## 技术完成结论

15个Story的逐条AC均有本轮通过证据；新集成问题已闭环。本轮按用户委托完成AI技术验收，状态可从review进入技术done；这不表示三位组员人工签署、教师课堂门禁通过、GitHub发布成功或视频完成。
