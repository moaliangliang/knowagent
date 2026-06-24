# Windchill Creo Parametric 集成配置与问题处理指南

| 文档编号 | 版本 | 修订日期 | 制定部门 |
|:---------|:-----|:---------|:---------|
| PISX-SOP-CAD-001 | A1 | 2026-06-24 | 信息化部/研发部 |

---

## 概述

### 文档目的

本文档旨在规范 Creo Parametric 与 Windchill PLM 系统的集成安装、配置、日常运维流程，并为常见集成故障提供标准化的排查和处理步骤。适用于企业内部 Windchill 管理员、CAD 管理员以及 Creo 终端设计人员。

### 架构概述

Creo Parametric 与 Windchill 的集成通过 **Windchill Workgroup Manager (WWGM)** 实现。WWGM 是 PTC 提供的客户端-服务器中间件，使设计人员能够在 Creo 环境中直接与 Windchill 交互，执行检入/检出、版本管理、BOM 同步、发布预览等操作。

整体架构如下：

```
┌──────────────────────────────────────────────────────────┐
│                     设计人员工作站                          │
│  ┌───────────────────────┐                                │
│  │   Creo Parametric     │                                │
│  │   (4.0 ~ 10.0)        │                                │
│  │         │              │                                │
│  │   WWGM Client Plugin  │  ◄── protk.dat / appregistry   │
│  └───────────┬───────────┘                                │
│              │ HTTP/HTTPS + RMI                            │
└──────────────┼────────────────────────────────────────────┘
               │
               ▼
┌──────────────────────────────────────────────────────────┐
│                  Windchill 应用服务器                       │
│  ┌─────────────────────┐  ┌───────────────────────┐      │
│  │   MethodServer      │  │   Apache Tomcat       │      │
│  │   (业务逻辑引擎)      │  │   (HTTP 服务)          │      │
│  └─────────┬───────────┘  └───────────┬───────────┘      │
│            │                          │                    │
│  ┌─────────▼──────────────────────────▼───────────┐      │
│  │           Windchill File Server (WFS)           │      │
│  │          文件上传/下载/版本化存储                  │      │
│  └────────────────────┬───────────────────────────┘      │
│                       │                                    │
│  ┌────────────────────▼───────────────────────────┐      │
│  │              Worker Agent                       │      │
│  │   • Creo 模型 → Creo View (.pvz/.ol) 发布      │      │
│  │   • PDF 生成                                   │      │
│  │   • 缩略图/预览图生成                           │      │
│  └────────────────────────────────────────────────┘      │
└──────────────────────────────────────────────────────────┘
```

### 架构组件说明

| 组件 | 角色 | 说明 |
|:-----|:-----|:------|
| **Creo Parametric** | CAD 设计客户端 | 进行 3D 建模、装配、工程图绘制 |
| **WWGM Client Plugin** | 集成插件 | 嵌入 Creo 中，通过 `appregistry.xml` 注册，处理检入/检出对话框和 Windchill 通信 |
| **MethodServer** | Windchill 业务逻辑引擎 | 处理所有 PDM 业务操作（版本规则、状态机、权限、工作流） |
| **Tomcat / HTTP Server** | Web 服务层 | 提供 Windchill Web UI 和 REST API 端点 |
| **Windchill File Server (WFS)** | 文件存储服务 | 管理 CAD 文件的物理存储、版本化、传输（上传/下载） |
| **Worker Agent** | 后台发布引擎 | 将 Creo 模型转换为 Creo View 轻量化格式（SVG/可视镜像）和 PDF，支持并发队列 |

### 适用版本

| 产品 | 版本范围 |
|:-----|:---------|
| Creo Parametric | 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0 |
| Windchill PDMLink / Windchill | 11.0, 11.1, 12.0, 12.1 |
| Windchill Workgroup Manager | 随 Windchill 介质提供，版本与 Windchill 主版本匹配 |
| Windchill Visualization Services (WVS) | 随 Windchill 介质提供 |
| Java | JDK 11 (Windchill 12.x) / JDK 8 (Windchill 11.x) |

### 通信协议

| 协议 | 用途 | 端口（默认） |
|:-----|:------|:-------------|
| HTTP/HTTPS | WWGM 与 Windchill 的 REST 通信、文件上传下载 | 80/443 (或 7380/9443) |
| RMI | WWGM 客户端与 MethodServer 的 Java RMI 调用 | 1099 (rmi) / 1123 (rmis) |
| IIOP | 嵌入式 ORB 通信（Windchill 内部） | 6839 |

---

## 架构说明

### Windchill Workgroup Manager (WWGM) 工作原理

WWGM 是一个基于 Java 的 Eclipse RCP 插件，嵌入在 Creo Parametric 进程中。当用户在 Creo 中执行"打开来自 Windchill"、"保存到 Windchill"、"检入/检出"等操作时，WWGM 通过以下步骤完成操作：

1. **协议协商**：Creo 通过 `protk.dat` 加载 WWGM 注册的 DLL (如 `proe_wwgm_plugin.dll`)，WWGM 启动 Java 客户端进程。
2. **认证**：WWGM 客户端使用当前 Windchill 会话（通过 SSO 或基本认证）连接 MethodServer。
3. **RMI 调用**：WWGM 通过 RMI 调用 Windchill 核心 API (`wt.method.*`) 执行 PDM 操作。
4. **文件传输**：CAD 文件通过 WFS 传输，支持断点续传和增量传输。

### Windchill File Server (WFS) 详解

WFS 是 Windchill 的文件存储引擎，负责：

- **文件上传**：接收来自 Creo 客户端的 CAD 文件，存储到内容存储区（vault）。
- **文件下载**：将 Windchill 中的 CAD 文件提供给 Creo 或浏览器。
- **版本化存储**：维护文件的多版本历史，支持小版本和大版本迭代。
- **内容审计**：记录文件访问日志。

WFS 以 Windows 服务形式运行（服务名称：`Windchill File Server`），或由 `wfs.exe` 控制器管理。

> 注意：WFS 安装后不会自动启动，必须手动启动 WFS 控制器服务。

### Worker Agent 详解

Worker Agent 是 WVS (Windchill Visualization Services) 的组件，负责后台处理任务：

- **Creo 模型 → Creo View 发布**：将 `.prt/.asm` 文件转换为轻量化可视格式 `.pvz` / `.ol`，供 Creo View 浏览器查看。
- **PDF 生成**：将 Creo 工程图 (`.drw`) 发布为 PDF 文件。
- **缩略图生成**：为 Windchill 浏览器表格中的图标生成预览图。
- **批量发布**：支持多 Worker 并发处理，提高大规模发布效率。

Worker 通过 `agent.ini` 配置文件注册所需的发布类型（shapetype），常见的 shapetype 包括：

| Shapetype | 用途 |
|:-----------|:------|
| `PROE` | Creo Parametric 模型发布（主要） |
| `PROE_PDF` | Creo 工程图 → PDF |
| `PROE_RASTER` | 缩略图/光栅图 |
| `MCAD` | 通用 MCAD 格式 |
| `NX` | Siemens NX 格式 |
| `CATIA` | CATIA V5 格式 |

---

## 安装与配置

### Windchill 端配置

#### 1. WFS 服务安装与启动

**检查 WFS 状态：**

```bash
# 方式一：Windows 服务管理
services.msc
# 查找服务 "Windchill File Server"，检查状态

# 方式二：命令行
sc query "Windchill File Server"
```

**启动 WFS 控制器：**

```bash
# 进入 Windchill 安装目录
cd D:\ptc\Windchill_12.1\Windchill

# 启动 WFS 控制器
bin\wfs start

# 停止 WFS 控制器
bin\wfs stop

# 查看 WFS 状态
bin\wfs status
```

**验证 WFS 是否正常工作：**

- 在 Windchill Web UI 中尝试上传/下载任意文件附件。
- 检查 WFS 日志：`D:\ptc\Windchill_12.1\Windchill\logs\wfs_controller.log`

> WFS 服务不可用的标志性现象：Creo 中"从 Windchill 打开"对话框的文件列表为灰色，无法选择。

#### 2. Worker Agent 配置

Worker Agent 使用 `agent.ini` 文件配置。该文件位于 `Windchill` 安装目录下的 `bin\agent.ini`。

**核心配置参数：**

```ini
[PROE]
; Creo 可执行文件路径
PROE_EXEC = D:\ptc\Creo10.0\Parametric\bin\parametric.exe

; 发布使用的 CAD 工作目录
PROE_DIR = D:\ptc\tmp\agent_cache\proe

; 启动超时时间（秒）
STARTTIME = 120

; 关闭超时时间（秒）
SHUTDOWNTIME = 60

; Worker 并发数（建议不超过 CPU 核心数）
NUMPROCS = 2

; 执行模式（inprocess=在 Worker 进程中运行，减少资源占用）
PROCESS_MODE = inprocess

; Creo 配置 pro 文件路径（可选，可放置 Windchill 特定的 config.pro 选项）
CONFIG_FILE = D:\ptc\Windchill_12.1\Windchill\proe_loadpoint\config.pro

; 缓存目录
PVS_CACHE = D:\ptc\tmp\agent_cache\pvs
```

**验证 Worker Agent 配置：**

```bash
# 列出所有已注册的 Worker
windchill utility wvsagent_admin --list

# 验证 PROE Worker 配置
windchill utility wvsagent_admin --verify --name PROE
```

#### 3. 启动 Worker 并验证

```bash
# 启动所有 Worker
windchill utility wvsagent_admin --start

# 启动特定 Worker
windchill utility wvsagent_admin --start --name PROE

# 停止特定 Worker
windchill utility wvsagent_admin --stop --name PROE

# 重启所有 Worker
windchill utility wvsagent_admin --restart

# 查看 Worker 状态
windchill utility wvsagent_admin --status

# 查看 Worker 日志文件
tail -f D:\ptc\Windchill_12.1\Windchill\logs\agent\PROE_agent.log
```

#### 4. Worker 队列和并发池

Windchill 12.x 支持多 Worker 并发发布。可以通过以下方式配置 Worker 池：

```bash
# 创建多个同类型 Worker 实例
windchill utility wvsagent_admin --create --name PROE_1 --type PROE
windchill utility wvsagent_admin --create --name PROE_2 --type PROE
windchill utility wvsagent_admin --create --name PDF_Worker --type PROE_PDF
```

每个 Worker 实例独立运行，共享发布任务队列。

---

### Creo 端配置

#### 1. 安装 Windchill Workgroup Manager 客户端

**安装方式一（推荐）：从 Windchill 下载安装程序**

1. 打开浏览器访问 Windchill URL：`http://<windchill-host>:<port>/Windchill`
2. 登录后，点击右上角用户菜单 → **实用程序** → **下载 Windchill Workgroup Manager**
3. 选择对应 Creo 版本的安装程序下载并运行
4. 按照安装向导完成安装，确保安装路径与 Creo 路径在同一分区

**安装方式二：从 Windchill 安装介质安装**

1. 从 Windchill 安装介质中找到 `WWGM` 或 `WorkgroupManager` 目录
2. 运行 Setup 程序
3. 选择 Creo 版本和安装路径
4. 完成安装后验证 `appregistry.xml` 是否正确注册

#### 2. 注册 Windchill 服务器

在 Creo 中注册 Windchill 服务器（首次配置）：

1. 启动 Creo Parametric
2. 点击功能区 **工具** → **服务器管理器** 或 **文件** → **管理会话** → **服务器管理器**
3. 点击 **新建服务器**
4. 填写服务器信息：

| 字段 | 说明 | 示例 |
|:-----|:------|:------|
| 服务器名称 | 自定义标识 | Windchill 生产环境 |
| URL | Windchill 服务器地址 | `http://windchill.company.com:7380/Windchill` |
| 描述 | 可选描述 | 研发部 Windchill 服务器 |
| 默认工作区目录 | PTC_WF_ROOT 路径 | `D:\ptc\wf_root` |

5. 点击 **确定** 完成注册
6. 双击新注册的服务器图标，在弹出的认证对话框中输入用户名和密码
7. 验证连接成功后，服务器显示为绿色状态图标

#### 3. 配置工作区 (PTC_WF_ROOT)

工作区是 Creo 本地缓存的 Windchill 文件副本。正确配置 PTC_WF_ROOT 对性能至关重要。

**推荐配置：**

```ini
; 在 config.pro 中设置
PTC_WF_ROOT D:\ptc\wf_root
```

**注意事项：**

- 指定到本地 SSD 以提高文件读写速度
- 不要使用网络路径（如 NAS 或映射盘）
- 建议预留至少 20GB 空余空间
- 定期清理缓存（如每周一次），方法：删除 `PTC_WF_ROOT` 目录下的所有子文件夹和文件（Creo 在下次启动时自动重建）

#### 4. 必要环境变量

在操作系统级别设置以下环境变量（建议设为系统变量，而非用户变量）：

```batch
:: Creo 主目录
set PROE_HOME=D:\ptc\Creo10.0\Parametric

:: PTC 通用工具目录
set PTC_COMMON=D:\ptc\Creo10.0\Common

:: WWGM 临时文件根目录
set PTC_WF_ROOT=D:\ptc\wf_root

:: WWGM 设置文件（可选）
set PTC_WGM_WF_DIR=D:\ptc\wf_root\.wgm

:: 设置语言（确保中文支持）
set PRO_LANG=chs

:: Java 路径（Windchill 12.x 需要 JDK 11+）
set JAVA_HOME=D:\ptc\Creo10.0\Common\jre

:: 路径变量
set PATH=%PTC_COMMON%\x86e_win64\obj;%PROE_HOME%\bin;%PATH%
```

---

### Creo 集成关键配置

#### 1. appregistry.xml 注册 WWGM

WWGM 安装程序会自动修改 `appregistry.xml`。如果需要手动注册，请按以下步骤操作：

**文件位置：**
```
%PROE_HOME%\Common\m030\text\usascii\appregistry.xml
// 或
%PROE_HOME%\Common\m030\x86e_win64\obj\appregistry.xml
```

**关键注册条目（由安装程序自动生成，修复时参考）：**

```xml
<app registry>
  <category name="Windchill Workgroup Manager">
    <application name="WWGM" >
      <menuname value="WWGM" />
      <text value="Windchill Workgroup Manager" />
      <dll value="proe_wwgm_plugin.dll" />
      <envvar name="PTC_WWGM_DIR" value="D:\ptc\WWGM\10.0.0.0" />
      <command_line value="$PTC_WWGM_DIR\bin\proe_wwgm_plugin.dll" />
    </application>
  </category>
</app registry>
```

**问题诊断：**
- 若 `appregistry.xml` 中缺少上述条目，Creo 的"工具"或"文件"菜单下不会出现 Windchill 相关选项。
- 修复方法：重新运行 WWGM 安装程序，选择 **修复**。
- 也可手动添加上述 XML 片段（需管理员权限），但强烈建议使用安装程序。

#### 2. protk.dat 配置

`protk.dat` 是 Creo 的 Pro/TOOLKIT 注册文件，WWGM 也通过该文件加载。

**文件位置：**
```
%PROE_HOME%\Common\m030\text\usascii\protk.dat
```

**标准配置内容：**

```ini
NAME WWGM_Splash
EXEC_FILE $PTC_WWGM_DIR/$PRO_MACHINE_TYPE/obj/WWGM_Splash.exe
TEXT_DIR $PTC_WWGM_DIR/$PRO_MACHINE_TYPE/text
STARTUP dll
REVISION 28
ALLOW_STOP TRUE
DELAY_START FALSE
END

NAME WWGM_Commands
EXEC_FILE $PTC_WWGM_DIR/$PRO_MACHINE_TYPE/obj/WWGM_Commands.exe
TEXT_DIR $PTC_WWGM_DIR/$PRO_MACHINE_TYPE/text
STARTUP dll
REVISION 28
ALLOW_STOP TRUE
DELAY_START FALSE
END
```

**验证方法：**
- 启动 Creo 时观察消息窗口是否出现 `Windchill Workgroup Manager loaded` 或类似信息。
- 若 WWGM 加载失败，Creo 启动日志 (`%TEMP%\trail.txt.*`) 中会包含错误信息。

#### 3. 首选项设置

以下 Creo 首选项 (config.pro) 设置对 Windchill 集成至关重要：

```ini
! 自动检索：打开装配时自动检索所有子件，否则 Creo 仅显示骨架结构
auto_retrieve YES

! 自动刷新：从 Windchill 刷新后自动更新显示
auto_refresh YES

! 自动再生：检入/检出操作后自动再生模型
auto_regenerate YES

! Windchill 工作区根目录
PTC_WF_ROOT D:\ptc\wf_root

! Windchill 临时文件清理策略
PTC_WF_CLEANUP YES

! 设置默认模板目录（Windchill 检入时的模板路径）
pro_material_dir D:\ptc\materials
pro_dtl_setup_dir D:\ptc\dtl
pro_format_dir D:\ptc\formats
pro_symbol_dir D:\ptc\symbols

! 保存对象时同步保存其关联文件
save_objects changed

! 搜索路径（Windchill 工作区搜索）
search_path D:\ptc\wf_root
search_path_file D:\ptc\search.pro

! BOM 相关：控制参数映射到 Windchill BOM
! 定义 Creo 参数 → Windchill 属性的映射
ptc_parameters bom_mass
ptc_parameters bom_description
ptc_parameters bom_material

! Windchill 检入选项
intf2d_out_fit_to_page YES
intf2d_out_scale 1.0

! 发布首选项
pdf_export_scale 1.0
pdf_use_halftone NO
```

**全局 vs 用户级首选项：**

| 优先级 | 配置文件 | 适用范围 |
|:-------|:---------|:----------|
| 1（最高） | 当前模型的 `.pro` 文件 | 单模型 |
| 2 | `config.pro`（Creo 启动目录） | 当前用户 |
| 3 | `config.pro`（Creo 安装目录 `text\`） | 所有用户 |
| 4（最低） | Creo 内置默认值 | 系统 |

> Windchill 集成相关的配置建议放在 Creo 启动目录的 `config.pro` 中（优先级 2），不要放在安装目录的全局配置中，以免影响其他用户。

---

## 功能说明

### 检入/检出 (Check In/Out)

检入/检出是 Creo 与 Windchill 集成最核心的操作流程。

#### 从 Windchill 检出到 Creo 工作区

**操作步骤：**

1. 在 Creo 中，点击 **文件** → **打开来自 Windchill**
2. 在打开的对话框中浏览 Windchill 公共区/项目文件夹
3. 选中要检出的模型，点击 **打开**
4. Creo 自动将文件从 Windchill 下载到本地工作区 (`PTC_WF_ROOT`)
5. 文件在 Windchill 中标记为"检出"状态（其他用户不可修改）

**关键技术细节：**

- Windchill 中的 CAD 文档名称格式通常为 `<零件编号>.prt` 或 `<装配编号>.asm`。
- 检出时 Creo 会同时下载模型的所有子装配和零件（若 `auto_retrieve = YES`）。
- 检出操作不会锁定 Windchill 中该文件的旧版本——它创建了一个新的迭代（小版本）。

#### 修改后检回 Windchill

**操作步骤：**

1. 在 Creo 中完成模型修改
2. 点击 **文件** → **保存到 Windchill**
3. 如果希望作为新小版本（迭代），点击 **检入**
4. 可选择输入检入备注（记录变更原因）
5. 如果需要作为新大版本（修订），使用 **文件** → **修订** 后再检入

**检入选项说明：**

| 选项 | 行为 | 使用场景 |
|:-----|:------|:----------|
| **检入（迭代）** | 创建新小版本（如 A.1 → A.2） | 日常修改，不需要升级成熟度 |
| **修订（版本）** | 创建新大版本（如 A.1 → B.1） | 重大变更，需要走审批流程 |
| **保存但不检入** | 仅保存在工作区，Windchill 不变 | 临时保存，后续仍需修改 |

#### 版本管理

Windchill 使用双重版本管理：

- **迭代 (Iteration)**：小版本号，如 `A.1`, `A.2`, `A.3`。每次检入自动递增。
- **版本 (Version)**：大版本字母，如 `A`, `B`, `C`。通过"修订"操作升级。

**完整版本控制流程：**

```
检出  → 修改 → 检入 → 迭代 A.1
检出  → 修改 → 检入 → 迭代 A.2
修订  → 修改 → 检入 → 版本 B.1 (状态提升为 "已发布")
检出  → 修改 → 检入 → 版本 B.2
```

---

### 发布与预览

#### Worker 后台发布

当 Creo 模型检入 Windchill 后，Worker Agent 在后端自动将 CAD 模型转换为 Creo View 轻量化格式（如 `.pvz`、`.ol`）。

**标准发布流程：**

```
检入完成 → Windchill 事件触发 → WVS 队列接收任务
    → Worker Agent 调度 → Creo 后台启动（Headless）
    → 加载模型 → 发布为 Creo View 格式 → 存储回 Windchill
    → 报告发布状态 → Worker 关闭 Creo 进程
```

**发布状态查看：**

- Windchill Web UI 中，CAD 文档信息页面可以看到"表示"选项卡。
- 表示状态：**等待中** → **处理中** → **成功** / **失败**。
- 若发布失败，点击 "发布失败" 链接可查看错误详情。

#### PDF 发布配置

要启用 Creo 工程图的 PDF 发布，需要额外配置：

**Worker agent.ini 配置（Windchill 端）：**

```ini
[PROE_PDF]
PROE_EXEC = D:\ptc\Creo10.0\Parametric\bin\parametric.exe
PROE_DIR = D:\ptc\tmp\agent_cache\pdf
STARTTIME = 120
NUMPROCS = 1
PROCESS_MODE = inprocess
SHUTDOWNTIME = 60

; PDF 专用配置
PDF_NO_DIALOG = YES
PDF_AUTO_EXPORT = YES
PDF_EXPORT_NO_TEXT = NO
; PDF 超时限制（秒，默认 300）
; 大型工程图可能需要增大
PDF_TIMEOUT = 600
```

**Creo config.pro 中的 PDF 首选项：**

```ini
! PDF 导出分辨率（DPI）
pdf_export_dpi 300

! 是否输出图层信息
pdf_export_layers NO

! 线宽映射
pdf_export_stroke_width 0.001

! 字体嵌入（中文 PDF 必备）
pdf_font_embedding YES

! PDF 颜色输出模式（color / grayscale / monochrome）
pdf_export_color_mode color
```

---

### BOM 同步

#### Creo 装配结构 → Windchill BOM

Creo 装配结构可以同步到 Windchill 形成产品结构 BOM。

**同步机制：**

```
Creo 装配 (.asm)
    ├── 零件 A.prt        →  → Windchill Part A (数量 1)
    ├── 子装 B.asm        →  → Windchill Part B (装配件)
    │   ├── 零件 B1.prt   →  → Windchill Part B1 (数量 2)
    │   └── 零件 B2.prt   →  → Windchill Part B2 (数量 1)
    └── 零件 C.prt        →  → Windchill Part C (数量 1)
```

**操作步骤：**

1. 在 Creo 中打开装配模型
2. 点击 **文件** → **保存到 Windchill**
3. 在"保存"对话框中选择 **更新 BOM 结构**
4. 系统自动将 Creo 装配中的子件映射到 Windchill 物料（Parts）
5. 基于 BOM 差异分析，生成添加/删除/修改操作列表
6. 确认后执行 BOM 同步

#### 参数映射

Creo 参数自动映射到 Windchill 物料属性。映射规则在首选项中配置：

```ini
! Creo 参数 → Windchill Part 属性映射
ptc_parameters bom_mass              → wt.part.WTPart.mass_property.mass
ptc_parameters bom_description       → wt.part.WTPPart.description
ptc_parameters bom_material          → wt.part.WTPPart.defaultMaterial
ptc_parameters bom_cost              → wt.part.WTPPart.standardCost
ptc_parameters bom_vendor            → wt.part.WTPPart.vendorInfo (自定义属性)
```

**自定义属性映射：**

如果企业使用了 Windchill 的自定义属性（IBA），在 WWGM 首选项中需要额外配置：

```ini
! Windchill 自定义 IBA 映射
ptc_parameters bom_zh_name           → ComTrrdcZWMC (中文名称)
ptc_parameters bom_en_name           → ComTrrdcYWMC (英文名称)
ptc_parameters bom_drawing_type      → ComTrrdcTULX (图类型)
```

> 注意：自定义属性映射需要在 Windchill 端先完成 IBA 定义，然后在 WWGM 首选项中注册映射关系。

---

## 常见问题与处理

### 问题汇总表

| 编号 | 问题 | 原因 | 解决方法 |
|:-----|:------|:------|:----------|
| Q01 | WFS 服务不可用，Windchill 文件列表灰色 | WFS 控制器服务未启动 | 启动 WFS 控制器：`bin\wfs start` |
| Q02 | Creo 无法连接 Windchill | appregistry.xml 配置缺失或错误 | 重新运行 WWGM 安装程序修复，或手动验证 appregistry.xml |
| Q03 | 工作区无法初始化或检入报错 | PTC_WF_ROOT 缓存损坏或磁盘满 | 清空 PTC_WF_ROOT 目录，确保 20GB+ 剩余空间 |
| Q04 | 检入失败，Timeout 或 500 错误 | 网络超时、权限不足、文件过大 | 检查网络连接，确认用户有写入权限，拆分大型装配体 |
| Q05 | 发布失败，Worker 报错 | Worker 未配置、Creo 启动超时、starttime 不足 | 增大 STARTTIME（建议 120-180），检查 PROE_EXEC 路径 |
| Q06 | BOM 不匹配，数量/参数错误 | Creo 参数映射未配置或映射错误 | 检查 `ptc_parameters` 配置，确认自定义 IBA 映射 |
| Q07 | "Executable Not Safe" 错误 | Worker 调用的 exe 不在 wvs.properties 白名单 | 在 wvs.properties 中添加 exe 到白名单 |
| Q08 | PDF 生成乱码 | Windchill 服务器缺少中文字体 | 在 Windchill 服务器安装 Windows 中文字体包，配置 font.properties |
| Q09 | 大型装配体发布/检入性能慢 | Worker JVM 内存不足，或 NUMPROCS 过高 | 调整 Worker JVM 参数（-Xmx），降低 NUMPROCS 为 1 或 2 |
| Q10 | 防病毒软件导致操作异常 | creoagent.exe 或 proe_wwgm_plugin.dll 被拦截 | 将 Creo 和 WWGM 目录加入防病毒白名单 |
| Q11 | Creo 启动时 Windchill 菜单不显示 | protk.dat 被覆盖或丢失 | 检查 protk.dat 中的 WWGM 条目，从备份恢复 |
| Q12 | 检入后 Windchill 中看不到新版本 | WWGM 客户端版本与 Windchill 服务器版本不兼容 | 确保客户端 WWGM 版本与服务器 Windchill 版本匹配 |
| Q13 | Worker 发布队列堆积 | NuMPROCS 太小，或 Worker 进程崩溃 | 增加 NUMPROCS，重启 Worker，检查 agent.log 中的崩溃信息 |
| Q14 | Creo View 预览看不到中文 | Windchill 端缺少中文字体或 Creo View 字体配置 | 在 Windchill 服务器安装中文字体，重启 Creo View 服务 |
| Q15 | OData API CSRF 错误 | CSRF Nonce 过期或未正确传递 | 确保所有写操作在请求头中携带 CSRF_NONCE，且 NONE 在每次操作后刷新 |

---

### 详细排查步骤

#### Q01: WFS 服务不可用

**现象：** Windchill Web UI 中的文件附件无法上传/下载；Creo 的"从 Windchill 打开"对话框中文件列表显示为灰色不可选。

**排查步骤：**

```bash
# Step 1: 检查 WFS 服务状态
cd D:\ptc\Windchill_12.1\Windchill
bin\wfs status

# Step 2: 如果未启动，启动 WFS
bin\wfs start

# Step 3: 检查 WFS 日志文件
type logs\wfs_controller.log

# Step 4: 如果是 Windows 服务，确保服务设置为自动启动
sc config "Windchill File Server" start= auto
```

**常见原因：** Windchill 服务器重启后 WFS 控制器未随系统自动启动。

#### Q02: Creo 无法连接 Windchill

**现象：** 在 Creo 中点击"打开来自 Windchill"时，连接失败或弹窗显示"无法连接到 Windchill 服务器"。

**排查步骤：**

```bash
# Step 1: 从浏览器检查 Windchill 是否可访问
# 在浏览器中输入 Windchill URL
http://<windchill-server>:<port>/Windchill

# Step 2: 检查 appregistry.xml 中的 WWGM 条目
# 确认 PTC_WWGM_DIR 路径存在且正确
type "%PROE_HOME%\Common\text\usascii\appregistry.xml" | grep "WWGM"  # [Windows: findstr]

# Step 3: 检查 protk.dat
type "%PROE_HOME%\Common\text\usascii\protk.dat" | grep "WWGM"  # [Windows: findstr]

# Step 4: 测试网络连通性
ping <windchill-server>
telnet <windchill-server> <port>
```

**修复：** 若 `appregistry.xml` 或 `protk.dat` 缺失 WWGM 条目，请重新运行 WWGM 安装程序选择修复选项。

#### Q05: 发布失败 Worker 报错

**现象：** CAD 文档检入后，表示（Representation）状态始终为"等待中"或变为"失败"。

**查看错误信息：**

```bash
# Step 1: 查看 Worker Agent 日志
tail -100 D:\ptc\Windchill_12.1\Windchill\logs\agent\PROE_agent.log

# Step 2: 查看 WVS 日志
tail -100 D:\ptc\Windchill_12.1\Windchill\logs\wvs.log

# Step 3: 检查 Worker 状态
windchill utility wvsagent_admin --status
```

**常见错误及修复：**

| 日志中的错误 | 原因 | 修复 |
|:------------|:------|:------|
| `Timeout waiting for PROE to start` | Creo 启动超时 | 增大 `agent.ini` 中的 `STARTTIME = 180` |
| `PROE_EXEC not found` | Creo 路径错误 | 检查 `agent.ini` 中的 `PROE_EXEC` 路径 |
| `License checkout failed` | 发布用 Creo 许可证不足 | 申请额外的 Creo 许可证用于 Worker |
| `Out of memory` | Worker JVM 内存不足 | 在 Windchill 启动脚本中增加 JVM 堆内存 |
| `Unable to load model` | CAD 模型损坏或版本不兼容 | 在 Creo 中重新生成后检入 |

#### Q08: PDF 生成乱码

**现象：** Worker 生成的 PDF 文件中中文显示为乱码或方框。

**解决方案：**

1. **在 Windchill 服务器上安装中文字体：**
   - 从 Windows 字体目录复制中文字体（如 SimSun.ttf, Microsoft YaHei.ttf）
   - 复制到 Creo 安装目录的字体文件夹：
     ```
     D:\ptc\Creo10.0\Common\m030\i486_nt\font\
     ```
   - 或复制到 Worker agent 的 Creo 加载点目录

2. **在 Windchill 服务器添加字体映射：**
   编辑或创建 `D:\ptc\Windchill_12.1\Windchill\proe_loadpoint\text\usascii\font.properties`：
   ```properties
   # 映射 Creo 标准字体到 Windows 中文字体
   font = SimSun
   font = Microsoft YaHei
   
   # 指定默认字体别名
   font = SimSun, SimSun.ttf
   font = Microsoft YaHei, msyh.ttf
   ```

3. **重启 Worker 使配置生效：**
   ```bash
   windchill utility wvsagent_admin --restart --name PROE_PDF
   ```

---

## knowagent 运维命令

以下命令适用于通过 knowagent AI Agent 进行 Windchill 日常运维（部署于 Windchill 服务器环境中）。

### Worker Agent 状态查询

```bash
# 查询所有注册 Worker 的当前状态
windchill_worker_agent_status()
```

**预期输出：**

```
Worker Name    Type     Status    PID     Last Heartbeat
─────────────  ───────  ────────  ─────── ─────────────
PROE           PROE     RUNNING   18472   2026-06-24 14:32:15
PROE_PDF       PROE_PDF RUNNING   20351   2026-06-24 14:32:10
```

### Worker Agent 控制

```bash
# 重启指定 Worker
windchill_worker_control(action="restart", name="PROE", host="windchill-svr")

# 启动指定 Worker
windchill_worker_control(action="start", name="PROE_PDF", host="windchill-svr")

# 停止指定 Worker
windchill_worker_control(action="stop", name="PROE", host="windchill-svr")
```

### 日志查看

```bash
# 查看 WVS 日志中的 ERROR 级别信息
windchill_view_log(filename="wvs.log", search="ERROR", lines=50)

# 查看 Worker Agent 日志
windchill_view_log(filename="PROE_agent.log", search="Timeout|Error|Exception")

# 查看 WFS 日志
windchill_view_log(filename="wfs_controller.log", search="ERROR")
```

---

## 参考资料

### 官方文档

| 编号 | 文档名称 | 说明 |
|:-----|:---------|:------|
| 1 | *PTC Creo Parametric/Windchill Integration Guide* | Creo 与 Windchill 集成官方指南，包含 WWGM 安装与配置 |
| 2 | *PTC Windchill Visualization Services Installation and Configuration Guide* | WVS 安装配置指南，包含 Worker Agent 详细配置 |
| 3 | *PTC Windchill File Server Administration Guide* | WFS 管理指南 |
| 4 | *PTC Windchill Workgroup Manager Installation Guide* | WWGM 客户端安装指南 |

### PTC 技术支持文章

| 编号 | 标题 | 内容 |
|:-----|:------|:------|
| CS384354 | WWGM Creo connection issues after upgrade | WWGM 升级后连接问题 |
| CS50545 | Worker Agent fails to start Creo for publishing | Worker 启动 Creo 发布失败 |
| CS131176 | PDF Generation - Chinese characters not displayed | PDF 中文乱码处理 |
| CS163317 | WFS greyed out file list | WFS 不可用导致文件列表灰色 |
| CS227019 | BOM synchronization discrepancy | BOM 同步不一致问题 |

### 日志文件位置汇总

| 日志文件 | 路径 | 用途 |
|:---------|:------|:------|
| WFS 控制器日志 | `%WT_HOME%\logs\wfs_controller.log` | WFS 服务状态 |
| Worker Agent 日志 | `%WT_HOME%\logs\agent\<WorkerName>_agent.log` | Worker 发布状态 |
| WVS 日志 | `%WT_HOME%\logs\wvs.log` | 发布任务调度记录 |
| MethodServer 日志 | `%WT_HOME%\logs\methodserver.log` | 业务操作日志 |
| Tomcat 日志 | `%WT_HOME%\logs\stdout.log` | HTTP 服务日志 |
| Creo 启动日志 | `%TEMP%\trail.txt.*` | WWGM 插件加载记录 |

> 注：`%WT_HOME%` 指 Windchill 安装目录，通常为 `D:\ptc\Windchill_12.1\Windchill`。

---

## 附录

### 附录A: 配置清单

以下清单适用于首次部署或故障排查时的配置核查。

#### Windchill 端配置清单

| # | 检查项 | 正常状态 | 检查结果 |
|:--|:-------|:---------|:----------|
| 1 | WFS 服务 (Windchill File Server) | 正在运行 | [ ] |
| 2 | WFS 控制器 | 已启动 (`wfs status` 显示 running) | [ ] |
| 3 | Worker Agent (PROE type) | 已注册且运行中 | [ ] |
| 4 | Worker Agent (PROE_PDF type) | 已注册且运行中 | [ ] |
| 5 | `agent.ini` 中 PROE_EXEC 路径 | 指向正确的 Creo Parametric.exe | [ ] |
| 6 | `agent.ini` 中 STARTTIME | >= 120 秒 | [ ] |
| 7 | Creo 许可证可用 | Worker 可获取许可证 | [ ] |
| 8 | Windchill 中文字体 | 已安装中文字体包 | [ ] |
| 9 | wvs.properties 白名单 | creoagent.exe 在白名单中 | [ ] |
| 10 | Tomcat 服务 | 运行中 | [ ] |

#### Creo 端配置清单

| # | 检查项 | 正常状态 | 检查结果 |
|:--|:-------|:---------|:----------|
| 1 | WWGM 客户端已安装 | 版本与 Windchill 匹配 | [ ] |
| 2 | appregistry.xml | 包含 WWGM 条目 | [ ] |
| 3 | protk.dat | 包含 WWGM 条目 | [ ] |
| 4 | PTC_WF_ROOT 环境变量 | 设置到本地 SSD 目录 | [ ] |
| 5 | PTC_WF_ROOT 目录 | 存在且有 >20GB 剩余空间 | [ ] |
| 6 | config.pro 集成设置 | auto_retrieve=YES, auto_refresh=YES | [ ] |
| 7 | 服务器注册 | Creo 中已注册 Windchill 服务器 | [ ] |
| 8 | 网络连通性 | 可以 ping 通 Windchill 服务器 | [ ] |
| 9 | 防火墙端口 | 7380/9443 (HTTP) 和 1099 (RMI) 已开放 | [ ] |
| 10 | 防病毒白名单 | Creo 和 WWGM 目录已排除 | [ ] |

### 附录B: 日志文件位置

| 组件 | 默认路径 |
|:------|:---------|
| Windchill 安装根目录 | `D:\ptc\Windchill_12.1\Windchill` |
| Creo 安装目录 | `D:\ptc\Creo10.0\Parametric` |
| WWGM 安装目录 | `D:\ptc\WWGM\10.0.0.0` |
| Workgroup Manager 缓存 | `D:\ptc\wf_root\.wgm` |
| Worker 缓存目录 | `D:\ptc\tmp\agent_cache\` |
| Windchill 日志目录 | `%WT_HOME%\logs\` |
| Worker 日志目录 | `%WT_HOME%\logs\agent\` |
| Creo 轨迹文件 | `%TEMP%\trail.txt.*` |
| WFS 缓存 | `%WT_HOME%\filevault\` |

### 附录C: 常用首选项表

下表整理了 Creo-Windchill 集成相关的关键首选项。

| 首选项 | 推荐值 | 说明 |
|:--------|:------|:------|
| `auto_retrieve` | YES | 打开装配时自动检索所有子件 |
| `auto_refresh` | YES | 从 Windchill 刷新后自动更新显示 |
| `auto_regenerate` | YES | 检入/检出后自动再生模型 |
| `save_objects` | changed | 保存时仅保存修改过的对象 |
| `PTC_WF_ROOT` | 本地 SSD 路径 | Windchill 工作区根目录 |
| `PTC_WF_CLEANUP` | YES | 允许清理工作区缓存 |
| `ptc_parameters bom_mass` | 无默认值 | 质量参数映射到 Windchill 属性 |
| `ptc_parameters bom_material` | 无默认值 | 材料参数映射到 Windchill 属性 |
| `pdf_export_dpi` | 300 | PDF 导出分辨率 |
| `pdf_font_embedding` | YES | PDF 字体嵌入（中文必需） |
| `intf2d_out_fit_to_page` | YES | 2D 输出适配页面 |
| `search_path` | PTC_WF_ROOT | 搜索路径指向工作区 |

### 附录D: 故障诊断快速检查清单

当遇到集成问题时，按以下顺序快速排查：

```
[ 1 ] Windchill 服务器是否运行正常？
        ↓ 是
[ 2 ] WFS 服务是否已启动？
        ↓ 是
[ 3 ] Worker Agent 状态是否为 RUNNING？
        ↓ 是
[ 4 ] 从浏览器访问 Windchill Web UI 正常？
        ↓ 是
[ 5 ] Creo 中 Windchill 菜单是否存在？
        ↓ 是
[ 6 ] PTC_WF_ROOT 目录是否足够空间？
        ↓ 是
[ 7 ] 检查最近操作的用户权限是否足够？
        ↓ 全部通过
    → 查看具体日志文件定位错误
```

---

> **文档修订记录**
>
> | 版本 | 日期 | 修订内容 | 修订人 |
> |:-----|:------|:---------|:-------|
> | A1 | 2026-06-24 | 初版发布，涵盖 WWGM 集成架构、安装配置、功能说明、常见问题 | knowagent |
