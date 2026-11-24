- source_spec: `D:\Users\yu\Desktop\软件项目管理\_bmad-output\implementation-artifacts\spec-1-3-按题名-作者或-isbn-检索书目.md`
  summary: Story 1.5 的统一书目写服务必须验证去除所有空白后的字段非空，并同步生成 `search_title`、`search_author` 与 `normalized_isbn`。
  evidence: Story 1.3 的只读模式允许直接 SQL 更新可见字段后派生列漂移，且 SQLite `trim()` 默认不能拒绝仅含制表符或换行的字段；冻结范围明确禁止在本故事提前实现管理员书目写入。
