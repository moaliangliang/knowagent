# Windchill 系统管理 SOP

> **文档编号**: PISX-SOP-SYS-023  
> **版本**: A1  
> **适用系统**: Windchill PDMLink / Windchill ProjectLink  
> **编写日期**: 2026-06-24  
> **负责部门**: IT 基础架构与系统运维组

---

## 目录

1. [概述](#概述)
2. [后台进程管理](#后台进程管理-background-processes)
3. [日志管理](#日志管理-log-management)
4. [性能监控](#性能监控-performance-monitoring)
5. [定时任务](#定时任务-scheduled-tasks)
6. [系统首选项](#系统首选项)
7. [健康检查](#健康检查-health-check)
8. [备份与恢复](#备份与恢复)
9. [常见问题排查](#常见问题排查)
10. [knowagent 运维命令汇总](#knowagent-运维命令汇总)
11. [附录](#附录)

---

## 概述

### 文档目的

本文档旨在为 Windchill 系统管理员提供一套标准化的日常运维操作流程，涵盖后台调度管理、日志分析、性能监控、定时任务配置和系统首选项维护等核心运维场景。通过遵循本 SOP，可确保 Windchill 系统稳定、高效、安全地运行。

### 适用范围

本 SOP 适用于以下 Windchill 环境：

- **生产环境**: 承载业务数据的正式运行系统
- **测试/预发布环境**: 用于变更验证的准生产系统
- **开发环境**: 开发人员使用的集成测试系统

### 系统管理范畴

| 管理领域 | 主要内容 | 重要程度 |
|---------|---------|---------|
| 后台进程管理 | 调度器、队列、MethodServer、Worker 进程 | 高 |
| 日志管理 | 日志采集、级别控制、轮转、归档 | 高 |
| 性能监控 | JVM、数据库、线程池、响应时间 | 高 |
| 定时任务 | 内置任务调度、自定义任务管理 | 中 |
| 系统首选项 | 运行时参数、功能开关、限制阈值 | 中 |
| 健康检查 | 服务可达性、资源水位、功能验证 | 高 |
| 备份恢复 | 配置、数据库、文件存储的备份与恢复 | 高 |

### 关键术语

| 术语 | 说明 |
|------|------|
| MethodServer | Windchill 核心 Java 应用进程，处理业务逻辑 |
| Background MethodServer | 专用于后台任务的 MethodServer 实例 |
| Worker | 独立部署的远程计算节点，处理发布、转换等任务 |
| Scheduler | Windchill 定时任务调度框架 |
| xconfmanager | Windchill 配置管理命令行工具 |
| wt.properties | Windchill 核心配置文件 |
| Queue | Windchill 异步任务队列机制 |

---

## 后台进程管理 (Background Processes)

### 调度器 (Scheduler)

#### 调度器架构

Windchill Scheduler 基于 Quartz 调度框架实现，负责管理和执行所有定时任务。调度器运行在 Background MethodServer 进程中。

架构层次:

```
┌────────────────────────────────────────────┐
│              Scheduler Service              │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  │
│  │ CronJob  │  │ CronJob  │  │ CronJob  │  │
│  │    A     │  │    B     │  │    C     │  │
│  └──────────┘  └──────────┘  └──────────┘  │
│  ┌──────────────────────────────────────┐   │
│  │         Quartz Scheduler             │   │
│  │   Thread Pool: 10 workers (default)  │   │
│  └──────────────────────────────────────┘   │
│  ┌──────────────────────────────────────┐   │
│  │         Job Store (DB)               │   │
│  └──────────────────────────────────────┘   │
└────────────────────────────────────────────┘
```

- **Job Store**: 所有调度任务存储在 Windchill 数据库中，支持集群部署
- **Thread Pool**: 默认 10 个工作线程，可通过 `wt.scheduler.threadPoolSize` 调整
- **集群支持**: 多个节点共享 Job Store，通过数据库锁避免重复执行

#### 常用调度任务

| 任务名称 | 调度器默认间隔 | 功能说明 |
|---------|---------------|---------|
| `CleanUpScheduler` | 每天凌晨 2:00 | 清理过期会话数据和临时文件 |
| `IndexQueueProcessor` | 每 30 秒 | 处理全文索引队列 |
| `PublishQueueProcessor` | 每 15 秒 | 处理发布和可视化任务 |
| `WorkflowQueueProcessor` | 每 60 秒 | 处理工作流通知和超时 |
| `MailQueueProcessor` | 每 30 秒 | 处理邮件发送队列 |
| `ESIQueueProcessor` | 每 60 秒 | 处理 ESI（Enterprise Systems Integration）消息 |
| `BackgroundDataCleanUpScheduler` | 每天凌晨 1:00 | 清理后台临时数据 |
| `NotificationProcessQueueEntry` | 每分钟 | 处理通知队列 |

#### 查看调度任务状态

**方法一: Windchill Shell (命令行)**

```bash
# 方法Server后台服务中进入Windchill Shell
windchill shell

# 查看所有注册的调度器任务
SchedulerHelper.service.listScheduledJobs()

# 查看指定任务的详细信息
SchedulerHelper.service.printJobInfo("IndexQueueProcessor")

# 查看调度器运行状态
SchedulerHelper.service.printStatus()

# 退出 shell
exit
```

**方法二: knowagent 查询**

```bash
# 查看调度器状态
windchill_scheduler_status()
```

**方法三: Windchill 管理界面**

- 导航至: **站点 > 实用程序 > 调度器管理**
- 可查看: 任务列表、下次执行时间、上次执行时间、执行状态

#### 手动触发调度任务

**方法一: Windchill Shell 手动触发**

```bash
windchill shell
# 手动触发索引队列处理
SchedulerHelper.service.triggerJob("IndexQueueProcessor")
# 手动触发发布队列处理
SchedulerHelper.service.triggerJob("PublishQueueProcessor")
exit
```

**方法二: 通过 MethodServer JMX (如使用 JConsole 或 VisualVM)**

```
MBean: com.ptc.windchill:type=Scheduler,service=SchedulerHelper
Operation: triggerJob(jobName String)
```

**方法三: knowagent 命令**

```bash
windchill_trigger_job(job_name="IndexQueueProcessor")
```

### 队列管理

#### 队列类型

Windchill 使用多种队列实现异步任务处理:

| 队列类型 | 存储表 | 处理器 | 说明 |
|---------|--------|--------|------|
| **MethodServer Queue** | `wtqueue` 系列表 | MethodServer | 运行在 Background MethodServer 中的内部队列 |
| **Worker Queue** | `WORKER_QUEUE` | Worker | 分布在 Worker 节点上的计算队列 |
| **Index Queue** | `INDEXQUEUEENTRY` | IndexQueueProcessor | 全文索引更新队列 |
| **Publish Queue** | `PUBLISHPROCESSORENTRY` | PublishQueueProcessor | EPM 发布、可视化生成队列 |
| **Workflow Queue** | `WORKFLOWQUEUEENTRY` | WorkflowQueueProcessor | 工作流路由和通知队列 |
| **Mail Queue** | `MAILQUEUEENTRY` | MailQueueProcessor | 邮件发送队列 |
| **ESI Queue** | `ESIQUEUEENTRY` | ESIQueueProcessor | 企业系统集成消息队列 |

#### 查看队列状态

**SQL 查询队列堆积情况**

```sql
-- 查看 Index Queue 状态
SELECT STATUS, COUNT(*) AS COUNT,
       MIN(INSERTDATE) AS OLDEST,
       MAX(INSERTDATE) AS NEWEST
FROM INDEXQUEUEENTRY
GROUP BY STATUS;

-- STATUS 说明: 0=待处理, 1=处理中, 2=已完成, 3=失败
```

```sql
-- 查看 Publish Queue 状态
SELECT STATUS, COUNT(*) AS COUNT,
       MIN(INSERTDATE) AS OLDEST
FROM PUBLISHPROCESSORENTRY
GROUP BY STATUS;
```

```sql
-- 查看 MethodServer Queue 状态
SELECT QNAME, STATUS, COUNT(*) AS COUNT
FROM WTQUEUE
GROUP BY QNAME, STATUS;
```

**knowagent 查询队列**

```bash
# 查看所有队列概览
windchill_queue_status()

# 查看指定队列详细
windchill_queue_status(queue_type="publish")
windchill_queue_status(queue_type="index")
```

#### 清理卡住的任务

**场景**: 队列中存在长期处于 "处理中" (STATUS=1) 状态的任务，通常是因为 MethodServer 或 Worker 异常重启后未正常释放。

**清理步骤 (Index Queue 示例)**:

```bash
# 1. 确认卡住的任务
windchill shell
# 查询处于处理中状态超过 30 分钟的任务
%> select count(*) from INDEXQUEUEENTRY where STATUS=1;
%> exit

# 2. 如果确认需要重置，通过 SQL 更新（先备份）
# 在 Oracle 中执行:
UPDATE INDEXQUEUEENTRY 
SET STATUS = 0, ATTEMPTCOUNT = 0 
WHERE STATUS = 1 
  AND INSERTDATE < SYSTIMESTAMP - INTERVAL '30' MINUTE;
COMMIT;
```

**通用清理步骤**:

1. 确认卡住队列的原因（MethodServer 是否正常、Worker 是否在线）
2. 在 Windchill 管理界面中，进入队列管理页面
3. 选择卡住的条目，选择"重置"
4. 如果 UI 无法操作，使用 SQL 更新状态为 0
5. 观察队列是否恢复正常处理

**重要**: 清理前务必确认任务不会被重复执行产生副作用（如 ESI 消息可能已发送给外部系统）。

### 常见后台任务

#### IndexQueueProcessor（索引处理）

- **作用**: 将内容变更同步到 Solr 全文索引
- **调度间隔**: 默认 30 秒
- **监控要点**:
  - 队列长度超过 10000 时需要关注
  - 持续增长说明索引可能损坏或 Solr 不可用
  - 检查 Solr 服务状态: `curl http://solr-host:8983/solr/admin/cores?action=STATUS`
- **常见问题**:
  - Solr 核心崩溃 -> 重启 Solr 后重建核心
  - ORA-01555 快照太旧 -> 增加 UNDO 表空间或优化批处理大小
  - 索引锁死 -> 清理 `INDEXQUEUELOCK` 表

**排查索引问题的完整流程**:

```bash
# 1. 检查 Solr 服务状态
curl -s http://localhost:8983/solr/admin/cores?action=STATUS | python3 -m json.tool

# 2. 检查索引队列堆积
windchill shell -c "SchedulerHelper.service.printJobInfo('IndexQueueProcessor')"

# 3. 查看索引处理失败记录
windchill shell -c "com.ptc.windchill.index.IndexQueueHelper.listFailures(50)"

# 4. 重置卡住条目（谨慎操作）
windchill shell -c "com.ptc.windchill.index.IndexQueueHelper.resetStuckEntries(30)"
```

#### PublishQueueProcessor（发布队列）

- **作用**: 处理 EPM 文档的发布、可视化表示（WVS）生成
- **调度间隔**: 默认 15 秒
- **监控要点**:
  - 发布队列堆积通常意味着 Worker 处理能力不足
  - 检查 Worker 并发数是否已满: `windchill_worker_status()`
  - 检查磁盘空间（Worker 需要临时空间进行 CAD 转换）
- **常见问题**:
  - Worker 工作目录磁盘满 -> 清理临时文件
  - CAD 应用程序异常 -> 重启 Worker 节点
  - 许可证不足 -> 检查发布许可证剩余数
  - 发布超时 -> 增大 `wt.publish.serviceTimeout` 设置

#### WorkflowQueueProcessor（工作流队列）

- **作用**: 处理工作流路由、超时、自动操作和通知
- **调度间隔**: 默认 60 秒
- **监控要点**:
  - 工作流延迟可能导致业务审批超时
  - 检查是否存在死循环的工作流
- **常见问题**:
  - 工作流参与者不存在（用户已离职）-> 重新分配参与者
  - 工作流变量异常 -> 检查变量值是否符合预期
  - 死锁 -> 使用工作流管理界面终止并重新启动

#### MailQueueProcessor（邮件队列）

- **作用**: 处理系统发出的所有邮件通知
- **调度间隔**: 默认 30 秒
- **监控要点**:
  - 队列堆积通常表示 SMTP 服务器不可用
  - 大量失败邮件将被标记为 STATUS=3
- **常见问题**:
  - SMTP 服务器连接失败 -> 检查防火墙和 SMTP 凭据
  - 收件人地址无效 -> 清理用户主邮箱地址
  - 附件过大 -> 检查 `wt.mail.maxAttachmentSize` 设置

```sql
-- 查看邮件发送失败记录
SELECT IQE.IDA3A6, IQE.DATEOFINSERT, IQE.STATUS, IQE.ERRORMESSAGE
FROM MAILQUEUEENTRY IQE
WHERE IQE.STATUS = 3
ORDER BY IQE.DATEOFINSERT DESC;
```

#### ESIQueueProcessor（ESI 集成队列）

- **作用**: 处理与 ERP 等外部系统的数据交换消息
- **调度间隔**: 默认 60 秒
- **监控要点**:
  - ESI 队列处理失败可能造成 ERP 数据不同步
  - 检查 ESI 路由配置和外部系统连通性
- **常见问题**:
  - 外部系统不可用 -> 确认 ERP 服务状态
  - 数据格式错误 -> 检查映射规则和转换逻辑
  - 消息体过大 -> 拆分成更小的消息单元

```sql
-- 查看 ESI 队列失败记录
SELECT ID, CREATED_ON, STATUS, LAST_ATTEMPT_TIME, ATTEMPT_COUNT, ERROR_TEXT
FROM ESIQUEUEENTRY
WHERE STATUS = 3
ORDER BY CREATED_ON DESC;
```

---

## 日志管理 (Log Management)

### 日志文件体系

Windchill 的日志文件分布在多个目录中，每个组件生成独立的日志文件:

```
Windchill 安装目录/Windchill/
├── logs/
│   ├── MethodServer.log          # MethodServer 主日志
│   ├── MethodServer-<MethodServer名>.log  # 各 MethodServer 实例日志
│   ├── MethodServer_slow_query.log       # 慢查询日志
│   ├── scheduled_job.log                 # 调度任务日志
│   ├── taskdelegation.log                # 任务委派日志
│   ├── publish.log                       # 发布流程日志
│   ├── esi.log                           # ESI 集成日志
│   ├── background.log                    # 后台任务日志
│   ├── soap_exception.log                # SOAP 异常日志
│   └── /http/                            # HTTP 访问日志目录
│
├── Tomcat 安装目录/logs/
│   ├── catalina.out              # Tomcat 主输出日志
│   ├── catalina.<date>.log       # Catalina 日志（按日期轮转）
│   ├── localhost_access_log.*.txt # HTTP 访问日志
│   └── localhost.<data>.log      # 应用错误日志
│
└── Worker 安装目录/
    └── worker.log                # Worker 日志

Oracle 服务器:
/opt/oracle/diag/rdbms/<sid>/<instance>/trace/
├── alert_<SID>.log              # Oracle 告警日志
└── <SID>_ora_<PID>.trc          # 后台跟踪文件
```

#### 关键日志文件说明

| 日志文件 | 位置 | 用途 | 典型大小 |
|---------|------|------|---------|
| `MethodServer.log` | `<Windchill>/logs/` | 核心业务日志，含异常堆栈 | 200MB-2GB |
| `catalina.out` | `<Tomcat>/logs/` | Tomcat 启动日志、JVM 错误 | 50MB-500MB |
| `publish.log` | `<Windchill>/logs/` | EPM 发布/可视化相关日志 | 50MB-200MB |
| `esi.log` | `<Windchill>/logs/` | ERP 集成交互日志 | 50MB-200MB |
| `alert_<SID>.log` | Oracle trace 目录 | Oracle 错误、表空间警告 | 10MB-200MB |
| `worker.log` | Worker 安装目录 | Worker 进程处理日志 | 100MB-500MB |

#### knowagent 日志查询

```bash
# 查询 MethodServer 日志中最近 24 小时的 ERROR 和 Exception
windchill_query_logs(
    directory="logs",
    file_pattern="MethodServer*",
    max_age=24,
    search="ERROR|Exception",
    tail=100
)

# 查看指定日志文件内容（最后 200 行）
windchill_view_log(
    filename="MethodServer.log",
    search="ERROR|Exception|OutOfMemory",
    lines=200
)

# 查看日志文件大小
windchill_query_logs(
    action="sizes",
    directory="logs"
)
```

### 日志级别配置

#### 标准日志级别

| 级别 | 说明 | 使用场景 |
|------|------|---------|
| OFF | 关闭日志 | 不需要的组件 |
| FATAL | 仅致命错误 | 生产环境默认 |
| ERROR | 错误事件 | 生产环境主要级别 |
| WARN | 警告信息 | 需关注但不影响运行 |
| INFO | 常规信息 | 开发/测试环境 |
| DEBUG | 详细信息 | 问题排查 |
| TRACE | 最详细信息 | 极端排查场景 |

#### 修改日志级别

**方法一: 通过 xconfmanager（持久化修改）**

```bash
# 设置 wt.pom 包日志级别为 DEBUG
xconfmanager -s "wt.logging.level.com.ptc.windchill.packaging=DEBUG" -t wt.properties -p

# 设置 Windchill 核心日志级别为 FATAL
xconfmanager -s "wt.logging.level.wt=ERROR" -t wt.properties -p

# 查看当前日志级别设置
xconfmanager -d "wt.logging.level." -t wt.properties
```

**常见日志 Logger 配置项**:

| 配置项 | 作用范围 |
|--------|---------|
| `wt.logging.level.wt` | Windchill 核心包 (wt.*) |
| `wt.logging.level.com.ptc` | PTC 商业包 |
| `wt.logging.level.org.apache` | Apache 组件 (Tomcat等) |
| `wt.logging.level.org.hibernate` | Hibernate ORM |
| `wt.logging.level.org.springframework` | Spring 框架 |
| `wt.logging.level.com.ptc.windchill.esi` | ESI 集成 |
| `wt.logging.level.com.ptc.windchill.publish` | 发布模块 |
| `wt.logging.level.com.ptc.windchill.workflow` | 工作流模块 |
| `wt.logging.level.com.ptc.windchill.index` | 索引模块 |

**方法二: 动态调整日志级别（运行时，不重启）**

```bash
# 通过 Windchill Shell 动态调整
windchill shell
wt.logging.LogManagerHelper.setLoggerLevel("wt", "DEBUG")
wt.logging.LogManagerHelper.setLoggerLevel("com.ptc.windchill.publish", "DEBUG")

# 验证当前级别
wt.logging.LogManagerHelper.getLoggerLevel("wt")
wt.logging.LogManagerHelper.getLoggerLevel("com.ptc.windchill.publish")

# 重置为默认级别
wt.logging.LogManagerHelper.setLoggerLevel("wt", "ERROR")
exit
```

**方法三: 通过 JMX**

```
MBean: com.ptc.windchill:type=LogManager
Operation: setLoggerLevel(logger String, level String)
```

**注意事项**:

- DEBUG 级别会产生大量日志，生产环境排查问题后务必恢复
- 长时间开启 DEBUG 可能导致磁盘空间耗尽
- 建议在业务低峰期进行日志级别调整

#### 日志轮转配置

日志轮转通过 `log4j.properties` 或 Windchill 的日志框架配置:

```bash
# 查看当前日志轮转配置
xconfmanager -d "wt.logging.rolling." -t wt.properties

# 修改 MethodServer 日志文件最大大小（默认 10MB）
xconfmanager -s "wt.logging.rolling.maxFileSize=20MB" -t wt.properties -p

# 修改日志文件保留份数（默认 10 个）
xconfmanager -s "wt.logging.rolling.maxBackupIndex=20" -t wt.properties -p

# 修改日志轮转策略为按日期（默认按大小）
xconfmanager -s "wt.logging.rolling.policy=DATE" -t wt.properties -p
```

常见配置:

| 配置项 | 默认值 | 说明 |
|--------|-------|------|
| `wt.logging.rolling.maxFileSize` | 10MB | 单个日志文件最大大小 |
| `wt.logging.rolling.maxBackupIndex` | 10 | 保留的备份文件数 |
| `wt.logging.rolling.policy` | SIZE | 轮转策略: SIZE(按大小)/DATE(按日期) |
| `wt.logging.rolling.datePattern` | '.'yyyy-MM-dd | 日期轮转模式 |

### 常用日志查询场景

**场景 1: 查找登录失败原因**

```bash
windchill_view_log(filename="MethodServer.log", search="LoginFailure|Authentication|LoginException|Failed login", tail=50)
```

**场景 2: 查找发布失败原因**

```bash
windchill_view_log(filename="publish.log", search="ERROR|FAILED|Exception", tail=100)
```

**场景 3: 查看系统启动时间**

```bash
windchill_view_log(filename="MethodServer.log", search="Web Application started|Application started|Startup completed", tail=20)
```

**场景 4: 检查 JVM 内存日志**

```bash
windchill_view_log(filename="MethodServer.log", search="OutOfMemoryError|Java heap|GC overhead|PermGen", tail=50)
```

---

## 性能监控 (Performance Monitoring)

### MethodServer 监控

#### JVM 内存监控

**通过 JMX 连接（推荐使用 JConsole 或 VisualVM）**:

```
连接 MBean: java.lang:type=Memory
属性:
- HeapMemoryUsage.used（当前堆使用量）
- HeapMemoryUsage.max（最大堆内存）
- NonHeapMemoryUsage.used（非堆使用量）

连接 MBean: java.lang:type=MemoryPool,name=*
属性:
- Usage.used（各内存池使用量）
- PeakUsage.used（历史峰值）
```

**通过 knowagent 监控**:

```bash
# 查看 MethodServer JVM 状态
windchill_jvm_status()

# 输出示例:
# JVM Memory:
#   Heap: 2.5GB / 4GB (62.5%)
#   Non-Heap: 350MB / 512MB (68.4%)
# GC Count: 142 (young), 12 (old)
# GC Time: 8.3s (young), 25.1s (old)
# Threads: 85 active / 120 max
```

**常见 JVM 参数建议**:

| 参数 | 建议值 | 说明 |
|------|-------|------|
| `-Xms` | 4GB-8GB | 初始堆大小，建议等于 -Xmx |
| `-Xmx` | 4GB-8GB | 最大堆大小，不超过物理内存 50% |
| `-XX:MaxMetaspaceSize` | 512MB-1GB | 元空间上限 |
| `-XX:+UseG1GC` | G1 | 建议使用 G1 回收器 |
| `-XX:MaxGCPauseMillis` | 200 | GC 暂停目标时间 |
| `-XX:ParallelGCThreads` | 4-8 | 并行 GC 线程数 |

调整 JVM 参数:

```bash
# 修改 setenv.sh（Linux）或 setenv.bat（Windows）[仅Windows]
# 在 JAVA_OPTS 中添加或修改参数
export JAVA_OPTS="$JAVA_OPTS -Xms4g -Xmx4g -XX:+UseG1GC -XX:MaxGCPauseMillis=200"
```

#### 线程池监控

Windchill MethodServer 的核心线程池:

| 线程池 | 默认大小 | 最大大小 | 用途 |
|--------|---------|---------|------|
| wt.method.server.threadPoolSize | 25 | - | 前 MethodServer 请求处理 |
| wt.method.server.maxThreadPoolSize | 50 | - | 前 MethodServer 最大线程 |
| wt.method.server.queueSize | 100 | - | 请求排队上限 |

**监控命令**:

```bash
# 通过 knowagent 查看线程池状态
windchill_threadpool_status()

# 通过 Windchill Shell
windchill shell
wt.method.server.MethodServerHelper.printThreadPoolStatus()
exit
```

**线程池优化建议**:

- 如果发现线程池使用率达到 80% 以上，考虑增大线程池
- 如果请求响应时间突然增加且大量线程处于等待状态，检查数据库是否存在锁等待
- 线程池不是越大越好，过大可能导致上下文切换开销增加

#### 数据库连接池

MethodServer 使用 HikariCP 连接池连接 Oracle:

| 配置项 | 默认值 | 说明 |
|--------|-------|------|
| `wt.db.maxConnections` | 30 | 最大数据库连接数 |
| `wt.db.minConnections` | 5 | 最小空闲连接数 |
| `wt.db.connectionTimeout` | 30000 | 获取连接超时(ms) |
| `wt.db.idleTimeout` | 600000 | 连接空闲超时(ms) |
| `wt.db.maxLifetime` | 1800000 | 连接最大存活时间(ms) |

**查看连接池状态**:

```bash
windchill shell
wt.method.server.MethodServerHelper.printConnectionPoolStatus()
exit
```

**连接池调整原则**:

- `maxConnections` 建议为 `(MethodServer 实例数) * 30` 的两倍预留
- Oracle 数据库的 `PROCESSES` 参数必须大于所有应用连接之和
- 连接泄漏是常见问题，可通过 `wt.db.leakDetectionThreshold` 设置泄漏检测

### Oracle 监控

#### knowagent Oracle 工具

```bash
# Oracle 整体健康检查
windchill_oracle_query(
    query_type="health",
    detail_level="summary"
)

# 示例输出:
# Instance: WINDCHILL (OPEN)
# Uptime: 45 days 12:30:15
# Active Sessions: 32 / 200
# TableSpace Usage: 72.5%
# Slow Queries (>5s): 12 in last hour
# Top Wait Event: DB CPU (45%)

# 检查表空间使用率
windchill_oracle_query(query_type="tablespace")

# 检查 TOP SQL
windchill_oracle_query(
    query_type="top_sql",
    top_n=10,
    elapsed_minutes=60
)

# 检查等待事件
windchill_oracle_query(query_type="wait_events")
```

#### 表空间使用率

```sql
-- 查看所有表空间使用率
SELECT
    df.tablespace_name "表空间",
    ROUND(df.total_size / 1024 / 1024 / 1024, 2) "总大小(GB)",
    ROUND((df.total_size - fs.free_size) / 1024 / 1024 / 1024, 2) "已用(GB)",
    ROUND(fs.free_size / 1024 / 1024 / 1024, 2) "空闲(GB)",
    ROUND((df.total_size - fs.free_size) / df.total_size * 100, 2) "使用率(%)"
FROM (
    SELECT tablespace_name, SUM(bytes) total_size
    FROM dba_data_files
    GROUP BY tablespace_name
) df
JOIN (
    SELECT tablespace_name, SUM(bytes) free_size
    FROM dba_free_space
    GROUP BY tablespace_name
) fs ON df.tablespace_name = fs.tablespace_name
ORDER BY 5 DESC;
```

**关键 Windchill 表空间**:

| 表空间名 | 典型大小 | 增长速率 | 说明 |
|---------|---------|---------|------|
| `WINDCHILL_DATA` | 100GB-2TB | 快 | 主要业务数据表 |
| `WINDCHILL_INDEX` | 20GB-200GB | 中 | 索引表空间 |
| `WINDCHILL_LOB` | 50GB-1TB | 快 | 大对象（文档内容） |
| `UNDOTBS1` | 10GB-50GB | 变化 | UNDO 数据 |
| `TEMP` | 10GB-30GB | 变化 | 排序和临时数据 |

**表空间扩容操作**:

```sql
-- 方式一: 增加数据文件
ALTER TABLESPACE WINDCHILL_DATA
ADD DATAFILE '/u01/oradata/WINDCHILL/datafile/windchill_data02.dbf'
SIZE 10G AUTOEXTEND ON NEXT 1G MAXSIZE 32G;

-- 方式二: 扩展已有数据文件
ALTER DATABASE DATAFILE '/u01/oradata/WINDCHILL/datafile/windchill_data01.dbf'
RESIZE 20G;

-- 方式三: 启用自动扩展（如果未启用）
ALTER DATABASE DATAFILE '/u01/oradata/WINDCHILL/datafile/windchill_data01.dbf'
AUTOEXTEND ON NEXT 1G MAXSIZE 32G;
```

**预警阈值**:

| 级别 | 使用率 | 操作 |
|------|-------|------|
| 正常 | < 70% | 无需操作 |
| 关注 | 70%-85% | 纳入监控，评估扩展计划 |
| 警告 | 85%-92% | 安排扩容窗口 |
| 严重 | > 92% | 立即扩容 |

#### TOP SQL

```sql
-- 按累计 CPU 时间排序的 TOP SQL
SELECT *
FROM (
    SELECT
        sql_id,
        ROUND(elapsed_time_total / 1000000 / 60, 2) AS elapsed_minutes,
        ROUND(cpu_time_total / 1000000 / 60, 2) AS cpu_minutes,
        executions_total,
        ROUND(elapsed_time_total / GREATEST(executions_total, 1) / 1000, 2) AS avg_elapsed_ms,
        ROUND(buffer_gets_total / GREATEST(executions_total, 1), 2) AS avg_buffer_gets,
        disk_reads_total,
        SUBSTR(sql_text, 1, 200) AS sql_text_first_200
    FROM dba_sqlstat
    WHERE last_active_time > SYSDATE - 1
    ORDER BY cpu_time_total DESC
)
WHERE ROWNUM <= 20;
```

```sql
-- 按平均耗时排序的 TOP SQL (1小时窗口)
SELECT *
FROM (
    SELECT
        sql_id,
        ROUND(AVG(elapsed_time) / 1000, 2) AS avg_elapsed_ms,
        COUNT(*) AS executions,
        ROUND(AVG(rows_processed)) AS avg_rows,
        SUBSTR(sql_text, 1, 100) AS sql_text_prefix
    FROM v$sql
    WHERE last_active_time > SYSDATE - 1/24
    AND elapsed_time > 0
    GROUP BY sql_id, SUBSTR(sql_text, 1, 100)
    ORDER BY avg_elapsed_ms DESC
)
WHERE ROWNUM <= 10;
```

#### 等待事件

```sql
-- 查看当前等待事件
SELECT
    event,
    total_waits,
    time_waited_micro / 1000000 AS time_waited_seconds,
    average_wait_micro / 1000 AS avg_wait_ms,
    wait_class
FROM v$system_event
WHERE wait_class != 'Idle'
ORDER BY time_waited_micro DESC;
```

常见 Windchill 数据库等待事件:

| 等待事件 | 说明 | 排查方向 |
|---------|------|---------|
| `DB CPU` | CPU 处理时间 | SQL 优化、增加 CPU 资源 |
| `db file sequential read` | 索引/单行读取 | 检查 SQL 执行计划 |
| `db file scattered read` | 全表扫描 | 优化 SQL 索引 |
| `log file sync` | 日志写等待 | 检查 redo 日志磁盘 IO |
| `enq: TX - row lock contention` | 行锁竞争 | 排查并发事务冲突 |
| `enq: TM - contention` | 表锁等待 | 排查 DDL 阻塞 |
| `read by other session` | 缓冲池争用 | 增大 DB_CACHE_SIZE |
| `SQL*Net more data to client` | 网络传输延迟 | 检查网络带宽 |

### 关键性能指标

#### 基准指标参考

| 指标 | 健康 | 需关注 | 严重 |
|------|------|--------|------|
| MethodServer 响应时间 (P95) | < 500ms | 500ms-2s | > 2s |
| MethodServer 线程使用率 | < 50% | 50%-80% | > 80% |
| 堆内存使用率 (GC 后) | < 50% | 50%-75% | > 75% |
| Full GC 频率 | < 1次/小时 | 1-5次/小时 | > 5次/小时 |
| Full GC 单次耗时 | < 500ms | 500ms-2s | > 2s |
| 数据库连接池使用率 | < 40% | 40%-70% | > 70% |
| 数据库慢查询 (>5s) | < 5次/小时 | 5-20次/小时 | > 20次/小时 |
| 队列堆积 (Index/Publish) | < 100 | 100-1000 | > 1000 |
| Oracle 活动会话 | < 30 | 30-80 | > 80 |
| 表空间使用率 | < 70% | 70%-85% | > 85% |
| 磁盘 IO 使用率 | < 60% | 60%-85% | > 85% |

#### 收集性能数据

```bash
# 使用 knowagent 收集性能快照
windchill_performance_snapshot()

# 输出示例:
# ── System Info ──────────────────────
# CPU: 18% user, 5% sys, 77% idle
# Memory: 24.5GB / 64GB (38.3%)
# Disk /windchill: 380GB / 500GB (76%)
# Disk /oradata: 850GB / 1.2TB (70.8%)
# 
# ── MethodServer ─────────────────────
# Heap: 3.2GB / 8GB (40%), Non-Heap: 420MB / 512MB (82%)
# Active Threads: 18 / 50 (36%)
# DB Connections: 12 / 40 (30%)
# Young GC: 1,423 (avg 45ms), Full GC: 6 (avg 1.2s)
# 
# ── Oracle ──────────────────────────
# Active Sessions: 18
# Top Event: DB CPU (52%)
# Slow Queries (>5s): 3 in last 15min
# 
# ── Queues ──────────────────────────
# Index Queue: 42 pending
# Publish Queue: 8 pending
# Mail Queue: 0 pending
# Workflow Queue: 3 pending
```

---

## 定时任务 (Scheduled Tasks)

### 内置定时任务

Windchill 系统自带多个内置定时任务，以下为关键任务的详细说明：

#### 数据备份任务

| 任务名称 | `DataBackupScheduler` |
|---------|----------------------|
| 用途 | 自动导出指定数据集的 XML 备份 |
| 默认调度 | 每周日凌晨 03:00 |
| 配置位置 | 站点 > 实用程序 > 备份管理 |
| 输出位置 | `<Windchill>/backup/` |
| 日志文件 | `<Windchill>/logs/scheduled_job.log` |

**检查备份任务状态**:

```bash
windchill shell -c "SchedulerHelper.service.printJobInfo('DataBackupScheduler')"
```

#### 索引重建任务

| 任务名称 | `ReindexScheduler` |
|---------|-------------------|
| 用途 | 定期重建 Solr 索引，优化搜索性能 |
| 默认调度 | 每周六凌晨 02:00 |
| 注意事项 | 重建期间搜索功能可能降级 |
| 日志文件 | `<Windchill>/logs/index.log` |

#### 过期数据清理任务

| 任务名称 | `CleanUpScheduler` |
|---------|-------------------|
| 用途 | 清理过期会话、日志、临时文件 |
| 默认调度 | 每天凌晨 02:00 |
| 清理内容 | 会话数据、工作流临时文件、过期通知 |
| 保留策略 | 默认 30 天 |

**配置保留策略**:

```bash
# 修改过期间隔（单位: 天）
xconfmanager -s "wt.cleanup.sessionRetentionDays=30" -t wt.properties -p
xconfmanager -s "wt.cleanup.logRetentionDays=90" -t wt.properties -p
```

#### 统计信息收集任务

| 任务名称 | `StatsCollectionScheduler` |
|---------|--------------------------|
| 用途 | 收集系统使用统计信息 |
| 默认调度 | 每天凌晨 01:00 |
| 数据来源 | Windchill 审计日志 |
| 数据保留 | 默认 365 天 |

### 自定义定时任务

#### 通过 Windchill Scheduler 添加

**方法一: Windchill Shell 注册**

```bash
windchill shell

// 创建自定义任务
var jobInfo = new wt.scheduler.JobInfo(
    "MyCustomJob",                    // 任务名称
    "com.mycompany.MyJobClass",       // Java 实现类
    "0 0 3 * * ?",                    // Cron 表达式: 每天凌晨 3 点
    1000,                             // 优先级 (0-1000)
    wt.scheduler.JobInfo.STATUS_ACTIVE
);

// 设置任务参数（可选）
jobInfo.setJobParameter("param1", "value1");
jobInfo.setJobParameter("param2", "value2");

// 注册任务
SchedulerHelper.service.registerJob(jobInfo);

exit
```

**Cron 表达式参考**:

| 表达式 | 说明 |
|--------|------|
| `0 0 2 * * ?` | 每天凌晨 2 点 |
| `0 0/30 * * * ?` | 每 30 分钟 |
| `0 0 2,6,14 * * ?` | 每天 2点、6点、14点 |
| `0 0 2 ? * MON` | 每周一凌晨 2 点 |
| `0 0 2 1 * ?` | 每月 1 日凌晨 2 点 |
| `0 0/5 * * * ?` | 每 5 分钟 |
| `0 0 2-4 * * ?` | 每天 2-4 点每小时 |

**方法二: 通过管理界面**

1. 导航至: **站点 > 实用程序 > 调度器管理**
2. 点击 **新建** 按钮
3. 填写任务信息:
   - 任务名称（唯一标识）
   - 实现类（全限定类名）
   - Cron 调度表达式
   - 优先级
   - 是否激活
4. 可选: 添加任务参数
5. 保存

#### knowagent 配置任务

```bash
# 注册自定义定时任务
windchill_register_job(
    job_name="CustomDataExport",
    job_class="com.company.export.DataExportJob",
    cron_expression="0 0 3 * * ?",
    priority=500,
    parameters={"exportPath": "/data/export", "format": "XML"},
    activate=True
)

# 查看所有已注册的任务
windchill_list_jobs()

# 删除任务
windchill_unregister_job(job_name="CustomDataExport")
```

---

## 系统首选项

### 关键系统首选项

Windchill 提供了大量系统首选项来控制运行时行为。以下为运维最常用的首选项:

#### 文件上传大小限制

| 首选项名称 | 默认值 | 说明 |
|-----------|-------|------|
| `wt.content.maxUploadSize` | `100MB` | 单文件上传大小限制 |
| `wt.content.maxUploadFileCount` | `50` | 一次上传最大文件数 |
| `wt.content.maxUploadBytesPerBlock` | `5242880` | 分块上传块大小(5MB) |
| `wt.content.uploadTimeout` | `600000` | 上传超时(ms) |

#### 会话超时设置

| 首选项名称 | 默认值 | 说明 |
|-----------|-------|------|
| `wt.session.maxInactiveInterval` | `30` | 会话空闲超时(分钟) |
| `wt.session.sessionTimeoutWarningTime` | `5` | 超时前警告时间(分钟) |
| `wt.session.maxSessions` | `0` | 最大并发会话数(0=不限制) |
| `wt.session.cluster.singleSignOn` | `true` | 集群单点登录 |

#### 缓存配置

| 首选项名称 | 默认值 | 说明 |
|-----------|-------|------|
| `wt.cache.CacheSizeFactor` | `5` | 缓存大小因子(百分比) |
| `wt.cache.defaultCachingHours` | `24` | 默认缓存过期时间(小时) |
| `wt.cache.typeInfoCacheSize` | `1000` | 类型信息缓存数 |
| `wt.cache.orgCacheSize` | `200` | 组织信息缓存数 |

#### Worker 并发数

| 首选项名称 | 默认值 | 说明 |
|-----------|-------|------|
| `wt.worker.maxConcurrentJobs` | `4` | 每个 Worker 最大并发作业数 |
| `wt.worker.defaultJobPriority` | `100` | 默认作业优先级 |
| `wt.worker.jobTimeout` | `1800000` | 作业超时时间(30分钟)(ms) |
| `wt.worker.reconnectAttempts` | `5` | Worker 重连尝试次数 |

更多 Worker 首选项:

| 首选项名称 | 默认值 | 说明 |
|-----------|-------|------|
| `wt.publish.worker.timeoutInMinutes` | `120` | 发布作业超时(分钟) |
| `wt.publish.serviceTimeout` | `3600000` | 发布服务超时(60分钟)(ms) |
| `wt.publish.defaultWorkerConcurrency` | `2` | 默认发布 Worker 并发数 |

### 查看和修改首选项

#### 通过 knowagent

```bash
# 查看首选项值
windchill_get_preference(name="wt.content.maxUploadSize")

# 设置首选项值
windchill_set_preference(
    name="wt.content.maxUploadSize",
    value="200MB"
)

# 批量查看多个首选项
windchill_get_preferences(
    names=[
        "wt.content.maxUploadSize",
        "wt.session.maxInactiveInterval",
        "wt.worker.maxConcurrentJobs"
    ]
)

# 搜索首选项
windchill_search_preferences(keyword="cache")
windchill_search_preferences(keyword="timeout")
```

#### 通过 Windchill 管理界面

1. 导航至: **站点 > 实用程序 > 首选项管理**
2. 搜索首选项名称或关键词
3. 点击首选项名称进入编辑
4. 设置新值并保存

#### 通过 xconfmanager (系统级)

```bash
# 查看 MethodServer 相关的系统级设置
xconfmanager -d "wt.content" -t wt.properties

# 修改系统级设置
xconfmanager -s "wt.content.maxUploadSize=200000000" -t wt.properties -p

# 查看所有配置值
xconfmanager -d "" -t wt.properties | grep "wt\.content\."
```

**重要区别**:

- **首选项 (Preference)**: 通过管理界面或 API 设置，存储在数据库，运行时无需重启
- **属性 (Property)**: 通过 xconfmanager 设置，存储在 wt.properties，需要重启 MethodServer

---

## 健康检查 (Health Check)

### 每日检查清单

#### 上午检查（上班后 30 分钟内完成）

- [ ] **服务进程检查**: `ps -ef | grep java` 确认 MethodServer 进程正常运行
- [ ] **Web 应用可达性**: 访问 Windchill 主页，确认正常加载
- [ ] **登录功能**: 使用测试账户登录系统
- [ ] **数据库检查**: `windchill_oracle_query(query_type="health")` 确认数据库正常运行
- [ ] **目录队列**: `windchill_queue_status()` 确认队列无严重堆积
- [ ] **硬盘空间**: `df -h` 确认关键分区使用率 < 85%

#### 下午检查（下班前 30 分钟内完成）

- [ ] **日志检查**: `windchill_view_log(filename="MethodServer.log", search="ERROR|FATAL", tail=20)` 查看最新错误
- [ ] **Oracle 告警日志**: 检查 `alert_<SID>.log` 中是否有 ORA- 错误
- [ ] **Worker 状态**: `windchill_worker_status()` 确认所有 Worker 在线
- [ ] **OData API**: `curl -s -o /dev/null -w "%{http_code}" http://windchill-host/Windchill/servlet/odata/` 确认返回 200
- [ ] **磁盘空间**: 确认 /windchill 和 /oradata 使用率无明显增长

#### 每周检查

- [ ] **备份验证**: 确认最近一次备份已完成且可恢复
- [ ] **日志归档**: 检查日志轮转是否正常，无单文件过大情况
- [ ] **许可证使用**: `windchill_license_status()` 检查许可证使用情况
- [ ] **性能基线**: 收集一周的性能数据，与基线对比
- [ ] **安全更新**: 检查是否有 PTC 发布的安全公告或补丁

#### 每月检查

- [ ] **表空间预测**: 根据历史增长趋势，预测未来 3 个月的表空间需求
- [ ] **索引碎片**: 检查并重建碎片化严重的索引
- [ ] **用户清理**: 清理离职员工和过期账户
- [ ] **审计日志**: 审查系统审计日志中的异常登录和操作记录
- [ ] **性能报告**: 生成月度性能分析报告

### 自动化检查

#### knowagent 一键检查

```bash
# 完整的系统健康检查
windchill_server_status()

# 输出示例:
# Windchill Server Status (2026-06-24 08:30:00)
# ──────────────────────────────────────────
# ✅ MethodServer: Running (PID: 12345, Uptime: 15d 8h)
# ✅ Tomcat: Running (PID: 12346, Uptime: 15d 8h)
# ✅ Oracle: OPEN (Uptime: 45d 12h, Sessions: 18/200)
# ✅ Solr: Running (Cores: 3, Documents: 1,234,567)
# ✅ Worker: 3/3 nodes online (1 idle, 2 busy)
# ✅ OData API: HTTP 200 (176ms)
# ✅ Disk: /windchill 62%, /oradata 71%, /tmp 45%
# ✅ Memory: 32.5GB/64GB (50.8%)
# ✅ Queues: Index(12), Publish(3), Mail(0), Workflow(5)
# 
# ⚠ Oracle Tablespace WINDCHILL_LOB: 84% used
# 
# Overall: HEALTHY (1 warning)
```

#### 脚本自动化健康检查

```bash
#!/bin/bash
# windchill_health_check.sh - 自动化健康检查脚本

# 配置
WINDCHILL_HOME=/opt/ptc/Windchill
TOMCAT_HOME=/opt/ptc/Tomcat
ORACLE_SID=WINDCHILL
ALERT_EMAIL=admin@company.com

# 1. 检查 MethodServer
METHOD_PID=$(pgrep -f "MethodServer")
if [ -z "$METHOD_PID" ]; then
    echo "CRITICAL: MethodServer is NOT running" | mail -s "Windchill Alert" $ALERT_EMAIL
    exit 1
fi

# 2. 检查 Tomcat
TOMCAT_PID=$(pgrep -f "catalina")
if [ -z "$TOMCAT_PID" ]; then
    echo "CRITICAL: Tomcat is NOT running" | mail -s "Windchill Alert" $ALERT_EMAIL
    exit 1
fi

# 3. 检查 Oracle
ORACLE_STATUS=$(sqlplus -s / as sysdba <<EOF
SELECT status FROM v\$instance;
EOF
)
if [[ "$ORACLE_STATUS" != *"OPEN"* ]]; then
    echo "CRITICAL: Oracle is not OPEN" | mail -s "Windchill Alert" $ALERT_EMAIL
    exit 1
fi

# 4. 检查磁盘使用率
DISK_USAGE=$(df -h /windchill | awk 'NR==2 {print $5}' | sed 's/%//')
if [ "$DISK_USAGE" -gt 85 ]; then
    echo "WARNING: /windchill disk usage at ${DISK_USAGE}%" | mail -s "Windchill Alert" $ALERT_EMAIL
fi

# 5. HTTP 可达性检查
HTTP_CODE=$(curl -s -o /dev/null -w "%{http_code}" --connect-timeout 10 http://localhost:8080/Windchill)
if [ "$HTTP_CODE" != "200" ]; then
    echo "CRITICAL: HTTP returned $HTTP_CODE" | mail -s "Windchill Alert" $ALERT_EMAIL
    exit 1
fi

echo "Health check completed: ALL OK"
```

#### 配置周期性自动检查

```bash
# 使用 knowagent 注册周期性健康检查
windchill_register_job(
    job_name="AutoHealthCheck",
    job_class="com.company.monitoring.HealthCheckJob",
    cron_expression="0 0 9,17 * * ?",  # 每天 9:00 和 17:00
    priority=500,
    parameters={"alertEmail": "admin@company.com", "threshold": "85"},
    activate=True
)
```

---

## 备份与恢复

### 备份策略总览

Windchill 系统备份涉及三个层面:

| 层面 | 内容 | 备份工具 | 频率 | 保留策略 |
|------|------|---------|------|---------|
| 配置 | wt.properties, site.xconf, keystore | xconfmanager, rsync | 每次变更后 | 保留最近 10 个版本 |
| 数据库 | 全部业务数据 | expdp (Oracle Data Pump) | 每日全量 + 每小时归档日志 | 全量保留 30 天 |
| Vaults | 文件存储 | rsync / 存储快照 | 每日增量 | 全量保留 30 天 |

> **参考文档**: 详细的备份恢复流程请参见 [Windchill 克隆系统SOP](./Windchill-克隆系统SOP.md) 和 [Windchill 升级迁移指南](./Windchill-升级迁移指南.md)。

### 配置备份

#### 使用 xconfmanager 导出配置

> **注意**: `xconfmanager -d` 只能描述单个属性，无法一次性导出全部配置。备份全部配置建议直接复制 `site.xconf` 和 `wt.properties` 文件。 <!-- [Linux 注意] -->

```bash
# 备份全部配置（xconfmanager -d 只能描述单个属性，无法一次性导出全部配置，使用文件复制替代） <!-- [Linux 注意] -->
cp $WINDCHILL_HOME/site.xconf /backup/windchill_config_$(date +%Y%m%d).xml

# 导出的文件包含所有 site.xconf 和 wt.properties 的设置
```

#### 手动备份关键配置文件

```bash
# 备份 wt.properties
cp $WINDCHILL_HOME/wt.properties /backup/config/wt.properties.$(date +%Y%m%d)

# 备份 site.xconf
cp $WINDCHILL_HOME/site.xconf /backup/config/site.xconf.$(date +%Y%m%d)

# 备份 keystore 文件
cp $WINDCHILL_HOME/keystore /backup/config/keystore.$(date +%Y%m%d)

# 备份 Tomcat 配置
cp -r $TOMCAT_HOME/conf /backup/config/tomcat_conf.$(date +%Y%m%d)
```

#### 配置恢复流程

```bash
# 恢复配置
cp /backup/config/wt.properties.20260101 $WINDCHILL_HOME/wt.properties
cp /backup/config/site.xconf.20260101 $WINDCHILL_HOME/site.xconf

# 验证配置：检查 site.xconf 文件是否存在且不为空（xconfmanager -d 只能描述单个属性，无一次性导出全部配置的参数） <!-- [Linux 注意] -->
if [ -s "$WINDCHILL_HOME/site.xconf" ]; then echo "验证通过"; else echo "验证失败"; fi  # 应返回"验证通过"
```

### 数据库备份

#### Oracle expdp 全量导出

```bash
#!/bin/bash
# 数据库全量备份脚本

BACKUP_DIR=/backup/oracle
DMP_FILE=WINDCHILL_FULL_$(date +%Y%m%d_%H%M%S).dmp
LOG_FILE=expdp_$(date +%Y%m%d_%H%M%S).log

# 执行 Data Pump 导出
expdp \'/ as sysdba\' \
    directory=DATA_PUMP_DIR \
    dumpfile=${DMP_FILE} \
    logfile=${LOG_FILE} \
    schemas=WINDCHILL \
    parallel=4 \
    compression=ALL \
    reuse_dumpfiles=NO

# 检查导出结果
if [ $? -eq 0 ]; then
    echo "数据库备份成功: ${DMP_FILE}"
    
    # 压缩备份文件
    gzip /backup/oracle/${DMP_FILE}
    
    # 清理 30 天前的备份
    find /backup/oracle -name "WINDCHILL_FULL_*.dmp.gz" -mtime +30 -delete
else
    echo "数据库备份失败，请检查日志: ${LOG_FILE}"
    exit 1
fi
```

#### RMAN 备份

```bash
# RMAN 完整备份脚本示例
RMAN target / <<EOF
CONFIGURE CONTROLFILE AUTOBACKUP ON;
CONFIGURE CONTROLFILE AUTOBACKUP FORMAT FOR DEVICE TYPE DISK TO '/backup/rman/%F';

BACKUP AS COMPRESSED BACKUPSET DATABASE
    FORMAT '/backup/rman/full_%d_%T_%s.bkp'
    TAG 'FULL_BACKUP'
    PLUS ARCHIVELOG
    FORMAT '/backup/rman/arch_%d_%T_%s.bkp'
    DELETE INPUT;

BACKUP CURRENT CONTROLFILE
    FORMAT '/backup/rman/control_%d_%T_%s.bkp';

DELETE NOPROMPT OBSOLETE;
EXIT;
EOF
```

### Vaults 备份

```bash
#!/bin/bash
# Vaults 增量备份脚本

VAULT_SRC=/windchill/vaults
BACKUP_DEST=/backup/vaults

# 使用 rsync 进行增量同步
rsync -avz --delete \
    --link-dest=${BACKUP_DEST}/latest \
    ${VAULT_SRC}/ \
    ${BACKUP_DEST}/vaults_$(date +%Y%m%d)

# 更新 latest 链接
rm -f ${BACKUP_DEST}/latest
ln -s ${BACKUP_DEST}/vaults_$(date +%Y%m%d) ${BACKUP_DEST}/latest

# 保留 30 天的快照
find ${BACKUP_DEST} -maxdepth 1 -type d -name "vaults_*" -mtime +30 -exec rm -rf {} \;
```

### 备份验证

```bash
# 检查备份文件完整性
# 数据库备份检查
sqlplus / as sysdba <<EOF
-- 使用 impdp 的 SQLFILE 模式验证
CREATE DIRECTORY BACKUP_DIR AS '/backup/oracle';
impdp \'/ as sysdba\' directory=BACKUP_DIR dumpfile=WINDCHILL_FULL_20260601.dmp sqlfile=verify.sql
EOF

# 配置文件完整性检查（xconfmanager -d 只能描述单个属性，无法一次性导出全部配置，改用 diff 直接比较文件） <!-- [Linux 注意] -->
diff $WINDCHILL_HOME/site.xconf /backup/config/windchill_config_20260601.xml
```

---

## 常见问题排查

### Q1: MethodServer 启动失败

**现象**: 执行 `windchill start` 后 MethodServer 进程未启动或立即退出。

**排查步骤**:

```bash
# 1. 查看 MethodServer 日志
windchill_view_log(filename="MethodServer.log", search="FATAL|ERROR", tail=100)

# 2. 检查端口是否被占用
ss -tlnp | grep <MethodServer端口>  # [Windows: netstat -an]

# 3. 检查 Java 环境
java -version

# 4. 检查 JVM 参数是否合理（堆内存是否超过可用内存）
cat $WINDCHILL_HOME/bin/setenv.sh | grep JAVA_OPTS

# 5. 检查数据库连接（Oracle 是否可访问）
sqlplus windchill_user@WINDCHILL <<< "SELECT 1 FROM DUAL;"

# 6. 检查许可证文件（是否过期）
ls -l $WINDCHILL_HOME/license/
```

**常见原因及解决**:

| 原因 | 解决方案 |
|------|---------|
| 端口被占用 | `lsof -i :<端口>` 查找占用进程并停止 |
| JVM 参数过小 | 增大 -Xmx 参数 |
| 数据库连接失败 | 检查 tnsnames.ora 和监听器 |
| 许可证过期 | 更新 license.dat |
| Agent 目录损坏 | 重建 Agent 目录（`rm -rf $WINDCHILL_HOME/agent; windchill start`） |
| 类加载失败 | 检查最近是否部署了不兼容的 jar 包 |

### Q2: 服务运行中突然停止

**现象**: 运行中的 MethodServer 或 Tomcat 突然停止。

**紧急处理流程**:

```bash
# 1. 备份当前日志
cp $WINDCHILL_HOME/logs/MethodServer.log /tmp/MethodServer_crash_$(date +%Y%m%d%H%M%S).log

# 2. 检查 JVM crash 日志（HS_ERR 文件）
ls -la $WINDCHILL_HOME/ | grep hs_err

# 3. 检查系统资源
free -m
df -h
dmesg | tail -50

# 4. 检查 OOM Killer
dmesg | grep -i "out of memory"

# 5. 重启服务
windchill start
```

**常见原因**:

- JVM 堆内存溢出（OOM）-> 增大堆内存或排查内存泄漏
- 操作系统 OOM Killer -> 增加物理内存或减少 JVM 堆
- 硬件故障（内存、CPU）-> 检查系统日志
- Java 致命错误 -> 升级 JDK 版本或回滚最近变更

### Q3: 队列卡死（处理中状态持续增长）

**现象**: 队列中存在大量长期处于 STATUS=1（处理中）的条目，队列不再继续处理。

**排查步骤**:

```bash
# 1. 确认哪些队列卡死
windchill_queue_status()

# 2. 检查 Background MethodServer 是否正常
ps -ef | grep BackgroundMethodServer

# 3. 检查 Worker 状态
windchill_worker_status()

# 4. 查看队列的锁表
windchill shell -c "com.ptc.windchill.queue.QueueHelper.printQueueLocks()"

# 5. 如果确认队列处理器卡死，通过 JMX 触发清理
# 或通过 SQL 重置（见下方）
```

**解决方案**:

```sql
-- 重置 Index Queue 卡住条目（处理中超过 30 分钟）
UPDATE INDEXQUEUEENTRY 
SET STATUS = 0, ATTEMPTCOUNT = 0, COMPLETIONDATE = NULL 
WHERE STATUS = 1 
  AND INSERTDATE < SYSTIMESTAMP - INTERVAL '30' MINUTE;

-- 重置 Publish Queue 卡住条目
UPDATE PUBLISHPROCESSORENTRY 
SET STATUS = 0, ATTEMPTCOUNT = 0, COMPLETIONDATE = NULL 
WHERE STATUS = 1 
  AND INSERTDATE < SYSTIMESTAMP - INTERVAL '30' MINUTE;

COMMIT;
```

**预防措施**:

- 监控队列深度，设置报警阈值
- 确保 Background MethodServer 配置了健康检查
- 避免在业务高峰期重启 MethodServer

### Q4: 磁盘空间满

**现象**: 系统无法上传文件、登录缓慢或服务异常。

**紧急处理**:

```bash
# 1. 查找大目录空间占用
du -sh /* 2>/dev/null | sort -rh | head -10

# 2. 查找日志目录大小
du -sh $WINDCHILL_HOME/logs/* 2>/dev/null | sort -rh | head -10

# 3. 查找大文件（大于 500MB）
find $WINDCHILL_HOME -type f -size +500M -exec ls -lh {} \; 2>/dev/null

# 4. 清理日志（确认无业务需要后）
find $WINDCHILL_HOME/logs -name "*.log.*" -mtime +7 -delete
find $WINDCHILL_HOME/logs -name "*.lck" -delete

# 5. 清理 Oracle 归档日志（慎重，需要 RMAN 配置）
# 检查归档使用率
sqlplus / as sysdba <<< "SELECT * FROM v$recovery_file_usage;"

# 6. 清理 Worker 临时文件
find $WINDCHILL_HOME/worker/tmp -type f -atime +7 -delete
```

**磁盘空间规划建议**:

| 分区 | 最小建议 | 推荐 | 监控阈值 |
|------|---------|------|---------|
| /windchill | 200GB | 500GB | 85% |
| /oradata | 200GB | 1TB+ | 85% |
| /backup | 500GB | 2TB | 90% |
| /tmp | 20GB | 50GB | 85% |
| /var/log | 20GB | 50GB | 85% |

### Q5: 日志文件过大

**现象**: MethodServer.log 或 catalina.out 文件达到数 GB，无法正常查看。

**解决方案**:

```bash
# 1. 紧急处理：清空日志（仅限紧急情况，建议先备份）
> $WINDCHILL_HOME/logs/MethodServer.log

# 2. 检查日志级别配置
xconfmanager -d "wt.logging.level." -t wt.properties

# 3. 检查日志轮转配置
xconfmanager -d "wt.logging.rolling." -t wt.properties

# 4. 调整轮转策略
xconfmanager -s "wt.logging.rolling.maxFileSize=20MB" -t wt.properties -p
xconfmanager -s "wt.logging.rolling.maxBackupIndex=20" -t wt.properties -p
xconfmanager -s "wt.logging.rolling.policy=DATE" -t wt.properties -p

# 5. 确认是否有异常的日志输出（无限打印堆栈等）
# 临时将日志级别调高
windchill shell
wt.logging.LogManagerHelper.setLoggerLevel("wt", "ERROR")
wt.logging.LogManagerHelper.setLoggerLevel("com.ptc", "ERROR")
exit
```

**日志文件过大原因分析**:

- DEBUG 级别未恢复 -> 确认排查后恢复为 ERROR/WARN
- 应用程序异常循环输出 -> 修复 Bug 或重启服务
- 轮转配置过大 -> 减小 maxFileSize
- 保留份数过多 -> 减小 maxBackupIndex

### Q6: 系统性能突然下降

**现象**: 页面加载缓慢、操作响应时间显著增加、用户投诉。

**紧急排查流程**:

```bash
# 1. 获取系统性能快照
windchill_performance_snapshot()

# 2. 检查是否有 Full GC
windchill_view_log(filename="MethodServer.log", search="Full GC|G1GC|Pause Full", tail=50)

# 3. 检查数据库 TOP SQL
windchill_oracle_query(query_type="top_sql", top_n=10)

# 4. 检查是否有锁等待
windchill_oracle_query(query_type="blocking_locks")

# 5. 检查网络延迟
ping -c 10 oracle-host
```

**典型性能问题对照表**:

| 症状 | 可能原因 | 解决措施 |
|------|---------|---------|
| Full GC 频繁 | 堆内存不足 | 增大 -Xmx，检查内存泄漏 |
| 数据库 CPU 飙升 | SQL 执行计划变化 | 收集统计信息，优化 SQL |
| 页面加载时间 > 5s | Session 数过多 | 检查并发用户数，优化缓存 |
| 特定操作超时 | 死锁 | 使用 `SELECT * FROM v$lock` 排查 |
| Worker 转换慢 | Worker 过载 | 增加 Worker 或调大并发数 |
| 网络延迟 | 网络拥堵或带宽不足 | 检查网络链路，考虑压缩传输 |

### Q7: 定时任务不执行

**现象**: 调度任务没有在预定时间执行。

**排查步骤**:

```bash
# 1. 检查调度器是否运行
windchill shell
SchedulerHelper.service.printStatus()
exit

# 2. 检查指定任务状态
windchill shell
SchedulerHelper.service.printJobInfo("IndexQueueProcessor")
exit

# 3. 检查调度器配置
xconfmanager -d "wt.scheduler." -t wt.properties

# 4. 检查数据库调度器锁
sqlplus windchill_user@WINDCHILL <<SQL
SELECT * FROM SCHEDULER_LOCK;
SQL
```

**常见原因及解决方案**:

| 原因 | 解决方案 |
|------|---------|
| 调度器线程池耗尽 | 增大 `wt.scheduler.threadPoolSize` |
| Background MethodServer 未启动 | `windchill start background` |
| 数据库锁导致无法抢占 | 手动释放 `SCHEDULER_LOCK` 表中的锁 |
| 任务状态为 INACTIVE | 通过管理界面激活任务 |
| Cron 表达式错误 | 验证表达式是否符合预期调度频率 |
| 任务实现类变更 | 确认类名和类路径正确 |

### Q8: Session 超时频繁

**现象**: 用户在使用过程中频繁被强制登出。

**排查与解决**:

```bash
# 1. 查看当前会话超时设置
windchill_get_preference(name="wt.session.maxInactiveInterval")

# 2. 查看 Tomcat 会话超时设置
cat $TOMCAT_HOME/conf/web.xml | grep session-timeout

# 3. 修改会话超时（建议 30-60 分钟）
windchill_set_preference(name="wt.session.maxInactiveInterval", value="60")
```

```xml
<!-- 同步修改 Tomcat web.xml -->
<session-config>
    <session-timeout>60</session-timeout>
</session-config>
```

### Q9: 许可证不足

**现象**: 用户登录时提示 "No license available" 或管理员收到许可证告警。

**排查步骤**:

```bash
# 1. 查看许可证状态
windchill_license_status()

# 2. 查看当前在线用户数
windchill shell
%> wt.session.SessionManagerHelper.getActiveSessionCount()
%> exit

# 3. 查看历史许可证使用峰值（在 Oracle 中查询）
sqlplus windchill_user@WINDCHILL <<SQL
SELECT 
    TRUNC(CREATED_ON) AS DAY,
    COUNT(DISTINCT SESSION_ID) AS MAX_ACTIVE_SESSIONS
FROM AUDIT_LOG
WHERE ACTIVITY = 'LOGIN'
  AND CREATED_ON > SYSDATE - 30
GROUP BY TRUNC(CREATED_ON)
ORDER BY 2 DESC;
SQL
```

**解决方案**:

| 方案 | 说明 | 实施难度 |
|------|------|---------|
| 增加许可证数量 | 联系 PTC 购买额外许可证 | 简单 |
| 清理空闲会话 | 降低会话超时，自动登出空闲用户 | 简单 |
| 错峰使用 | 调整不同部门的上班时间 | 中等 |
| 检查许可证泄露 | 排查是否有僵尸 Session 未释放 | 中等 |

### Q10: 索引损坏或搜索不返回结果

**现象**: 搜索功能没有结果或结果不完整。

**排查步骤**:

```bash
# 1. 检查 Solr 服务状态
curl -s http://localhost:8983/solr/admin/cores?action=STATUS | python3 -m json.tool

# 2. 检查索引队列
windchill_queue_status(queue_type="index")

# 3. 检查索引文档数
curl -s "http://localhost:8983/solr/windchill/select?q=*:*&rows=0" | \
    python3 -c "import sys,json;print(json.load(sys.stdin)['response']['numFound'])"
```

**解决方案**:

```bash
# 重建索引（分步进行，避免影响搜索）

# 1. 先停止索引处理（避免新数据进入）
windchill shell
SchedulerHelper.service.pauseJob("IndexQueueProcessor")
exit

# 2. 清理现有索引队列
-- SQL 清理
UPDATE INDEXQUEUEENTRY SET STATUS = 0, ATTEMPTCOUNT = 0 WHERE STATUS IN (1, 3);
COMMIT;

# 3. 执行 Solr 核心重新加载
curl "http://localhost:8983/solr/admin/cores?action=RELOAD&core=windchill"

# 4. 全量重建索引（根据数据量可能需要数小时）
xconfmanager -s "wt.index.rebuild.rebuildAll=true" -t wt.properties -p
xconfmanager -s "wt.index.rebuild.batchSize=1000" -t wt.properties -p
windchill shell
SchedulerHelper.service.triggerJob("ReindexScheduler")
exit

# 5. 恢复索引处理
windchill shell
SchedulerHelper.service.resumeJob("IndexQueueProcessor")
exit
```

> **详细参考**: [Windchill Solr索引排查指南](./Windchill-Solr索引排查指南.md)

### Q11: Worker 连接不上或频繁断开

**现象**: Worker 状态显示离线，或 Worker 作业无法分配给 Worker 节点。

**排查步骤**:

```bash
# 1. 查看 Worker 状态
windchill_worker_status()

# 2. 检查 Worker 日志
windchill_view_log(filename="worker.log", search="ERROR|Exception", tail=50)

# 3. 检查 Worker 进程
ps -ef | grep Worker | grep -v grep

# 4. 检查 Worker 配置
cat $WINDCHILL_HOME/worker/conf/worker.properties | grep -v "^#"

# 5. 网络连接检查
telnet <methodserver-host> <worker-port>
```

**常见原因及解决**:

| 原因 | 解决方案 |
|------|---------|
| MethodServer 未运行 | 启动 MethodServer |
| 防火墙阻挡 | 检查 MethodServer 端口是否可达 |
| Worker JVM 参数不足 | 增大 Worker 的 JVM 堆内存 |
| Job 超时 | 增大 `wt.worker.jobTimeout` |
| 认证失败 | 检查 Worker 的 keystore 配置 |
| 版本不一致 | 确保 MethodServer 和 Worker 版本匹配 |

> **详细参考**: [Windchill Worker安装配置指南](./Windchill-Worker安装配置指南.md)

### Q12: 文件上传失败

**现象**: 用户无法上传文件，收到上传失败错误。

**排查步骤**:

```bash
# 1. 检查上传限制
windchill_get_preferences(names=["wt.content.maxUploadSize", "wt.content.maxUploadFileCount"])

# 2. 检查磁盘空间
df -h /windchill /tmp

# 3. 检查 Tomcat 上传限制
grep "max-post-size\|maxUploadSize" $TOMCAT_HOME/conf/web.xml $TOMCAT_HOME/conf/server.xml

# 4. 检查 vault 目录权限
ls -ld /windchill/vaults

# 5. 检查上传临时目录
ls -la /tmp/WindchillUpload/
```

**解决方案**:

```bash
# 增大上传限制
windchill_set_preference(name="wt.content.maxUploadSize", value="500MB")
windchill_set_preference(name="wt.content.maxUploadFileCount", value="100")

# 清理临时上传文件
find /tmp -name "WindchillUpload*" -mtime +1 -exec rm -rf {} \; 2>/dev/null
find /windchill/temp -mtime +1 -type f -delete 2>/dev/null
```

### Q13: Windows 域认证失败

**现象**: 配置了 AD/LDAP 集成后，用户无法通过域账户登录。

**排查步骤**:

```bash
# 1. 测试 LDAP 连接
windchill shell
%> wt.auth.ldap.LDAPHelper.testConnection("CN=Windchill_AD_Config")
%> exit

# 2. 搜索测试用户
windchill shell
%> wt.auth.ldap.LDAPHelper.searchUser("testuser")
%> exit

# 3. 查看认证日志
windchill_view_log(filename="MethodServer.log", search="LDAP|AD|authentication|login", tail=100)
```

**常见原因**:

- AD 服务器不可达 -> 检查网络和防火墙
- 绑定凭据过期 -> 更新 AD 绑定账户密码
- LDAP 过滤条件过于严格 -> 检查 LDAP 查询语句
- SSL/TLS 证书问题 -> 更新 keystore 中的证书

> **详细参考**: [Windchill AD集成配置指南](./Windchill-AD集成配置指南.md)

### Q14: MethodServer 内存泄漏

**现象**: JVM 堆内存持续增长，Full GC 频率越来越高，最终 OOM。

**排查步骤**:

```bash
# 1. 使用 jstat 监控 GC
jstat -gcutil <PID> 1000 10

# 2. 生成 Heap Dump
jmap -dump:live,format=b,file=/tmp/heapdump_$(date +%Y%m%d).hprof <PID>

# 3. 使用 MAT (Memory Analyzer Tool) 分析 Heap Dump
# 下载地址: https://eclipse.dev/mat/

# 4. 检查是否有缓存问题
windchill shell
%> wt.cache.CacheManagerHelper.printAllCacheStats()
%> exit
```

**预防措施**:

- 监控 `java.lang:type=MemoryPool` 中各池的使用趋势
- 设置 Heap Dump 自动导出（`-XX:+HeapDumpOnOutOfMemoryError`）
- 定期审查代码中自定义缓存的使用
- 监控 Session 数、对象数量等关键指标
- 配置泄漏检测: `wt.db.leakDetectionThreshold=30000`

---

## knowagent 运维命令汇总

### 系统状态命令

| 命令 | 说明 | 示例 |
|------|------|------|
| `windchill_server_status()` | 完整系统健康检查 | `windchill_server_status()` |
| `windchill_scheduler_status()` | 调度器状态 | `windchill_scheduler_status()` |
| `windchill_jvm_status()` | JVM 内存和 GC 状态 | `windchill_jvm_status()` |
| `windchill_worker_status()` | Worker 节点状态 | `windchill_worker_status()` |
| `windchill_license_status()` | 许可证使用情况 | `windchill_license_status()` |
| `windchill_performance_snapshot()` | 性能快照（全量） | `windchill_performance_snapshot()` |

### 日志命令

| 命令 | 说明 | 示例 |
|------|------|------|
| `windchill_query_logs()` | 查询日志文件 | `windchill_query_logs(directory="logs", max_age=24)` |
| `windchill_view_log()` | 查看日志内容 | `windchill_view_log(filename="MethodServer.log", search="ERROR")` |

### 队列命令

| 命令 | 说明 | 示例 |
|------|------|------|
| `windchill_queue_status()` | 队列状态概览 | `windchill_queue_status()` |
| `windchill_queue_status(queue_type)` | 指定队列详情 | `windchill_queue_status(queue_type="publish")` |

### 调度器命令

| 命令 | 说明 | 示例 |
|------|------|------|
| `windchill_trigger_job()` | 手动触发任务 | `windchill_trigger_job(job_name="IndexQueueProcessor")` |
| `windchill_register_job()` | 注册自定义任务 | `windchill_register_job(job_name="...", cron_expression="...")` |
| `windchill_list_jobs()` | 列出所有任务 | `windchill_list_jobs()` |
| `windchill_unregister_job()` | 注销任务 | `windchill_unregister_job(job_name="CustomJob")` |

### 首选项命令

| 命令 | 说明 | 示例 |
|------|------|------|
| `windchill_get_preference()` | 查看首选项 | `windchill_get_preference(name="wt.content.maxUploadSize")` |
| `windchill_set_preference()` | 设置首选项 | `windchill_set_preference(name="...", value="...")` |
| `windchill_search_preferences()` | 搜索首选项 | `windchill_search_preferences(keyword="timeout")` |

### Oracle 命令

| 命令 | 说明 | 示例 |
|------|------|------|
| `windchill_oracle_query(query_type)` | Oracle 查询 | `windchill_oracle_query(query_type="tablespace")` |
| 可选: `top_sql` | TOP SQL 查询 | `windchill_oracle_query(query_type="top_sql", top_n=10)` |
| 可选: `wait_events` | 等待事件 | `windchill_oracle_query(query_type="wait_events")` |
| 可选: `blocking_locks` | 阻塞锁 | `windchill_oracle_query(query_type="blocking_locks")` |
| 可选: `health` | 数据库健康 | `windchill_oracle_query(query_type="health")` |

---

## 附录

### 附录 A: 关键日志文件路径表

| 组件 | 默认路径 | 日志文件 | 维护建议 |
|------|---------|---------|---------|
| MethodServer 主日志 | `$WINDCHILL_HOME/logs/MethodServer.log` | MethodServer*.log | 按大小轮转，保留 10 个备份 |
| Tomcat 输出日志 | `$TOMCAT_HOME/logs/catalina.out` | catalina.out | 避免无限增长，配置 logrotate |
| Tomcat 访问日志 | `$TOMCAT_HOME/logs/` | localhost_access_log.*.txt | 保留 30 天 |
| 发布日志 | `$WINDCHILL_HOME/logs/publish.log` | publish*.log | 按大小轮转，保留 10 个备份 |
| 索引日志 | `$WINDCHILL_HOME/logs/index.log` | index*.log | 按大小轮转，保留 5 个备份 |
| ESI 集成日志 | `$WINDCHILL_HOME/logs/esi.log` | esi*.log | 按大小轮转，保留 10 个备份 |
| Worker 日志 | Worker 安装目录 | worker.log | 按大小轮转，保留 5 个备份 |
| 调度任务日志 | `$WINDCHILL_HOME/logs/scheduled_job.log` | scheduled_job.log | 按大小轮转，保留 5 个备份 |
| HTTP 访问日志 | `$WINDCHILL_HOME/logs/http/` | *.log | 保留 30 天 |
| Oracle 告警日志 | Oracle DIAG 目录 | alert_<SID>.log | 自动轮转，关注 ORA- 错误 |
| Oracle 跟踪文件 | Oracle DIAG trace 目录 | <SID>_ora_*.trc | 无需保留，仅排查用 |
| JVM Crash 日志 | `$WINDCHILL_HOME/` | hs_err_pid*.log | 出现后需立即分析 |

### 附录 B: 常用 xconfmanager 命令

| 命令 | 说明 | 示例 |
|------|------|------|
| `xconfmanager -d` | 查询配置 | `xconfmanager -d "wt.method" -t wt.properties` |
| `xconfmanager -s` | 设置配置 | `xconfmanager -s "wt.content.maxUploadSize=200000000" -t wt.properties -p` |
| `xconfmanager -r` | 删除配置 | `xconfmanager -r "wt.logging.level.com.mycompany" -t wt.properties -p` |
| ~~`xconfmanager -dump`~~ | ~~导出所有配置（-dump 参数不存在）~~ | ~~`xconfmanager -dump > config_backup.xml`~~ |
| *(无替代)* | xconfmanager 无一次性导出全部配置的参数，`-d` 只能查询单个属性。备份配置请直接复制 `site.xconf` 和 `wt.properties` | `cp site.xconf /backup/\` 或 `cp wt.properties /backup/\` |
| `xconfmanager -init` | 重构 site.xconf | `xconfmanager -init`（合并所有 xconf 文件） |
| `xconfmanager -h` | 显示帮助（xconfmanager 无 --version 参数） | `xconfmanager -h` |
| `xconfmanager -listAllFiles` | 列出所有文件 | `xconfmanager -listAllFiles` |
| `xconfmanager -import` | 导入配置 | `xconfmanager -import site.xconf` |
| `xconfmanager -export` [注: 非有效参数] 导出 site.xconf | `xconfmanager -exportToFile site_export.xconf` |

### 附录 C: 默认端口列表

| 端口 | 服务 | 协议 | 说明 |
|------|------|------|------|
| **80** | HTTP 反向代理 | HTTP | Nginx/HAProxy 前端入口（可选） |
| **443** | HTTPS 反向代理 | HTTPS | 生产环境前端入口 |
| **8080** | Tomcat HTTP | HTTP | Windchill Web 应用默认端口 |
| **8443** | Tomcat HTTPS | HTTPS | Windchill HTTPS 端口（需配置） |
| **8009** | Tomcat AJP | AJP | Apache 集成用 AJP 端口 |
| **8005** | Tomcat Shutdown | TCP | Tomcat 关闭监听端口 |
| **1888** | MethodServer RMI | RMI | MethodServer 主端口 |
| **1889** | MethodServer 内部 | TCP | MethodServer 内部通信端口 |
| **1890** | Background MS | TCP | Background MethodServer 端口 |
| **1891** | Background MS RMI | RMI | Background MethodServer RMI 端口 |
| **8983** | Solr | HTTP | Solr 搜索服务端口（单机） |
| **8984** | Solr (备用) | HTTP | Solr 备用端口 |
| **1521** | Oracle 监听器 | TCP | Oracle 数据库默认端口 |
| **6379** | Redis | TCP | Redis 缓存服务端口 |
| **5432** | PostgreSQL | TCP | PostgreSQL 数据库端口（如使用） |
| **22** | SSH | SSH | 远程管理端口 |
| **4433** | Worker 通信 | TCP | Worker 与 MethodServer 通信端口 |
| **9200** | Elasticsearch | HTTP | Elasticsearch 端口（如使用） |

---

> **文档维护**: 本文档由 IT 基础架构与系统运维组维护  
> **更新记录**:  
> - A1 (2026-06-24): 初始版本，覆盖后台进程、日志、性能、定时任务、首选项、健康检查、备份恢复、常见问题和 knowagent 命令  
>
> **参考文档**:  
> - [Windchill 克隆系统SOP](./Windchill-克隆系统SOP.md)  
> - [Windchill 升级迁移指南](./Windchill-升级迁移指南.md)  
> - [Windchill 系统性能优化指南](./Windchill-系统性能优化指南.md)  
> - [Windchill Worker安装配置指南](./Windchill-Worker安装配置指南.md)  
> - [Windchill MethodServer排查指南](./Windchill-MethodServer排查指南.md)  
> - [Windchill Solr索引排查指南](./Windchill-Solr索引排查指南.md)  
> - [Windchill AD集成配置指南](./Windchill-AD集成配置指南.md)
