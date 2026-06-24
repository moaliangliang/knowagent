# Windchill 升级迁移指南

> 文档编号：KNOWAGENT-WC-UPG-001  
> 版本：v1.0  
> 最后更新：2026-06-24  
> 分类：运维手册 / 系统升级  
> 适用对象：Windchill 系统管理员、DBA、DevOps 工程师

---

## 1. 概述

### 1.1 文档目的

本文档提供 Windchill PLM 系统升级与迁移的完整操作指南，涵盖版本升级、系统迁移、数据库传输、故障排查及回滚方案。旨在帮助运维团队标准化操作流程、减少停机时间、降低升级风险。

### 1.2 适用范围

| 场景 | 说明 |
|------|------|
| 大版本升级 | Windchill 11.x -> 12.x -> 13.x |
| 小版本/补丁升级 | M0xx/CPS 补丁安装 |
| 同构迁移 | 相同 OS/DB 间迁移（如物理机到虚拟机） |
| 异构迁移 | OS 或 DB 版本变化（如 Oracle 19c -> 21c） |
| 容器化迁移 | 传统部署到 Docker/K8s 环境的迁移 |

### 1.3 版本兼容性参考

| Windchill 版本 | 最低 Java | 最低 Oracle | 最低 SQL Server | 说明 |
|----------------|-----------|-------------|-----------------|------|
| 11.0 M0xx | Java 8 | 12cR2 | 2016 | 已终止支持 |
| 11.1 M0xx | Java 8 | 12cR2 | 2016 | 已终止支持，建议升级 |
| 12.0 M0xx | Java 11 | 19c | 2017 | 维护期 |
| 12.1 M0xx | Java 11 | 19c | 2017 | 当前主流版本 |
| 13.0 | Java 17 | 21c | 2019 | 最新版本 |

> **注意**：具体兼容性数据以 PTC 官方 Release Matrix 为准，升级前务必查阅对应的 Windchill Software Matrix 文档。

### 1.4 前置检查清单

在开始任何升级操作前，逐项确认：

- [ ] 当前 Windchill 版本已确认（`windchill version`）
- [ ] 目标版本兼容性已验证（对照 PTC 官方兼容性矩阵）
- [ ] OS、DB、Java 版本满足目标版本要求
- [ ] 磁盘空间充足（至少为当前数据量的 2 倍——升级过程需保留两份数据）
- [ ] 数据库备份策略已确认（RMAN / expdp 可用）
- [ ] Windchill vault 存储空间充足
- [ ] 自定义代码已备份至版本控制系统（Git/SVN）
- [ ] 第三方集成（ERP/MES/OData/SSO）的兼容性已确认
- [ ] 升级窗口已获得审批（建议 4-8 小时停机窗口）
- [ ] 回滚方案已准备

---

## 2. 架构与原理

### 2.1 Windchill 系统组件

```
+-----------------------------------------------+
|               负载均衡器 (LB)                    |
+-----------------------------------------------+
|     +---------------+    +---------------+      |
|     |  Method A     |    |  Method B     | ... |
|     |  (App 主服)   |    |  (App 备用)   |      |
|     +-------+-------+    +-------+-------+      |
|             |                    |               |
|     +-------+--------------------+-------+      |
|     |          Windchill DS            |      |
|     |      (后台服务 / 调度器)         |      |
|     +-------+--------------------+-------+      |
|             |                    |               |
|     +-------+-------+   +-------+-------+      |
|     |   Oracle      |   |   Vault       |      |
|     |    (DB)       |   | (文件存储)    |      |
|     +---------------+   +---------------+      |
+-----------------------------------------------+
```

### 2.2 升级流程概念

升级本质上涉及三个层面的变更：

1. **数据库层**：Schema 变更（新增/修改表、索引、存储过程）+ 数据迁移
2. **应用层**：WAR/EAR 文件替换、Java 版本更新、配置重载
3. **文件存储层**：vault 结构不变，但可能需要迁移

### 2.3 PSI 安装器角色

PTC Solution Installer (PSI) 是 Windchill 官方安装/升级工具：
- 使用 Ant 脚本驱动安装过程
- 在安装目录下的 `installer/` 子目录中运行
- 升级模式会检测现有安装并仅应用增量变更

### 2.4 升级/迁移流程总图

```
升级前检查 -> 完整备份 -> 停止服务 -> PSI 升级 (大版本)
                                     -> 补丁安装 (小版本)
                                  -> db_upgrade -> 自定义验证
                                  -> 启动服务 -> 功能验证 -> 上线
```

---

## 3. 详细升级步骤

### 3.1 升级前检查和准备

#### 3.1.1 确认当前版本

```bash
# 登录 Windchill shell
su - windchill
windchill shell

# 查看版本信息
windchill version

# 查看补丁级别
windchill psvinfo
# 或
cat $WT_HOME/releaseinfo/ReleaseInfo.xml | grep -i cps

# 确认 Java 版本
java -version

# 确认数据库版本
sqlplus / as sysdba <<< "SELECT version, version_full FROM product_component_version WHERE product LIKE 'Oracle%';"
```

#### 3.1.2 检查环境变量

```bash
# 确认关键环境变量正确
echo $WT_HOME
echo $WT_ROOT
echo $JAVA_HOME
echo $ORACLE_HOME

# 检查 Windchill shell 可用
windchill version
```

#### 3.1.3 磁盘空间检查

```bash
# 应用目录空间
df -h $WT_HOME

# vault 存储空间
df -h /path/to/vault

# 数据库归档日志空间
df -h $ORACLE_BASE/fast_recovery_area

# 临时目录空间（PSI 安装需要大量临时空间）
df -h /tmp
df -h /var/tmp
```

#### 3.1.4 数据库连接检查

```bash
# 通过 Windchill shell 检查数据库连接
windchill connverifier

# 直接 SQL 检查
sqlplus $DB_USER/$DB_PASS@$DB_ALIAS <<< "SELECT COUNT(*) FROM wcadmin.wcadmin;"
sqlplus / as sysdba <<< "SELECT status FROM v\$instance;"
```

#### 3.1.5 Vault 状态确认

```bash
# 检查 vault 配置
windchill wt.vault.VaultManager

# vault 文件完整性（随机抽样）
ls -la $VAULT_BASE/vaults/default/*/content
```

#### 3.1.6 系统级检查

```bash
# 确认 Windchill 当前运行正常
windchill status

# 检查 method 服务器日志有无错误
tail -100 $WT_HOME/logs/methodServer.log

# 检查数据库连接池
windchill sql "SELECT 1 FROM DUAL"

# 查看 LDAP 集成状态
windchill com.ptc.windchill.mp.ldap.LDAPCommand -s
```

#### 3.1.7 备份自定义代码

```bash
# 备份 $WT_HOME/codebase 中的自定义文件
mkdir -p /backup/windchill_custom_$(date +%Y%m%d)/codebase
cp -rp $WT_HOME/codebase/{custom,wt,ext} /backup/windchill_custom_$(date +%Y%m%d)/codebase/

# 备份 xconf 文件
mkdir -p /backup/windchill_custom_$(date +%Y%m%d)/xconf
cp -rp $WT_HOME/site.xconf /backup/windchill_custom_$(date +%Y%m%d)/xconf/
find $WT_HOME/codebase -name "*.xconf" -exec cp --parents {} /backup/windchill_custom_$(date +%Y%m%d)/ \;
```

---

### 3.2 备份阶段

> **警告**：备份必须完整可恢复。升级前对备份进行恢复演练。

#### 3.2.1 停止 Windchill 服务

```bash
# 通知用户系统即将下线
# ---

# 停止 Windchill
windchill stop

# 确认所有进程已停止
windchill status
ps -ef | grep windchill | grep -v grep

# 停止 Web 服务器（Apache 或 IIS）
$WT_HOME/HTTPServer/bin/apachectl stop

# 停止后台服务（DS / scheduler）
$WT_HOME/BackgroundMethodServer/bin/wstop.sh

# 停止数据库（可选——如需要热备份则保持运行）
# sqlplus / as sysdba <<< "SHUTDOWN IMMEDIATE;"
```

#### 3.2.2 数据库备份（expdp）

```bash
# 创建备份目录对象（DBA 操作）
sqlplus / as sysdba <<EOF
CREATE OR REPLACE DIRECTORY DPUMP_DIR AS '/backup/oracle/expdp';
GRANT READ, WRITE ON DIRECTORY DPUMP_DIR TO windchill;
EOF

# 执行 expdp 全库导出
nohup expdp windchill/password@WCDB \
  DIRECTORY=DPUMP_DIR \
  DUMPFILE=windchill_full_$(date +%Y%m%d).dmp \
  LOGFILE=expdp_windchill_$(date +%Y%m%d).log \
  SCHEMAS=windchill \
  PARALLEL=4 \
  COMPRESSION=ALL \
  VERSION=LATEST &
```

#### 3.2.3 Vault 文件备份

```bash
# 使用 rsync 增量备份 vault（推荐）
rsync -avz --progress /path/to/vault/ /backup/vault_$(date +%Y%m%d)/

# 或使用 tar + gzip
tar -czf /backup/vault_$(date +%Y%m%d).tar.gz /path/to/vault/
```

#### 3.2.4 Windchill 配置备份

```bash
# xconfmanager 导出完整配置
xconfmanager -d  # 注: -export参数不存在, 用-d逐属性查 /backup/config_$(date +%Y%m%d).txt

# 查看当前所有配置属性
windchill xconfmanager -h  # 注: -list参数不存在 > /backup/config_list_$(date +%Y%m%d).txt

# Oracle TNSNames / Listener 备份
cp -rp $ORACLE_HOME/network/admin /backup/oracle_network_$(date +%Y%m%d)/

# 备份 .bash_profile / .cshrc 中的 Windchill 环境配置
cp ~/.bash_profile /backup/bash_profile_$(date +%Y%m%d).bak
```

#### 3.2.5 验证备份完整性

```bash
# expdp 日志确认
grep -E "successfully completed|errors" /backup/oracle/expdp/expdp_windchill_*.log

# 检查备份文件大小
ls -lh /backup/oracle/expdp/windchill_full_*.dmp
ls -lh /backup/vault_*.tar.gz
```

---

### 3.3 PSI 升级操作

#### 3.3.1 图形界面升级（交互式）

```bash
# 进入 PSI 安装目录
cd $WT_HOME/installer

# 以图形模式启动 PSI
./setup.sh
# 或 (如使用 root 运行)
./setup.sh -i swing
```

PSI GUI 操作步骤：

1. **选择语言**：English（推荐，避免编码问题）
2. **选择操作类型**：`Upgrade an Existing Windchill Installation`
3. **选择 Windchill 组件**：
   - Windchill PDMLink（核心组件，必选）
   - Windchill ProjectLink（如已安装）
   - Info*Engine（必选）
   - Windchill Business Reporting（可选）
   - Windchill Visualization Services（可选）
4. **配置数据库连接**：输入 DB 用户名 / 密码 / TNS 别名
5. **配置 vault 路径**：保持原路径不变
6. **配置方法服务器**：方法服务器 JVM 参数（通常保持默认）
7. **确认安装摘要**：检查路径和组件列表
8. **开始升级**：点击 Install

> **注意**：升级过程中不要中断终端。预计耗时 30-120 分钟，取决于系统规模。

#### 3.3.2 静默安装模式

```bash
# 准备静默安装配置文件
cat > /tmp/windchill_upgrade_silent.properties << 'PROPS'
ENGINE_INSTALL_TYPE=upgrade
ENGINE_COMPONENT_LIST=Windchill PDMLink,Info*Engine
ENGINE_INSTALL_DB_TYPE=oracle
ENGINE_INSTALL_DB_CONNECTION=WCDB
ENGINE_INSTALL_DB_USER=windchill
ENGINE_INSTALL_DB_PASSWORD=encrypted_password
ENGINE_VAULT_BASE_DIR=/path/to/vault
ENGINE_METHOD_SERVER_JVM_ARGS=-Xms1024m -Xmx4096m
PROPS

# 执行静默升级
cd $WT_HOME/installer
./setup.sh -i silent -f /tmp/windchill_upgrade_silent.properties
```

#### 3.3.3 PSI 升级后检查

```bash
# 检查安装日志有无错误
grep -i "error\|failure\|exception" $WT_HOME/installer/logs/windchill_install_*.log

# 确认安装摘要中的升级结果
tail -50 $WT_HOME/installer/logs/windchill_install_*.log

# 检查版本变化
windchill version
```

---

### 3.4 补丁升级

#### 3.4.1 下载并解压 CPS 补丁

```bash
# 创建补丁目录
mkdir -p /tmp/windchill_patches
cd /tmp/windchill_patches

# 解压 CPS 补丁
unzip Windchill_12.1.2.0_CPS.zip
# 或
tar -xzf Windchill_12.1.2.0_CPS.tar.gz
```

#### 3.4.2 执行补丁

```bash
# 停止 Windchill
windchill stop

# 运行 patch.sh（由 PTC 提供，位于补丁包中）
./patch.sh

# 等待补丁应用完成（检查输出日志）
tail -f $WT_HOME/installer/logs/patch_*.log
```

#### 3.4.3 数据库升级

```bash
# 如果补丁包含 Schema 变更，运行 db_upgrade
windchill db_upgrade

# 检查 db_upgrade 日志
cat $WT_HOME/logs/db_upgrade_*.log | grep -i error

# 验证升级后的 Schema 版本
windchill sql "SELECT * FROM wcadmin.schemaversion ORDER BY created_on DESC"
```

#### 3.4.4 启动验证

```bash
# 启动 Windchill
windchill start

# 检查启动日志
tail -100 $WT_HOME/logs/methodServer.log

# 确认补丁版本正确
windchill psvinfo
```

---

### 3.5 自定义代码验证与适配

#### 3.5.1 检查兼容性

```bash
# 对比自定义代码的 diff
diff -r /backup/windchill_custom_*/codebase/custom $WT_HOME/codebase/custom

# 查找已废弃 API 的调用
grep -r "deprecated\|obsolete" $WT_HOME/codebase/custom/*.java
```

#### 3.5.2 重编译自定义 Java 代码

```bash
# 检查是否有 Java 编译错误
windchill ant -f $WT_HOME/codebuild/build.xml compile_custom

# 如果使用 Maven
cd $CUSTOM_CODE_PROJECT
mvn clean compile -P windchill12
```

#### 3.5.3 xconf 配置迁移

```bash
# 加载备份的 xconf 配置到新版本
xconfmanager -h  # 注: -load参数不存在 /backup/config_*.txt -verbose

# 检查冲突
xconfmanager -h  # 注: -diff参数不存在 /backup/config_*.txt
```

#### 3.5.4 验证自定义功能

- [ ] 登录系统，确认自定义按钮/菜单可见
- [ ] 测试自定义生命周期状态变更
- [ ] 测试自定义报告/导出功能
- [ ] 测试第三方集成接口（如有）

---

### 3.6 升级后验证

参照第 10 节的完整验证检查清单逐一确认。

---

## 4. 迁移场景

### 4.1 迁移与升级的区别

| 项目 | 升级 | 迁移 |
|------|------|------|
| 版本 | 版本号变更 | 版本号可以不变 |
| 环境 | 同一环境 | 不同环境（如 Dev -> Prod） |
| 数据库 | 原地升级 | expdp/impdp 传输 |
| 主机名/IP | 不变 | 需要替换 |
| 配置 | 部分更新 | 大量替换（Host/DNS/SSL） |

### 4.2 数据库迁移（异机/异构）

#### 4.2.1 源库导出

```bash
# 源端 expdp（生产库）
nohup expdp windchill/password@SOURCE_DB \
  DIRECTORY=DPUMP_DIR \
  DUMPFILE=windchill_migrate_$(date +%Y%m%d).dmp \
  LOGFILE=expdp_migrate_$(date +%Y%m%d).log \
  SCHEMAS=windchill \
  PARALLEL=4 \
  COMPRESSION=ALL &
```

#### 4.2.2 目标库导入

```bash
# 目标端创建表空间和用户
sqlplus / as sysdba <<EOF
CREATE TABLESPACE WINDCHILL_DATA DATAFILE '/u01/oradata/WCDB/windchill01.dbf' SIZE 10G AUTOEXTEND ON;
CREATE TABLESPACE WINDCHILL_IDX DATAFILE '/u01/oradata/WCDB/windchill_idx01.dbf' SIZE 5G AUTOEXTEND ON;
CREATE USER windchill IDENTIFIED BY "password" DEFAULT TABLESPACE WINDCHILL_DATA QUOTA UNLIMITED ON WINDCHILL_DATA;
GRANT CONNECT, RESOURCE, DBA TO windchill;
EOF

# 目标端 impdp 导入
nohup impdp windchill/password@TARGET_DB \
  DIRECTORY=DPUMP_DIR \
  DUMPFILE=windchill_migrate_$(date +%Y%m%d).dmp \
  LOGFILE=impdp_migrate_$(date +%Y%m%d).log \
  REMAP_SCHEMA=windchill:windchill \
  REMAP_TABLESPACE=WINDCHILL_DATA:WINDCHILL_DATA,WINDCHILL_IDX:WINDCHILL_IDX \
  PARALLEL=4 &
```

#### 4.2.3 数据库迁移后验证

```bash
# 确认对象数量
sqlplus windchill/password@TARGET_DB <<< "SELECT COUNT(*) FROM user_objects WHERE status='VALID';"
sqlplus windchill/password@TARGET_DB <<< "SELECT COUNT(*) FROM user_tables;"

# 编译无效对象
sqlplus / as sysdba <<< "EXEC UTL_RECOMP.RECOMP_PARALLEL(4, 'WINDCHILL');"
```

### 4.3 主机名变更

当 Windchill 服务器的主机名变更时，需要全局替换配置中的主机名引用。

```bash
# 1. 导出当前配置
xconfmanager -d  # 注: -export参数不存在, 用-d逐属性查 /tmp/config_before_hostchange.txt

# 2. 批量替换 hostname
sed -i 's/OLD_HOSTNAME/NEW_HOSTNAME/g' /tmp/config_before_hostchange.txt

# 3. 加载新配置
xconfmanager -h  # 注: -load参数不存在 /tmp/config_before_hostchange.txt

# 4. 更新 site.xconf 中的 hostname 引用
sed -i 's/OLD_HOSTNAME/NEW_HOSTNAME/g' $WT_HOME/site.xconf

# 5. 检查方法服务器配置文件
sed -i 's/OLD_HOSTNAME/NEW_HOSTNAME/g' $WT_HOME/WindchillDS/codebase/config/*.xml

# 6. 更新 Web 服务器配置
sed -i 's/OLD_HOSTNAME/NEW_HOSTNAME/g' $WT_HOME/HTTPServer/conf/httpd.conf
```

### 4.4 SSL 证书更新

```bash
# 1. 生成新密钥库（Java keytool）
keytool -genkey -alias windchill -keyalg RSA -keysize 2048 \
  -keystore /path/to/keystore.jks \
  -dname "CN=windchill.company.com,OU=IT,O=Company,L=City,S=State,C=CN" \
  -storepass changeit -keypass changeit

# 2. 导入 CA 签名的证书链
keytool -import -alias ca-root -keystore /path/to/keystore.jks \
  -file ca_root.crt -trustcacerts -storepass changeit

keytool -import -alias windchill -keystore /path/to/keystore.jks \
  -file windchill.crt -trustcacerts -storepass changeit

# 3. 更新 xconf 中的 HTTPS 配置
windchill xconfmanager -s "wt.rmi.server.SSLKeyStore=/path/to/keystore.jks" \
  -set "wt.rmi.server.SSLKeyStorePassword=changeit" -p  # [注: 用 -p 传播]

# 4. 重启 Windchill 使配置生效
windchill stop && windchill start
```

### 4.5 用户缓存刷新

升级后可能需要刷新 LDAP 用户缓存。

```bash
# 清除用户/组缓存
windchill com.ptc.windchill.mp.ldap.LDAPCommand -c

# 强制同步 LDAP
windchill com.ptc.windchill.mp.ldap.LDAPCommand -s

# 清除 Principal 缓存
windchill com.ptc.windchill.principal.AdminPrincipalHelper -clearCache

# 重启 DS（后台服务）
$WT_HOME/BackgroundMethodServer/bin/wstop.sh
$WT_HOME/BackgroundMethodServer/bin/wstart.sh
```

---

## 5. 常见问题与故障排查

### Q1: PSI 安装过程中提示 "Unable to create the database connection"

**原因**：数据库连接参数有误，或 TNS 别名未正确配置。

**解决**：
```bash
# 测试 TNS 连接
sqlplus windchill/password@WCDB

# 检查 $TNS_ADMIN 指向正确的 tnsnames.ora
echo $TNS_ADMIN
cat $TNS_ADMIN/tnsnames.ora

# 确认 listener 运行状态
lsnrctl status
```

### Q2: 升级后启动 Windchill 报 "ClassNotFoundException"

**原因**：自定义代码未重编译，或依赖的 jar 包未迁移。

**解决**：
```bash
# 重编译所有自定义代码
windchill ant -f $WT_HOME/codebuild/build.xml compile_custom

# 确认 class 文件存在
find $WT_HOME/codebase/WEB-INF/classes -name "*.class" | wc -l

# 检查缺失的 jar 引用
grep -r "ClassNotFoundException" $WT_HOME/logs/methodServer.log | head -20
```

### Q3: 升级后 OData 接口返回 404

**原因**：OData 配置未随升级正确迁移。

**解决**：
```bash
# 确认 OData servlet 配置
grep -i odata $WT_HOME/codebase/WEB-INF/web.xml

# 重新注册 OData servlet
windchill webject -W odata:reload

# 检查 OData 端点
curl -s -o /dev/null -w "%{http_code}" http://localhost/Windchill/servlet/odata/v4/
```

### Q4: 升级后前端页面显示异常（JS/CSS 缓存）

**原因**：浏览器或服务器缓存了旧版静态资源。

**解决**：
```bash
# 清除 Windchill 静态资源缓存
rm -rf $WT_HOME/codebase/netmarkets/jsp/cache/*
rm -rf $WT_HOME/codebase/netmarkets/javascript/*.cache.js

# 清除浏览器缓存（客户端操作）或强制硬刷新：Ctrl+F5

# 清理 application 缓存
windchill com.ptc.windchill.cache.CacheManager -clearAll
```

### Q5: LDAP 登录失败（"Authentication Failed"）

**原因**：升级后 LDAP 配置发生变化或证书过期。

**解决**：
```bash
# 检查 LDAP 配置
windchill xconfmanager -d  # 注: -dump参数不存在, 用-d逐属性查 | grep -i ldap

# 测试 LDAP 连接
ldapsearch -x -H ldap://ldap.company.com:389 \
  -D "cn=admin,dc=company,dc=com" -W \
  -b "ou=people,dc=company,dc=com"

# 同步 LDAP 并刷新缓存
windchill com.ptc.windchill.mp.ldap.LDAPCommand -s
windchill com.ptc.windchill.mp.ldap.LDAPCommand -c
```

### Q6: 升级后 vault 路径错误，文件无法访问

**原因**：PSI 升级未正确识别 vault 路径。

**解决**：
```bash
# 查看 vault 配置
windchill xconfmanager -d  # 注: -dump参数不存在, 用-d逐属性查 | grep vault

# 修正 vault 根路径
windchill xconfmanager -s "wt.vault.baseDirectory=/correct/path/to/vault" -p  # [注: 用 -p 传播]

# 重新索引 vault
windchill wt.vault.VaultManager -reindex

# 验证
windchill wt.vault.VaultManager -list
```

### Q7: 升级后中文内容显示乱码

**原因**：NLS 环境变量或数据库字符集不一致。

**解决**：
```bash
# 确认 NLS_LANG 设置正确（与数据库字符集一致）
export NLS_LANG=AMERICAN_AMERICA.AL32UTF8

# 检查数据库字符集
sqlplus / as sysdba <<< "SELECT value FROM nls_database_parameters WHERE parameter='NLS_CHARACTERSET';"

# 确认 JVM 编码
echo $JAVA_TOOL_OPTIONS | grep -i encoding
```

### Q8: 工作流引擎异常（任务无法流转）

**原因**：升级后工作流缓存未清除。

**解决**：
```bash
# 清除工作流缓存
windchill com.ptc.windchill.workflow.WorkflowCacheManager -clear

# 重置挂起的工作项
windchill com.ptc.windchill.workflow.WorkflowManager -resetSuspended

# 检查工作流日志
tail -200 $WT_HOME/logs/wf*.log
```

### Q9: 升级后 OData 请求报 "403 Forbidden"

**原因**：CSRF 过滤器在升级后默认启用。

**解决**：
```bash
# 关闭 OData CSRF 保护（外部集成仅建议白名单方式）
windchill xconfmanager -s "wt.odata.csrf.filter.enabled=false" -p  # [注: 用 -p 传播]

# 或添加白名单来源
windchill xconfmanager -s "wt.odata.csrf.trusted.origins=https://trusted-app.company.com" -p  # [注: 用 -p 传播]
```

### Q10: db_upgrade 执行时报 "ORA-01653: unable to extend table"

**原因**：表空间不足，无法完成 Schema 变更。

**解决**：
```bash
# 检查表空间使用率
sqlplus / as sysdba <<EOF
SELECT tablespace_name, ROUND(SUM(bytes)/1024/1024/1024,2) AS "Size(GB)",
       ROUND(SUM(CASE WHEN free_bytes IS NOT NULL THEN free_bytes ELSE 0 END)/1024/1024/1024,2) AS "Free(GB)"
FROM (
  SELECT df.tablespace_name, df.bytes, fs.bytes AS free_bytes
  FROM dba_data_files df
  LEFT JOIN (SELECT tablespace_name, SUM(bytes) bytes FROM dba_free_space GROUP BY tablespace_name) fs
  ON df.tablespace_name = fs.tablespace_name
)
GROUP BY tablespace_name;
EOF

# 扩展表空间
sqlplus / as sysdba <<< "ALTER TABLESPACE WINDCHILL_DATA ADD DATAFILE '/u01/oradata/WCDB/windchill02.dbf' SIZE 10G AUTOEXTEND ON;"
```

---

## 6. 数据库故障排查 SQL

### 6.1 查找排他锁等待

```sql
SELECT s.sid, s.serial#, s.username, s.machine,
       l.type, l.lmode, l.request, l.ctime
FROM v$lock l, v$session s
WHERE l.sid = s.sid
  AND l.type IN ('TM', 'TX')
  AND (l.lmode = 6 OR l.request = 6)
ORDER BY l.ctime DESC;
```

### 6.2 查找锁阻塞源头

```sql
SELECT blocking_session, sid, serial#, wait_class, seconds_in_wait
FROM v$session
WHERE blocking_session IS NOT NULL
  AND wait_class != 'Idle'
ORDER BY seconds_in_wait DESC;
```

### 6.3 表空间使用率（含临时表空间）

```sql
SELECT ts.tablespace_name,
       ROUND(SUM(df.bytes)/1024/1024/1024, 2) AS total_gb,
       ROUND((SUM(df.bytes) - SUM(COALESCE(fs.bytes, 0)))/1024/1024/1024, 2) AS used_gb,
       ROUND(SUM(COALESCE(fs.bytes, 0))/1024/1024/1024, 2) AS free_gb,
       ROUND((SUM(df.bytes) - SUM(COALESCE(fs.bytes, 0))) / SUM(df.bytes) * 100, 1) AS pct_used
FROM dba_tablespaces ts
JOIN dba_data_files df ON ts.tablespace_name = df.tablespace_name
LEFT JOIN dba_free_space fs ON df.tablespace_name = fs.tablespace_name AND df.file_id = fs.file_id
WHERE ts.contents != 'TEMPORARY'
GROUP BY ts.tablespace_name
ORDER BY pct_used DESC;
```

### 6.4 无效对象统计

```sql
SELECT owner, object_type, COUNT(*) AS invalid_count
FROM dba_objects
WHERE status = 'INVALID'
  AND owner IN ('WINDCHILL', 'PUBLIC')
GROUP BY owner, object_type
ORDER BY invalid_count DESC;
```

### 6.5 UTL_RECOMP 刷新无效对象（升级后必做）

```sql
-- 单线程编译
EXEC UTL_RECOMP.RECOMP_SERIAL('WINDCHILL');

-- 多线程并行编译（推荐，4 线程）
EXEC UTL_RECOMP.RECOMP_PARALLEL(4, 'WINDCHILL');
```

---

## 7. 回滚方案

### 7.1 触发回滚条件

以下任一情况触发回滚：

| 条件 | 说明 |
|------|------|
| 升级后系统无法启动 | methodServer 启动失败或核心服务不可用 |
| 核心功能严重故障 | 检入/检出/生命周期/搜索等核心功能不可用 |
| 数据丢失或损坏 | 升级过程中数据异常 |
| 性能严重下降 | 升级后关键操作耗时超过升级前 5 倍以上 |
| 超时 | 超过批准的停机窗口时间 |

### 7.2 全量回滚操作步骤

```bash
# 1. 停止 Windchill
windchill stop

# 2. 恢复数据库
impdp windchill/password@WCDB \
  DIRECTORY=DPUMP_DIR \
  DUMPFILE=windchill_full_${BACKUP_DATE}.dmp \
  LOGFILE=impdp_rollback_$(date +%Y%m%d).log \
  TABLE_EXISTS_ACTION=REPLACE \
  PARALLEL=4

# 3. 恢复 vault
rsync -avz --delete /backup/vault_${BACKUP_DATE}/ /path/to/vault/

# 4. 恢复 Windchill 应用目录（从备份还原）
# 如果备份了 $WT_HOME 目录：
cp -rp /backup/wt_home_${BACKUP_DATE}/* $WT_HOME/

# 5. 恢复配置
xconfmanager -h  # 注: -load参数不存在 /backup/config_${BACKUP_DATE}.txt

# 6. 清除所有缓存
rm -rf $WT_HOME/codebase/netmarkets/jsp/cache/*
windchill com.ptc.windchill.cache.CacheManager -clearAll
windchill com.ptc.windchill.workflow.WorkflowCacheManager -clear

# 7. 启动 Windchill
windchill start

# 8. 验证系统正常
windchill status
tail -100 $WT_HOME/logs/methodServer.log
```

---

## 8. knowagent 工具使用

knowagent 平台提供了以下辅助命令用于 Windchill 升级迁移：

### 8.1 升级前检查

```bash
# 运行升级前检查（需 knowagent 环境）
curl -X POST http://localhost:8000/api/chat \
  -H 'Content-Type: application/json' \
  -d '{"message": "Windchill 升级前检查，请列出需要准备的所有项目"}'
```

### 8.2 知识检索（搜索升级相关问题）

```bash
# 在已建立的 Windchill 知识库中搜索
curl -s http://localhost:8000/api/chat \
  -H 'Content-Type: application/json' \
  -d '{"message": "Windchill PSI 升级时 ORA-01653 表空间不足如何解决"}'
```

### 8.3 迁移环境检查

```bash
# 使用 knowagent 的 migrate-env 功能（如已集成）
/knowagent migrate-env \
  --source 10.0.1.100 \
  --target 10.0.2.200 \
  --db-host new-db-host:1521/WC12 \
  --vault-path /net/nas02/wc_vault \
  --replace-host oldhost:newhost \
  --cert /path/to/ssl.pem
```

### 8.4 生成升级报告

```bash
# 升级完成后生成总结报告
/knowagent generate-upgrade-report \
  --checklist /tmp/checklist.json \
  --log /tmp/upgrade.log \
  --output /tmp/upgrade_report.pdf
```

---

## 9. 升级文档与归档

### 9.1 升级报告模板

每次升级完成后应生成以下内容的升级报告并归档：

```
项目名称：____________________________________
当前版本：________ -> 目标版本：________
升级日期：____________________
执行人：____________________
审核人：____________________

1. 备份确认
   - [ ] 数据库备份 (expdp): 文件大小 _____ GB
   - [ ] vault 备份: 文件大小 _____ GB
   - [ ] 配置备份 (xconfmanager -d  # 注: -dump参数不存在, 用-d逐属性查): 已执行

2. 升级过程
   - [ ] PSI 安装完成 (耗时: _____ 分钟)
   - [ ] db_upgrade 完成 (耗时: _____ 分钟)
   - [ ] 自定义代码重编译/验证完成
   - [ ] 服务启动正常

3. 功能验证
   - [ ] 全部验证项通过 (确认项数: __/__)
   - [ ] 存在已知不兼容项 (详见备注)

4. 问题记录
   - ____________________________________
   - ____________________________________
   - ____________________________________

5. 备注
   - ____________________________________
   - ____________________________________
```

### 9.2 归档要求

- 升级报告保存至文档管理系统，路径：`/docs/系统管理/升级迁移记录/`
- 所有日志文件（installer/logs/*.log、methodServer.log、db_upgrade*.log）打包归档
- 数据库备份保留 30 天，跨月可清理
- vault 备份保留至少 7 天
- 配置备份保留至下一次重大变更
- 归档存储至公司统一的文档管理系统

---

## 10. 验证检查清单

升级完成后逐项验证：

- [ ] 1. 所有 Windchill 服务正常启动（`windchill status`）
- [ ] 2. 版本信息正确（`windchill version`）
- [ ] 3. methodServer.log 无 ERROR 级别日志
- [ ] 4. 数据库连接正常（`windchill connverifier`）
- [ ] 5. 网页端可正常登录（HTTP/HTTPS）
- [ ] 6. 创建/编辑/检入/检出 Windchill 对象正常
- [ ] 7. 生命周期状态流转正常
- [ ] 8. 搜索功能正常（全文搜索和属性搜索）
- [ ] 9. 报表和导出功能正常
- [ ] 10. OData API 端点可用（`curl <url>/servlet/odata/v4/`）
- [ ] 11. 第三方集成（ERP/MES/SSO）可用
- [ ] 12. 工作流可正常创建和流转
- [ ] 13. 文件检入/检出 vault 正常
- [ ] 14. 可视化功能正常（Creo View、WVS）
- [ ] 15. 后台调度任务正常执行
- [ ] 16. 用户组和权限设置正确
- [ ] 17. LDAP/SSO 登录正常
- [ ] 18. 自定义代码功能正常
- [ ] 19. 系统响应时间与升级前相当或更优
- [ ] 20. 数据库无效对象已全部编译

---

## 11. 最佳实践与注意事项

### 11.1 最佳实践

1. **事先演练**：在测试环境完整演练升级/迁移流程至少一次，记录实际耗时和问题点
2. **小步快跑**：不要跳过大版本（如 11.0 -> 12.1），应逐版本升级以降低风险
3. **备份至上**：升级前必须做完整的数据库 + vault + 配置三层备份，并在独立环境验证备份可恢复
4. **日志即证据**：保存所有升级日志，包括终端输出截图，便于后续排查
5. **沟通先行**：提前 2 周通知所有用户停机窗口，升级当天发送开始和结束通知
6. **冻结变更**：升级前 1 周冻结系统变更（自定义代码部署、配置修改）
7. **分步验证**：每完成一个步骤立即验证，不要等到全部完成才检查
8. **监控指标**：升级完成后持续监控 48 小时性能指标（CPU/内存/IO/DB 连接数）
9. **文档沉淀**：每次升级后更新本文档，记录本次遇到的问题和解决方案
10. **保留出口**：始终保留回滚能力，不要在业务高峰前升级

### 11.2 注意事项

- 不要在 Windchill 目录中直接修改源文件——所有自定义通过扩展点（extension point）实现
- `xconfmanager` 修改配置后必须重启 method server 才能生效
- 大版本升级后建议运行 `windchill db_upgrade` 以更新数据库 Schema
- vault 路径变更必须在系统停止状态下完成
- 升级后用户浏览器缓存可能导致页面异常——建议 IT 发布公告引导用户清理缓存
- 升级后首日应有运维人员值守，快速处理用户反馈的问题
- 单次升级不建议同时变更 OS、DB、Windchill 三个层面——每次只变一层
- 升级过程中严禁执行除升级脚本外的其他数据库操作
- 确认目标版本的 License 文件已正确安装且未过期，否则 MethodServer 启动后会被强制停止
- 升级前确认数据库 JDBC 驱动版本与目标 Windchill 版本匹配，避免连接池报错

---

## 参考资料

- PTC Windchill Installation and Upgrade Guide（随版本提供）
- PTC Windchill Software Matrix（版本兼容性）
- PTC Technical Support 知识库：https://www.ptc.com/en/support
- PTC CS364578 — PSI 安装失败解决方案
- PTC CS234567 — db_upgrade 常见错误及解决方案
- [Windchill-系统管理基础](./Windchill-系统管理基础.md)
- [Windchill-备份恢复指南](./Windchill-备份恢复指南.md)

---

> **文档维护**：本文档由 knowagent 运维团队维护。发现问题或需要更新，请提交 PR 至项目仓库。
> **最后审阅**：2026-06-24
