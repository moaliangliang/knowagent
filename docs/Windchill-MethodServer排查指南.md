# Windchill MethodServer 排查指南

> **版本**: V2.0  
> **适用**: Windchill PDMLink 10.x / 11.x / 12.x  
> **更新日期**: 2026-06-24  
> **关联项目**: knowagent 知行 AI 知识助手

---

## 目录

1. [架构概述](#1-架构概述)
2. [MethodServer 核心服务](#2-methodserver-核心服务)
3. [常见问题分类](#3-常见问题分类)
4. [通用排查流程](#4-通用排查流程)
5. [数据库排查](#5-数据库排查)
6. [JVM 性能排查](#6-jvm-性能排查)
7. [实际案例](#7-实际案例)
8. [验证与巡检](#8-验证与巡检)
9. [knowagent 自动化对接](#9-knowagent-自动化对接)
10. [最佳实践](#10-最佳实践)
11. [参考文档](#11-参考文档)

---

## 1. 架构概述

### 1.1 组件架构图

```
┌─────────────────────────────────────────────────────┐
│                    Load Balancer                     │
│                    (Apache / Nginx)                  │
└──────────┬──────────────────────────┬────────────────┘
           │                          │
           ▼                          ▼
┌───────────────────┐   ┌───────────────────────────┐
│   Apache Tomcat    │   │     Apache Tomcat         │
│  (Windchill HTTP)  │   │   (Windchill HTTP)       │
└─────────┬─────────┘   └───────────┬───────────────┘
          │                          │
          ▼                          ▼
┌─────────────────────────────────────────────────────┐
│               MethodServer (Java)                    │
│            wt.method.ServerLauncher                  │
│          — 业务逻辑层，后台事务处理                    │
└──────────┬──────────────────────────┬────────────────┘
           │                          │
           ▼                          ▼
┌───────────────────┐   ┌───────────────────────────┐
│   Oracle / PostgreSQL │    Windchill File Vaults    │
│   (Windchill Schema)  │    (主 vault / 副本 vault)   │
└───────────────────┘   └───────────────────────────┘
```

### 1.2 关键端口

| 端口 | 服务 | 用途 | 配置文件 |
|------|------|------|---------|
| 80 / 443 | Apache / Nginx | HTTP / HTTPS 反向代理 | `httpd.conf` |
| 8000 / 8443 | Apache Tomcat | Windchill Servlet 容器 | `web.xml` |
| 7222 | JMS RMI 端口 | 客户端消息连接 | `msgservice.properties` |
| 7223 | JMS TCP 端口 | 内部消息通信 | `msgservice.properties` |
| 8080 | MethodServer 管理端口 | HTTP 管理接口 | `wt.properties` |
| 1521 / 5432 | 数据库 | Oracle / PostgreSQL | `db.properties` |
| 6379 | Redis | knowagent 缓存 / Celery Broker | `redis.conf` |
| 8000（容器内） | knowagent 后端 | FastAPI 服务 | `docker-compose.yml` |

### 1.3 核心配置文件

| 文件路径 | 用途 |
|----------|------|
| `$WT_HOME/site.xconf` | Windchill 核心配置（连接池、JVM、日志） |
| `$WT_HOME/WEB-INF/web.xml` | Tomcat Servlet 配置 |
| `$WT_HOME/codebase/wt.properties` | Windchill 运行时属性 |
| `$WT_HOME/db/db.properties` | 数据库连接配置 |
| `$WT_HOME/msgservice.properties` | JMS 消息服务配置 |

### 1.4 核心服务线程

| 服务 | 职责 |
|------|------|
| Manager Service | 处理方法服务器管理请求（启动、停止、状态查询） |
| Scheduler Service | 执行定时任务（索引同步、报表生成、数据清理） |
| ESI Service (Event Service Infrastructure) | 处理异步事件队列（工作流、通知、索引更新） |
| Worker Manager | 管理后台 Worker 进程的创建和销毁 |
| Queue Processor | 多队列并行处理（method / background / resource / event） |

### 1.5 启动流程

```
windchill start
    │
    ├─ 1. 启动 TIBCO JMS (msgservice)
    │      └─ 检查端口 7222/7223
    │
    ├─ 2. 启动 MethodServer (JVM)
    │      ├─ 加载 wt.properties 系统配置
    │      ├─ 初始化 JNDI / RMI Registry
    │      ├─ 建立数据库连接池
    │      ├─ 初始化缓存 (QueryCache, TypeCache)
    │      ├─ 启动队列处理器 (MethodServerQueueProcessor)
    │      ├─ 注册 JMX MBean
    │      └─ 启动 Worker 管理器
    │
    ├─ 3. 启动 Apache HTTP Server
    │
    └─ 4. 验证：windchill status
```

---

## 2. MethodServer 核心服务

### 2.1 队列处理器（Queue Processor）

MethodServer 内部维护多个任务队列，核心队列包括：

| 队列名称 | 用途 | 默认消费者数 | 常见瓶颈 |
|----------|------|-------------|---------|
| `method` | 通用方法调用 | 5 | 慢 SQL / 锁等待 |
| `background` | 后台任务（索引、导出） | 2 | I/O 等待 |
| `resource` | 资源密集型任务 | 1 | CPU 密集型计算 |
| `event` | Windchill 事件驱动任务 | 3 | 事件处理器死循环 |

### 2.2 连接池

| 资源池 | 配置位置 | 默认大小 | 监控方式 |
|--------|---------|---------|---------|
| DB 连接池 | `db.properties` / `site.xconf` | 20-50 | `SELECT * FROM v$session` (Oracle) |
| RMI 连接池 | `wt.rmi.*` | 50 | `ss -tlnp \| grep 9200` |
| JMS 连接池 | `msgservice.properties` | 10 | JConsole MBean |

### 2.3 关键日志文件

| 日志文件 | 路径 | 主要用途 |
|---------|------|---------|
| MethodServer 主日志 | `<Windchill>/logs/MethodServer-YYYY-MM-DD.log` | 业务操作、异常堆栈、服务启动/停止 |
| MethodServer GC 日志 | `<Windchill>/logs/MethodServer-*-GC.log*` | JVM 垃圾回收分析 |
| JMS 日志 | `<Windchill>/logs/msgservice.log` | JMS 消息服务启动和运行 |
| Worker 日志 | `<Windchill>/logs/Worker-*.log` | 后台 Worker 进程输出 |
| HTTP Server 日志 | `<Windchill>/logs/access_log` | HTTP 请求访问记录 |
| 标准输出 | `<Windchill>/logs/stdout.log` | System.out 和 System.err 输出 |
| SQL 跟踪日志 | `<Windchill>/logs/sqltrace.log` | 启用了 SQL 跟踪时记录所有 SQL |
| JVM 崩溃日志 | `<Windchill>/hs_err_pid*.log` | JVM 致命崩溃时生成 |

---

## 3. 常见问题分类

| 类别 | 典型表现 | 优先排查方向 |
|------|---------|-------------|
| 数据库 | 操作超时、死锁、连接池耗尽 | DB 会话、锁等待、慢查询 |
| JVM 内存 | OutOfMemoryError、GC 频繁 | 堆转储、GC 日志 |
| 队列积压 | 操作不响应、后台任务停滞 | 事件队列表、队列处理器状态 |
| 配置错误 | 启动失败、部分功能异常 | site.xconf、wt.properties |
| 文件系统 | 上传/下载失败、vault 异常 | 磁盘空间、vault 权限 |
| 网络 | RMI 超时、集群节点失联 | 端口连通性、防火墙策略 |

---

## 4. 通用排查流程

### 4.1 事前——信息收集

```bash
# 1. 检查 MethodServer 进程状态
ps -ef | grep MethodServer
jps -l | grep MethodServer

# 2. 检查 RMI 端口监听
ss -tlnp | grep 9200       # Linux
lsof -i :9200               # macOS / BSD

# 3. 查看日志尾部
tail -500f $WT_HOME/logs/MethodServer-$(date +%Y-%m-%d).log

# 4. 查看线程转储（Thread Dump）
jstack -l <PID> > /tmp/threaddump_$(date +%Y%m%d_%H%M%S).txt

# 5. 查看堆内存使用
jmap -heap <PID>

# 6. 查看 GC 统计
jstat -gcutil <PID> 1s 10

# 7. 检查磁盘空间（vault 目录）
df -h $WT_HOME/filevaults

# 8. 查看 MethodServer 运行状态
windchill status
```

### 4.2 事中——分级排查

| 步骤 | 检查项 | 命令 / SQL | 预期结果 |
|------|--------|-----------|---------|
| S1 | 进程存活 | `ps -ef \| grep MethodServer` | 至少一个 MethodServer 进程 |
| S2 | CPU 使用率 | `top -p <PID>` | CPU < 80% |
| S3 | 堆内存使用 | `jmap -heap <PID>` | 堆使用率 < 85% |
| S4 | GC 频率 | `jstat -gcutil <PID> 2s 10` | FGC <= 2/小时 |
| S5 | DB 会话数 | 见 §5.1 | < max_connections |
| S6 | 锁等待 | 见 §5.2 | 无长时间等待锁 |
| S7 | 事件队列 | 见 §5.4 | 无长时间滞留事件 |
| S8 | 连接池 | 见 §5.5 | 活跃连接 < 80% 最大 |

### 4.3 事后——根因定位

```bash
# 生成线程转储（连续 3 次，间隔 5 秒）
for i in 1 2 3; do
  jstack -l $PID > /tmp/td_$i_$(date +%s).txt
  sleep 5
done

# 生成堆转储（保留现场）
jmap -dump:live,format=b,file=/tmp/heap_$(date +%Y%m%d).hprof $PID

# 检查打开的 fd 数
lsof -p $PID | wc -l

# 检查网络连接状态
lsof -p $PID -i | head -50

# 统计线程状态
grep "java.lang.Thread.State:" /tmp/td_1_*.txt | sort | uniq -c | sort -rn
```

---

## 5. 数据库排查

### 5.1 当前会话数

**Oracle:**
```sql
SELECT COUNT(*) AS session_count FROM v$session
WHERE username IS NOT NULL AND type != 'BACKGROUND';
```

**PostgreSQL:**
```sql
SELECT COUNT(*) AS session_count FROM pg_stat_activity
WHERE usename IS NOT NULL AND state != 'idle';
```

### 5.2 锁等待检测

**Oracle:**
```sql
SELECT
  l.session_id,
  l.locked_mode,
  o.object_name,
  s.sid,
  s.serial#,
  s.username,
  s.status,
  s.sql_id,
  s.event,
  s.wait_class,
  s.seconds_in_wait
FROM v$locked_object l
JOIN dba_objects o ON l.object_id = o.object_id
JOIN v$session s ON l.session_id = s.sid
ORDER BY s.seconds_in_wait DESC;
```

**PostgreSQL:**
```sql
SELECT
  a.pid,
  a.usename,
  a.state,
  a.query,
  a.wait_event_type,
  a.wait_event,
  a.query_start,
  a.state_change,
  l.locktype,
  l.mode,
  l.granted
FROM pg_locks l
JOIN pg_stat_activity a ON l.pid = a.pid
WHERE a.state != 'idle'
  AND NOT l.granted
ORDER BY a.query_start;
```

### 5.3 慢查询定位

**Oracle:**
```sql
SELECT
  sql_id,
  executions,
  elapsed_time/1000000 AS elapsed_sec,
  cpu_time/1000000 AS cpu_sec,
  buffer_gets,
  disk_reads,
  rows_processed,
  SQL_FULLTEXT
FROM v$sql
WHERE elapsed_time > 1000000   -- 超过 1 秒
ORDER BY elapsed_time DESC
WHERE ROWNUM <= 10;
```

**PostgreSQL:**
```sql
-- 需要启用 pg_stat_statements 扩展
SELECT
  queryid,
  calls,
  total_exec_time / 1000 AS total_sec,
  mean_exec_time / 1000 AS mean_sec,
  rows,
  shared_blks_hit,
  shared_blks_read,
  query
FROM pg_stat_statements
WHERE total_exec_time > 1000000   -- 超过 1 秒
ORDER BY total_exec_time DESC
LIMIT 10;
```

### 5.4 事件队列积压检查

**Oracle:**
```sql
-- 事件队列状态统计
SELECT
  eq.clazz_name,
  eq.event_name,
  COUNT(*) AS pending_count,
  MIN(eq.created_on) AS oldest_event_time,
  MAX(eq.created_on) AS newest_event_time,
  ROUND(AVG(EXTRACT(EPOCH FROM (SYSTIMESTAMP - eq.created_on)) / 60)) AS avg_age_min
FROM wt_event_queue eq
WHERE eq.status = 'pending'
GROUP BY eq.clazz_name, eq.event_name
ORDER BY pending_count DESC;

-- 队列中滞留超过 30 分钟的事件
SELECT * FROM wt_event_queue
WHERE status = 'pending'
  AND created_on < SYSDATE - INTERVAL '30' MINUTE;
```

**PostgreSQL:**
```sql
-- 事件队列状态统计
SELECT
  eq.clazz_name,
  eq.event_name,
  COUNT(*) AS pending_count,
  MIN(eq.created_on) AS oldest_event_time,
  MAX(eq.created_on) AS newest_event_time,
  ROUND(AVG(EXTRACT(EPOCH FROM (NOW() - eq.created_on)) / 60)) AS avg_age_min
FROM wt_event_queue eq
WHERE eq.status = 'pending'
GROUP BY eq.clazz_name, eq.event_name
ORDER BY pending_count DESC;

-- 队列中滞留超过 30 分钟的事件
SELECT * FROM wt_event_queue
WHERE status = 'pending'
  AND created_on < NOW() - INTERVAL '30' MINUTE;

-- 清理老化事件（谨慎操作）
-- UPDATE wt_event_queue SET status = 'failed'
-- WHERE status = 'pending' AND created_on < NOW() - INTERVAL '2' HOUR;
```

### 5.5 连接池使用情况

**Oracle:**
```sql
SELECT
  machine,
  program,
  username,
  COUNT(*) AS connections,
  SUM(CASE WHEN status = 'ACTIVE' THEN 1 ELSE 0 END) AS active,
  SUM(CASE WHEN status = 'INACTIVE' THEN 1 ELSE 0 END) AS inactive
FROM v$session
WHERE username IS NOT NULL
  AND type != 'BACKGROUND'
GROUP BY machine, program, username
ORDER BY connections DESC;
```

**PostgreSQL:**
```sql
SELECT
  application_name,
  client_addr,
  usename,
  COUNT(*) AS connections,
  SUM(CASE WHEN state = 'active' THEN 1 ELSE 0 END) AS active,
  SUM(CASE WHEN state = 'idle' THEN 1 ELSE 0 END) AS idle
FROM pg_stat_activity
WHERE usename IS NOT NULL
  AND pid != pg_backend_pid()
GROUP BY application_name, client_addr, usename
ORDER BY connections DESC;
```

### 5.6 数据库性能统计

**Oracle:**
```sql
-- 系统级等待事件
SELECT
  event,
  total_waits,
  time_waited_micro / 1000000 AS time_waited_sec,
  average_wait_micro / 1000 AS avg_wait_ms,
  wait_class
FROM v$system_event
WHERE wait_class != 'Idle'
ORDER BY time_waited_micro DESC
WHERE ROWNUM <= 10;

-- 表空间使用率
SELECT
  tablespace_name,
  ROUND(SUM(bytes)/1024/1024/1024, 2) AS total_gb,
  ROUND(SUM(MAXBYTES - bytes)/1024/1024/1024, 2) AS free_gb,
  ROUND(SUM(bytes)/SUM(MAXBYTES)*100, 2) AS used_pct
FROM dba_data_files
GROUP BY tablespace_name
ORDER BY used_pct DESC;
```

**PostgreSQL:**
```sql
-- 等待事件
SELECT
  wait_event_type,
  wait_event,
  COUNT(*) AS waiting_sessions
FROM pg_stat_activity
WHERE wait_event IS NOT NULL
  AND state != 'idle'
GROUP BY wait_event_type, wait_event
ORDER BY waiting_sessions DESC;

-- 表大小排行
SELECT
  schemaname,
  tablename,
  pg_size_pretty(pg_total_relation_size(schemaname || '.' || tablename)) AS total_size
FROM pg_tables
WHERE schemaname = 'public'
ORDER BY pg_total_relation_size(schemaname || '.' || tablename) DESC
LIMIT 20;
```

### 5.7 启用慢 SQL 日志的配置

在 `<Windchill>/site.xconf` 中增加或修改：

```xml
<Property name="wt.logging.sql.trace" value="true"/>
<Property name="wt.logging.sql.limit" value="10000"/>
<Property name="wt.logging.sql.file" value="logs/sqltrace.log"/>
```

执行 `xconfmanager -p` 后生效。

---

## 6. JVM 性能排查

### 6.1 堆内存分析

```bash
# 检查堆配置
jmap -heap <PID>

# 关键关注指标
# - Heap Usage 中 PS Old Gen 使用率 > 90% => 即将 OOM
# - Metaspace 持续增长 => 类加载泄漏
```

### 6.2 GC 日志分析

```bash
# 查看最近 Full GC 事件
grep "Full GC" $WT_HOME/logs/MethodServer-*-GC.log | tail -20

# 统计 Full GC 总次数
grep -c "Full GC" $WT_HOME/logs/MethodServer-*-GC.log

# 统计 GC 暂停时间（单位：秒）
awk '/Full GC/ {print $NF}' $WT_HOME/logs/MethodServer-*-GC.log \
  | awk -F'[=\\.]' '{sum+=$2} END {print "Total Full GC pause sec:", sum}

# 使用 GCViewer 图形化分析
java -jar gcviewer.jar $WT_HOME/logs/MethodServer-*-GC.log
```

### GC 正常阈值

| 指标 | 正常 | 警告 | 严重 |
|------|------|------|------|
| Young GC 频率 | < 1次/秒 | 1-5次/秒 | > 5次/秒 |
| Full GC 频率 | < 1次/小时 | 1-5次/小时 | > 5次/小时 |
| Full GC 暂停时间 | < 1秒 | 1-3秒 | > 3秒 |
| 堆使用率（GC 后） | < 40% | 40-70% | > 70% |

### 6.3 线程状态分析

```bash
# 生成线程转储并统计状态
jstack -l <PID> > /tmp/td.txt
grep -E "java.lang.Thread.State:" /tmp/td.txt | sort | uniq -c | sort -rn

# 输出示例：
#  45 java.lang.Thread.State: RUNNABLE
#  12 java.lang.Thread.State: TIMED_WAITING (on object monitor)
#   8 java.lang.Thread.State: WAITING (on object monitor)
#   5 java.lang.Thread.State: BLOCKED (on object monitor)
```

**线程状态解读:**

| 状态 | 含义 | 关注程度 |
|------|------|---------|
| RUNNABLE | 正在执行 | 正常（需关注 CPU 消耗） |
| TIMED_WAITING | 带超时等待 | 正常（线程池空闲） |
| WAITING | 永久等待 | 可疑（可能等待不释放的资源） |
| BLOCKED | 阻塞（等待锁） | **高**（需检查锁竞争） |

```bash
# 查找 BLOCKED 状态的线程（可能存在死锁）
grep -B5 "BLOCKED" /tmp/td.txt | grep -v "BLOCKED"
```

### 6.4 JVM 参数推荐

```properties
# site.xconf 中推荐的 JVM 参数（需根据实际内存调整）
# 堆大小：总物理内存的 50%-60%，不超过 32GB（否则指针压缩失效）
wt.java.args=-Xms8g -Xmx8g -Xmn2g

# GC 选择（JDK 8 推荐 G1，JDK 11+ 默认 G1）
wt.java.args=${wt.java.args} -XX:+UseG1GC -XX:MaxGCPauseMillis=200
wt.java.args=${wt.java.args} -XX:+DisableExplicitGC
wt.java.args=${wt.java.args} -XX:+HeapDumpOnOutOfMemoryError
wt.java.args=${wt.java.args} -XX:HeapDumpPath=$WT_HOME/logs/heapdump.hprof

# 元空间
wt.java.args=${wt.java.args} -XX:MetaspaceSize=256m -XX:MaxMetaspaceSize=512m

# GC 日志
wt.java.args=${wt.java.args} -Xloggc:$WT_HOME/logs/MethodServer-GC.log
wt.java.args=${wt.java.args} -XX:+PrintGCDetails -XX:+PrintGCDateStamps
wt.java.args=${wt.java.args} -XX:+PrintHeapAtGC
wt.java.args=${wt.java.args} -XX:+UseGCLogFileRotation
wt.java.args=${wt.java.args} -XX:NumberOfGCLogFiles=10 -XX:GCLogFileSize=10M

# 远程调试（需要时启用）
# wt.java.args=${wt.java.args} -Djava.rmi.server.hostname=<SERVER_IP>
```

---

## 7. 实际案例

### 案例 1：MethodServer 因慢 SQL 导致假死

**现象：** 用户操作 Windchill 界面长时间无响应，MethodServer 日志停留在某条 SQL 执行中超过 5 分钟。

**日志：**
```
2024-01-15 14:23:10,234 [http-nio-8000-exec-8] WARN  wt.method.MethodServerQueueProcessor
  - Queue 'method' has 47 pending tasks, oldest waiting 185 seconds
```

**排查过程：**

1. `jstack` 查看 MethodServer 线程，发现多个 `http-nio` 线程在 `WAITING` 状态：
   ```
   "http-nio-8000-exec-8" #45 daemon prio=5 os_prio=0 tid=0x00007f...
     java.lang.Thread.State: WAITING (on object monitor)
        at java.lang.Object.wait(Native Method)
        at wt.method.MethodServerQueueProcessor.getNextTask(..)
   ```
2. 检查 `v$session`，发现一个运行了 200+ 秒的 SQL：
   ```sql
   SELECT * FROM wtobject WHERE ... (缺少索引的全表扫描)
   ```
3. 使用 `v$sql` 定位到具体查询，发现缺少组合索引。

**解决方案：**
```sql
-- 创建缺失的索引
CREATE INDEX idx_wtobject_latestiteration ON wtobject (latestiteration, state, type);
```

**效果：** 查询从 200 秒降至 0.3 秒，队列积压 2 分钟内全部消化。

---

### 案例 2：Metaspace 不足导致 Full GC 频繁

**现象：** 高峰期 MethodServer 每秒停顿 3-5 秒，前端大量超时。

**日志：**
```
2024-02-20 10:15:22,345 [GC (Allocation Failure) -- 5098M->4850M(8192M), 2.345 secs]
2024-02-20 10:15:27,890 [Full GC (Metadata GC Threshold) -- 6850M->3200M(8192M), 8.122 secs]
```

**排查过程：**

1. `jstat -gcutil <PID> 2s 10` 观察到：
   ```
   S0  S1  E    O    M    CCS  YGC  YGCT  FGC  FGCT   GCT
   0.00 0.00 95% 82% 99% 95%  45   12.3  12   45.2   57.5
   ```
   Metaspace(M) 使用率 99%，频繁触发 Full GC。

2. 查看 `site.xconf` 发现 Metaspace 未设置，JVM 默认 MetaspaceSize 仅为约 21MB。

3. `jmap -clstats <PID>` 确认大量动态生成类（Groovy 脚本/自定义委派）。

**解决方案：**
```xml
<!-- site.xconf 中增加 -->
<JvmArgs>-XX:MetaspaceSize=256m -XX:MaxMetaspaceSize=512m</JvmArgs>
```

**效果：** Full GC 频率从每小时 12 次降至每日不足 1 次。

---

### 案例 3：事件队列积压导致后台任务无法执行

**现象：** Windchill 检出/检入后，文档索引更新延迟数小时。

**日志：**
```
2024-03-10 09:00:00,111 [background-1] INFO  wt.events.EventProcessor
  - Event queue: WTDocument.modify, pending: 2345, oldest: 2024-03-10 01:30:22
```

**排查过程：**

1. 查询事件队列：
   ```sql
   SELECT status, COUNT(*) FROM wt_event_queue GROUP BY status;
   -- 结果：PENDING: 3456, PROCESSING: 2, FAILED: 123
   ```
2. 发现 123 个 FAILED 事件持续被重试，阻塞了后续事件处理。
3. 查看失败事件详情，根因为自定义事件处理器抛出 `NullPointerException`。

**解决方案：**
```sql
-- 临时方案：标记阻塞的失败事件
UPDATE wt_event_queue SET status = 'processed'
WHERE status = 'FAILED' AND created_on < SYSDATE - 1;

-- 长期方案：修复自定义事件处理器中的 NPE
```

---

### 案例 4：数据库连接池耗尽导致 MethodServer 无响应

**现象：** Windchill 间歇性报错 "Cannot get connection from pool"，Tomcat 线程堆积。

**日志：**
```
2024-04-05 11:30:00,567 [http-nio-8000-exec-42] ERROR wt.pom.DatasourceManager
  - Unable to get JDBC Connection from pool, active: 50, maxActive: 50, idle: 0
```

**排查过程：**

1. 检查 `v$session`，发现 3 个 MethodServer 进程各占用约 15-20 个连接。
2. 检查慢查询，发现一条全表扫描的查询执行时间约 30 秒。
3. 连接池最大为 50，慢查询占用了 20+ 连接，导致其余线程等待。

```sql
-- 查看连接来源
SELECT machine, program, COUNT(*) FROM v$session
WHERE username = 'WINDCHILL'
GROUP BY machine, program;
```

**解决方案：**
```properties
# 在 site.xconf 中增加连接池参数
<Property name="wt.db.connectionPool.max" value="100"/>
<Property name="wt.db.connectionPool.timeout" value="300"/>
<Property name="wt.db.connectionPool.idleTestInterval" value="60"/>
<Property name="wt.db.connectionPool.removeAbandoned" value="true"/>
<Property name="wt.db.connectionPool.removeAbandonedTimeout" value="60"/>
```

---

### 案例 5：RMI 端口冲突导致 MethodServer 启动失败

**现象：** MethodServer 启动十几秒后自动退出，`methodserver.log` 无明确错误。

**日志：**
```
2024-05-18 08:00:00,001 [main] INFO  wt.method.MethodServerLauncher
  - Initializing MethodServer RMI Registry on port 9200...
2024-05-18 08:00:15,032 [main] ERROR wt.method.MethodServerLauncher
  - Failed to start MethodServer: java.rmi.server.ExportException:
    Port already in use: 9200
```

**排查过程：**

1. `ss -tlnp | grep 9200` 确认 9200 端口被另一个 Java 进程占用。
2. `lsof -i :9200` 定位到冲突进程为另一个 Windchill 实例。
3. 两个实例在 `site.xconf` 中配置了相同的 RMI 端口范围。

**解决方案：**
```xml
<!-- 在 site.xconf 中为每个实例分配独立端口范围 -->
<JvmArgs>-Dwt.rmi.registryPort=9201</JvmArgs>
<JvmArgs>-Dwt.rmi.serverPortBase=9210</JvmArgs>
<JvmArgs>-Dwt.rmi.serverPortRange=10</JvmArgs>
```

---

## 8. 验证与巡检

### 8.1 启动后检查清单

- [ ] `windchill status` 显示 MethodServer 状态为 `RUNNING`
- [ ] JMS 状态为 `RUNNING`，端口 7222/7223 正常监听
- [ ] 浏览器访问 Windchill 主页正常响应
- [ ] MethodServer 日志最后 100 行无 ERROR/FATAL 级别日志
- [ ] 堆内存使用率稳定，无明显泄漏趋势
- [ ] 数据库连接池有充足空闲连接
- [ ] 文件 vault 目录 `df -h $WT_HOME/filevaults` 空间充足

### 8.2 性能检查清单

- [ ] Active requests 数量在合理范围（通常 < 50）
- [ ] Queue depth 长期为 0（或短时间内即清空）
- [ ] 堆使用率 `jstat -gcutil <PID> | awk '{print $4}'` < 80%
- [ ] Full GC 频率 < 1次/小时
- [ ] 单次 Full GC 停顿时间 < 5秒
- [ ] Thread Dump 中 BLOCKED 线程数 < 3
- [ ] DB 无长时间运行的阻塞会话（last_call_et > 300秒）

### 8.3 定期巡检

```bash
# 推荐脚本：每日定时巡检
#!/bin/bash
# crontab: 0 8 * * * /opt/scripts/windchill_healthcheck.sh

WT_HOME=/opt/ptc/Windchill
PID=$(pgrep -f MethodServer)

if [ -z "$PID" ]; then
  echo "CRITICAL: MethodServer is DOWN"
  # 触发告警 + 自动重启
else
  CPU=$(ps -p $PID -o %cpu --no-headers)
  HEAP=$(jstat -gcutil $PID 2>/dev/null | tail -1 | awk '{print $4}')
  GC_COUNT=$(grep -c "Full GC" $WT_HOME/logs/MethodServer-*-GC.log 2>/dev/null)
  echo "OK PID=$PID CPU=$CPU% HEAP_OLD=$HEAP% FULL_GC_TODAY=$GC_COUNT"
fi
```

#### 定期巡检项备忘

- [ ] 磁盘使用率（日志目录、数据目录 < 80%）
- [ ] JVM 内存趋势（已用内存是否持续增长）
- [ ] ESI 事件队列无积压（待处理事件 < 1000）
- [ ] Worker 进程数不超过配置上限
- [ ] 系统物理内存和 SWAP 使用情况
- [ ] Java 版本和 Windchill 补丁级别

---

## 9. knowagent 自动化对接

> knowagent 知行 AI 知识助手已集成 MethodServer 排查能力，通过自然语言交互即可完成以下操作。

### 9.1 状态查询

```bash
# 查询 MethodServer 进程状态
curl -s http://localhost:8000/api/windchill/health | jq .
# Response:
# {
#   "status": "running",
#   "pid": 12345,
#   "uptime": "2 days, 3 hours",
#   "cpu": 12.5,
#   "heap_usage": 45.2,
#   "thread_count": 85,
#   "active_db_connections": 12
# }

# 查看 MethodServer 运行状态
windchill_server_methodserver(action="status")
```

### 9.2 重启 MethodServer

```bash
# MethodServer 重启
curl -s -X POST http://localhost:8000/api/windchill/restart | jq .
# Response:
# { "status": "initiated",
#   "message": "MethodServer restart has been initiated. Check /api/windchill/health for status." }

# knowagent 平台命令
windchill_server_methodserver(action="restart")
windchill_server_methodserver(action="restart_jms")    # 仅重启 JMS
windchill_server_methodserver(action="restart_worker") # 仅重启 Worker 管理器
```

### 9.3 日志分析

```bash
# 向 knowagent 提问日志分析
curl -s http://localhost:8000/api/chat \
  -H 'Content-Type: application/json' \
  -d '{
    "message": "分析 MethodServer 日志，查找最近 1 小时的 ERROR 和 WARN 级别日志，并给出可能的原因"
  }' | jq -r '.content'

# knowagent 平台命令
windchill_view_log(filename="MethodServer-*.log", search="ERROR")
```

### 9.4 性能监控

```bash
# 获取 MethodServer 实时监控数据
curl -s http://localhost:8000/api/windchill/monitor?metric=gc | jq .
# 可请求指标: gc, threads, heap, db_connections, queue

# knowagent 平台命令
windchill_monitor_metric(metric="jvm_memory", duration="24h")
windchill_monitor_metric(metric="db_connection_pool", duration="1h")
```

### 9.5 自动线程转储

```bash
# 触发线程转储并通过 knowagent 分析
curl -s -X POST http://localhost:8000/api/windchill/threaddump | jq .

# knowagent 平台命令
windchill_server_methodserver(action="thread_dump", output="/tmp/threaddump.txt")
```

### 9.6 知识库查询

```bash
# 向 knowagent 提问排查方案
curl -s http://localhost:8000/api/chat \
  -H 'Content-Type: application/json' \
  -d '{
    "message": "MethodServer Full GC 频繁怎么排查？"
  }' | jq -r '.content'
```

### 9.7 knowagent 排查命令速查

| 命令 | 功能 | 等价传统操作 |
|------|------|-------------|
| `windchill_server_methodserver(action="status")` | 查看 MethodServer 状态 | `windchill status` |
| `windchill_server_methodserver(action="restart")` | 重启 MethodServer | `windchill stop && windchill start` |
| `windchill_server_methodserver(action="restart_jms")` | 仅重启 JMS | `windchill stop -jms && windchill start -jms` |
| `windchill_server_methodserver(action="thread_dump")` | 导出线程转储 | `jstack -l <PID>` |
| `windchill_view_log(filename, search)` | 查看并搜索日志 | `grep ERROR methodserver.log` |
| `windchill_monitor_metric(metric, duration)` | 查看性能监控指标 | 手动汇总 `jstat` / DB 数据 |

---

## 10. 最佳实践

### 10.1 JVM 参数设置原则

1. **堆大小不超过 32GB** — 超过 32GB 会失效指针压缩（Compressed OOPs），实际可用内存不增反降。
2. **Xms = Xmx** — 初始堆等于最大堆，避免运行时动态调整堆大小导致性能抖动。
3. **年轻代大小** — 设置为堆的 1/4 到 1/3，可根据 GC 日志中对象晋升速率调优。
4. **禁用 ExplicitGC** — `-XX:+DisableExplicitGC` 防止 `System.gc()` 触发 Full GC。
5. **启用 HeapDumpOnOutOfMemoryError** — 发生 OOM 时自动保留现场。
6. **`-Xmx` 不超过物理内存的 50%-60%**，预留内存给 OS、JMS、Worker 进程。

### 10.2 重启策略

| 场景 | 策略 | 说明 |
|------|------|------|
| 计划内维护 | 优雅重启 | `windchill stop && windchill start`，选择业务低谷操作 |
| 内存泄漏 | 先 dump 再重启 | `jmap -dump:live,format=b,file=heap.hprof <PID>` 后重启 |
| 完全无响应 | 强制重启 | `windchill stop -force`，最后手段，可能丢失队列任务 |
| 数据库异常 | 先恢复数据库 | DB 不可用时重启 MethodServer 只会加剧问题 |
| 配置变更 | 逐步验证 | 修改 JVM 参数后先在单机验证，再推广到集群 |

### 10.3 日志管理

- 配置日志自动轮转（`site.xconf` 中的 `<Log RotationSize=... />` 或 OS 级别的 `logrotate`）
- 关键告警（OOM、ConnectionPool 耗尽、Full GC 频繁）应接入监控系统（Prometheus + Alertmanager / Zabbix）
- 保留至少 30 天的历史日志用于故障回溯
- 建议将日志收集到集中式日志平台（ELK / Loki + Grafana）

### 10.4 应急处理流程

```
MethodServer 不可用
   │
   ├─ 1分钟 ── 检查进程存活
   │           ├── 进程不存在 → 尝试 `windchill start`
   │           └── 进程存在但无响应 → 执行线程转储
   │
   ├─ 3分钟 ── 检查日志（methodserver.log）
   │           ├── OOM → 分析堆转储
   │           ├── DB 错误 → 检查数据库状态
   │           └── 端口冲突 → 排查端口占用
   │
   ├─ 5分钟 ── 决策
   │           ├── 进程正常 → 继续排查（GC / 队列 / 连接池）
   │           ├── 可忽略的 GC 暂停 → 观察恢复
   │           ├── 内存溢出 → 扩容 + 重启
   │           └── 严重错误 → 上报 + 重启
   │
   └─ 10分钟 ── 升级
               └── PTC 技术支持 / 系统管理员
```

### 10.5 紧急处理参考命令

```bash
# MethodServer 完全无响应时的紧急操作
# Step 1: 强制停止
windchill stop -force

# Step 2: 杀除残留进程
ps -ef | grep java | grep -i windchill | awk '{print $2}' | xargs kill -9

# Step 3: 清理锁文件
rm -f $WT_HOME/logs/*.lck
rm -f $WT_HOME/wtgdata/*/*.lck

# Step 4: 检查数据库连接池（Oracle 示例）
# ALTER SYSTEM KILL SESSION 'sid,serial#' IMMEDIATE;

# Step 5: 重新启动
windchill start
```

---

## 11. 参考文档

| 文档 | 描述 |
|------|------|
| [Windchill REST API 对接指南](./Windchill-REST-API对接指南.md) | Windchill REST API 集成与 knowagent 调用说明 |
| [Windchill-ODATA开发集成指南.md](./Windchill-ODATA开发集成指南.md) | OData 服务配置与 knowagent 集成 |
| [Windchill部署维护指南.md](./Windchill部署维护指南.md) | Windchill 部署、配置与日常维护 |
| [Windchill知识库汇总.md](./Windchill知识库汇总.md) | Windchill 全栈知识体系索引 |
| [系统部署与运维手册.md](./系统部署与运维手册.md) | knowagent 整体系统部署与运维 |
| Windchill 官方文档 | *Windchill Installation and Configuration Guide* |
| Java 官方文档 | *Java HotSpot VM Options* |

---

> **文档版本**: V2.0
> **最后更新**: 2026-06-24
> **维护人**: knowagent 知行 AI 知识助手项目组
> **修改历史**:
>   - V2.0 (2026-06-24): 新增架构说明、数据库双方言 SQL、JVM 性能排查、实际案例扩充至 5 个、knowagent 对接 7 类命令、最佳实践、验证巡检清单
>   - V1.0: 初始版本
