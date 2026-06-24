# Windchill Workgroup Manager 排查指南

| 文档信息 | 内容 |
|---|---|
| 文档编号 | PISX-SOP-SYS-012 |
| 版本 | A2 |
| 分类 | 系统运维 -- Windchill CAD 集成 |
| 适用对象 | Windchill 系统管理员、IT 支持工程师、CAD 管理员 |
| 最后更新 | 2026-06-24 |

---

## 1. 概述

本文档提供 Windchill Workgroup Manager（WWGM）在连接 CAD 客户端与 Windchill 服务端过程中出现的常见问题的系统化排查方法。

### 1.1 文档用途

- 指导运维人员快速诊断 WWGM 连接与功能异常
- 提供可复现的排查步骤、命令和 SQL 查询
- 建立问题处理的标准操作流程
- 作为知识库条目供 KnowAgent 工具检索

### 1.2 适用场景

| 序号 | 场景 | 常见表现 | 紧急程度 |
|---|---|---|---|
| 1 | WFS 服务不可用 | CAD 中 WWGM 菜单灰色、连接失败 | P1 |
| 2 | CAD 无法识别 WWGM 插件 | 菜单不显示、注册表缺失 | P2 |
| 3 | 工作区缓存损坏 | 检入/检出失败、文件冲突 | P2 |
| 4 | 防病毒软件拦截 | 文件操作超时、进程被杀 | P2 |
| 5 | 服务器注册失败 | 连接超时、证书错误 | P1 |
| 6 | Worker Agent 异常 | 可视化失败、后台任务挂起 | P2 |
| 7 | 版本不兼容 | 功能异常、操作报错 | P1 |

### 1.3 前置条件

1. 具有 Windchill 服务端操作系统管理员权限（或具备 sudo/管理员组权限）
2. 具有 Windchill 方法服务器（Method Server）的 shell 访问权限（`windchill shell`）
3. 可访问 CAD 客户端工作站（本地管理员权限）
4. 具有 Windchill 数据库只读查询权限（至少可以执行 SELECT 语句）
5. 熟悉 CAD 软件基本操作（Creo、AutoCAD、SolidWorks 等）

### 1.4 相关 KnowAgent 工具

本 SOP 配合以下 KnowAgent 工具使用：

| 工具名称 | 用途 | 调用示例 |
|---|---|---|
| `windchill_server_status` | 检查 Windchill 服务状态 | 检查 Method Server、WFS、Worker Agent 是否在线 |
| `windchill_worker_agent_status` | 查询 Worker Agent 运行状态 | 列出所有 Worker Agent 及其队列长度 |
| `windchill_worker_control` | 启停 Worker Agent | 重启异常的 Worker Agent |
| `windchill_query_logs` | 查询 Windchill 日志 | 按时间/级别筛选 WWGM 相关日志 |
| `windchill_view_log` | 查看单条日志详情 | 查看异常堆栈的完整详情 |
| `knowledge_retrieve` | 检索知识库文档 | 检索相关 SOP、最佳实践 |

---

## 2. 原理与架构

### 2.1 系统架构图

```
+------------------------------------------------------------------+
|                      CAD 客户端工作站                              |
|                                                                   |
|  +-------------+    +------------------+    +------------------+  |
|  |  CAD 应用    |    |  WWGM 插件       |    |  工作区缓存       |  |
|  |  (Creo/SW/A) |<-->|  (appregistry)   |<-->|  (WindchillCache/ |  |
|  |              |    |                  |    |   CreoParam/...) |  |
|  +-------------+    +--------+---------+    +------------------+  |
|                              |                                     |
|                              | HTTP/HTTPS (58080/58443)             |
|                              |                                     |
|              +---------------+------------------+                  |
|              |  WFS Client (wfsClient.jar)      |                  |
|              |  本地通信代理                      |                  |
|              +---------------+------------------+                  |
+------------------------------+------------------------------------+
                               | TCP 端口 (默认 4088)
                               |
+------------------------------+------------------------------------+
|                     Windchill 服务端                               |
|                                                                   |
|              +---------------+------------------+                  |
|              |  WFS Server                      |                  |
|              |  (Windchill File Server)         |                  |
|              |  端口 4088 (可配置)               |                  |
|              +---------------+------------------+                  |
|                              |                                     |
|  +-------------+    +-------+--------+    +---------------------+  |
|  |  Method     |<-->|  Apache/HTTPD  |<-->|  Worker Agent       |  |
|  |  Server     |    |  (反向代理)     |    |  (可视化/发布)       |  |
|  +-------------+    +----------------+    +---------------------+  |
|         |                                                          |
|         v                                                          |
|  +-------------+                                                   |
|  |  Oracle/DB  |                                                   |
|  +-------------+                                                   |
+------------------------------------------------------------------+
```

### 2.2 核心组件说明

| 组件 | 角色 | 关键技术点 |
|---|---|---|
| **WFS Client** | CAD 客户端与 Windchill 之间文件传输的本地代理 | 运行在 CAD 工作站；使用 `wfsClient.jar`；默认监听 `localhost:4088` |
| **WFS Server** | Windchill 服务端的文件传输服务 | Windchill 核心服务之一；与 Method Server 协同；可配置端口 |
| **WWGM 插件** | CAD 应用中的集成插件 | 通过 `appregistry.xml` 注册到 CAD；不同 CAD 对应不同插件 JAR |
| **工作区 (Workspace)** | CAD 用户的工作副本管理 | 存储在客户端缓存目录；包含文件 + 元数据（.wst 文件） |
| **Worker Agent** | 服务端后台任务执行器 | 处理可视化转换、发布、打印等异步任务 |

### 2.3 文件传输流程

```
CAD 保存/检入 --> WWGM 插件拦截
    |
    v
序列化为 WFS 请求 --> WFS Client (localhost:4088)
    |
    v
WFS Server (windchill-host:4088) --> Method Server 验证
    |
    v
数据库写入 --> 返回结果
    |
    v
WFS Server --> WFS Client --> WWGM --> CAD 确认
```

### 2.4 工作区缓存目录结构

```
%WT_HOME%/
  +-- WindchillCache/           # 主缓存目录
  |   +-- <username>/           # 按用户隔离
  |   |   +-- workspaces/       # 工作区元数据 (.wst)
  |   |   +-- files/            # 检出的文件副本
  |   |   +-- temp/             # 临时传输文件
  |   +-- global/               # 全局缓存（共享库等）
  +-- CreoParam/                # Creo 参数文件（仅 Creo）
  |   +-- <proi>/               # 按 CAD 会话实例
  +-- wgm.log                   # WWGM 调试日志
```

---

## 3. 详细排查步骤

### 3.1 WFS 服务不可用

**现象**：CAD 中 WWGM 菜单呈灰色不可点击，或提示 "Cannot connect to Windchill server"。

#### 步骤 1：检查 WFS 服务状态

在 Windchill 服务端执行：

```bash
# 检查 WFS 服务是否运行
windchill status | grep -i wfs
# 或
windchill status | grep -i "file server"

# 预期输出示例:
# wfs-server                           RUNNING

# 如果未运行，启动 WFS
windchill start wfs-server
```

#### 步骤 2：检查 WFS 日志

```bash
# 查看最近的 WFS 日志
tail -200 $WT_HOME/logs/wfs/wfs-$(hostname).log

# 搜索错误条目
grep -i "error\|exception\|fail" $WT_HOME/logs/wfs/wfs-$(hostname).log | tail -50
```

#### 步骤 3：端口连通性测试

在 CAD 客户端测试到 Windchill 服务端的 WFS 端口（默认 4088）：

```powershell
# PowerShell (Windows CAD 客户端)
Test-NetConnection -ComputerName <windchill-server> -Port 4088

# 预期结果: TcpTestSucceeded : True
```

```bash
# Linux/Mac CAD 客户端
nc -zv <windchill-server> 4088
# 或
telnet <windchill-server> 4088
```

#### 步骤 4：检查 WFS 端口配置

确认 WFS 端口未被防火墙或其他服务占用：

```bash
# 服务端检查 WFS 监听端口
ss -tlnp  # [Windows: netstat -an] | grep 4088
# 预期: LISTEN 状态

# 查看 WFS 端口配置
cat $WT_HOME/site/site.properties | grep wfs
# 或
grep -i "wfs\.port" $WT_HOME/site/site.properties
```

---

### 3.2 CAD 无法识别 WWGM 插件

**现象**：CAD 应用启动后，Windchill 菜单或工具栏不显示。

#### 步骤 1：检查注册表（Windows）

```powershell
# Creo Parametric
Get-ItemProperty "HKLM:\SOFTWARE\PTC\Creo\appregistry"

# Creo Elements/Direct
Get-ItemProperty "HKLM:\SOFTWARE\PTC\Creo Elements\appregistry"

# SolidWorks
Get-ItemProperty "HKLM:\SOFTWARE\PTC\SolidWorks\appregistry"
```

#### 步骤 2：检查 appregistry.xml

```bash
# 查找 appregistry.xml 文件
find $WT_HOME -name "appregistry.xml" -type f

# 查看内容（以 Creo 为例）
cat $WT_HOME/install/Windchill/appregistry_Creo_Parametric.xml

# 验证插件路径是否正确
# 示例内容片段:
# <appregistry>
#   <cadApplication name="Creo Parametric">
#     <plugin jar="$WT_HOME/Windchill/WTPlugin/creo/creo20.0/wtplugin.jar"/>
#   </cadApplication>
# </appregistry>
```

#### 步骤 3：检查 Java 缓存

```powershell
# 清理 Java 部署缓存（解决插件 JAR 加载失败）
# 方式 1：Java 控制面板 -> 通用 -> 设置 -> 删除临时文件
# 方式 2：命令行
del /s /q "%USERPROFILE%\AppData\LocalLow\Sun\Java\Deployment\cache\*.*" 2>nul

# 删除 WT 插件缓存
del /s /q "%WT_HOME%\WindchillCache\temp\*.*" 2>nul
```

#### 步骤 4：各 CAD 注册验证

**Creo Parametric**：

```powershell
# 检查 Creo 插件注册
Get-ItemProperty "HKLM:\SOFTWARE\PTC\Creo\DistributedServices"
# 验证 protk.dat 文件
type "%CREO_HOME%\Common Files\text\protk.dat"
# 应有类似行:
# NAME WINDCHILL
# EXEC_FILE $WT_HOME/Windchill/WTPlugin/creo/creo20.0/$PROCESSOR/wtplugin.dll
# TEXT_DIR $WT_HOME/Windchill/WTPlugin/creo/creo20.0/text
```

**AutoCAD**：

```powershell
# 检查 AutoCAD 插件注册
Get-ItemProperty "HKLM:\SOFTWARE\Autodesk\AutoCAD\<version>\Applications\WindchillWorkgroupManager"
# 或
Get-ItemProperty "HKLM:\SOFTWARE\Autodesk\AutoCAD\<version>\Applications\WTPlugin"
```

**SolidWorks**：

```powershell
# 检查 SolidWorks 插件注册
Get-ItemProperty "HKLM:\SOFTWARE\PTC\SolidWorks\AddIn"
# 或检查 addins 文件
type "%USERPROFILE%\AppData\Roaming\SolidWorks\SolidWorks <version>\addins.ini"
```

---

### 3.3 工作区缓存问题

**现象**：文件检入/检出失败、工作区同步超时、文件冲突误报。

#### 步骤 1：检查环境变量

```powershell
# 确认 WT_HOME 正确设置
echo %WT_HOME%
# 正确路径示例: C:\PTC\Windchill

# 确认 PATH 包含 WFS Client
echo %PATH% | grep  # [Windows: findstr] "wfs"
```

#### 步骤 2：重建工作区缓存

```powershell
# 停止 CAD 应用

# 备份并删除缓存
ren "%WT_HOME%\WindchillCache" "WindchillCache_Backup_%DATE:~0,4%%DATE:~5,2%%DATE:~8,2%"

# 删除 Creo Parameter 缓存（仅 Creo）
ren "%WT_HOME%\CreoParam" "CreoParam_Backup_%DATE:~0,4%%DATE:~5,2%%DATE:~8,2%"

# 重新启动 CAD 应用 -> 缓存会自动重建
```

#### 步骤 3：服务端检查工作区数据

```sql
-- 查询用户的活跃工作区
SELECT w.name AS workspace_name,
       u.name AS user_name,
       w.lastmodified,
       w.state
FROM workspace w
JOIN wcuser u ON w.ownerid = u.id
WHERE u.name = '<用户名>'
ORDER BY w.lastmodified DESC;

-- 查询工作区中的 CAD 文档
SELECT w.name AS workspace_name,
       d.name AS document_name,
       d.version,
       d.latestiteration,
       ws.checkoutstatus
FROM workspace w
JOIN workspacesubfolder ws ON w.id = ws.workspaceid
JOIN document d ON ws.documentid = d.id
WHERE w.name = '<工作区名称>';
```

---

### 3.4 防病毒软件冲突

**现象**：文件操作间歇性失败、操作延迟高、WFS Client 进程被终止。

#### 步骤 1：检查事件日志

```powershell
# 查看 Windows Defender 历史记录
Get-MpThreatDetection | Where-Object {$_.DetectionTime -gt (Get-Date).AddDays(-1)}

# 查看系统级防病毒拦截事件
Get-WinEvent -LogName "Microsoft-Windows-Windows Defender/Operational" | Where-Object {$_.Id -eq 1116} | Format-Table TimeCreated, Message -Wrap
```

#### 步骤 2：配置排除项

```powershell
# Windows Defender 排除
Add-MpPreference -ExclusionPath "%WT_HOME%"
Add-MpPreference -ExclusionPath "%WT_HOME%\WindchillCache"
Add-MpPreference -ExclusionPath "%PROGRAMFILES%\PTC"
Add-MpPreference -ExclusionProcess "wfsClient.exe"
Add-MpPreference -ExclusionProcess "xtop.exe"    # Creo
Add-MpPreference -ExclusionProcess "acad.exe"  # AutoCAD
Add-MpPreference -ExclusionProcess "SLDWORKS.exe"  # SolidWorks

# 确认排除已生效
Get-MpPreference | Select-Object -ExpandProperty ExclusionPath
Get-MpPreference | Select-Object -ExpandProperty ExclusionProcess
```

#### 步骤 3：标准排除列表

| 排除类型 | 路径/进程 | 说明 |
|---|---|---|
| 目录 | `%WT_HOME%` | Windchill 安装目录 |
| 目录 | `%WT_HOME%\WindchillCache` | 工作区缓存 |
| 目录 | `%PROGRAMFILES%\PTC` | PTC 程序文件 |
| 进程 | `wfsClient.exe` | WFS 客户端 |
| 进程 | `xtop.exe` | Creo Parametric |
| 进程 | `acad.exe` | AutoCAD |
| 进程 | `SLDWORKS.exe` | SolidWorks |
| 扩展名 | `.wst` | 工作区元数据 |
| 扩展名 | `.prt`, `.asm`, `.drw` | Creo 模型文件 |
| 扩展名 | `.sldprt`, `.sldasm`, `.slddrw` | SolidWorks 模型文件 |
| 扩展名 | `.dwg`, `.dxf` | AutoCAD 图形文件 |

---

### 3.5 服务器注册失败

**现象**：CAD 端无法注册到 Windchill 服务器，提示连接拒绝或超时。

#### 步骤 1：检查注册表（客户端）

```powershell
# 检查 WWGM 服务器注册信息
Get-ItemProperty "HKCU:\Software\PTC\WorkgroupManager\ServerList"
# 或（较新版本）
Get-ItemProperty "HKCU:\Software\PTC\WorkgroupManager\Servers"

# 格式示例:
# server001=https://windchill.company.com/Windchill/servlet/WFSServlet
```

#### 步骤 2：端口连接测试

```powershell
# 测试 HTTP/HTTPS 端口
Test-NetConnection -ComputerName <windchill-server> -Port 80
Test-NetConnection -ComputerName <windchill-server> -Port 443
# 如果使用非标准端口:
Test-NetConnection -ComputerName <windchill-server> -Port 58080
Test-NetConnection -ComputerName <windchill-server> -Port 58443
```

```bash
# 测试 WFS Servlet URL
curl -I -k "https://<windchill-server>/Windchill/servlet/WFSServlet"
# 预期返回 HTTP 200
```

#### 步骤 3：SSL/TLS 证书检查

```powershell
# 检查证书是否可信（PowerShell）
$request = [Net.WebRequest]::Create("https://<windchill-server>/Windchill/servlet/WFSServlet")
$request.GetResponse() | Out-Null
$cert = $request.ServicePoint.Certificate
$cert.Subject
$cert.Issuer
```

#### 步骤 4：检查用户权限

```sql
-- 确认用户存在于 Windchill 且具备 CAD 访问权限
SELECT u.name,
       u.userid,
       u.enabled AS is_enabled,
       p.name AS participant_name
FROM wcuser u
JOIN participant p ON u.id = p.id
WHERE u.name = '<用户名>';

-- 检查用户是否具有 CAD 文档访问权限
SELECT DISTINCT
       perm.permissiontype,
       perm.subjectname,
       obj.objecttype
FROM permission_perm perm
WHERE perm.subjectname = '<用户名>'
  AND perm.objecttype LIKE '%CAD%';
```

---

### 3.6 Windchill 端排查

**现象**：CAD 端可以连接，但操作（检入/检出/可视化生成）失败或延迟。

#### 步骤 1：检查 Worker Agent

```bash
# 查看 Worker Agent 状态
windchill status | grep -i worker

# 列出所有 Worker Agent 及队列
windchill worker list

# 检查 Worker Agent 是否启用了 CAD 相关模块
windchill worker info <agent-name>
```

#### 步骤 2：检查 Worker Agent 日志

```bash
# 查看 Worker Agent 日志
tail -200 $WT_HOME/logs/worker/worker-$(hostname).log

# 搜索 Worker Agent 错误
grep -i "error\|exception\|timeout" $WT_HOME/logs/worker/*.log | tail -30
```

#### 步骤 3：检查 CAD 文档状态（服务端 SQL）

```sql
-- 查询最近的 CAD 文档变更
SELECT d.name,
       d.version,
       d.iteration,
       u.name AS modified_by,
       d.lastmodified,
       d.latestiteration
FROM document d
JOIN wcuser u ON d.modifierid = u.id
WHERE d.name LIKE '%.prt%'
   OR d.name LIKE '%.asm%'
   OR d.name LIKE '%.drw%'
ORDER BY d.lastmodified DESC
WHERE ROWNUM <= 20;

-- 检查检入/检出锁定状态
SELECT d.name,
       d.checkoutstatus,
       lu.name AS checked_out_by,
       d.checkoutdate
FROM document d
LEFT JOIN wcuser lu ON d.checkoutuserid = lu.id
WHERE d.checkoutstatus = 1
ORDER BY d.checkoutdate DESC;
```

#### 步骤 4：检查 Worker Agent 的 CAD 可视化配置

```xml
<!-- 检查 $WT_HOME/Windchill/site/site.properties 或
     $WT_HOME/Windchill/codebase/com/ptc/windchill/worker/wmworker.properties
     中与 CAD 可视化相关的配置 -->

<!-- 关键配置项示例 -->
<property name="wm.worker.timeout" value="600000"/>
<property name="wm.worker.maxConcurrentJobs" value="4"/>
<property name="wm.worker.creo.visible" value="false"/>
<property name="wm.worker.creo.maxSessionDuration" value="3600000"/>
```

---

### 3.7 版本兼容性检查

**现象**：安装或升级后功能异常，或之前功能正常的操作报错 `Unsupported version`。

#### 步骤 1：兼容性矩阵

| Windchill | Creo Parametric | SolidWorks | AutoCAD | WWGM 版本 |
|---|---|---|---|---|
| 12.x | 8.0 / 9.0 / 10.0 | 2022 / 2023 / 2024 | 2022 / 2023 / 2024 | 12.0.x |
| 11.x | 7.0 / 8.0 / 9.0 | 2021 / 2022 / 2023 | 2021 / 2022 / 2023 | 11.0.x |
| 10.x | 5.0 / 6.0 / 7.0 | 2019 / 2020 / 2021 | 2018 / 2019 / 2020 | 10.0.x |
| 9.x | 3.0 / 4.0 / 5.0 | 2018 / 2019 | 2016 / 2017 / 2018 | 9.0.x |

#### 步骤 2：查询 WWGM 版本

```powershell
# 客户端检查 WWGM 版本
Get-ItemProperty "HKLM:\SOFTWARE\PTC\WorkgroupManager\CurrentVersion"
# 输出: (Default) = <版本号>

# 检查已安装的 WWGM 组件版本
Get-WmiObject -Class Win32_Product | Where-Object {$_.Name -like "*Workgroup*" -or $_.Name -like "*WWGM*"} | Select-Object Name, Version
```

```bash
# 服务端检查 WWGM 版本
grep "build.version" $WT_HOME/Windchill/codebase/WEB-INF/web.xml
# 或
cat $WT_HOME/Windchill/codebase/ptcBuildInfo.txt | grep -i "windchill\|wwgm"
```

#### 步骤 3：检查 Windchill 版本

```bash
# 获取 Windchill 版本信息
windchill version

# 预期输出（示例）:
# Windchill 12.0.2.0 (Build Date: 20240601)
```

---

## 4. 常见问题 FAQ

### 4.1 WFS 服务灰色不可用

**问题**：CAD 中 WWGM 菜单全部灰色，无法选择。

**排查思路**：
1. 先在服务端运行 `windchill status` 确认 WFS 服务状态
2. 若 WFS 未运行，运行 `windchill start wfs-server`
3. 若 WFS 已运行，检查 `$WT_HOME/logs/wfs/` 下的日志
4. 客户端运行 `Test-NetConnection` 验证端口可达性
5. 如果端口不可达，检查服务端 iptables/Windows 防火墙规则

### 4.2 CAD 启动后 WWGM 菜单不显示

**问题**：CAD 应用正常启动，但 Windchill 菜单/工具栏不存在。

**排查思路**：
1. 检查 `appregistry.xml` 是否存在且内容正确（参考 3.2 节）
2. 检查 Windows 注册表中对应 CAD 的 appregistry 键
3. 清理 Java 部署缓存（`%USERPROFILE%\AppData\LocalLow\Sun\Java\Deployment\cache`）
4. 检查 `protk.dat`（Creo）或 `addins.ini`（SolidWorks）中的插件路径
5. 重新安装 WWGM 插件（通常在 Windchill 安装目录的 `install/Windchill` 下运行 setup 程序）

**Creo 专用排查**：

```powershell
# 验证 Creo 是否加载了 protk.dat
# 在 Creo 中运行: 文件 -> 选项 -> 辅助应用程序
# 确认 "WINDCHILL" 状态为 "已启动" 或 "Running"

# 从命令行手动加载测试
"%CREO_HOME%\Common Files\x86e_win64\obj\pro_remote_sync" -i
```

### 4.3 工作区初始化失败

**问题**：从 Windchill 打开或创建工作区时提示初始化失败。

**排查思路**：
1. 检查客户端磁盘空间（缓存目录需要足够空间）
2. 删除并重建 `WindchillCache` 目录（先备份）
3. 检查 `%WT_HOME%` 指向是否正确
4. 服务端检查 windchill 服务是否完全就绪
5. 检查 Method Server 日志中的错误：

```bash
grep -i "workspace\|init" $WT_HOME/logs/methodserver/methodserver.log | tail -20
```

### 4.4 文件检入/检出超时

**问题**：检入或检出大型 CAD 文件时操作超时。

**排查思路**：
1. 检查网络带宽和延迟（大型文件传输对带宽要求高）
2. 检查 WFS 超时配置：

```bash
# 服务端查看 WFS 超时设置
grep -i "timeout" $WT_HOME/site/site.properties | grep -i wfs

# 增大超时示例（在 site.properties 中）:
# wfs.transfer.timeout=600000
# wfs.session.timeout=3600000
```

3. 文件过大时考虑分拆（单个文件建议小于 500MB）
4. 检查是否有 antivirus 扫描正在干扰（参考 3.4 节）

### 4.5 CAD 文件检入后可视化失败

**问题**：文件检入成功，但在 Windchill 中无法查看缩略图或预览。

**排查思路**：
1. 检查 Worker Agent 运行状态：

```bash
windchill worker list
windchill worker status
```

2. 查看 Worker Agent 日志中的可视化转换错误：

```bash
grep -i "publish\|vis\|thumbnail\|convert" $WT_HOME/logs/worker/*.log | tail -30
```

3. 检查 Worker Agent 主机上是否安装了对应 CAD 的可视化库（PVS 或 Creo View Adaptor）
4. 手动测试可视化转换：

```bash
# 使用 Worker Agent 管理工具手动触发
windchill worker run wt.publish.PublishCommand -d <document_oid>
```

### 4.6 多用户共享工作站冲突

**问题**：多个 Windows 用户在同一台工作站上使用 WWGM，出现缓存冲突。

**排查思路**：
1. 确认每个用户使用独立的 `WindchillCache`（`%WT_HOME%\WindchillCache\<username>\`）
2. 检查环境变量设置：

```powershell
# 确认 WT_HOME 是系统级而非用户级
[Environment]::GetEnvironmentVariable("WT_HOME", "Machine")
# 确认在系统变量中，而非仅用户变量
```

**解决办法**：为每个用户在共享工作站上创建独立的 Windows 账户，每个账户有自己的 `%AppData%` 和 `%LocalAppData%`，WWGM 缓存自动隔离。

### 4.7 WWGM 日志收集

**问题**：需要收集日志供 PTC 技术支持或开发团队排查。

**收集命令**：

```powershell
# 客户端日志
# WWGM 调试日志位置:
copy "%WT_HOME%\WindchillCache\wgm.log" "C:\logs\wgm_$(Get-Date -Format yyyyMMdd_HHmmss).log"

# WFS Client 日志
copy "%WT_HOME%\WindchillCache\wfs.log" "C:\logs\wfs_$(Get-Date -Format yyyyMMdd_HHmmss).log"

# 打开调试日志（设置环境变量后重启 CAD）
setx WGM_DEBUG "true"
# 或设置
setx WGM_LOG_LEVEL "ALL"
```

```bash
# 服务端日志打包
tar -czf /tmp/wwgm_logs_$(date +%Y%m%d_%H%M%S).tar.gz \
    $WT_HOME/logs/wfs/ \
    $WT_HOME/logs/worker/ \
    $WT_HOME/logs/methodserver/methodserver.log
```

---

## 5. 验证检查清单

完成排查后，逐一确认以下检查项：

- [ ] 1. WFS 服务在服务端处于 RUNNING 状态
- [ ] 2. WFS 端口（默认 4088）在服务端和防火墙中已放开
- [ ] 3. CAD 客户端可 telnet/nc 连接到 WFS 端口
- [ ] 4. CAD 客户端 `%WT_HOME%` 环境变量正确
- [ ] 5. `appregistry.xml` 存在且内容正确
- [ ] 6. Windows 注册表 `HKCU\Software\PTC\WorkgroupManager\ServerList` 包含正确的服务器 URL
- [ ] 7. Java 部署缓存已清理
- [ ] 8. 防病毒已添加 `%WT_HOME%` 和 `wfsClient.exe` 排除
- [ ] 9. 工作区缓存已重建
- [ ] 10. Worker Agent 正常运行
- [ ] 11. Worker Agent 主机已安装对应 CAD 的可视化转换器
- [ ] 12. WWGM 版本与 Windchill 版本兼容
- [ ] 13. CAD 中可以正常显示 WWGM 菜单并执行操作
- [ ] 14. 可以完成文件检出 -> 修改 -> 检入的完整流程
- [ ] 15. Windchill 端可以查看检入文件的缩略图/预览

---

## 6. 最佳实践

### 6.1 配置建议

| 项目 | 建议值 | 说明 |
|---|---|---|
| WFS 传输超时 | 600000 ms (10 分钟) | 大文件传输场景 |
| WFS 会话超时 | 3600000 ms (1 小时) | 与 CAD 会话时长匹配 |
| Worker Agent 最大并发 | 4 | 根据服务器 CPU 核心数调整 |
| Worker Agent 最大会话时长 | 3600000 ms (1 小时) | 防止僵尸进程 |
| CAD 客户端缓存大小 | 至少 10GB 空闲 | 根据工作区文件数调整 |
| 防病毒实时扫描 | 排除 WT_HOME 和 PTC 进程 | 避免文件锁定冲突 |

### 6.2 安装与升级注意事项

1. **升级前验证兼容性**：始终参考 PTC 官方发布矩阵确认 WWGM 版本与 Windchill 及 CAD 应用版本的兼容关系。
2. **先备份后升级**：升级前备份 `appregistry.xml`、`protk.dat`、客户端注册表。
3. **按顺序升级**：先升级 Windchill 服务端，再更新客户端 WWGM。
4. **灰度推广**：先在少量试点工作站上升级验证，确认无误后再全量推送。
5. **JRE 版本**：WWGM 客户端依赖特定 JRE 版本，升级 JRE 可能导致插件加载失败。

### 6.3 日常维护

- 每月检查一次 WFS 服务和 Worker Agent 运行状态
- 每季度清理一次 Worker Agent 队列中的历史失败任务
- 每次 Windchill 补丁升级后检查 WWGM 功能是否正常
- 定期检查 CAD 客户端磁盘空间（`WindchillCache` 目录持续增长）

### 6.4 禁止事项

- **不要**在 WWGM 安装目录下手动删除或移动文件
- **不要**在生产环境直接修改 `wfsClient.jar` 或 `wtplugin.jar`
- **不要**绕开 WWGM 直接在 Windchill 文件系统中操作 CAD 文件
- **不要**在同一工作站上安装不兼容版本的 WWGM 和 CAD
- **不要**在 Worker Agent 主机上运行非 CAD 可视化相关的 GPU 密集型任务

---

## 7. 相关文档

| 文档编号 | 名称 |
|---|---|
| PISX-SOP-SYS-001 | Windchill 服务启停操作指南 |
| PISX-SOP-SYS-005 | Windchill 日志收集与分析 SOP |
| PISX-SOP-SYS-008 | Windchill Worker Agent 配置指南 |
| PISX-SOP-SYS-010 | Windchill CAD 文档管理 SOP |
| PISX-SOP-SYS-015 | Creo Parametric 与 Windchill 集成安装指南 |
| PISX-SOP-ADM-003 | Windchill 用户权限管理 SOP |
| PISX-SOP-SEC-001 | 防病毒软件排除项配置标准 |

---

## 8. 附录

### 8.1 常用排查命令速查表

| 用途 | 命令 |
|---|---|
| 服务端 WFS 状态 | `windchill status \| grep wfs` |
| 服务端 Worker 状态 | `windchill worker list` |
| 服务端 Windchill 版本 | `windchill version` |
| 客户端 WFS 端口测试 (PowerShell) | `Test-NetConnection <host> -Port 4088` |
| 客户端 WFS 端口测试 (CMD) | `telnet <host> 4088` |
| 客户端 WWGM 注册表查看 | `Get-ItemProperty "HKCU:\Software\PTC\WorkgroupManager\ServerList"` |
| 客户端 WT_HOME 确认 | `echo %WT_HOME%` |
| 客户端缓存临时清理 | `del /s /q "%WT_HOME%\WindchillCache\temp\*.*"` |
| 服务端日志实时追踪 | `tail -f $WT_HOME/logs/wfs/wfs-$(hostname).log` |

### 8.2 SQL 汇总

```sql
-- 检查用户是否存在
SELECT u.name, u.userid, u.enabled
FROM wcuser u WHERE u.name = '<username>';

-- 查询用户工作区
SELECT w.name, w.lastmodified, w.state
FROM workspace w
JOIN wcuser u ON w.ownerid = u.id
WHERE u.name = '<username>';

-- 查询 CAD 文档检出状态
SELECT d.name, d.checkoutstatus, lu.name AS checked_out_by
FROM document d
LEFT JOIN wcuser lu ON d.checkoutuserid = lu.id
WHERE d.checkoutstatus = 1;

-- 查询最近的 CAD 文档变更
SELECT d.name, d.version, u.name AS modified_by, d.lastmodified
FROM document d
JOIN wcuser u ON d.modifierid = u.id
WHERE d.name LIKE '%.prt%'
ORDER BY d.lastmodified DESC
WHERE ROWNUM <= 20;
```

### 8.3 KnowAgent 工具调用示例

```python
# 示例：通过 KnowAgent 调用 windchill_server_status 检查 WFS
result = await call_tool("windchill_server_status", {
    "service": "wfs-server"
})
if result.status == "RUNNING":
    print("WFS 服务正常")
else:
    print(f"WFS 服务异常：{result.message}")
    await call_tool("windchill_view_log", {
        "log_path": "$WT_HOME/logs/wfs/wfs-$(hostname).log",
        "lines": 50
    })
```

```python
# 示例：查询 Worker Agent 状态
result = await call_tool("windchill_worker_agent_status", {})
for agent in result.agents:
    if agent.status != "RUNNING":
        await call_tool("windchill_worker_control", {
            "action": "restart",
            "agent_name": agent.name
        })
```

### 8.4 关键目录路径参考

| 组件 | 路径 (Windows) | 路径 (Linux) |
|---|---|---|
| Windchill 根目录 | `%WT_HOME%` (通常 `C:\PTC\Windchill`) | `$WT_HOME` (通常 `/opt/ptc/Windchill`) |
| WFS 日志 | `%WT_HOME%\logs\wfs\` | `$WT_HOME/logs/wfs/` |
| Worker 日志 | `%WT_HOME%\logs\worker\` | `$WT_HOME/logs/worker/` |
| Method Server 日志 | `%WT_HOME%\logs\methodserver\` | `$WT_HOME/logs/methodserver/` |
| WWGM 插件配置 | `%WT_HOME%\install\Windchill\` | `$WT_HOME/install/Windchill/` |
| 工作区缓存 | `%WT_HOME%\WindchillCache\<username>\` | `$WT_HOME/WindchillCache/<username>/` |
| WWGM 调试日志 | `%WT_HOME%\WindchillCache\wgm.log` | `$WT_HOME/WindchillCache/wgm.log` |
| Worker Agent 配置 | `%WT_HOME%\codebase\com\ptc\windchill\worker\` | `$WT_HOME/codebase/com/ptc/windchill/worker/` |

---

*文档结束*
