# Windchill-SolidWorks 集成配置与问题处理指南

> 文档编号：PISX-SOP-CAD-002  
> 版本：A1  
> 发布日期：2026-06-24  
> 密级：内部公开

---

## 修订记录

| 版本 | 日期 | 修订内容 | 修订人 |
|------|------|----------|--------|
| A1 | 2026-06-24 | 初稿创建 | 集成运维组 |

---

## 目录

1. [概述](#1-概述)
2. [架构说明](#2-架构说明)
3. [安装与配置](#3-安装与配置)
4. [功能说明](#4-功能说明)
5. [常见问题与处理](#5-常见问题与处理)
6. [knowagent 运维命令](#6-knowagent-运维命令)
7. [参考资料](#7-参考资料)
8. [附录](#8-附录)

---

## 1. 概述

### 1.1 文档目的

本文档旨在为 Windchill PDMLink 与 SolidWorks 集成的部署、配置和日常运维提供标准化操作指导，并对集成过程中的常见故障提供系统的排查和解决方案。适用于企业 PLM 系统管理员、CAD 集成运维人员及 SolidWorks 终端用户。

### 1.2 适用版本矩阵

| 组件 | 最低版本 | 推荐版本 | 说明 |
|------|----------|----------|------|
| Windchill PDMLink | 11.0 M020 | 12.1.2.0+ | 低于 11.0 不支持 CAD 集成 |
| SolidWorks | 2019 SP0 | 2021-2024 | 各版本需对应适配器版本 |
| PTC SolidWorks Adapter | 11.0.1.0 | 12.1.2.0+ | 与 Windchill 版本匹配 |
| WFS (Windchill File Server) | 11.0 M020 | 12.1.2.0+ | 作为 Worker 宿主机 |
| Java | 11 | 17 (Windchill 12+) | 适配器依赖 JVM |

### 1.3 集成能力矩阵

| 功能 | SolidWorks | Creo Parametric | 说明 |
|------|-----------|-----------------|------|
| 检入 / 检出 | 支持 | 支持 | 流程相同 |
| 关联参考管理 | 支持 | 支持 | SolidWorks 无外部参考的概念 |
| 工程图 PDF 发布 | 支持（SWDrawingWorker） | 支持（Worker） | SW 需专用 Worker |
| Design Table 处理 | 支持 | 部分支持 | SW 使用 Excel 驱动 |
| Configuration 映射 | 支持 | 支持（Family Table） | 机制不同，映射规则不同 |
| 大装配体支持 | 有限（<5000 零部件） | 较好 | SW 性能劣势 |
| 批量上传 | 支持 | 支持 | 通过 WTDUpload |
| 版本控制 | 支持 | 支持 | 机制一致 |
| 生命周期管理 | 支持 | 支持 | 机制一致 |

---

## 2. 架构说明

### 2.1 系统架构图

```
┌──────────────────────────────────────────────────────────────────┐
│                        Windchill Server                          │
│  ┌─────────────┐  ┌──────────────┐  ┌──────────────────────┐    │
│  │   Method     │  │   Windchill  │  │   Background          │    │
│  │   Server     │  │   File Srv   │  │   Workers             │    │
│  │              │  │   (WFS)      │  │  ┌────────────────┐  │    │
│  │              │  │              │  │  │  SWWorker      │  │    │
│  │              │  │  ┌─────────┐ │  │  │  (PDF发布)     │  │    │
│  │              │  │  │Worker   │ │  │  └────────────────┘  │    │
│  │              │  │  │Agent    │ │  │  ┌────────────────┐  │    │
│  │              │  │  │(SWWorker│ │  │  │ SWDrawingWorker│  │    │
│  │              │  │  │ 调度)   │ │  │  │ (工程图发布)   │  │    │
│  │              │  │  └─────────┘ │  │  └────────────────┘  │    │
│  └─────────────┘  └──────────────┘  └──────────────────────┘    │
└──────────────────────────┬───────────────────────────────────────┘
                           │ HTTPS / RMI
                           ▼
┌──────────────────────────────────────────────────────────────────┐
│                     SolidWorks 客户端                             │
│  ┌──────────────────────────────────────────────────────────┐   │
│  │  SolidWorks CAD  ←→  WWGM (Windchill Workgroup Manager) │   │
│  │                          │                              │   │
│  │                    ┌─────┴─────┐                        │   │
│  │                    │PTCSolid   │                        │   │
│  │                    │Works.dll  │                        │   │
│  │                    └───────────┘                        │   │
│  └──────────────────────────────────────────────────────────┘   │
└──────────────────────────────────────────────────────────────────┘
```

### 2.2 与 Creo 集成的异同对比

| 对比项 | SolidWorks 集成 | Creo Parametric 集成 |
|--------|----------------|---------------------|
| 适配器名称 | PTC SolidWorks Adapter | PTC Creo Parametric Adapter |
| 客户端插件 | WWGM (Workgroup Manager) | Windchill 内嵌于 Creo |
| 外部参考 | 不支持（SW 无此概念） | 支持外部参考管理 |
| Worker 类型 | SWWorker + SWDrawingWorker | CreoWorker |
| 发布格式 | PDF (仅工程图) | PDF, STEP, IGES, TIFF 等 |
| Design Table | Excel 驱动 | Pro/TABLE 驱动 |
| 映射配置 | Configuration 映射 | Family Table 实例族 |
| 大装配支持 | 较差，建议 < 5000 个 | 较好，支持 > 10000 个 |

### 2.3 核心组件详解

#### 2.3.1 PTCSolidWorks.dll

SolidWorks 客户端插件核心 DLL，加载于 WWGM 进程中。负责：

- 建立 Windchill 与 SolidWorks 之间的通信通道
- 将 Windchill 操作（检入、检出、新建）转换为 SolidWorks API 调用
- 管理文件关联和版本映射
- 触发 PDF 发布请求

**注册位置**：安装后通过 `regsvr32` 注册到 Windows 注册表。

#### 2.3.2 WFS Client (Worker Agent)

运行在 Windchill File Server (WFS) 上的后台服务。职责：

- 接收来自 Windchill Method Server 的工作任务
- 调度 Worker 处理发布请求
- 管理并发 Worker 实例数量
- 监控 Worker 状态，自动重启异常退出的 Worker

**配置文件**：`<WFS_HOME>/agent/agent.ini`

#### 2.3.3 SWWorker

执行 SolidWorks PDF 发布的 Worker 进程。特点：

- 以 Windows 服务形式运行在 WFS 服务器上
- 需要 WFS 服务器安装 SolidWorks 应用程序（headless 模式）
- 支持并发配置，默认 1 个实例
- 每次发布完成后自动退出以释放内存

#### 2.3.4 SWDrawingWorker

专门处理 SolidWorks 工程图（.slddrw）到 PDF 转换的 Worker。与 SWWorker 的区别：

- 仅处理工程图文件，不处理零件和装配体
- 发布速度更快（不加载模型树）
- 可与 SWWorker 并行运行

---

## 3. 安装与配置

### 3.1 Windchill 端 Worker 安装

#### 3.1.1 前置条件

1. WFS 服务器已安装并正常运行
2. 在 WFS 服务器上安装 SolidWorks（完整安装，包括 API 组件）
3. SolidWorks 许可证有效且可用
4. Java 11+ 运行环境已配置

#### 3.1.2 安装步骤

1. **从 PTC 支持门户下载适配器安装包**
   - 产品：PTC SolidWorks Adapter
   - 版本：与 Windchill 版本匹配

2. **在 WFS 服务器上运行安装程序**
   ```bash
   # 以管理员身份运行
   setup.exe /s /v"/qn INSTALLDIR=\"D:\ptc\SWAdapter\""
   ```

3. **配置 Worker Agent 参数**
   编辑 `<WFS_HOME>/agent/agent.ini`：
   ```ini
   [main]
   SWWorker=1
   SWDrawingWorker=1

   [SWWorker]
   executable=C:\Program Files\PTC\SWAdapter\bin\SWWorker.exe
   maxInstances=2
   timeout=600

   [SWDrawingWorker]
   executable=C:\Program Files\PTC\SWAdapter\bin\SWDrawingWorker.exe
   maxInstances=2
   timeout=300

   [SolidWorks]
   version=2024
   solidworksPath=C:\Program Files\SolidWorks Corp\SOLIDWORKS.exe
   ```

4. **重启 WFS 服务**
   ```powershell
   Restart-Service -Name "WindchillFileServer"
   ```

5. **验证 Worker 启动**
   查看日志文件 `<WFS_HOME>/agent/logs/agent.log`，确认如下内容：
   ```
   [INFO] Worker SWWorker registered successfully
   [INFO] Worker SWDrawingWorker registered successfully
   [INFO] Agent is ready to accept jobs
   ```

#### 3.1.3 agent.ini 完整参数说明

| 参数 | 说明 | 默认值 | 推荐值 |
|------|------|--------|--------|
| `SWWorker` | 启用 SWWorker | 0 | 1 |
| `SWDrawingWorker` | 启用工程图 Worker | 0 | 1 |
| `maxInstances` | 最大并发实例数 | 1 | 2-4（视物理内存而定） |
| `timeout` | Worker 超时时间（秒） | 300 | 600（大装配体建议 1200） |
| `solidworksVersion` | SolidWorks 版本号 | 当前版本 | 与实际版本一致 |
| `solidworksPath` | SolidWorks 可执行路径 | 空 | 实际安装路径 |
| `workingDirectory` | Worker 工作目录 | %TEMP% | 需 SSD 分区 |
| `logLevel` | 日志级别 | INFO | DEBUG（排查时） |

### 3.2 SolidWorks 客户端配置

#### 3.2.1 WWGM 安装

1. 从 Windchill 服务器下载 WWGM 安装包（浏览器访问 `http://<windchill-server>/Windchill/WWGMInstallation`）
2. 以管理员身份运行安装程序
3. 在安装过程中选择 SolidWorks 集成组件
4. 完成安装后重启 SolidWorks

#### 3.2.2 插件加载验证

1. 启动 SolidWorks
2. 检查 **工具 > 插件** 菜单中是否包含以下项目：
   - `PTC Windchill Workgroup Manager`
   - `PTC SolidWorks Adapter`
3. 确认两项均已勾选（手动加载或随 SW 启动加载均可）

**如插件未显示**，执行以下检查：

```powershell
# 确认注册表项存在
Get-ItemProperty -Path "HKLM:\SOFTWARE\PTC\SolidWorksAdapter\CurrentVersion" | Select-Object InstallPath

# 确认 DLL 已注册
$installPath = Get-ItemPropertyValue -Path "HKLM:\SOFTWARE\PTC\SolidWorksAdapter\CurrentVersion" -Name "InstallPath"
reg query "HKEY_CLASSES_ROOT\CLSID\{00024500-0000-0000-C000-000000000046}" 2>$null
```

#### 3.2.3 appregistry.xml 配置

该文件位于 WWGM 安装目录下（通常为 `C:\Program Files\PTC\WWGM\appregistry.xml`），负责管理客户端集成配置。

关键配置项：

```xml
<Configuration>
  <!-- 服务器连接 -->
  <Property name="wt.server.url" value="http://windchill-server:80/Windchill/servlet/WindchillAuthGW"/>
  <Property name="wt.server.cache.dir" value="C:\WindchillCache"/>

  <!-- SolidWorks 适配器路径 -->
  <Property name="sw.adapter.dll.path" value="C:\Program Files\PTC\SWAdapter\bin\PTCSolidWorks.dll"/>

  <!-- 版本兼容性 -->
  <Property name="sw.version" value="2024"/>

  <!-- 缓存设置 -->
  <Property name="cache.cleanup.on.exit" value="true"/>
  <Property name="cache.max.size" value="2048"/>

  <!-- 超时设置 -->
  <Property name="timeout.upload" value="600"/>
  <Property name="timeout.download" value="600"/>
</Configuration>
```

#### 3.2.4 环境变量配置

在客户端系统环境变量中设置：

| 变量名 | 值 | 说明 |
|--------|-----|------|
| `PTC_WWGM_HOME` | `C:\Program Files\PTC\WWGM` | WWGM 安装路径 |
| `SW_ADAPTER_HOME` | `C:\Program Files\PTC\SWAdapter` | 适配器路径 |
| `WT_HOME` | `C:\Program Files\PTC\WWGM` | 兼容性变量 |
| `CLASSPATH` | 含 `%WT_HOME%/lib/*` | Java 类路径 |

### 3.3 环境验证清单

安装完成后，使用以下命令验证各组件状态：

```powershell
# 1. 验证 Windchill 服务状态
Invoke-WebRequest -Uri "http://windchill-server:80/Windchill/servlet/WindchillAuthGW" -UseBasicParsing

# 2. 验证 Worker 注册状态
Invoke-WebRequest -Uri "http://wfs-server:8080/agent/api/workers" -UseBasicParsing | ConvertFrom-Json

# 3. 客户端连接测试
# 在 SolidWorks 中通过 WWGM > Connect to Server 输入服务器 URL
```

---

## 4. 功能说明

### 4.1 检入/检出完整流程

#### 4.1.1 检出流程

```
WWGM 检出请求
  → Windchill 锁定 CAD 文档
  → 文件下载到本地工作区
  → SolidWorks 打开文件（只读 → 可写）
  → 用户编辑
  → 保存时同步本地缓存
```

**关键约束**：
- 一次检出只能在一个工作区中进行
- 检出后文件在 Windchill 中标记为"已检出"
- 管理员可通过 `强制取消检出` 恢复

#### 4.1.2 检入流程

```
用户完成编辑
  → WWGM 检入操作
  → 文件上传至 Windchill
  → 创建新版本/小版本
  → 自动触发 PDF 发布（如配置）
  → 更新关联参考
  → 释放文件锁定
```

**检入策略选择**：

| 策略 | 说明 | 使用场景 |
|------|------|----------|
| 小版本 | 不升级主版本号 | 日常迭代修改 |
| 大版本 | 升级主版本号 | 正式发布/里程碑 |
| 覆盖最新 | 替换最新版本内容 | 修正错误上传 |

### 4.2 关联参考管理

SolidWorks 集成中的关联参考包括：

- **装配体引用**：装配体（.sldasm）引用其子零件（.sldprt）
- **工程图引用**：工程图（.slddrw）引用其父模型（零件或装配体）
- **派生关系**：从装配体中派生出的零件

**参考同步机制**：

1. 检入装配体时，WWGM 自动收集所有被引用的子零件
2. Windchill 建立 CAD 文档之间的依赖关系
3. 检出装配体时，可选择一并检出所有参考零件
4. 在 Windchill 端可查看和修改参考关系（"相关性"标签页）

**常见参考问题**：

- **丢失参考**：零件已重命名但未同步参考关系
- **循环参考**：A 引用 B, B 又引用 A（SolidWorks 不支持）
- **悬空参考**：被引用的文件不在工作区中

### 4.3 版本控制

Windchill 对 SolidWorks 文件采用双版本管理：

- **主版本**：A.1, A.2, B.1 ...（字母表示迭代阶段）
- **小版本**：1, 2, 3 ...（数字表示每次检入）

**版本号规则**：
```
<主版本标识>.<小版本编号>
例如：A.1（初始版本），A.2（第一次修改），B.1（重大修订）
```

### 4.4 Configuration 映射

Configuration 是 SolidWorks 的核心功能，允许在一个文件中定义多个配置。Windchill 通过 **Configuration 映射** 将其映射为 Windchill 可管理的结构。

**支持的类型**：

| Configuration 类型 | 映射方式 | 是否生成独立部件 |
|-------------------|----------|-----------------|
| 标准 Configuration | 直接映射 | 否（作为同一文档的不同表示） |
| Design Table | Excel 驱动 | 是（每个行生成独立 CAD 文档） |
| 派生 Configuration | 公式驱动 | 否 |

**映射配置步骤**：

1. 在 Windchill 中创建 Configuration 映射规则
2. 定义映射条件（如 `Configuration Name StartsWith "A-"`）
3. 指定每个配置在 Windchill 中的显示方式
4. 验证映射结果

### 4.5 Design Table 处理

Design Table 是 SolidWorks 中通过 Excel 表格驱动多个配置的机制。

**处理流程**：

```
检入含有 Design Table 的零件
  → Windchill 解析 Design Table 内容
  → 每个表行生成一个"实例"（Instance）
  → 实例作为 Windchill CAD 文档管理
  → 修改 Design Table 后重新检入即可更新实例
```

**约束**：
- Design Table 必须位于模型文件内部（非外部 Excel 文件）
- 表头必须包含 `$CONFIGURATION` 关键字
- 每个实例的**文件名**在 Windchill 中必须唯一
- 实例数量建议不超过 500（过多影响性能）

### 4.6 工程图 PDF 发布流程

```
检入或修订工程图（.slddrw）
  → Windchill 识别到发布需求
  → 发送发布任务到 WFS Agent
  → Agent 调度 SWDrawingWorker 或 SWWorker
  → Worker 启动 SolidWorks（Headless 模式）
  → 打开工程图文件
  → 导出为 PDF
  → 将 PDF 作为关联内容上传回 Windchill
  → Worker 退出释放资源
  → Windchill 标记发布完成
```

**PDF 发布配置的首选项**（在 Windchill 中通过首选项管理）：

| 首选项 | 默认值 | 推荐值 | 说明 |
|--------|--------|--------|------|
| `com.ptc.windchill.cad.worker.PublishSWPDF` | true | true | 启用 SW PDF 发布 |
| `com.ptc.windchill.cad.PDFEmbedFonts` | true | true | 嵌入 PDF 字体 |
| `com.ptc.windchill.cad.PDFExportDPI` | 150 | 300 | PDF 分辨率 |
| `com.ptc.windchill.cad.PDFExportPaperSize` | DEFAULT | A4 | 页面尺寸 |
| `com.ptc.windchill.cad.SWAutoPublishOnCheckin` | true | true | 检入时自动发布 |

### 4.7 绘图模板映射

SolidWorks 工程图模板（.drwdot）可以映射到 Windchill 中的标准绘图模板。

**配置位置**：
```
Windchill > 站点 > 首选项 > CAD > SolidWorks > Drawing Template Mapping
```

**映射规则**：
```
模板名称（无路径） → Windchill CAD 文档编号
例如：
A4_Landscape → TEMPLATE_SW_A4_L
A3_Portrait → TEMPLATE_SW_A3_P
```

---

## 5. 常见问题与处理

### Q1: SolidWorks 插件列表中未显示 Windchill 插件

**现象**：启动 SolidWorks 后，工具 > 插件列表中找不到 PTC Workgroup Manager 或 PTC SolidWorks Adapter。

**原因**：

1. PTCSolidWorks.dll 未正确注册
2. WWGM 安装不完整
3. 插件被安全软件禁用
4. SolidWorks 版本与适配器版本不匹配

**排查步骤**：

```powershell
# 步骤1：检查注册表项是否存在
$regPath = "HKLM:\SOFTWARE\PTC\SolidWorksAdapter\CurrentVersion"
if (Test-Path $regPath) {
    Write-Host "注册表项存在"
    Get-ItemProperty -Path $regPath | Format-List
} else {
    Write-Host "注册表项不存在，需要重新安装适配器" -ForegroundColor Red
}

# 步骤2：检查 DLL 文件是否存在
$installPath = Get-ItemPropertyValue -Path $regPath -Name "InstallPath" -ErrorAction SilentlyContinue
$dllPath = Join-Path $installPath "bin\PTCSolidWorks.dll"
if (Test-Path $dllPath) {
    Write-Host "DLL 文件存在: $dllPath"
    # 检查 DLL 是否已注册
    $clsid = (Get-ItemProperty -Path "HKLM:\SOFTWARE\Classes\CLSID\*" -ErrorAction SilentlyContinue |
        Where-Object { (Get-ItemProperty -Path $_.PSPath -Name "(default)" -ErrorAction SilentlyContinue)."(default)" -eq "PTCSolidWorks.AddIn" } |
        Select-Object -First 1)
    if ($clsid) {
        Write-Host "DLL 已注册" -ForegroundColor Green
    } else {
        Write-Host "DLL 未注册，执行注册" -ForegroundColor Yellow
        regsvr32 /s "$dllPath"
    }
} else {
    Write-Host "DLL 文件不存在: $dllPath" -ForegroundColor Red
}

# 步骤3：检查 SolidWorks 版本支持
$swVersion = (Get-ItemProperty -Path "HKLM:\SOFTWARE\PTC\SolidWorksAdapter\CurrentVersion" -ErrorAction SilentlyContinue)."SolidWorksVersion"
Write-Host "适配器声明的 SolidWorks 版本: $swVersion"
```

**解决方案**：

1. **重新注册 DLL**：以管理员身份运行 `regsvr32 "C:\Program Files\PTC\SWAdapter\bin\PTCSolidWorks.dll"`
2. **修复安装 WWGM**：运行 WWGM 安装程序，选择"修复"
3. **添加安全软件白名单**：将 `C:\Program Files\PTC\` 目录添加到杀毒软件排除列表
4. **检查版本兼容性**：确认适配器版本支持当前 SolidWorks 版本

### Q2: 连接 Windchill 服务器失败

**现象**：WWGM 无法连接到 Windchill 服务器，显示"无法连接到服务器"或连接超时。

**原因**：

1. 网络不通或 DNS 解析失败
2. 服务器 URL 配置错误
3. Windchill 服务未启动
4. 防火墙规则拦截
5. HTTPS 证书问题

**排查步骤**：

```powershell
# 步骤1：测试网络连通性
$server = "windchill-server"
$url = "http://windchill-server:80/Windchill/servlet/WindchillAuthGW"

Test-Connection -ComputerName $server -Count 2 -Quiet

# 步骤2：测试 HTTP 连接
try {
    $response = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 10
    Write-Host "HTTP 连接成功，状态码: $($response.StatusCode)" -ForegroundColor Green
} catch {
    Write-Host "HTTP 连接失败: $_" -ForegroundColor Red
}

# 步骤3：检查 appregistry.xml 中的配置
$appregPath = "C:\Program Files\PTC\WWGM\appregistry.xml"
if (Test-Path $appregPath) {
    Select-String -Path $appregPath -Pattern "wt.server.url"
} else {
    Write-Host "appregistry.xml 不存在" -ForegroundColor Red
}

# 步骤4：检查 Windchill 服务（远程）
Invoke-Command -ComputerName $server -ScriptBlock {
    Get-Service -Name "Windchill*" | Where-Object { $_.Status -eq "Running" }
} -ErrorAction SilentlyContinue
```

**解决方案**：

1. 修正 `appregistry.xml` 中的 `wt.server.url` 值
2. 将 Windchill 服务器 IP 和主机名添加到客户端 `hosts` 文件
3. 检查客户端与服务器之间的防火墙端口（默认 80/443）
4. 如使用 HTTPS，将服务器证书导入客户端受信任根存储区

### Q3: 文件传输超时

**现象**：上传或下载大型装配体时提示超时，传输过程中断。

**原因**：

1. 文件过大，超过默认超时时间
2. Worker 超时配置过短
3. 网络带宽不足或延迟高
4. 服务器端文件 I/O 性能瓶颈

**排查步骤**：

```powershell
# 步骤1：检查客户端超时配置
$appregPath = "C:\Program Files\PTC\WWGM\appregistry.xml"
if (Test-Path $appregPath) {
    Select-String -Path $appregPath -Pattern "timeout"
}

# 步骤2：检查 Worker 超时配置
# 在 WFS 服务器上执行
Get-Content "D:\ptc\WindchillFS\agent\agent.ini" | Select-String "timeout"

# 步骤3：测试传输速度
Measure-Command {
    Invoke-WebRequest -Uri "http://windchill-server:80/Windchill/servlet/WindchillAuthGW?test=download" -OutFile "NUL" -UseBasicParsing
}
```

**解决方案**：

1. 增大超时时间：在 `appregistry.xml` 中设置 `timeout.upload="1800"` 和 `timeout.download="1800"`
2. 增大 Worker 超时：在 `agent.ini` 中将 SWWorker 的 timeout 增至 1200
3. 在 Windchill 首选项中增加 `Upload Timeout` 和 `Download Timeout`
4. 对超大装配体（>500MB），建议使用 WTDUpload 命令行工具批量上传
5. 检查服务器磁盘 I/O（使用 `perfmon` 监控 `Avg. Disk Queue Length` 是否超过 2）

### Q4: PDF 发布失败

**现象**：PDF 发布任务进入队列后失败，无输出文件或输出文件为空。

**原因**：

1. SolidWorks 未在 WFS 服务器上正确安装
2. SolidWorks 许可证不足或不可用
3. 工程图模板缺失或无法加载
4. SolidWorks 宏安全设置禁止自动操作
5. Worker 日志级别不足无法定位错误
6. 语言区域设置导致字体渲染失败

**排查步骤**：

```powershell
# 步骤1：检查 Worker 日志
$logPath = "D:\ptc\WindchillFS\agent\logs"
Get-ChildItem -Path $logPath -Recurse -Filter "*.log" | Sort-Object LastWriteTime -Descending | Select-Object -First 5

# 查看最新日志中的错误
Select-String -Path (Get-ChildItem -Path $logPath -Recurse -Filter "*.log" | Sort-Object LastWriteTime -Descending | Select-Object -First 1).FullName -Pattern "ERROR|FATAL|Exception"

# 步骤2：检查 SolidWorks 是否可启动（在 WFS 服务器上）
$swPath = "C:\Program Files\SolidWorks Corp\SOLIDWORKS.exe"
if (Test-Path $swPath) {
    Write-Host "SolidWorks 可执行文件存在"
} else {
    Write-Host "SolidWorks 未安装或路径不正确" -ForegroundColor Red
}

# 步骤3：检查 SolidWorks 许可证
# 运行 SolidWorks 许可证管理器或检查服务
$service = Get-Service -Name "SolidWorks Licensing Service" -ErrorAction SilentlyContinue
if ($service) {
    Write-Host "许可证服务状态: $($service.Status)"
} else {
    Write-Host "许可证服务未安装，请检查 SolidWorks 安装" -ForegroundColor Yellow
}

# 步骤4：检查 worker 配置文件
Get-Content "D:\ptc\WindchillFS\agent\agent.ini" | Select-String -Pattern "solidworksPath|version"
```

**解决方案**：

1. 确认 WFS 服务器已安装 SolidWorks（包括完整安装，非仅 Viewer）
2. 检查 `agent.ini` 中 `solidworksPath` 指向正确的 SOLIDWORKS.exe
3. 将 Worker 日志级别临时设置为 `DEBUG`：
   ```
   logLevel=DEBUG
   ```
4. 检查 SolidWorks **工具 > 宏 > 安全性** 设置为"中"或"低"
5. 确认 Windchill 首选项中 PDF 相关设置正确：
   - `com.ptc.windchill.cad.worker.PublishSWPDF = true`
6. 如使用非中文字体，在 WFS 服务器安装所需字体
7. 在 WFS 服务器上手动测试 PDF 导出：

```powershell
# 手动测试 SolidWorks PDF 导出（需要 SolidWorks API 知识）
$swApp = New-Object -ComObject "SldWorks.Application"
$swApp.Visible = $false
$doc = $swApp.OpenDoc6("D:\test_export.slddrw", 3, 0, "", 0, 0)
$docEx = $doc.Extension
$pdfPath = "D:\test_export.pdf"
$result = $docEx.SaveAs($pdfPath)
Write-Host "PDF 导出结果: $result"
$swApp.ExitApp()
```

### Q5: 关联参考丢失

**现象**：打开装配体时，提示找不到部分参考零件；或检入后参考关系未正确建立。

**原因**：

1. 零件重命名或移动位置后未更新参考
2. 使用 Windows 资源管理器直接操作文件（绕过 WWGM）
3. 工作区中文件不同步
4. 参考零件的版本未正确匹配

**排查步骤**：

```powershell
# 步骤1：检查 SolidWorks 中的参考路径
# 在 SolidWorks 中: 文件 > 打包 > 查看参考

# 步骤2：检查 Windchill 中的参考关系
# 在浏览器中访问 Windchill > CAD 文档 > 相关性标签页

# 步骤3：检查工作区状态
# 在 WWGM 中: 工作区 > 查看 > 冲突/差异

# 步骤4：通过 Windchill REST API 查看参考结构（需管理员令牌）
$wcUrl = "http://windchill-server:80/Windchill/servlet/rest/caddocuments/{number}/dependencies"
```

**解决方案**：

1. **修复参考路径**：在 SolidWorks 中使用"文件 > 打包 > 替换参考"
2. **刷新工作区**：在 WWGM 中执行"工作区 > 刷新"
3. **重新同步**：对装配体执行"更新参考"操作
4. **恢复版本**：如某版本参考关系正确，可回滚至该版本
5. 强制用户通过 WWGM 操作文件，禁止直接操作本地文件
6. 配置 Windchill 自动检测并提示参考不一致

### Q6: Configuration 映射混乱

**现象**：检入后 Windchill 中出现的 Configuration 与 SolidWorks 中的不一致（多出、缺失或名称不符）。

**原因**：

1. 映射规则配置不完整或冲突
2. Design Table 格式不符合要求
3. Configuration 大小写敏感问题
4. 映射规则被其他规则覆盖

**排查步骤**：

```powershell
# 步骤1：检查 Windchill 首选项中的映射规则
# 首选项路径：站点 > CAD > SolidWorks > Configuration Mapping Rules

# 步骤2：检查 Design Table 格式（如有）
# 确认 Design Table 包含 $CONFIGURATION 列

# 步骤3：查看映射日志
# 在 Windchill 日志中搜索 ConfigurationMapping
Get-Content "D:\ptc\Windchill\logs\methodserver.log" | Select-String "ConfigurationMapping"

# 步骤4：通过命令行检查文档的 Configuration 信息
Invoke-WebRequest -Uri "http://windchill-server:80/Windchill/servlet/rest/caddocuments/{number}/configurations" -UseBasicParsing
```

**解决方案**：

1. 重新创建映射规则，确保无冲突
2. Configuration 名称统一使用大写（Windchill 对大小写敏感）
3. Design Table 中确保 `$CONFIGURATION` 列位于首列
4. 在 Windchill 中执行"刷新 Configuration"操作
5. 如为 Design Table 实例，检查每个实例的文件名唯一性
6. 更新映射规则后，对应文档需要重新检入才能生效

### Q7: 属性同步不同步

**现象**：SolidWorks 自定义属性（如材料、重量、描述）未同步到 Windchill，或 Windchill 中的属性与 SW 不一致。

**原因**：

1. 属性映射规则未配置
2. 属性名称大小写不匹配
3. SolidWorks 中使用了未映射的自定义属性
4. 检入时未勾选"同步属性"选项

**排查步骤**：

```powershell
# 步骤1: 检查 SolidWorks 自定义属性
# 在 SolidWorks 中: 文件 > 属性 > 自定义

# 步骤2: 检查 Windchill 属性映射首选项
# 站点 > 首选项 > CAD > SolidWorks > Property Mapping

# 步骤3: 检查 IBA（Ikon Business Attribute）配置
# Windchill > 管理 > 类型和属性管理 > CADDocument > 属性
```

**解决方案**：

1. 配置属性映射规则，明确 SW 属性与 Windchill IBA 的对应关系
2. 属性名统一大小写（推荐全部使用大写字母）
3. 在 Windchill 中为 CADDocument 创建必要的 IBA
4. 检入时确保勾选"将 SolidWorks 属性更新至 Windchill"
5. 对于重量等动态属性，配置 Windchill 在 PDF 发布后自动从模型更新

### Q8: 中文乱码

**现象**：PDF 发布结果中文字显示为乱码或方块。

**原因**：

1. WFS 服务器缺少中文字体
2. SolidWorks 字体设置未包含中文字符
3. PDF 导出时未嵌入字体
4. Worker 进程的区域设置（Locale）不正确

**排查步骤**：

```powershell
# 步骤1：检查 WFS 服务器安装的中文字体
Get-ItemProperty -Path "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts" |
    Where-Object { $_ -match "SimSun|Microsoft YaHei|SimHei|KaiTi|FangSong" }

# 步骤2：检查 Windchill 首选项
# com.ptc.windchill.cad.PDFEmbedFonts = true

# 步骤3：检查 Worker 进程的区域设置
# 在 WFS 服务器上
Get-WinSystemLocale
Get-WinUserLanguageList

# 步骤4：检查 SolidWorks 文档模板字体设置
# 在 SolidWorks 工程图模板中检查注解字体是否包含中文
```

**解决方案**：

1. 在 WFS 服务器上安装完整中文字体包（SimSun、Microsoft YaHei、SimHei）
2. 设置 Windchill 首选项 `com.ptc.windchill.cad.PDFEmbedFonts = true`
3. 在 SolidWorks 工程图模板中，将标注字体改为"宋体"或"微软雅黑"
4. 在 WFS 服务器上设置系统区域为"中文（简体，中国）"
5. 重启 WFS 服务并重新发布 PDF

### Q9: SolidWorks 许可证冲突

**现象**：PDF 发布失败，Worker 日志提示许可证相关错误，如"No license available"或"License check failed"。

**原因**：

1. 所有 SolidWorks 许可证被交互式用户占用
2. Worker 使用的浮动许可证数量不足
3. 许可证服务器对 headless 会话有限制
4. Worker 未正确释放许可证

**排查步骤**：

```powershell
# 步骤1：检查 SolidWorks 许可证使用情况
# 如果使用的是 SolidNetWork License Manager (SNL)
# 访问 SNL 管理页面或运行管理工具

# 步骤2：检查 WFS 上 SolidWorks 的许可状态
$swPath = "C:\Program Files\SolidWorks Corp\SOLIDWORKS.exe"
# 尝试启动 SolidWorks 并检查许可证
Start-Process -FilePath $swPath -ArgumentList "-reg" -Wait -NoNewWindow

# 步骤3：检查 Worker 进程是否异常退出导致许可证未释放
Get-Process -Name "SLDWORKS" -ErrorAction SilentlyContinue
Get-Process -Name "SWWorker" -ErrorAction SilentlyContinue
Get-Process -Name "SWDrawingWorker" -ErrorAction SilentlyContinue
```

**解决方案**：

1. 增加 SolidWorks 许可证数量
2. 在 SolidWorks 许可证管理器中为 Worker 预留许可证
3. 设置 Worker 空闲超时自动退出（`workerIdleTimeout=300`）
4. 定期清理残留的 SLDWORKS 进程：

```powershell
# 清理超过 30 分钟的空闲 SolidWorks 进程
Get-Process -Name "SLDWORKS" -ErrorAction SilentlyContinue |
    Where-Object { $_.StartTime -lt (Get-Date).AddMinutes(-30) } |
    Stop-Process -Force
```

5. 安排 PDF 发布在非高峰时段批量处理
6. 考虑购买独立的 SolidWorks 许可证专用于 Worker

### Q10: 大装配体性能问题

**现象**：检入/检出 5000 个以上零件的大型装配体时响应极慢，或 WWGM 崩溃。

**原因**：

1. SolidWorks 在大装配体模式下性能瓶颈
2. 网络传输大量小文件导致延迟累加
3. 客户端内存不足（建议 32GB+）
4. Worker 并发处理能力不足

**排查步骤**：

```powershell
# 步骤1：检查客户端系统资源
$os = Get-CimInstance Win32_OperatingSystem
$totalMem = [math]::Round($os.TotalVisibleMemorySize / 1MB, 2)
$freeMem = [math]::Round($os.FreePhysicalMemory / 1MB, 2)
Write-Host "物理内存: ${totalMem}GB, 可用: ${freeMem}GB"

# 步骤2：检查 SolidWorks 大装配体模式设置
# 确认以下设置已启用:
# - 还原装配体时使用轻化模式
# - 不予显示/自动分解过时的轻化零件
# - 打开时启用大型装配体模式（阈值建议 500）

# 步骤3：测量文件传输时间
$fileCount = (Get-ChildItem -Path "C:\WindchillCache\*.sldprt" -Recurse).Count
Write-Host "缓存目录中零件数量: $fileCount"

# 步骤4：检查 Worker 并发配置
Get-Content "D:\ptc\WindchillFS\agent\agent.ini" | Select-String "maxInstances"
```

**解决方案**：

1. **客户端优化**：
   - 将 SolidWorks 大型装配体阈值设为 200-500 个零件
   - 使用"轻化"模式打开装配体
   - 增加物理内存至 32GB 以上
   - 使用 SSD 存储工作区和缓存

2. **网络优化**：
   - 使用千兆或万兆网络
   - 配置缓存目录在本地 SSD 而非网络驱动器
   - 增大部分下载超时

3. **Windchill 端优化**：
   - 增加 Worker 并发实例数（maxInstances=3-4）
   - 增大 `agent.ini` 的 workingDirectory 磁盘空间
   - 考虑使用 WTDUpload 命令行工具批量处理

4. **分批操作**：超大型装配体拆分后逐一检入/检出

### Q11: 更新 SolidWorks 版本后适配器注册失败

**现象**：SolidWorks 升级后，Windchill 插件消失或功能异常。

**原因**：

1. PTCSolidWorks.dll 版本与新 SolidWorks 不兼容
2. Windows 注册表中 SolidWorks 版本号未更新
3. 适配器需要更新

**排查步骤**：

```powershell
# 步骤1：检查当前 SolidWorks 版本
$swPath = "C:\Program Files\SolidWorks Corp\SOLIDWORKS.exe"
(Get-Item $swPath).VersionInfo | Format-List ProductVersion, FileVersion

# 步骤2：检查注册表中适配器声明的版本
Get-ItemProperty -Path "HKLM:\SOFTWARE\PTC\SolidWorksAdapter\CurrentVersion" |
    Select-Object SolidWorksVersion, AdapterVersion

# 步骤3：检查兼容性
# 适配器版本与 SolidWorks 版本对照表
Write-Host "请查阅 PTC 官方兼容性矩阵: https://support.ptc.com/apps/compMatrix/"
```

**解决方案**：

1. **更新适配器**：从 PTC 支持门户下载与当前 Windchill 版本兼容的最新适配器
2. **重新注册插件**：
   ```powershell
   regsvr32 /u "C:\Program Files\PTC\SWAdapter\bin\PTCSolidWorks.dll"
   regsvr32 "C:\Program Files\PTC\SWAdapter\bin\PTCSolidWorks.dll"
   ```
3. 检查 `appregistry.xml` 中 `sw.version` 属性是否已更新
4. 如果适配器版本不支持当前 SolidWorks 版本，需回退 SolidWorks 版本或升级适配器
5. 更新后重启 SolidWorks

### Q12: 文件下载失败（空文件或损坏）

**现象**：从 Windchill 检出的文件无法正常打开，提示文件损坏或为空。

**原因**：

1. 网络传输过程中文件损坏
2. 缓存目录损坏或空间不足
3. Windchill 卷（Volume）物理损坏
4. 文件被其他进程锁定
5. 文件权限不足

**排查步骤**：

```powershell
# 步骤1：检查本地缓存目录空间
$cachePath = "C:\WindchillCache"
if (Test-Path $cachePath) {
    $drive = (Get-Item $cachePath).PSDrive
    $freeSpace = [math]::Round($drive.Free / 1GB, 2)
    Write-Host "缓存目录所在盘可用空间: ${freeSpace}GB"
    if ($freeSpace -lt 2) {
        Write-Host "警告：磁盘空间不足，建议清理缓存" -ForegroundColor Yellow
    }
}

# 步骤2：检查缓存文件完整性
# 对比下载前后文件大小
$downloadedFile = Get-ChildItem -Path "$cachePath\*.sldprt" | Sort-Object LastWriteTime -Descending | Select-Object -First 1
if ($downloadedFile.Length -eq 0) {
    Write-Host "警告：下载的文件为空" -ForegroundColor Red
} else {
    Write-Host "文件大小: $($downloadedFile.Length) bytes"
}

# 步骤3：清理缓存后重试
Remove-Item -Path "$cachePath\*" -Recurse -Force -ErrorAction SilentlyContinue
Write-Host "缓存已清理，请重试下载"

# 步骤4：检查 Windchill 卷状态（管理员操作）
# 在 Windchill 管理控制台 > 卷 > 检查卷状态
```

**解决方案**：

1. 清理本地缓存目录（保留 2GB+ 可用空间）
2. 在 `appregistry.xml` 中增大缓存目录限额（`cache.max.size="4096"`）
3. 手动从 Windchill 浏览器界面下载 CAD 文档以确认服务器端文件完整性
4. 在 Windchill 端运行卷修复工具（如文件损坏）
5. 确认用户具有对应 CAD 文档的"下载"权限
6. 调整防病毒软件设置，排除缓存目录

---

## 6. knowagent 运维命令

以下命令用于通过 knowagent 系统管理 Windchill-SolidWorks 集成环境的状态监控和日常运维。

### 6.1 状态检查

```bash
# 查看 Windchill 服务健康状况
curl -s http://localhost:8000/health | python3 -m json.tool

# 查看 Windchill 集成状态（如 knowagent 已集成 Windchill 监控）
curl -s http://localhost:8000/api/windchill/integration-status

# 查看文档处理队列状态
celery -A app.celery_app status

# 查看 Worker 队列长度
celery -A app.celery_app inspect active
celery -A app.celery_app inspect reserved
celery -A app.celery_app inspect unacked
```

### 6.2 Worker 管理

```bash
# 查看所有 Worker 状态
curl -s http://localhost:8000/api/windchill/workers

# 查看指定 Worker 详情
curl -s http://localhost:8000/api/windchill/workers/SWWorker

# 重启 Worker（需管理员权限）
curl -s -X POST http://localhost:8000/api/windchill/workers/SWWorker/restart

# 获取 Worker 配置
curl -s http://localhost:8000/api/windchill/workers/config
```

### 6.3 日志查询

```bash
# 查看 Windchill 集成日志（最近 50 行）
docker compose logs backend --tail 50 -f

# 查看 Worker 日志
docker compose logs worker --tail 50 -f

# 查看 Windchill 同步任务日志
docker compose exec backend python3 -c "
from app.windchill.sync import get_last_sync_log
log = get_last_sync_log()
print(log)
"

# 通过 knowagent API 查询日志
curl -s "http://localhost:8000/api/windchill/logs?level=ERROR&limit=50"
```

### 6.4 文档操作

```bash
# 上传 CAD 文档（测试）
curl -s -X POST http://localhost:8000/api/documents/upload \
  -F "file=@/path/to/test.sldprt"

# 查看文档列表
curl -s http://localhost:8000/api/documents

# 查看文档处理状态
curl -s http://localhost:8000/api/documents/{doc_id}

# 清理失败的文档处理任务
docker compose exec backend python3 -c "
from app.db.models import Document, SessionLocal
s = SessionLocal()
count = s.query(Document).filter(Document.status == 'processing').count()
print(f'停滞中的文档数: {count}')
for d in s.query(Document).filter(Document.status == 'processing').all():
    d.status = 'failed'
s.commit()
s.close()
print('已清理')
"
```

### 6.5 CAD 文档特殊操作

```bash
# 查看 SolidWorks 文档列表（按类型过滤）
curl -s "http://localhost:8000/api/drawings?type=sldprt"
curl -s "http://localhost:8000/api/drawings?type=sldasm"
curl -s "http://localhost:8000/api/drawings?type=slddrw"

# 查看 PDF 发布任务状态
curl -s http://localhost:8000/api/windchill/publish-status

# 重新发布 PDF
curl -s -X POST "http://localhost:8000/api/drawings/{drawing_id}/republish"

# 查看 Configuration 映射列表
curl -s http://localhost:8000/api/windchill/configuration-mappings
```

### 6.6 诊断与修复

```bash
# 运行 Windchill 集成诊断
curl -s http://localhost:8000/api/windchill/diagnostics

# 修复断开的参考关系（需管理员）
curl -s -X POST http://localhost:8000/api/windchill/repair-references \
  -H 'Content-Type: application/json' \
  -d '{"document_number": "CAD-000123"}'

# 重置工作区锁定
curl -s -X POST http://localhost:8000/api/windchill/unlock-workspace \
  -H 'Content-Type: application/json' \
  -d '{"workspace_name": "default", "user_name": "zhangsan"}'

# 同步 SolidWorks 自定义属性到 Windchill
curl -s -X POST http://localhost:8000/api/windchill/sync-properties \
  -H 'Content-Type: application/json' \
  -d '{"document_number": "CAD-000123", "direction": "sw_to_windchill"}'
```

### 6.7 批量操作

```bash
# 批量重新发布未成功的 PDF
curl -s -X POST http://localhost:8000/api/windchill/batch-republish \
  -H 'Content-Type: application/json' \
  -d '{"status": "failed", "limit": 50}'

# 批量检查文档参考完整性
curl -s -X POST http://localhost:8000/api/windchill/batch-check-references \
  -H 'Content-Type: application/json' \
  -d '{"document_type": "sldasm", "max_count": 100}'
```

### 6.8 性能监控

```bash
# 查看最近 24 小时的 PDF 发布成功率
curl -s "http://localhost:8000/api/windchill/metrics/publish-rate?hours=24"

# 查看 Worker 资源使用率（CPU/内存）
curl -s http://localhost:8000/api/windchill/metrics/worker-resources

# 查看文件传输延迟
curl -s "http://localhost:8000/api/windchill/metrics/transfer-latency?hours=24"
```

---

## 7. 参考资料

### 7.1 PTC 官方文档

| 编号 | 文档标题 | 说明 |
|------|---------|------|
| 1 | Windchill Help Center: SolidWorks Integration Guide | 官方集成配置指南 |
| 2 | PTC SolidWorks Adapter Installation and Configuration Guide | 适配器安装配置手册 |
| 3 | Windchill Workgroup Manager for SolidWorks User's Guide | WWGM 用户手册 |
| 4 | Windchill File Server Administration Guide | WFS 管理手册 |
| 5 | Windchill Business Administration Guide | 首选项和类型管理 |

### 7.2 PTC 技术文章（CS）

| 编号 | 文章 ID | 标题 | 说明 |
|------|---------|------|------|
| 1 | CS289004 | SolidWorks PDF Publishing Fails After Worker Upgrade | Worker 升级后 PDF 发布失败 |
| 2 | CS258236 | Configuration: SolidWorks Adapter Not Appearing in Add-Ins | 插件未显示 |
| 3 | CS312847 | SolidWorks Large Assembly Performance with Windchill | 大装配体性能 |
| 4 | CS305671 | Troubleshooting Windchill-SolidWorks Connection Issues | 连接问题排查 |
| 5 | CS283490 | SolidWorks Design Table Instance Generation | Design Table 实例生成 |
| 6 | CS296412 | Property Synchronization Between SolidWorks and Windchill | 属性同步 |
| 7 | CS271834 | SolidWorks Configuration Mapping Best Practices | 配置映射最佳实践 |
| 8 | CS324156 | PDF Publishing Fails After SolidWorks Upgrade | 升级后 PDF 发布失败 |
| 9 | CS309874 | Windchill File Server Worker Agent Configuration | Worker Agent 配置 |
| 10 | CS278613 | SolidWorks Reference Handling in Windchill | 参考关系处理 |
| 11 | CS290541 | License Management for SolidWorks Worker | Worker 许可证管理 |
| 12 | CS315023 | Chinese Character Rendering in SW Published PDF | PDF 中文渲染 |

### 7.3 内部相关文档

| 编号 | 文档编号 | 标题 | 说明 |
|------|---------|------|------|
| 1 | PISX-SOP-CAD-001 | Windchill-Creo 集成配置与问题处理指南 | 同类操作参考 |
| 2 | PISX-SOP-CAD-003 | Windchill CAD 文档生命周期管理规范 | 生命周期和版本策略 |
| 3 | PISX-SOP-PLM-001 | Windchill 系统日常运维检查清单 | 系统级维护 |
| 4 | PISX-SOP-ADM-002 | PLM 系统用户权限管理规范 | 权限配置 |

### 7.4 网络资源

- PTC 兼容性矩阵: https://support.ptc.com/apps/compMatrix/
- PTC 技术支持门户: https://support.ptc.com/
- PTC 社区论坛: https://community.ptc.com/t5/SolidWorks/ct-p/solidworks-windchill

---

## 8. 附录

### 附录 A: 适配器安装路径

| 组件 | 默认安装路径 |
|------|-------------|
| Windchill Method Server | `D:\ptc\Windchill` |
| Windchill File Server (WFS) | `D:\ptc\WindchillFS` |
| SW Adapter (WFS 端) | `C:\Program Files\PTC\SWAdapter` |
| SW Adapter (客户端) | `C:\Program Files\PTC\SWAdapter` |
| WWGM (客户端) | `C:\Program Files\PTC\WWGM` |
| Worker Agent | `<WFS_HOME>\agent` |
| Agent 工作目录 | `<WFS_HOME>\agent\work` |

### 附录 B: 日志位置表

| 组件 | 日志路径 | 关键日志文件 |
|------|---------|-------------|
| Windchill Method Server | `<WT_HOME>\logs` | `methodserver.log`, `stdout.log` |
| WFS Server | `<WFS_HOME>\logs` | `wfs.log` |
| Worker Agent | `<WFS_HOME>\agent\logs` | `agent.log` |
| SWWorker | `<WFS_HOME>\agent\logs` | `swworker_*.log` |
| SWDrawingWorker | `<WFS_HOME>\agent\logs` | `swdrawingworker_*.log` |
| WWGM (客户端) | `<USER_HOME>\AppData\Local\Temp\wwgm_logs` | `wwgm_*.log` |
| Windchill 发布日志 | `<WT_HOME>\logs\publish` | `publish_*.log` |
| knowagent 日志 | `docker compose logs backend` | 实时查看 |

### 附录 C: 常用首选项及推荐值

| 首选项完整路径 | 推荐值 | 说明 |
|---------------|--------|------|
| `com.ptc.windchill.cad.worker.PublishSWPDF` | `true` | 启用 SW PDF 发布 |
| `com.ptc.windchill.cad.PDFEmbedFonts` | `true` | 嵌入 PDF 字体 |
| `com.ptc.windchill.cad.PDFExportDPI` | `300` | PDF 输出 DPI |
| `com.ptc.windchill.cad.SWAutoPublishOnCheckin` | `true` | 检入时自动发布 |
| `com.ptc.windchill.cad.SWAllowMultipleConfigurations` | `true` | 允许多个 Configuration |
| `com.ptc.windchill.cad.SWConfigurationMappingRules` | | 配置映射规则（站点级别） |
| `com.ptc.windchill.cad.SWPropertyMapping` | | 属性映射规则 |
| `com.ptc.windchill.cad.SWDrawingTemplateMapping` | | 绘图模板映射 |
| `com.ptc.windchill.cad.cache.max.size` | `4096` | 缓存最大 MB |
| `com.ptc.windchill.cad.upload.timeout` | `1800` | 上传超时（秒） |
| `com.ptc.windchill.cad.download.timeout` | `1800` | 下载超时（秒） |

### 附录 D: 关键注册表路径

| 注册表路径 | 说明 |
|------------|------|
| `HKLM\SOFTWARE\PTC\SolidWorksAdapter\CurrentVersion` | 适配器版本和安装路径 |
| `HKLM\SOFTWARE\PTC\WWGM\CurrentVersion` | WWGM 版本和安装路径 |
| `HKEY_CLASSES_ROOT\CLSID\{00024500-0000-0000-C000-000000000046}` | PTCSolidWorks.AddIn COM 注册 |
| `HKLM\SOFTWARE\Policies\PTC\WWGM` | WWGM 策略设置 |
| `HKCU\SOFTWARE\PTC\WWGM\Preferences` | 用户首选设置 |

### 附录 E: 安装后验证检查清单

安装或升级完成后，逐项检查以下内容（共 20 项）：

| 序号 | 检查项 | 检查方法 | 预期结果 | 状态 |
|------|--------|---------|---------|------|
| 1 | Windchill 服务状态 | 访问管理控制台 | 全部正常运行 | `__` |
| 2 | WFS 服务状态 | `Get-Service WindchillFileServer` | Running | `__` |
| 3 | Worker Agent 注册 | 检查 `agent.log` | 所有 Worker 注册成功 | `__` |
| 4 | SWWorker 可执行 | 检查 `agent.ini` 配置 | 路径正确，文件存在 | `__` |
| 5 | SolidWorks 安装 | 在 WFS 上启动 SW | 正常启动（可后台） | `__` |
| 6 | SW 许可证可用 | 检查许可证服务 | 至少 1 个可用 | `__` |
| 7 | 客户端 WWGM 安装 | 启动 SolidWorks 插件 | 插件列表中显示 | `__` |
| 8 | DLL 注册 | `reg query CLSID` | COM 注册存在 | `__` |
| 9 | 连接测试 | WWGM > Connect | 连接成功 | `__` |
| 10 | 文件检出测试 | 检出一个小零件 | 成功打开可编辑 | `__` |
| 11 | 文件检入测试 | 修改后检入 | 成功上传新版本 | `__` |
| 12 | PDF 发布测试 | 检入工程图 | PDF 自动生成 | `__` |
| 13 | PDF 中文测试 | 发布含中文的工程图 | 中文显示正常 | `__` |
| 14 | Configuration 映射 | 检入多配置零件 | 映射正确 | `__` |
| 15 | Design Table 测试 | 检入含 DT 的零件 | 实例正确生成 | `__` |
| 16 | 属性同步测试 | 修改 SW 属性后检入 | 属性同步至 Windchill | `__` |
| 17 | 参考关系测试 | 检入装配体后查看 | 参考关系完整 | `__` |
| 18 | 大文件传输测试 | 检入 200MB+ 文件 | 传输成功未超时 | `__` |
| 19 | 缓存清理测试 | 退出 WWGM 后检查 | 缓存自动清理 | `__` |
| 20 | 系统日志检查 | 查看所有日志级别 | 无 ERROR/致命错误 | `__` |

---

> **免责声明**：本文档中的命令和配置适用于 Windchill 12.1.x 及 SolidWorks 2021-2024 版本。具体操作请结合实际环境进行调整。部分配置参数在不同版本中可能存在差异，请以对应版本的 PTC 官方文档为准。
>
> **技术支持**：如遇本文档未涵盖的问题，请提交工单至 IT 服务台，或联系 PLM 集成运维团队。
