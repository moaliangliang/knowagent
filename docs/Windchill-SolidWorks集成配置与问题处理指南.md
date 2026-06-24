# Windchill-SolidWorks 集成配置与问题处理指南

| 文档信息 | 内容 |
|---|---|
| 文档编号 | PISX-SOP-CAD-002 |
| 版本 | A1 |
| 分类 | 系统运维 -- Windchill CAD 集成 |
| 适用对象 | Windchill 系统管理员、CAD 管理员、IT 支持工程师 |
| 最后更新 | 2026-06-24 |

---

## 1. 概述

### 1.1 文档目的

本文档详细说明 SolidWorks 与 Windchill PLM 系统通过 Workgroup Manager（WWGM）集成时的安装配置步骤、功能原理、以及常见问题的处理方法。旨在帮助系统管理员和 CAD 管理员独立完成集成的搭建、配置和日常运维。

### 1.2 适用版本

| 软件 | 支持版本 |
|---|---|
| SolidWorks | 2018, 2019, 2020, 2021, 2022, 2023 |
| Windchill PDMLink / Windchill ProjectLink | 11.0, 11.1, 12.0, 12.1, 12.2 |
| Workgroup Manager for SolidWorks | 11.0.x / 12.0.x（与 Windchill 主版本匹配） |
| Java Runtime | JRE 11 (Windchill 12.x) / JRE 8 (Windchill 11.x) |
| 操作系统（客户端） | Windows 10/11 64-bit, Windows Server 2019/2022 |

### 1.3 集成能力矩阵

| 功能 | SolidWorks 集成支持 |
|---|---|
| 检入/检出零件 (.sldprt) | 支持 |
| 检入/检出装配体 (.sldasm) | 支持 |
| 检入/检出工程图 (.slddrw) | 支持 |
| 配置(Configuration)映射 | 支持 |
| 系列零件表(Design Table) | 支持 |
| 工程图自动发布 PDF | 支持 |
| BOM 提取 | 支持 |
| 关联参考管理 | 支持 |
| 自定义属性映射 | 支持 |
| 可视化预览生成 | 支持（需 Worker 端安装 SolidWorks） |

### 1.4 相关文档

| 文档编号 | 名称 |
|---|---|
| PISX-SOP-SYS-012 | Windchill Workgroup Manager 排查指南 |
| PISX-SOP-SYS-010 | Windchill CAD 文档管理 SOP |
| PISX-SOP-CAD-001 | Creo Parametric 与 Windchill 集成安装指南 |

---

## 2. 架构说明

### 2.1 系统架构

```
+------------------------------------------------------------------+
|                    SolidWorks CAD 客户端                            |
|                                                                   |
|  +------------------+    +----------------------+                  |
|  |   SolidWorks     |    |  WWGM Add-in (DLL)   |                  |
|  |   (SLDWORKS.exe) |<-->|  PTCSolidWorks.dll   |                  |
|  |                  |    |  （SolidWorks 插件）   |                  |
|  +------------------+    +----------+-----------+                  |
|                                     |                              |
|  +----------------------------------+-----------+                  |
|  |  工作区缓存 (WindchillCache\)                   |                  |
|  |  - 检出文件副本 (.sldprt/.sldasm/.slddrw)      |                  |
|  |  - 元数据 (.wst)                               |                  |
|  |  - 临时传输文件                                  |                  |
|  +----------------------------------+-----------+                  |
|                                     |                              |
|  +----------------------------------+-----------+                  |
|  |  WFS Client (wfsClient.jar)      | 端口 4088  |                  |
|  |  本地文件传输代理                   |            |                  |
|  +----------------------------------+-----------+                  |
+--------------------------------------+----------------------------+
                                       | TCP (默认 4088)
                                       |
+--------------------------------------+----------------------------+
|                         Windchill 服务端                           |
|                                                                   |
|  +------------------+    +-------------------+    +--------------+ |
|  |  WFS Server      |    |  Method Server     |    | Apache/HTTPD | |
|  |  (端口 4088)      |<-->|  (业务逻辑)         |<-->| (反向代理)    | |
|  +------------------+    +--------+----------+    +--------------+ |
|                                   |                                |
|  +--------------------------------+----------+                    |
|  |  Worker Agent                              |                    |
|  |  +------------+  +-------------------+     |                    |
|  |  | SWWorker    |  | SWDrawingWorker   |     |                    |
|  |  | (部件/装配)  |  | (工程图发布)       |     |                    |
|  |  +------------+  +-------------------+     |                    |
|  +--------------------------------+----------+                    |
|                                   |                                |
|  +--------------------------------+----------+                    |
|  |  SolidWorks Worker 工作站                   |                    |
|  |  - 安装 SolidWorks (API 模式)                |                    |
|  |  - 运行 SWWorker 和 SWDrawingWorker          |                    |
|  +--------------------------------+----------+                    |
|                                   |                                |
|  +--------------------------------+----------+                    |
|  |  数据库 (Oracle/PostgreSQL)                 |                    |
|  +--------------------------------+----------+                    |
+------------------------------------------------------------------+
```

### 2.2 与 Creo 集成的异同

| 对比维度 | SolidWorks (WWGM) | Creo Parametric (WWGM) |
|---|---|---|
| 插件类型 | DLL (PTCSolidWorks.dll) 通过 Add-in 接口加载 | DLL (wtplugin.dll) 通过 protk.dat 注册加载 |
| Worker 适配器 | SWWorker / SWDrawingWorker | CreoWorker / CreoDrawingWorker |
| 文件格式 | .sldprt / .sldasm / .slddrw | .prt / .asm / .drw |
| 配置映射 | SolidWorks Configuration 直接映射为 Windchill 部件版本 | Creo 族表(Family Table)映射为 Windchill 可变部件 |
| 系列零件表 | 解析 Design Table (Excel 嵌入) | 解析 Family Table (Pro/TABLE 格式) |
| 属性映射 | 通过 SolidWorks 自定义属性(Property)映射 | 通过 Creo 参数(Parameter)映射 |
| 可视化转换 | 需要 Worker 端安装 SolidWorks API | 需要 Worker 端安装 Creo View Adapter |
| appregistry.xml | 不通过 protk.dat, 通过 COM 注册 | 通过 protk.dat 加载 |
| 操作系统 | 仅 Windows (SolidWorks 无 Linux 版) | Windows / Linux |

### 2.3 核心组件说明

#### 2.3.1 PTCSolidWorks.dll （WWGM 插件）

安装在 SolidWorks 客户端，以 Add-in 形式加载到 SolidWorks 进程中。负责：

- 在 SolidWorks 界面添加 Windchill 菜单和工具栏
- 拦截保存/打开操作，重定向到 Windchill 工作区
- 管理文件版本关联（参考、配置依赖）
- 与 WFS Client 通信完成文件传输

#### 2.3.2 WFS Client （wfsClient.jar）

运行在 SolidWorks 工作站上的 Java 后台进程。负责：

- 本地文件系统与 Windchill WFS Server 之间的文件传输
- 传输队列管理（大文件分块传输）
- 断点续传支持

#### 2.3.3 SWWorker

运行在 Windchill Worker Agent 主机上的 Worker 类型。负责：

- SolidWorks 零部件和装配体的可视化预览生成
- 轻量化模型转换（用于 Windchill 内的浏览）
- 文件格式转换（如 SLDPRT → STP/IGS）

在 `agent.ini` 中配置为 `shapetype=SOLIDWORKS`。

#### 2.3.4 SWDrawingWorker

运行在 Windchill Worker Agent 主机上的专用 Worker 类型。负责：

- SolidWorks 工程图的 PDF 发布
- 绘图模板映射
- 工程图到绘图的转换

在 `agent.ini` 中配置为 `shapetype=SOLIDWORKS_DRAWING`。

---

## 3. 安装与配置

### 3.1 Windchill 服务端配置

#### 3.1.1 SolidWorks Worker 安装

**前置条件**：

1. 一台专用的 Windows Server（建议 4C8G 以上），用于运行 SolidWorks Worker
2. 在该服务器上安装 SolidWorks（至少需要 SolidWorks Professional，建议 SolidWorks Premium）
   - 安装时选择 **"仅 SolidWorks API / 仅后台服务"** 模式（不启动 GUI）
   - SolidWorks 版本必须与客户端版本一致或更高
3. 安装对应版本的 Visual C++ Redistributable（2015-2022）
4. 确保服务器可以访问 Windchill 服务端的 Method Server（HTTP/HTTPS）

**安装步骤**：

```powershell
# 步骤 1：将 Windchill 安装目录下的 worker 适配器部署到 Worker 服务器
# 从 Windchill 服务端复制适配器安装包
# 路径: $WT_HOME/install/Windchill/worker/sw/

# 步骤 2：运行安装程序
SWAdapterSetup.exe /S /INSTALLDIR="C:\PTC\SWWorker"

# 步骤 3：验证安装
# 确认以下目录结构存在
dir "C:\PTC\SWWorker\"
# 预期包含: bin\ conf\ lib\ logs\ 等子目录

# 步骤 4：注册 Windows 服务（如果安装程序未自动注册）
C:\PTC\SWWorker\bin\SWWorker.exe -install
```

#### 3.1.2 agent.ini 配置

SWWorker 的 `agent.ini` 配置文件：

```ini
; 文件路径: C:\PTC\SWWorker\conf\agent.ini

[agent]
name=SWWorker
; 本 Worker 的名称，在 Windchill 中注册时使用

displayName=SolidWorks Worker
; 显示名称

description=Worker for SolidWorks part and assembly processing
; Worker 描述

agentType=worker
; 代理类型: worker (标准工作代理)

; ============================================================
; 连接配置
; ============================================================
methodServerUrl=http://windchill-server:8080/Windchill/
; Windchill Method Server URL，根据实际环境修改端口和协议

agentUrl=http://sw-worker-host:9200/SWWorker
; 本 Worker 的监听 URL，端口 9200

; ============================================================
; 队列配置
; ============================================================
maxJobs=2
; 最大并发作业数，根据服务器 CPU 核心数调整
; SolidWorks API 是单线程的，建议设为 1-2

pollingInterval=10000
; 轮询间隔（毫秒），默认 10000 (10秒)

; ============================================================
; 超时配置
; ============================================================
jobTimeout=1800000
; 单个作业超时时间（毫秒），默认 1800000 (30分钟)

solIdleTime=300000
; SolidWorks 空闲超时（毫秒），默认 300000 (5分钟)
; 超过此时间无作业将关闭 SolidWorks 进程以释放资源

; ============================================================
; SolidWorks 配置
; ============================================================
solidworksPath=C:\Program Files\SolidWorks Corp\SolidWorks\SLDWORKS.exe
; SolidWorks 可执行文件路径

shapetype=SOLIDWORKS
; 形状类型: SOLIDWORKS (零件/装配) 或 SOLIDWORKS_DRAWING (工程图)
```

SWDrawingWorker 的 `agent.ini` 配置：

```ini
; 文件路径: C:\PTC\SWWorker\conf\agent_drawing.ini

[agent]
name=SWDrawingWorker
displayName=SolidWorks Drawing Worker (PDF Publishing)
agentType=worker
methodServerUrl=http://windchill-server:8080/Windchill/
agentUrl=http://sw-worker-host:9201/SWDrawingWorker
maxJobs=2
jobTimeout=1800000
solidworksPath=C:\Program Files\SolidWorks Corp\SolidWorks\SLDWORKS.exe
shapetype=SOLIDWORKS_DRAWING

; ============================================================
; 绘图配置
; ============================================================
drawing.templateMap=C:\PTC\SWWorker\conf\template_map.xml
; 绘图模板映射文件路径

drawing.pdfOutputDir=C:\PTC\SWWorker\pdf_output\
; PDF 输出临时目录

drawing.dpi=300
; 输出 PDF 分辨率（DPI）
; 默认 300，范围 72-600

drawing.paperSize=A4
; 默认纸张大小，如实际工程图模板已设置则被模板覆盖
```

#### 3.1.3 Worker 注册到 Windchill

在 Windchill 服务端执行 Worker 注册：

```bash
# 方法 1：通过 Windchill shell 注册
windchill worker add -name SWWorker -url "http://sw-worker-host:9200/SWWorker"
windchill worker add -name SWDrawingWorker -url "http://sw-worker-host:9201/SWDrawingWorker"

# 方法 2：通过 Windchill 管理控制台
# 登录 Windchill → 站点 → 实用程序 → Worker Agent 管理
# → 新建 Worker Agent
#   - 名称: SWWorker
#   - URL: http://sw-worker-host:9200/SWWorker
# → 确定
```

**Worker 类型与能力的映射**（通过 `shapetype` 自动注册）：

| shapetype | 注册的能力 | 支持的作业类型 |
|---|---|---|
| SOLIDWORKS | `SW_PART`, `SW_ASSEMBLY` | 可视化生成、轻量化转换 |
| SOLIDWORKS_DRAWING | `SW_DRAWING` | PDF 发布、绘图生成 |

#### 3.1.4 验证 Worker 状态

```bash
# 查看所有已注册 Worker
windchill worker list

# 预期输出应包含 SWWorker 和 SWDrawingWorker
# 格式示例:
# Agent Name          Status     URL
# ------------------- ---------- --------------------------------------------
# SWWorker            RUNNING    http://sw-worker-host:9200/SWWorker
# SWDrawingWorker     RUNNING    http://sw-worker-host:9201/SWDrawingWorker

# 查看特定 Worker 详情
windchill worker info SWWorker

# 检查 Worker Agent 日志（Worker 服务器端）
# 日志路径: C:\PTC\SWWorker\logs\
tail -100 C:\PTC\SWWorker\logs\SWWorker.log
```

#### 3.1.5 Windchill 端首选项配置

登录 Windchill 管理控制台，配置以下与 SolidWorks 集成相关的首选项：

| 首选项路径 | 首选项名称 | 推荐值 | 说明 |
|---|---|---|---|
| 操作 > 可视化和发布 | `wt.publish.service.PublishService` | `com.ptc.windchill.worker.services.WorkerPublishService` | 发布服务实现 |
| 操作 > 可视化和发布 | `wt.worker.maxConcurrentJobs` | `4` | Worker 最大并发作业数 |
| 操作 > CAD 文档管理 | `wt.cad.doc.checkoutRetentionHours` | `72` | 检出锁定保留时间（小时） |
| 操作 > CAD 文档管理 | `wt.cad.caddocument.revisionScheme` | `alphanumeric` | 版本方案：字母递增 |
| 操作 > SolidWorks | `wt.worker.sw.shapetype` | `SOLIDWORKS` | SolidWorks 形状类型 |
| 操作 > SolidWorks | `wt.cad.sw.defaultTemplate` | 企业默认模板路径 | SolidWorks 默认模板 |

### 3.2 SolidWorks 客户端配置

#### 3.2.1 安装 WWGM for SolidWorks

**安装包获取**：

WWGM 安装包位于 Windchill 服务端的以下路径：

```
$WT_HOME/install/Windchill/wgm/sw/
```

包含以下文件：
- `setup.exe` — WWGM 安装程序
- `PTCSolidWorks.dll` — SolidWorks 插件核心 DLL
- `wfsClient.jar` — WFS 客户端
- `appregistry_sw.xml` — SolidWorks 应用注册模板

**安装步骤**：

```powershell
# 步骤 1：以管理员身份运行安装程序
# 从 Windchill 服务端复制安装包到客户端
\\windchill-server\Windchill$\install\Windchill\wgm\sw\setup.exe

# 步骤 2：安装向导配置
# - 安装目录: C:\PTC\Windchill （建议默认）
# - Windchill 服务器 URL: https://windchill-server/Windchill
# - 代理设置: 根据企业网络环境配置（如有需要）

# 步骤 3：等待安装完成
# 安装程序会自动完成以下操作：
#    1. 注册 PTCSolidWorks.dll 到 COM
#    2. 安装 wfsClient.jar 并注册为 Windows 服务
#    3. 创建环境变量 WT_HOME
#    4. 注册 SolidWorks 插件（写入注册表）
#    5. 创建 WindchillCache 目录
```

#### 3.2.2 环境变量验证

```powershell
# 验证 WT_HOME 环境变量
echo %WT_HOME%
# 预期输出: C:\PTC\Windchill

# 验证 PATH 包含 WFS Client
echo %PATH% | grep "  # [Windows: findstr]wfs"
# 应包含: %WT_HOME%\bin

# 验证 Java 环境
java -version
# WWGM 需要 JRE 11 (Windchill 12.x) 或 JRE 8 (Windchill 11.x)
```

#### 3.2.3 加载 SolidWorks 插件

**方法 1：通过 SolidWorks 插件管理器（推荐）**

1. 启动 SolidWorks
2. 点击菜单 **工具（Tools）→ 插件（Add-ins）**
3. 在插件对话框中，找到 **"PTC Workgroup Manager"**
4. 勾选 **"启动"（Start up）** 和 **"已加载"（Loaded）** 复选框
5. 点击 **确定（OK）**
6. SolidWorks 工具栏会新增 **"PTC Windchill"** 菜单项

**方法 2：通过注册表直接激活**

```powershell
# 检查插件注册状态
Get-ItemProperty "HKLM:\SOFTWARE\PTC\SolidWorks\AddIn\PTCSolidWorks"
# 确认以下键值:
#   LoadBehavior (DWORD) = 3 （自动加载）
#   Description (STRING) = PTC Workgroup Manager for SolidWorks

# 如不存在，创建注册表项
# （通常在安装时自动完成，仅在手动修复时使用）
```

#### 3.2.4 注册 Windchill 服务器

```powershell
# 方法 1：在 SolidWorks 中通过 WWGM 菜单注册
# 启动 SolidWorks → PTC Windchill 菜单 → 注册服务器
# 在弹出的对话框中输入:
#   服务器名称: 生产环境/测试环境
#   服务器 URL: https://windchill-server/Windchill/servlet/WFSServlet
#   描述: 可选描述

# 方法 2：直接修改注册表
# 服务器注册信息存储在:
# HKCU\Software\PTC\WorkgroupManager\ServerList

# 手动添加服务器示例（可通过 .reg 文件导入）:
@=""
"Server1"="https://windchill-server/Windchill/servlet/WFSServlet"

# 如果使用 HTTPS，需要导入 SSL 证书到 Windows 受信任根存储
```

**注册表位置说明**：

| 注册表路径 | 说明 |
|---|---|
| `HKCU\Software\PTC\WorkgroupManager\ServerList` | 服务器列表（当前用户） |
| `HKLM\SOFTWARE\PTC\WorkgroupManager\ServerList` | 服务器列表（所有用户） |
| `HKCU\Software\PTC\WorkgroupManager\Workspaces` | 工作区缓存信息 |
| `HKLM\SOFTWARE\PTC\WorkgroupManager\Settings` | 全局设置 |
| `HKLM\SOFTWARE\PTC\SolidWorks\AddIn\PTCSolidWorks` | 插件注册 |
| `HKLM\SOFTWARE\PTC\SolidWorks\appregistry` | 应用注册路径 |

#### 3.2.5 配置工作区

**工作区目录结构**：

```
%WT_HOME%\WindchillCache\
    +-- <username>\              # 按 Windchill 用户名隔离
    |   +-- workspaces\          # 工作区缓存文件夹
    |   |   +-- <workspace_name\>
    |   |       +-- files\       # 检出文件
    |   |       +-- temp\        # 临时文件
    |   |       +-- *.wst        # 工作区状态文件
    |   +-- global\              # 全局缓存
    |   +-- wgm.log              # WWGM 调试日志
    +-- temp\                    # 全局临时目录
```

**工作区配置建议**：

1. **工作区命名**：建议按照项目或产品线命名，便于识别
2. **缓存清理**：定期清理 `%WT_HOME%\WindchillCache\temp\` 目录下的临时文件
3. **空间预留**：确保 `%WT_HOME%` 所在磁盘至少有 10GB 空闲空间
4. **冲突处理**：建议配置 **"覆盖本地更改"** 或 **"保留本地并合并"** 策略，根据团队工作习惯决定

#### 3.2.6 appregistry.xml 注册

在 SolidWorks 集成中，`appregistry.xml` 用于定义 WWGM 插件与 CAD 应用的关联关系。与 Creo 使用 protk.dat 不同，SolidWorks 主要通过 COM 注册加载插件，但 `appregistry.xml` 仍用于配置元数据。

```xml
<!-- 文件位置: %WT_HOME%\install\Windchill\appregistry_sw.xml -->

<appregistry>
    <cadApplication name="SolidWorks">
        <!-- SolidWorks 主版本号 -->
        <version>2023</version>
        <!-- 支持的文件扩展名 -->
        <extensions>
            <extension>SLDPRT</extension>
            <extension>SLDASM</extension>
            <extension>SLDDRW</extension>
        </extensions>
        <!-- WFS 文件传输配置 -->
        <fileServer>
            <wfsClient>%WT_HOME%\bin\wfsClient.jar</wfsClient>
            <wfsPort>4088</wfsPort>
        </fileServer>
        <!-- 插件 DLL 路径 -->
        <addin>
            <dll>%WT_HOME%\bin\PTCSolidWorks.dll</dll>
            <loadBehavior>3</loadBehavior>
            <!-- loadBehavior: 3=自动加载, 2=手动加载 -->
        </addin>
    </cadApplication>
</appregistry>
```

### 3.3 环境变量

#### 3.3.1 关键环境变量

| 变量名 | 典型值 | 说明 |
|---|---|---|
| `WT_HOME` | `C:\PTC\Windchill` | Windchill 客户端根目录，WWGM 安装目录 |
| `PTC_WF_ROOT` | `%WT_HOME%\WindchillCache` | WFS 工作文件根目录（缓存目录） |
| `SW_WF_ROOT` | `%WT_HOME%\WindchillCache\sw` | SolidWorks WFS 工作目录前缀 |
| `CLASSPATH` | 包含 `%WT_HOME%\lib\*` | Java 类路径（WFS Client 需要） |
| `PATH` | 包含 `%WT_HOME%\bin` | 可执行文件路径 |

#### 3.3.2 环境变量配置

```powershell
# 系统级环境变量（推荐由安装程序自动设置，以下为手动配置参考）
[Environment]::SetEnvironmentVariable("WT_HOME", "C:\PTC\Windchill", "Machine")
[Environment]::SetEnvironmentVariable("PTC_WF_ROOT", "C:\PTC\Windchill\WindchillCache", "Machine")
[Environment]::SetEnvironmentVariable("SW_WF_ROOT", "C:\PTC\Windchill\WindchillCache\sw", "Machine")

# 更新 PATH
$currentPath = [Environment]::GetEnvironmentVariable("PATH", "Machine")
$newPath = "$currentPath;C:\PTC\Windchill\bin"
[Environment]::SetEnvironmentVariable("PATH", $newPath, "Machine")

# 验证配置（需要重新打开命令行窗口）
echo %WT_HOME%
echo %PTC_WF_ROOT%
echo %SW_WF_ROOT%
```

#### 3.3.3 路径配置验证

```powershell
# 验证关键目录是否存在
if (Test-Path "%WT_HOME%") { Write-Host "WT_HOME OK" } else { Write-Host "WT_HOME MISSING" }
if (Test-Path "%WT_HOME%\bin\PTCSolidWorks.dll") { Write-Host "PTCSolidWorks.dll OK" } else { Write-Host "PTCSolidWorks.dll MISSING" }
if (Test-Path "%WT_HOME%\bin\wfsClient.jar") { Write-Host "wfsClient.jar OK" } else { Write-Host "wfsClient.jar MISSING" }
if (Test-Path "%PTC_WF_ROOT%") { Write-Host "Cache dir OK" } else { Write-Host "Cache dir MISSING" }

# 检查 WFS Client 服务状态
Get-Service -Name "wfsClient" -ErrorAction SilentlyContinue
if ($?) { Write-Host "WFS Client 服务已安装" } else { Write-Host "WFS Client 服务未安装" }
```

---

## 4. 功能说明

### 4.1 检入/检出（Check In/Out）

#### 4.1.1 检出流程

```
SolidWorks 中打开 → WWGM 拦截文件打开操作
    |
    v
选择从 Windchill 打开 → 连接到服务器 → 验证用户身份
    |
    v
选择工作区 → 浏览或搜索 CAD 文档
    |
    v
检出文档 → 文件从 WFS Server 传输到本地缓存
    |
    v
WFS Client 解锁文件 → SolidWorks 打开文件
    |
    v
状态: 在 SolidWorks 标题栏显示 "(Checked Out)" 或锁定图标
```

**检出操作步骤**：

1. 在 SolidWorks 中点击 **PTC Windchill → 打开（Open）**
2. 在弹出的 Windchill 浏览器中选择工作区和目标文档
3. 右键点击文档 → **检出（Check Out）**，或直接双击打开（自动检出）
4. 系统将文件下载到本地缓存并打开
5. 标题栏显示检出状态

#### 4.1.2 检入流程

```
SolidWorks 中保存 → WWGM 拦截保存操作
    |
    v
检入对话框弹出 → 填写检入说明
    |
    v
选择检入类型:
    ├─ 普通检入 (Check In) — 新版本
    ├─ 小修订检入 (Check In Minor) — 小版本递增
    └─ 放弃检出 (Undo Check Out) — 放弃修改
    |
    v
验证关联参考 → 检查参考文件是否已更新
    |
    v
序列化 → WFS Client 传输 → WFS Server 存储
    |
    v
Method Server 创建新版本 → 写入数据库
    |
    v
返回成功 → SolidWorks 解锁文件
```

**检入操作步骤**：

1. 在 SolidWorks 中点击 **文件 → 保存** 或 **PTC Windchill → 检入**
2. 检入对话框自动弹出，填写检入说明（建议包含修改内容说明）
3. 选择检入类型：
   - **检入（Check In）**：主版本递增（如 A.1 → A.2）
   - **小修订检入（Check In Minor）**：小版本递增（如 A.1 → A.1.1）
   - **放弃检出（Undo Check Out）**：放弃所有修改
4. 点击 **确认（OK）** 开始检入
5. 等待文件传输完成（大文件可能需要时间）
6. 确认对话框显示检入成功

#### 4.1.3 关联参考管理

SolidWorks 中的关联关系（装配体中的零件引用、工程图中的模型引用）在 WWGM 中处理如下：

```yaml
参考类型:
  装配参考:
    - .sldasm → 引用的子 .sldprt 或 .sldasm
    - 存储在装配体文件内部引用表
    - WWGM 自动解析并以树状结构显示在 "关联参考" 面板
  
  工程图参考:
    - .slddrw → 引用的 .sldprt 或 .sldasm
    - 存储在工程图文件内部
    - WWGM 根据参考自动关联版本

  配置特定参考:
    - 每个配置(Configuration)可能有不同的参考集
    - 检入时按配置分别管理参考版本

处理策略:
  手动关联:
    - 用户手动选择每个参考的版本
    - 适用于小装配或精确版本控制
  
  自动关联:
    - WWGM 自动使用最新的可用版本
    - 适用于快速迭代开发
  
  按工作区:
    - 使用工作区内已检出的文件版本
    - 确保装配一致性
```

#### 4.1.4 版本控制

| 操作 | Windchill 版本变化 | SolidWorks 端表现 |
|---|---|---|
| 首次检入 | 创建初始版本 (A.1) | 新文件上传 |
| 修改后检入 | 主版本递增 (A.1 → A.2) | 上传新文件 |
| 小修订检入 | 小版本递增 (A.1 → A.1.1) | 上传微小改动 |
| 检出一个旧版本 | - | 本地创建旧版本副本 |
| 放弃检出 | 无变化 | 本地文件恢复为检出前状态 |

### 4.2 配置与系列零件

#### 4.2.1 SolidWorks 配置（Configuration）映射

SolidWorks 的配置（Configuration）是零件或装配体内定义的变体。WWGM 支持将其映射到 Windchill 中的可变部件。

**映射规则**：

```
SolidWorks 装配体
├── 默认配置 (Default) → Windchill 基础部件
├── 配置 A (Config_A)  → Windchill 变量化部件 → 变体 A
└── 配置 B (Config_B)  → Windchill 变量化部件 → 变体 B
```

**配置映射配置**：

```xml
<!-- 在 WWGM 配置中定义配置映射行为 -->
<!-- 文件: %WT_HOME%\install\Windchill\wgm_sw_config.xml -->

<SolidWorksConfigMapping>
    <MappingOption>SEPARATE_INSTANCES</MappingOption>
    <!-- 
        ALL_AS_ONE:          所有配置作为一个 Windchill 部件
        SEPARATE_INSTANCES:  每个配置创建独立实例（推荐）
        AS_LINKED_INSTANCES: 配置作为链接实例（较少使用）
    -->
    
    <ConfigToVariantMapping>
        <Map name="Default" to="base"/>
        <Map name="Config_*" to="variant"/>
        <!-- 通配符匹配: Config_A, Config_B 等映射为变体 -->
    </ConfigToVariantMapping>
</SolidWorksConfigMapping>
```

#### 4.2.2 系列零件表（Design Table）处理

SolidWorks 系列零件表（Design Table）是嵌入在 SolidWorks 文件中的 Excel 表格，用于驱动配置参数。WWGM 处理方式：

**检出时**：

- 系列零件表随 SolidWorks 文件一起检入/检出
- 在 Windchill 中，系列零件表参数自动提取并存储为部件属性

**检入时**：

- 更新后的系列零件表随文件上传
- Windchill 自动解析 Design Table 并更新关联的变体参数
- 新增配置自动创建新的变体部件
- 删除的配置自动标记为过期

**尺寸参数映射**：

| SolidWorks Design Table 列 | Windchill 部件属性 | 说明 |
|---|---|---|
| 配置名称 | 可变部件变体名称 | 如 "Config_A" |
| $PRP@材料 或 $PRP@Material | 物料属性 | 映射为 Windchill 部件描述 |
| $PRP@重量 或 $PRP@Weight | 重量属性 | 自动提取并更新 |
| $PRP@零件号 或 $PRP@PartNo | 部件编号 | 用于匹配 Windchill 中的部件 |
| 尺寸参数 (D1@草图1) | 可变参数 | 可在 Windchill 中查看到 |

### 4.3 工程图与发布

#### 4.3.1 SolidWorks 工程图 → PDF 发布流程

```
SolidWorks 工程图 (.slddrw) 检入到 Windchill
    |
    v
Windchill 触发发布请求 → 发送到 SWDrawingWorker
    |
    v
SWDrawingWorker 启动 SolidWorks (后台模式)
    |
    v
打开工程图文件 → 应用绘图模板映射
    |
    v
另存为 PDF → 生成缩略图预览
    |
    v
上传 PDF 到 Windchill → 关联到图纸文档
    |
    v
发布完成 → Windchill 中可查看 PDF 和缩略图
```

#### 4.3.2 发布预览配置

Windchill 中配置 SolidWorks 工程图的自动发布：

```bash
# 通过 Windchill shell 配置自动发布首选项
# 设置 SolidWorks 工程图的发布工作流
windchill setpref wt.publish.service.PublishService \
    "com.ptc.windchill.worker.services.WorkerPublishService"

# 设置 SolidWorks 工程图的发布目标格式
windchill setpref wt.publish.sw.DrawingFormat "PDF"

# 启用检入时自动发布
windchill setpref wt.publish.automaticPublish "true"
```

```xml
<!-- 发布配置 XML 示例 -->
<!-- 文件: %WT_HOME%/codebase/com/ptc/windchill/worker/sw_publish_config.xml -->

<SWPublishConfig>
    <PublishFormat>PDF</PublishFormat>
    <!-- 发布格式: PDF, DXF, DWG, TIF -->
    
    <PDFOptions>
        <EmbedFonts>true</EmbedFonts>
        <HighQuality>true</HighQuality>
        <DPI>300</DPI>
        <ShowSheetBorders>true</ShowSheetBorders>
    </PDFOptions>
    
    <ThumbnailOptions>
        <GenerateThumbnail>true</GenerateThumbnail>
        <ThumbnailWidth>200</ThumbnailWidth>
        <ThumbnailHeight>200</ThumbnailHeight>
    </ThumbnailOptions>
</SWPublishConfig>
```

#### 4.3.3 绘图模板映射

将 SolidWorks 工程图模板映射到 Windchill 中的绘图模板，确保发布格式一致性。

```xml
<!-- 模板映射文件: C:\PTC\SWWorker\conf\template_map.xml -->

<TemplateMapping>
    <!-- Windchill 设置中定义的模板名称映射到 SolidWorks 文件路径 -->
    
    <Map windchillTemplate="A4_Landscape"
         swTemplate="C:\ProgramData\SolidWorks\SolidWorks 2023\templates\A4_landscape.drwdot"/>
    
    <Map windchillTemplate="A4_Portrait"
         swTemplate="C:\ProgramData\SolidWorks\SolidWorks 2023\templates\A4_portrait.drwdot"/>
    
    <Map windchillTemplate="A3_Landscape"
         swTemplate="C:\ProgramData\SolidWorks\SolidWorks 2023\templates\A3_landscape.drwdot"/>
    
    <Map windchillTemplate="A2_Landscape"
         swTemplate="C:\ProgramData\SolidWorks\SolidWorks 2023\templates\A2_landscape.drwdot"/>
    
    <Map windchillTemplate="A1_Landscape"
         swTemplate="C:\ProgramData\SolidWorks\SolidWorks 2023\templates\A1_landscape.drwdot"/>
    
    <Map windchillTemplate="A0_Landscape"
         swTemplate="C:\ProgramData\SolidWorks\SolidWorks 2023\templates\A0_landscape.drwdot"/>
    
    <!-- 默认映射 -->
    <DefaultTemplate windchillTemplate="A4_Landscape"/>
</TemplateMapping>
```

---

## 5. 常见问题与处理

### Q1: SolidWorks 启动后 Windchill 菜单不显示

**现象**：SolidWorks 正常启动，但菜单栏中没有 "PTC Windchill" 或 "Windchill" 相关菜单项。

**可能原因**：

1. PTCSolidWorks.dll 未注册到 COM
2. SolidWorks 插件管理器未勾选 PTC Workgroup Manager
3. SolidWorks 版本与 WWGM 版本不兼容
4. Windows 注册表损坏
5. Windows 权限限制（非管理员运行 SolidWorks）

**排查步骤**：

```powershell
# 步骤 1：检查 SolidWorks 插件管理器中是否启用了 PTC Workgroup Manager
# 在 SolidWorks 中: 工具 → 插件 → 确认 "PTC Workgroup Manager" 已勾选

# 步骤 2：检查注册表
Get-ItemProperty "HKLM:\SOFTWARE\PTC\SolidWorks\AddIn\PTCSolidWorks" -ErrorAction SilentlyContinue
# 确认 LoadBehavior = 3

# 步骤 3：重新注册 DLL
regsvr32 "%WT_HOME%\bin\PTCSolidWorks.dll"

# 步骤 4：检查 SolidWorks API 版本兼容性
# 打开 SolidWorks, 帮助 → 关于 SolidWorks, 查看 API 版本号
# 确认与 WWGM 版本兼容

# 步骤 5：查看 SolidWorks 日志
# SolidWorks 日志位置:
type "%USERPROFILE%\AppData\Roaming\SolidWorks\SolidWorks <version>\logs\SLDWORKS.log"
# 搜索关键字: "PTC", "Windchill", "Workgroup", "Error"
```

**解决方案**：

1. **重新注册插件**：以管理员身份运行 `regsvr32 "%WT_HOME%\bin\PTCSolidWorks.dll"`
2. **清理 SolidWorks 插件缓存**：删除 `%USERPROFILE%\AppData\Roaming\SolidWorks\SolidWorks <version>\addins.ini` 中的 PTC 相关行，重启 SolidWorks 重新注册
3. **重新安装 WWGM**：从 Windchill 服务端复制安装包到客户端，重新运行 setup.exe
4. **使用管理员权限启动 SolidWorks**：右键 SolidWorks → 以管理员身份运行（测试是否为权限问题）

---

### Q2: Windchill 服务器连接失败

**现象**：在 SolidWorks 中点击 PTC Windchill 菜单时提示 "无法连接到服务器" 或 "Connection refused"。

**可能原因**：

1. Windchill WFS 服务未运行
2. 防火墙阻止端口 4088（WFS）或 443/80（HTTP）
3. 服务器 URL 配置错误
4. SSL/TLS 证书问题
5. 网络不通（DNS 解析失败）

**排查步骤**：

```powershell
# 步骤 1：测试基础网络连接
Test-NetConnection -ComputerName windchill-server -Port 443
Test-NetConnection -ComputerName windchill-server -Port 4088

# 步骤 2：测试 WFS Servlet URL
curl -I -k "https://windchill-server/Windchill/servlet/WFSServlet"
# 预期返回 HTTP 200

# 步骤 3：检查服务器注册表
Get-ItemProperty "HKCU:\Software\PTC\WorkgroupManager\ServerList"
# 确认 URL 格式正确

# 步骤 4：检查证书（HTTPS 场景）
certlm.msc  # 打开本地计算机证书管理
# 确认 Windchill 服务器证书在 "受信任的根证书颁发机构" 中
```

**解决方案**：

1. **服务端重启 WFS 服务**：
   ```bash
   windchill restart wfs-server
   ```

2. **检查并修正服务器 URL**：
   - 在 SolidWorks 中：PTC Windchill → 注册服务器 → 检查和修改 URL
   - 正确的格式：`https://hostname/Windchill/servlet/WFSServlet`
   - 注意：URL 区分大小写

3. **导入 SSL 证书**（HTTPS 场景）：
   ```powershell
   # 从浏览器导出 Windchill 证书为 .cer 文件
   # 在 CAD 客户端以管理员身份导入
   certutil -addstore Root "C:\certs\windchill-cert.cer"
   ```

4. **防火墙配置**：
   ```powershell
   # 客户端防火墙放行 WFS 端口
   New-NetFirewallRule -DisplayName "WFS Client Outbound" -Direction Outbound -Protocol TCP -LocalPort 4088 -Action Allow
   ```

---

### Q3: 检入/检出文件传输超时

**现象**：对大文件（>100MB）执行检入或检出操作时进度条长时间停滞，最终提示超时。

**可能原因**：

1. 文件过大，超过 WFS 传输超时阈值
2. 网络带宽不足或延迟过高
3. WFS 传输超时配置过短
4. 防病毒软件实时扫描干扰
5. 磁盘 I/O 瓶颈

**排查步骤**：

```powershell
# 步骤 1：测试网络吞吐
# 使用 iperf3 测试带宽

# 步骤 2：查看 WFS 日志分析耗时
type "%WT_HOME%\WindchillCache\wfs.log" | grep "  # [Windows: findstr]timeout\|error\|slow"

# 步骤 3：检查磁盘空间
wmic logicaldisk get size,freespace,caption
# WindchillCache 所在磁盘需至少有文件大小 2 倍的空闲空间
```

**解决方案**：

1. **增大 WFS 传输超时**（服务端）：
   ```bash
   # 编辑 $WT_HOME/site/site.properties
   # 添加或修改:
   wfs.transfer.timeout=600000
   wfs.session.timeout=3600000
   
   # 然后重启 WFS 服务
   windchill restart wfs-server
   ```

2. **客户端增大超时**：
   ```powershell
   # 编辑 %WT_HOME%\bin\wfsClient.bat（如存在）
   # 增加 -Dtimeout 参数
   java -Dwfs.timeout=600000 -jar wfsClient.jar
   ```

3. **拆分大装配体**：将超大型装配体拆分为子装配体，每个子装配体文件控制在 200MB 以内。

4. **配置防病毒排除**（参考 WWGM 排查指南 3.4 节）。

---

### Q4: 工程图检入后无法自动发布 PDF

**现象**：SolidWorks 工程图 (.slddrw) 检入到 Windchill 后，没有自动生成 PDF 版本。在 Windchill 中查看图纸时，无法看到 PDF 预览。

**可能原因**：

1. SWDrawingWorker 未运行或未正确注册
2. SolidWorks 未在 Worker 服务器上安装或不兼容
3. 绘图模板映射缺失或路径错误
4. 发布首选项未启用自动发布
5. Worker 服务器上的 SolidWorks 许可不可用（浮动许可被占用）

**排查步骤**：

```bash
# 步骤 1：在 Windchill 服务端检查 Worker 状态
windchill worker list
# 确认 SWDrawingWorker 状态为 RUNNING

# 步骤 2：检查 Worker 日志
# 在 Worker 服务器上:
tail -200 C:\PTC\SWWorker\logs\SWDrawingWorker.log
# 搜索: "ERROR", "Exception", "publish", "drawing"

# 步骤 3：检查发布首选项
windchill getpref wt.publish.automaticPublish
windchill getpref wt.publish.sw.DrawingFormat
```

**解决方案**：

1. **重启 SWDrawingWorker**：
   ```bash
   windchill worker restart SWDrawingWorker
   ```

2. **重新注册 Worker**（如果状态异常）：
   ```bash
   windchill worker remove SWDrawingWorker
   windchill worker add -name SWDrawingWorker -url "http://sw-worker-host:9201/SWDrawingWorker"
   ```

3. **检查并修正模板映射文件**：
   - 确认 `template_map.xml` 中定义的 SolidWorks 模板路径在 Worker 服务器上实际存在
   - 确认 Worker 服务器上的 SolidWorks 模板版本与工程图匹配

4. **启用自动发布**：
   ```bash
   windchill setpref wt.publish.automaticPublish "true"
   ```

5. **手动触发发布测试**：
   ```bash
   # 在 Worker 服务器上手动测试 SolidWorks API 可用性
   # 通过 Windchill 管理控制台手动对指定文档触发发布操作
   windchill worker run wt.publish.PublishCommand -d <document_oid>
   ```

6. **检查 SolidWorks 许可证**：
   - 确认 Worker 服务器上的 SolidWorks 可正常启动
   - 如使用网络许可证，检查许可证服务器可用性和可用席位

---

### Q5: 装配体检入时关联参考丢失或版本不匹配

**现象**：检入 SolidWorks 装配体时，提示某些参考文件版本不匹配或无法找到，检入后装配体在 Windchill 中打开时缺少零件。

**可能原因**：

1. 引用的子零件未检入到 Windchill
2. 参考的版本与工作区中不一致
3. 装配体中使用的文件路径是绝对路径而非相对路径
4. 不同的装配体使用了不同版本的同一零件
5. SolidWorks 参考树中存在孤立文件

**排查步骤**：

```solidworks
# 在 SolidWorks 中检查参考引用
# 文件 → 查找相关文件 → 全部
# 检查每个参考文件的路径和状态:
# - 是否标记为 "已解析"
# - 路径是否为 Windchill 工作区路径
# - 版本是否与工作区匹配
```

```sql
-- 在 Windchill 服务端查询参考关联
SELECT 
    cd.name AS child_name,
    cd.version AS child_version,
    cd.latestiteration,
    cd2.name AS parent_name,
    cd2.version AS parent_version
FROM caddocument cd
JOIN caddocument cd2 ON cd.id != cd2.id
WHERE cd2.name LIKE '<装配体名称>'
ORDER BY cd.name;
```

**解决方案**：

1. **在检入前检查关联参考**：
   - 在 SolidWorks 中：PTC Windchill → 关联参考 → 检查所有参考状态
   - 确认每个参考都是有效的 Windchill 文档版本

2. **统一参考策略设置**：
   - 工作区设置中，选择 **"按工作区"（By Workspace）** 参考策略
   - 确保工作区内所有参考文件均已在同一工作区中检出

3. **修复丢失参考**：
   ```solidworks
   # 在 SolidWorks 中:
   # 文件 → 打开 → 选择 Windchill → 找到丢失的零件 → 重新关联
   # 通过 SolidWorks 的 "替换模型" 功能重新关联
   ```

4. **重新关联参考**：
   - 在 SolidWorks 中打开装配体
   - 右键丢失的零件 → 替换 → 从 Windchill 选择正确的版本
   - 保存并重新检入

---

### Q6: SolidWorks 配置映射到 Windchill 后变体结构混乱

**现象**：SolidWorks 文件中的配置（Configuration）检入到 Windchill 后，变体部件（Variant）结构不完整、多出未预期的变体、或某些配置丢失。

**可能原因**：

1. SolidWorks 文件中存在临时或未使用的配置
2. 系列零件表（Design Table）中的配置行格式错误
3. 配置命名包含特殊字符（中文空格、括号等）
4. 配置映射策略配置不当

**排查步骤**：

```powershell
# 步骤 1：在 Worker 日志中查看配置映射详情
type "C:\PTC\SWWorker\logs\SWWorker.log" | grep "  # [Windows: findstr]config\|variant\|Configuration"
```

```sql
-- 步骤 2：在 Windchill 中查询变体部件结构
SELECT 
    p.name AS part_name,
    p.number AS part_number,
    pv.variantname AS variant_name,
    pv.variantinfo
FROM wtpart p
JOIN partvariant pv ON p.id = pv.partid
WHERE p.name LIKE '<原文件名>%'
ORDER BY pv.variantname;
```

**解决方案**：

1. **清理 SolidWorks 文件中的配置**：
   - 在 SolidWorks 中，ConfigurationManager 标签页
   - 删除不需要的配置（临时配置、测试配置）
   - 确保配置命名简洁（A, B, C 或符合企业命名规范）
   - 推荐配置数量不超过 50 个

2. **检查和修正系列零件表**：
   - 在 SolidWorks 中：插入 → 系列零件表 → 编辑
   - 确保表格式正确（首行为标题，第一列为配置名称）
   - 删除空行和注释行
   - 确保配置名称不含特殊字符

3. **调整配置映射策略**：
   ```xml
   <!-- 在 %WT_HOME%\install\Windchill\wgm_sw_config.xml 中 -->
   <!-- 如果配置过多使用 ALL_AS_ONE 选项 -->
   <MappingOption>ALL_AS_ONE</MappingOption>
   ```

4. **手动清理 Windchill 中异常的变体部件**（需管理员权限）：
   ```bash
   # 通过 Windchill API 删除异常变体
   # 或直接在 Windchill UI 中对部件执行 "清理变体" 操作
   ```

---

### Q7: 自定义属性未同步到 Windchill

**现象**：SolidWorks 文件中的自定义属性（如材料、重量、零件号等）在检入 Windchill 后未正确显示或丢失。

**可能原因**：

1. 属性映射配置文件缺失或错误
2. SolidWorks 中属性名称与 Windchill 映射名称不匹配
3. 使用了文件属性（File Properties）而非配置特定属性（Configuration Specific Properties）
4. 属性的数据类型不匹配（如文本 vs 数字）

**排查步骤**：

```powershell
# 步骤 1：检查 WWGM 的属性映射配置文件
type "%WT_HOME%\install\Windchill\wgm_sw_propmap.xml"

# 步骤 2：在 SolidWorks 中查看自定义属性
# 在 SolidWorks 中: 文件 → 属性 → 自定义
# 列出所有属性及其值
```

```xml
<!-- 属性映射文件示例: %WT_HOME%\install\Windchill\wgm_sw_propmap.xml -->
<!-- 如果不存此文件，需要手动创建 -->

<SWPropertyMapping>
    <!-- SolidWorks 属性 → Windchill 属性映射 -->
    
    <!-- 标准映射 -->
    <Map swProperty="材料"          windchillProperty="Material"           type="string"/>
    <Map swProperty="Material"      windchillProperty="Material"           type="string"/>
    
    <Map swProperty="重量"          windchillProperty="Weight"             type="double"/>
    <Map swProperty="Weight"        windchillProperty="Weight"             type="double"/>
    
    <Map swProperty="零件号"        windchillProperty="PartNumber"         type="string"/>
    <Map swProperty="PartNo"        windchillProperty="PartNumber"         type="string"/>
    
    <Map swProperty="图号"          windchillProperty="DrawingNumber"      type="string"/>
    <Map swProperty="DWGNo"         windchillProperty="DrawingNumber"      type="string"/>
    
    <Map swProperty="供应商"        windchillProperty="Supplier"           type="string"/>
    <Map swProperty="Supplier"      windchillProperty="Supplier"           type="string"/>
    
    <Map swProperty="设计者"        windchillProperty="Designer"           type="string"/>
    <Map swProperty="DesignBy"      windchillProperty="Designer"           type="string"/>
    
    <!-- 注：Windchill 属性名称大小写敏感，需与 Windchill 中的属性定义一致 -->
</SWPropertyMapping>
```

**解决方案**：

1. **创建或修正属性映射文件**：
   - 在 `%WT_HOME%\install\Windchill\` 下创建 `wgm_sw_propmap.xml`
   - 使用上述示例模板，根据企业实际需求自定义映射
   - 注意：如果 SolidWorks 中使用中文属性名，Windchill 中应使用英文属性名（Windchill 原生支持英文）

2. **统一 SolidWorks 属性模板**：
   - 使用 SolidWorks 属性标签（Property Tab Builder）创建企业标准属性模板
   - 推送到所有设计人员的 SolidWorks 模板中
   - 确保所有文件使用一致的属性命名

3. **测试属性映射**：
   - 创建一个测试文件，填入已知的属性值
   - 检入到 Windchill
   - 在 Windchill 中查看文件属性，确认映射正确
   - 查看 WWGM 日志确认映射过程

---

### Q8: PDF 发布后中文乱码或文字丢失

**现象**：在 Windchill 中查看 SolidWorks 工程图发布的 PDF 时，中文文字显示为乱码或方块，部分文字完全丢失。

**可能原因**：

1. Worker 服务器上缺少中文字体
2. SolidWorks 工程图中使用了非常用字体
3. PDF 字体嵌入配置不当
4. Worker 服务器区域语言设置不正确

**排查步骤**：

```powershell
# 步骤 1：检查 Worker 服务器已安装的字体
Get-ItemProperty "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts" | 
    Where-Object { $_.PSObject.Properties.Name -match "SimSun|SimHei|Microsoft YaHei|Arial Unicode" }

# 步骤 2：检查 SolidWorks 工程图中使用的字体
# 在 SolidWorks 中: 注释 → 属性 → 检查每个注释的字体设置
# 常见的字体: 宋体、仿宋、Arial Unicode MS
```

**解决方案**：

1. **在 Worker 服务器安装中文字体**：
   - 从可信源获取以下字体并安装到 Worker 服务器：
     - 宋体 (SimSun)
     - 黑体 (SimHei)
     - 微软雅黑 (Microsoft YaHei)
     - Arial Unicode MS
   - 安装方法：将字体文件复制到 `C:\Windows\Fonts\`

2. **配置 PDF 字体嵌入**：
   ```xml
   <!-- 在 sw_publish_config.xml 中启用字体嵌入 -->
   <PDFOptions>
       <EmbedFonts>true</EmbedFonts>
       <SubsetFonts>true</SubsetFonts>
       <!-- 启用子集嵌入可以减少 PDF 文件大小 -->
   </PDFOptions>
   ```

3. **统一企业 CAD 字体标准**：
   - 制定企业标准 CAD 字体清单
   - 工程图模板中只使用标准字体
   - 推荐：英文标注使用 Arial，中文标注使用宋体

4. **修改 Worker 服务器区域设置**：
   - 控制面板 → 区域 → 管理 → 非 Unicode 程序的语言 → 更改为中文(简体,中国)

---

### Q9: SolidWorks 浮动许可被 Worker 占用导致设计端无法使用

**现象**：设计人员在 SolidWorks 中工作正常，但一段时间后突然提示许可证不可用。Windchill Worker 服务器上的发布任务也失败。

**可能原因**：

1. Worker 服务器长时间占用 SolidWorks 许可证未释放
2. SolidWorks 许可证类型为单机版（非浮动）
3. Worker 上的 solIdleTime 配置过长
4. 许可证服务器并发数不足

**排查步骤**：

```powershell
# 步骤 1：检查 Worker 服务器上的 SolidWorks 进程
Get-Process -Name "SLDWORKS" -ComputerName sw-worker-host
# 如果持续存在多个 SLDWORKS 进程，说明许可证未释放

# 步骤 2：检查 SolidWorks 许可证服务器状态
# 联系 SolidWorks 许可证管理员查看当前占用用户
```

**解决方案**：

1. **缩短 solIdleTime**：
   ```ini
   ; 在 agent.ini 中缩短空闲超时
   solIdleTime=120000  ; 2分钟空闲即关闭 SolidWorks
   ; 默认为 300000 (5分钟)，建议根据实际需求调整
   ```

2. **限制 Worker 并发数**：
   ```ini
   maxJobs=1  ; 只允许 1 个并发作业，减少许可证占用
   ```

3. **使用 SolidWorks API 许可证（推荐）**：
   - 在 Worker 服务器上安装 SolidWorks 时选择 **"仅 API 模式"**
   - 这种模式使用独立的 API 许可证，不与 GUI 用户争用
   - 安装命令示例：
     ```powershell
     # 使用 Silent Install 配置 API 模式
     setup.exe /S /API_MODE=1 /LICENSE_TYPE="NETWORK"
     ```

4. **增加 SolidWorks 许可证席位**：
   - 评估实际并发需求，增加浮动许可证数量
   - 根据设计人员和 Worker 的峰值占用情况规划

5. **安排 Worker 非工作时间处理批量任务**：
   - 将批量发布任务调度到设计人员下班后执行
   - 使用 Worker 的作业调度功能，设定特定时间段执行

---

### Q10: 大装配体在 Windchill 中浏览性能差

**现象**：在 Windchill 中通过 Creo View 打开 SolidWorks 装配体的可视化预览时，加载缓慢、操作卡顿。

**可能原因**：

1. Worker 生成的轻量化表示质量设置过高
2. 装配体包含大量零件（>1000 个）
3. 每个零件的三角面片（tessellation）精度过高
4. 网络传输数据量大（从 Worker 服务器到 Creo View 客户端）

**排查步骤**：

```bash
# 步骤 1：检查 SWWorker 的轻量化配置
# 在 Worker 服务器上查看配置文件
type "C:\PTC\SWWorker\conf\sw_vis_config.xml"

# 步骤 2：检查生成的轻量化文件大小
# Windchill 服务端存储的可视化文件位置
ls -lh $WT_HOME/filevault/*/vis/
# 检查单个装配体的可视化文件大小是否异常
```

**解决方案**：

1. **降低轻量化质量设置**：
   ```xml
   <!-- 在 sw_vis_config.xml 中调整 -->
   <VisualizationConfig>
       <!-- 降低曲面细化精度 -->
       <TessellationQuality>0.5</TessellationQuality>
       <!-- 0.1(最粗糙) ~ 1.0(最精细)，推荐 0.3-0.5 -->
       
       <!-- 设置最大零件数量 -->
       <MaxBOMLevel>10</MaxBOMLevel>
       
       <!-- 启用 LOD (Level of Detail) -->
       <EnableLOD>true</EnableLOD>
       
       <!-- 隐藏非关键特征（如螺纹、小圆角） -->
       <SuppressSmallFeatures>true</SuppressSmallFeatures>
       <SmallFeatureTolerance>0.001</SmallFeatureTolerance>
   </VisualizationConfig>
   ```

2. **优化 SolidWorks 建模方式**：
   - 在 SolidWorks 中尽量使用轻量化特征
   - 标准件使用 SpeedPak 配置以减少图形数据
   - 子装配体使用 Lightweight 模式

3. **配置 Creo View 客户端缓存**：
   ```powershell
   # 增大 Creo View 本地缓存大小
   # Creo View 选项 → 缓存 → 最大缓存大小 → 设为 2048MB
   ```

---

### Q11: WWGM 升级后 SolidWorks 插件注册失败

**现象**：Windchill 升级后，在客户端重新安装 WWGM，但 SolidWorks 中无法加载插件，提示 "加载插件时发生错误"。

**可能原因**：

1. 旧版 PTCSolidWorks.dll 残留
2. COM 注册冲突（新旧 DLL 同一 CLSID）
3. Windows Installer 缓存问题
4. SolidWorks 版本与新版 WWGM 不兼容

**排查步骤**：

```powershell
# 步骤 1：检查 DLL 版本
(Get-Item "%WT_HOME%\bin\PTCSolidWorks.dll").VersionInfo | Format-List *

# 步骤 2：检查 DLL 是否被锁定
# 使用 Process Explorer 或 Handle 工具
handle.exe PTCSolidWorks.dll

# 步骤 3：查看 Windows 事件查看器
Get-WinEvent -LogName "Application" | Where-Object {$_.ProviderName -like "*SolidWorks*" -or $_.Message -like "*PTCSolidWorks*"} | Format-Table TimeCreated, Message -Wrap -First 10
```

**解决方案**：

1. **完全卸载旧版本并重启**：
   ```powershell
   # 卸载旧版 WWGM
   # 控制面板 → 程序和功能 → PTC Workgroup Manager → 卸载
   
   # 或命令行卸载
   msiexec /x {WWGM_PRODUCT_GUID} /qn
   
   # 删除残留文件
   Remove-Item "%WT_HOME%\bin\PTCSolidWorks.dll" -Force -ErrorAction SilentlyContinue
   
   # 重启计算机
   Restart-Computer
   ```

2. **清理 COM 注册残留**：
   ```powershell
   # 以管理员身份运行
   # 查找并注销旧版 DLL 的 COM 注册
   # 可以使用 Regedit 搜索 "PTCSolidWorks" 相关键值
   ```

3. **清理 SolidWorks 注册表加载项**：
   ```powershell
   # 备份并删除 SolidWorks Add-in 注册
   # HKEY_CURRENT_USER\SOFTWARE\SolidWorks\AddIns\{CLSID}
   # HKEY_LOCAL_MACHINE\SOFTWARE\SolidWorks\AddIns\{CLSID}
   ```

4. **干净安装新版本**：
   ```powershell
   # 从 Windchill 服务端复制新版 WWGM 安装包
   # 以管理员身份运行 setup.exe
   # 安装后重启 SolidWorks
   ```

---

### Q12: Windchill 中 SolidWorks 文件无法下载或检出不成功

**现象**：在 Windchill Web UI 中可以查看 SolidWorks 文件，但点击下载或检出时，文件传输失败或下载的为不可打开的占位文件。

**可能原因**：

1. WFS Client 服务在客户端未运行
2. 下载 URL 的 Servlet 映射错误
3. 文件在卷存储中损坏
4. 客户端 Java 环境不匹配
5. 浏览器安全设置阻止了下载

**排查步骤**：

```powershell
# 步骤 1：检查 WFS Client 服务状态
Get-Service -Name "wfsClient" | Format-List Status, Name, DisplayName
# 应为 Running

# 步骤 2：手动启动 WFS Client 进行测试
"%WT_HOME%\bin\wfsClient.bat"
# 观察启动日志是否有错误

# 步骤 3：检查 Java 版本兼容性
java -version
# WWGM 12.x 需要 Java 11
# WWGM 11.x 需要 Java 8

# 步骤 4：检查浏览器设置
# 确认浏览器没有阻止 localhost:4088 的请求
# IE/Edge: 安全设置 → 本地 Intranet → 允许 ActiveX 筛选
# Chrome: 清除 SSL 状态 → chrome://net-internals/#sockets
```

**解决方案**：

1. **重启 WFS Client 服务**：
   ```powershell
   Restart-Service -Name "wfsClient"
   ```

2. **重新安装 WFS Client 服务**：
   ```powershell
   "%WT_HOME%\bin\wfsClient.exe" -uninstall
   "%WT_HOME%\bin\wfsClient.exe" -install
   Start-Service -Name "wfsClient"
   ```

3. **检查 Windows 防火墙**：
   ```powershell
   # 确保 localhost:4088 对外开放
   New-NetFirewallRule -DisplayName "WFS Client" -Direction Inbound -Protocol TCP -LocalPort 4088 -Action Allow
   ```

4. **重置 Java 部署缓存**：
   ```powershell
   # 打开 Java 控制面板 → 常规 → 临时文件设置 → 删除文件
   # 或在命令行中删除
   Remove-Item "$env:USERPROFILE\AppData\LocalLow\Sun\Java\Deployment\cache\*" -Recurse -Force
   ```

---

## 6. knowagent 运维命令

以下命令用于 knowagent 平台中对 Windchill-SolidWorks 集成环境的运维和管理。

### 6.1 状态检查

```bash
# 检查 Windchill 服务器整体状态
windchill_server_status

# 检查特定服务状态
windchill_server_status service=wfs-server
windchill_server_status service=method-server

# 查询 Worker Agent 运行状态
windchill_worker_agent_status

# 查询指定 Worker 详情
windchill_worker_agent_status agent_name=SWWorker
windchill_worker_agent_status agent_name=SWDrawingWorker
```

### 6.2 Worker 管理

```bash
# 重启异常 Worker
windchill_worker_control action=restart agent_name=SWWorker
windchill_worker_control action=restart agent_name=SWDrawingWorker

# 启动 Worker
windchill_worker_control action=start agent_name=SWWorker

# 停止 Worker
windchill_worker_control action=stop agent_name=SWWorker

# 查看 Worker 作业队列
windchill_worker_control action=queue agent_name=SWDrawingWorker
```

### 6.3 日志查询

```bash
# 查询 SolidWorks 相关日志
windchill_query_logs module=wfs keyword=SolidWorks lines=50
windchill_query_logs module=worker keyword=SWWorker lines=100
windchill_query_logs module=methodserver keyword="SolidWorks|sldprt|sldasm|slddrw" lines=50

# 查看 Worker 日志详情
windchill_view_log log_path="C:\PTC\SWWorker\logs\SWWorker.log" lines=100
windchill_view_log log_path="C:\PTC\SWWorker\logs\SWDrawingWorker.log" lines=100

# 查看 WFS 日志
windchill_view_log log_path="$WT_HOME/logs/wfs/wfs-$(hostname).log" lines=50

# 查看发布日志
windchill_view_log log_path="$WT_HOME/logs/worker/sw_publish.log" lines=50
```

### 6.4 文档操作

```bash
# 查询 SolidWorks 文档
windchill_query_documents file_type=sw filter=latest max_results=50

# 按编号查询
windchill_query_by_number number=<文档编号>

# 查询 BOM 结构
windchill_query_bom number=<装配体编号> depth=3

# 查询工作流任务（发布审批）
windchill_query_workitems status=POTENTIAL max_results=30

# 同步 Windchill 数据到 knowagent
windchill_sync
```

### 6.5 诊断与修复

```bash
# 客户端连接诊断
windchill_diagnose_connection host=windchill-server

# 检查 Windchill-SolidWorks 集成配置完整性
windchill_check_integration platform=solidworks

# 强制重新生成可视化预览
windchill_regenerate_visualization document_oid=<oid>

# 强制触发重新发布
windchill_republish_document document_oid=<oid>
```

### 6.6 常用排查命令速查

| 用途 | 命令 |
|---|---|
| Worker 列表 | `windchill_worker_agent_status` |
| SWWorker 重启 | `windchill_worker_control action=restart agent_name=SWWorker` |
| SolidWorks 文档查询 | `windchill_query_documents file_type=sw` |
| Worker 日志查看 | `windchill_view_log log_path="C:\PTC\SWWorker\logs\SWWorker.log"` |
| 集成诊断 | `windchill_check_integration platform=solidworks` |

---

## 7. 参考资料

### 7.1 PTC 官方文档

| 文档名称 | PTC 文档编号 |
|---|---|
| Windchill Workgroup Manager for SolidWorks Installation and Configuration Guide | PTC 文档库 WWGM SW Guide |
| Windchill Workgroup Manager Administration Guide | PTC 文档库 WWGM Admin |
| PTC Windchill Worker Agent Guide | PTC 文档库 Worker Guide |
| Windchill Visualization Publishing Guide | PTC 文档库 Viz Publish |
| Windchill CAD Data Management Guide | PTC 文档库 CAD Mgmt |

### 7.2 PTC 技术支持文章

| 文章编号 | 标题 | 内容概述 |
|---|---|---|
| CS246687 | WWGM for SolidWorks fails to load add-in after upgrade | SolidWorks 插件升级后加载失败的解决方案 |
| CS218844 | SolidWorks PDF publishing fails with Chinese characters missing | SolidWorks PDF 发布中文缺失的解决方法 |
| CS252301 | SWWorker timeout when processing large assemblies | 大装配体处理超时的配置优化 |
| CS231578 | How to configure property mapping between SolidWorks and Windchill | 属性映射配置指导 |
| CS207896 | Checking SolidWorks configuration mappings in WWGM | 配置映射验证方法 |
| CS265432 | Troubleshooting WFS connection issues from SolidWorks client | WFS 连接问题的排查步骤 |
| CS198765 | Best practices for SolidWorks reference management in Windchill | 参考管理最佳实践 |
| CS278901 | WWGM version compatibility matrix for SW 2018-2023 | 版本兼容性矩阵 |
| CS220134 | SolidWorks Design Table handling in Windchill integration | 系列零件表处理说明 |
| CS243567 | Configuring SWDrawingWorker for automated PDF publishing | SWDrawingWorker 配置指导 |

### 7.3 内部相关文档

| 文档编号 | 名称 |
|---|---|
| PISX-SOP-SYS-012 | Windchill Workgroup Manager 排查指南 |
| PISX-SOP-SYS-010 | Windchill CAD 文档管理 SOP |
| PISX-SOP-CAD-001 | Creo Parametric 与 Windchill 集成安装指南 |
| PISX-SOP-SYS-005 | Windchill 日志收集与分析 SOP |
| PISX-SOP-SYS-008 | Windchill Worker Agent 配置指南 |
| PISX-SOP-ADM-003 | Windchill 用户权限管理 SOP |
| PISX-SOP-SEC-001 | 防病毒软件排除项配置标准 |

---

## 8. 附录

### 8.1 适配器安装路径

| 组件 | 默认路径 | 说明 |
|---|---|---|
| WWGM 客户端 | `C:\PTC\Windchill` | 环境变量 `WT_HOME` |
| SWAdapter (Worker) | `C:\PTC\SWWorker` | Worker 适配器安装目录 |
| PTCSolidWorks.dll | `%WT_HOME%\bin\PTCSolidWorks.dll` | SolidWorks 插件 DLL |
| wfsClient.jar | `%WT_HOME%\bin\wfsClient.jar` | WFS 客户端 JAR |
| WWGM 安装包 | `$WT_HOME/install/Windchill/wgm/sw/` | 服务端 WWGM 安装源 |
| SWAdapter 安装包 | `$WT_HOME/install/Windchill/worker/sw/` | 服务端 Worker 适配器安装源 |
| appregistry.xml | `%WT_HOME%\install\Windchill\appregistry_sw.xml` | 应用注册配置 |
| 属性映射文件 | `%WT_HOME%\install\Windchill\wgm_sw_propmap.xml` | SolidWorks 属性映射（如存在） |
| 配置映射文件 | `%WT_HOME%\install\Windchill\wgm_sw_config.xml` | Config 映射配置（如存在） |

### 8.2 日志位置

| 日志 | 位置 | 主要用途 |
|---|---|---|
| WWGM 调试日志 | `%WT_HOME%\WindchillCache\wgm.log` | WWGM 通用操作日志 |
| WFS Client 日志 | `%WT_HOME%\WindchillCache\wfs.log` | 文件传输日志 |
| SWWorker 日志 | `C:\PTC\SWWorker\logs\SWWorker.log` | SolidWorks Worker 处理日志 |
| SWDrawingWorker 日志 | `C:\PTC\SWWorker\logs\SWDrawingWorker.log` | 工程图发布日志 |
| SolidWorks 日志 | `%USERPROFILE%\AppData\Roaming\SolidWorks\SolidWorks <version>\logs\SLDWORKS.log` | SolidWorks 自身日志 |
| Windchill WFS 日志 | `$WT_HOME/logs/wfs/wfs-$(hostname).log` | 服务端 WFS 日志 |
| Windchill Worker 日志 | `$WT_HOME/logs/worker/` | 服务端 Worker 日志 |
| Windchill Method Server 日志 | `$WT_HOME/logs/methodserver/methodserver.log` | 服务端业务逻辑日志 |

### 8.3 常用首选项

| 首选项名称 | 默认值 | 推荐值 | 说明 |
|---|---|---|---|
| `wt.publish.automaticPublish` | `false` | `true` | 检入时自动触发发布 |
| `wt.publish.sw.DrawingFormat` | `PDF` | `PDF` | SolidWorks 工程图发布格式 |
| `wt.worker.sw.shapetype` | `SOLIDWORKS` | `SOLIDWORKS` | SolidWorks Worker 形状类型 |
| `wt.worker.maxConcurrentJobs` | `2` | `4` | Worker 最大并发作业数 |
| `wt.cad.doc.checkoutRetentionHours` | `72` | `72` | 检出锁定保留时间（小时） |
| `wt.cad.caddocument.revisionScheme` | `alphanumeric` | `alphanumeric` | 版本方案 |
| `wfs.transfer.timeout` | `300000` | `600000` | WFS 传输超时（毫秒） |
| `wfs.session.timeout` | `1800000` | `3600000` | WFS 会话超时（毫秒） |
| `wm.worker.timeout` | `600000` | `1800000` | Worker 作业超时（毫秒） |
| `wm.worker.maxSessionDuration` | `3600000` | `3600000` | Worker 最大会话时长（毫秒） |

### 8.4 关键注册表路径速查

| 用途 | 注册表路径 |
|---|---|
| 服务器注册列表（当前用户） | `HKCU\Software\PTC\WorkgroupManager\ServerList` |
| 服务器注册列表（所有用户） | `HKLM\SOFTWARE\PTC\WorkgroupManager\ServerList` |
| 工作区缓存信息 | `HKCU\Software\PTC\WorkgroupManager\Workspaces` |
| SolidWorks 插件注册 | `HKLM\SOFTWARE\PTC\SolidWorks\AddIn\PTCSolidWorks` |
| SolidWorks 应用注册 | `HKLM\SOFTWARE\PTC\SolidWorks\appregistry` |
| WWGM 版本信息 | `HKLM\SOFTWARE\PTC\WorkgroupManager\CurrentVersion` |
| WFS 客户端配置 | `HKCU\Software\PTC\WFS` |

### 8.5 安装后验证检查清单

完成安装和配置后，逐项确认以下检查项：

- [ ] 1. Windchill 服务端 WFS 服务处于 RUNNING 状态
- [ ] 2. SWWorker 和 SWDrawingWorker 已注册且处于 RUNNING 状态
- [ ] 3. Worker 服务器已安装 SolidWorks（API 模式）
- [ ] 4. Worker 服务器上 `agent.ini` 中 `shapetype` 配置正确
- [ ] 5. 客户端 `WT_HOME` 环境变量设置正确
- [ ] 6. 客户端 `PTC_WF_ROOT` 和 `SW_WF_ROOT` 环境变量设置正确
- [ ] 7. PTCSolidWorks.dll 已注册到 COM（`regsvr32`）
- [ ] 8. SolidWorks 插件管理器中 PTC Workgroup Manager 已启用
- [ ] 9. Windchill 服务器已通过 WWGM 注册（ServerList 注册表存在且 URL 正确）
- [ ] 10. 可以从 SolidWorks 成功连接到 Windchill 服务器
- [ ] 11. 可以正常创建工作区（Workspace）
- [ ] 12. 可以从 Windchill 检出 SolidWorks 文件并打开
- [ ] 13. 修改文件后可以成功检入到 Windchill
- [ ] 14. SolidWorks 工程图检入后自动发布 PDF（检查 Windchill 中预览）
- [ ] 15. 自定义属性正确映射（检入后查看 Windchill 中的属性值）
- [ ] 16. SolidWorks 配置映射正确（如有多个配置）
- [ ] 17. 防病毒软件已添加 WWGM 相关排除项
- [ ] 18. 可以正常执行完整的 检出→修改→检入→发布 流程
- [ ] 19. Windchill 中可通过 Creo View 查看 SolidWorks 文件预览
- [ ] 20. WWGM 版本与 Windchill 及 SolidWorks 版本兼容

---

*文档结束*
