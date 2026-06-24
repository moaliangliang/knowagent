# Windchill 系统安装指南

## 概述

- **文档编号**: PISX-SOP-SYS-001
- **版本**: A3
- **分类**: 系统管理
- **编写日期**: 2026-06-24
- **用途**: 指导运维工程师完成 Windchill PDMLink 系统的新装、增量安装和升级安装
- **适用场景**:
  - 新部署 Windchill 10.x / 11.x / 12.x / 13.x 系列版本
  - 在已有环境中安装附加模块（如 Windchill PartsLink、Option & Variants）
  - 从开发/测试环境克隆到生产环境后执行 rehost 安装
- **前置条件**:
  - 已获取 PTC 官方安装介质 ISO 或解压目录
  - 已准备对应版本的 PTC Solution Installer (PSI) 程序
  - 服务器 OS 已安装并完成网络配置（主机名、hosts、DNS）
  - 数据库（Oracle 或 SQL Server）已部署并可连通
  - 已为 Windchill 创建操作系统的专用服务账户
  - 具备数据库 DBA 权限及服务器 root/Administrator 权限
- **相关 knowagent 工具**:
  - `/windchill-status` — 检查 Windchill 服务器实时状态
  - `/windchill-check` — 验证 Windchill 安装完整性
  - `/health` — 平台整体健康检查
- **参考文档**:
  - PTC Windchill Installation Guide (随版本提供)
  - PTC Solution Installer (PSI) Guide
  - [Windchill-集群安装配置指南.md](./Windchill-集群安装配置指南.md)
  - [Windchill-克隆系统SOP.md](./Windchill-克隆系统SOP.md)
  - [Windchill-RehostSOP.md](./Windchill-RehostSOP.md)

---

## 1. 系统架构

### 1.1 Windchill 逻辑架构

```
┌──────────────────────────────────────────────────────────────────┐
│                         客户端层 (Client Tier)                     │
│   Web 浏览器  │  Creo/CAD 客户端  │  Java API  │  WRS OData     │
└────────────────────────────────┬─────────────────────────────────┘
                                 │ HTTP / HTTPS
┌────────────────────────────────┼─────────────────────────────────┐
│  Web 服务器层 (Web/Presentation Tier)                          │
│   Apache HTTP Server / IIS (反向代理)                            │
│   └── Tomcat Servlet Container (Windchill 应用)                  │
│         ├── Windchill Servlet (servlet/Windchill)               │
│         ├── WRS (Windchill REST Services)                        │
│         └── Help Center / MethodServer 管理界面                  │
└────────────────────────────────┬─────────────────────────────────┘
                                 │ RMI / JMS
┌────────────────────────────────┼─────────────────────────────────┐
│  业务逻辑层 (Business Logic Tier)                                │
│   MethodServer (windchill.exe)  — 核心Bootstrap进程              │
│      ├── 用户管理 / Session 管理                                 │
│      ├── 工作流引擎 (Workflow Engine)                            │
│      ├── 生命周期管理 (Lifecycle Manager)                        │
│      ├── 文档管理 / CAD 集成                                     │
│      ├── BOM 管理                                                │
│      └── 队列处理器 (Queue Processor)                            │
│   Background MethodServer (异步任务)                             │
│   └── Worker MethodServer (邮件发送、发布、索引)                  │
└────────────────────────────────┬─────────────────────────────────┘
                                 │ JDBC │ JCA
┌────────────────────────────────┼─────────────────────────────────┐
│  数据层 (Data Tier)                                             │
│   ┌───────────────────┐  ┌──────────────────┐                   │
│   │  Oracle / SQL Server│  │  文件保险库 Vault  │                   │
│   │  (业务数据 + Windchill│  │  (NAS/SAN/本地磁盘) │                   │
│   │   元数据 + 索引)     │  │  存储CAD文件+附件   │                   │
│   └───────────────────┘  └──────────────────┘                   │
│   ┌───────────────────┐                                        │
│   │  Solr / Lucene     │                                        │
│   │  (全文搜索索引)     │                                        │
│   └───────────────────┘                                        │
└──────────────────────────────────────────────────────────────────┘
```

### 1.2 安装流程总览

```
检查环境 → 准备数据库 → 安装PSI → 选择模块 → 配置参数 → 安装 → 验证
   ↓           ↓           ↓         ↓          ↓         ↓       ↓
  OS检查     建表空间    安装PSI    选模块     填参数    安装     测试
  JDK检查    建用户      配置PSI                              check
  hosts      授权        下载包                              启动验证
```

### 1.3 核心服务组件

| 组件 | 说明 | 端口 |
|:-----|:------|:-----|
| Windchill Servlet | Web 应用，处理用户 HTTP 请求 | 8080 (Tomcat) |
| MethodServer | 核心业务引擎，Windchill 主进程 | RMI 动态 |
| Background MS | 后台异步任务处理器 | RMI 动态 |
| Queue Processor | 队列调度器 | RMI 动态 |
| Apache/IIS | 反向代理、SSL 终结 | 80 / 443 |
| Oracle 数据库 | 数据持久化 | 1521 |
| Solr Server | 全文搜索索引服务 | 8983 |
| WRS (REST) | OData REST API 服务 | Tomcat 集成 |

---

## 2. 环境准备

### 2.1 硬件最低要求

| 部署规模 | CPU | 内存 | 磁盘 | 适用场景 |
|:----------|:----|:-----|:-----|:---------|
| 开发/测试 | 4 vCPU | 16 GB | 200 GB | 功能验证、开发调试 |
| 小规模产线 | 8 vCPU | 32 GB | 500 GB | 50-200 用户 |
| 中规模 | 16 vCPU | 64 GB | 1 TB | 200-500 用户 |
| 大规模 | 32+ vCPU | 128+ GB | 2+ TB | 500+ 用户 |

### 2.2 操作系统要求

**Windows Server**:
```bash
# 建议版本：Windows Server 2016 / 2019 / 2022 (64-bit)
# 开启必要的 Windows 功能：
#   - 应用程序服务器 (Application Server)
#   - Web 服务器 (IIS) — 如果使用 IIS 反向代理
# 关闭：
#   - Windows UAC (用户账户控制) — 建议关闭
#   - Windows Defender Real-time — 按需配置例外目录

# 关闭防火墙测试（生产环境按需开放端口）：
netsh advfirewall set allprofiles state off
```

**Linux (RHEL/CentOS 7/8)**:
```bash
# 检查操作系统版本
cat /etc/redhat-release

# 检查内核参数
sysctl kernel.shmmax     # 应 >= 物理内存的 1/2
sysctl kernel.sem        # 至少 250 32000 100 128

# 安装必要的基础依赖
yum install -y ksh gcc-c++ libaio-devel compat-libstdc++-33
yum install -y glibc-devel glibc-headers
yum install -y unzip zip xz wget

# 禁用 SELinux
setenforce 0
sed -i 's/^SELINUX=enforcing/SELINUX=disabled/' /etc/selinux/config

# 配置系统限制 (limits.conf)
cat >> /etc/security/limits.conf << 'EOF'
windchill   soft   nofile   65536
windchill   hard   nofile   131072
windchill   soft   nproc    20480
windchill   hard   nproc    40960
windchill   soft   stack    10240
windchill   hard   stack    32768
EOF
```

### 2.3 Java 环境

```bash
# Windchill 11.x / 12.x 需要 Java 11 (OpenJDK 或 PTC 提供的 JDK)
# Windchill 10.x 需要 Java 8

# 检查 Java 版本
java -version

# 设置 JAVA_HOME
export JAVA_HOME=/usr/java/jdk-11.0.21
export PATH=$JAVA_HOME/bin:$PATH

# 验证
echo $JAVA_HOME
java -version
```

### 2.4 主机名与网络

```bash
# 检查主机名
hostname
hostname -f   # 必须返回 FQDN（完全限定域名）

# 配置 /etc/hosts（必须包含本机 IP 和 FQDN）
cat /etc/hosts
127.0.0.1   localhost localhost.localdomain
192.168.1.100 wc-server.domain.com wc-server

# 测试网络连通性
ping -c 3 wc-server.domain.com
ping -c 3 <数据库服务器IP>
```

### 2.5 数据库准备（Oracle 示例）

Windchill 支持 Oracle 和 SQL Server。以下以 Oracle 19c 为例：

```sql
-- 1. 创建表空间
CREATE SMALLFILE TABLESPACE "WINDCHILL_DATA"
  DATAFILE '/u01/oradata/WCDB/WINDCHILL_DATA01.dbf' SIZE 10G
  AUTOEXTEND ON NEXT 1G MAXSIZE UNLIMITED
  LOGGING EXTENT MANAGEMENT LOCAL SEGMENT SPACE MANAGEMENT AUTO;

CREATE SMALLFILE TABLESPACE "WINDCHILL_INDEX"
  DATAFILE '/u01/oradata/WCDB/WINDCHILL_INDEX01.dbf' SIZE 5G
  AUTOEXTEND ON NEXT 512M MAXSIZE UNLIMITED
  LOGGING EXTENT MANAGEMENT LOCAL SEGMENT SPACE MANAGEMENT AUTO;

-- 2. 创建 Windchill 数据库用户
CREATE USER "WINDCHILL" PROFILE "DEFAULT"
  IDENTIFIED BY "Windchill123"
  DEFAULT TABLESPACE "WINDCHILL_DATA"
  TEMPORARY TABLESPACE "TEMP"
  ACCOUNT UNLOCK;

-- 3. 授权
GRANT "CONNECT" TO "WINDCHILL";
GRANT "RESOURCE" TO "WINDCHILL";
GRANT "DBA" TO "WINDCHILL";     -- 安装期间需要 DBA，安装后可以回收

ALTER USER "WINDCHILL" QUOTA UNLIMITED ON "WINDCHILL_DATA";
ALTER USER "WINDCHILL" QUOTA UNLIMITED ON "WINDCHILL_INDEX";

-- 4. 配置数据库字符集（必须是 AL32UTF8）
SELECT parameter, value FROM nls_database_parameters
  WHERE parameter IN ('NLS_CHARACTERSET', 'NLS_NCHAR_CHARACTERSET');

-- 如果字符集不是 AL32UTF8，需要重建数据库或重新配置
```

### 2.6 文件系统准备

```bash
# Windchill 根目录（建议 100 GB 以上）
mkdir -p /ptc/Windchill_12.1
mkdir -p /ptc/installer_archive    # PSI 安装包存放目录
mkdir -p /ptc/stage                # 安装临时目录

# 保险库存储目录（建议单独挂载 NAS 或大容量磁盘）
mkdir -p /vault/default
mkdir -p /vault/db_backup
mkdir -p /vault/windchill_backup

# 设置文件保险库所有权
chown -R windchill:windchill /ptc
chown -R windchill:windchill /vault

# 检查磁盘空间
df -h /ptc /vault
```

## 3. PTC Solution Installer (PSI) 安装

### 3.1 获取 PSI

PSI 是 Windchill 安装的核心工具。从 PTC 官方网站下载对应版本的 PSI 安装包：

```bash
# PSI 通常包含在 Windchill 安装 ISO 中
# 挂载 ISO 或解压安装包
mount -o loop /opt/iso/Windchill_12.1.2.0.iso /mnt/iso
# 或
unzip Windchill_12.1.2.0.zip -d /ptc/stage
```

### 3.2 安装 PSI

**Windows**:
```bash
# 以管理员身份运行
D:\installer\PSI\setup.exe
```
根据向导完成安装，默认安装到 `C:\Program Files\PTC\SolutionInstaller`。

**Linux**:
```bash
# 执行 PSI 的自解压安装
cd /ptc/stage
./Windchill_12.1.2.0/installer/setup_unix.sh

# 或使用静默安装（推荐）
cat > /tmp/psi_silent.properties << 'EOF'
INSTALLER_UI=SILENT
USER_INSTALL_DIR=/ptc/SolutionInstaller
CHOSEN_FEATURE_LIST=SolutionInstaller Feature
EOF

./Windchill_12.1.2.0/installer/setup_unix.sh -f /tmp/psi_silent.properties
```

### 3.3 PSI 命令行验证

```bash
# 检查 PSI 是否安装成功
/ptc/SolutionInstaller/setup.sh --version

# 启动 PSI 图形界面（需要 X11 Forwarding 或 VNC）
/ptc/SolutionInstaller/setup.sh &
```

---

## 4. Windchill 模块安装

### 4.1 PSI 启动与向导

1. 启动 PSI：
   ```bash
   # Windows
   "C:\Program Files\PTC\SolutionInstaller\setup.exe"
   
   # Linux
   /ptc/SolutionInstaller/setup.sh &
   ```

2. 选择安装模式：**Install Products** → **New Installation**

3. 选择安装产品包（Solution Package）：指向 Windchill 安装介质的 `cdroot` 目录

### 4.2 选择模块

根据需求勾选以下核心模块：

| 模块 | 说明 | 必须 |
|:-----|:------|:----:|
| Windchill PDMLink | Windchill 核心 | 是 |
| Windchill PartsLink | 零件分类管理 | 按需 |
| Windchill Option & Variants | 产品配置管理 | 按需 |
| Windchill ProjectLink | 项目管理 | 按需 |
| Windchill Supplier Management | 供应商管理 | 按需 |
| Windchill MPMLink | 工艺路线管理 | 按需 |
| Windchill PDMLink - CAD Data Management | CAD 数据管理 | 按需 |
| Windchill Workgroup Manager | CAD 集成 | 按需 |
| Windchill Visualization Services (WVS) | 可视化服务 | 按需 |
| Windchill REST Services (WRS) | REST API 服务 | 建议安装 |
| Help Center | 帮助中心 | 按需 |

### 4.3 核心配置参数

在 PSI 安装向导中，需要填写以下关键参数：

**数据库连接参数**:
| 参数 | 说明 | 示例值 |
|:-----|:------|:--------|
| Database Type | 数据库类型 | Oracle |
| Database Server | 数据库服务器 | wc-db.domain.com |
| Database Port | 数据库端口 | 1521 |
| Database SID / Service Name | 数据库实例名 | WCDB |
| Database User | 数据库用户名 | WINDCHILL |
| Database Password | 数据库密码 | Windchill123 |
| Database Tablespace | 数据表空间 | WINDCHILL_DATA |
| Index Tablespace | 索引表空间 | WINDCHILL_INDEX |

**Web 服务器参数**:
| 参数 | 说明 | 示例值 |
|:-----|:------|:--------|
| Web Server Type | Web 服务器类型 | Apache / IIS |
| Host Name | 服务器主机名 | wc-server.domain.com |
| HTTP Port | HTTP 端口 | 8080 |
| SSL Port | HTTPS 端口 | 8443 (Tomcat) |
| Method Server RMI Ports | MethodServer RMI 端口 | 默认自动分配 |

**文件保险库参数**:
| 参数 | 说明 | 示例值 |
|:-----|:------|:--------|
| Vault Root Directory | 保险库根目录 | /vault/default |
| Site Name | 站点名称 | 主站点 |

**管理员账户**:
| 参数 | 说明 | 默认值 |
|:-----|:------|:--------|
| Admin User Name | 管理员用户名 | wcadmin |
| Admin Password | 管理员密码 | （自行设定） |

### 4.4 静默安装 (Silent Installation)

对于生产环境的自动化部署，推荐使用静默安装方式：

```bash
# 1. 准备静默安装属性文件
cat > /ptc/install_silent.properties << 'EOF'
# Windchill 12.1 Silent Install Properties
ENGINE_NAME=Windchill
WT_HOME=/ptc/Windchill_12.1
WT_DB_CONNECT=windchill:oracle:thin:@wc-db.domain.com:1521:WCDB
WT_DB_USER=WINDCHILL
WT_DB_PASSWORD=Windchill123
WT_DB_TABLESPACE=WINDCHILL_DATA
WT_DB_INDEX_TABLESPACE=WINDCHILL_INDEX
WT_APACHE_HTTP_PORT=8080
WT_APACHE_SSL_PORT=8443
WT_ADMIN_USER=wcadmin
WT_ADMIN_PASSWORD=wcadmin123
WT_VAULT_ROOT=/vault/default
WT_INSTALL_VIS=True
WT_INSTALL_WRS=True
WT_INSTALL_HELP=False
WT_LICENSE_SERVER=lic-server.domain.com
EOF

# 2. 执行静默安装
/ptc/SolutionInstaller/setup.sh \
  -silent \
  -options /ptc/install_silent.properties \
  -installFrom /ptc/stage/Windchill_12.1.2.0/cdroot
```

### 4.5 安装过程监控

安装过程通常需要 30-120 分钟，取决于服务器性能和所选模块数量：

```bash
# 查看安装日志（实时监控）
tail -f /ptc/Windchill_12.1/logs/install.log

# 检查 MethodServer 是否已启动
ps aux | grep windchill

# 查看 MethodServer 日志（安装完成后自动启动时）
tail -f /ptc/Windchill_12.1/logs/methodserver.log
```

---

## 5. 安装后配置

### 5.1 首次启动验证

```bash
# 方法 1：通过命令控制台启动 MethodServer
cd /ptc/Windchill_12.1/bin
./windchill start

# 方法 2：通过 Windows 服务启动
# services.msc → Windchill Method Server → 启动

# 查看服务状态
./windchill status

# 预期输出：
#   Windchill Method Server (PID: 12345) is running.
```

### 5.2 配置系统服务（注册为系统服务）

**Windows**:
```bash
# Windchill 安装程序会自动注册 Windows 服务
# Windchill Method Server
# Windchill Background Method Server

# 手动注册服务（如需）
sc create "Windchill Method Server" binPath="D:\ptc\Windchill_12.1\bin\windchill.exe"
```

**Linux (systemd)**:
```bash
# 创建 systemd 服务文件
cat > /etc/systemd/system/windchill.service << 'EOF'
[Unit]
Description=Windchill Method Server
After=network.target

[Service]
Type=forking
User=windchill
Group=windchill
ExecStart=/ptc/Windchill_12.1/bin/windchill start
ExecStop=/ptc/Windchill_12.1/bin/windchill stop
PIDFile=/ptc/Windchill_12.1/Windchill/logs/methodserver.pid
Restart=always
RestartSec=30
TimeoutStopSec=300

[Install]
WantedBy=multi-user.target
EOF

# 启用并启动服务
systemctl daemon-reload
systemctl enable windchill
systemctl start windchill

# 检查服务状态
systemctl status windchill
```

### 5.3 验证 Web 应用访问

```bash
# MethodServer 启动后，Tomcat 会自动初始化 Web 应用

# 测试 Windchill Servlet (HTTP)
curl -s http://localhost:8080/Windchill/ | head -20

# 测试 WRS OData 端点
curl -s -u wcadmin:wcadmin123 \
  "http://localhost:8080/Windchill/servlet/odata/v3/ProdMgmt/Parts?\$top=3&\$select=Number,Name"

# 预期返回 JSON 格式的物料列表（如果数据库为空则返回空数组）
```

### 5.4 配置 HTTPS (Tomcat SSL)

```bash
# 1. 生成自签名证书（测试环境）
cd /ptc/Windchill_12.1
keytool -genkey -alias windchill -keyalg RSA -keysize 2048 \
  -keystore conf/keystore.jks -storepass changeit \
  -dname "CN=wc-server.domain.com, OU=IT, O=Company, L=City, ST=State, C=CN"

# 2. 修改 Tomcat 配置
# 编辑 WT_HOME/tomcat/conf/server.xml
# 取消注释 Connector 并指向 keystore
```

### 5.5 WRS (Windchill REST Services) 配置

```xml
<!-- WRS 成功后默认可用，可通过以下 URL 验证 -->
<!-- http://localhost:8080/Windchill/servlet/odata/ -->

<!-- 如果 WRS 未安装或未启用，执行以下步骤： -->
<!-- 1. 通过 PSI 重新安装 WRS 模块 -->
<!-- 2. 或手动配置 web.xml -->
```

### 5.6 配置 xconfmanager 参数

```bash
# xconfmanager 是 Windchill 的核心配置管理工具

# 查看当前配置值
./xconfmanager -d wt.rmi.server.hostname -t codebase/wt.properties

# 设置参数
./xconfmanager -s "wt.rmi.server.hostname=wc-server.domain.com" -t codebase/wt.properties

# 应用配置更改并重新生成 properties 文件
./xconfmanager -p

# 重启 MethodServer 使配置生效
./windchill stop
./windchill start
```

### 5.7 部署 AI 知识平台集成（本系统）

本平台（knowagent）通过 WRS OData API 与 Windchill 交互。安装 Windchill 后需确保：

```bash
# 1. 确认 WRS 可用
curl -s -u wcadmin:wcadmin123 \
  "http://localhost:8080/Windchill/servlet/odata/v3/ProdMgmt/Parts?\$top=1"

# 2. 在 knowagent 配置文件中填写 Windchill 连接信息
# 编辑配置文件: backend/app/windchill/windchill_config.xml
# 或通过管理界面设置
```

---

## 6. 验证检查清单

### 6.1 安装后逐项验证

- [ ] **MethodServer 服务状态** — `./windchill status` 输出显示 running
- [ ] **Tomcat 启动日志** — 无 `SEVERE` 或 `ERROR` 级别异常
- [ ] **数据库连接** — Windchill 后台无 ORA-xxxxx 连接错误
- [ ] **Windchill 首页可访问** — `http://host:8080/Windchill/` 返回登录页面
- [ ] **WRS OData API 响应** — Parts 端点返回 200
- [ ] **管理员登录** — 使用 wcadmin 账户成功登录 Windchill UI
- [ ] **文件保险库** — 创建测试文档并上传文件，确认保险库目录生成文件
- [ ] **Solr 索引服务** — 搜索功能正常（如果安装了 Solr）
- [ ] **后台队列处理** — 队列处理器启动无异常
- [ ] **日志目录** — `/ptc/Windchill_12.1/logs/` 中有正常轮转的日志文件

### 6.2 基本功能验证 SQL

```sql
-- 检查数据库表是否创建成功
SELECT COUNT(*) FROM WINDCHILL.WTPART;
SELECT COUNT(*) FROM WINDCHILL.WTDOCUMENT;
SELECT COUNT(*) FROM WINDCHILL.WTUSER;

-- 检查数据库连接数
SELECT COUNT(*) FROM V$SESSION WHERE USERNAME = 'WINDCHILL';
```

### 6.3 日志检查命令

```bash
# 查看 MethodServer 启动日志
tail -100 /ptc/Windchill_12.1/logs/methodserver.log

# 查看 Web 应用加载日志
tail -100 /ptc/Windchill_12.1/logs/servlet.log

# 查看 Windchill 错误日志
grep -i "ERROR\|SEVERE\|ORA-" /ptc/Windchill_12.1/logs/*.log

# 查看 Tomcat 日志
tail -100 /ptc/Windchill_12.1/tomcat/logs/catalina.out
```

---

## 7. 常见问题

### 7.1 MethodServer 无法启动

**现象**: `./windchill start` 后立即退出，`methodserver.log` 中有错误

**原因分析**:
- 数据库连接失败（网络不通、密码错误、TNS 配置错误）
- 文件保险库路径不可写
- JDK 版本不匹配
- 端口被占用

**解决步骤**:
```bash
# 1. 检查数据库连通性
sqlplus WINDCHILL/Windchill123@//wc-db.domain.com:1521/WCDB

# 2. 测试 windchill 启动环境
cd /ptc/Windchill_12.1/bin
./windchill shell
# 在 windchill shell 中执行:
#   java -version
#   echo $WT_HOME
# 如果 java 版本不对，需修正 JAVA_HOME：
#   export JAVA_HOME=/usr/java/jdk-11.0.21

# 3. 检查端口占用
netstat -tlnp | grep -E "8080|8443|1099"

# 4. 检查保险库权限
ls -la /vault/default/
```

### 7.2 数据库连接失败（ORA-xxxxx）

**现象**: 安装过程中或启动时报 ORA 错误

**原因**:
- TNS 监听器未启动
- 数据库密码加密格式错误
- 防火墙拦截 1521 端口

**排查**:
```bash
# 检查监听器状态
lsnrctl status

# 测试数据库连通性
tnsping WCDB

# 验证数据库进程
ps -ef | grep pmon
```

### 7.3 PSI 安装报错 "Unable to resolve hostname"

**现象**: PSI 验证主机名时失败

**原因**:
- `hostname -f` 返回空或非 FQDN
- `/etc/hosts` 中没有将 IP 和 FQDN 关联

**解决**:
```bash
# 临时设置为 FQDN
hostname wc-server.domain.com

# 永久设置
# /etc/hostname 写入 FQDN
echo "wc-server.domain.com" > /etc/hostname

# 确保 /etc/hosts 中有
echo "192.168.1.100 wc-server.domain.com wc-server" >> /etc/hosts
```

### 7.4 安装完成后 Web 页面空白或 404

**现象**: 访问 `http://host:8080/Windchill/` 页面空白或 404

**原因**:
- Tomcat 未正确部署 Web 应用
- 存货文件损坏
- 缺少 Servlet API 依赖

**排查**:
```bash
# 1. 检查 Tomcat 应用部署状态
cat /ptc/Windchill_12.1/tomcat/logs/catalina.out | grep "Deployment"

# 2. 检查 windchill.war 是否存在
ls -la /ptc/Windchill_12.1/tomcat/webapps/Windchill.war

# 3. 强制重新部署
cd /ptc/Windchill_12.1/tomcat/webapps
rm -rf Windchill
# 重启 Tomcat 或 MethodServer

# 4. 检查 Tomcat 配置
cat /ptc/Windchill_12.1/tomcat/conf/server.xml | grep -A 10 "Connector" | head -20
```

### 7.5 文件保险库上传失败

**现象**: 上传文档时提示保险库无法写入

**原因**:
- 磁盘空间满
- 保险库路径权限不足
- 操作系统文件描述符限制

**排查**:
```bash
# 检查保险库目录权限
ls -la /vault/default/
# 预期属主为 windchill:windchill，权限至少 755

# 检查磁盘空间
df -h /vault

# 检查 inode 使用率
df -i /vault

# 检查文件描述符限制
cat /proc/$(pgrep -f MethodServer)/limits | grep "open files"
```

### 7.6 WRS OData 端点 404

**现象**: 访问 `/Windchill/servlet/odata/` 返回 404

**原因**:
- WRS 模块未安装
- WRS servlet 映射未正确注册

**解决**:
```bash
# 1. 确认 WRS 是否已安装
# 检查是否有 wrs 相关的目录
ls /ptc/Windchill_12.1/WEB-INF/codebase/wrs/

# 2. 如果未安装，使用 PSI 补充安装 WRS
/ptc/SolutionInstaller/setup.sh
# 选择 Modify Products → Windchill REST Services

# 3. 检查 web.xml 中的 WRS servlet 映射
grep -i "odata" /ptc/Windchill_12.1/codebase/WEB-INF/web.xml
```

### 7.7 许可证检查失败

**现象**: 登录后提示许可证无效或过期

**原因**:
- 许可证服务器未启动
- 许可证文件配置错误
- 主机名与许可证绑定的 hostname 不一致

**排查**:
```bash
# 检查许可证配置
./xconfmanager -d wt.license.server -t codebase/wt.properties

# 检查许可证文件
cat /ptc/FLEXlm/licenses/*.dat

# 验证 license server
lmstat -a -c 7788@lic-server.domain.com
```

---

## 8. 备份与恢复要点

### 8.1 安装完成后立即备份

```bash
# 备份方法 1: xconfmanager 配置导出
xconfmanager -d   # 注: -export参数不存在, 用-d逐属性查 /backup/xconf_export.properties

# 备份方法 2: 导出 Windchill Schema
expdp WINDCHILL/Windchill123@WCDB \
  directory=DATA_PUMP_DIR \
  dumpfile=windchill_clean_install.dmp \
  logfile=expdp_windchill.log

# 备份方法 3: 压缩全量目录
tar -czf /backup/Windchill_12.1_clean.tar.gz \
  /ptc/Windchill_12.1 \
  /vault/default
```

### 8.2 恢复步骤

```bash
# 停止 Windchill
cd /ptc/Windchill_12.1/bin && ./windchill stop

# 恢复数据库
impdp WINDCHILL/Windchill123@WCDB \
  directory=DATA_PUMP_DIR \
  dumpfile=windchill_clean_install.dmp \
  logfile=impdp_windchill_recover.log \
  full=y

# 恢复文件系统
tar -xzf /backup/Windchill_12.1_clean.tar.gz -C /

# 启动 Windchill
cd /ptc/Windchill_12.1/bin && ./windchill start
```

---

## 9. knowagent 工具对应

| knowagent 命令 | 功能 | 对应操作 |
|:---------------|:------|:----------|
| `/windchill-status` | 检查 Windchill 服务实时状态 | MethodServer / WRS 端点连通性检查 |
| `/windchill-check` | 验证 Windchill 安装完整性 | 数据库连接、保险库权限、服务状态综合检测 |
| `/health` | 平台健康检查 | 所有下游系统（含 Windchill）可用性汇总 |
| `/windchill-query -t parts -q "MZ-"` | 查询 Windchill 物料 | 依赖 WRS OData 正常工作 |
| `/windchill-create -t part -n "新物料"` | 创建 Windchill 物料 | 依赖 WRS OData + CSRF Token 工作正常 |

---

## 10. 最佳实践与注意事项

### 10.1 安装前 Checklist

1. **主机名一经设定不要修改** — 安装后修改主机名需要执行 Rehost 流程
2. **数据库字符集必须是 AL32UTF8** — 否则中文会出现乱码
3. **操作系统用户必须是专用账户** — 不要使用 root 或 Administrator 运行 Windchill
4. **JDK 版本必须与 Windchill 版本严格匹配** — 参考 PTC Release Matrix
5. **/etc/hosts 必须包含本机 FQDN** — 否则 PSI 验证失败
6. **不要在生产环境中使用自签名证书** — 使用正式 CA 签发证书

### 10.2 安装后应立即执行的操作

- [ ] 修改 wcadmin 默认密码
- [ ] 配置备份策略（数据库 + 文件保险库 + 配置文件）
- [ ] 配置 System Health Monitor
- [ ] 配置日志轮转策略
- [ ] 设置文件描述符监控告警
- [ ] 创建 `knowagent` 集成专用账户（非 wcadmin）
- [ ] 验证 WRS OData 端点安全性（限制 IP 范围）

### 10.3 性能调优建议

```properties
# Windchill 性能参数 (codebase/wt.properties)
wt.methodserver.maxThreads=100          # MethodServer 最大线程数
wt.methodserver.minThreads=20           # MethodServer 最小线程数
wt.pom.maxResultLimit=5000              # 查询最大返回条数
wt.queue.processThreads=5               # 队列处理线程数
wt.background.methodserver=true         # 启用后台 MS（生产必须）
```

### 10.4 相关文档索引

- [Windchill-集群安装配置指南.md](./Windchill-集群安装配置指南.md) — 集群环境联机部署
- [Windchill-克隆系统SOP.md](./Windchill-克隆系统SOP.md) — 从现有系统克隆部署
- [Windchill-RehostSOP.md](./Windchill-RehostSOP.md) — 主机名/网络变更后的系统重新配置
- [Windchill-系统性能优化指南.md](./Windchill-系统性能优化指南.md) — 系统运行调优
- [Windchill-OData排查指南.md](./Windchill-OData排查指南.md) — WRS OData 问题排错

---

## 参考资料

- PTC Windchill Installation Guide (随版本提供)
- PTC Solution Installer (PSI) Guide
- PTC Advanced Deployment Guide「Installing and Configuring a Cluster Windchill Environment」
  https://support.ptc.com/help/windchill/r13.0.1.0/fr/Windchill_Help_Center/WCAdvDeployGuide/
- PTC WRS Installation Guide
  https://support.ptc.com/help/windchill_rest_services/r2.5/en/
- PTC Release Matrix (JDK/数据库版本匹配)
  https://www.ptc.com/en/support/refdoc
