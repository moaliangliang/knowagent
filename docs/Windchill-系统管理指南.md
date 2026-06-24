文档已创建完成。

**文件路径**: `/Users/maoliangliang/workspace/knowagent/docs/Windchill-系统管理SOP.md`

**文档概要**:

- 文档编号 PISX-SOP-SYS-023, 版本 A1
- 全文约 42,000 字，涵盖 11 个主要章节
- 包含实际可执行的 bash/sql/xconfmanager 命令（可直接复制使用）

**章节内容**:

| 章节 | 要点 |
|------|------|
| 概述 | 文档编号、管理范畴定义、术语表 |
| 后台进程管理 | Scheduler 架构、5 种队列的监控和清理、5 个常见后台任务的详细操作 |
| 日志管理 | 日志文件体系、knowagent 日志查询命令、级别配置与动态调整、轮转配置 |
| 性能监控 | JVM 监控、Oracle 监控（表空间/TOP SQL/等待事件）、基准指标阈值表 |
| 定时任务 | 4 个内置任务详细说明、自定义任务注册（Shell 和 knowagent 两种方式）、Cron 表达式参考 |
| 系统首选项 | 4 类关键首选项表格、查看/修改方式（knowagent/界面/xconfmanager）、Preferences vs Properties 区别 |
| 健康检查 | 日/周/月检查清单、knowagent 一键检查命令、自动化 Shell 脚本 |
| 备份与恢复 | 三层面备份策略（配置/数据库/Vaults）、expdp 和 RMAN 脚本、备份验证 |
| 常见问题 | 14 个 QA，覆盖启动失败、队列卡死、磁盘满、性能下降、索引损坏、内存泄漏等 |
| 命令汇总 | 6 类 knowagent 命令速查表 |
| 附录 | 日志路径表、xconfmanager 命令表、默认端口列表 |
