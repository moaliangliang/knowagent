---
name: clone-sop-a7
description: Windchill 克隆系统 SOP 更新到 A7 版本，含完整回滚方案、Oracle 优化、自动化工具集成
metadata:
  type: project
---

Windchill 系统克隆 SOP（PISX-SOP-SYS-001）已从 A6 升级到 A7，改量包括：

**文档 `docs/Windchill-克隆系统SOP.md` 新增内容：**
- 架构概览图（源→目标双栏）
- 完整回滚方案（含 DROP USER 和恢复步骤）
- Oracle 字符集验证与配置
- 导入后统计信息收集（DBMS_STATS）
- 防火墙、DNS、hosts 网络配置
- SSL 证书处理说明
- Worker Agent 重新配置
- 第三方系统集成更新清单
- 克隆后巡检清单（T+1 天）
- 风险等级与耗时预估表
- 附录：自动化工具速查、文件清单
- 故障排查表从 5 条扩展到 20+ 条

**工具代码 `backend/app/agent/tools.py` 修复：**
- 修复 expdp 命令被 `echo` 包裹导致不执行的 bug → 改为生成 .bat 脚本，提示手动执行
- 修复 vault 查询语句写错（`oh` 变量与 sqlplus 拼接错误）
- 新增 `db_schema`、`oracle_home` 参数，不再硬编码
- 新增 WRS 配置导出步骤
- 新增命令执行结果检查（returncode）
- 改进输出格式，添加进度指示和错误捕获

**Why:** 原 SOP 缺少数据库优化、回滚方案、网络配置等关键环节，工具代码有执行 bug。A7 版本覆盖完整克隆生命周期，减少误操作风险。

**How to apply:** SOP 可直接使用；工具代码通过 knowagent 的 `windchill_system_clone()` 调用。
