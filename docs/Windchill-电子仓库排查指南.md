# Windchill 电子仓库（Vault）排查指南

| 文档编号 | 版本 | 创建日期 | 适用系统 |
|---------|------|---------|---------|
| PISX-SOP-SYS-007 | V1.0 | 2026-06-24 | Windchill PDMLink |

---

## 1. 概述

### 1.1 文档用途

本文档用于指导运维人员排查 Windchill 电子仓库（Vault）相关故障，涵盖从状态检查、文件内容验证、复制同步到缓存清理的完整流程。适用于 Windchill 系统管理员和一线运维人员。

### 1.2 适用场景

本文档适用于以下 7 类场景：

| 编号 | 场景 | 紧急程度 |
|------|------|---------|
| S1 | 用户上传文件后提示"电子仓库不可用" | 高 |
| S2 | 打开文件时提示"内容文件找不到"或 404 | 高 |
| S3 | 主/备站点文件复制失败 | 中 |
| S4 | Vault 缓存目录磁盘空间告警 | 中 |
| S5 | 电子仓库迁移或重命名后文件无法访问 | 高 |
| S6 | 元数据与文件系统不一致 | 低 |
| S7 | 跨站点（Cross-Site）同步失败 | 高 |

### 1.3 前置条件

- Windchill 系统管理员账号（`wcadmin` 或 `Administrator` 角色）
- Windchill shell 环境访问权限（`$WT_HOME` 已配置）
- 数据库查询权限（至少 `select`）
- 文件系统访问权限（vault 目录所在服务器的 SSH/控制台）

### 1.4 KnowAgent 工具对应表

| 排查任务 | KnowAgent 建议工具 | 文档章节 |
|---------|-------------------|---------|
| 查看 vault 状态 | Windchill Shell / DB 查询 | 3.1 |
| 查询 content 表 | DB 查询 | 3.2 |
| 检查文件是否存在 | 文件系统命令 | 3.2.2 |
| 检查复制状态 | Windchill Shell / DB 查询 | 3.3 |
| 清理缓存文件 | 手动操作 | 3.4 |
| 重新同步站点 | Windchill Shell | 4.5 |

---

## 2. 原理与架构

### 2.1 电子仓库概念

Windchill 电子仓库（Vault）是管理 CAD/Office 文件物理存储的逻辑单元。每次用户在 Windchill 中上传/检入文件时，系统会将文件写入 vault 对应的文件系统目录，同时在数据库中记录元数据。

```
用户上传文件
      │
      ▼
┌──────────────┐     ┌──────────────┐     ┌──────────────────┐
│  Windchill   │────►│   Vault      │────►│  文件系统目录     │
│  应用服务器   │     │   逻辑单元    │     │  /net/wtdata/... │
└──────────────┘     └──────────────┘     └──────────────────┘
      │                      │
      ▼                      ▼
┌──────────────┐     ┌──────────────┐
│  数据库       │     │  缓存目录     │
│  (wtcontent) │     │  /cache/...  │
└──────────────┘     └──────────────┘
```

### 2.2 四种电子仓库类型

| 类型 | 说明 | 典型用途 |
|------|------|---------|
| **Primary Vault** | 主仓库，文件首次写入的目标 | 日常上传/检入 |
| **Replica Vault** | 副本仓库，主仓库的复制目标 | 异地容灾 |
| **Mount Vault** | 挂载仓库，指向其他站点的目录 | 跨站点文件共享 |
| **Cache Vault** | 缓存仓库，存放最近访问文件的副本 | 加速文件读取 |

### 2.3 文件存储与读取流程

**存储流程：**

```
用户检入文件
    │
    1. Windchill 生成 content ID（UUID）
    │
    2. 根据 vault 规则选择目标 vault
    │
    3. 计算存储路径: <vault_root>/<prefix>/<content_id>.vmd
    │
    4. 写入文件到文件系统
    │
    5. 写入数据库关键表:
       - wtcontent（文件元数据）
       - wtcontent_vault（内容与仓库关联）
       - wtcontentcache（缓存记录）
    │
    6. 更新缓存目录
    │
    7. 触发复制（如果配置了 replica）
```

**读取流程：**

```
用户打开文件
    │
    1. 查询 wtcontent 表获取文件元数据
    │
    2. 检查本地缓存是否存在
       ├── 是 → 直接读取缓存文件
       └── 否 → 从主 vault 目录读取 → 写入缓存
    │
    3. 如果主 vault 文件不存在
       ├── 有 replica → 从 replica 复制到缓存
       └── 无 replica → 报错 "内容文件不存在"
```

### 2.4 关键数据库表

| 表名 | 主要字段 | 说明 |
|------|---------|------|
| `wtcontent` | `ida3a4`, `filename`, `filesize`, `vaultid_blob`, `contentstream_blob` | 文件内容元数据 |
| `wtcontent_vault` | `ida3b8`, `ida3c8` | 内容与电子仓库的关联关系 |
| `wtvault` | `ida2b2`, `name`, `state`, `rootpath_text`, `mountpath_text` | 电子仓库定义及路径配置 |
| `wtcontentcache` | `ida2a4`, `contentida3a4`, `cachepath_text` | 缓存记录 |
| `wtcontent_replica_queue` | `contentid`, `state`, `enqueuedate`, `errormessage` | 复制队列状态 |

---

## 3. 详细排查步骤

### 3.1 电子仓库状态检查

#### 3.1.1 查看所有电子仓库状态

**方法 A：Windchill Shell**

```bash
# 查看所有仓库状态
$WT_HOME/bin/windchill shell

# 通过 Windchill API 查询仓库（具体命令依版本而定）
# Windchill 12.x+ 推荐使用管理员 UI 或直接查 DB
```

**方法 B：数据库查询**

```sql
-- 查询所有电子仓库定义
SELECT ida2b2, name,
  CASE
    WHEN state = 0 THEN 'ACTIVE'
    WHEN state = 1 THEN 'INACTIVE'
    WHEN state = 2 THEN 'READ_ONLY'
    ELSE 'UNKNOWN'
  END AS status,
  rootpath_text AS root_path,
  mountpath_text AS mount_path,
  description_text
FROM wtvault
ORDER BY name;
```

**预期输出（示例）：**

```
NAME               STATUS      ROOT_PATH
─────────────────────────────────────────────────────────
PrimaryVault       ACTIVE      /net/wtdata/vaults/master
ReplicaVault       ACTIVE      /net/wtdata/vaults/replica
CacheVault         ACTIVE      /net/wtdata/vaults/cache
```

**异常判断：**
- `status` 不为 `ACTIVE` → 仓库被禁用或异常
- 磁盘使用率超过 80% → 空间预警

#### 3.1.2 查看 vault 配置详情

```bash
# 查看电子仓库根路径
xconfmanager -d wt.vault.rootpath

# 查看挂载路径
xconfmanager -d wt.vault.mountpath

# 导出所有配置并过滤 vault 相关项
xconfmanager -d  # 注: -dump参数不存在, 用-d逐属性查 | grep -i vault
```

#### 3.1.3 检查 MethodServer 服务状态

```bash
# 检查 Windchill 服务整体状态
$WT_HOME/bin/windchill status

# 检查 MethodServer 状态
$WT_HOME/bin/windchill status -d wt.method.MethodServer
```

#### 3.1.4 检查磁盘空间

```bash
# 查看所有挂载点磁盘使用
df -h

# 查看各 vault 目录占用
du -sh $WT_HOME/vaults/*/

# 查看 inode 使用率
df -i | grep -E 'vault|data|storage'

# 按文件大小排序查看大文件
find $WT_HOME/vaults -type f -size +100M -exec ls -lh {} \; | sort -k5 -rh | head -20
```

---

### 3.2 文件内容检查

#### 3.2.1 通过数据库查询文件元数据

当用户报告特定文件无法访问时，先定位文件的内容 ID。

**SQL 查询 1：通过文件名搜索**

```sql
SELECT c.ida3a4, c.filename, c.filesize,
       TO_CHAR(c.modifieddate, 'YYYY-MM-DD HH24:MI:SS') AS modified,
       v.name AS vault_name, v.rootpath_text AS vault_root
FROM wtcontent c
JOIN wtcontent_vault cv ON c.ida3a4 = cv.ida3b8
JOIN wtvault v ON cv.ida3c8 = v.ida2b2
WHERE c.filename LIKE '%待查找文件名%'
ORDER BY c.modifieddate DESC;
```

**SQL 查询 2：通过对象编号（OID）查找关联内容**

```sql
-- 替换 :oid 为实际的对象 ID
SELECT c.ida3a4, c.filename, c.filesize,
       v.name AS vault_name, v.rootpath_text AS vault_root
FROM wtcontent c
JOIN wtcontent_vault cv ON c.ida3a4 = cv.ida3b8
JOIN wtvault v ON cv.ida3c8 = v.ida2b2
JOIN <关联表> ref ON ref.<content_column> = c.ida3a4
WHERE ref.<object_column> = :oid;
```

**SQL 查询 3：检查 content stream 是否完整**

```sql
SELECT c.ida3a4, c.filename, c.filesize,
       DBMS_LOB.GETLENGTH(c.contentstream_blob) AS content_length
FROM wtcontent c
WHERE c.ida3a4 = :contentId;
```

> 说明：Oracle 使用 `DBMS_LOB.GETLENGTH`，PostgreSQL 使用 `OCTET_LENGTH`。如果 `content_length` 为 0 或 NULL ，说明文件内容未正确写入 blob 字段。

#### 3.2.2 验证文件系统中文件存在性

获取到文件路径后，在文件系统层面验证：

```bash
# 检查 vault 目录是否存在
ls -la /net/wtdata/vaults/master/

# 根据 content ID 查找实际文件
find /net/wtdata/vaults -name "*<contentIdPrefix>*" -type f 2>/dev/null

# 检查文件大小是否与数据库记录一致
ls -lh /net/wtdata/vaults/master/ab/cd/ef/<contentId>.vmd

# 使用 stat 获取详细信息
stat /net/wtdata/vaults/master/ab/cd/ef/<contentId>.vmd

# 检查文件类型是否为有效二进制
file /net/wtdata/vaults/master/ab/cd/ef/<contentId>.vmd
```

**常见异常：**

| 现象 | 可能原因 |
|------|---------|
| 文件不存在 | 文件被手动删除、迁移未完成、复制失败 |
| 文件大小为 0 | 写入中断、磁盘空间满 |
| 文件权限不对 | windchill 用户无读取权限 |
| 文件为不可识别格式 | Vault 文件被覆盖或损坏 |

#### 3.2.3 检查文件权限

```bash
# 检查 vault 根目录权限
ls -ld /net/wtdata/vaults/master

# 确认所有者和组
stat -c "%U:%G %A" /net/wtdata/vaults/master

# 测试 windchill 用户能否读取文件
sudo -u windchill test -r /net/wtdata/vaults/master/ab/cd/ef/<contentId>.vmd \
  && echo "可读" || echo "不可读"
```

**正确权限设置：**
- vault 目录所有者：`windchill:windchill`
- 目录权限：`755`（`drwxr-xr-x`）
- 文件权限：`644`（`-rw-r--r--`）

---

### 3.3 复制同步检查

#### 3.3.1 查看复制队列状态

```sql
-- 检查复制队列积压统计
SELECT state,
  CASE
    WHEN state = 0 THEN 'QUEUED'
    WHEN state = 1 THEN 'RUNNING'
    WHEN state = 2 THEN 'COMPLETED'
    WHEN state = 3 THEN 'FAILED'
    ELSE 'UNKNOWN'
  END AS status,
  COUNT(*) AS count,
  MIN(enqueuedate) AS oldest,
  MAX(enqueuedate) AS latest
FROM wtcontent_replica_queue
GROUP BY state
ORDER BY state;

-- 查看具体的失败条目
SELECT contentid, enqueuedate, errormessage
FROM wtcontent_replica_queue
WHERE state = 3  -- FAILED
ORDER BY enqueuedate DESC;
```

**解读：**
- `QUEUED` 条目过多（>1000）→ 复制积压
- `FAILED` 条目持续增长 → 复制失败需要排查
- `RUNNING` 长时间没有变化 → 复制卡死

#### 3.3.2 查看复制 Agent 配置和状态

```bash
# 检查 ContentReplicator 服务
$WT_HOME/bin/windchill status -d wt.content.ContentReplicator

# 查看复制服务日志
tail -200 $WT_HOME/logs/ContentReplicator*.log

# 如果未运行，手动启动
$WT_HOME/bin/windchill start -d wt.content.ContentReplicator
```

#### 3.3.3 检查网络连通性

```bash
# 如果配置了远程复制，测试网络
ping <replica_server_hostname>

# 测试端口连通性
nc -zv <replica_server> <port> 2>&1

# 检查 DNS 解析
nslookup <replica_server>
```

#### 3.3.4 手动触发复制

```bash
# 重启复制服务以重新处理队列
$WT_HOME/bin/windchill stop -d wt.content.ContentReplicator
$WT_HOME/bin/windchill start -d wt.content.ContentReplicator

# 等待一段时间后检查是否已处理
sleep 30
$WT_HOME/bin/windchill status -d wt.content.ContentReplicator
```

---

### 3.4 缓存检查与清理

#### 3.4.1 查看缓存目录使用情况

```bash
# 查看缓存目录大小
du -sh $WT_HOME/vaults/cache/

# 查看缓存目录文件数量
find $WT_HOME/vaults/cache -type f | wc -l

# 按大小排序查看最大的 10 个缓存文件
du -sh $WT_HOME/vaults/cache/* | sort -rh | head -10

# 检查缓存目录所在磁盘
df -h $WT_HOME/vaults/cache
```

#### 3.4.2 检查缓存配置

```bash
# 查看缓存参数
xconfmanager -d wt.cache.vault.location
xconfmanager -d wt.cache.vault.maxSize
xconfmanager -d wt.cache.vault.maxAge
```

**关键参数：**
- `wt.cache.vault.maxSize` - 最大缓存大小（MB），默认 1024
- `wt.cache.vault.maxAge` - 文件最大缓存时间（分钟），默认 1440（1 天）

#### 3.4.3 手动清理缓存

```bash
# 方案一：停止服务后清理（推荐，安全可靠）
$WT_HOME/bin/windchill stop
mv $WT_HOME/vaults/cache $WT_HOME/vaults/cache_backup_$(date +%Y%m%d_%H%M%S)
mkdir -p $WT_HOME/vaults/cache
chown windchill:windchill $WT_HOME/vaults/cache
chmod 755 $WT_HOME/vaults/cache
$WT_HOME/bin/windchill start

# 方案二：在线清理过期缓存（不中断服务）
find $WT_HOME/vaults/cache -atime +30 -delete
```

> **注意：** 清理缓存不会丢失数据，仅会影响首次读取速度。后续访问文件时会从 vault 重新建立缓存副本。

#### 3.4.4 检查缓存命中情况

```bash
# 检查 MethodServer 日志中的缓存命中/未命中统计
grep -i "cache.*hit\|cache.*miss" $WT_HOME/logs/MethodServer*.log | tail -50
```

---

## 4. 常见问题排查

### 4.1 电子仓库不可用（场景 S1）

**现象：** 用户上传/检入文件时提示 "Vault is not available" 或 "Content store error"。

**排查步骤：**

```bash
# 步骤 1：确认 vault 状态
sqlplus $DB_USER/$DB_PASS@$DB_SID <<EOF
SELECT name,
  CASE state
    WHEN 0 THEN 'ACTIVE' WHEN 1 THEN 'INACTIVE'
    WHEN 2 THEN 'READ_ONLY' ELSE 'UNKNOWN'
  END AS status
FROM wtvault;
EOF

# 步骤 2：检查磁盘空间
df -h | grep -E 'vault|data|wtdata'

# 步骤 3：检查 vault 目录是否可写
su - windchill -c "touch $WT_HOME/vaults/master/.write_test \
  && rm $WT_HOME/vaults/master/.write_test \
  && echo '可写' || echo '不可写'"

# 步骤 4：检查 MethodServer 日志
grep -i "vault.*error\|content.*exception\|IOError" $WT_HOME/logs/MethodServer*.log | tail -50
```

**解决方法：**

| 原因 | 解决方法 |
|------|---------|
| 磁盘空间不足（使用率 > 95%） | 清理旧文件或扩展卷 |
| 目录不可写 | `chown -R windchill:windchill <vault_root>` |
| Vault 状态为 INACTIVE 或 READ_ONLY | 通过管理员 UI 或 DB 更新为 ACTIVE |
| MethodServer 异常 | 重启 MethodServer |

```bash
# 修复权限（如果目录所有者不正确）
chown -R windchill:windchill $WT_HOME/vaults/master
chmod 755 $WT_HOME/vaults/master

# 重启 MethodServer
$WT_HOME/bin/windchill stop
$WT_HOME/bin/windchill start
```

### 4.2 内容文件找不到（场景 S2）

**现象：** 用户下载/预览文件时提示 "Content not found" 或浏览器返回 404。

**排查步骤：**

```bash
# 步骤 1：通过 OID 或文件名查找 content 记录
# 在管理员 UI 中获取 OID，或使用文件名查询

# 步骤 2：在文件系统中查找
contentId="<从 DB 查询到的 ID>"
find $WT_HOME/vaults -name "*${contentId}*" -type f 2>/dev/null

# 步骤 3：如果本地没有，检查是否配置了 replica 或外部存储
# 查看 vault 配置
grep -i "replica\|external\|archive" $WT_HOME/site/site.conf 2>/dev/null
```

**原因分析：**

| 原因 | 判断方法 |
|------|---------|
| 文件被误删除 | DB 有记录，文件系统无文件 |
| 文件路径变化（迁移后） | DB 中的 rootpath_text 与实际目录不匹配 |
| 文件在 replica 上但主 vault 没有 | 检查 DB 中文件所属 vault 与实际文件位置 |

**解决方法：**

```bash
# 方法 1：在缓存中搜索（缓存可能还有副本）
find $WT_HOME/vaults/cache -name "*${contentId}*" -type f 2>/dev/null

# 方法 2：从 replica 恢复
# 手动从 replica 服务器复制文件到 master vault
scp windchill@replica-server:/net/wtdata/vaults/replica/ab/cd/ef/${contentId}.vmd \
    /net/wtdata/vaults/master/ab/cd/ef/

# 方法 3：从最近的备份恢复
# 需要找到对应时间点的 vault 目录备份
```

### 4.3 复制失败（场景 S3）

**现象：** 主站点的文件没有同步到备站点，或复制队列中有大量失败记录。

**排查步骤：**

```bash
# 步骤 1：检查复制队列状态
sqlplus $DB_USER/$DB_PASS@$DB_SID <<EOF
SELECT state, COUNT(*) AS count,
  MIN(enqueuedate) AS oldest, MAX(enqueuedate) AS latest
FROM wtcontent_replica_queue
GROUP BY state;
EOF

# 步骤 2：查看失败详情
sqlplus $DB_USER/$DB_PASS@$DB_SID <<EOF
SELECT contentid, enqueuedate, SUBSTR(errormessage, 1, 200) AS error
FROM wtcontent_replica_queue
WHERE state = 3 AND ROWNUM <= 20
ORDER BY enqueuedate DESC;
EOF

# 步骤 3：检查目标服务器状态
ping replica-server.company.com

# 步骤 4：检查复制日志
tail -100 $WT_HOME/logs/ContentReplicator*.log
```

**常见失败原因：**

| 错误信息 | 可能原因 | 解决方法 |
|---------|---------|---------|
| "Disk quota exceeded" | 目标磁盘空间不足 | 清理目标服务器空间 |
| "Connection refused" | 目标服务未启动或防火墙阻止 | 检查目标 MethodServer |
| "No route to host" | 网络不通 | 检查网络和路由 |
| "Permission denied" | 目标目录权限不足 | 修复目标目录权限 |
| "File not found" | 源文件已被删除 | 检查源 vault 文件 |

**解决方法：**

```bash
# 方法 1：重启复制服务
$WT_HOME/bin/windchill stop -d wt.content.ContentReplicator
$WT_HOME/bin/windchill start -d wt.content.ContentReplicator

# 方法 2：清除失败的复制条目（谨慎使用，仅当主仓库内容可安全忽略复制时）
# 通过 DB 管理员清理
```

### 4.4 缓存异常（场景 S4）

**现象：** 缓存目录占满磁盘、用户读取文件速度缓慢。

**排查步骤：**

```bash
# 步骤 1：检查缓存目录使用量
du -sh $WT_HOME/vaults/cache/
df -h $WT_HOME/vaults/cache/

# 步骤 2：检查缓存配置是否合理
xconfmanager -d wt.cache.vault.maxSize
xconfmanager -d wt.cache.vault.maxAge

# 步骤 3：检查 I/O 性能
iostat -x 2 5 | grep -E 'vault|sd|nvme'
```

**解决方法：**

```bash
# 方法 1：在线清理（不停止服务）
find $WT_HOME/vaults/cache -atime +30 -delete

# 方法 2：离线清理（推荐）
$WT_HOME/bin/windchill stop
mv $WT_HOME/vaults/cache $WT_HOME/vaults/cache.bak
mkdir -p $WT_HOME/vaults/cache
chown windchill:windchill $WT_HOME/vaults/cache
$WT_HOME/bin/windchill start

# 方法 3：调整缓存参数
xconfmanager -s wt.cache.vault.maxSize=2048 -t $WT_HOME/wt.properties
xconfmanager -s wt.cache.vault.maxAge=2880 -t $WT_HOME/wt.properties
# 重启 MethodServer 生效
$WT_HOME/bin/windchill stop && $WT_HOME/bin/windchill start
```

### 4.5 元数据不一致（场景 S6）

**现象：** 数据库 `wtcontent` 表中的记录与文件系统实际文件不一致。

**排查步骤：**

```sql
-- 步骤 1：统计数据库记录数
SELECT COUNT(*) AS db_record_count FROM wtcontent;

-- 步骤 2：统计各 vault 记录数
SELECT v.name, COUNT(*) AS db_count
FROM wtcontent_vault cv
JOIN wtvault v ON cv.ida3c8 = v.ida2b2
GROUP BY v.name;
```

```bash
# 步骤 3：统计文件系统文件数
find $WT_HOME/vaults/master -type f 2>/dev/null | wc -l
```

> 注意：由于 Windchill 文件存储采用哈希目录结构且可能包含非 content 文件，数据库记录数与文件数之间存在一定的合理差异属于正常现象。重点关注的是单个具体文件的 DB 记录与实际文件的存在性是否匹配。

**解决方法：**

- 对于 **有 DB 记录但文件缺失** 的情况：从备份恢复或重建内容
- 对于 **有文件但无 DB 记录** 的情况：通常是历史残留，不影响系统运行

### 4.6 跨站点同步失败（场景 S7）

**现象：** 分布式部署中，A 站点上传的文件在 B 站点无法访问。

**排查步骤：**

```bash
# 步骤 1：检查跨站点 vault 映射配置
grep -i "vault\|replica\|site" $WT_HOME/site/site.conf

# 步骤 2：检查站点间通信
ping <remote_site_host>
nc -zv <remote_site_host> <windchill_port>

# 步骤 3：检查复制服务是否在两站点都正常运行
$WT_HOME/bin/windchill status -d wt.content.ContentReplicator
```

**解决方法：**

- 确认两站点的 vault 根路径配置一致
- 如果使用了符号链接或 NFS 挂载，确认挂载状态正常
- 检查防火墙规则是否允许复制端口

### 4.7 迁移后异常（场景 S5）

**现象：** 电子仓库从旧路径迁移到新路径后，原有文件无法访问。

**排查步骤：**

```bash
# 步骤 1：确认新路径配置
xconfmanager -d wt.vault.rootpath
xconfmanager -d wt.vault.mountpath

# 步骤 2：检查符号链接情况
ls -la $WT_HOME/vaults/

# 步骤 3：检查新目录权限
ls -ld <new_vault_path>
stat -c "%U:%G %A" <new_vault_path>

# 步骤 4：检查 MethodServer 日志中的路径错误
grep -i "vault\|path\|FileNotFound\|not found" $WT_HOME/logs/MethodServer*.log | tail -50

# 步骤 5：检查 DB 中是否记录旧路径
sqlplus $DB_USER/$DB_PASS@$DB_SID <<EOF
SELECT name, rootpath_text, mountpath_text
FROM wtvault
WHERE rootpath_text LIKE '%old_path%'
   OR mountpath_text LIKE '%old_path%';
EOF
```

**解决方法：**

```bash
# 方法 1：如果使用了符号链接，确保指向新路径
ln -sfn /new/vault/location /net/wtdata/vaults/master

# 方法 2：更新 DB 中的路径记录
# 注意：先备份 wtvault 表
sqlplus $DB_USER/$DB_PASS@$DB_SID <<EOF
UPDATE wtvault
SET rootpath_text = REPLACE(rootpath_text, '/old/path', '/new/path'),
    mountpath_text = REPLACE(mountpath_text, '/old/path', '/new/path')
WHERE rootpath_text LIKE '%/old/path%';
COMMIT;
EOF

# 方法 3：重启服务后验证
$WT_HOME/bin/windchill stop && $WT_HOME/bin/windchill start
```

---

## 5. 验证检查清单

排查完成后，按以下清单逐项确认：

- [ ] 所有电子仓库状态为 `ACTIVE`（`wtvault.state = 0`）
- [ ] `wtcontent_replica_queue` 中无积压或失败条目
- [ ] Vault 目录所在磁盘使用率低于 80%
- [ ] 缓存目录所在磁盘使用率低于 80%
- [ ] Vault 目录权限正确（`windchill:windchill`, `755`/`644`）
- [ ] 选中的问题文件在文件系统中存在且大小与 DB 记录一致
- [ ] 问题文件可通过 Windchill 正常下载
- [ ] 跨站点文件可正常访问（如适用）
- [ ] MethodServer 日志中无持续抛出的 vault/content 相关错误
- [ ] 清理/修复操作后系统其他功能正常

---

## 6. 最佳实践与注意事项

### 6.1 日常维护建议

| 频率 | 操作 | 说明 |
|------|------|------|
| 每日 | 检查磁盘空间 | `df -h` 监控 vault 和缓存目录 |
| 每日 | 检查复制队列 | `wtcontent_replica_queue` 积压情况 |
| 每周 | 检查 vault 状态 | DB 查询 `wtvault` 确认状态正常 |
| 每月 | 清理过期缓存 | >30 天未访问的文件清理 |
| 每季 | 全量 vault 审计 | 核对 DB 记录与文件系统的数量偏差 |
| 每季 | 备份策略验证 | 确认 vault 目录包含在备份范围中 |

### 6.2 配置建议

- **缓存大小**：建议设为同时使用人数 × 典型文件大小的 20%-30%
  - 单服务器：2048-4096 MB
  - 集群环境：每节点 1024-2048 MB
- **缓存有效期**：2880 分钟（2 天）是一个合理的平衡值
- **磁盘预留**：vault 目录至少保留 20% 空闲空间
- **文件系统格式**：推荐 XFS 或 ext4，避免使用 NTFS/CIFS 作为主 vault 存储
- **复制线程数**：默认 5，可根据网络带宽和文件量调整

```bash
# 推荐的缓存配置
xconfmanager -s wt.cache.vault.maxSize=2048 -t $WT_HOME/wt.properties
xconfmanager -s wt.cache.vault.maxAge=2880 -t $WT_HOME/wt.properties
```

### 6.3 注意事项

1. **不要直接修改 vault 目录中的文件**。所有文件读写必须通过 Windchill API。
2. **备份策略必须覆盖 vault 目录**。vault 目录损坏且无备份时，即使 DB 元数据完整，文件内容也不可恢复。
3. **迁移操作前务必全量备份** vault 目录和数据库。
4. **清理缓存时避开业务高峰期**，清理后首次访问速度会暂时下降。
5. **文件路径中的哈希子目录**（如 `ab/cd/ef/`）是 Windchill 自动按 content ID 前缀生成的，不要手动修改目录结构。
6. **修改 wtvault 表数据前务必备份该表**。
7. **大文件的复制操作建议安排在非工作时间执行**。

---

## 7. 相关文档

| 文档编号 | 文档名称 | 关联内容 |
|---------|---------|---------|
| PISX-SOP-SYS-001 | Windchill 安装部署指南 | 系统初始搭建与配置参考 |
| PISX-SOP-SYS-002 | Windchill 后台任务监控指南 | 复制队列深入监控与告警 |
| PISX-SOP-SYS-003 | Windchill 备份与恢复指南 | Vault 目录备份与恢复策略 |
| PISX-SOP-SYS-004 | Windchill 日志分析指南 | MethodServer 日志定位 |
| PISX-SOP-SYS-005 | Windchill 性能优化指南 | 缓存配置调优 |
| PISX-SOP-SYS-006 | Windchill 跨站点配置指南 | 多站点 vault 映射配置 |

---

## 8. 附录

### 附录 A：排查命令速查表

| 操作 | 命令 |
|------|------|
| 查看 vault 列表 | `SELECT name, state FROM wtvault;` |
| 查看 vault 根路径 | `xconfmanager -d wt.vault.rootpath` |
| 查看缓存配置 | `xconfmanager -d wt.cache.vault.maxSize` |
| 查看复制队列 | `SELECT state, COUNT(*) FROM wtcontent_replica_queue GROUP BY state;` |
| 查看复制日志 | `tail -f $WT_HOME/logs/ContentReplicator*.log` |
| 查看 MethodServer 日志 | `tail -f $WT_HOME/logs/MethodServer*.log` |
| 重启 MethodServer | `$WT_HOME/bin/windchill stop && $WT_HOME/bin/windchill start` |
| 启动复制服务 | `$WT_HOME/bin/windchill start -d wt.content.ContentReplicator` |
| 查看 vault 目录大小 | `du -sh $WT_HOME/vaults/*/` |
| 清理缓存目录 | `find $WT_HOME/vaults/cache -atime +30 -delete` |

### 附录 B：SQL 查询汇总

```sql
-- 1. 所有电子仓库列表
SELECT name,
  CASE state WHEN 0 THEN 'ACTIVE' WHEN 1 THEN 'INACTIVE' WHEN 2 THEN 'READ_ONLY' ELSE 'UNKNOWN' END AS status,
  rootpath_text, mountpath_text
FROM wtvault
ORDER BY name;

-- 2. 按文件名查找内容
SELECT c.ida3a4, c.filename, c.filesize, v.name AS vault_name, v.rootpath_text
FROM wtcontent c
JOIN wtcontent_vault cv ON c.ida3a4 = cv.ida3b8
JOIN wtvault v ON cv.ida3c8 = v.ida2b2
WHERE c.filename LIKE '%关键字%';

-- 3. 检查 content stream 长度
SELECT ida3a4, filename, filesize,
  DBMS_LOB.GETLENGTH(contentstream_blob) AS content_length
FROM wtcontent
WHERE ida3a4 = :contentId;

-- 4. 复制队列统计
SELECT state,
  CASE state WHEN 0 THEN 'QUEUED' WHEN 1 THEN 'RUNNING'
    WHEN 2 THEN 'COMPLETED' WHEN 3 THEN 'FAILED' ELSE 'UNKNOWN' END AS status,
  COUNT(*) AS count
FROM wtcontent_replica_queue
GROUP BY state
ORDER BY state;

-- 5. 按仓库统计内容分布
SELECT v.name, COUNT(*) AS content_count
FROM wtcontent_vault cv
JOIN wtvault v ON cv.ida3c8 = v.ida2b2
GROUP BY v.name
ORDER BY content_count DESC;

-- 6. 最近 7 天修改的内容
SELECT ida3a4, filename, filesize,
  TO_CHAR(modifieddate, 'YYYY-MM-DD HH24:MI:SS') AS modified
FROM wtcontent
WHERE modifieddate > SYSDATE - 7
ORDER BY modifieddate DESC;
```

### 附录 C：KnowAgent 工具调用示例

#### 查询文档是否存在

```python
from app.windchill.client import create_client_from_settings

client = create_client_from_settings()
documents = client.query_documents(search="Draw-001", limit=5)
for doc in documents:
    print(f"  Number: {doc.get('Number')}")
    print(f"  Name: {doc.get('Name')}")
    print(f"  Version: {doc.get('Version')}")
    print(f"  Folder: {doc.get('FolderLocation')}")
```

#### 同步 Windchill 数据

```python
from app.windchill.sync import sync_from_windchill

result = sync_from_windchill()
print(f"  Created: {result.created}")
print(f"  Updated: {result.updated}")
print(f"  Errors: {result.errors}")
```

#### 检查 BOM 关联文件

```python
# 获取 BOM 明细并检查关联文档是否存在
bom = client.get_part_bom(part_number="DRAW-001")
for item in bom.get("items", []):
    print(f"  Part: {item['partNumber']}")
    print(f"  Documents: {item.get('associatedDocs', [])}")
```

---

> **文档修订记录**
>
> | 版本 | 修订日期 | 修订内容 | 修订人 |
> |------|---------|---------|-------|
> | V1.0 | 2026-06-24 | 初稿，涵盖电子仓库排查全流程 | 标准化团队 |
