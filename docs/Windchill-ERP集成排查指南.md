# Windchill-ERP 集成排查指南

> 适用于 Windchill 与 SAP ERP（ECC / S/4HANA）通过 **ESI (Enterprise Systems Integration)** 进行物料/BOM/文档集成的排查与恢复。
> 文档版本：v1.0 | 更新日期：2026-06-24

---

## 目录

1. [概述与前置条件](#1-概述与前置条件)
2. [原理与架构](#2-原理与架构)
3. [配置检查与基础排查](#3-配置检查与基础排查)
4. [常见问题排查 (Q1-Q12)](#4-常见问题排查-q1-q12)
5. [数据库排查语句汇总](#5-数据库排查语句汇总)
6. [验证检查清单](#6-验证检查清单)
7. [knowagent 工具对应](#7-knowagent-工具对应)
8. [最佳实践](#8-最佳实践)
9. [参考资料](#9-参考资料)

---

## 1. 概述与前置条件

### 适用场景

- 物料（Part）从 Windchill 发布到 SAP ERP 失败或报错
- BOM 结构发布不完整或缺失层级
- ESI 队列积压，事务卡在 `pending` / `error` / `sent` 状态
- SAP 侧未收到 IDoc 或 IDoc 处于红灯状态
- Workgroup Manager 连接失败或服务未启动
- Windchill 升级后集成通道异常

### 前置检查清单

在进行任何排查之前，确认以下 12 项基本条件：

| # | 检查项 | 确认方法 | 预期结果 |
|---|---|---|---|
| 1 | ESI 模块已安装 | `windchill wt.oracle.esi.ESIProperties` 能正常加载 | 无 ClassNotFound 异常 |
| 2 | Windchill 服务正常运行 | `windchill status` | 所有服务 RUNNING |
| 3 | ERP 连接配置正确 | 检查 `wt.properties` / `esi.properties` 中的 ERP 连接参数 | 主机/端口/客户端 正确 |
| 4 | ERP 系统可达 | `telnet <erp_host> <erp_port>` 或 `ping` | 连接成功 |
| 5 | RFC 用户有效 | 在 SAP 端用 RFC 用户登录测试 | 登录成功，有适当权限 |
| 6 | TIBCO EMS / JMS 服务运行 | `tibemsadmin` 或检查 EMS 进程 | 服务运行中，队列可用 |
| 7 | Workgroup 服务运行 | 检查操作系统服务列表中 `Windchill Workgroup Manager` | RUNNING |
| 8 | 数据库连接正常 | `windchill wt.om.helpers.PrintServerInfo` | DB 连接 OK |
| 9 | ESI 调度器启用 | `windchill com.ptc.esi.services.ESISchedulerStatus` | Enabled |
| 10 | 磁盘空间充足 | `df -h` | 可用空间 > 20% |
| 11 | 时区/NTP 同步 | `date` 对比 Windchill 与 SAP 服务器时间 | 偏差 < 60 秒 |
| 12 | Windchill 版本与 ERP 集成补丁 | `windchill version` 并与 PTC 兼容性矩阵核对 | 版本兼容 |

### 相关文档交叉引用

- [Windchill ESI 管理员指南](https://www.ptc.com/en/support/article/CS303265)
- [SAP ERP IDoc 接口文档](https://help.sap.com/doc/saphelp_nw73/7.3.1/en-US/4e/52c5b8431f4ae1e10000000a42189d/content.htm)
- knowagent docs: `docs/Windchill-集成部署.md`, `docs/Windchill-REST接口文档.md`

---

## 2. 原理与架构

### ESI 集成架构（ASCII 示意）

```
┌─────────────────────────────────────────────────────────────────┐
│                        Windchill PDMLink                        │
│                                                                 │
│  ┌─────────┐    ┌──────────┐    ┌──────────┐    ┌───────────┐  │
│  │  Part    │───>│   ESI    │───>│  ESI     │───>│  Event    │  │
│  │  Update  │    │  Events  │    │  Queue   │    │ Listener  │  │
│  └─────────┘    └──────────┘    └──────────┘    └─────┬─────┘  │
│                    Windchill Domain                     │       │
└─────────────────────────────────────────────────────────┼───────┘
                                                          │
                                          ┌───────────────┴───────────────┐
                                          │   TIBCO EMS / JMS Provider    │
                                          │   (Queue: WT.ESI.QUEUE)       │
                                          └───────────────┬───────────────┘
                                                          │
                                          ┌───────────────┴───────────────┐
                                          │   ESI Gateway / Adapter       │
                                          │   (wt.esi.gateway.Gateway)    │
                                          └───────────────┬───────────────┘
                                                          │
                                          ┌───────────────┴───────────────┐
                                          │   ERP Connector / CPI-IS      │
                                          │   (IDoc / BAPI / SOAP)        │
                                          └───────────────┬───────────────┘
                                                          │
                                          ┌───────────────┴───────────────┐
                                          │        SAP ERP               │
                                          │   (ECC / S/4HANA)            │
                                          └───────────────────────────────┘
```

### 数据发布流程

```
用户触发发布 (Promote / Revise / Update)
        │
        ▼
Windchill 触发 ESI Event（PartChangeEvent / BOMChangeEvent）
        │
        ▼
ESI 创建 Transaction (ESI_TRANSACTION 表)
        │
        ▼
ESI Scheduler 轮询待处理事务（默认间隔 60 秒）
        │
        ▼
ESI 生成发布消息 → 写入 TIBCO EMS 队列
        │
        ▼
ESI Gateway 读取队列 → 转换格式 → 发送到 ERP
        │
        ▼
ERP 接收 → 创建/更新物料/BOM → 返回确认
        │
        ▼
ESI 更新 Transaction 状态 (sent → confirmed / error)
```

### 关键概念表

| 概念 | 说明 | 排查关注点 |
|---|---|---|
| **ESI Transaction** | Windchill 中记录每次数据发布的单元，存储在 `ESI_TRANSACTION` 表 | 状态(status)、重试次数(retry_count)、错误信息(error_message) |
| **IDoc** | SAP 中间件文档格式，用于在 SAP 系统间交换数据 | IDoc 状态（绿/黄/红灯）、端口配置、合作伙伴参数 |
| **BAPI** | SAP 业务对象 API，ESI Gateway 通过 BAPI 创建/修改 SAP 物料 | BAPI_RETURN 结构中的错误消息 |
| **TIBCO EMS** | 消息中间件，Windchill ESI 默认使用 EMS 作为 JMS Provider | 队列深度、消费者连接状态 |
| **Workgroup Manager** | Windchill 与 CAD 工具的集成管理器，也参与 ESI 数据发布 | 服务状态、日志级别 |
| **ESI Scheduler** | Windchill 后台调度器，负责轮询 ESI 队列并触发发送 | 调度间隔、启用/禁用状态 |

---

## 3. 配置检查与基础排查

### 3.1 ESI 模块安装检查

```bash
# 检查 ESI 模块是否加载
windchill wt.oracle.esi.ESIProperties

# 列出所有已注册的 ESI 服务
windchill com.ptc.esi.services.ESIServiceList

# 检查 ESI 调度器状态
windchill com.ptc.esi.services.ESISchedulerStatus

# 检查 ESI Event Listener 状态
windchill com.ptc.esi.services.ESIEventListenerStatus
```

### 3.2 ESI 配置文件检查

核心配置文件位于 `Windchill/site/site.wt.properties` 或 `Windchill/codebase/wt.properties`：

```properties
# ESI 主开关 - 必须为 true
wt.esi.enabled=true

# ESI Gateway 类型
wt.esi.gateway=com.ptc.esi.gateway.jms.JMSGateway

# JMS 提供者（TIBCO EMS）
wt.esi.jms.provider=tibco
wt.esi.jms.url=tcp://<ems_host>:<ems_port>
wt.esi.jms.queue=WT.ESI.QUEUE

# ERP 连接
wt.esi.erp.type=sap
wt.esi.erp.rfc.destination=<RFC_DEST_NAME>
wt.esi.erp.client=800

# 调度器间隔（秒）
wt.esi.scheduler.interval=60

# 重试次数
wt.esi.retry.max=5

# 是否启用异步模式
wt.esi.async.enabled=true
```

### 3.3 数据库表状态查询

```sql
-- ESI 事务表
SELECT * FROM ESI_TRANSACTION ORDER BY CREATE_TIMESTAMP DESC;

-- ESI 事务详细日志
SELECT * FROM ESI_TRANSACTION_LOG ORDER BY TIMESTAMP DESC;

-- ESI 配置表
SELECT * FROM ESI_CONFIGURATION;

-- 对象-事务关联表
SELECT * FROM ESI_OBJECT_TRANSACTION;
```

### 3.4 Workgroup 状态管理

```bash
# Windows 服务管理
net start "Windchill Workgroup Manager"
net stop "Windchill Workgroup Manager"
sc query "Windchill Workgroup Manager"

# Linux systemd
systemctl status wgm
systemctl restart wgm

# 日志位置
tail -f $WT_HOME/logs/wgm/wgm.log
tail -f $WT_HOME/logs/esi/esi.log
```

---

## 4. 常见问题排查 (Q1-Q12)

---

### Q1: Cannot reinclude 错误

**现象**：日志中出现 `Cannot reinclude object <OID>`，事务失败。

**原因**：Windchill 内部机制禁止在已删除对象的续期（reinclusion）操作中重新包含同一个对象，通常由 ESI 事务处理逻辑的锁竞争或状态不一致导致。

**排查步骤**：

```bash
# 1. 检查 ESI 日志
grep "Cannot reinclude" $WT_HOME/logs/esi/esi.log

# 2. 查找关联的事务
windchill com.ptc.esi.services.ESITransactionQuery -object <OID>
```

```sql
-- 3. 查询事务状态
SELECT * FROM ESI_TRANSACTION
WHERE OID LIKE '%<object_oid>%'
ORDER BY CREATE_TIMESTAMP DESC;
```

**解决方案**：

1. 手动删除卡住的事务记录：
   ```sql
   DELETE FROM ESI_OBJECT_TRANSACTION WHERE TRANSACTION_ID = '<tx_id>';
   DELETE FROM ESI_TRANSACTION WHERE ID = '<tx_id>';
   ```
2. 重新触发发布操作。
3. 若频繁出现，检查是否有并发发布流程冲突，建议串行化发布。

---

### Q2: 发布后无法删除对象

**现象**：对象已成功发布到 SAP，但用户仍无法删除 Windchill 中的对象，提示对象已被引用/发布。

**原因**：ESI 发布后未正确回写 `ESI_DELETE_ALLOWED` 标志，或对象被 ESI 作为已发布对象锁定。

**排查步骤**：

```sql
-- 检查对象的删除标志
SELECT ID, ESI_DELETE_ALLOWED, ESI_PUBLISH_STATUS
FROM ESI_TRANSACTION
WHERE OID LIKE '%<object_oid>%';

-- 检查对象上的锁
SELECT * FROM ESI_OBJECT_LOCK WHERE OID LIKE '%<object_oid>%';
```

**解决方案**：

1. 强制更新删除标志：
   ```sql
   UPDATE ESI_TRANSACTION SET ESI_DELETE_ALLOWED = 1
   WHERE OID LIKE '%<object_oid>%';
   ```
2. 清除对象锁：
   ```sql
   DELETE FROM ESI_OBJECT_LOCK WHERE OID LIKE '%<object_oid>%';
   ```
3. 通知用户此对象已从 SAP 侧手动删除，允许 Windchill 删除。

---

### Q3: BOM 行号强制要求

**现象**：发布 BOM 时失败，SAP 返回错误："BOM item number (行号) is required"。

**原因**：SAP BOM 要求每个 BOM 行必须有唯一行号（行项目编号），而 Windchill 中的 BOM 行如果没有显式设置行号则使用默认值，该默认值可能与 SAP 要求冲突。

**排查步骤**：

```bash
# 1. 检查 ESI 日志中的 BOM 消息内容
grep -A 20 "BOM" $WT_HOME/logs/esi/esi.log | grep -i "item\|line\|number"

# 2. 检查 BOM 的 XML 载荷
windchill com.ptc.esi.services.ESITransactionShow -id <tx_id>
```

**解决方案**：

1. 在 Windchill 中为 BOM 行设置唯一行号（建议使用 10, 20, 30... 序列）。
2. 或配置 ESI 映射规则，让 ESI 自动生成行号：
   ```properties
   wt.esi.bom.autonumber=true
   wt.esi.bom.number.start=10
   wt.esi.bom.number.increment=10
   ```
3. 如果 BOM 行数 > 99，需调整 SAP 侧 BOM 行号字段长度（标准为 4 位数字）。

---

### Q4: Workgroup 未启动/连接失败

**现象**：`Workgroup Manager` 服务无法启动或无法连接到 Windchill 服务器。ESI 发布失败。

**原因**：常见原因包括：
- Windchill 服务未完全启动
- WGM 端口被占用（默认 8080/8443）
- 配置文件损坏
- 证书过期（HTTPS 模式）
- Java 版本不兼容

**排查步骤**：

```bash
# 1. 检查 WGM 日志
tail -100 $WT_HOME/logs/wgm/wgm.log

# 2. 检查端口占用
ss -tlnp  # [Windows: netstat -ano] | grep 8080
ss -tlnp  # [Windows: netstat -ano] | grep 8443

# 3. 检查 WGM 配置文件
cat $WT_HOME/WGM/wgm.properties

# 4. 测试连接
telnet localhost 8080

# 5. 检查 Java 版本
$WT_HOME/WGM/jre/bin/java -version
```

**解决方案**：

1. 确保 Windchill 所有服务已启动：
   ```bash
   windchill status
   windchill start
   ```
2. 重启 WGM：
   ```bash
   # Windows
   net stop "Windchill Workgroup Manager" && net start "Windchill Workgroup Manager"
   # Linux
   systemctl restart wgm
   ```
3. 如果端口被占用，修改 `wgm.properties` 中的端口配置。
4. 证书问题：重新生成或导入正确证书。

---

### Q5: SAP 属性不匹配

**现象**：物料发布到 SAP 后，部分属性值不正确、丢失或格式异常。

**原因**：
- Windchill 端定义的属性未正确映射到 SAP 字段
- 属性值类型不匹配（如数字/日期格式）
- SAP 侧物料类型的要求属性未全部提供
- 单位转换问题

**排查步骤**：

```bash
# 1. 查看 ESI 映射配置
cat $WT_HOME/codebase/esi/sap_material_mapping.xml

# 2. 检查发送到 SAP 的原始 XML/JSON 载荷
windchill com.ptc.esi.services.ESITransactionShow -id <tx_id>
```

**解决方案**：

1. 修正属性映射配置 `sap_material_mapping.xml`。
2. 确保 SAP 侧物料类型的必填字段都已映射。
3. 配置单位转换表 `esi_unit_conversion.properties`。
4. 测试映射：使用小规模数据集先在测试环境验证。

---

### Q6: 物料重复发送

**现象**：同一个物料被多次发送到 SAP，导致 SAP 中创建重复物料号。

**原因**：
- ESI 事件触发过于频繁（如多次保存触发多个事件）
- 事务表中存在重复记录
- 网络超时导致 ESI 认为发送失败而重试，但 SAP 实际已收到

**排查步骤**：

```sql
-- 检查同一物料的重复事务
SELECT OID, COUNT(*), MIN(CREATE_TIMESTAMP), MAX(CREATE_TIMESTAMP)
FROM ESI_TRANSACTION
WHERE OID LIKE '%<part_oid>%'
GROUP BY OID
HAVING COUNT(*) > 1;

-- 检查事务去重逻辑
SELECT * FROM ESI_DEDUP_LOG WHERE OID LIKE '%<part_oid>%';
```

**解决方案**：

1. 删除重复的事务记录（保留最近的一条）：
   ```sql
   DELETE FROM ESI_TRANSACTION
   WHERE ID IN (
     SELECT ID FROM (
       SELECT ID, ROW_NUMBER() OVER (PARTITION BY OID ORDER BY CREATE_TIMESTAMP DESC) AS RN
       FROM ESI_TRANSACTION
       WHERE OID LIKE '%<part_oid>%'
     ) WHERE RN > 1
   );
   ```
2. 在 SAP 侧去重（增强 BAPI 的检查逻辑）。
3. 调整 ESI 事件去重间隔：
   ```properties
   wt.esi.dedup.interval=300
   ```
4. 增加网络超时时间以减少误重试。

---

### Q7: BOM 结构发布不完整

**现象**：BOM 发布到 SAP 后缺少某些子件或层级，顶层物料已创建但 BOM 为空或不完整。

**原因**：
- 递归发布深度限制
- 子件未达到发布生命周期状态
- 子件已被检出（Checked Out）导致 ESI 无法读取
- BOM 中存在已被修订/obsolete 的部件

**排查步骤**：

```bash
# 1. 检查 ESI 日志中 BOM 递归发布的情况
grep "BOM" $WT_HOME/logs/esi/esi.log | grep -i "recursion\|depth\|missing"

# 2. 检查子件状态
windchill com.ptc.esi.services.ESITransactionQuery -bom <top_part_oid>
```

```sql
-- 3. 查询已发布的事务列表，确认哪些子件被发布
SELECT DISTINCT OID FROM ESI_TRANSACTION
WHERE PARENT_OID LIKE '%<top_part_oid>%';
```

**解决方案**：

1. 增加 ESI BOM 递归深度：
   ```properties
   wt.esi.bom.max.depth=20
   ```
2. 确保所有子件已达到正确的生命周期状态（如 Released）。
3. 检出子件需先检入后再发布。
4. 使用 SAP 事务 CS01/CS02 单独手动创建缺少的 BOM 行。

---

### Q8: 事务积压堵塞

**现象**：ESI 队列大量事务堆积，新的事务无法及时处理，系统性能下降。

**原因**：
- ESI Gateway 处理能力不足
- SAP 系统处理缓慢或不可用
- 网络延迟
- 调度器间隔过长
- TIBCO EMS 队列未及时消费

**排查步骤**：

```sql
-- 1. 检查积压事务数量
SELECT STATUS, COUNT(*) AS CNT, MIN(CREATE_TIMESTAMP) AS OLDEST
FROM ESI_TRANSACTION
GROUP BY STATUS
ORDER BY CNT DESC;

-- 2. 检查最旧待处理事务
SELECT * FROM ESI_TRANSACTION
WHERE STATUS = 'pending'
ORDER BY CREATE_TIMESTAMP ASC
WHERE ROWNUM <= 10;
```

```bash
# 3. 检查 TIBCO EMS 队列深度
tibemsadmin -server tcp://<ems_host>:<ems_port> -user admin -password <pwd>
# 在 tibemsadmin 中执行: show queues WT.ESI.QUEUE

# 4. 检查当前 ESI 调度器工作线程
windchill com.ptc.esi.services.ESISchedulerStatus
```

**解决方案**：

1. 增加调度器工作线程数：
   ```properties
   wt.esi.scheduler.threads=5
   ```
2. 缩短调度间隔：
   ```properties
   wt.esi.scheduler.interval=30
   ```
3. 清理已确认或将过期的事务（确认 SAP 已接收）：
   ```sql
   DELETE FROM ESI_TRANSACTION WHERE STATUS = 'confirmed'
   AND CREATE_TIMESTAMP < SYSDATE - 30;
   ```
4. 如果 SAP 不可用，先暂停 ESI 队列，恢复后再启用。
5. 增加 TIBCO EMS 消费者以提高消费速度。

---

### Q9: ESI vs ERP Connector 架构差异

**现象**：团队在 ESI（旧版）和 ERP Connector（新版，Windchill 11+/12+）间切换时出现集成不稳定。

**原因**：两种架构的处理方式不同：
- **ESI**: 使用事务表 + 调度器轮询 + JMS 消息队列
- **ERP Connector**: 使用 Windchill 内置的 `ERPConnectionService` 实时代理，基于 REST/SOAP 直连 SAP

**排查步骤**：

```bash
# 1. 检查当前使用的集成方式
windchill com.ptc.esi.services.ESIServiceList

# 2. 检查 ERP Connector 服务
windchill ext.erpconnector.ERPConnectionService

# 3. 检查配置文件中是否同时启用两者
grep -i "esi\|erpconnector" $WT_HOME/codebase/wt.properties
```

**解决方案**：

1. 确认选择一种集成方式，不要同时启用两者（除非 PTC 官方明确支持）。
2. 如果从 ESI 迁移到 ERP Connector，按照 PTC 迁移步骤操作：
   ```bash
   # 迁移 ESI 未完成事务
   windchill ext.erpconnector.MigrateESITransactions
   ```
3. 彻底禁用不使用的集成方式：
   ```properties
   # 禁用 ESI（如果使用 ERP Connector）
   wt.esi.enabled=false
   ```

---

### Q10: 事务状态与实际不符

**现象**：事务显示为 `pending` 或 `sent`，但实际上 SAP 已成功接收并处理了数据。或者相反，事务显示 `error` 但 SAP 实际无问题。

**原因**：
- 网络超时导致确认消息未返回 Windchill
- TIBCO EMS 消息丢失或重复投递
- ESI Gateway 内部状态同步异常
- 数据库事务隔离级别问题

**排查步骤**：

```sql
-- 1. 查看事务的详细状态历史
SELECT * FROM ESI_TRANSACTION_LOG
WHERE TRANSACTION_ID = '<tx_id>'
ORDER BY TIMESTAMP;

-- 2. 检查重试计数
SELECT ID, STATUS, RETRY_COUNT, ERROR_MESSAGE
FROM ESI_TRANSACTION
WHERE ID = '<tx_id>';
```

```bash
# 3. 在 SAP 侧检查 IDoc 状态
# 通过 SAP GUI 运行 WE02 / WE05 (IDoc 列表)
# 或 WE09 (IDoc 搜索)
```

**解决方案**：

1. 手动纠正事务状态：
   ```sql
   UPDATE ESI_TRANSACTION SET STATUS = 'confirmed'
   WHERE ID = '<tx_id>'
   AND STATUS IN ('pending', 'sent');
   ```
2. 如果 SAP 未收到，重新发送事务：
   ```bash
   windchill com.ptc.esi.services.ESITransactionResend -id <tx_id>
   ```
3. 调整 JMS 消息确认模式，确保确认消息可靠传递。

---

### Q11: IDoc 不生成/被拒收

**现象**：Windchill 显示事务已成功发送（`sent`），但 SAP 侧未产生 IDoc，或 IDoc 状态为红色（错误）。

**原因**：
- SAP 端口配置不正确（WE21 检查端口）
- 合作伙伴参数（Partner Profile）未配置（WE20）
- RFC 目标配置错误（SM59）
- IDoc 类型/扩展不匹配

**排查步骤**：

```bash
# 1. 检查 Windchill 发出的消息格式
windchill com.ptc.esi.services.ESITransactionShow -id <tx_id>
```

通过 SAP GUI 排查（事务码）：

| 事务码 | 用途 |
|---|---|
| WE02/WE05 | 查看 IDoc 列表和状态 |
| WE09 | IDoc 搜索（按内容） |
| WE20 | 合作伙伴参数配置 |
| WE21 | 端口配置 |
| SM59 | RFC 目标配置 |
| BD87 | IDoc 重新处理 |
| WE19 | IDoc 测试工具 |

**解决方案**：

1. 在 SAP 中使用 WE02 找到失败 IDoc，查看状态记录定位错误。
2. 根据错误原因修复：
   - 端口问题：WE21 修正端口配置
   - 合作伙伴参数：WE20 添加/修正
   - 数据问题：修正 Windchill 端数据后重发
3. 使用 BD87 重新处理失败 IDoc。
4. 常见 IDoc 状态：
   - **30** (Processing...): 等待处理
   - **50** (Processed - Error): 处理出错
   - **51** (Processing - Error): 应用中出错
   - **64** (Data passed to app ok): 成功

---

### Q12: No ESI Event Listener 错误

**现象**：ESI 调度器运行但无事件被拾取，日志出现 "No ESI Event Listener"。

**原因**：
- ESI Event Listener 服务未注册或未启动
- 数据库中的 event listener 配置表损坏
- 对象更改时未正确触发 ESI 事件
- 监听器实现类缺失或 ClassNotFoundException

**排查步骤**：

```bash
# 1. 检查 ESI Event Listener 状态
windchill com.ptc.esi.services.ESIEventListenerStatus

# 2. 重新注册 ESI Event Listener
windchill com.ptc.esi.services.ESIEventListenerRegister

# 3. 检查监听器实现类
windchill wt.oracle.esi.ESIEventListenerList
```

```sql
-- 4. 检查 event listener 数据库记录
SELECT * FROM ESI_EVENT_LISTENER;
SELECT * FROM ESI_EVENT_LISTENER_MAP;

-- 5. 检查事件队列
SELECT * FROM ESI_EVENT_QUEUE ORDER BY CREATE_TIMESTAMP DESC;
```

**解决方案**：

1. 重新注册 Event Listener：
   ```bash
   windchill com.ptc.esi.services.ESIEventListenerRegister -force
   ```
2. 重启 ESI 服务：
   ```bash
   windchill stop -Dwt.esi.enabled=false
   windchill start
   ```
3. 如果 Register 失败，手动插入监听器记录：
   ```sql
   INSERT INTO ESI_EVENT_LISTENER (ID, NAME, CLASS_NAME, STATUS)
   VALUES (esi_event_listener_seq.NEXTVAL, 'ESIEventListener',
           'com.ptc.esi.services.ESIEventListener', 'ACTIVE');
   ```
4. 检查 `wt.esi.enabled=true` 是否配置在正确的 property 文件层级中。

---

## 5. 数据库排查语句汇总

### ESI 事务查询

```sql
-- 所有待处理事务
SELECT * FROM ESI_TRANSACTION WHERE STATUS = 'pending' ORDER BY CREATE_TIMESTAMP;

-- 所有错误事务
SELECT * FROM ESI_TRANSACTION WHERE STATUS = 'error' ORDER BY CREATE_TIMESTAMP DESC;

-- 事务数量统计
SELECT STATUS, COUNT(*) FROM ESI_TRANSACTION GROUP BY STATUS;

-- 按日期统计事务量
SELECT TRUNC(CREATE_TIMESTAMP) AS DAY, STATUS, COUNT(*)
FROM ESI_TRANSACTION
GROUP BY TRUNC(CREATE_TIMESTAMP), STATUS
ORDER BY DAY DESC;

-- 查找特定对象的事务
SELECT * FROM ESI_TRANSACTION
WHERE OID LIKE '%<object_number>%'
   OR OID LIKE '%<object_name>%';

-- 查找父级 BOM 关联的事务
SELECT * FROM ESI_TRANSACTION WHERE PARENT_OID LIKE '%<top_part_oid>%';
```

### Workgroup 心跳查询

```sql
-- Workgroup 连接心跳
SELECT * FROM WGM_HEARTBEAT ORDER BY LAST_HEARTBEAT DESC;

-- Workgroup 注册信息
SELECT * FROM WGM_REGISTRATION;
```

### 事务详细日志

```sql
-- 单个事务的状态变化历史
SELECT * FROM ESI_TRANSACTION_LOG
WHERE TRANSACTION_ID = '<tx_id>'
ORDER BY TIMESTAMP;

-- 获取错误的详细堆栈
SELECT * FROM ESI_TRANSACTION_LOG
WHERE TYPE = 'ERROR'
ORDER BY TIMESTAMP DESC;
```

### ESI 配置表

```sql
-- ESI 全局配置
SELECT * FROM ESI_CONFIGURATION;

-- ESI 映射配置
SELECT * FROM ESI_MAPPING_CONFIG WHERE ACTIVE = 1;

-- ESI 事件类型注册
SELECT * FROM ESI_EVENT_TYPE;
```

### 对象状态查询

```sql
-- 查询对象当前的 ESI 状态
SELECT OBJECT_ID, ESI_STATUS, LAST_PUBLISH_TIME
FROM ESI_OBJECT_STATUS
WHERE OBJECT_ID LIKE '%<object_oid>%';

-- 查询 ESI 锁定的对象
SELECT * FROM ESI_OBJECT_LOCK
WHERE LOCK_EXPIRY > SYSDATE;
```

### Oracle 特有

```sql
-- 查询大事务超时
SELECT * FROM ESI_TRANSACTION
WHERE STATUS = 'pending'
  AND CREATE_TIMESTAMP < SYSDATE - 1;

-- 查询序列值（Oracle）
SELECT ESI_TRANSACTION_SEQ.NEXTVAL FROM DUAL;

-- 清理归档日志
SELECT * FROM V$FLASH_RECOVERY_AREA_USAGE;
```

---

## 6. 验证检查清单

### 基础状态检查

- [ ] `windchill status` 所有服务 RUNNING
- [ ] `windchill com.ptc.esi.services.ESISchedulerStatus` 返回 Enabled
- [ ] `windchill com.ptc.esi.services.ESIEventListenerStatus` 返回 Active
- [ ] SAP 侧 RFC 连接测试成功 (SM59)
- [ ] SAP 侧 IDoc 端口正常 (WE21)
- [ ] TIBCO EMS 连接正常、队列有效
- [ ] Workgroup Manager 服务运行中
- [ ] 磁盘空间 > 20%

### 功能验证

- [ ] 单个物料发布 -> SAP 侧创建成功 (MM03 可查看)
- [ ] 多层 BOM 发布 -> SAP 侧 BOM 完整 (CS03 可查看)
- [ ] 物料更新 -> SAP 侧属性同步（数值、日期、文本）
- [ ] 物料删除 -> SAP 侧标记删除或删除
- [ ] ESI 事务状态流转: `pending` -> `sent` -> `confirmed`
- [ ] 错误事务重试后恢复
- [ ] IDoc 状态为 64 (Data passed to app ok) 或 53 (Application document posted)

### 故障恢复验证

- [ ] 重启 Windchill 后 ESI 自动恢复工作
- [ ] 重启 TIBCO EMS 后队列重建
- [ ] 数据库恢复后 ESI 事务一致性
- [ ] ESI 调度器在负载下无报错
- [ ] 长时间运行无事务积压

---

## 7. knowagent 工具对应

本项目的 knowagent 提供了 11 个与 Windchill-ERP 集成排查相关的工具。

### 工具映射表

| 序号 | 工具名称 | 对应排查场景 | 说明 |
|---|---|---|---|
| 1 | `check_esi_status` | Q1, Q4, Q12 | 检查 ESI 模块和 Event Listener 状态 |
| 2 | `get_esi_transactions` | Q1, Q8, Q10 | 查询 ESI 事务列表及状态 |
| 3 | `get_esi_transaction_detail` | Q1, Q3, Q5, Q10 | 获取单个事务的详细信息和日志 |
| 4 | `get_wgm_status` | Q4 | 检查 Workgroup Manager 状态 |
| 5 | `get_sap_idoc_status` | Q10, Q11 | 查询 SAP IDoc 状态 |
| 6 | `check_bom_integrity` | Q3, Q7 | 验证 BOM 结构完整性 |
| 7 | `get_esi_config` | Q3, Q5, Q6 | 获取 ESI 配置参数 |
| 8 | `get_tibco_ems_status` | Q8, Q10 | 检查 TIBCO EMS 队列状态 |
| 9 | `resend_esi_transaction` | Q1, Q10 | 重新发送指定事务 |
| 10 | `get_esi_performance_stats` | Q8 | 获取 ESI 性能统计 |
| 11 | `check_network_connectivity` | Q4, Q8 | 检查 Windchill-SAP 网络连通性 |

### 使用示例

```python
# 示例：检查 ESI 状态并通过 knowagent 工具获取事务详情
from knowagent.windchill import ESIClient

client = ESIClient()

# 1. 检查 ESI 整体状态
status = client.check_esi_status()
print(f"ESI 状态: {status}")

# 2. 获取最近的失败事务
transactions = client.get_esi_transactions(status="error", limit=10)
for tx in transactions:
    print(f"事务 {tx.id}: {tx.error_message}")

# 3. 查看单个事务详情
detail = client.get_esi_transaction_detail(tx_id="123456")
print(f"载荷大小: {len(detail.payload)} bytes")

# 4. 检查 BOM 完整性
bom_result = client.check_bom_integrity(part_number="10000001")
print(f"完整: {bom_result.is_complete}")
if not bom_result.is_complete:
    print(f"缺失子件: {bom_result.missing_items}")

# 5. 重新发送失败事务
client.resend_esi_transaction(tx_id="123456")

# 6. ESI 配置完整性检查
config = client.get_esi_config()
required_keys = ["wt.esi.enabled", "wt.esi.jms.url", "wt.esi.gateway"]
for key in required_keys:
    assert key in config, f"缺少配置: {key}"
```

---

## 8. 最佳实践

| # | 最佳实践 | 说明 |
|---|---|---|
| 1 | **配置版本管理** | 将 `wt.properties`、`esi.properties` 等配置文件纳入版本管理（Git），记录每次变更 |
| 2 | **定期清理事务表** | 对已确认超过 30 天的事务定期归档/删除，避免表数据膨胀影响查询性能 |
| 3 | **监控告警** | 为 ESI 积压（>100 条 pending）、SAP IDoc 失败设置告警阈值 |
| 4 | **测试优先** | 所有 ESI 配置变更先在测试环境验证，使用测试 SAP 客户端 (Client 100/200) |
| 5 | **文档化映射** | 每个属性映射关系做文档记录，包括 Windchill 字段 -> SAP 字段 -> 类型转换逻辑 |
| 6 | **备份 ESI 配置** | 每次修改 ESI 配置前备份数据库中的 `ESI_CONFIGURATION` 表 |
| 7 | **使用专用 RFC 用户** | 为 Windchill ESI 创建专用 SAP RFC 用户，不与人共享，便于审计 |
| 8 | **IDoc 归档策略** | SAP 侧配置 IDoc 归档策略，避免 IDoc 表膨胀影响 SAP 性能 |
| 9 | **版本兼容性检查** | 每次 Windchill 版本升级前，查阅 PTC 兼容性矩阵确认 ESI 版本兼容 |
| 10 | **变更窗口** | 重大 ESI 配置变更安排在变更窗口，通知所有相关方，准备好回滚方案 |

---

## 9. 参考资料

### PTC 官方文档

| 文档 | 链接 |
|---|---|
| Windchill ESI 管理指南 | https://www.ptc.com/en/support/article/CS303265 |
| Windchill ERP Connector 指南 | https://www.ptc.com/en/support/article/CS349482 |
| Windchill 与 SAP 集成最佳实践 | https://www.ptc.com/en/support/article/CS257641 |
| ESI Transaction Troubleshooting | https://www.ptc.com/en/support/article/CS185044 |
| Workgroup Manager 安装配置 | https://www.ptc.com/en/support/article/CS183726 |

### SAP 官方文档

| 文档 | 事务码 | 链接 |
|---|---|---|
| IDoc 接口文档 | WE02 / WE05 | https://help.sap.com/doc/saphelp_nw73 |
| RFC 目标配置 | SM59 | https://help.sap.com/doc/abapdocu |
| 合作伙伴参数 | WE20 | https://help.sap.com/doc/saphelp_nw73 |
| IDoc 测试 | WE19 | https://help.sap.com/doc/saphelp_nw73 |
| 物料主数据 BAPI | BAPI_MATERIAL_SAVEDATA | https://help.sap.com/doc/bapi |

### 本仓库相关文档

- `docs/Windchill-集成部署.md` — Windchill 整体集成部署方案
- `docs/Windchill-REST接口文档.md` — Windchill REST API 参考
- `docs/Windchill-ERP部署检查清单.md` — 部署前详细检查清单

### PTC 技术支持 CS 编号

| CS 编号 | 标题 |
|---|---|
| CS303265 | ESI 管理配置指南 |
| CS349482 | ERP Connector 配置指南 |
| CS257641 | Windchill-SAP 集成最佳实践 |
| CS185044 | ESI 事务排查 |
| CS183726 | Workgroup Manager 安装 |
| CS204292 | TIBCO EMS 配置 |
| CS278391 | ESI Event Listener 故障恢复 |

---

> **文件版本**: v1.0 | **最后更新**: 2026-06-24 | **维护人**: knowagent 团队
>
> 如需补充更多排查场景或更新配置信息，请联系 PTC 技术支持或在仓库中提交 Issue/PR。
