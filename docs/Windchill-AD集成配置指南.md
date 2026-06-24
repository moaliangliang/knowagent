# Windchill Active Directory 集成配置指南

## 概述

- **文档编号**: PISX-SOP-SYS-XXX
- **版本**: A2
- **用途**: Windchill 与 Microsoft Active Directory（AD）的集成配置，实现用户/用户组的自动同步和 LDAP 认证
- **适用场景**:
  - 企业使用 AD 作为统一身份源，Windchill 用户从 AD 导入
  - Windchill 用户通过 Windows 域凭据登录（SSO）
  - 需要按 AD 组织架构管理 Windchill 用户组和权限
- **前置条件**:
  - [ ] Windchill 系统已正常安装并启动（MethodServer + Tomcat）
  - [ ] 可访问域控制器（DC）的 IP 和端口（389/LDAP 或 636/LDAPS）
  - [ ] 拥有 AD 域管理员账号（用于绑定查询）
  - [ ] Windchill 站点管理员账号（`Administrator` / `wcadmin`）
  - [ ] 如使用 LDAPS，需要域证书（或导入 CA 证书到 JVM 信任库）
  - [ ] 确认 Windchill 服务账号可访问网络（Windows 域环境需注意防火墙）

## 前置配置检查清单

| 检查项 | 命令/方法 | 预期结果 |
|:-------|:----------|:---------|
| AD 域名解析 | `nslookup ad.example.com` | 返回 DC IP 地址 |
| LDAP 端口可达 | `telnet dc-ip 389` | 连接成功 |
| LDAPS 端口可达 | `telnet dc-ip 636` | 连接成功 |
| Windchill 服务器时区 | `echo %DATE% %TIME%` (Windows) / `date` (Linux) | 与 AD 域时间偏差 < 5 分钟 |
| JVM 信任库（JDK 8） | `keytool -list -keystore %JAVA_HOME%/jre/lib/security/cacerts` | 可正常列出证书 |
| JVM 信任库（JDK 11+） | `keytool -list -keystore %JAVA_HOME%/lib/security/cacerts` | 可正常列出证书 |
| Windchill 版本 | `windchill version` | 12.x 或以上 |

## 原理与架构

### LDAP 配置的两条路径

Windchill 涉及两套独立的 LDAP 配置，用途不同：

```
路径一：Principal Management LDAP（用户同步 + 认证）
=====================================================
属性命名空间: wt.pom.ldap.*
目标文件:     codebase/wt.properties（经 site.xconf 映射）
对应 UI:     站点 → 实用程序 → 身份验证配置
功能:        用户/组同步到 Windchill、域用户登录认证

路径二：Info*Engine LDAP（Worker 进程连接）
===================================================
属性命名空间: ie.ldap.*
目标文件:     codebase/WEB-INF/ieStructProperties.txt
对应 UI:     http://<host>/Windchill/infoengine/jsp/admin/index.jsp
功能:        InfoEngine Worker 组件（适配器、任务处理器等）连接 LDAP
```

> **强烈建议**：优先使用 **Windchill Web UI（站点 → 实用程序 → 身份验证配置）** 完成 LDAP 配置，UI 工具会自动将属性写入正确的目标文件并执行传播。以下命令行方式适用于运维脚本化和批量部署场景。

### 认证流程

```
用户登录 Windchill
      │
      ▼
Windchill 读取 site/org 配置文件
      │
      ├─ LDAP 认证模式 ──→ 连接 AD ──→ 验证用户名/密码 ──→ 返回用户属性
      │
      └─ 本地认证模式 ──→ 验证 Windchill 数据库密码
```

### 同步架构

```
Windchill MethodServer
      │
      ├─ Principal Management API / LDAP Synchronizer
      │       │
      │       ├─ 读取 AD 用户/用户组树
      │       ├─ 映射到 Windchill 参与者（wt.org.WTUser / wt.org.WTGroup）
      │       └─ 按规则排除/包含特定 OU
      │
      └─ OData REST API (WRS)
              │
              └─ 外部系统通过 OData 查询用户信息
```

### 关键概念

| 概念 | 说明 |
|:-----|:------|
| **CN (Common Name)** | 用户的显示名称，如 `张三` |
| **OU (Organizational Unit)** | 组织单元，用于分组管理 |
| **DC (Domain Component)** | 域组件，如 `dc=example,dc=com` |
| **sAMAccountName** | Windows 登录名，Windchill 通常映射为用户名 |
| **userPrincipalName (UPN)** | 用户主体名称，如 `zhangsan@example.com` |
| **memberOf** | AD 用户所属组的属性（多值） |
| **LDAP Synchronizer** | Windchill 内置的 LDAP 同步工具 |
| **Principal Management OData** | Windchill REST 服务中的用户管理 API |

## 详细配置步骤

### 方式一：通过 `xconfmanager` 命令行配置（推荐）

#### 1.1 停止 MethodServer

```bash
windchill stop
```

#### 1.2 配置 LDAP 认证属性

```bash
# 设置 LDAP 服务器地址（主 DC）
xconfmanager -s wt.pom.ldap.host=192.168.1.10 -t D:/ptc/Windchill_12.1/Windchill/codebase/wt.properties

# 设置 LDAP 端口（389=明文, 636=SSL）
xconfmanager -s wt.pom.ldap.port=389 -t D:/ptc/Windchill_12.1/Windchill/codebase/wt.properties

# 设置 LDAP 基准 DN
xconfmanager -s wt.pom.ldap.baseDN=dc=example,dc=com -t D:/ptc/Windchill_12.1/Windchill/codebase/wt.properties

# 设置绑定用户 DN（AD 域管理员账号）
xconfmanager -s wt.pom.ldap.bindDN=cn=Administrator,cn=Users,dc=example,dc=com -t D:/ptc/Windchill_12.1/Windchill/codebase/wt.properties

# 设置绑定用户密码
xconfmanager -s wt.pom.ldap.bindPassword=域管理员密码 -t D:/ptc/Windchill_12.1/Windchill/codebase/wt.properties

# 设置用户搜索上下文（要同步的 OU）
xconfmanager -s wt.pom.ldap.userContext=ou=Users,dc=example,dc=com -t D:/ptc/Windchill_12.1/Windchill/codebase/wt.properties

# 设置用户对象类和过滤条件
xconfmanager -s wt.pom.ldap.userObjectClass=user -t D:/ptc/Windchill_12.1/Windchill/codebase/wt.properties
xconfmanager -s wt.pom.ldap.userFilter=(objectClass=user) -t D:/ptc/Windchill_12.1/Windchill/codebase/wt.properties

# 设置用户属性映射（AD 字段 → Windchill 字段）
xconfmanager -s wt.pom.ldap.userNameAttribute=sAMAccountName -t D:/ptc/Windchill_12.1/Windchill/codebase/wt.properties
xconfmanager -s wt.pom.ldap.userFullNameAttribute=displayName -t D:/ptc/Windchill_12.1/Windchill/codebase/wt.properties
xconfmanager -s wt.pom.ldap.userEmailAttribute=mail -t D:/ptc/Windchill_12.1/Windchill/codebase/wt.properties
xconfmanager -s wt.pom.ldap.userPhoneAttribute=telephoneNumber -t D:/ptc/Windchill_12.1/Windchill/codebase/wt.properties
```

#### 1.3 配置组同步

```bash
# 设置组搜索上下文
xconfmanager -s wt.pom.ldap.groupContext=ou=Groups,dc=example,dc=com -t D:/ptc/Windchill_12.1/Windchill/codebase/wt.properties

# 设置组对象类
xconfmanager -s wt.pom.ldap.groupObjectClass=group -t D:/ptc/Windchill_12.1/Windchill/codebase/wt.properties

# 设置组名属性（AD 中 group 的 CN）
xconfmanager -s wt.pom.ldap.groupNameAttribute=cn -t D:/ptc/Windchill_12.1/Windchill/codebase/wt.properties

# 设置组成员属性（AD 中 member 字段）
xconfmanager -s wt.pom.ldap.groupMemberAttribute=member -t D:/ptc/Windchill_12.1/Windchill/codebase/wt.properties
```

#### 1.4 配置认证方式

```bash
# 启用 LDAP 认证（0=LDAP, 1=LDAP+本地, 2=仅本地）
xconfmanager -s wt.pom.authentication.mode=1 -t D:/ptc/Windchill_12.1/Windchill/codebase/wt.properties

# 设置 LDAPS（如使用 636 端口）
xconfmanager -s wt.pom.ldap.useSSL=true -t D:/ptc/Windchill_12.1/Windchill/codebase/wt.properties

# 传播配置
xconfmanager -p
```

**认证模式说明**:

| 值 | 模式 | 说明 |
|:---|:-----|:------|
| `0` | 纯 LDAP | 所有用户认证通过 AD，Windchill 本地不存储密码 |
| `1` | 混合模式 | 优先 LDAP，失败时回退到本地密码（推荐） |
| `2` | 仅本地 | 不使用 LDAP（默认） |

#### 1.5 启动 MethodServer

```bash
windchill start
```

#### 1.6 手动触发 LDAP 同步

```bash
# 使用管理员命令行工具触发用户同步
windchill wt.principal.LDAPSyncTool

# 或使用 knowagent 工具
windchill_ldap_sync()
```

### 方式二：Info*Engine LDAP 配置

对于需要 InfoEngine 组件（适配器、任务处理器、Servlet）直接访问 LDAP 的场景，需配置 `ie.ldap.*` 属性。

#### 2.1 InfoEngine LDAP 属性

```bash
# 设置 LDAP 服务器主机名（支持多台用于故障转移）
xconfmanager -s "ie.ldap.serverHostName.1=dc1.example.com" -t "codebase/WEB-INF/ieStructProperties.txt"
xconfmanager -s "ie.ldap.serverHostName.2=dc2.example.com" -t "codebase/WEB-INF/ieStructProperties.txt"

# 设置 LDAP 服务器端口
xconfmanager -s "ie.ldap.serverPort.1=389" -t "codebase/WEB-INF/ieStructProperties.txt"
xconfmanager -s "ie.ldap.serverPort.2=389" -t "codebase/WEB-INF/ieStructProperties.txt"

# 设置管理 DN 和密码（用于 InfoEngine 组件绑定 LDAP）
xconfmanager -s "ie.ldap.adminDN=cn=Administrator,cn=Users,dc=example,dc=com" -t "codebase/WEB-INF/ieStructProperties.txt"
xconfmanager -s "ie.ldap.adminPassword=域管理员密码" -t "codebase/WEB-INF/ieStructProperties.txt"

# 设置基准 DN
xconfmanager -s "ie.ldap.baseDN=dc=example,dc=com" -t "codebase/WEB-INF/ieStructProperties.txt"

# 设置 LDAP 故障转移 URL（在 wt.properties 中配置）
xconfmanager -s "wt.federation.ie.ldapServer=ldap://dc1.example.com:389 ldap://dc2.example.com:389" -t "codebase/wt.properties"

# 传播配置
xconfmanager -p
```

#### 2.2 使用 Property Administration UI

替代命令行方式，也可通过 Info*Engine Property Administration 工具配置：

```text
访问: http://<Windchill服务器>/Windchill/infoengine/jsp/admin/index.jsp
路径: 选择 LDAP Directory → 输入配置项 → Save
```

### 方式三：通过 Windchill Web UI 配置（推荐）

| 步骤 | 路径 | 说明 |
|:-----|:-----|:------|
| 1 | 站点 → 实用程序 → 身份验证配置 | 进入 LDAP 配置界面 |
| 2 | 添加 LDAP 目录 | 输入 DC 主机、端口、基准 DN |
| 3 | 配置绑定凭据 | 输入 AD 管理员 CN 和密码 |
| 4 | 配置用户同步映射 | 设置 sAMAccountName → 用户名，displayName → 全名 |
| 5 | 配置组同步映射 | 设置 cn → 组名，member → 成员 |
| 6 | 测试连接 | 确认 LDAP 服务器可达 |
| 7 | 保存配置 | 写入 `wt.properties` |
| 8 | 执行同步 | 立即同步或设置定时任务 |

### 方式四：LDAPS（安全 LDAP）配置

如果使用 LDAPS（端口 636），需要额外配置证书信任：

```bash
# 1. 导出 AD 域控制器证书（在 DC 上操作）
certutil -ca.cert domain-ca.cer

# 2. 复制证书到 Windchill 服务器

# 3. 导入证书到 Windchill JVM 信任库
keytool -import -trustcacerts -alias ad-domain-ca -file D:\temp\domain-ca.cer -keystore D:\ptc\Windchill_12.1\JRE\lib\security\cacerts -storepass changeit

# 4. 验证证书已导入
keytool -list -keystore D:\ptc\Windchill_12.1\JRE\lib\security\cacerts -storepass changeit | grep ad-domain-ca

# 5. 更新属性启用 LDAPS
xconfmanager -s wt.pom.ldap.port=636 -t D:/ptc/Windchill_12.1/Windchill/codebase/wt.properties
xconfmanager -s wt.pom.ldap.useSSL=true -t D:/ptc/Windchill_12.1/Windchill/codebase/wt.properties
xconfmanager -p
```

## 验证检查清单

### 基础验证

- [ ] LDAP 连接测试通过（站点 → 身份验证配置 → 测试连接）
- [ ] AD 用户能在 Windchill 用户管理列表中看到
- [ ] AD 用户组能在 Windchill 组管理列表中看到
- [ ] AD 用户能使用域密码登录 Windchill
- [ ] AD 用户的邮箱、全名等属性正确同步到 Windchill
- [ ] AD 用户所属组与 Windchill 中的组对应关系正确

### SQL 验证（连接 Windchill 数据库）

```sql
-- 查看从 AD 导入的用户（来源为 LDAP）
SELECT u.id, u.name, u.fullname, u.email, u.createTimestamp
FROM windchill.wtuser u
WHERE u.name NOT IN ('Administrator', 'wcadmin', 'guest')
ORDER BY u.createTimestamp DESC;

-- 检查用户来源标识
SELECT u.id, u.name, u.ldapDN, u.domain
FROM windchill.wtuser u
WHERE u.ldapDN IS NOT NULL;

-- 查看同步的用户组
SELECT g.id, g.name, g.description
FROM windchill.wtgroup g
WHERE g.name NOT IN ('Administrators', 'SiteAdministrators', 'All')
ORDER BY g.name;

-- 检查组-用户成员关系
SELECT g.name AS group_name, u.name AS user_name
FROM windchill.wtgroup g
JOIN windchill.groupmembers gm ON g.id = gm.groupid
JOIN windchill.wtuser u ON gm.memberid = u.id
WHERE u.ldapDN IS NOT NULL
ORDER BY g.name, u.name;
```

### 命令行验证

```bash
# 检查 LDAP 配置是否生效
xconfmanager -d wt.pom.ldap.host
xconfmanager -d wt.pom.ldap.port
xconfmanager -d wt.pom.ldap.baseDN
xconfmanager -d wt.pom.authentication.mode

	# 查看 wt.properties 中所有 LDAP 相关配置
	grep "ldap" /ptc/Windchill_11.0/Windchill/codebase/wt.properties  # [Windows: findstr]
	# Windows: findstr "ldap" D:\ptc\Windchill_12.1\Windchill\codebase\wt.properties
```

### OData API 验证

```bash
# 通过 WRS OData API 查看用户列表
curl -u wcadmin:wcadmin \
  "http://localhost:7380/Windchill/odata/v3/POMPrincipalMgmt/Principals?\$filter=contains(UserName,'zhang')&\$top=10"

# 查看用户组列表
curl -u wcadmin:wcadmin \
  "http://localhost:7380/Windchill/odata/v3/POMPrincipalMgmt/Principals?\$filter=isGroup eq true&\$top=20"
```

## 日志与排查方法

### 相关日志文件

| 日志路径 | 用途 |
|:---------|:------|
| `D:/ptc/Windchill_12.1/Windchill/logs/ldap/methodserver.log` | LDAP 认证和同步日志 |
| `D:/ptc/Windchill_12.1/Windchill/logs/ldap/ldapsync.log` | LDAP 同步工具详细日志 |
| `D:/ptc/Windchill_12.1/Windchill/logs/methodserver.log` | MethodServer 主日志 |

### LDAP Debug 日志开启

```bash
# 临时开启 LDAP 调试日志
xconfmanager -s wt.pom.ldap.debug=true -t D:/ptc/Windchill_12.1/Windchill/codebase/wt.properties

# 设置日志级别（在 log4j.properties 中追加）
echo "log4j.logger.wt.pom.ldap=DEBUG" >> D:/ptc/Windchill_12.1/Windchill/codebase/log4j.properties

# 重启生效
windchill stop && windchill start
```

### 排查常用命令

```bash
# 1. 检查 LDAP 服务器是否可达
telnet 192.168.1.10 389

# 2. 使用 ldapsearch 验证 AD 查询（在 Windchill 服务器上）
ldapsearch -H ldap://192.168.1.10:389 -D "cn=Administrator,cn=Users,dc=example,dc=com" -w "密码" -b "ou=Users,dc=example,dc=com" "(objectClass=user)" sAMAccountName displayName mail

# 3. 测试 Windchill 用户认证（排查认证失败问题）
windchill wt.principal.LDAPSyncTool -testLogin -user zhangsan -password 用户密码

# 4. 检查系统属性
windchill wt.principal.LDAPSyncTool -printProperties
```

## 定时同步配置

### 使用方法一：Windows 任务计划程序

创建计划任务，每天夜间执行同步：

```batch
:: sync_ldap.bat
@echo off
cd /d D:\ptc\Windchill_12.1\Windchill\bin
call windchill wt.principal.LDAPSyncTool >> D:\ptc\Windchill_12.1\Windchill\logs\ldap\scheduled_sync.log 2>&1
```

### 使用方法二：knowagent 定时任务

在 knowagent 平台中配置定时同步（推荐）：

```
# 在 knowagent 聊天中设置定时同步
"设置每天早上 3:00 执行 LDAP 用户同步"
```

## 常见问题（FAQ）

### Q1: LDAP 连接测试失败

**现象**: Windchill 管理界面测试 LDAP 连接时提示 "Connection refused" 或 "Timeout"

**原因**:
1. 防火墙阻止了 389/636 端口
2. AD 服务器 IP 地址错误
3. Windchill 服务账号无网络权限

**解决**:
```bash
# 在 Windchill 服务器上验证网络可达性
telnet 192.168.1.10 389

# 如果不通，检查：
# - Windows 防火墙入站规则是否开放 389 端口
# - 域控制器是否允许远程 LDAP 查询
# - Windchill 服务器是否在同一网段
```

### Q2: 用户同步成功但无法登录

**现象**: AD 用户已导入 Windchill，但使用域密码登录提示 "用户名或密码错误"

**原因**: 认证模式设置为 `0`（纯 LDAP）但 LDAP 连接参数错误，或认证模式为 `2`（仅本地）

**解决**:
```bash
# 1. 检查当前认证模式
xconfmanager -d wt.pom.authentication.mode

# 2. 修改为混合模式（优先 LDAP，失败回退本地）
xconfmanager -s wt.pom.authentication.mode=1 -t D:/ptc/Windchill_12.1/Windchill/codebase/wt.properties
xconfmanager -p
windchill stop && windchill start

# 3. 逐个排查 LDAP 参数
# 检查 bindDN 是否有查询权限
# 检查 userContext 是否覆盖用户所在 OU
```

### Q3: 用户无法在组中看到

**现象**: AD 用户和组都已同步，但用户不在预期的组成员中

**原因**:
1. AD 中的组是 "全局组" 而非 "通用组"（在某些域架构下）
2. `groupMemberAttribute` 配置错误
3. 嵌套组未被展开

**解决**:
```bash
# 1. 检查组搜索配置
xconfmanager -d wt.pom.ldap.groupContext
xconfmanager -d wt.pom.ldap.groupMemberAttribute

# 2. 直接 ldapsearch 验证组成员关系
ldapsearch -H ldap://192.168.1.10:389 -D "cn=Administrator,cn=Users,dc=example,dc=com" -w "密码" -b "cn=Engineering,ou=Groups,dc=example,dc=com" member

# 3. 如需展开嵌套组，启用嵌套组支持
xconfmanager -s wt.pom.ldap.nestedGroupsEnabled=true -t D:/ptc/Windchill_12.1/Windchill/codebase/wt.properties
xconfmanager -p
```

### Q4: LDAPS 证书错误

**现象**: 使用 636 端口时报 `javax.net.ssl.SSLHandshakeException` 或 `sun.security.validator.ValidatorException`

**原因**: AD 域控制器的 SSL 证书未被 Windchill JVM 信任

**解决**:
```bash
# 1. 导出 DC 证书（在域控上）
certutil -ca.cert dc-cert.cer

# 2. 导入到 Windchill JVM 信任库
keytool -import -trustcacerts -alias ad-dc -file D:\temp\dc-cert.cer -keystore D:\ptc\Windchill_12.1\JRE\lib\security\cacerts -storepass changeit

# 3. 验证
keytool -list -keystore D:\ptc\Windchill_12.1\JRE\lib\security\cacerts -storepass changeit | grep ad-dc

# 4. 重启 MethodServer
windchill stop && windchill start
```

### Q5: 同步后用户属性为空（如邮箱、电话）

**现象**: 用户能从 AD 同步到 Windchill，但邮箱、电话等字段为空

**原因**: 属性映射配置不正确，AD 中的字段名与 Windchill 预期不匹配

**解决**:
```bash
# 1. 查看当前属性映射
xconfmanager -d wt.pom.ldap.userEmailAttribute
xconfmanager -d wt.pom.ldap.userPhoneAttribute

# 2. 用 ldapsearch 确认 AD 中的实际字段名
ldapsearch -H ldap://192.168.1.10:389 ... "zhangsan" mail telephoneNumber displayName

# 3. 修改映射（如果 AD 使用其他字段名）
xconfmanager -s wt.pom.ldap.userEmailAttribute=mail -t D:/ptc/Windchill_12.1/Windchill/codebase/wt.properties
xconfmanager -s wt.pom.ldap.userPhoneAttribute=telephoneNumber -t D:/ptc/Windchill_12.1/Windchill/codebase/wt.properties
xconfmanager -p
```

### Q6: LDAP 同步超时或卡死

**现象**: 执行 `LDAPSyncTool` 时长时间无响应，或日志异常终止

**原因**:
1. AD 目录树过大（超过 5000 个用户）
2. 网络不稳定
3. Windchill JVM 内存不足

**解决**:
```bash
# 1. 缩小同步范围（限定到特定 OU）
xconfmanager -s wt.pom.ldap.userContext=ou=WindchillUsers,dc=example,dc=com -t D:/ptc/Windchill_12.1/Windchill/codebase/wt.properties

# 2. 添加分页支持
xconfmanager -s wt.pom.ldap.pagedResultSize=1000 -t D:/ptc/Windchill_12.1/Windchill/codebase/wt.properties

# 3. 增加 JVM 超时设置
xconfmanager -s wt.pom.ldap.timeout=120000 -t D:/ptc/Windchill_12.1/Windchill/codebase/wt.properties

xconfmanager -p
```

### Q7: 用户登录成功但某些功能提示无权限

**现象**: AD 用户能登录 Windchill，但访问某些功能时提示权限不足

**原因**: 用户虽然从 AD 同步了，但未分配到对应的 Windchill 角色/权限策略

**解决**:
```sql
-- 1. 查看用户当前权限
SELECT p.name AS user_name, pp.name AS policy_name
FROM windchill.wtuser p
JOIN windchill.rolepolicy rp ON rp.principal = p.id
JOIN windchill.policyparticipant pp ON rp.policy = pp.id
WHERE p.name = 'zhangsan';

-- 2. 通过 Windchill 管理界面为用户添加角色：
--    站点 → 参与者管理 → 用户 → zhangsan → 权限 → 添加角色
```

## knowagent 工具对应

### 可用工具

| knowagent 工具 | 功能 | 对应文档步骤 |
|:---------------|:-----|:-------------|
| `windchill_ldap_status()` | 查看 LDAP 配置状态 | 验证检查 |
| `windchill_ldap_sync()` | 执行 LDAP 用户同步 | 步骤 1.6 |
| `windchill_server_status()` | 查看 Windchill 整体状态 | 前置条件 |
| `windchill_server_methodserver(action="restart")` | 重启 MethodServer | 步骤 1.5 |
| `windchill_database_query(sql)` | 执行数据库查询 | 验证 SQL |
| `windchill_odata_query(endpoint)` | OData API 查询 | OData 验证 |
| `windchill_generate_xml(type)` | 生成 Windchill 配置 XML | 方式三 UI 配置 |

### knowagent 使用示例

```python
# 在 knowagent 聊天中：
"执行 LDAP 用户同步"

# 或手动调用：
windchill_ldap_sync()

# 检查同步结果：
windchill_database_query(
    "SELECT name, fullname, email, ldapDN FROM windchill.wtuser WHERE ldapDN IS NOT NULL"
)
```

## 最佳实践与注意事项

| 注意点 | 说明 |
|:-------|:------|
| **配置前备份** | 修改前备份：`cp wt.properties wt.properties.bak` (Linux) / `copy wt.properties wt.properties.bak` (Windows) |
| **先测试后同步** | 首次配置时开启 `wt.pom.ldap.debug=true`，确认日志无异常后再关闭 |
| **OU 粒度控制** | 不要同步整个域，指定特定 OU 减小同步范围和网络开销 |
| **密码不存储在本地** | LDAP 模式下，Windchill 不存储用户密码，安全风险降低 |
| **使用服务账号** | 不要使用个人账号作为 bindDN，应创建专用的域服务账号 |
| **定期同步** | 建议每天至少同步一次（夜间），或配置实时同步（需 PTC 高级许可） |
| **备份信任库** | 修改 JVM cacerts 前先备份：`cp cacerts cacerts.bak` (Linux) / `copy cacerts cacerts.bak` (Windows) |
| **组成员嵌套** | 默认不展开嵌套组，如需嵌套支持需显式开启 `nestedGroupsEnabled=true` |

## 参考资料

- PTC Windchill Help Center「Integrating with LDAP/Active Directory」
  https://support.ptc.com/help/windchill/r13.0.0.0/en/Windchill_Help_Center/WHCCategories.html
- PTC Principal Management OData API
  https://support.ptc.com/help/windchill_rest_services/r2.5/en/
- PTC CS24927 - AD Integration Troubleshooting Guide
- 相关文档:
  - [Windchill 克隆系统 SOP](./Windchill-克隆系统SOP.md)
  - [Windchill OData 排查指南](./Windchill-OData排查指南.md)
  - [Windchill 类型和属性配置 SOP](./Windchill-类型属性配置SOP.md)
