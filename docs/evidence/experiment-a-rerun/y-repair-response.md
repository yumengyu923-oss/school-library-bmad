# 第二轮实现者回复

已修复三点：成功反馈显示实际保存的应还日期时间及UTC；borrow_copy新增可选now，带时区转UTC秒精度、无时区在写前拒绝；BUSY/LOCKED转领域Conflict并回滚，其他故障仍安全500。仅运行tests/test_borrowing.py，15通过，未运行更广测试。
