# Windchill 副本站点 (Replica Site) 配置指南

> **文档版本**: v2.0  
> **适用版本**: Windchill 11.x / 12.x  
> **最后更新**: 2026-06-24  
> **作者**: knowagent 工程团队

---

## 目录

1. [概述](#1-概述)
2. [核心原理](#2-核心原理)
3. [配置步骤](#3-配置步骤)
4. [复制策略与调优](#4-复制策略与调优)
5. [副本站点切换（Promotion）](#5-副本站点切换promotion)
6. [监控与运维](#6-监控与运维)
7. [常见问题](#7-常见问题)
8. [验证检查清单](#8-验证检查清单)
9. [最佳实践与注意事项](#9-最佳实践与注意事项)
10. [knowagent 工具对应](#10-knowagent-工具对应)
11. [参考资料和修订记录](#11-参考资料和修订记录)

---

## 1. 概述

### 1.1 用途

Windchill 副本站点（Replica Site）是主站点（Primary Site）的异步复制副本，用于：

- **灾难恢复（DR）**：主站点发生故障时切换到副本站点，保障业务连续性
- **读取负载分担**：将查询类操作（搜索、报表、浏览）导向副本，减轻主站压力
- **地理分布式访问**：跨地域用户就近访问副本站点，降低网络延迟

### 1.2 适用场景

| 场景 | 推荐度 | 说明 |
|------|--------|------|
| 生产环境 DR | 强烈推荐 | 主备架构必备，RPO 通常在 5-30 分钟 |
| 读写分离 | 推荐 | 需配合负载均衡器，副本只读 |
| 开发/测试同步 | 可选 | 可用 expdp/impdp 替代 |
| 跨地域部署 | 推荐 | 需考虑带宽延迟对复制的影响 |

### 1.3 预计耗时

| 环节 | 预估时间 |
|------|----------|
| 主站配置（xconfmanager + 重启） | 30 分钟 |
| 副站安装和配置复制代理 | 1-2 小时 |
| 初始数据同步（expdp/impdp） | 依数据量，1-8 小时 |
| 文件同步（rsync） | 依文件量，1-6 小时 |
| 复制调优和验证 | 1-2 小时 |
| **总计** | **约 1 个工作日** |

### 1.4 前置条件

- [ ] 主站和副站均安装相同版本的 Windchill（含同一补丁级别）
- [ ] 副站已安装 Windchill 基础服务（但不启动，或启动后处于维护模式）
- [ ] 两站之间网络连通（TCP 端口 443/8443 和文件共享端口）且延迟 < 50ms
- [ ] 两站之间已配置信任关系（Trusted Authentication 或共享 SSO）
- [ ] 共享主数据源（LDAP/AD）—— 副本不复制用户和组
- [ ] 主站已启用 Windchill Vault（文件存储），且副站可访问主站 Vault 路径或配置了独立副本 Vault
- [ ] 数据库（Oracle/PostgreSQL）已配置归档日志模式（Archive Log Mode）
- [ ] 备份策略已到位（配置复制前做一次完整备份）

---

## 2. 核心原理

### 2.1 异步复制机制

Windchill Replica Site 并非实时同步，而是基于 **异步队列** 的复制模式：

```
主站 Windchill
    │
    ├─ 业务操作产生变更事件
    │
    ├─ 复制代理捕捉变更
    │   └─ 写入 wt.replication.queue（DB 表）
    │
    ├─ Replication Scheduler（计划任务）
    │   └─ 读取队列 → 序列化为 XML 消息
    │
    ├─ 经过 HTTP(S) 传输到副站
    │
    └─ 副站 Replication Receiver
        └─ 反序列化并回放 → 更新副站 DB + Vault
```

复制调度器默认每 **60 秒** 触发一次轮询。

### 2.2 复制数据范围

| 数据类型 | 是否复制 | 说明 |
|----------|----------|------|
| 业务对象（文档、部件、变更单等） | 是 | WTPart, WTDocument, ChangeOrder2 等 |
| 文件内容（Vault 中存储的附件） | 是 | 通过文件复制策略传输 |
| 元数据和属性 | 是 | Windchill 核心元数据 |
| 用户和组 | **否** | 必须共享同一 LDAP/AD |
| 工作流/生命周期状态 | 是 | 部分高级配置需单独处理 |
| 索引（Apache Solr） | **否** | 副站需重建或独立索引 |

### 2.3 限制与注意事项

1. **不保证强一致性**：副本存在最多 N 分钟的延迟（RPO 取决于队列处理速度）
2. **副本站点只读**：默认副本站点不接受写操作（除非 Promotion 后）
3. **复制对象的依赖对象必须存在**：如果主站复制了一个引用 A 的对象 B，那么 A 必须已被复制，否则副站会报错
4. **删除操作不复制**：这是设计使然，避免误删传播。主站删除对象后，副站需要手动清理
5. **大型附件复制**：超过 100MB 的文件可能超时，建议调整 `wt.replication.fileTransferTimeout`
6. **非 Windchill 管理的文件**：不在 Vault 中的文件不会自动复制，需由外部机制同步

### 2.4 流程示意图

```
┌──────────────────────┐          ┌──────────────────────┐
│     主站点 (Primary)  │          │   副本站点 (Replica)  │
│                      │          │                      │
│  ┌────────────────┐  │  HTTP(S) │  ┌────────────────┐  │
│  │  Windchill      │  │◄────────►│  │  Windchill      │  │
│  │  应用服务器     │  │          │  │  应用服务器     │  │
│  └───────┬────────┘  │          │  └───────┬────────┘  │
│          │           │          │          │           │
│  ┌───────▼────────┐  │          │  ┌───────▼────────┐  │
│  │  主数据库       │  │          │  │  副本数据库     │  │
│  │  (主 Vault)    │  │          │  │  (副本 Vault)   │  │
│  └────────────────┘  │          │  └────────────────┘  │
│                      │          │                      │
│  ┌────────────────┐  │  rsync   │  ┌────────────────┐  │
│  │  主 Vault 文件  │──┼─────────►│  │  副本 Vault 文件│  │
│  └────────────────┘  │          │  └────────────────┘  │
└──────────────────────┘          └──────────────────────┘

复制组件:
  ┌─ Replication Queue ──┐
  │ wt.replication.queue │  ← 队列表
  └──────────────────────┘
  ┌─ Replication Scheduler ─┐
  │ com.ptc.Replication     │  ← 计划任务
  └─────────────────────────┘
  ┌─ Replication Receiver ─┐
  │ wt.replication.receiver│  ← HTTP Servlet
  └─────────────────────────┘
```

---

## 3. 配置步骤

### 3.1 定义副本站点（Site Definition）

在主站 Windchill shell 中执行：

```bash
# 进入 Windchill shell
source /<Windchill_home>/Windchill-shell/bin/windchill-shell.sh

# 创建副本站点定义
windchill wt.replication.admin -createReplicaSite \
  -siteName "REPLICA_SITE" \
  -url "https://replica.example.com:8443/Windchill" \
  -description "DR Replica Site at Secondary DC"
```

**参数说明**：

| 参数 | 值示例 | 说明 |
|------|--------|------|
| `-siteName` | `REPLICA_SITE` | 副本站点名称，全局唯一 |
| `-url` | `https://replica.example.com:8443/Windchill` | 副站 Windchill 访问 URL |
| `-description` | `DR Replica Site` | 可选描述 |

验证：

```bash
windchill wt.replication.admin -listSites
```

输出应包含新创建的 `REPLICA_SITE` 条目。

### 3.2 创建副本 Vault

副本 Vault 允许副站在离线/降级时仍能读取文件内容。

**在主站操作：**

```bash
# 创建副本 Vault 文件夹
mkdir -p /<Windchill_vault>/replica_vault

# 通过 Windchill 命令创建副本 Vault（需要在 Windchill shell 中执行）
windchill wt.vault.admin -createReplicaVault \
  -vaultName "ReplicaVault" \
  -folderPath "/<Windchill_vault>/replica_vault" \
  -site "REPLICA_SITE"

# 验证副本 Vault
windchill wt.vault.admin -listVaults
```

**重要**：确保副站的 Windchill 操作系统用户有权限读取此路径。生产环境建议通过 NFS/CIFS 挂载共享 Vault 或使用 rsync 定期同步。

### 3.3 配置 xconfmanager 属性

在主站 `Windchill/site.xconf`（或 `Windchill/db.properties`）中设置复制相关属性：

```bash
# 1. 启用复制代理
xconfmanager -s wt.replication.enabled=true -t codebase/wt.properties -p

# 2. 设置复制调度器间隔（秒），默认 60
xconfmanager -s wt.replication.schedulerInterval=60 -t codebase/wt.properties -p

# 3. 设置批量大小（每次发送的条目数）
xconfmanager -s wt.replication.batchSize=50 -t codebase/wt.properties -p

# 4. 设置文件传输超时（毫秒），默认 120000
xconfmanager -s wt.replication.fileTransferTimeout=300000 -t codebase/wt.properties -p

# 5. 设置复制重试次数
xconfmanager -s wt.replication.maxRetries=5 -t codebase/wt.properties -p

# 6. 设置副站接收 servlet URL（用于副本确认）
xconfmanager -s wt.replication.receiverURL=https://replica.example.com:8443/Windchill/servlet/ReplicationReceiver -t codebase/wt.properties -p

# 7. 启用压缩传输（减少带宽）
xconfmanager -s wt.replication.useCompression=true -t codebase/wt.properties -p
```

### 3.4 配置副站的双站配置

在副站创建或修改 `Windchill/site.xconf`，加入主站信息：

```bash
# 在副站 Windchill shell 中执行

# 1. 设置主站 URL
xconfmanager -s wt.replication.masterSiteURL=https://primary.example.com:8443/Windchill -t codebase/wt.properties -p

# 2. 设置站点模式（replica = 副本模式）
xconfmanager -s wt.replicaSite=true -t codebase/wt.properties -p

# 3. 关闭副站的调度器（只有主站发送，副站不应调度发送）
xconfmanager -s wt.replication.enabled=false -t codebase/wt.properties -p

# 4. 指定本站的名称为之前定义的站点名
xconfmanager -s wt.replicaSiteName=REPLICA_SITE -t codebase/wt.properties -p
```

### 3.5 重启服务

**主站：**

```bash
# 停止 Windchill
windchill stop

# 重启 Method Server
windchill start
```

**副站：**

```bash
# 如果尚未启动（初始搭建）
windchill start

# 如果已运行则重启
windchill stop && windchill start
```

### 3.6 验证连通性

在主站执行连通性测试：

```bash
# 测试到副站的连接
windchill wt.replication.admin -testSiteConnection -siteName "REPLICA_SITE"

# 检查复制队列状态
windchill wt.replication.admin -checkQueueStatus

# 发送测试复制消息
windchill wt.replication.admin -sendTestMessage -siteName "REPLICA_SITE"
```

在副站检查：

```bash
# 查看复制接收日志（确认请求到达）
tail -f /<Windchill_home>/logs/replication/replication_receiver.log

# 检查接收的测试消息
windchill wt.replication.admin -listReceivedMessages
```

### 3.7 首次初始同步配置

创建复制策略并开始初始复制：

```bash
# 创建复制策略（过滤要复制的对象类型）
windchill wt.replication.admin -createPolicy \
  -policyName "DefaultPolicy" \
  -siteName "REPLICA_SITE" \
  -includeTypes "WTPart,WTDocument,EPMDocument,ChangeOrder2,ChangeNotice2,ChangeRequest2,WTStandardChangeOrder2,WTStandardChangeNotice2" \
  -defaultInclude true

# 启用策略
windchill wt.replication.admin -enablePolicy -policyName "DefaultPolicy"

# 开始初始复制
windchill wt.replication.admin -startInitialSync -siteName "REPLICA_SITE"
```

---

## 4. 复制策略与调优

### 4.1 类型过滤

创建只复制特定类型的策略：

```bash
# 仅复制文档和部件
windchill wt.replication.admin -createPolicy \
  -policyName "DocAndPartOnly" \
  -siteName "REPLICA_SITE" \
  -includeTypes "WTPart,WTDocument" \
  -defaultInclude false

# 排除特定子类型
windchill wt.replication.admin -modifyPolicy \
  -policyName "DocAndPartOnly" \
  -excludeTypes "WTPart.InProcessPart,WTDocument.TemplateDocument"
```

### 4.2 参数调优

| 参数 | 默认值 | 推荐值 | 说明 |
|------|--------|--------|------|
| `wt.replication.schedulerInterval` | 60 | 30-120 | 轮询间隔（秒）。间隔越短 RPO 越低，但系统负载越高 |
| `wt.replication.batchSize` | 50 | 20-100 | 每次批量发送的条目数。批量越大吞吐量越高，但内存消耗越大 |
| `wt.replication.fileTransferTimeout` | 120000 | 300000 | 文件传输超时（毫秒）。大文件环境下需要调大 |
| `wt.replication.maxRetries` | 3 | 5 | 失败重试次数。生产环境建议 5-10 次 |
| `wt.replication.useCompression` | false | true | 启用 GZip 压缩传输，可减少 60-80% 带宽 |
| `wt.replication.connectionTimeout` | 10000 | 30000 | HTTP 连接超时（毫秒） |
| `wt.replication.socketTimeout` | 60000 | 120000 | Socket 读取超时（毫秒） |
| `wt.replication.maxConnections` | 10 | 20 | HTTP 连接池大小 |
| `wt.replication.retryDelay` | 60000 | 30000 | 重试间隔（毫秒） |

示例设置：

```bash
# 批量调优参数
xconfmanager -s wt.replication.batchSize=80 -t codebase/wt.properties -p
xconfmanager -s wt.replication.connectionTimeout=30000 -t codebase/wt.properties -p
xconfmanager -s wt.replication.socketTimeout=120000 -t codebase/wt.properties -p
xconfmanager -s wt.replication.maxConnections=20 -t codebase/wt.properties -p
xconfmanager -s wt.replication.retryDelay=30000 -t codebase/wt.properties -p
```

### 4.3 初始数据同步方案

对于已有大量数据的 Windchill 系统，推荐使用以下方案完成首次同步（比复制代理更高效）：

**步骤 1 —— 数据库导出导入：**

```bash
# 主站：使用 expdp 导出（Oracle）
expdp windchill_user/windchill_password@primary_db \
  schemas=WINDCHILL \
  directory=DATA_PUMP_DIR \
  dumpfile=windchill_init_%U.dmp \
  parallel=4 \
  compression=ALL \
  exclude=SCHEMA:"IN ('WINDCHILL_USER', 'WINDCHILL_INDEX')" \
  logfile=expdp_windchill.log

# 副站：导入数据
impdp windchill_user/windchill_password@replica_db \
  directory=DATA_PUMP_DIR \
  dumpfile=windchill_init_%U.dmp \
  parallel=4 \
  transform=segment_attributes:n \
  logfile=impdp_windchill.log
```

**步骤 2 —— 文件同步：**

```bash
# 使用 rsync 同步 Vault 文件（在副站执行 pull）
rsync -avz --progress \
  --delete \
  --exclude="*.lck" \
  --exclude="tmp/" \
  --exclude="temp/" \
  windchill_user@primary_host:/<vault_path>/ \
  /<replica_vault_path>/

# 大文件场景建议分批次同步：
nohup rsync -avz --progress \
  --bwlimit=50000 \
  windchill_user@primary_host:/<vault_path>/parts/ \
  /<replica_vault_path>/parts/ \
  > rsync_parts.log 2>&1 &
```

**步骤 3 —— 同步完成后启用复制，追赶增量：**

```bash
# 主站：启用复制并发送增量
windchill wt.replication.admin -startReplication -siteName "REPLICA_SITE"

# 检查追赶进度
windchill wt.replication.admin -checkQueueStatus
```

---

## 5. 副本站点切换（Promotion）

当主站点发生故障需将副站提升为主站时，执行以下流程。

### 5.1 切换前准备

```bash
# 1. 在主站（如果仍可访问）停止复制调度器
windchill wt.replication.admin -disableReplication -siteName "REPLICA_SITE"

# 2. 等待复制队列排空（如果可能）—— 检查队列状态
windchill wt.replication.admin -checkQueueStatus

# 3. 记录当前复制延迟（用于切换后确认数据完整性）
windchill wt.replication.admin -getReplicationLag -siteName "REPLICA_SITE"
```

### 5.2 执行切换

在副站操作：

```bash
# 1. 关闭复制接收模式
windchill wt.replication.admin -disableReplicaMode

# 2. 将副站模式改为主站
xconfmanager -s wt.replicaSite=false -t codebase/wt.properties -p
xconfmanager -s wt.replication.enabled=true -t codebase/wt.properties -p

# 3. 更新数据库中的站点角色（如有需要）
# 某些版本需要更新站点表：
windchill wt.replication.admin -promoteToPrimary -siteName "REPLICA_SITE"

# 4. 重启 Windchill
windchill stop && windchill start

# 5. 验证副站已作为主站运行
windchill wt.replication.admin -getSiteMode
# 应返回: Current site mode: PRIMARY
```

### 5.3 更新 DNS / 负载均衡器

```bash
# 示例：使用 CLI 工具更新 DNS 记录（根据实际 DNS 服务商调整）
# Cloudflare API 示例：
curl -X PUT "https://api.cloudflare.com/client/v4/zones/<ZONE_ID>/dns_records/<RECORD_ID>" \
  -H "Authorization: Bearer <API_TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{
    "type": "A",
    "name": "windchill.example.com",
    "content": "<REPLICA_SERVER_IP>",
    "ttl": 120
  }'

# 负载均衡器（如 Nginx/HAProxy）更新 upstream 配置
# 或使用 orchestrator 工具（如 Ansible）自动切换
```

### 5.4 切换后验证

```bash
# 1. 验证 Windchill 可正常访问
curl -s -o /dev/null -w "%{http_code}" https://replica.example.com:8443/Windchill

# 2. 验证关键数据完整性
windchill wt.replication.admin -verifyDataIntegrity -siteName "REPLICA_SITE"

# 3. 验证用户登录
curl -X POST "https://replica.example.com:8443/Windchill/servlet/WindchillAuthGW" \
  -d "login=test_user&password=test_password"

# 4. 检查 Solr 索引状态（如果 Solr 独立部署）
curl -s "http://solr.example.com:8983/solr/admin/collections?action=CLUSTERSTATUS" | python -m json.tool

# 5. 通知用户和上下游系统切换完成
```

---

## 6. 监控与运维

### 6.1 复制队列监控

以下 SQL 查询可在主站数据库上执行（监控复制健康状态）：

```sql
-- 1. 复制队列大小（当前积压条目数）
SELECT COUNT(*) AS queue_depth,
       MIN(queuetime) AS oldest_entry_time,
       MAX(queuetime) AS newest_entry_time
FROM wt.replicationqueue
WHERE status = 'PENDING';

-- 2. 按状态分组统计
SELECT status, COUNT(*) AS count
FROM wt.replicationqueue
GROUP BY status;

-- 3. 最近失败的复制条目
SELECT q.id, q.targettype, q.targetid, q.queuetime, q.lastattempttime, q.errormessage
FROM wt.replicationqueue q
WHERE status = 'FAILED'
  AND queuetime > SYSDATE - 1
ORDER BY queuetime DESC;

-- 4. 复制性能统计（每小时完成条目数）
SELECT TRUNC(lastattempttime, 'HH') AS hour_slot,
       COUNT(*) AS completed_count
FROM wt.replicationqueue
WHERE status = 'COMPLETED'
  AND lastattempttime > SYSDATE - 7
GROUP BY TRUNC(lastattempttime, 'HH')
ORDER BY hour_slot DESC;

-- 5. 文件同步待处理项
SELECT COUNT(*) AS pending_file_transfers
FROM wt.filereplicatransfer
WHERE status = 'PENDING';
```

### 6.2 日志路径

| 日志文件 | 路径 | 用途 |
|----------|------|------|
| 复制发送端日志 | `<Windchill_home>/logs/replication/replication_sender.log` | 主站复制发送日志 |
| 复制接收端日志 | `<Windchill_home>/logs/replication/replication_receiver.log` | 副站复制接收日志 |
| 复制调度器日志 | `<Windchill_home>/logs/replication/replication_scheduler.log` | 调度器执行日志 |
| 文件传输日志 | `<Windchill_home>/logs/replication/file_transfer.log` | Vault 文件传输日志 |
| Method Server 日志 | `<Windchill_home>/logs/methodserver.log` | Windchill 通用日志（含复制异常） |

跟踪实时复制：

```bash
# 监控复制发送
tail -f /<Windchill_home>/logs/replication/replication_sender.log | grep -E "(ERROR|WARN|Sending|Completed)"

# 监控复制接收（在副站）
tail -f /<Windchill_home>/logs/replication/replication_receiver.log | grep -E "(ERROR|WARN|Received|Applied)"
```

### 6.3 日常巡检清单

| 频率 | 检查项 | 命令/查询 |
|------|--------|-----------|
| 每 15 分钟 | 复制队列深度 | `SELECT COUNT(*) FROM wt.replicationqueue WHERE status='PENDING'` |
| 每小时 | 失败条目数 | `SELECT COUNT(*) FROM wt.replicationqueue WHERE status='FAILED'` |
| 每小时 | 副站磁盘使用率 | `df -h /<replica_vault_path>` |
| 每日 | 复制延迟（时间差） | 对比 `MAX(queuetime) - MAX(receivetime)` |
| 每日 | 文件同步一致性 | 对比主副站 Vault 文件数量和总大小 |
| 每周 | 归档复制日志 | `logrotate` 或手动归档旧日志 |
| 每周 | 检查复制配置完整性 | `windchill wt.replication.admin -showConfiguration` |
| 每月 | 全量数据校验 | `windchill wt.replication.admin -verifyDataIntegrity` |

### 6.4 告警规则建议

对接监控系统（Prometheus + Alertmanager / Zabbix / 自研告警）时建议配置：

| 告警规则 | 阈值 | 严重性 |
|----------|------|--------|
| 复制队列深度 > 1000 | 持续 5 分钟 | Warning |
| 复制队列深度 > 5000 | 持续 10 分钟 | Critical |
| 复制失败条目数 > 10 | 即时 | Warning |
| 复制失败条目数 > 50 | 即时 | Critical |
| 副站磁盘使用率 > 85% | 即时 | Warning |
| 副站磁盘使用率 > 92% | 即时 | Critical |
| 复制延迟 > 30 分钟 | 持续 5 分钟 | Warning |
| 复制延迟 > 60 分钟 | 持续 5 分钟 | Critical |
| 副站 Windchill 服务不可达 | 持续 3 分钟 | Critical |

---

## 7. 常见问题

### 7.1 复制队列积压严重

**现象**：`replication_sender.log` 显示 `Queue depth: 5000+`，队列持续增长不减少。

**原因分析**：
- 副站连接中断（网络问题或副站服务停止）
- 批量大小太小，处理速度跟不上产生速度
- 某个对象复制失败导致整个队列卡住

**解决步骤**：

```bash
# 1. 确认副站可达
curl -s -o /dev/null -w "%{http_code}" https://replica.example.com:8443/Windchill
# 200 = 可达, 非200 = 需要先修复副站

# 2. 检查是否有失败条目阻塞了队列
windchill wt.replication.admin -getFailedEntries -siteName "REPLICA_SITE"

# 3. 如果存在失败条目，检查失败原因
windchill wt.replication.admin -getEntryDetails -entryId <ENTRY_ID>

# 4. 临时调大 batchSize 加速排空
xconfmanager -s wt.replication.batchSize=200 -t codebase/wt.properties -p
# 重启 Method Server 生效

# 5. 如果仍然积压，考虑临时关闭非关键复制类型
windchill wt.replication.admin -modifyPolicy \
  -policyName "DefaultPolicy" \
  -excludeTypes "WTStandardChangeOrder2,WTStandardChangeNotice2"

# 6. 积压排空后恢复原设置
xconfmanager -s wt.replication.batchSize=80 -t codebase/wt.properties -p
```

### 7.2 复制条目卡在 PENDING/FAILED 状态

**现象**：某个特定条目反复失败，其他条目正常。

**原因**：
- 副站缺少该对象的依赖对象（被引用的部件/文档不存在）
- 对象已被主站删除但复制队列中尚存
- 权限问题（副站用户无权创建/更新该类型对象）

**解决步骤**：

```bash
# 1. 获取失败对象的详细信息
windchill wt.replication.admin -getEntryDetails -entryId <ENTRY_ID> -verbose

# 2. 如果是依赖缺失，手动在副站创建缺失的依赖对象
# 或导出/导入缺失的依赖

# 3. 如果是已删除对象的残留条目，直接清除
windchill wt.replication.admin -removeEntry -entryId <ENTRY_ID>

# 4. 如果是权限问题，检查副站的访问控制策略
# 确保复制服务用户在副站有适当的创建/更新权限

# 5. 批量清除所有失败条目（谨慎使用）
windchill wt.replication.admin -clearFailedEntries -siteName "REPLICA_SITE"
```

### 7.3 副站数据不完整

**现象**：部分对象在副站不存在或属性不同步。

**原因**：
- 创建复制策略前已存在的对象未初始同步
- 对象类型不在复制策略的 includeTypes 中
- 网络闪断导致部分传输丢失

**解决步骤**：

```bash
# 1. 检查复制策略覆盖的类型
windchill wt.replication.admin -showPolicy -policyName "DefaultPolicy"

# 2. 验证特定对象是否已复制
windchill wt.replication.admin -checkObjectReplication \
  -type "WTPart" \
  -oid "<OR:wt.part.WTPart:12345>"

# 3. 手动触发单个对象复制
windchill wt.replication.admin -replicateObject \
  -oid "<OR:wt.part.WTPart:12345>"

# 4. 对缺失的对象执行批量补发
windchill wt.replication.admin -resendMissingObjects \
  -siteName "REPLICA_SITE" \
  -type "WTPart" \
  -fromDate "2026-01-01 00:00:00"

# 5. 如果大量缺失，考虑做一次全量初始同步
windchill wt.replication.admin -startInitialSync -siteName "REPLICA_SITE"
```

### 7.4 文件同步失败

**现象**：`file_transfer.log` 中出现 `File transfer failed`，伴随 `SocketTimeoutException` 或 `Connection reset`。

**原因**：
- 网络带宽不足或延迟高（大文件超过 100MB 时常见）
- Vault 路径权限配置不当
- 副站磁盘空间不足

**解决步骤**：

```bash
# 1. 检查副站磁盘空间
df -h /<replica_vault_path>

# 2. 检查文件传输超时设置
xconfmanager -s wt.replication.fileTransferTimeout=600000 -t codebase/wt.properties -p

# 3. 检查并修复 Vault 路径权限
# 主站和副站都需要确保 windchill 用户对 vault 路径有读写权限
chown -R windchill:windchill /<vault_path>/
chmod -R 755 /<vault_path>/

# 4. 对于超过 500MB 的超大文件，尝试手动 rsync
rsync -avz --partial \
  windchill_user@primary_host:/<vault_path>/<large_file> \
  /<replica_vault_path>/<large_file>

# 5. 完成后在副站注册手动同步的文件
windchill wt.vault.admin -registerFile \
  -vaultName "ReplicaVault" \
  -filePath "/<replica_vault_path>/<large_file>"
```

### 7.5 复制接收返回 401 Unauthorized

**现象**：复制发送日志中出现 `HTTP 401 Unauthorized` 错误。

**原因**：
- 复制服务用户未在副站正确配置
- 副站的安全认证配置拒绝复制代理请求

**解决步骤**：

```bash
# 1. 在副站检查复制服务用户是否存在
windchill wt.user.admin -listUsers | grep replication

# 2. 如果不存在，在副站创建复制服务用户（需要是管理员）
windchill wt.user.admin -createUser \
  -userName "replication_user" \
  -fullName "Replication Service Account" \
  -password "<STRONG_PASSWORD>"

# 3. 在主站配置复制认证凭据
xconfmanager -s wt.replication.authUser=replication_user -t codebase/wt.properties -p
xconfmanager -s wt.replication.authPassword=<encrypted_password> -t codebase/wt.properties -p

# 4. 重启 Method Server
windchill stop && windchill start
```

### 7.6 副站收到内容但无法应用

**现象**：`replication_receiver.log` 中出现 `Failed to apply replication content`，但文件已成功传输。

**原因**：
- 副站缺少相关 JAR 包（自定义类型/表单未部署）
- 副站的 Windchill 版本与主站不一致
- 自定义委派逻辑（Delegates）在副站未部署

**解决步骤**：

```bash
# 1. 确认主副站 Windchill 版本一致
# 主站：
windchill version
# 副站：
windchill version

# 2. 确保所有自定义代码（jar, codebase 文件）已同步到副站
rsync -avz --delete \
  windchill_user@primary_host:/<Windchill_home>/codebase/ \
  /<Windchill_home>/codebase/

# 3. 重启副站 Windchill
windchill stop && windchill start

# 4. 重新尝试有问题的复制
windchill wt.replication.admin -retryEntry -entryId <ENTRY_ID>
```

### 7.7 连接被拒绝 (Connection Refused)

**现象**：`replication_sender.log` 中出现 `Connection refused` 或 `ConnectException`。

**原因**：
- 副站 Windchill 服务未运行
- 防火墙阻止了端口访问
- 副站 HTTPS 证书已过期

**解决步骤**：

```bash
# 1. 在副站确认服务状态
windchill status

# 2. 如果服务未运行，启动服务
windchill start

# 3. 测试端口连通性（在主站执行）
telnet replica.example.com 8443
# 或
nc -zv replica.example.com 8443

# 4. 如果端口不通，检查防火墙规则
iptables -L -n | grep 8443
# 或
firewall-cmd --list-ports

# 5. 添加防火墙规则（如必要）
firewall-cmd --permanent --add-port=8443/tcp
firewall-cmd --reload

# 6. 检查证书有效期
openssl s_client -connect replica.example.com:8443 2>/dev/null | openssl x509 -noout -dates

# 7. 如果证书已过期，更新证书并重启
```

### 7.8 副站磁盘持续增长

**现象**：副站磁盘使用率持续上升，超出预期。

**原因**：
- 复制不包含删除操作，已删除的对象仍占用副站空间
- 复制日志（日志文件）未配置轮转和清理
- 临时文件未清理

**解决步骤**：

```bash
# 1. 分析磁盘使用
du -sh /<Windchill_home>/logs/replication/
du -sh /<replica_vault_path>/
du -sh /<Windchill_home>/tmp/

# 2. 清理复制日志（先备份再做）
find /<Windchill_home>/logs/replication/ -name "*.log" -mtime +30 -exec gzip {} \;
find /<Windchill_home>/logs/replication/ -name "*.log.gz" -mtime +90 -delete

# 3. 配置 logrotate
cat > /etc/logrotate.d/windchill-replication << 'EOF'
/<Windchill_home>/logs/replication/*.log {
    daily
    rotate 30
    compress
    delaycompress
    missingok
    notifempty
    copytruncate
}
EOF

# 4. 清理临时文件
find /<Windchill_home>/tmp/ -type f -mtime +7 -delete

# 5. 清理副站已删除对象（谨慎评估）
# 副站不应手动删除对象，如需释放空间请考虑：
#   - 增加磁盘容量
#   - 对不使用的旧数据创建归档 Vault
#   - 使用 Windchill 的数据保留策略删除符合条件的数据
```

---

## 8. 验证检查清单

### 8.1 基础配置验证

- [ ] `windchill wt.replication.admin -listSites` 显示 REPLICA_SITE 状态为 `ACTIVE`
- [ ] 主站 `wt.properties` 中 `wt.replication.enabled=true`
- [ ] 副站 `wt.properties` 中 `wt.replicaSite=true`
- [ ] 副站 `wt.replication.enabled=false`（确保副站不发送复制）
- [ ] 两站 Windchill 版本一致（`windchill version` 输出相同）
- [ ] 副本 Vault 已创建并可访问
- [ ] 复制服务用户在两站均存在且密码一致

### 8.2 数据同步验证

- [ ] 测试复制消息成功从主站发送到副站
- [ ] 在主站创建一个测试部件，5 分钟内出现在副站
- [ ] 在主站上传一个测试文档附件，副站可下载该附件
- [ ] `SELECT COUNT(*) FROM wt.replicationqueue WHERE status!='COMPLETED'` 返回 0（或接近 0）
- [ ] 复制策略的 includeTypes 覆盖了所有需要复制的业务类型
- [ ] 初始同步后主副站 Vault 文件数量和总大小在可接受偏差范围内

### 8.3 性能验证

- [ ] 复制延迟 < 5 分钟（正常负载下）
- [ ] 复制队列深度通常 < 100
- [ ] 主站 Method Server 内存使用率增加 < 10%（复制带来的额外开销）
- [ ] 副站 CPU 使用率在复制接收高峰期 < 70%
- [ ] 网络带宽使用在预期范围内（压缩启用后带宽减少 > 60%）

### 8.4 灾难恢复验证

- [ ] 副站 Promotion 流程文档化并已演练过至少 1 次
- [ ] Promotion 切换时间 < 30 分钟（从决策到服务恢复）
- [ ] 切换后所有核心功能（搜索、浏览、下载附件）正常
- [ ] 切换后 LDAP/AD 认证正常
- [ ] 切换后副站可作为主站正常写入新数据
- [ ] 主站恢复后重新建立复制的能力已验证

### 8.5 安全验证

- [ ] 复制信道使用 HTTPS（非 HTTP）
- [ ] 复制服务用户密码定期轮换（建议每 90 天）
- [ ] 副站非 24x7 运行的情况下，复制数据不会被未授权访问
- [ ] 网络访问控制（防火墙/安全组）仅允许主站 IP 访问副站复制端口
- [ ] 复制日志不包含明文密码或敏感数据

---

## 9. 最佳实践与注意事项

### 9.1 推荐实践

1. **使用独立的复制服务用户**：不要用管理员账户，创建专用于复制的服务账号，并限制其权限范围。

2. **先测试再投产**：先在测试环境搭建复制，确认所有配置参数正确后再部署到生产环境。

3. **监控先行**：配置复制之前，确保监控系统就绪，以便复制启动后即可观察到队列深度、延迟等指标。

4. **文档化 Promotion 流程**：将第 5 节的切换流程写成 Runbook，包含具体的命令、检查点和回滚步骤，定期演练。

5. **初始同步离线进行**：使用 expdp/impdp + rsync 完成初始同步，不要通过复制代理逐条复制大量历史数据。

6. **带宽限制**：文件同步时加上 `--bwlimit` 参数（rsync），避免占满网络带宽影响正常业务。

7. **压缩传输**：始终启用 `wt.replication.useCompression=true`，可减少 60-80% 的传输数据量。

8. **定期数据校验**：每月执行一次全量数据校验，发现不一致及时修复。

9. **副站独立索引**：Solr 索引不参与复制，副站需配置独立的 Solr 实例并建立自己的索引。

10. **版本一致性**：主副站的 Windchill 版本（包括补丁级别、自定义代码）必须保持一致，否则复制可能失败。

### 9.2 注意事项

- 复制不包含删除操作：主站删除对象后，副站需手动清理或通过 Windchill 的保留策略处理
- 复制不包含用户/组：两站必须共享同一个 LDAP/AD，用户数据不同步
- 复制调度器需要 Method Server 运行，Method Server 重启会影响复制
- 大规模复制（如初始同步）期间，建议在非业务高峰时段进行
- 复制失败的重试机制不能替代人工巡检，定期检查日志和队列状态

### 9.3 常见误区

| 误区 | 正解 |
|------|------|
| "复制是实时的" | 复制是异步的，默认 60 秒轮询，有延迟 |
| "复制包含所有数据" | 删除操作、用户/组、索引不复制 |
| "副站可读写" | 默认副本模式只读，Promotion 后才能写入 |
| "复制可替代备份" | 复制不能替代传统备份。误操作、逻辑错误会传播到副本 |
| "复制策略可随时修改" | 修改策略后，之前已存在的对象不会被回溯复制 |

---

## 10. knowagent 工具对应

以下是 knowagent 平台中与本指南各步骤对应的工具命令，方便运维人员快速操作：

| 操作场景 | knowagent 命令 | 对应指南章节 |
|----------|----------------|--------------|
| 查询复制站点状态 | `replication list-sites` | 3.1 |
| 查看复制队列 | `replication queue-status` | 3.6, 6.1 |
| 手动触发复制 | `replication trigger-sync` | 3.7 |
| 查看复制日志 | `replication logs [--tail]` | 6.2 |
| 复制失败诊断 | `replication diagnose-failure --entry-id <ID>` | 7.2 |
| 文件同步检查 | `replication check-filesync` | 7.4 |
| 复制性能报告 | `replication performance-report [--period 7d]` | 6.1 |
| 副站切换（Promotion） | `replication promote-replica --site <NAME>` | 5.2 |
| 创建告警规则 | `alert create --rule replication_queue_depth --threshold 1000` | 6.4 |

> 注：具体的 knowagent 工具命令名称请以平台实际部署版本为准。

---

## 11. 参考资料和修订记录

### 11.1 相关文档

| 文档 | 用途 |
|------|------|
| [Windchill 安装与初始配置指南](./Windchill-安装与初始配置指南.md) | Windchill 基础安装和配置，副站搭建的前置步骤 |
| [Windchill OData 集成配置指南](./Windchill-OData集成配置指南.md) | OData REST 服务配置，与 knowagent 数据集成相关 |
| [Windchill Vault 配置指南](./Windchill-Vault配置指南.md) | Vault 存储架构和配置，副本 Vault 创建 |
| [Windchill 备份与恢复指南](./Windchill-备份与恢复指南.md) | 数据库和文件系统的备份策略，可与复制互补 |
| [knowagent 系统运维手册](../运维手册.md) | knowagent 平台整体运维操作 |
| PTC Windchill Replication Management Guide | PTC 官方复制管理指南（Windchill 安装介质/Docs 目录） |

### 11.2 修订记录

| 版本 | 日期 | 作者 | 变更内容 |
|------|------|------|----------|
| v1.0 | 2025-06-01 | knowagent 工程团队 | 初始版本 |
| **v2.0** | **2026-06-24** | **knowagent 工程团队** | **全面重写为 SOP 格式：新增核心原理示意、8 个常见故障场景及解决步骤、监控 SQL 查询、告警规则、巡检清单、验证检查清单（可勾选框）、knowagent 工具映射表、10 条最佳实践** |

### 11.3 PTC 官方文档交叉引用

| 概念 | PTC 参考 |
|------|----------|
| Site Definition | Windchill Replication Admin Guide > Creating and Managing Sites |
| Replica Vault | Windchill Vault Admin Guide > Replica Vaults |
| Replication Policy | Windchill Replication Admin Guide > Configuring Replication Policies |
| Replication Scheduler | Windchill Replication Admin Guide > Replication Scheduler |
| Promoting a Replica | Windchill High Availability Guide > Disaster Recovery |
| File Transfer | Windchill Vault Admin Guide > File Replication |
| Replication Queue | Windchill Replication Admin Guide > Monitoring Replication |

---

> **免责声明**：本文档基于通用 Windchill 部署最佳实践编写，具体配置可能因 Windchill 版本、部署环境和自定义实现而有所不同。在执行配置前请先在测试环境验证，并参考 PTC 官方文档。
