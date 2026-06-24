# Windchill 系统性能优化指南

## 概述

### 用途
本文档为 Windchill 系统管理员和运维人员提供系统性能优化的标准操作流程（SOP），涵盖 JVM 调优、数据库优化、Solr 搜索加速、缓存配置、MethodServer 线程池优化、Worker 后台作业调优以及 WRS API 性能提升等场景。

### 适用场景
- Windchill 系统整体响应缓慢，页面加载时间超过预期
- MethodServer 频繁出现 OOM（OutOfMemoryError）或 CPU 高负载
- 全文搜索返回慢或超时
- 数据库查询响应延迟，业务操作卡顿
- 后台队列堆积，文档转换、PDF 生成、CAD 发布长时间未完成
- WRS REST API 调用超时或并发不足

### 前置条件
- 具有 Windchill 服务器操作系统管理员权限（root 或 sudo）
- 可以访问 Windchill shell 环境（`windchill shell`）
- 掌握数据库管理员账号（如 Oracle SYS / SQL Server sa）
- 了解当前 Windchill 版本和拓扑架构（单机/集群）
- 建议先在测试环境验证变更，再生产实施

### 相关文档
- [Windchill-MethodServer排查指南.md](./Windchill-MethodServer排查指南.md) — MethodServer 故障排查
- [Windchill-Solr索引排查指南.md](./Windchill-Solr索引排查指南.md) — 索引重建与 Solr 故障处理
- [Windchill-电子仓库排查指南.md](./Windchill-电子仓库排查指南.md) — 文件存储性能相关
- [Windchill-集群安装配置指南.md](./Windchill-集群安装配置指南.md) — 集群环境性能调优

### 文档编号
- **文档编号**: PISX-SOP-SYS-001
- **版本**: A2
- **更新日期**: 2026-06-24

---

## 1. 性能架构概述

### Windchill 性能分层

```
┌──────────────────────────────────────────────────────┐
│                   客户端 (Browser/API)                  │
├──────────────────────────────────────────────────────┤
│           负载均衡 (Nginx / F5 / Apache)               │
├──────────────────────────────────────────────────────┤
│           WT (Web Server — Apache Tomcat)             │
├─────────┬──────────────────────────┬─────────────────┤
│ Method  │  Windchill REST Services │  Servlets/JSP   │
│ Server  │  (WRS — OData/REST API)  │  (Web UI)       │
├─────────┴──────────────────────────┴─────────────────┤
│                    Solr 全文搜索                        │
├──────────────────────────────────────────────────────┤
│              Worker 后台作业 (Cache/Sync)              │
├──────────────────────────────────────────────────────┤
│              数据库 (Oracle / SQL Server)              │
├──────────────────────────────────────────────────────┤
│               文件存储 (Vaults / NFS)                  │
└──────────────────────────────────────────────────────┘
```

### 影响性能的关键组件

| 组件 | 关键指标 | 常见瓶颈 |
|:-----|:---------|:---------|
| JVM (MethodServer) | 堆内存 `-Xmx`, GC 停顿时间, 线程池大小 | OOM、频繁 Full GC、线程饥饿 |
| 数据库 | 慢查询 (>1s), 索引缺失, 连接池大小 | SQL 执行缓慢、连接池耗尽 |
| Solr | 索引大小、查询 QPS、缓存命中率 | 查询超时、索引损坏 |
| 文件存储 (Vault) | 磁盘 IOPS、吞吐量、NFS 延迟 | 上传下载慢、发布超时 |
| 网络 | 延迟、带宽、TCP 连接数 | 数据传输瓶颈 |
| Tomcat | 连接数、请求队列长度、Session 管理 | HTTP 503、请求排队 |

---

## 2. JVM 与 MethodServer 调优

### 2.1 JVM 堆内存配置

MethodServer 的 JVM 参数配置在 `wt.properties` 文件中：

```properties
# 文件位置: <Windchill>/wt.properties
# 键名: wt.java.args
```

#### 推荐配置（根据服务器硬件）

| 服务器内存 | Total Heap (-Xms = -Xmx) | Young Gen (-Xmn) | 元空间 (-XX:MetaspaceSize) |
|:-----------|:------------------------|:------------------|:--------------------------|
| 16 GB      | 8 GB                    | 2 GB              | 512 MB                    |
| 32 GB      | 16 GB                   | 4 GB              | 1 GB                      |
| 64 GB      | 32 GB                   | 8 GB              | 1 GB                      |
| 128 GB     | 48 GB                   | 12 GB             | 2 GB                      |

#### 完整 JVM 参数示例

```properties
wt.java.args=-Xms16g -Xmx16g -Xmn4g \
  -XX:MetaspaceSize=1g -XX:MaxMetaspaceSize=1g \
  -XX:+UseG1GC -XX:MaxGCPauseMillis=200 \
  -XX:ParallelGCThreads=4 -XX:ConcGCThreads=2 \
  -XX:G1HeapRegionSize=16m \
  -XX:+PrintGCDetails -XX:+PrintGCDateStamps -XX:+PrintGCApplicationStoppedTime \
  -Xloggc:<Windchill>/logs/MethodServer-gc.log \
  -XX:+HeapDumpOnOutOfMemoryError -XX:HeapDumpPath=<Windchill>/logs/heapdump.hprof \
  -Djava.awt.headless=true \
  -Dwt.java.standard=true
```

> **注意**: 修改后需要重启 MethodServer 生效。建议始终设置 `-Xms` 等于 `-Xmx` 以避免 JVM 运行时调整堆大小带来的性能开销。

### 2.2 GC 日志分析

启用 GC 日志后，通过观察 GC 事件判断是否存在性能问题：

**查看 GC 日志**:
```bash
# MethodServer GC 日志默认路径
tail -f <Windchill>/logs/MethodServer-*-gc.log

# 统计 Full GC 次数
grep -c "Full GC" <Windchill>/logs/MethodServer-*-gc.log

# 查看 STW (Stop-The-World) 时间分布
grep "Pause Young" <Windchill>/logs/MethodServer-*-gc.log | awk '{print $NF}'
```

**GC 线程消耗过高**:
```bash
# 使用 jstat 查看实时 GC 状态
jstat -gcutil <PID> 1000 10

# 结果解读
# S0/S1 — Survivor 空间使用率
# E — Eden 空间使用率
# O — Old 空间使用率
# YGC/YGCT — Young GC 次数/时间
# FGC/FGCT — Full GC 次数/时间
```

### 2.3 MethodServer 线程池

线程池配置在 `wt.properties`:

```properties
# 线程池大小
wt.method.threadpool.size=50
wt.method.request.mapper.threads=50
wt.method.processor.threads=50

# 队列大小
wt.method.threadpool.queue.size=200

# 空闲线程超时（秒）
wt.method.threadpool.idle.timeout=300
```

**经验原则**:
- 线程池大小 = CPU 核心数 x 2 ~ x 4
- 对于重 IO 操作（如 PDF 发布），可适当增大
- 对于重 CPU 操作（如可视化计算），不要超过 CPU 核心数 x 2
- 队列大小建议与线程池大小保持 2-4 倍关系

### 2.4 检查 JVM 内存使用

```bash
# 操作系统级别查看
ps -eo pid,%mem,%cpu,comm | grep java
top -p <PID>

# 查看 JVM 堆内存使用 (需要 JDK)
jmap -heap <PID>
jcmd <PID> VM.native_memory summary
```

---

## 3. 数据库性能优化

### 3.1 检查慢查询

Windchill 默认会将超过阈值的慢查询记录到 MethodServer 日志中。

```bash
# 检查 MethodServer 日志中的慢查询
grep -i "slow query\|ORA-00001\|ORA-00060" <Windchill>/logs/MethodServer-*.log
```

**在 Oracle 数据库中查找慢 SQL**:

```sql
-- 查找当前正在执行的慢 SQL
SELECT s.sid, s.serial#, s.username, 
       ROUND(s.last_call_et/60, 1) AS minutes_running,
       q.sql_text
FROM v$session s
JOIN v$sql q ON s.sql_id = q.sql_id
WHERE s.status = 'ACTIVE'
  AND s.username IS NOT NULL
  AND s.type != 'BACKGROUND'
ORDER BY s.last_call_et DESC;
```

```sql
-- 查找历史消耗最多的 SQL (Oracle)
SELECT sql_id,
       ROUND(elapsed_time / 1000000, 2) AS elapsed_sec,
       ROUND(cpu_time / 1000000, 2) AS cpu_sec,
       executions,
       ROUND(elapsed_time / GREATEST(executions, 1) / 1000000, 4) AS avg_sec,
       sql_text
FROM v$sql
WHERE elapsed_time > 0
  AND parsing_schema_name = 'WINDCHILL'
ORDER BY elapsed_time DESC
WHERE ROWNUM <= 20;
```

```sql
-- 查找缺失索引的 SQL (Oracle)
SELECT sql_id, plan_hash_value,
       ROUND(elapsed_time / 1000000, 2) AS elapsed_sec,
       executions,
       sql_text
FROM v$sql
WHERE parsing_schema_name = 'WINDCHILL'
  AND executions > 100
  AND ROUND(elapsed_time / GREATEST(executions, 1) / 1000000, 4) > 1
ORDER BY elapsed_time DESC
WHERE ROWNUM <= 20;
```

### 3.2 数据库连接池调优

**配置位置**: `<Windchill>/wt.properties`

```properties
# 数据库连接池大小
wt.connection.pool.size.min=10
wt.connection.pool.size.max=50
wt.connection.pool.size.initial=10
wt.connection.pool.idle.timeout=300

# 连接超时设置
wt.connection.wait.timeout=30
wt.connection.statement.timeout=0
```

**检查连接池状态**:

```sql
-- Oracle 查看当前连接数
SELECT COUNT(*) AS session_count, username
FROM v$session
WHERE username = 'WINDCHILL'
GROUP BY username;

-- 查看 Windchill 进程连接数
SELECT program, COUNT(*) AS connections
FROM v$session
WHERE username = 'WINDCHILL'
GROUP BY program
ORDER BY connections DESC;
```

### 3.3 关键表索引维护

Windchill 中一些频繁操作的表可能存在索引碎片或统计信息过时。

```sql
-- 检查索引碎片率 (Oracle)
SELECT index_name, 
       ROUND((blocks - leaf_blocks) / GREATEST(blocks, 1) * 100, 2) AS fragmentation_pct,
       status
FROM dba_indexes
WHERE owner = 'WINDCHILL'
  AND blocks > 100
  AND (blocks - leaf_blocks) / GREATEST(blocks, 1) > 0.2
  AND status = 'VALID'
ORDER BY fragmentation_pct DESC;
```

```sql
-- 收集统计信息 (Oracle)
EXEC dbms_stats.gather_table_stats('WINDCHILL', 'WTCHANGEORDER2');
EXEC dbms_stats.gather_table_stats('WINDCHILL', 'WTPART');
EXEC dbms_stats.gather_table_stats('WINDCHILL', 'WTDOCUMENT');
EXEC dbms_stats.gather_table_stats('WINDCHILL', 'WTEPMDOCUMENT');
```

**推荐维护频率**:
- 大表（如 `WTCHANGEORDER2`、`WTPART`）: 每周收集一次统计信息
- 中等表: 每月一次
- 小表: 按需

### 3.4 数据库参数检查

```sql
-- 检查关键数据库参数 (Oracle)
SELECT name, value, isdefault
FROM v$parameter
WHERE name IN (
  'sga_target', 'pga_aggregate_target', 
  'db_cache_size', 'shared_pool_size',
  'processes', 'sessions',
  'optimizer_mode', 'cursor_sharing',
  'open_cursors', 'session_cached_cursors'
)
ORDER BY name;
```

**Oracle 推荐参数**:

| 参数 | 推荐值 | 说明 |
|:-----|:-------|:-----|
| `sga_target` | 物理内存的 40-60% | SGA 总大小 |
| `pga_aggregate_target` | 物理内存的 10-20% | PGA 总大小 |
| `processes` | 500-1500 | 根据并发用户数 |
| `sessions` | processes * 1.5 | |
| `cursor_sharing` | EXACT 或 FORCE | FORCE 可减少硬解析但可能影响执行计划 |
| `open_cursors` | 1000-3000 | 防止 ORA-01000 |
| `session_cached_cursors` | 50-200 | 减少软解析开销 |

---

## 4. Solr 搜索性能优化

### 4.1 索引状态检查

```bash
# 查看 Solr 核心信息
curl -s "http://<solr-host>:8983/solr/admin/cores?action=STATUS" | python -m json.tool

# 检查索引大小
curl -s "http://<solr-host>:8983/solr/Windchill/select?q=*:*&rows=0&wt=json"
# 返回中的 numFound 为文档总数
```

### 4.2 Solr JVM 调优

**配置位置**: `<Solr_HOME>/bin/solr.in.sh` (Linux) 或 `solr.in.cmd` (Windows)

```bash
# Linux solr.in.sh 配置
SOLR_JAVA_MEM="-Xms8g -Xmx8g"
SOLR_HEAP="8g"
GC_TUNE="-XX:+UseG1GC -XX:MaxGCPauseMillis=200 -XX:ParallelGCThreads=4"
```

### 4.3 索引性能优化

```properties
# Solr 配置文件 solrconfig.xml 中的调优参数
<!-- 合并策略: 使用 tiered merge 替代默认 merge -->
<mergePolicyFactory class="org.apache.solr.index.TieredMergePolicyFactory">
  <int name="maxMergedSegmentMB">5000</int>
  <int name="segmentsPerTier">10</int>
</mergePolicyFactory>

<!-- 缓存配置 -->
<filterCache class="solr.FastLRUCache" size="512" initialSize="512" autowarmCount="256"/>
<queryResultCache class="solr.LRUCache" size="1024" initialSize="1024" autowarmCount="256"/>
<documentCache class="solr.LRUCache" size="1024" initialSize="1024" autowarmCount="256"/>
```

### 4.4 索引重建

```bash
# 全量重建 Solr 索引 (后台方式)
windchill wt.index.SolrIndexRebuild
# 或
windchill wt.index.SolrIndexRebuild -batchsize 1000 -threads 4

# 增量索引
windchill wt.index.SolrQueueProcessor -process -batchsize 500

# 查看索引队列积压
windchill wt.index.SolrQueueProcessor -summary
```

### 4.5 慢查询分析

```bash
# 启用 Solr 慢查询日志
# 在 solrconfig.xml 中添加:
# <slowQueryThresholdMillis>1000</slowQueryThresholdMillis>

# 查看 Solr 日志中的慢查询
grep -i "slow\|warn\|error" <Solr_HOME>/server/logs/solr.log | tail -50
```

---

## 5. 缓存配置优化

### 5.1 Windchill 缓存类型

| 缓存类型 | 配置键 | 作用 |
|:---------|:-------|:-----|
| 对象缓存 | `wt.cache.*` | 缓存经常访问的业务对象 |
| 查询缓存 | `wt.query.cache.*` | 缓存 SQL 查询结果 |
| 属性缓存 | `wt.wizard.*` | 缓存类型属性定义 |
| 用户会话缓存 | `wt.session.*` | 缓存用户权限和首选项 |

### 5.2 对象缓存调优

```properties
# wt.properties 中缓存配置
wt.cache.size.default=10000
wt.cache.size.wt.part.WTPart=50000
wt.cache.size.wt.change2.WTChangeOrder2=10000
wt.cache.size.wt.doc.WTDocument=20000

# 查询缓存
wt.query.cache.size=5000
wt.query.cache.enabled=true

# 权限缓存
wt.cache.access.policy.size=10000
wt.cache.access.policy.ttl=300
```

### 5.3 缓存清空

```bash
# 清理指定缓存 (windchill shell)
windchill wt.cache.CacheManager -flush -name wt.part.WTPart
windchill wt.cache.CacheManager -flush -name wt.doc.WTDocument
windchill wt.cache.CacheManager -flush -all

# 清理查询缓存
windchill wt.cache.QueryCache -flush

# 查看缓存命中率
windchill wt.cache.CacheManager -stats
```

### 5.4 使用 Redis 外部缓存

对于集群环境，建议使用 Redis 作为外部分布式缓存：

```properties
# wt.properties 中配置 Redis 缓存
wt.cache.impl=com.ptc.windchill.cache.redis.RedisCacheProvider
wt.cache.redis.host=redis-server
wt.cache.redis.port=6379
wt.cache.redis.timeout=2000
wt.cache.redis.password=
wt.cache.redis.cluster.enabled=false
```

---

## 6. Worker 后台作业调优

### 6.1 Worker 队列状态检查

```bash
# 查看 Worker 队列状态
windchill wt.worker.WorkerManager -status

# 查看队列深度统计
windchill wt.worker.WorkerManager -stats
```

### 6.2 Worker 线程池配置

```properties
# 后台 Worker 配置 (wt.properties)
wt.worker.threadpool.size=4
wt.worker.jms.prefetch.size=10

# 特定 Worker 配置
wt.worker.DocumentConversion.threadpool.size=2
wt.worker.Visualization.threadpool.size=2
wt.worker.PDFGeneration.threadpool.size=2
wt.worker.BackgroundSearchIndexing.threadpool.size=2
```

### 6.3 积压队列清理

```bash
# 查看积压任务
windchill wt.worker.WorkerManager -queue -type PDFGeneration
windchill wt.worker.WorkerManager -queue -type DocumentConversion

# 清理特定队列
windchill wt.worker.WorkerManager -purge -type PDFGeneration -olderThanDays 7

# 强制处理积压
windchill wt.worker.WorkerManager -process -type PDFGeneration -priority 10
```

---

## 7. WRS API 性能优化

### 7.1 WRS 响应时间检查

```bash
# 使用 curl 测试 WRS 响应时间
curl -w "Time: %{time_total}s\n" -u "wcadmin:wcadmin" \
  "http://localhost:7380/Windchill/odata/ProdMgmt/Parts?\$top=10"

# 详细时间分析
curl -w "DNS: %{time_namelookup}s\nConnect: %{time_connect}s\nTLS: %{time_appconnect}s\nStartTransfer: %{time_starttransfer}s\nTotal: %{time_total}s\n" \
  -u "wcadmin:wcadmin" \
  "http://localhost:7380/Windchill/odata/ProdMgmt/Parts?\$top=10"
```

### 7.2 优化 WRS 调用

```properties
# WRS 配置 (wt.properties 或 wrs.properties)
# 最大并发请求数
wt.odata.max.connections=50

# 请求超时（秒）
wt.odata.request.timeout=120

# 分页大小（默认每页返回条数）
wt.odata.default.page.size=100

# 最大展开深度
wt.odata.max.expand.depth=3
```

### 7.3 减少 WRS 负载

**客户端优化建议** (向 API 调用方推荐):

```
- 始终使用 $select 指定需要的字段, 避免 SELECT *
- 使用 $filter 在服务端过滤, 不要全量拉取后在客户端过滤
- 使用 $top + $skip 分页, 单次不超过 1000 条
- 避免深层 $expand (推荐不超过 2 层)
- 使用 $count 获取总数, 不需要先拉取数据
- 对频繁查询的 API 考虑启用结果缓存
```

---

## 8. 监控与性能诊断

### 8.1 Windchill 内置监控

```bash
# 系统健康检查
windchill status -verbose

# 查看 MethodServer 线程堆栈 (需 JDK)
jstack -l $(pgrep -f MethodServer | head -1) > /tmp/threaddump.txt

# 查看 JVM 内存使用
jstat -gcutil $(pgrep -f MethodServer | head -1) 1s 5
jmap -heap $(pgrep -f MethodServer | head -1) 2>/dev/null

# 查看数据库连接池（通过 windchill shell）
windchill shell -c "System.getProperty(\"wt.connection.pool.monitor.active\")"
```

### 8.2 操作系统层面监控

```bash
# CPU 和内存
top -H -p <PID>           # 按线程查看 CPU
vmstat 2 10               # 系统资源概览
iostat -x 2 10            # 磁盘 IO 详情

# 网络
netstat -s                 # 网络统计
sar -n DEV 2 10            # 网卡吞吐量

# 文件句柄
lsof -p <PID> | wc -l      # Windchill 进程文件句柄数
cat /proc/<PID>/limits     # 查看进程限制
```

### 8.3 性能基线建立

建议在系统正常运行时建立性能基线，用于对比异常时的表现：

| 指标 | 基线值 | 告警阈值 | 严重阈值 |
|:-----|:-------|:---------|:---------|
| MethodServer 内存使用率 | 60-70% | >85% | >95% |
| MethodServer GC 暂停时间 | <200ms | >1s | >5s |
| 数据库查询平均响应时间 | <100ms | >500ms | >2s |
| Solr 查询 P99 延迟 | <50ms | >200ms | >1s |
| 后台队列积压数 | <100 | >1000 | >10000 |
| 数据库连接池使用率 | <60% | >80% | >95% |
| CPU 使用率 | <60% | >85% | >95% |

### 8.4 定期巡检建议

```bash
# 每日巡检命令示例
#!/bin/bash
echo "=== MethodServer 进程 ==="
ps -eo pid,%mem,%cpu,args | grep java | grep -v grep

echo "=== 磁盘使用率 ==="
df -h | grep -E "/Windchill|/oracle|/ptc"

echo "=== 系统负载 ==="
uptime

echo "=== Solr 状态 ==="
curl -s "http://localhost:8983/solr/admin/ping" | head -5

echo "=== 后台队列 ==="
windchill wt.worker.WorkerManager -stats
```

---

## 9. 常见问题与故障排查

### 9.1 MethodServer 频繁 Full GC

**现象**: MethodServer 日志中频繁出现 Full GC 记录，用户操作明显卡顿。

**原因**:
- JVM 堆内存不足，`-Xmx` 设置过小
- 存在内存泄漏（如自定义编码中未释放的引用）
- GC 策略不适合

**解决步骤**:

| 步骤 | 操作 | 命令/说明 |
|:-----|:------|:----------|
| 1 | 确认 JVM 参数 | `grep wt.java.args <Windchill>/wt.properties` |
| 2 | 检查 GC 日志 | `grep "Full GC" <Windchill>/logs/MethodServer-*-gc.log` |
| 3 | 分析堆转储 | `jhat <Windchill>/logs/heapdump.hprof` 或使用 Eclipse MAT |
| 4 | 增大堆内存 | 按 2.1 节建议调整 `-Xmx`，建议逐步增加 25% |
| 5 | 改用 G1GC | 添加 `-XX:+UseG1GC` 参数 |
| 6 | 重启 MethodServer | `windchill stop && windchill start` |

**预防**: 生产环境建议启用 `-XX:+HeapDumpOnOutOfMemoryError` 并配置监控告警。

### 9.2 页面加载缓慢（SPL 请求超时）

**现象**: Windchill Web 页面长时间加载，浏览器提示 SPL 请求超时。

**原因**:
- MethodServer 线程池耗尽，请求排队
- 数据库连接池耗尽
- 用户会话过多导致内存不足

**诊断命令**:

```bash
# 检查线程状态（需 JDK）
jstack -l $(pgrep -f "MethodServer" | head -1)
# 导出到文件分析
jstack -l $(pgrep -f "MethodServer" | head -1) > /tmp/threaddump_$(date +%Y%m%d_%H%M%S).txt

# 查看线程池使用率
jstack -l $(pgrep -f "MethodServer" | head -1) | grep -c "RUNNABLE"
```

```sql
-- 检查数据库活动会话数
SELECT COUNT(*) FROM v$session WHERE username = 'WINDCHILL' AND status = 'ACTIVE';
```

**解决**:

| 方案 | 操作 |
|:-----|:------|
| 增加线程池 | 按 2.3 节调大 `wt.method.threadpool.size` |
| 增加数据库连接池 | 按 3.2 节调大 `wt.connection.pool.size.max` |
| 横向扩展 | 在集群中添加 MethodServer 节点 |
| 启用会话超时 | 检查并缩短 `wt.session.timeout` |

### 9.3 搜索返回极慢或超时

**现象**: 全文搜索耗时超过 10 秒，或返回超时错误。

**原因**:
- Solr 索引过大且未优化
- Solr JVM 堆内存不足
- 查询过于宽泛（如通配符前缀查询 `*abc*`）
- 索引碎片过多，段数过多

**诊断**:

```bash
# 检查 Solr 核心状态
curl -s "http://<solr-host>:8983/solr/admin/cores?action=STATUS&core=Windchill" | python -m json.tool

# 查看 Solr JVM 内存
curl -s "http://<solr-host>:8983/solr/admin/info/system?wt=json" | python -c "import sys,json; d=json.load(sys.stdin); print(d['jvm']['memory'])"

# 检查索引段数
curl -s "http://<solr-host>:8983/solr/Windchill/admin/luke" | grep "segmentCount"
```

**解决**:

```bash
# 1. 增大 Solr JVM 堆 (solr.in.sh)
# SOLR_JAVA_MEM="-Xms8g -Xmx8g"

# 2. 强制合并索引段
curl "http://<solr-host>:8983/solr/Windchill/update?optimize=true&maxSegments=5&waitFlush=false"

# 3. 重建索引
windchill wt.index.SolrIndexRebuild

# 4. 优化查询缓存 (solrconfig.xml)
# 增大 filterCache 和 queryResultCache
```

### 9.4 后台 Worker 队列严重积压

**现象**: PDF 生成、文档转换、可视化发布等操作长时间未完成，Worker 队列持续增长。

**原因**:
- Worker 线程池过小
- Worker 进程 CPU 或内存资源不足
- 对端系统（如 PDF 打印机、CAD 服务）响应慢
- Worker 进程内存溢出后自动重启

**诊断**:

```bash
# 查看 Worker 状态
windchill wt.worker.WorkerManager -status -verbose

# 查看特定队列深度
windchill wt.worker.WorkerManager -queue -type PDFGeneration

# 检查 Worker 日志
tail -100 <Windchill>/logs/worker/worker*.log
```

**解决**:

| 方案 | 操作 |
|:-----|:------|
| 增加 Worker 线程 | 按 6.2 节调大 `wt.worker.threadpool.size` |
| 增加 Worker 进程 | 在集群中启动额外的 Worker 节点 |
| 清理过期积压 | `windchill wt.worker.WorkerManager -purge -olderThanDays 3` |
| 调整优先级 | 对紧急任务使用高优先级队列 |

### 9.5 文件上传/下载缓慢

**现象**: 用户上传或下载文件时速度极慢（<1 MB/s）。

**原因**:
- Vault 文件存储路径位于 NFS 挂载且网络延迟高
- 磁盘 IOPS 不足（HDD 而非 SSD）
- 文件过大且未启用分片上传
- Windchill 文件大小限制配置过小

**诊断**:

```bash
# 检查 Vault 存储路径的磁盘 IO
iostat -x 2 5 | grep -E "vault|nfs|sda"

# 测试 NFS 挂载性能
dd if=/dev/zero of=/path/to/vault/test.dat bs=1M count=100 oflag=direct

# 查看文件大小限制
grep "wt.content.upload" <Windchill>/wt.properties
```

**解决**:

```properties
# wt.properties 中调整文件上传限制
wt.content.upload.max.size=524288000    # 500 MB
wt.content.download.buffer.size=65536   # 64 KB buffer

# 启用分片上传 (Web)
wt.content.upload.chunked.enabled=true
wt.content.upload.chunk.size=10485760   # 10 MB per chunk
```

### 9.6 数据库锁冲突

**现象**: 用户操作长时间无响应或报 ORA-00060 (deadlock detected)。

**原因**:
- 多人同时修改同一条记录
- 长时间运行的事务阻塞其他操作
- 索引缺失导致全表扫描，锁定范围过大

**诊断**:

```sql
-- 查找锁阻塞 (Oracle)
SELECT l1.sid AS blocked_sid,
       l2.sid AS blocking_sid,
       s1.username AS blocked_user,
       s2.username AS blocking_user,
       s1.sql_id AS blocked_sql,
       s2.sql_id AS blocking_sql,
       l1.type
FROM v$lock l1
JOIN v$lock l2 ON l1.id1 = l2.id1 AND l1.id2 = l2.id2
JOIN v$session s1 ON l1.sid = s1.sid
JOIN v$session s2 ON l2.sid = s2.sid
WHERE l1.block = 0 AND l2.block = 1
  AND l1.type IN ('TX', 'TM');
```

```sql
-- 查找长时间运行的 SQL
SELECT sid, serial#, username, status,
       ROUND(last_call_et / 60, 1) AS minutes_since_last_call,
       sql_id, module
FROM v$session
WHERE username = 'WINDCHILL'
  AND status = 'ACTIVE'
  AND last_call_et > 300   -- 超过 5 分钟
ORDER BY last_call_et DESC;
```

**解决**:

```bash
# 1. 在 Windchill 端杀死阻塞会话
# 2. 优化慢查询减少事务持续时间
# 3. 在高峰时段避免批量更新操作
# 4. 检查是否存在缺失索引（按 3.1 节方法）
```

### 9.7 内存泄漏导致 OOM

**现象**: MethodServer 运行几天后内存持续增长，最终 OOM 崩溃。

**原因**:
- 自定义编码中未释放的对象引用
- Windchill 已知缺陷（SPR 相关）
- Session 未正确关闭

**分析步骤**:

```bash
# 1. 捕获堆转储
# 自动: 启动参数中配置 -XX:+HeapDumpOnOutOfMemoryError
# 手动:
jmap -dump:live,format=b,file=<Windchill>/logs/heapdump_$(date +%Y%m%d).hprof <PID>

# 2. 分析堆转储（推荐 Eclipse MAT）
# MAT 分析要点:
# - 按 retained size 排序，找出最大对象
# - 检查类加载器泄漏
# - 检查 ThreadLocal 泄漏

# 3. 对比分析（需要多个时间点的堆转储）
# 使用 jhat 快速浏览
jhat -port 7400 <Windchill>/logs/heapdump.hprof
# 浏览器访问 http://localhost:7400
```

---

## 10. 验证检查清单

实施性能优化后，使用以下检查清单验证优化效果：

### 10.1 JVM / MethodServer

- [ ] MethodServer 已成功重启无报错
- [ ] 调整后的 `-Xmx` 参数已生效（`jmap -heap <PID>` 确认）
- [ ] Full GC 频率降低到每小时内不超过 1 次
- [ ] GC 最大停顿时间小于 1 秒
- [ ] 线程池使用率在 60-80% 之间，无长时间排队
- [ ] MethodServer 启动后 24 小时内存无明显泄露增长

### 10.2 数据库

- [ ] 数据库连接池使用率低于 80%
- [ ] TOP 20 慢查询已优化到 1 秒以内
- [ ] 关键表统计信息已更新
- [ ] 索引碎片率低于 20%
- [ ] 无长时间锁等待（`last_call_et` > 300s 的会话数 < 5）

### 10.3 Solr 搜索

- [ ] Solr 服务正常运行，核心状态为 green
- [ ] 搜索响应时间 P99 < 500ms
- [ ] 索引段数已优化（< 50 段）
- [ ] 索引近实时同步延迟 < 5 分钟

### 10.4 Worker 后台队列

- [ ] 各 Worker 队列无积压（积压数 < 100）
- [ ] 文档转换/PDF 生成等后台任务按时完成
- [ ] Worker 日志无 ERROR 级别异常

### 10.5 用户体验

- [ ] 页面加载时间 < 5 秒
- [ ] 搜索 < 3 秒返回结果
- [ ] 文件上传/下载速度正常
- [ ] WRS API 调用响应 < 2 秒

---

## 11. knowagent 运维命令

以下 knowagent 命令可直接用于 Windchill 性能诊断和优化：

```bash
# === 系统状态 ===

# 查看 MethodServer 状态
windchill_server_methodserver(action="status")

# 重启 MethodServer
windchill_server_methodserver(action="restart")

# 查看系统健康检查报告
windchill_server_healthcheck()

# 查看 JVM 内存使用
windchill_server_jvmmemory()

# 查看线程堆栈
windchill_server_threaddump()

# === 数据库 ===

# 查看当前最消耗资源的 SQL
windchill_database_topsql(top=20)

# 查看数据库锁冲突
windchill_database_locks()

# 收集表统计信息
windchill_database_gather_stats(tables=["WTPART", "WTDOCUMENT", "WTCHANGEORDER2"])

# === Solr ===

# 查看 Solr 状态
windchill_solr_status()

# 重建 Solr 索引
windchill_solr_rebuild(batchsize=1000, threads=4)

# 优化 Solr 索引段
windchill_solr_optimize(segments=5)

# === Worker/后台队列 ===

# 查看 Worker 队列状态
windchill_worker_status()

# 清理过期积压
windchill_worker_purge(type="PDFGeneration", older_than_days=7)

# === 缓存 ===

# 查看缓存命中率
windchill_cache_stats()

# 清空对象缓存
windchill_cache_flush(type="all")

# === 性能报告 ===

# 生成性能分析报告
windchill_performance_report(days=7)
```

---

## 12. 最佳实践与注意事项

### 配置变更流程

1. **备份** — 修改 `wt.properties` 前先备份：
   ```bash
   cp <Windchill>/wt.properties <Windchill>/wt.properties.$(date +%Y%m%d)
   ```

2. **灰度测试** — 先在测试环境验证，再部署生产

3. **逐项变更** — 每次只改一个参数，验证效果后再改下一个

4. **变更记录** — 记录所有变更及其原因、日期、效果

### 性能调优原则

- **先监控再优化**：没有数据的猜测是浪费时间的，先收集性能基线
- **从最严重的瓶颈开始**：使用 80/20 法则，解决前 20% 的瓶颈带来 80% 的收益
- **关注端到端延迟**：不要只优化单个组件，考虑完整的请求链路
- **避免过度调优**：系统在合理范围内运行即可，过度配置不会带来线性收益
- **定期复核**：随着业务增长和数据量增加，原参数可能不再适用

### Windchill 版本相关

| Windchill 版本 | 推荐 JVM | 推荐 GC 策略 | 注意事项 |
|:---------------|:---------|:-------------|:---------|
| 11.0 M020+ | G1GC 或 Parallel | G1GC | 支持 CMS 废弃后的最佳选择 |
| 12.0+ | G1GC | G1GC | 默认使用 G1GC |
| 12.1+ | G1GC 或 ZGC | G1GC (推荐 ZGC 实验) | ZGC 需要 JDK 11+ |

---

## 参考资料

- PTC Windchill Performance Guide
- PTC WRS Performance Best Practices — https://support.ptc.com/help/windchill_rest_services/r2.5/en/
- PTC MethodServer Memory Tuning Guide
- Oracle Performance Tuning Guide
- [Windchill-MethodServer排查指南.md](./Windchill-MethodServer排查指南.md)
- [Windchill-Solr索引排查指南.md](./Windchill-Solr索引排查指南.md)
- [Windchill-集群安装配置指南.md](./Windchill-集群安装配置指南.md)
- [Windchill-电子仓库排查指南.md](./Windchill-电子仓库排查指南.md)
