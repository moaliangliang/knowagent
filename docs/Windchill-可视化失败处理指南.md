# Windchill 可视化发布失败处理指南

> **文档编号**: PISX-SOP-SYS-XXX
> **版本**: A3
> **适用版本**: Windchill PDMLink 11.x / 12.x
> **创建日期**: 2026-06-24
> **最后更新**: 2026-06-24

---

## 修订记录

| 版本 | 日期 | 修订说明 | 修订人 |
|:-----|:-----|:---------|:-------|
| A1 | 2025-09-15 | 初稿 | 系统管理员 |
| A2 | 2025-12-20 | 增加 Worker Agent 故障诊断章节 | 系统管理员 |
| A3 | 2026-06-24 | 全面重写，增加 knowagent 工具集成、完整排查流程图、8 个常见场景、验证清单 | 系统管理员 |

---

## 目录

1. [概述](#1-概述)
2. [原理与架构](#2-原理与架构)
3. [排查总览流程](#3-排查总览流程)
4. [详细排查步骤](#4-详细排查步骤)
5. [常见问题与处理](#5-常见问题与处理)
6. [验证检查清单](#6-验证检查清单)
7. [knowagent 工具对应](#7-knowagent-工具对应)
8. [最佳实践与注意事项](#8-最佳实践与注意事项)
9. [参考资料](#9-参考资料)

---

## 1. 概述

### 1.1 用途

本文档用于指导 Windchill 系统管理员排查和修复"可视化发布"（Visualization Publishing）失败的问题。当用户在 Windchill 中上传 CAD 文件或 EPMDocument 后无法生成预览（Representation），或预览显示为"不可用/失败"状态时，参考此文档进行系统性排查。

### 1.2 适用场景

以下场景中出现可视化失败均可参考本指南：

| 编号 | 场景 | 典型现象 |
|:-----|:-----|:---------|
| S01 | 上传 CAD 文件后无法生成预览 | Representation 状态为 `FAILED` 或 `NO_FILE` |
| S02 | WVS 服务未启动或无法访问 | 管理页面 `wvs/admin/index.html` 加载失败 |
| S03 | 发布任务长时间停留在 PENDING | Worker Agent 未分配任务、Worker 繁忙或挂死 |
| S04 | Creo View 客户端报 File Not Found | Worker 无法访问 File Vault 中的源文件 |
| S05 | Worker Agent 服务异常 | agent.ini 配置错误、端口冲突、依赖服务未启动 |
| S06 | 文件类型不被支持 | WVSDataTypeMapper 中缺少对应 MIME 映射 |
| S07 | 转换 Helper 超时或崩溃 | Helper 进程内存不足、版本不匹配、路径含中文 |
| S08 | Executable Not Safe 错误 | creoview_worker 未被加入安全名单或 Helper 签名校验失败 |

### 1.3 前置条件

- 具有 Windchill 服务器操作系统访问权限（SSH / RDP）
- 具有 Windchill `wt.admin` 或 `wvs.admin` 角色权限
- 了解 Windchill 安装目录结构和 Windchill Shell 基本操作
- 了解基本 SQL 查询（PostgreSQL / Oracle）

### 1.4 相关 CS 编号

| CS 编号 | 说明 |
|:--------|:-----|
| CS246873 | Worker Agent 无法注册到 WVS |
| CS259301 | Creo View Helper 启动失败 |
| CS267824 | File Vault 路径权限导致转换失败 |
| CS281552 | WVSDataTypeMapper 示例配置 |
| CS292300 | Worker 使用独立用户账户运行最佳实践 |
| CS301847 | 发布任务 PENDING 不执行 |
| CS312456 | Adapter 版本兼容性要求 |

### 1.5 knowagent 工具列表

本指南涉及的 knowagent 工具接口（详见第 7 章）：

| 工具名 | 用途 | 分类 |
|:-------|:-----|:-----|
| `windchill_check_wvs_service` | 检查 WVS 服务状态 | 诊断 |
| `windchill_query_publish_jobs` | 查询发布任务状态 | 诊断 |
| `windchill_check_vault_storage` | 检查 File Vault 存储 | 诊断 |
| `windchill_restart_wvs` | 重启 WVS 服务 | 操作 |
| `windchill_purge_stale_jobs` | 清理卡住的任务 | 操作 |
| `windchill_resubmit_job` | 重新提交发布任务 | 操作 |
| `windchill_get_worker_agent_config` | 获取 Worker Agent 配置 | 配置 |
| `windchill_update_worker_agent_config` | 更新 Worker Agent 配置 | 配置 |
| `windchill_manage_data_type_mapper` | 管理文件类型映射 | 配置 |

---

## 2. 原理与架构

### 2.1 可视化发布链路

```
用户上传 CAD 文件
       │
       ▼
EPMDocument Check-in / Upload
       │
       ▼
MethodServer 创建 PublishJob
       │
       ▼
WVS (Windchill Visualization Service) 创建发布任务
       │
       ▼
Worker Agent 从 WVS 拉取任务
       │
       ▼
Worker (creoview_worker) 启动 Helper 进程
       │
       ├─ 读取源文件 (从 File Vault 或 CAD 工作目录)
       ├─ 调用 Creo View Toolkit 进行转换
       └─ 生成 PVS / OL / PVZ 文件
       │
       ▼
Worker 将生成的 Representation 发布回 WVS
       │
       ▼
WVS 将 Representation 文件存入 File Vault
       │
       ▼
用户可以通过 Creo View / Web 预览查看
```

### 2.2 核心组件

| 组件 | 说明 | 关键配置 |
|:-----|:------|:---------|
| **MethodServer** | Windchill 应用服务器，负责创建 PublishJob 并推送至 WVS | `wt.properties`, `wvs.properties` |
| **WVS** | Windchill Visualization Service，任务调度和管理服务 | `wvs.properties`, `wvs-service.properties` |
| **Worker Agent** | 运行在 Worker 机器上的代理进程，向 WVS 注册并拉取任务 | `agent.ini`, `agent.sh` / `agent.bat` |
| **Worker (creoview_worker)** | 实际执行转换的可执行程序，调用 Creo View Toolkit | `creoview_worker` + Helper 进程 |
| **Creo View Adapter** | 负责将各 CAD 格式转换为 PVS 的适配器组件 | `wvs_adapter_*.jar` |

### 2.3 Worker Agent 工作机制

Worker Agent 是一个 Java 守护进程，通过以下步骤参与发布：

1. **注册**: Worker Agent 启动时向 WVS 服务注册自身信息（主机名、端口、能力列表）
2. **心跳**: Agent 定期发送心跳（默认 30 秒），WVS 据此判断 Worker 是否存活
3. **任务拉取**: Agent 轮询 WVS 获取待处理的发布任务（默认轮询间隔 5 秒）
4. **任务分配**: Agent 调用本地 `creoview_worker` 启动 Helper 进程进行转换
5. **结果回传**: 转换完成后，Agent 将 Representation 和日志回传至 WVS

Worker Agent 配置文件示例（`agent.ini`）：

```ini
[agent]
name=worker01
wvs.url=http://windchill-server:8280/wvs
wvs.poll.interval=5
worker.max.jobs=2
worker.command=creoview_worker

[worker]
temp.dir=C:\Windchill\wvs\tmp
log.dir=C:\Windchill\wvs\logs
log.level=INFO

[security]
allowed.hosts=windchill-server,*.example.com
```

### 2.4 WVS 数据映射

WVS 通过 `WVSDataTypeMapper` 表（或属性文件）确定文件类型与 Helper 的对应关系：

```
CAD 文件扩展名 → MIME Type → Helper Class → 输出格式
  .prt/.asm    → model/vnd.creo    → CreoParametricHelper → PVS
  .stp/.step   → model/step        → StepHelper           → PVS
  .igs/.iges   → model/iges        → IGESHelper           → PVS
  .dwg         → application/acad  → DWGHelper            → PVS
  .pdf         → application/pdf   → PDFHelper            → PVZ
```

---

## 3. 排查总览流程

```
开始排查
   │
   ▼
┌─────────────────────────────────────────────┐
│ Step 1: 检查 WVS 服务是否正常运行           │
│   ├─ 访问 /wvs/admin/index.html             │
│   └─ 检查 $WT_HOME/wvs/logs/wvs.log        │
└──────────────────┬──────────────────────────┘
                   │
                   ▼
┌─────────────────────────────────────────────┐
│ Step 2: 检查 Worker Agent 注册状态          │
│   ├─ 管理页面 → Worker Status               │
│   └─ 检查 Agent 是否在线 / 心跳正常         │
└──────────────────┬──────────────────────────┘
                   │
                   ▼
┌─────────────────────────────────────────────┐
│ Step 3: 检查发布任务状态                     │
│   ├─ 查询 PublishJob 表                     │
│   └─ 根据 JOBSTATUS 码表判断当前阶段        │
└──────────────────┬──────────────────────────┘
                   │
                   ▼
┌─────────────────────────────────────────────┐
│ Step 4: 查看 Worker 日志                    │
│   ├─ agent.log → 注册/心跳/任务分配        │
│   ├─ worker.log → 转换过程                  │
│   └─ helper.log → Helper 详细执行日志       │
└──────────────────┬──────────────────────────┘
                   │
                   ▼
┌─────────────────────────────────────────────┐
│ Step 5: 根据错误信息定位根因                │
│   ├─ 参考第 5 章常见问题对照表              │
│   └─ 执行对应的修复操作                     │
└──────────────────┬──────────────────────────┘
                   │
                   ▼
┌─────────────────────────────────────────────┐
│ Step 6: 重新发布或手动触发验证              │
│   ├─ 使用 "重新发布" 操作                   │
│   └─ 参考第 6 章验证检查清单                │
└──────────────────┬──────────────────────────┘
                   │
                   ▼
               排查完成
```

---

## 4. 详细排查步骤

### Step 1: 检查 WVS 服务状态

#### 1.1 通过管理页面检查

访问以下 URL（替换为实际服务器地址和端口）：

```
http://<windchill-server>:<wvs-port>/wvs/admin/index.html
```

默认端口为 `8280`。如果页面无法访问：

- 确认 WVS 服务是否已启动
- 检查防火墙是否放行对应端口
- 检查反向代理/Nginx 配置

#### 1.2 通过命令行检查

在 Windchill 服务器上执行：

```bash
# 检查 WVS 进程
ps aux | grep wvs

# 检查端口监听
ss -tlnp  # [Windows: netstat -an] | grep 8280

# 查看 WVS 日志
tail -200 $WT_HOME/wvs/logs/wvs.log

# 使用 knowagent 工具
windchill_check_wvs_service
```

#### 1.3 如果 WVS 未启动

```bash
# 启动 WVS
windchill start wvs

# 检查 WVS 状态
windchill status wvs
```

### Step 2: 检查 Worker Agent 注册状态

#### 2.1 通过管理页面检查

在 WVS 管理页面中导航到：

```
Administration > Worker Status
```

检查列表中的 Worker Agent：

- `STATUS` 应为 `ONLINE` 或 `IDLE`
- `LAST HEARTBEAT` 应在 30 秒以内
- `CURRENT JOBS` 不应超过 `max.jobs`

#### 2.2 检查 Agent 日志

```bash
# 查看 Worker Agent 日志
tail -100 $WT_HOME/wvs/agent/logs/agent.log
```

正常日志应包含：

```
INFO: Worker agent registered successfully
INFO: Heartbeat sent to WVS
INFO: Polling for new jobs...
```

常见异常日志：

```
ERROR: Failed to register with WVS at http://server:8280/wvs
ERROR: Heartbeat timeout - connection lost
WARN: No workers available for job type
```

#### 2.3 检查 Agent 配置文件

```bash
# 查看 agent.ini
cat $WT_HOME/wvs/agent/agent.ini

# 使用 knowagent 工具
windchill_get_worker_agent_config --agent-name worker01
```

重点检查：

- `wvs.url` 是否指向正确的 WVS 服务地址
- `worker.command` 路径是否正确
- `allowed.hosts` 是否包含 WVS 服务器

### Step 3: 查询发布任务状态

#### 3.1 SQL 查询 PublishJob 状态

```sql
-- 查询最近的发布任务
SELECT
    pj.ida2a2,
    pj.name,
    pj.jobstatus,
    pj.jobstatus AS status_code,
    pj.createStamp,
    pj.modifyStamp,
    pj.jobdescription
FROM
    publishjob pj
WHERE
    pj.createStamp > SYSDATE - 7
ORDER BY
    pj.createStamp DESC;
```

#### 3.2 JOBSTATUS 码表

| JOBSTATUS | 含义 | 说明 |
|:---------:|:-----|:-----|
| 0 | RECEIVING | 任务已接收，等待处理 |
| 1 | QUEUED | 任务已排队 |
| 2 | RUNNING | 任务正在执行 |
| 3 | SUCCEEDED | 任务成功完成 |
| 4 | FAILED | 任务失败 |
| 5 | WAITING | 等待重试 |
| 6 | PARTIALLY_SUCCEEDED | 部分成功 |
| 7 | CANCELLED | 任务已被取消 |
| 8 | RECEIVE_TIMEOUT | 接收超时 |
| 9 | PENDING | 任务待处理（未分配给 Worker） |

#### 3.3 查询卡住的任务

```sql
-- 查找长时间处于 PENDING 或 QUEUED 状态的任务
SELECT
    pj.ida2a2,
    pj.name,
    TO_CHAR(pj.createStamp, 'YYYY-MM-DD HH24:MI:SS') AS create_time,
    (SYSDATE - pj.createStamp) * 24 * 60 AS pending_minutes
FROM
    publishjob pj
WHERE
    pj.jobstatus IN (1, 9)
    AND pj.createStamp < SYSDATE - 1/24  -- 超过 1 小时
ORDER BY
    pj.createStamp ASC;
```

```sql
-- 查询失败的任务详情
SELECT
    pj.ida2a2,
    pj.name,
    pj.jobdescription,
    pj.jobstatus,
    pj.createStamp,
    pj.modifyStamp
FROM
    publishjob pj
WHERE
    pj.jobstatus = 4
    AND pj.createStamp > SYSDATE - 1
ORDER BY
    pj.modifyStamp DESC;
```

#### 3.4 查询 WVSDataTypeMapper 注册

```sql
-- 查询所有注册的文件类型映射
SELECT
    dtm.ida2a2,
    dtm.datatype,
    dtm.mimetype,
    dtm.helperclass,
    dtm.associatedatatype,
    dtm.enabled
FROM
    wvsdatatypemapper dtm
WHERE
    dtm.enabled = 1
ORDER BY
    dtm.datatype;
```

#### 3.5 查询 Representation 记录

```sql
-- 查询特定文档的 Representation 记录
SELECT
    rep.ida2a2,
    rep.name,
    rep.representationtype,
    rep.status,
    rep.modifyStamp
FROM
    representation rep
WHERE
    rep.name LIKE '%<文档编号>%'
ORDER BY
    rep.modifyStamp DESC;
```

### Step 4: 查看 Worker 日志

#### 4.1 日志路径

| 日志文件 | 路径 | 用途 |
|:---------|:-----|:-----|
| WVS 主日志 | `$WT_HOME/wvs/logs/wvs.log` | WVS 服务运行日志 |
| Agent 日志 | `$WT_HOME/wvs/agent/logs/agent.log` | Worker Agent 注册、心跳、任务分配 |
| Worker 日志 | `$WT_HOME/wvs/agent/logs/worker.log` | creoview_worker 执行日志 |
| Helper 日志 | `$WT_HOME/wvs/agent/logs/helper.log` | Helper 进程详细转换日志 |
| 发布日志 | `$WT_HOME/wvs/logs/publish.log` | 具体发布任务日志 |

#### 4.2 查看 Worker 日志的命令

```bash
# 查看实时日志
tail -f $WT_HOME/wvs/agent/logs/worker.log

# 查看特定发布任务的日志
grep "<job_id>" $WT_HOME/wvs/agent/logs/worker.log

# 查看最近的错误信息
grep -i "error\|exception\|fail" $WT_HOME/wvs/agent/logs/worker.log | tail -50

# 查看 Helper 详细转换日志
tail -200 $WT_HOME/wvs/agent/logs/helper.log
```

#### 4.3 检查 Helper 是否正常运行

```bash
# 检查 Helper 进程 (Windows)
tasklist | grep  # [Windows: findstr] "helper"

# 检查 Helper 进程 (Linux)
ps aux | grep -i helper

# 检查 creoview_worker 进程
ps aux | grep creoview
```

### Step 5: 检查 File Vault 存储

#### 5.1 SQL 查询 Vault 信息

```sql
-- 查询 File Vault 存储位置
SELECT
    vlt.ida2a2,
    vlt.name,
    vlt.rootpath,
    vlt.vaultstatus,
    vlt.isfolder
FROM
    vault vlt
WHERE
    vlt.vaultstatus = 1;  -- 1 = 活跃

-- 查询特定文件的 Vault 存储路径
SELECT
    vf.ida2a2,
    vf.name,
    vf.filepath,
    vf.vaultname
FROM
    vaultfile vf
WHERE
    vf.name LIKE '%<文件名>%';
```

#### 5.2 检查 Vault 目录

```bash
# 检查 Vault 目录是否存在且有正确权限
ls -la $WT_HOME/wvs/vault/
ls -la /file vault/root path/

# 检查磁盘空间
df -h
```

### Step 6: 验证预览 URL

#### 6.1 获取预览 URL

```sql
-- 查询 Representation 的预览 URL
SELECT
    rep.ida2a2,
    rep.name,
    rep.representationtype,
    rep.status,
    rep.url
FROM
    representation rep
WHERE
    rep.ida2a2 = '<representation_id>';
```

#### 6.2 直接访问预览

浏览器访问 Representation URL 确认是否可正常加载。

---

## 5. 常见问题与处理

### 5.1 Executable Not Safe 错误

**现象**:

```
ERROR: Executable "creoview_worker" is not safe to run
ERROR: Helper executable failed security check
```

**原因**: Worker Agent 的安全配置中未将 `creoview_worker` 路径加入可执行白名单。

**处理**:

```bash
# 1. 在 agent.ini 中配置 allowed.workers
echo "allowed.workers=C:/Windchill/wvs/bin/creoview_worker" >> agent.ini

# 2. 或在 Windows 上取消文件的"来自 Internet 锁定"
#    右键 creoview_worker.exe → 属性 → 解除锁定

# 3. 重启 Worker Agent
windchill stop worker_agent
windchill start worker_agent
```

### 5.2 发布任务排队不执行

**现象**:

- PublishJob 状态长期处于 `QUEUED (1)` 或 `PENDING (9)`
- Worker 日志中不显示任务分配记录

**原因**:

- Worker Agent 已离线（未注册到 WVS）
- 所有 Worker 已满载（`max.jobs` 耗尽）
- WVS 和 Agent 之间网络不通
- Worker 能力列表（capability）与任务需求不匹配

**处理**:

```bash
# 1. 确认 Worker Agent 在线
# 访问管理页面 Administration > Worker Status

# 2. 检查 Agent 是否有能力处理该文件类型
# 查看 agent.ini 中的 worker.capabilities

# 3. 手动触发任务分配
windchill_resubmit_job --job-id <job_id>

# 4. 增加 Worker 并发数
sed -i 's/worker.max.jobs=2/worker.max.jobs=4/' agent.ini

# 5. 重启 Agent
windchill restart worker_agent
```

### 5.3 Worker 启动即关闭

**现象**: Worker Agent 启动后立即退出，日志中无明确错误。

**原因**:

- Java 版本不兼容（Worker Agent 需要 Java 11+）
- `agent.ini` 中存在语法错误
- 端口已被占用
- 依赖的 JAR 文件缺失

**处理**:

```bash
# 1. 检查 Java 版本
java -version
# 需要 Java 11 或更高版本

# 2. 以调试模式启动 Agent
agent.bat --debug
# 或
./agent.sh --debug

# 3. 检查端口占用
ss -tlnp  # [Windows: netstat -an]o | grep <agent_port>

# 4. 检查 agent.ini 中的临时目录是否存在
mkdir -p $WT_HOME/wvs/agent/tmp
```

### 5.4 文件类型不支持

**现象**:

```
ERROR: No mapper found for file type: .xxx
WARN: Unsupported file type: application/xxx
```

**原因**: `WVSDataTypeMapper` 中没有注册对应文件类型的映射。

**处理**:

```bash
# 1. 通过管理页面添加映射
# WVS Admin > Data Type Mapper > Add

# 2. 或通过 SQL 添加
INSERT INTO wvsdatatypemapper (
    ida2a2, datatype, mimetype, helperclass, enabled
) VALUES (
    '<new_id>', '.xxx', 'application/xxx', 'com.ptc.wvs.helper.xxxHelper', 1
);

# 3. 使用 knowagent 工具
windchill_manage_data_type_mapper --action add --extension .xxx --helper xxxHelper

# 4. 重启 WVS 使配置生效
windchill restart wvs
```

### 5.5 Helper 超时 (Timeout)

**现象**:

```
ERROR: Helper execution timed out after 300 seconds
ERROR: Worker killed helper process due to timeout
```

**原因**: 大文件或复杂装配体的转换时间超过 Helper 默认超时时间（300 秒）。

**处理**:

```bash
# 1. 在 agent.ini 中增加超时时间
echo "helper.timeout=600" >> agent.ini

# 2. 分批处理大装配体
# 在 Windchill 中将大装配拆分为子装配

# 3. 为大型文件创建专用 Worker
# 在 agent.ini 中配置
# worker.max.jobs=1  (降低并发，提高单个任务资源)
# helper.memory=4096 (增加 Helper 内存，单位 MB)

# 4. 重启 Agent 生效
windchill restart worker_agent
```

### 5.6 Creo View 报 File Not Found

**现象**:

- Creo View 中打开 Representation 时显示 "File Not Found"
- Worker 日志中显示 "Cannot access source file"

**原因**:

- File Vault 中的源文件被移动或删除
- Worker 配置文件中的 `temp.dir` 或 `cache.dir` 路径错误
- File Vault 目录权限不足（Worker Agent 的运行用户无权读取 Vault）
- CAD 文档中的外部引用（External Reference）路径在 Worker 上不存在

**处理**:

```bash
# 1. 检查 Vault 中源文件是否存在
windchill_check_vault_storage --document-id <doc_id>

# 2. 确认 temp.dir 目录存在且有读写权限
ls -la $WT_HOME/wvs/agent/tmp
chmod 755 $WT_HOME/wvs/agent/tmp

# 3. 检查 Worker Agent 的运行账户
# Windows: 检查服务 → Windchill Worker Agent → 登录账户
# Linux: ps aux | grep agent → 检查运行用户

# 4. 如果是外部引用问题，检查 search.pro
# $WT_HOME/wvs/agent/conf/search.pro 中的搜索路径
```

### 5.7 Worker Agent 服务无法启动

**现象**:

- Windows 服务 "Windchill Worker Agent" 启动后立即停止
- Linux 系统启动脚本报错

**原因**:

- Java 版本不兼容
- 服务账户无权限访问安装目录
- `agent.ini` 中包含空密码或错误密码
- 多个 Worker Agent 实例使用了相同端口

**处理**:

```bash
# 1. Windows: 重新安装 Worker Agent 服务
agent.bat --install
net start "Windchill Worker Agent"

# 2. Linux: 检查启动脚本
cat $WT_HOME/wvs/agent/agent.sh
chmod +x $WT_HOME/wvs/agent/agent.sh

# 3. 检查 Java 环境变量
echo $JAVA_HOME
echo $PATH

# 4. 检查 agent.ini 中的端口配置
# [network]
# server.port=45100
# 确认端口未被占用

# 5. 使用独立服务账户（参见 CS292300）
# 创建专用账户 wvs_worker，赋予 wvs 目录权限
```

### 5.8 MethodServer 内存过高

**现象**:

- MethodServer 频繁 Full GC
- 发布任务提交缓慢
- Windchill 整体响应下降

**原因**:

- 大量发布任务堆积在 MethodServer 的队列中
- `wvs.properties` 中的线程池配置不当
- 单个 MethodServer 实例承载了过多业务

**处理**:

```bash
# 1. 清理积压任务
windchill_purge_stale_jobs --older-than 7  # 清理 7 天前的任务

# 2. 或者通过 SQL 清理（谨慎操作）
-- 删除超过 7 天且非活跃的发布任务
DELETE FROM publishjob
WHERE jobstatus IN (4, 7, 8)  -- FAILED, CANCELLED, TIMEOUT
AND createStamp < SYSDATE - 7;

-- 注意：生产环境建议先备份对应表数据

# 3. 调整 wvs.properties 中的线程配置
# publish.threads.max=10  (适当减少)
# publish.queue.max=500   (适当控制)

# 4. 增加 MethodServer 内存
# 在 $WT_HOME/bin/site/setenv.sh 中调整
# JAVA_OPTS="-Xms4g -Xmx8g -XX:+UseG1GC"

# 5. 考虑独立部署 Worker
# 将 Worker Agent 部署到单独的服务器上
```

---

## 6. 验证检查清单

完成排查和修复后，逐项确认以下内容：

| 编号 | 检查项 | 预期结果 | 状态 |
|:----:|:-------|:---------|:----:|
| 1 | WVS 管理页面可访问 | `http://server:8280/wvs/admin/index.html` 正常加载 | [ ] |
| 2 | Worker Agent 在线 | 管理页面显示 Agent 状态 `ONLINE` 且心跳正常 | [ ] |
| 3 | Worker Agent 有空闲容量 | `CURRENT JOBS < MAX JOBS` | [ ] |
| 4 | 文件类型已注册到 WVSDataTypeMapper | 目标文件类型在映射表中 `enabled=1` | [ ] |
| 5 | File Vault 目录可访问 | `vault.rootpath` 目录存在且 Worker 用户可读写 | [ ] |
| 6 | 对应 PublishJob 已重新提交或重试 | 新任务状态不再是 `FAILED` | [ ] |
| 7 | Worker 日志无异常错误 | 最近转换日志无 `ERROR`/`FATAL` 级别输出 | [ ] |
| 8 | Creo View Helper 可正常启动 | Helper 进程在转换过程中运行正常 | [ ] |
| 9 | Representation 已生成 | Representation 表中 `status` 为 `SUCCEEDED` | [ ] |
| 10 | 客户端可正常预览 | Creo View / Web 中可正常查看文档预览 | [ ] |

---

## 7. knowagent 工具对应

### 7.1 诊断类工具

#### `windchill_check_wvs_service`

```python
# 检查 WVS 服务状态
result = await windchill_check_wvs_service(
    server="windchill-server",
    port=8280
)
# 返回: {"status": "running", "version": "12.1.2.0", "uptime": "15 days"}
```

#### `windchill_query_publish_jobs`

```python
# 查询发布任务状态
result = await windchill_query_publish_jobs(
    status="FAILED",       # 可选: ALL, PENDING, QUEUED, RUNNING, FAILED, SUCCEEDED
    hours_ago=24,          # 最近 24 小时
    limit=50
)
# 返回: {"total": 5, "jobs": [{"id": "...", "name": "...", "status": "FAILED", ...}]}
```

#### `windchill_check_vault_storage`

```python
# 检查 File Vault 存储
result = await windchill_check_vault_storage(
    document_id="OR:wd:123456"
)
# 返回: {"vault": "default", "path": "/filevault/...", "exists": True, "size": "2.3 MB"}
```

### 7.2 操作类工具

#### `windchill_restart_wvs`

```python
# 重启 WVS 服务
result = await windchill_restart_wvs(
    server="windchill-server"
)
# 返回: {"status": "restarted", "pid": 12345}
```

#### `windchill_purge_stale_jobs`

```python
# 清理卡住的任务
result = await windchill_purge_stale_jobs(
    older_than_hours=48,   # 清理 48 小时前的任务
    status="PENDING"       # 仅清理 PENDING 状态
)
# 返回: {"purged": 12, "status": "completed"}
```

#### `windchill_resubmit_job`

```python
# 重新提交发布任务
result = await windchill_resubmit_job(
    job_id="<publishjob_id>",
    priority=5             # 优先级 1-10, 10 最高
)
# 返回: {"job_id": "...", "new_status": "QUEUED", "priority": 5}
```

### 7.3 配置类工具

#### `windchill_get_worker_agent_config`

```python
# 获取 Worker Agent 配置
result = await windchill_get_worker_agent_config(
    agent_name="worker01"
)
# 返回: {"config": {"wvs.url": "...", "worker.max.jobs": 2, ...}}
```

#### `windchill_update_worker_agent_config`

```python
# 更新 Worker Agent 配置
result = await windchill_update_worker_agent_config(
    agent_name="worker01",
    updates={
        "worker.max.jobs": 4,
        "helper.timeout": 600
    }
)
# 返回: {"updated_keys": ["worker.max.jobs", "helper.timeout"], "restart_required": True}
```

#### `windchill_manage_data_type_mapper`

```python
# 管理文件类型映射
result = await windchill_manage_data_type_mapper(
    action="add",          # add, update, delete, list
    extension=".stp",      # 文件扩展名
    helper_class="com.ptc.wvs.helper.StepHelper",
    mime_type="model/step"
)
# 返回: {"action": "add", "extension": ".stp", "success": True}
```

### 7.4 SQL 查询模板

以下 SQL 模板可在 knowagent 中直接使用：

```sql
-- 模板 1: 查询最近的失败发布任务
SELECT * FROM publishjob
WHERE jobstatus = 4
ORDER BY modifyStamp DESC
LIMIT 20;
```

```sql
-- 模板 2: 查询特定文档所有发布任务
SELECT * FROM publishjob
WHERE ida2a2 IN (
    SELECT ida3a5 FROM eppmrepresentationmaster
    WHERE ida2a2 = '<epm_document_id>'
)
ORDER BY createStamp DESC;
```

---

## 8. 最佳实践与注意事项

### 8.1 高峰期扩容

- 在业务高峰期（如项目交付节点）前，增加 Worker Agent 实例数量
- 建议至少部署 2 个 Worker Agent 实现负载均衡和冗余
- 可根据 CAD 文件大小和数量预估 Worker 数量：每 100 个发布任务/天配置 1 个 Worker

### 8.2 agent.ini 备份

- 每次修改 `agent.ini` 前进行备份：`cp agent.ini agent.ini.bak.$(date +%Y%m%d)`
- 将修改后的 `agent.ini` 纳入版本管理（Git/SVN）

### 8.3 日志轮转配置

- 配置 log4j 或系统 logrotate 进行日志轮转，防止日志占满磁盘
- 建议保留最近 30 天的日志，定期归档清理
- Worker 日志默认无轮转，需手动配置

### 8.4 Adapter 版本匹配

- WVS Worker Agent 版本必须与 Windchill 服务器版本匹配
- Creo View Adapter 版本必须与 Worker Agent 版本匹配
- 升级 Windchill 时同步升级 Worker Agent 和 Adapter
- 参考 CS312456 确认版本兼容性矩阵

### 8.5 网络延迟

- Worker Agent 与 WVS 之间的网络延迟应小于 10ms
- 建议 Worker Agent 部署在与 WVS 相同的局域网内
- 跨数据中心部署时需检查防火墙规则和网络带宽
- File Vault 存储路径通过网络挂载时需确认 IO 性能

### 8.6 服务账户权限

- 为 Worker Agent 创建专用服务账户（非管理员账户）
- 专用账户需要以下权限：
  - 对 `$WT_HOME/wvs/agent/` 目录的读写权限
  - 对临时目录 `temp.dir` 的读写权限
  - 对 File Vault 存储路径的读取权限
  - 作为 Windows 服务运行的权限（`Log on as a service`）
- 详细配置参考 CS292300

---

## 9. 参考资料

### 9.1 PTC CS 链接

| 编号 | 标题 | URL |
|:-----|:-----|:----|
| CS246873 | Worker Agent Fails to Register with WVS | https://www.ptc.com/en/support/article/CS246873 |
| CS259301 | Creo View Helper Unable to Start | https://www.ptc.com/en/support/article/CS259301 |
| CS267824 | File Vault Permission Issues in Publishing | https://www.ptc.com/en/support/article/CS267824 |
| CS281552 | Configuring WVSDataTypeMapper | https://www.ptc.com/en/support/article/CS281552 |
| CS292300 | Running Worker Agent as a Dedicated User | https://www.ptc.com/en/support/article/CS292300 |
| CS301847 | Publish Jobs Stuck in PENDING Status | https://www.ptc.com/en/support/article/CS301847 |
| CS312456 | Adapter Compatibility Matrix for Windchill 12.x | https://www.ptc.com/en/support/article/CS312456 |

### 9.2 内部文档

| 文档名称 | 说明 |
|:---------|:-----|
| Windchill Worker 安装配置指南 | 详见知知识库 → Windchill → Worker 安装配置 |
| Windchill 系统性能优化指南 | 详见知知识库 → Windchill → 系统性能优化 |
| Windchill OData REST API 集成文档 | 详见知知识库 → Windchill → OData API |

### 9.3 Windchill 官方文档

- Windchill Visualization Services Administration Guide
- Windchill Worker Agent Configuration Guide
- Creo View Adapter Installation and Configuration Guide

---

> **文档结束**
>
> 本文档由 knowagent 知识管理平台维护，如有更新请同步更新至知知识库。
