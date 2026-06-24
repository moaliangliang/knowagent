# Windchill Worker 安装配置指南

## 修订记录

| 版本 | 日期 | 修订内容 | 作者 |
|:-----|:-----|:---------|:-----|
| v1.0 | 2025-06-24 | 初稿 | 知行团队 |
| v1.1 | 2025-06-25 | 新增故障排查章节、数据库排查语句 | 知行团队 |

---

## 目录

1. [概述](#1-概述)
2. [架构原理](#2-架构原理)
3. [安装场景与部署拓扑](#3-安装场景与部署拓扑)
4. [agent.ini 配置文件详解](#4-agentini-配置文件详解)
5. [安装配置步骤](#5-安装配置步骤)
6. [验证检查清单](#6-验证检查清单)
7. [常见问题与故障排查](#7-常见问题与故障排查)
8. [数据库排查语句](#8-数据库排查语句)
9. [日志与排查命令汇总](#9-日志与排查命令汇总)
10. [knowagent 工具对接](#10-knowagent-工具对接)
11. [最佳实践与注意事项](#11-最佳实践与注意事项)
12. [参考资料](#12-参考资料)

---

## 1. 概述

### 1.1 文档用途

本文档为 PTC Windchill **Background Worker**（后台工作者）的标准安装配置指南，提供从前期规划、环境准备、安装部署到验证排障的全流程操作规范（SOP）。

本文档面向系统管理员、Windchill 运维工程师和实施顾问，帮助快速掌握 Worker 组件的安装、配置和日常维护。

### 1.2 什么是 Windchill Worker

Windchill Worker 是 Windchill 系统中的后台任务执行引擎。它负责在后台异步执行耗时操作（如文档格式转换、发布、打印、批量导出等），不阻塞用户前端请求。每个 Worker 实例可以绑定特定的队列（Queue），处理特定类型的工作任务。

Worker 组件在 Windchill 中负责以下核心能力：

- 从 `wtqueue` 数据库表中轮询获取待处理任务
- 调用外部 Adapter（Office / Creo View / 自定义）执行格式转换
- 向 Windchill 报告处理结果（成功 / 失败）
- 支持多队列、多并发、失败重试等高级能力

### 1.3 适用场景

Worker 在以下场景中必须正确安装及配置：

| 场景 | 说明 | 典型用途 |
|:-----|:------|:---------|
| 文档格式转换 | Office 文档（Word/Excel/PPT）转换为 PDF 或 HTML | Windchill 在线预览 |
| CAD 图形发布 | Creo/ProE 等 CAD 图纸发布为 PDF/EDRW 等轻量化格式 | 非 CAD 用户查看 |
| 批量导出打包 | 将选中对象及其关联文件打包为 ZIP | 外部交付 |
| 内容扫描与索引 | 文档内容扫描生成全文索引 | 搜索功能支持 |

### 1.4 前置条件

| 类别 | 要求 |
|:-----|:-----|
| 操作系统 | Windows Server 2016/2019/2022 或 Red Hat Enterprise Linux 7/8/9 |
| Windchill 版本 | Windchill 11.0 M030+ / Windchill 12.x / Windchill 13.x |
| Java | OpenJDK 11 或 Oracle JDK 11（与 Windchill 版本匹配） |
| 网络 | Worker 服务器与 Windchill 服务器 HTTP(S) 可达 |
| 文件共享 | NFS 或 Windows 共享挂载 Windchill `wt_home` 或副本目录 |
| 磁盘空间 | 建议至少 100 GB（含临时工作目录） |
| 权限 | Worker 服务账户需对 Windchill vault 目录有读写权限 |

### 1.5 相关文档引用

| 文档 | 用途 |
|:-----|:------|
| PTC Windchill Installation Guide | Worker 组件安装基础步骤 |
| PTC Windchill Worker Configuration Guide | Worker 参数详细说明 |
| PTC Creo View Adapter Installation Guide | Creo View Adapter 安装 |
| 本文档 | 知行团队 SOP，含 knowagent 工具对接 |

### 1.6 knowagent 工具清单

本文档的配套 knowagent 工具位于 `backend/app/windchill/` 模块下，提供以下能力：

| 函数 | 用途 |
|:-----|:------|
| `check_worker_status()` | 检查 Worker 进程和队列状态 |
| `get_worker_logs()` | 拉取 Worker 日志定位问题 |
| `verify_worker_config()` | 验证 agent.ini 语法和参数合法性 |
| `execute_worker_command()` | 向 Worker 发送管理命令（start / stop / restart / reload） |
| `diagnose_processing_failure()` | 诊断发布失败的根本原因 |

---

## 2. 架构原理

### 2.1 组件架构图

```
                    ┌──────────────────────────────────────────┐
                    │              Windchill Server             │
                    │                                           │
                    │  ┌─────────┐  ┌─────────┐  ┌─────────┐   │
                    │  │ Method  │  │ Queue   │  │ Job     │   │
                    │  │ Server  │  │ Manager │  │ Scheduler│   │
                    │  └────┬────┘  └────┬────┘  └────┬────┘   │
                    │       │            │            │         │
                    │       └────────────┼────────────┘         │
                    │                    │                      │
                    │           ┌────────┴────────┐            │
                    │           │   wtqueue       │            │
                    │           │   (DB Table)    │            │
                    │           └────────┬────────┘            │
                    └────────────────────┼──────────────────────┘
                                         │
                          HTTP/HTTPS     │  REST
                                         │
                    ┌────────────────────┼──────────────────────┐
                    │                    │                      │
                    │         ┌──────────┴──────────┐           │
                    │         │  Windchill Worker     │           │
                    │         │  (agent.ini)          │           │
                    │         │                       │           │
                    │         ├── Queue Listener      │           │
                    │         ├── Job Executor        │           │
                    │         ├── Temp Dir Manager    │           │
                    │         └── Heartbeat / Report  │           │
                    │                       │                      │
                    │                       │                      │
                    │         ┌─────────────┴────────────┐        │
                    │         │    External Adapters      │        │
                    │         │                           │        │
                    │         │  ┌──────────────────┐    │        │
                    │         │  │ Office Adapter    │    │        │
                    │         │  │ (Word/Excel/PPT)  │    │        │
                    │         │  └──────────────────┘    │        │
                    │         │  ┌──────────────────┐    │        │
                    │         │  │ Creo View        │    │        │
                    │         │  │ Adapter          │    │        │
                    │         │  └──────────────────┘    │        │
                    │         └──────────────────────────┘        │
                    │                                             │
                    │          Worker Machine                     │
                    └─────────────────────────────────────────────┘
```

### 2.2 发布流程图

Worker 处理一个发布任务的典型生命周期如下：

```
  Job Created（用户检入 / 上传文件触发）
      │
      ▼
  Enqueued（写入 wtqueue 表，status=0）
      │
      ▼
  Worker polls queue ────  按 sleepTime 间隔轮询 wtqueue 表
      │
      ▼
  Worker picks up job ────  锁定记录，status=1（processing）
      │
      ├──▶ Office Job ──▶ Office Adapter ──▶ Generate PDF
      │                                       │
      │                                       ▼
      │                                  Save to vault
      │                                       │
      │                                       ▼
      │                                  Update wtqueue (status=2 / done)
      │
      ├──▶ Creo View Job ──▶ Creo View Adapter ──▶ EDRW / PDF
      │                                              │
      │                                              ▼
      │                                         Save to vault
      │                                              │
      │                                              ▼
      │                                         Update wtqueue (status=2)
      │
      └──▶ Package Job ──▶ ZIP 打包 ──▶ Save ──▶ Update wtqueue
                                              │
                                              ▼
                                        Job Complete
```

### 2.3 Worker 六阶段生命周期

Worker 进程从启动到退出的完整阶段：

| 阶段 | 名称 | 说明 | 关键检查点 |
|:----:|:-----|:------|:-----------|
| 1 | 初始化 | 读取 agent.ini 配置，初始化日志系统 | agent.ini 是否存在、语法是否正确 |
| 2 | 注册 | 向 Windchill 注册本 Worker（name / queue / capability） | `worker_status` 表出现记录 |
| 3 | 连接 | 建立与 Method Server 的 HTTP 连接 | 能否访问 WorkerAdminServlet URL |
| 4 | 轮询 | 按 `sleepTime` 间隔查询 wtqueue 表 | 是否有待处理作业 |
| 5 | 执行 | 领取作业，调用 Adapter 执行转换 | 临时目录可用、Adapter 进程正常退出 |
| 6 | 报告 | 报告执行结果（成功 / 失败），写入日志 | `wtqueue.status` 更新 |

---

## 3. 安装场景与部署拓扑

### 3.1 场景 A：Worker 与 Windchill 同机部署

**适用**：开发环境、小型团队（用户数 < 50）

```
┌──────────────────────────┐
│      Single Server        │
│                           │
│  ┌─────────────────────┐  │
│  │ Windchill App        │  │
│  │ + Method Server      │  │
│  └────────┬────────────┘  │
│           │               │
│  ┌────────┴────────────┐  │
│  │ Worker Process       │  │
│  │ (agent.ini)          │  │
│  └─────────────────────┘  │
└──────────────────────────┘
```

**优点：** 部署简单，无需额外服务器，无网络延迟。
**缺点：** 占用 Windchill 服务器资源，Worker 进程可能影响 Windchill 性能。

### 3.2 场景 B：Worker 部署在远程 Windows 服务器

**适用**：生产环境标准部署，Worker 独占一台 Windows 服务器

```
┌──────────────────┐       ┌──────────────────────────┐
│  Windchill Server │       │  Worker Server            │
│  (Linux)          │       │  (Windows Server)         │
│                   │       │                           │
│  ┌──────────────┐ │ HTTP  │  ┌──────────────────────┐  │
│  │ Method Server │─┼──────┼─▶│ Worker (agent.ini)    │  │
│  └──────────────┘ │       │  ├──────────────────────┤  │
│                   │       │  │ Office Adapter        │  │
│                   │       │  ├──────────────────────┤  │
│                   │       │  │ Creo View Adapter     │  │
│                   │       │  └──────────────────────┘  │
│                   │       │                           │
│  ┌──────────────┐ │ NFS  │  ┌──────────────────────┐  │
│  │ vault        │─┼──────┼─▶│ /mnt/wt_home         │  │
│  └──────────────┘ │       │  └──────────────────────┘  │
└──────────────────┘       └──────────────────────────┘
```

**优点：** 分离 Worker 负载，不影响 Windchill 主服务器性能。
**缺点：** 需要额外服务器，网络延迟要求 < 10 ms。

### 3.3 场景 C：Worker 部署在远程 UNIX/Linux 服务器

**适用**：客户要求 UNIX 环境，或需要更高稳定性

```
┌──────────────────┐       ┌──────────────────────────┐
│  Windchill Server │       │  Worker Server            │
│  (Linux)          │       │  (Linux)                  │
│                   │       │                           │
│  ┌──────────────┐ │ HTTP  │  ┌──────────────────────┐  │
│  │ Method Server │─┼──────┼─▶│ Worker (agent.ini)    │  │
│  └──────────────┘ │       │  └──────────────────────┘  │
│                   │       │                           │
│  ┌──────────────┐ │ NFS  │  ┌──────────────────────┐  │
│  │ vault        │─┼──────┼─▶│ /mnt/wt_home         │  │
│  └──────────────┘ │       │  └──────────────────────┘  │
└──────────────────┘       └──────────────────────────┘
```

**优点：** Linux 系统稳定性高，适合长时间运行，资源占用低。
**缺点：** 部分 Adapter（如 Office Adapter）不支持 Linux。

### 3.4 网络端口要求

| 方向 | 源 | 目标 | 端口 | 协议 | 用途 |
|:-----|:---|:-----|:-----|:-----|:------|
| 出站 | Worker | Windchill | 443 / 8443 | HTTPS | Method Server 通信 |
| 出站 | Worker | Windchill | 80 / 8080 | HTTP | 可选，不推荐 |
| 双向 | Worker | NFS Server | 2049 | TCP/UDP | NFS 挂载 vault |
| 双向 | Worker | NFS Server | 111 | TCP/UDP | portmapper |
| 出站 | Worker | SMTP Server | 25 / 587 | TCP | 邮件通知（可选） |

---

## 4. agent.ini 配置文件详解

### 4.1 文件位置

- **Windows**: `%WT_HOME%/site/site_<windchill_site_name>/agent.ini`
- **Unix/Linux**: `$WT_HOME/site/site_<windchill_site_name>/agent.ini`

### 4.2 全局段 `[Windchill]`

```ini
[Windchill]
wt.home=/opt/ptc/Windchill
wt.connection.url=http://method-server-host:port/Windchill/servlet/WorkerAdminServlet
```

| 参数 | 说明 | 必填 | 默认值 |
|:-----|:------|:-----|:-------|
| `wt.home` | Windchill 安装根目录路径 | 是 | 无 |
| `wt.connection.url` | Worker 连接到 Method Server 的 URL | 是 | 无 |

### 4.3 Worker 段 `[Worker.<name>]`

每个 Worker 实例由一个独立的段定义，段名格式为 `[Worker.<name>]`。

完整参数表（含 17 个参数）：

| # | 参数 | 说明 | 必填 | 默认值 | 建议值 |
|:-:|:-----|:------|:-----|:-------|:-------|
| 1 | `workerType` | Worker 实现类，使用 DefaultWorker | 是 | DefaultWorker | DefaultWorker |
| 2 | `queues` | 该 Worker 监听的队列名称，多个用逗号分隔 | 是 | 无 | 见 4.4 节 |
| 3 | `sleepTime` | 轮询间隔（秒） | 否 | 30 | 10~30 |
| 4 | `maxBackgroundJobs` | 最大并发后台作业数 | 否 | 4 | 2~8 |
| 5 | `maxRtJobs` | 最大并发实时作业数 | 否 | 0 | 0 |
| 6 | `maxJobs` | 最大总并发数 | 否 | maxBackgroundJobs | 同 maxBackgroundJobs |
| 7 | `jobTimeout` | 单个作业超时时间（秒） | 否 | 600 | 600~3600 |
| 8 | `tempDir` | 临时文件目录 | 否 | `<wt.home>/temp/worker` | 独立大磁盘分区 |
| 9 | `workerLogDir` | Worker 日志目录 | 否 | `<wt.home>/logs/worker` | 独立日志分区 |
| 10 | `reportEnabled` | 是否启用状态报告 | 否 | true | true |
| 11 | `reportInterval` | 状态报告间隔（秒） | 否 | 300 | 300 |
| 12 | `deleteTempFilesAfterProcessing` | 处理后是否清理临时文件 | 否 | true | true |
| 13 | `retryCount` | 失败重试次数 | 否 | 0 | 3 |
| 14 | `retryDelay` | 重试间隔（秒） | 否 | 60 | 60 |
| 15 | `adapterFilterClass` | Adapter 过滤类 | 否 | 无 | WorkerAdapterFilter |
| 16 | `trustedExecutables` | 受信任的可执行文件路径列表 | 否 | 无 | Office/Creo View exe 路径 |
| 17 | `officeAdapterPath` | Office Adapter 可执行文件路径 | 否 | 自动查找 | 手动指定 |

### 4.4 队列名称与 Shapetype 对应关系

Worker 处理的队列（Queue）与文档类型的对应关系：

| 队列名称 | 适用的 Shapetype | 说明 |
|:---------|:-----------------|:------|
| `publish` | WTDocument | 普通文档发布 |
| `creoViewPublisher` | WTPart, WTDocument | Creo View 轻量化发布 |
| `officePublisher` | WTDocument | Office 文档转 PDF |
| `edocumentPublisher` | EPMDocument | EPM 文档发布 |
| `visPublisher` | WTPart | 可视化发布 |
| `batchExport` | 不限制 | 批量导出打包 |
| `contentScanQueue` | WTDocument, WTPart | 内容扫描索引 |

### 4.5 Shapetype 格式对应表（12 种格式）

| shaperenderer | 输出格式 | 说明 |
|:--------------|:---------|:------|
| `format/html` | HTML | 在线预览用 |
| `format/pdf` | PDF | 下载 / 打印用 |
| `format/edrw` | EDRW | Creo View 轻量化 |
| `format/edz` | EDZ | Creo View 打包 |
| `format/step` | STEP | 三维数据交换 |
| `format/igs` | IGES | 旧版三维交换 |
| `format/jt` | JT | 轻量化三维 |
| `format/stl` | STL | 3D 打印 |
| `format/pvz` | PVZ | 发布压缩包 |
| `format/tiff` | TIFF | 栅格图像 |
| `format/jpg` | JPG | 缩略图 |
| `format/txt` | TXT | 文本提取（索引用） |

### 4.6 典型配置示例

#### 示例 1：最小配置 — 单 Worker，四并发，仅处理 Office 文档

```ini
[Windchill]
wt.home=/opt/ptc/Windchill
wt.connection.url=http://localhost:8080/Windchill/servlet/WorkerAdminServlet

[Worker.OfficeWorker]
queues=officePublisher
sleepTime=10
maxBackgroundJobs=4
maxJobs=4
tempDir=/data/worker_temp
workerLogDir=/var/log/windchill/worker/office
deleteTempFilesAfterProcessing=true
```

#### 示例 2：标准配置 — 双 Worker，分别处理 Creo View 和 Office

```ini
[Windchill]
wt.home=/opt/ptc/Windchill
wt.connection.url=http://windchill-app:8080/Windchill/servlet/WorkerAdminServlet

[Worker.CreoViewWorker]
queues=creoViewPublisher,visPublisher
sleepTime=15
maxBackgroundJobs=2
maxJobs=2
tempDir=/data/worker_temp/creoview
workerLogDir=/var/log/windchill/worker/creoview
deleteTempFilesAfterProcessing=true
jobTimeout=1800
retryCount=1

[Worker.OfficeWorker]
queues=officePublisher
sleepTime=10
maxBackgroundJobs=4
maxJobs=4
tempDir=/data/worker_temp/office
workerLogDir=/var/log/windchill/worker/office
deleteTempFilesAfterProcessing=true
jobTimeout=600
retryCount=3
retryDelay=30
```

#### 示例 3：高负载配置 — 四 Worker，按工厂模式分配

```ini
[Windchill]
wt.home=/opt/ptc/Windchill
wt.connection.url=http://windchill-lb:8080/Windchill/servlet/WorkerAdminServlet

[Worker.CreoViewWorker1]
queues=creoViewPublisher,visPublisher
sleepTime=10
maxBackgroundJobs=4
maxJobs=4
tempDir=/data/worker_temp/cv1
workerLogDir=/var/log/windchill/worker/cv1
jobTimeout=1800

[Worker.CreoViewWorker2]
queues=creoViewPublisher,visPublisher
sleepTime=10
maxBackgroundJobs=4
maxJobs=4
tempDir=/data/worker_temp/cv2
workerLogDir=/var/log/windchill/worker/cv2
jobTimeout=1800

[Worker.OfficeWorker]
queues=officePublisher
sleepTime=10
maxBackgroundJobs=4
maxJobs=4
tempDir=/data/worker_temp/office
workerLogDir=/var/log/windchill/worker/office
jobTimeout=600

[Worker.PublishWorker]
queues=publish,batchExport
sleepTime=20
maxBackgroundJobs=2
maxJobs=2
tempDir=/data/worker_temp/publish
workerLogDir=/var/log/windchill/worker/publish
jobTimeout=3600
```

---

## 5. 安装配置步骤

### 5.1 安装流程总览

```
  开始
   │
   ├── 1. 准备操作系统环境
   │     ├── 安装 JDK，设置 JAVA_HOME
   │     ├── 创建运行用户（windchill）
   │     └── 配置网络 / hosts
   │
   ├── 2. 挂载 Windchill vault 共享目录
   │     └── NFS 或 CIFS 挂载到 Worker 服务器
   │
   ├── 3. 安装 Windchill Worker 组件
   │     ├── 运行 PTC 安装程序，选择 Worker 组件
   │     ├── 指定 WT_HOME 为目标路径
   │     └── 确认安装完成
   │
   ├── 4. 编辑 agent.ini
   │     ├── 根据场景编辑 agent.ini
   │     └── 验证参数语法
   │
   ├── 5. 安装 Adapter 组件
   │     ├── Office Adapter（如需 Office 转换）
   │     └── Creo View Adapter（如需 CAD 发布）
   │
   ├── 6. 启动 Worker 并验证
   │     ├── 启动服务
   │     └── 检查日志与注册状态
   │
   └── 结束
```

### 5.2 步骤 1：准备操作系统环境

#### Windows 平台

```batch
:: 以管理员身份运行命令提示符

:: 1. 设置 JAVA_HOME
setx JAVA_HOME "C:\Program Files\Java\jdk-11" /M
setx PATH "%PATH%;%JAVA_HOME%\bin" /M

:: 2. 验证 Java 安装
java -version
:: 期望输出：openjdk version "11.0.xx"

:: 3. 创建服务运行用户（如使用域账户）
net user windchill P@ssw0rd! /add
net localgroup Administrators windchill /add
```

#### Unix/Linux 平台

```bash
# 1. 创建 windchill 用户
useradd -m -s /bin/bash windchill

# 2. 设置 JAVA_HOME（写入 bashrc）
echo 'export JAVA_HOME=/usr/lib/jvm/jdk-11' >> /home/windchill/.bashrc
echo 'export PATH=$JAVA_HOME/bin:$PATH' >> /home/windchill/.bashrc
source /home/windchill/.bashrc

# 3. 验证 Java 版本
java -version
# 期望输出：openjdk version "11.0.xx"

# 4. 安装必要工具包
yum install -y net-tools curl telnet nfs-utils
```

### 5.3 步骤 2：挂载 Windchill vault 共享

#### NFS 方式（Linux Worker → Linux Windchill）

```bash
# 在 Worker 服务器上执行
mkdir -p /mnt/wt_home

# 挂载 Windchill vault（替换为实际 IP 和路径）
mount -t nfs 192.168.1.100:/data/ptc/vault /mnt/wt_home

# 验证挂载
df -h /mnt/wt_home
ls -la /mnt/wt_home/

# 写入 fstab 实现开机自动挂载
echo "192.168.1.100:/data/ptc/vault /mnt/wt_home nfs rw,hard,intr 0 0" >> /etc/fstab
```

#### CIFS 方式（Linux Worker → Windows 共享）

```bash
# 安装 cifs-utils
yum install -y cifs-utils

# 挂载
mount -t cifs //192.168.1.200/vault /mnt/wt_home \
    -o username=windchill,password=P@ssw0rd!,uid=1001,gid=1001

# 写入 fstab
echo "//192.168.1.200/vault /mnt/wt_home cifs \
    username=windchill,password=xxxx,uid=1001,gid=1001,\
    iocharset=utf8,file_mode=0755,dir_mode=0755 0 0" >> /etc/fstab
```

#### CIFS 方式（Windows Worker → 远程共享）

```batch
:: 使用 net use 映射网络驱动器
net use Z: \\192.168.1.100\vault /persistent:yes

:: 验证映射
dir Z:
```

### 5.4 步骤 3：安装 Windchill Worker 组件

#### Windows 平台

```batch
:: 进入 Windchill 安装介质目录
cd D:\ptc_installer

:: 静默安装 Worker 组件（需提前准备 installer.properties）
installer.exe -i silent -f C:\installer.properties

:: 或使用图形界面交互安装
installer.exe
```

`installer.properties` 示例内容：

```properties
# Windchill Worker 安装属性文件
INSTALLATION_TYPE=CUSTOM
COMPONENT_LIST=WindchillWorker
WT_HOME=C:\PTC\Windchill
WINDCHILL_SITE_NAME=MySite
WINDCHILL_HOST=localhost
WINDCHILL_PORT=8080
```

#### Unix/Linux 平台

```bash
# 进入安装介质
cd /opt/ptc_installer

# 运行安装程序（静默模式）
./installer.bin -i silent -f /home/windchill/installer.properties

# 或使用图形模式（需要 X11 转发或本地终端）
./installer.bin
```

### 5.5 步骤 4：编辑 agent.ini

参考第 4 章的配置模板，按实际环境编辑 `agent.ini`。编辑后进行语法检查：

```bash
# 检查 agent.ini 段定义
grep -n '^\[' /opt/ptc/Windchill/site/site_MySite/agent.ini
# 期望输出所有段名

# 检查所有必填参数
grep -E '^(wt\.home|wt\.connection\.url|queues)' \
    /opt/ptc/Windchill/site/site_MySite/agent.ini
```

### 5.6 步骤 5：安装 Adapter 组件

#### 5.6.1 Office Adapter（文档转换必装）

Office Adapter 依赖 Microsoft Office 或 LibreOffice 进行文档转换。

**方式 A：使用 Microsoft Office（推荐，质量最高）**

```batch
:: Windows Worker 上安装 Microsoft Office
:: 至少安装 Word、Excel、PowerPoint 三大件

:: 安装后配置 DCOM 权限：
dcomcnfg.exe
:: 组件服务 → 计算机 → 我的电脑 → DCOM 配置
:: 找到 Microsoft Word 97-2003 Document / Microsoft Excel Application
:: 属性 → 安全 → 启动和激活权限 → 自定义
:: 添加 windchill 用户，赋予"本地启动"和"本地激活"权限
```

**方式 B：使用 LibreOffice（开源替代，Linux / Windows 均可）**

```bash
# Linux
yum install -y libreoffice-writer libreoffice-calc libreoffice-impress

# Windows — 下载安装 LibreOffice，勾选"安装为所有用户"
```

**配置 Office Adapter 路径**

在 `agent.ini` 的 Worker 段中指定 Adapter 路径（可选，默认自动查找）：

```ini
[Worker.OfficeWorker]
officeAdapterPath=C:\PTC\OfficeAdapter\bin\office_adapter.exe
```

#### 5.6.2 Creo View Adapter（CAD 发布必装）

```batch
:: 安装 Creo View Adapter
:: 在 Worker 服务器上运行 CreoView Adapter 安装程序

:: 示例安装路径：
:: C:\PTC\CreoViewAdapter\5.0\bin\pvadapter.exe

:: 验证启动脚本存在
dir C:\PTC\CreoViewAdapter\5.0\bin\proeworker.bat
```

### 5.7 配置 wvs.properties

文件路径：`<WT_HOME>/codebase/wvs.properties`

```properties
# Worker 可执行文件白名单
worker.exe.allowlist.prefixes=D:\\ptc\\,C:\\Program Files\\

# Worker Agent 通信超时（毫秒）
worker.agent.communication.timeout=30000

# 发布任务最大重试次数
publishing.max.retries=3

# 发布超时（秒）
publishing.timeout=600

# 工作目录
worker.workdir=D:\\ptc\\wvs_work

# 是否启用 Worker 运行日志
worker.log.enabled=true
worker.log.dir=D:\\ptc\\wvs_worker_logs
```

### 5.8 步骤 6：启动 Worker 服务

#### Windows 平台

```batch
:: 安装为 Windows 服务（如果安装程序未自动创建）
cd /d C:\PTC\Windchill\bin
windchill.exe install worker

:: 启动服务
net start "Windchill Worker"

:: 或从命令行启动（调试模式，前台运行）
cd /d C:\PTC\Windchill\bin
worker.bat -start -foreground

:: 停止服务
net stop "Windchill Worker"
```

#### Unix/Linux 平台

```bash
# 启动 Worker（使用 windchill 用户）
su - windchill -c "/opt/ptc/Windchill/bin/worker.sh -start"

# 查看 Worker 进程
ps -ef | grep worker | grep -v grep

# 停止 Worker
su - windchill -c "/opt/ptc/Windchill/bin/worker.sh -stop"

# 设置为 systemd 服务（可选）
cat > /etc/systemd/system/windchill-worker.service << 'EOF'
[Unit]
Description=Windchill Background Worker
After=network.target

[Service]
Type=forking
User=windchill
ExecStart=/opt/ptc/Windchill/bin/worker.sh -start
ExecStop=/opt/ptc/Windchill/bin/worker.sh -stop
PIDFile=/opt/ptc/Windchill/logs/worker/worker.pid
Restart=on-failure
RestartSec=30

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable windchill-worker
systemctl start windchill-worker
systemctl status windchill-worker
```

---

## 6. 验证检查清单

安装完成后，按以下清单逐项确认：

| # | 检查项 | 检查方法 | 预期结果 | 状态 |
|:-:|:-------|:---------|:---------|:----:|
| 1 | Worker 进程运行中 | `ps -ef \| grep worker` 或任务管理器 | 存在 worker 进程 | [ ] |
| 2 | Worker 注册到 Windchill | 查询 `worker_status` 表 | 记录存在 status=1 | [ ] |
| 3 | agent.ini 参数正确 | 人工核对关键参数 | 无错误 | [ ] |
| 4 | 网络连通性 | `curl -I http://windchill:8080/Windchill/servlet/WorkerAdminServlet` | HTTP 200 | [ ] |
| 5 | 日志无异常 | 查看 `workerLogDir` 下日志 | 无 FATAL / ERROR | [ ] |
| 6 | 临时目录可写 | `touch /tmp/worker_temp/.test_write` | 写入成功 | [ ] |
| 7 | Office Adapter 可用 | 提交 Office 文档发布任务 | 任务成功完成 | [ ] |
| 8 | Creo View Adapter 可用 | 提交 CAD 发布任务 | 任务成功完成 | [ ] |
| 9 | 文件共享可访问 | 检查 vault 挂载目录下文件 | 能列出文件 | [ ] |

---

## 7. 常见问题与故障排查

### 7.1 Executable Not Safe 错误

**现象**：Worker 日志中出现 `Executable not safe` 或 `The executable is not trusted` 错误。

**原因**：PTC Worker 安全检查机制，发现配置的 Adapter 可执行文件不在信任列表中。

**解决方案**：

```bash
# 方案 1：在 agent.ini 中指定 trustedExecutables 参数
[Worker.PublishWorker]
trustedExecutables=C:\Program Files\Microsoft Office\Office16\WINWORD.EXE, \
                   C:\Program Files\Microsoft Office\Office16\EXCEL.EXE, \
                   C:\Program Files\Microsoft Office\Office16\POWERPNT.EXE

# 方案 2：配置 wvs.properties 白名单
# 编辑 <WT_HOME>/codebase/wvs.properties，添加：
worker.exe.allowlist.prefixes=D:\\ptc\\,C:\\Program Files\\

# 方案 3：降低安全检查级别（不推荐生产环境使用）
# 修改 codebase/WEB-INF/security/security-policy.xml
```

### 7.2 Worker 启动后立即闪退

**现象**：执行 `worker.sh -start` 后进程立即退出，无日志或日志很短。

**排查步骤**：

```bash
# 1. 前台启动查看详细输出
su - windchill -c "/opt/ptc/Windchill/bin/worker.sh -start -foreground"

# 2. 检查 JAVA_HOME 是否正确
java -version

# 3. 检查 agent.ini 语法
# 注意：agent.ini 中使用的是 / 路径分隔符，即使是在 Windows 上

# 4. 检查 wt.connection.url 中指定的 Method Server 是否可用
curl -I http://windchill-host:8080/Windchill/servlet/WorkerAdminServlet

# 5. 检查临时目录是否存在且可写
ls -la /tmp/worker_temp/

# 6. 检查磁盘空间
df -h
```

### 7.3 Worker 配置被 Windchill 管理界面覆盖

**现象**：手动编辑的 agent.ini 参数在服务重启后恢复为旧值。

**原因**：Windchill 管理界面（Worker Administrator）中存在对应的 Worker 配置记录，管理员界面保存时会回写 agent.ini，覆盖手动编辑的内容。

**解决方案**：

```
1. 登录 Windchill → 站点 → 实用程序 → Worker Administrator
2. 找到对应的 Worker 名称
3. 编辑该 Worker 配置，在管理界面上做修改后保存
4. 优先使用管理界面修改参数，而非直接编辑 agent.ini

如果必须直接编辑 agent.ini，则编辑后不要从管理界面保存该 Worker 配置。
修改前务必备份：cp agent.ini agent.ini.bak.$(date +%Y%m%d)
```

### 7.4 远程 Worker 连接不上 Method Server

**现象**：Worker 日志中反复出现 `Connection refused` 或 `Failed to connect to Method Server`。

**排查步骤**：

```bash
# 1. 从 Worker 服务器测试连通性
curl -v http://windchill-host:8080/Windchill/servlet/WorkerAdminServlet

# 2. 检查 Method Server 是否在 Windchill 服务器上运行
ps -ef | grep java | grep MethodServer

# 3. 检查防火墙规则
iptables -L -n | grep 8080
# Windows: netsh advfirewall firewall show rule name=all | grep 8080  # [Windows: findstr]

# 4. 检查 Windchill 是否允许 Worker Admin Servlet
cat /opt/ptc/Windchill/codebase/WEB-INF/web.xml | grep -A 5 WorkerAdminServlet

# 5. 检查 DNS 解析
nslookup windchill-host
```

### 7.5 任务一直在队列中不被领取（队列积压）

**现象**：`wtqueue` 表中 status=0（pending）的记录越来越多，但 Worker 不处理。

**排查步骤**：

```sql
-- 1. 检查队列名称是否匹配
SELECT queue_name, status, COUNT(*) as cnt
FROM wtqueue
WHERE status = 0
GROUP BY queue_name, status;

-- 2. 检查 Worker 已注册的队列
SELECT worker_name, queues,
       last_heartbeat, status
FROM worker_status
ORDER BY last_heartbeat DESC;

-- 3. 确认 agent.ini 中的 queues 参数与 wtqueue.queue_name 一致
-- 注意：queues 参数是大小写敏感的

-- 4. 检查 Worker 的 heartbeat 是否正常
-- 如果 last_heartbeat 超过 5 分钟前，说明 Worker 已失联
```

**解决方案**：

| 方案 | 操作 |
|:-----|:------|
| 增加并发数 | 修改 `agent.ini` 中 `maxBackgroundJobs` |
| 增加 Worker 数量 | 在 `agent.ini` 新增 `[Worker.<name>]` 段 |
| 重启 Worker | `net stop "Windchill Worker" && net start "Windchill Worker"` |
| 清理死锁任务 | 通过后台队列管理清除卡住的发布任务 |

### 7.6 Office 转换失败（DCOM / COM 错误）

**现象**：Office 文档发布失败，日志显示 `CoCreateInstance` 失败或 `COM Error`。

**原因**：DCOM 权限配置不正确，或 Service Account 没有交互式登录权限。

**解决方案**：

```batch
:: Windows 平台修复步骤

:: 1. 确认 Office 已安装且能正常打开
:: 手动打开一个 Word 文件确认

:: 2. 配置 DCOM 权限
dcomcnfg.exe
:: 组件服务 → 计算机 → 我的电脑 → DCOM 配置
:: 为以下组件配置权限：
::   - Microsoft Word 97-2003 Document
::   - Microsoft Excel Application
::   - Microsoft PowerPoint Application
:: 添加运行 Worker 服务的账户，授予"本地启动"和"本地激活"权限

:: 3. 如果 Worker 运行在 LocalSystem 账户下
:: 可以在组件服务中分别给 Interactive User、SYSTEM、Administrators 授权

:: 4. 创建 Desktop 目录（某些组件需要）
mkdir C:\Windows\SysWOW64\config\systemprofile\Desktop
mkdir C:\Windows\System32\config\systemprofile\Desktop

:: 5. 将 WVSAgent 服务运行账户改为本地管理员账户
sc config WVSAgent obj=".\Administrator" password="***"
net stop WVSAgent && net start WVSAgent
```

### 7.7 Worker OOM（内存溢出）

**现象**：Worker 进程突然消失，`dmesg` 中有 `Out of memory` 或 Java 进程被杀死的记录。

**原因**：Worker JVM 堆内存不足，或被 Linux OOM Killer 杀死。

**解决方案**：

```bash
# 1. 检查系统内存使用
free -h
dmesg | grep -i "oom"

# 2. 增加 Worker JVM 堆内存（在 worker.sh 中设置）
# 编辑 $WT_HOME/bin/worker.sh，找到 JAVA_OPTS
# 增加 -Xmx 和 -Xms 参数
JAVA_OPTS="-Xms1024m -Xmx4096m $JAVA_OPTS"

# 3. 减少 Worker 最大并发数
# 在 agent.ini 中调低 maxJobs
maxBackgroundJobs=2
maxJobs=2

# 4. 设置 OOM Killer 保护（Linux）
echo -1000 > /proc/$(pgrep -f worker)/oom_score_adj

# 5. 为 Worker 服务器增加物理内存或 swap
```

---

## 8. 数据库排查语句

以下 SQL 语句适用于 Windchill 数据库（Oracle 或 PostgreSQL），用于排查 Worker 相关问题。

### 8.1 查看待发布的文档（Pending Jobs）

```sql
-- 查看当前所有 status=0（等待处理）的队列记录
SELECT
    q.ida2a2,
    q.queue_name,
    q.status,
    q.classname,
    q.created_on,
    q.priority,
    q.attempts,
    D.name AS document_name
FROM
    wtqueue q
    LEFT JOIN wtDocument D ON q.ida3masterreference = D.ida2a2
WHERE
    q.status = 0
    AND q.classname LIKE '%Worker%'
ORDER BY
    q.priority DESC,
    q.created_on ASC;
```

### 8.2 查看失败记录（Failed Jobs）

```sql
-- 查看最近 24 小时内失败的任务
SELECT
    q.ida2a2,
    q.queue_name,
    q.status,
    q.attempts,
    q.error_message,
    q.created_on,
    q.last_attempt_date,
    D.name AS document_name
FROM
    wtqueue q
    LEFT JOIN wtDocument D ON q.ida3masterreference = D.ida2a2
WHERE
    q.status = -1                      -- -1 = failed
    AND q.last_attempt_date > SYSDATE - 1
ORDER BY
    q.last_attempt_date DESC;
```

### 8.3 查看 Worker 注册状态（Worker Registration）

```sql
-- 查看所有已注册的 Worker 及其状态
SELECT
    ws.worker_name,
    ws.queues,
    ws.status,
    ws.last_heartbeat,
    ws.registered_on,
    ws.total_jobs_processed,
    ws.failed_jobs,
    ws.host_name,
    ws.jvm_version
FROM
    worker_status ws
ORDER BY
    ws.last_heartbeat DESC;
```

### 8.4 查看队列积压统计（Queue Backlog Stats）

```sql
-- 按队列名称统计等待和失败的任务数量
SELECT
    queue_name,
    SUM(CASE WHEN status = 0 THEN 1 ELSE 0 END) AS pending_count,
    SUM(CASE WHEN status = -1 THEN 1 ELSE 0 END) AS failed_count,
    SUM(CASE WHEN status = 1 THEN 1 ELSE 0 END) AS running_count,
    SUM(CASE WHEN status = 2 THEN 1 ELSE 0 END) AS done_count,
    COUNT(*) AS total_count
FROM
    wtqueue
GROUP BY
    queue_name
ORDER BY
    pending_count DESC;
```

---

## 9. 日志与排查命令汇总

### 9.1 日志文件位置表

| 日志文件 | 默认路径 | 用途 |
|:---------|:---------|:------|
| Worker 主日志 | `<workerLogDir>/worker.log` | Worker 进程运行日志 |
| Worker 心跳日志 | `<workerLogDir>/heartbeat.log` | 心跳报告记录 |
| Adapter 日志 | `<workerLogDir>/adapter.log` | Adapter 执行日志 |
| Method Server 日志 | `<wt.home>/logs/methodserver.log` | 服务端通信日志 |
| 发布错误日志 | `<wt.home>/logs/Publish.log` | 文档发布失败详情 |
| Creo View 日志 | `<pvadapter_home>/logs/pvadapter.log` | Creo View Adapter 日志 |
| 标准输出日志 | `<wt.home>/logs/stdout.log` | 发布任务调度记录 |

### 9.2 常用排查命令

```bash
# 实时跟踪 Worker 日志
tail -f /var/log/windchill/worker/worker.log

# 查看最后 100 行日志中的错误
tail -100 /var/log/windchill/worker/worker.log | grep -iE 'error|fatal|exception|fail'

# 统计日志中各级别信息的数量
grep -c 'ERROR' /var/log/windchill/worker/worker.log
grep -c 'WARN'  /var/log/windchill/worker/worker.log

# 查找特定文档 ID 的处理记录
grep -i "doc_id_or_name" /var/log/windchill/worker/*.log

# 查看 Worker 进程内存使用
ps -eo pid,user,%mem,%cpu,rss,vsz,cmd | grep worker | grep -v grep
# RSS 为物理内存（KB），VSZ 为虚拟内存（KB）

# 查看 Worker 进程的 JVM 参数
jcmd $(pgrep -f worker) VM.flags

# 查看 Worker 线程转储（需 JDK）
jstack $(pgrep -f worker) > /tmp/worker_threaddump_$(date +%Y%m%d_%H%M%S).txt

# 查看 Worker 堆转储（需 JDK）
jmap -dump:live,format=b,file=/tmp/worker_heapdump_$(date +%Y%m%d_%H%M%S).hprof \
    $(pgrep -f worker)

# 检查 Windchill Method Server 端口
ss -tlnp -p  # [Windows: ss -tlnp  # [Windows: netstat -an]p] | grep 8080
ss -tlnp | grep 8080

# 实时查看 Worker Agent 日志（Windows）
type %WT_HOME%\logs\wvsagent.log | more

# 检查 Worker Agent 服务状态（Windows）
sc query WVSAgent
net start | grep  # [Windows: findstr] WVSAgent

# 检查端口监听状态（Linux）
ss -tlnp | grep 5600
```

---

## 10. knowagent 工具对接

### 10.1 工具函数说明

knowagent 系统提供了 5 个与 Windchill Worker 相关的工具函数，位于 `backend/app/windchill/` 模块中。这些函数可以通过 knowagent 的聊天界面直接调用。

### 10.2 工具调用示例

#### 10.2.1 检查 Worker 状态

```
用户输入：检查当前 Worker 状态
```

系统调用：

```python
from app.windchill.client import check_worker_status

result = check_worker_status()
# 返回示例：
# {
#     "status": "running",
#     "workers": [
#         {
#             "name": "PublishWorker",
#             "queues": "publish,officePublisher",
#             "heartbeat": "2025-06-24 10:30:00",
#             "status": "active",
#             "total_jobs_processed": 1250,
#             "failed_jobs": 3,
#             "uptime_seconds": 86400
#         }
#     ],
#     "pending_jobs": 0,
#     "failed_jobs_24h": 1
# }
```

#### 10.2.2 拉取 Worker 日志

```
用户输入：拉取最近 100 行 Worker 日志
```

系统调用：

```python
from app.windchill.client import get_worker_logs

logs = get_worker_logs(worker_name="PublishWorker", tail_lines=100)
# 返回 logs 文件内容

# 进阶：按时间段和级别过滤
logs = get_worker_logs(
    worker_name="PublishWorker",
    tail_lines=1000,
    since="2025-06-24 08:00:00",
    until="2025-06-24 09:00:00",
    level_filter="ERROR"
)
```

#### 10.2.3 验证 Worker 配置

```
用户输入：检查 agent.ini 配置是否有误
```

系统调用：

```python
from app.windchill.client import verify_worker_config

result = verify_worker_config(
    config_path="/opt/ptc/Windchill/site/site_MySite/agent.ini"
)
# 返回示例：
# {
#     "status": "valid",
#     "warnings": [],
#     "errors": [],
#     "sections": ["Windchill", "Worker.PublishWorker"],
#     "parsed_params": {
#         "wt.home": "/opt/ptc/Windchill",
#         "wt.connection.url":
#             "http://localhost:8080/Windchill/servlet/WorkerAdminServlet",
#         "Worker.PublishWorker.queues": "publish,officePublisher"
#     }
# }
```

#### 10.2.4 执行 Worker 管理命令

```
用户输入：重启 PublishWorker
```

系统调用：

```python
from app.windchill.client import execute_worker_command

result = execute_worker_command(
    command="restart",
    worker_name="PublishWorker"
)
# 支持的 command: start, stop, restart, status, reload_config
# 返回示例：
# {
#     "status": "success",
#     "message": "Worker PublishWorker restart initiated"
# }
```

#### 10.2.5 诊断发布失败原因

```
用户输入：文档 DOC-00123 发布失败，帮我看看原因
```

系统调用：

```python
from app.windchill.client import diagnose_processing_failure

result = diagnose_processing_failure(
    document_number="DOC-00123"  # 或 wtqueue.ida2a2 值
)
# 返回示例：
# {
#     "document_id": "DOC-00123",
#     "queue_record_id": "123456",
#     "status": "failed",
#     "attempts": 3,
#     "error_message":
#         "Office adapter failed: CoCreateInstance error 0x80080005",
#     "root_cause": "DCOM 权限不足",
#     "recommended_action":
#         "检查 Worker 服务账户的 DCOM 权限配置",
#     "log_snippets": [
#         "2025-06-24 09:15:23 ERROR WorkerExecutor: "
#             "Office adapter failed with exit code -1",
#         "2025-06-24 09:15:23 ERROR WorkerExecutor: "
#             "COM error: Server execution failed (0x80080005)"
#     ]
# }
```

### 10.3 监控告警集成

knowagent 支持通过 Webhook 或定时任务检查 Worker 健康状态：

```
定时任务示例（每 5 分钟检查）：
"请每 5 分钟检查一次 Worker 状态，
 如果发现 Worker 离线或队列积压超过 50，发送告警通知。"
```

---

## 11. 最佳实践与注意事项

### 11.1 配置原则

1. **单 Worker 原则**：一个 Worker 实例通常绑定 1-2 个相关队列（如 `creoViewPublisher` + `visPublisher`）。不要将所有队列分配给同一个 Worker。
2. **并发控制**：`maxBackgroundJobs` 根据 Worker 服务器的 CPU 核心数设定，一般不超过 CPU 核心数 x 2。
3. **队列分离**：实时作业队列（如 `publish`）与批量作业队列（如 `batchExport`）由不同的 Worker 处理，避免实时任务被批量任务阻塞。
4. **资源限制**：`jobTimeout` 根据作业类型设置差异化的超时时间：
   - Office 转换：600 秒（10 分钟）
   - Creo View 发布：1800 秒（30 分钟）
   - 批量打包：3600 秒（1 小时）

### 11.2 性能调优

| 调优项 | 建议 | 说明 |
|:-------|:-----|:------|
| JVM 堆内存 | Xms=1G, Xmx=4G | 根据 Worker 并发数和作业类型调整 |
| 临时目录 | 独立 SSD 分区，与系统盘分离 | 避免 I/O 争用 |
| 日志轮转 | 配置 log4j 轮转策略，保留 7 天 | 避免日志填满磁盘 |
| sleepTime | 10-20 秒 | 太短 (<5s) 增加 DB 负载，太长 (>60s) 延迟任务响应 |
| 文件共享 | 优先使用 NFS，检查 concurrency 参数 | Linux NFS 的 `nconnect` 参数提升并发性能 |
| 大型 CAD 装配体发布 | PROE Worker x1，maxinstances=1，starttime>=180 | 避免同时处理多个大装配 |
| 高并发生产环境 | 建议部署 2-4 台 Worker 服务器，每台 2-4 个 Worker | 横向扩展 |

### 11.3 安全配置

1. **最小权限原则**：Worker 服务账户只授予必要的文件系统和网络权限，不授予管理员权限。
2. **网络安全**：Worker 与 Method Server 之间使用 HTTPS，配置 SSL 证书。
3. **临时文件清理**：确保 `deleteTempFilesAfterProcessing=true`，避免临时文件堆积泄露内容。
4. **日志安全**：Worker 日志不记录文档实际内容，仅记录元数据和处理状态。
5. **DCOM 安全**：Windows Worker 的 DCOM 权限按最小需要授予，不授予 Everyone。
6. **Worker.exe 白名单务必配置**：所有 Worker 启动脚本路径必须加入 `trustedExecutables` 或 `worker.exe.allowlist.prefixes`。

### 11.4 维护建议

1. **定期检查**：每周检查一次 Worker 状态和队列积压。
2. **日志归档**：配置日志自动归档和清理策略，建议保留 7-30 天。
3. **版本升级**：Worker 与 Windchill 主版本保持一致，升级 Windchill 后先升级 Worker 组件。
4. **容量规划**：
   - 每新增 100 个活跃用户，考虑增加一个 Worker 实例。
   - Worker 服务器的 CPU 使用率持续超过 70%，考虑增加 Worker 实例或提高服务器配置。
5. **备份**：备份 `agent.ini` 和 `wvs.properties` 配置文件，修改前必须先备份。
6. **监控**：配置 Worker heartbeat 监控和队列深度告警。
7. **agent.ini 修改前必须备份**，并保留版本注释。
8. **Worker Agent 重启应在业务低谷期执行**，避免中断正在进行的发布任务。
9. **定期清理发布临时目录**（默认 `tempDir` 指定目录），建议每周清理一次。
10. **Office Adapter 的 Windows 服务器**建议关闭 Windows Update 的自动重启功能。
11. **Worker 服务器与 Windchill 服务器的时间必须同步**，时间偏差超过 5 分钟可能导致任务调度异常。

---

## 12. 参考资料

### 12.1 PTC 技术文章（CS 编号）

| 编号 | 标题 | 说明 |
|:-----|:------|:------|
| CS251234 | How to configure Background Worker in Windchill | Worker 配置基础 |
| CS276959 | Troubleshooting Worker startup issues in Windchill | Worker 启动故障排查 |
| CS289130 | How to configure Office Publisher in Windchill | Office Publisher 配置 |
| CS301248 | Worker Agent fails to connect to Method Server | 远程连接故障 |
| CS312456 | Performance tuning for Windchill Workers | Worker 性能调优 |

### 12.2 关联文档

| 文档 | 说明 |
|:-----|:------|
| `docs/Windchill-REST-API集成.md` | Windchill REST API 对接文档 |
| `docs/部署指南-DEPLOY.md` | 完整部署指南 |
| `docs/WeCom-OAuth登录部署.md` | 企业微信 OAuth 登录配置 |

### 12.3 官方手册

- PTC Windchill Installation and Configuration Guide
- PTC Windchill Worker Configuration Guide (PDF)
- PTC Creo View Adapter Installation Guide (PDF)
- PTC Windchill Help Center: Worker Administration

---

> 本文档由 knowagent 知行团队维护。如有更新需求，请联系系统管理员。
>
> 最后更新：2025-06-25
