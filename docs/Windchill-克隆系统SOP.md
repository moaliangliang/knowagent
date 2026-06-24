# Windchill 系统克隆 SOP

## 概述

- **文档编号**: PISX-SOP-SYS-001
- **版本**: A7
- **用途**: 将 Windchill 生产系统完整克隆到新服务器（含数据库、配置、文件保险库）
- **适用场景**: 服务器迁移、硬件升级、测试环境搭建、灾备环境搭建
- **预计耗时**: 2–4 小时（取决于数据量大小和网络带宽）

### 架构概览

```
源服务器 (生产)                         目标服务器 (克隆)
┌─────────────────────────┐           ┌─────────────────────────┐
│  Windchill (Tomcat)     │           │  Windchill (Tomcat)     │
│  MethodServer           │  克隆     │  MethodServer           │
│  Oracle DB              │ ────────→ │  Oracle DB              │
│  vaults/ (文件保险库)    │           │  vaults/ (文件保险库)    │
│  WRS (OData)            │           │  WRS (OData)            │
│  Worker Agent           │           │  Worker Agent (待配置)   │
└─────────────────────────┘           └─────────────────────────┘
```

---

## 前置条件

### 源服务器检查清单

- [ ] Windchill 所有服务正常（MethodServer、Tomcat、Oracle、WRS）
- [ ] 磁盘空间充足：`expdp` 导出所需空间 ≥ 当前 Windchill 表空间使用量的 **1.5 倍**
- [ ] 记录当前 Windchill 版本和补丁级别：
  ```bash
  windchill version
  ```
- [ ] 记录 Oracle 版本和字符集：
  ```sql
  SELECT * FROM v$version;
  SELECT * FROM nls_database_parameters WHERE parameter LIKE '%CHARACTERSET%';
  ```
- [ ] 记录 vault 配置：
  ```sql
  SELECT VAULT_NAME, VAULT_PATH, IS_REPLICA FROM WNC12.WTVAULT;
  ```
- [ ] 确认已安装的 PTC 可选模块清单（Windchill 的 Help > About）
- [ ] 记录 WRS (Windchill REST Services) 版本
- [ ] 确认 knowagent 可正常连接 OData（用于验证）
- [ ] 准备维护窗口，通知相关业务部门

### 目标服务器检查清单

- [ ] 操作系统版本与源服务器**一致**（建议同为 Windows Server 2016/2019/2022）
- [ ] 已安装与源服务器**完全一致**的 Windchill 版本 + 相同补丁集（M020 / M030 …）
  > ⚠️ **补丁必须完全一致**，否则 impdp 导入后 MethodServer 可能因 Schema 版本不匹配而无法启动
- [ ] 已安装 Oracle 数据库，版本与源服务器一致（含补丁级别）
  > ⚠️ Oracle 字符集必须一致，否则 impdp 导入会报字符集转换错误
- [ ] 已安装 WRS（Windchill REST Services）**且版本与源一致**
- [ ] 已安装 Java JDK，版本与源一致（Windchill 12.x 要求 JDK 11/17）
- [ ] Windows 主机名设置为目标名称，重启生效
- [ ] 磁盘空间充足：系统盘 20GB+，数据盘建议为源 vaults 体积的 **2 倍以上**
- [ ] 防火墙已配置：开放 7380（HTTP/ODATA）、443（HTTPS）、**22（SSH，如需 knowagent 连接）**
- [ ] 静态 IP 已配置，DNS 或 hosts 已指向目标服务器（用于验证）
- [ ] 网络连通（能从目标服务器访问源服务器的 Oracle 1521 端口和 vaults 共享路径）
- [ ] 源与目标之间已配置 rsync/共享存储，或准备好移动硬盘等传输介质

### 必要工具

- knowagent（推荐自动化工具）
- SSH 客户端（Putty / OpenSSH）
- Oracle SQL\*Plus 或 SQL Developer
- du / rsync（Windows 可用 `robocopy` [仅Windows]）

---

## 步骤一：全量备份准备（源服务器）

推荐使用 knowagent 的自动化工具完成此步骤：

```bash
# knowagent 一键执行克隆准备（导出配置 + 版本信息 + 数据库 + vault 信息）
windchill_system_clone(output_dir="DATA_PUMP_DIR")
```

或手动执行以下操作：

### 1.1 导出 Windchill 系统配置

```bash
cd D:\ptc\Windchill_12.1\Windchill\bin

# [Linux 注意] xconfmanager -d 一次只能描述一个属性，无法导出完整配置（-dump 参数不存在）
# 请逐个执行 xconfmanager -d <property> 以记录各属性值

# 导出版本信息
windchill version > D:\temp\windchill_version.txt

# 导出 WRS 配置（如适用）
cat D:\ptc\Windchill_12.1\Windchill\codebase\wrs.properties > D:\temp\wrs_config.txt  # [Windows: type]
```

### 1.2 导出 Oracle 元数据

```sql
-- 记录数据库配置
SET LINESIZE 200 PAGESIZE 100
SPOOL D:\temp\oracle_info.txt

-- 数据库基本信息
SELECT name, created, log_mode, open_mode FROM v$database;
SELECT * FROM nls_database_parameters WHERE parameter LIKE '%CHARACTERSET%';

-- 表空间信息
SELECT tablespace_name, sum(bytes)/1024/1024 "SIZE_MB",
       sum(CASE WHEN autoextensible='YES' THEN maxbytes ELSE bytes END)/1024/1024 "MAX_MB"
FROM dba_data_files
GROUP BY tablespace_name;

-- 用户表空间
SELECT username, default_tablespace, temporary_tablespace
FROM dba_users WHERE username IN ('WNC12','WINDCHILL','WTVAULT','ORGADMIN','WCADMIN');

-- Redo Log 配置
SELECT group#, member, status FROM v$logfile;
SELECT group#, bytes/1024/1024 "SIZE_MB", status FROM v$log;

SPOOL OFF
```

### 1.3 导出数据库（expdp 数据泵）

**推荐方式（按 Schema 导出，可控性最佳）：**

```bash
# 确定 Windchill 的 Schema 名称（通常为 WNC12）
expdp system/manager@ORCL \
  directory=DATA_PUMP_DIR \
  dumpfile=windchill_%DATE:~0,4%%DATE:~5,2%%DATE:~8,2%.dmp \
  logfile=expdp_%DATE:~0,4%%DATE:~5,2%%DATE:~8,2%.log \
  schemas=WNC12 \
  parallel=4 \
  compression=ALL \
  version=12.1
```

> **参数说明:**
> - `schemas=WNC12` — 仅导出 Windchill 相关 Schema，不要用 `full=y`（会包含 SYSTEM/SYS 等系统表空间）
> - `parallel=4` — 并行度按 CPU 核数调整，加快导出速度
> - `compression=ALL` — 压缩导出的 DUMP 文件，减少网络传输时间
> - `version=12.1` — 确保 DUMP 文件兼容目标 Oracle 版本

**如不确定 Windchill 的 Schema 名称：**

```bash
sqlplus -S / as sysdba
SET PAGESIZE 100
SELECT username FROM dba_users
WHERE oracle_maintained='N' AND username NOT IN ('DBSNMP','XDB','APPQOSSYS');
-- 通常结果: WNC12, WINDCHILL, WTVAULT, ORGADMIN, WCADMIN
```

### 1.4 记录文件保险库信息

```sql
-- 确认 vault 目录结构
COL vault_name FOR A30
COL vault_path FOR A60
COL mount_path FOR A60
SELECT vault_name, vault_path, mount_path, is_replica
FROM WNC12.WTVAULT;

-- 查看 vault 总大小（在操作系统层面）
ls -R D:\ptc\Windchill_12.1\Windchill\vaults/  # [Windows: dir]
```

---

## 步骤二：复制文件保险库 (Vaults) 到目标服务器

### 方案 A：使用 rsync（网络传输，推荐）

```bash
# 在目标服务器执行，从源服务器拉取
rsync -avz --progress \
  --rsh="ssh -p 22" \
  administrator@源服务器IP:D:/ptc/Windchill_12.1/Windchill/vaults/ \
  D:/ptc/Windchill_12.1/Windchill/vaults/
```

### 方案 B：使用 robocopy（Windows 原生，共享路径）

```cmd
# 在目标服务器执行
net use Z: \\源服务器IP\shared_vaults 密码 /user:administrator  # [仅Windows]
robocopy Z:\ D:\ptc\Windchill_12.1\Windchill\vaults\ /E /Z /R:3 /W:10 /LOG:D:\temp\vault_copy.log  # [仅Windows]
net use Z: /delete  # [仅Windows]
```

### 方案 C：USB/移动硬盘离线传输（大文件场景）

```cmd
# 1. 源服务器 → 移动硬盘
robocopy D:\ptc\Windchill_12.1\Windchill\vaults\ E:\vaults_backup\ /E /Z /R:3 /W:10  # [仅Windows]

# 2. 移动硬盘 → 目标服务器
robocopy E:\vaults_backup\ D:\ptc\Windchill_12.1\Windchill\vaults\ /E /Z /R:3 /W:10  # [仅Windows]
```

### 复制配置备份到目标

```bash
# 将以下文件打包传输到目标服务器 D:\temp\ 目录下
# 1. windchill_config_YYYYMMDD.txt
# 2. windchill_version.txt
# 3. wrs_config.txt
# 4. oracle_info.txt
# 5. expdp 导出的 *.dmp 文件
```

### 验证 vault 完整性

```bash
# 校验文件数量和总大小（源 vs 目标）
# 源服务器
dir /s D:\ptc\Windchill_12.1\Windchill\vaults\ | find "File(s)"  # [仅Windows]

# 目标服务器
dir /s D:\ptc\Windchill_12.1\Windchill\vaults\ | find "File(s)"  # [仅Windows]
# 文件数量应一致，总大小应接近
```

---

## 步骤三：目标服务器恢复数据库

### 3.1 准备 Oracle 环境

```bash
# 1. 确认 Oracle 版本和字符集与源一致
sqlplus / as sysdba
SELECT * FROM v$version;
SELECT * FROM nls_database_parameters WHERE parameter LIKE '%CHARACTERSET%';

# 2. 检查 DATA_PUMP_DIR 路径是否存在
SELECT directory_path FROM dba_directories WHERE directory_name = 'DATA_PUMP_DIR';

# 3. 如 DATA_PUMP_DIR 不存在则创建
CREATE DIRECTORY DATA_PUMP_DIR AS 'D:\app\oracle\admin\ORCL\dpdump';
GRANT READ, WRITE ON DIRECTORY DATA_PUMP_DIR TO system;
```

### 3.2 创建预导入表空间

```sql
-- 在目标数据库执行：先创建源服务器的自定义表空间
-- 从步骤 1.2 导出的 oracle_info.txt 中获取表空间列表

-- 示例：如果源有自定义表空间
CREATE TABLESPACE WINDCHILL_DATA
  DATAFILE 'D:\APP\ORACLE\ORADATA\ORCL\windchill_data01.dbf'
  SIZE 5G AUTOEXTEND ON NEXT 500M MAXSIZE 32G;

CREATE TABLESPACE WINDCHILL_IDX
  DATAFILE 'D:\APP\ORACLE\ORADATA\ORCL\windchill_idx01.dbf'
  SIZE 2G AUTOEXTEND ON NEXT 500M MAXSIZE 32G;

-- 查看当前已有的表空间
SELECT tablespace_name FROM dba_tablespaces;
```

### 3.3 执行数据导入（impdp）

```bash
impdp system/manager@ORCL \
  directory=DATA_PUMP_DIR \
  dumpfile=windchill_YYYYMMDD.dmp \
  logfile=impdp_%DATE:~0,4%%DATE:~5,2%%DATE:~8,2%.log \
  schemas=WNC12 \
  parallel=4 \
  transform=segment_attributes:n \
  table_exists_action=replace
```

> **参数说明:**
> - `schemas=WNC12` — 只导入 Windchill Schema，与 expdp 时的 schema 一致
> - `transform=segment_attributes:n` — 忽略源表空间路径，使用目标默认路径（避免路径不存在的错误）
> - `table_exists_action=replace` — 如果表已存在则替换
> - 如需要同时导入多个 Schema，用逗号分隔：`schemas=WNC12,WINDCHILL,WTVAULT,ORGADMIN`

### 3.4 导入后优化

```sql
-- 1. 为导入的表重新收集统计信息（关键！否则查询性能极差）
EXEC DBMS_STATS.GATHER_SCHEMA_STATS('WNC12', CASCADE=>TRUE, DEGREE=>4);

-- 2. 重建索引（可选，在统计信息收集后执行）
DECLARE
  CURSOR c_idx IS
    SELECT index_name, tablespace_name
    FROM dba_indexes
    WHERE owner = 'WNC12' AND status = 'UNUSABLE';
BEGIN
  FOR r IN c_idx LOOP
    EXECUTE IMMEDIATE 'ALTER INDEX WNC12.' || r.index_name || ' REBUILD';
  END LOOP;
END;
/

-- 3. 验证导入数据完整性
SELECT COUNT(*) AS TABLES FROM dba_tables WHERE owner = 'WNC12';
SELECT COUNT(*) AS INDEXES FROM dba_indexes WHERE owner = 'WNC12';
SELECT table_name, num_rows FROM dba_tables WHERE owner = 'WNC12' AND num_rows IS NOT NULL AND ROWNUM <= 10 ORDER BY num_rows DESC;
```

### 3.5 验证数据库连接

```bash
# 使用 Windchill 配置的数据库用户测试连接
sqlplus WNC12/密码@ORCL
SELECT COUNT(*) FROM WNC12.WTPART;
-- 应有正常返回，无 ORA 错误

sqlplus WINDCHILL/密码@ORCL
SELECT COUNT(*) FROM WINDCHILL.WTUSER;
-- 应有正常返回
```

---

## 步骤四：配置更新（Rehost）

> ⚠️ **克隆完成后必须执行 Rehost**，将配置从源服务器的 IP/主机名更新为目标服务器的信息。

### 4.1 使用 PTC Rehost Utility（官方推荐方式）

```bash
cd D:\ptc\Windchill_12.1\Windchill\bin
rehost.bat D:\temp\rehost.properties
```

### 4.2 rehost.properties 完整配置示例

```properties
# ════════════════════════════════════════════
#  Windchill Rehost 配置文件
# ════════════════════════════════════════════

# ── 目标服务器信息 ──
target.wc.hostname=新服务器FQDN或IP
target.wt.home=D:/ptc/Windchill_12.1/Windchill
target.httpserver.port=80
target.httpserver.ssl.port=443

# ── 数据库连接信息 ──
target.db.hostname=目标数据库主机名
target.db.port=1521
target.db.serviceName=ORCL
# 或使用 SID: target.db.sid=ORCL

# ── 数据库管理员账号（用于 import） ──
target.db.adminUser=system
target.db.adminPassword=manager

# ── Java 环境 ──
target.directory.java=C:/Program Files/Java/jdk11

# ── 新许可证文件路径（如需更换许可证）─
# target.directory.license=D:/ptc/license.dat
```

### 4.3 Rehost Utility 支持的场景

| 场景 | rehost.bat 参数 | 说明 |
|:-----|:---------------|:------|
| **Rename** | `-rename` | 同机器改主机名，无需新许可证 |
| **Rehost** | `-rehost` | 迁移到现有目标服务器（通常默认） |
| **Clone** | `-clone` | 克隆完整安装+数据到新服务器 |
| **Move** | `-move` | 更改安装路径（WT_HOME）|

### 4.4 手动执行 Rehost（如 rehost.bat 不可用）

当官方工具不适用时，可通过 xconfmanager 手动配置：

```bash
cd D:\ptc\Windchill_12.1\Windchill\bin

# 修改主机名
xconfmanager -s wt.rmi.server.hostname=目标主机名 -t codebase/wt.properties

# 修改 HTTP 端口（如与源不同）
xconfmanager -s wt.rmi.server.httpPort=目标HTTP端口 -t codebase/wt.properties

# 修改 RMI 端口（如与源不同）
xconfmanager -s wt.rmi.server.rmiPort=目标RMI端口 -t codebase/wt.properties

# 传播配置到所有节点
xconfmanager -p
```

### 4.5 了解 knowagent 提供的自动化 Rehost 工具

```bash
# knowagent 自动执行 hostname + port 修改 + 配置传播
windchill_system_rehost(
  new_hostname="目标服务器FQDN",
  new_http_port="7380",
  new_rmi_port="1099"
)
```

---

## 步骤五：更新 Tomcat 和网络配置

### 5.1 更新 Tomcat 配置

编辑 `D:\ptc\Windchill_12.1\Windchill\tomcat\conf\server.xml`：

```xml
<!-- 确认 Connector 端口与 rehost 配置一致 -->
<Connector port="80" protocol="HTTP/1.1"
           connectionTimeout="20000"
           redirectPort="443" />

<!-- 如配置了 SSL Connector -->
<Connector port="443" protocol="HTTP/1.1" SSLEnabled="true" ... />
```

### 5.2 更新 Oracle Net 配置

检查 `D:\app\oracle\product\12.1.0\dbhome_1\network\admin\tnsnames.ora`：

```ini
ORCL =
  (DESCRIPTION =
    (ADDRESS = (PROTOCOL = TCP)(HOST = 目标服务器主机名)(PORT = 1521))
    (CONNECT_DATA =
      (SERVER = DEDICATED)
      (SERVICE_NAME = ORCL)
    )
  )
```

检查 `listener.ora`：

```ini
LISTENER =
  (DESCRIPTION_LIST =
    (DESCRIPTION =
      (ADDRESS = (PROTOCOL = TCP)(HOST = 目标服务器主机名)(PORT = 1521))
    )
  )
```

修改后需重启 Oracle Listener：

```bash
lsnrctl stop
lsnrctl start
```

### 5.3 更新 Windows hosts 文件（如有需要）

```txt
# 编辑 C:\Windows\System32\drivers\etc\hosts
目标IP    目标服务器FQDN
127.0.0.1 目标服务器FQDN
```

### 5.4 更新 WRS 配置

检查 `D:\ptc\Windchill_12.1\Windchill\codebase\wrs.properties`：

```properties
# 确认 OData 端点配置
odata.service.host=目标服务器FQDN
odata.service.port=7380
```

### 5.5 处理 SSL 证书

- **如主机名/域名变更**: 需要重新申请或生成 SSL 证书
- **如仅是 IP 变更**: 自签名证书可能需要重新生成
- 对于内部测试环境，可暂时使用 HTTP（端口 7380）

---

## 步骤六：重启服务

```bash
# 1. 确认配置已保存
cd D:\ptc\Windchill_12.1\Windchill\bin

# 2. 停止所有 Windchill 服务
windchill stop

# 3. 检查 Oracle 监听
lsnrctl status

# 4. 检查 Oracle 数据库状态
sqlplus -S / as sysdba
SELECT status FROM v$instance;
-- 应显示 OPEN

# 5. 启动 Windchill 服务
windchill start

# 6. 检查 MethodServer 启动日志有无错误
cat D:\ptc\Windchill_12.1\Windchill\logs\MethodServer.log | grep "Exception"  # [Windows: type | find] [仅Windows]
cat D:\ptc\Windchill_12.1\Windchill\logs\MethodServer.log | grep "ERROR"  # [Windows: type | find] [仅Windows]
```

### 启动故障排查

| 日志文件 | 用途 |
|:---------|:-----|
| `\logs\MethodServer.log` | MethodServer 启动详细日志 |
| `\logs\ServletApp.log` | Tomcat 启动日志 |
| `\logs\wc\access.log` | Web 访问日志 |
| `\tomcat\logs\catalina.out` | Tomcat Catalina 日志 |

---

## 步骤七：验证（Validation）

### 7.1 基础验证

| # | 检查项 | 命令/方法 | 预期 |
|:-:|:-------|:----------|:-----|
| 1 | MethodServer 状态 | `windchill status` | 显示运行中 |
| 2 | Windchill Web UI | 浏览器访问 `http://目标服务器IP/Windchill` | 登录页面正常 |
| 3 | OData API | `curl -u wcadmin:wcadmin "http://目标IP:7380/Windchill/odata/v3/ProdMgmt/Parts?$top=3"` | HTTP 200，返回 Parts 数据 |
| 4 | knowagent 连接 | 在 knowagent 中执行 `windchill_server_status()` | 所有模块连通 |
| 5 | 登录功能 | 使用已知账号登录 Windchill | 登录成功 |
| 6 | 许可检查 | `windchill version -license` | 许可证有效期正常 |

### 7.2 数据完整性验证

```bash
# 对比源和目标的关键数据量（从 knowagent 执行）

# 验证零件数量
windchill_list_parts(max_results=10)
# 应能正常返回零件列表

# 验证文档
windchill_query_documents(max_results=10)

# 验证 BOM 结构
windchill_query_bom(part_number="某已知零件编号")

# 验证变更单
windchill_query_change_orders(max_results=5)
```

### 7.3 Worker Agent 验证

```bash
# 查看 CAD Worker 状态
windchill_worker_agent_status()
# 预期: 显示 worker 列表及其在线状态

# 如 Worker 不在线，需配置新服务器的 agent.ini
# 参考: Windchill-Worker配置SOP
```

### 7.4 附件/文档下载验证

1. 在 Windchill Web UI 中打开一个已知有附件的文档
2. 尝试下载附件
3. 确认文件可正常打开，内容完整

### 7.5 搜索/查询验证

1. 在 Windchill 搜索框搜索已知零件号
2. 确认搜索结果正常返回
3. 确认全文搜索（Solr/Elasticsearch 如已配置）正常工作

---

## 步骤八：集成系统配置更新

### 8.1 更新 knowagent 配置

编辑 knowagent 的 `.env` 文件（或通过 windchill_config.xml）更新：

```env
WINDCHILL_HOST=目标服务器IP
WINDCHILL_HTTP_PORT=7380
WINDCHILL_SSH_HOST=目标服务器IP    # 如需 SSH 运维
WINDCHILL_SSH_PORT=22
WINDCHILL_ODATA_USER=wcadmin
WINDCHILL_ODATA_PASSWORD=wcadmin   # 按实际情况修改
```

完成后验证：

```bash
windchill_server_status()
# 应显示 OData Parts: OK, CAD Documents: OK, Change Orders: OK ...
```

### 8.2 更新 CAD Worker 连接

如果源服务器有配置 CAD Worker（Creo/ AutoCAD 集成），需要在目标服务器上：

1. 编辑 worker 的 `agent.ini`，将 Windchill 服务器地址更新为目标服务器
2. 重启 worker 服务
3. 验证 worker 与 MethodServer 通信正常

### 8.3 更新第三方系统引用

- [ ] ERP 系统（Windchill 的 OData/SOAP 端点）
- [ ] MES 系统
- [ ] 其他 PLM 集成
- [ ] 统一门户或单点登录（SSO/OIDC）配置

---

## 完整回滚方案

如克隆验证失败，需回退到源生产系统：

### 回滚步骤

```bash
# 1. 停用目标服务器 Windchill 服务
windchill stop

# 2. 清理目标数据库
sqlplus / as sysdba
DROP USER WNC12 CASCADE;
-- 如有其他 Schema
DROP USER WINDCHILL CASCADE;
DROP USER WTVAULT CASCADE;

# 3. 通知业务部门恢复使用源生产系统
# 4. 分析失败原因，修正后重新执行克隆
```

### 常见回滚场景

| 场景 | 处理方式 |
|:-----|:---------|
| Windchill 启动失败 | 检查日志，修正配置后重试 windchill start |
| 数据不完整 | 重新执行 impdp（使用 table_exists_action=replace）|
| OData 无响应 | 检查 WRS 安装状态，重启 Tomcat |
| 用户无法登录 | 确认 License 未过期，检查用户认证配置（LDAP/AD）|

---

## 克隆后巡检清单（T+1 天）

克隆完成后下一个工作日执行：

- [ ] 用户登录正常
- [ ] 附件下载/上传正常
- [ ] 工作流审批正常
- [ ] 变更流程正常
- [ ] CAD 集成正常工作
- [ ] OData API 响应时间正常
- [ ] Oracle 表空间使用率正常（避免因导入数据突增导致空间满）
- [ ] Windchill 后台调度任务正常执行
- [ ] knowagent 连接正常

---

## 常见问题

| 问题 | 原因 | 解决 |
|:-----|:-----|:------|
| ORA-01950: no privileges on tablespace | 导入时表空间权限不足 | 授权：`ALTER USER WNC12 QUOTA UNLIMITED ON 表空间名` |
| ORA-00959: tablespace 'xxx' does not exist | 目标缺少源的自定义表空间 | 预先创建对应的表空间（见步骤 3.2）|
| ORA-39083: Object type failed with error | 导入时对象创建失败 | 检查日志具体错误，常见于版本差异 |
| Windchill 无法启动 | hostname 未正确更新 | 检查 `wt.rmi.server.hostname` 属性 |
| WRS OData 404 | WRS 未安装或配置错误 | 检查 WRS 安装状态，重启 Tomcat |
| OData 401 Unauthorized | OData 用户密码不匹配 | 检查 `wrs.properties` 中的认证配置 |
| 附件无法下载 | vaults 路径不匹配 | 检查 `WTVAULT` 表中的 `VAULT_PATH` 与物理路径是否一致 |
| 附件下载为空文件 | vault 文件未正确复制 | 检查 vault 目录结构和文件完整性 |
| `windchill start` 启动卡住 | 数据库连接问题 | 检查 tnsnames.ora 和 listener 状态 |
| 导入后中文乱码 | 数据库字符集不一致 | 克隆前必须确认字符集一致（AL32UTF8 推荐）|
| Rehost Utility 报 "Requested license not found" | 许可证未更新 | 更新目标服务器的 license.dat 文件并重启服务 |
| Worker Agent 无法连接到 MethodServer | RMI 主机名/端口变更 | 更新 worker 的 agent.ini 中的 Windchill 服务器地址 |
| 用户权限/角色丢失 | impdp 未包含权限 Schema | 确认导入了 `WINDCHILL`、`ORGADMIN` 等 Schema |
| 大量索引失效、查询缓慢 | 未收集统计信息 | 执行 `DBMS_STATS.GATHER_SCHEMA_STATS('WNC12')` |
| solr 索引不匹配 | 搜索索引未重建 | 重建 Solr 索引：`windchill wt.index.IndexCommand -r -t wt.part.WTPart` |

---

## 附录

### A. 自动化工具速查

| 工具 | 说明 | 在克隆流程中对应步骤 |
|:-----|:-----|:--------------------|
| `windchill_system_clone()` | knowagent 一键克隆准备 | 步骤一 |
| `windchill_system_rehost()` | knowagent 自动 Rehost | 步骤四 |
| `windchill_server_methodserver()` | 启停 MethodServer | 步骤六 |
| `windchill_server_oracle(action)` | Oracle 运维（状态/启停/表空间查看） | 步骤一、三、六 |
| `windchill_server_status()` | 验证 OData 连通性 | 步骤七 |
| `windchill_worker_agent_status()` | 检查 Worker Agent | 步骤七.3 |

### B. 所需文件清单

| 文件 | 来源 | 去向 |
|:-----|:-----|:------|
| `windchill_config_YYYYMMDD.txt` | 源 — [Linux 注意] xconfmanager -d <property>（-dump 不存在，每次只能描述一个属性）| 目标 D:\temp\ |
| `windchill_version.txt` | 源 windchill version | 目标 D:\temp\ |
| `oracle_info.txt` | 源 SQL 查询 | 目标 D:\temp\ |
| `wrs_config.txt` | 源 wrs.properties | 目标 codebase/ |
| `windchill_YYYYMMDD.dmp` | 源 expdp | 目标 DATA_PUMP_DIR |
| `expdp_YYYYMMDD.log` | 源 expdp 日志 | 归档 |
| vaults 目录 | 源 D:\ptc\Windchill_12.1\vaults\ | 目标对应路径 |
| 许可证文件 | 源 license.dat（如更换） | 目标 Windchill 目录 |

### C. 风险等级与耗时预估

| 步骤 | 风险等级 | 预计耗时 | 可并行 |
|:-----|:---------|:---------|:-------|
| 1. 全量备份准备 | 低 | 30–60 min | — |
| 2. 复制 vaults | 低 | 取决于网络/介质 | ✅ 可与步骤 3 并行 |
| 3. 恢复数据库 | 中 | 30–90 min | ✅ 可与步骤 2 并行 |
| 4. Rehost | 中 | 10–20 min | — |
| 5. Tomcat/网络配置 | 低 | 10–15 min | ✅ 可与步骤 6 并行 |
| 6. 重启服务 | 高 | 10–30 min | — |
| 7. 验证 | 中 | 20–40 min | 部分可并行 |
| 8. 集成更新 | 低 | 15–30 min | — |
| **总计** | **中** | **2–4 h** | |

### D. 参考文档

- [Windchill-RehostSOP.md](./Windchill-RehostSOP.md) — 系统重托管详细 SOP（PISX-SOP-SYS-002）
- [Windchill-集群安装配置指南.md](./Windchill-集群安装配置指南.md) — 集群环境 Rehost（PISX-SOP-SYS-016）
- [Windchill-副本站点配置指南.md](./Windchill-副本站点配置指南.md) — 多站点配置（PISX-SOP-SYS-001 分册）
- PTC Windchill Installation and Configuration Guide
- PTC Rehost Utility Guide (Windchill 12.1.2.0+)

### E. 修订记录

| 版本 | 日期 | 修订人 | 变更说明 |
|:-----|:-----|:-------|:---------|
| A6 | — | — | 初始版本 |
| A7 | 2026-06-24 | knowagent | 新增完整回滚方案、Oracle 字符集检查、统计信息收集、防火墙配置、第三方系统集成清单、knowagent 自动化工具集成、巡检清单、风险/耗时预估表 |

## 责任部门

- **IT 基础设施部**: 服务器准备、网络配置、防火墙
- **DBA**: 数据库备份恢复、字符集验证、导入后优化
- **PLM 实施团队**: 克隆执行、Rehost、验证
- **CAD 管理员**: Worker 配置验证
- **各业务部门**: 最终用户验收测试
