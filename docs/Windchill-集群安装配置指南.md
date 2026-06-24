# Windchill 集群安装配置指南

- **文档编号**: PISX-SOP-SYS-016
- **版本**: A3
- **分类**: 系统架构
- **用途**: Windchill 集群环境的安装、配置、验证与故障排查
- **适用范围**: Windchill PDMLink 11.x / 12.x / 13.x
- **前置条件**:
  - 所有节点已安装相同版本的 Windchill 基础系统（单机模式可运行）
  - 各节点之间网络互通，hosts 解析正确（FQDN 可互相 ping 通）
  - 共享存储（NAS/SAN）已挂载且权限正确
  - 负载均衡器（F5 / Nginx / HAProxy）已就位
  - Oracle RAC 或 SQL Server 集群数据库已就绪
  - 相关参考文档: `Windchill-系统安装指南.md`、`Windchill-RehostSOP.md`、`Windchill-系统性能优化指南.md`

---

## 1. 集群架构

### 1.1 整体拓扑

```
                        ┌─────────────────────┐
                        │   负载均衡器 (LB)    │
                        │  Session Affinity ON │
                        └──────┬──────────┬───┘
                               │          │
                    ┌──────────▼──┐  ┌───▼──────────┐
                    │  节点 A     │  │  节点 B       │
                    │ (主缓存)    │  │ (缓存客户端)  │
                    │             │  │               │
                    │ MethodServer│  │ MethodServer  │
                    │ BackgroundMS│  │ (无Background)│
                    │ 队列处理器  │  │               │
                    └──────┬──────┘  └───────┬───────┘
                           │                  │
                    ┌──────▼──────────────────▼───────┐
                    │       共享存储 (NAS/SAN)         │
                    │   ┌─────────────────────────┐   │
                    │   │    Vault / master        │   │
                    │   │    /Windchill/vaults     │   │
                    │   └─────────────────────────┘   │
                    └─────────────────────────────────┘
                                    │
                    ┌───────────────▼────────────────┐
                    │         Oracle RAC / DB         │
                    └────────────────────────────────┘
```

### 1.2 两种集群模式

| 模式 | 说明 | 适用场景 |
|:-----|:------|:----------|
| **相同节点集群** | 所有节点均可协商成为主缓存节点，通过选举机制决定 | 节点配置相同，无需特定主节点 |
| **专用主节点集群** | 通过 `wt.cache.main.hostname` 明确指定主节点，其余节点固定为缓存客户端 | 主节点配置更高，或需要确定性控制 |

### 1.3 关键通信机制

| 组件 | 通信方式 | 说明 |
|:-----|:----------|:------|
| MethodServer ↔ Cache | RMI | 缓存数据同步，必须绑定统一 hostname |
| MethodServer ↔ DB | JDBC | 所有节点连接同一数据库 |
| Vault | NFS / CIFS | 共享保险库文件存储，确保并发写入安全 |
| 负载均衡 ↔ MethodServer | HTTP(S) | 需开启 Session Affinity |

### 1.4 knowagent 知识库引用

在 knowagent 平台中，可通过以下入口查询相关集群知识:

```
你: 查询 Windchill 集群配置参数说明
系统: 调用 knowledge_retrieve(query="Windchill 集群 wt.cache 配置")

你: 查询负载均衡 Session Affinity 配置要求
系统: 调用 knowledge_retrieve(query="Windchill 负载均衡 Session Affinity")
```

---

## 2. 核心配置参数

### 2.1 主要参数表

| 参数 | 说明 | 示例值 | 必填 |
|:-----|:------|:--------|:-----|
| `wt.rmi.server.hostname` | 集群统一 RMI 主机名，通常为 LB 地址 | `windchill-cluster.company.com` | 是 |
| `wt.cache.main.hostname` | 主缓存节点 FQDN | `wc-node01.company.com` | 是 |
| `wt.cache.main.secondaryHosts` | 从节点 FQDN 列表（逗号分隔） | `wc-node02.company.com,wc-node03.company.com` | 专用模式 |
| `wt.fv.basedir` | 共享保险库基路径 | `//nas/windchill/vaults` | 是 |
| `wt.cache.cacheSize` | 缓存大小 (MB) | `256` | 推荐 |
| `wt.cache.main.cacheSize` | 主节点缓存大小 | `512` | 可选 |
| `wt.cache.useGlobalCache` | 是否使用全局缓存 | `true` | 是 |
| `wt.rmi.server.port` | RMI 端口 | `1099` | 默认 |

### 2.2 Oracle RAC 相关参数（如启用）

```properties
wt.connection.driverClass=oracle.jdbc.OracleDriver
wt.connection.url=jdbc:oracle:thin:@(DESCRIPTION=(ADDRESS_LIST=(ADDRESS=(PROTOCOL=TCP)(HOST=rac-scan.company.com)(PORT=1521)))(CONNECT_DATA=(SERVICE_NAME=windchill)))
wt.connection.username=windchill
wt.connection.password=encrypted_password
wt.use.rac=true
```

---

## 3. 安装配置步骤

### 3.1 基础环境准备（所有节点）

**步骤 1: 确认 hosts 解析**

```bash
# 所有节点 /etc/hosts 保持一致
cat >> /etc/hosts << 'EOF'
192.168.1.10  wc-node01.company.com  wc-node01
192.168.1.11  wc-node02.company.com  wc-node02
192.168.1.12  wc-node03.company.com  wc-node03
192.168.1.20  windchill-cluster.company.com  # LB VIP
EOF
```

**步骤 2: 验证网络连通**

```bash
ping -c 3 wc-node01.company.com
ping -c 3 wc-node02.company.com
ping -c 3 wc-node03.company.com
nc -zv wc-node01.company.com 1099
```

**步骤 3: 挂载共享存储**

```bash
# NFS 示例
mount -t nfs nas-storage:/exports/windchill-vaults /Windchill/vaults
# 验证挂载
df -h | grep vaults
```

### 3.2 基础安装（所有节点）

所有节点执行相同版本的 Windchill 安装。详细安装步骤请参考 `Windchill-系统安装指南.md`。

```bash
# 检查已安装版本
Windchill/bin/wtver
```

> **注意**: 每个节点安装完成后，先以单机模式启动验证一次，确保基础安装无误后再配置集群。

### 3.3 配置集群属性（主节点）

**步骤 1: 设置统一 RMI 主机名**

```bash
cd /Windchill/bin

xconfmanager -s wt.rmi.server.hostname=windchill-cluster.company.com \
  -t /Windchill/codebase/wt.properties

xconfmanager -s wt.rmi.server.port=1099 \
  -t /Windchill/codebase/wt.properties
```

**步骤 2: 配置缓存模式（专用主节点集群）**

```bash
# 指定本节点为主缓存
xconfmanager -s wt.cache.main.hostname=wc-node01.company.com \
  -t /Windchill/codebase/wt.properties

# 列出从节点
xconfmanager -s "wt.cache.main.secondaryHosts=wc-node02.company.com,wc-node03.company.com" \
  -t /Windchill/codebase/wt.properties

# 启用全局缓存
xconfmanager -s wt.cache.useGlobalCache=true \
  -t /Windchill/codebase/wt.properties
```

**步骤 3: 配置共享保险库**

```bash
xconfmanager -s wt.fv.basedir=/Windchill/vaults \
  -t /Windchill/codebase/wt.properties
```

**步骤 4: 配置缓存大小（推荐）**

```bash
xconfmanager -s wt.cache.cacheSize=256 \
  -t /Windchill/codebase/wt.properties

xconfmanager -s wt.cache.main.cacheSize=512 \
  -t /Windchill/codebase/wt.properties
```

**步骤 5: 应用配置**

```bash
xconfmanager -p
```

### 3.4 同步配置到从节点

将主节点的 `wt.properties` 文件复制到所有从节点:

```bash
# 在主节点
cp /Windchill/codebase/wt.properties /tmp/wt.properties.cluster

# 分发到从节点（示例使用 scp）
scp /tmp/wt.properties.cluster wc-node02:/Windchill/codebase/wt.properties
scp /tmp/wt.properties.cluster wc-node03:/Windchill/codebase/wt.properties

# 在从节点执行配置生效
ssh wc-node02 "cd /Windchill/bin && xconfmanager -p"
ssh wc-node03 "cd /Windchill/bin && xconfmanager -p"
```

### 3.5 验证配置生效

```bash
# 查看已生效的配置
xconfmanager -d wt.cache.main.hostname
xconfmanager -d wt.rmi.server.hostname
xconfmanager -d wt.cache.main.secondaryHosts
xconfmanager -d wt.fv.basedir
```

预期输出示例:

```
wt.cache.main.hostname = wc-node01.company.com
wt.rmi.server.hostname = windchill-cluster.company.com
wt.cache.main.secondaryHosts = wc-node02.company.com,wc-node03.company.com
wt.fv.basedir = /Windchill/vaults
```

### 3.6 负载均衡器配置

**Nginx 示例配置**:

```nginx
upstream windchill_cluster {
    ip_hash;   # 关键: 启用 Session Affinity
    server wc-node01.company.com:8080 max_fails=3 fail_timeout=30s;
    server wc-node02.company.com:8080 max_fails=3 fail_timeout=30s;
    server wc-node03.company.com:8080 max_fails=3 fail_timeout=30s;
}

server {
    listen 443 ssl;
    server_name windchill-cluster.company.com;

    ssl_certificate     /etc/ssl/certs/windchill.crt;
    ssl_certificate_key /etc/ssl/private/windchill.key;

    location / {
        proxy_pass http://windchill_cluster;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        # WebSocket 支持
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";

        # 超时设置
        proxy_connect_timeout 30s;
        proxy_read_timeout 300s;
        proxy_send_timeout 300s;
    }
}
```

**F5 BIG-IP 要点**:

| 配置项 | 值 |
|:-------|:----|
| Load Balancing Method | **Least Connections with Session Persistence** |
| Persistence Profile | **Source Address Affinity** (或 Cookie 持久化) |
| Health Monitor | HTTP `/Windchill/servlet/HealthCheck` 或 TCP 8080 |
| SNAT | Auto Map |

**验证负载均衡**:

```bash
# 确认所有节点均被命中
for i in $(seq 1 10); do
  curl -s -o /dev/null -w "%{http_code} %{remote_ip}\n" \
    https://windchill-cluster.company.com/Windchill/servlet/HealthCheck
done
```

### 3.7 启动集群

```bash
# 先启动主节点
ssh wc-node01 "cd /Windchill/bin && ./wtstart.sh"

# 等待主节点就绪后启动从节点
sleep 30
ssh wc-node02 "cd /Windchill/bin && ./wtstart.sh"
ssh wc-node03 "cd /Windchill/bin && ./wtstart.sh"

# 检查所有 MethodServer 进程
ps -ef | grep MethodServer
```

---

## 4. 集群 Rehost

### 4.1 使用场景

集群 rehost 用于以下场景:
- 机房迁移（更换 IP 段）
- 主机名变更
- 负载均衡器地址变更
- 从物理机迁移到虚拟机

### 4.2 rehost.properties 配置

创建 `rehost_clustermaster.properties`:

```properties
# ---- 基本配置 ----
old.archivoice.host=旧主机名
new.archivoice.host=新主机名

# ---- 集群主节点 ----
cluster.master.gateway=新主节点 FQDN
cluster.slave.hostnames=新从节点1FQDN,新从节点2FQDN

# ---- 数据库 ----
new.db.service.name=新数据库服务名
new.db.host.name=新数据库主机

# ---- 保险库 ----
new.vault.directory.root=新共享保险库路径
```

### 4.3 执行 Rehost

```bash
# 主节点
rehost.bat conf/rehost_clustermaster.properties

# 从节点（分别执行）
rehost.bat conf/rehost_clusterslave.properties
```

详细 rehost 步骤请参考 `Windchill-RehostSOP.md`。

---

## 5. 验证检查清单

以下项目必须在集群配置完成后逐项验证:

- [ ] **所有节点 MethodServer 进程正常启动**
  ```bash
  ps -ef | grep MethodServer | grep -v grep
  ```
- [ ] **负载均衡器可以正常转发请求**
  ```bash
  curl -I https://windchill-cluster.company.com/Windchill/
  ```
- [ ] **Session 保持正常工作**（连续请求落在一个节点）
  ```bash
  curl -b session.txt -c session.txt \
    https://windchill-cluster.company.com/Windchill/servlet/HomePage 2>/dev/null
  ```
- [ ] **组件缓存同步验证**（在一个节点创建/修改的对象可在另一节点查询到）
- [ ] **保险库文件可正常上传和下载**（测试文件 vault 操作）
- [ ] **队列处理器运行正常**
  ```bash
  xconfmanager -d wt.queue.receiver.hostname
  ```
- [ ] **Oracle RAC 故障切换验证**（停掉一个 RAC 节点，验证业务不受影响）
- [ ] **节点故障切换验证**（停止一个节点，负载均衡自动路由到其他节点）
- [ ] **日志无重大异常**
  ```bash
  grep -i "error\|exception\|failed" /Windchill/logs/methodserver.log | tail -20
  ```

### 数据库验证 SQL

```sql
-- 检查是否有活跃的 session 连接到数据库
SELECT inst_id, username, machine, program, status
FROM gv$session
WHERE username = 'WINCHILL'
ORDER BY inst_id, machine;

-- 检查 RAC 负载分布
SELECT inst_id, COUNT(*) AS session_count
FROM gv$session
WHERE username = 'WINCHILL'
GROUP BY inst_id;

-- 验证集群节点心跳
SELECT * FROM v$cluster_interconnects;
```

---

## 6. 常见问题

| 问题 | 可能原因 | 排查命令 / 解决方法 |
|:-----|:----------|:---------------------|
| MethodServer 启动失败: `java.rmi.ConnectException` | `wt.rmi.server.hostname` 配置错误，或者 hostname 无法解析 | `nslookup windchill-cluster.company.com`；检查 `/etc/hosts` |
| 节点间缓存不一致，一个节点修改的数据在其他节点查不到 | `wt.cache.main.hostname` 配置错误，或缓存客户端未连接正确的主节点 | `xconfmanager -d wt.cache.main.hostname`；检查 `methodserver.log` 中的 `Cache joined` 日志 |
| Session 频繁丢失，用户登录后页面跳回登录页 | 负载均衡器未启用 Session Affinity | 检查 LB 的 persistence/persistence-type 配置 |
| 上传文件后打开报"文件不存在" | 共享保险库路径 `wt.fv.basedir` 未指向共享存储 | `df -h` 确认 vaults 目录为共享挂载点；`xconfmanager -d wt.fv.basedir` |
| 队列任务一直 pending 不执行 | 队列处理器仅在 Background MethodServer 上运行 | 确认主节点启动了 Background MS: `ps -ef \| grep Background` |
| 从节点无法加入缓存 | 从节点 `wt.cache.main.hostname` 被误设或 RMI 端口不通 | `nc -zv 主节点FQDN 1099`；检查防火墙规则 |
| 负载均衡器健康检查失败 | 后端 MethodServer 未启动或 health check URL 配置错误 | `curl http://localhost:8080/Windchill/servlet/HealthCheck` |
| 数据库连接池耗尽 | 集群节点数增加后连接数未调大 | 检查 `wt.connection.max` 参数；`SELECT COUNT(*) FROM v$session WHERE username='WINDCHILL'` |

### 数据库排查语句

```sql
-- 查看 Windchill 数据库连接分布
SELECT machine, COUNT(*) AS connections
FROM v$session
WHERE username = 'WINDCHILL'
  AND status = 'ACTIVE'
GROUP BY machine
ORDER BY connections DESC;

-- 检查是否有死锁
SELECT sid, serial#, username, blocking_session, wait_event
FROM v$session
WHERE blocking_session IS NOT NULL;

-- 查看缓存相关的锁
SELECT name, type, mode_held, mode_requested
FROM v$lock
WHERE type IN ('TM', 'TX');
```

### 日志排查命令

```bash
# 查看 MethodServer 启动过程中缓存初始化的日志
grep -i "cache\|cluster\|join" /Windchill/logs/methodserver.log | head -30

# 查看 RMI 注册情况
grep -i "rmi\|register\|unbind" /Windchill/logs/methodserver.log

# 实时跟踪日志
tail -f /Windchill/logs/methodserver.log | grep -i "error\|exception\|warn"
```

---

## 7. 最佳实践和注意事项

### 7.1 集群规划

| 项目 | 推荐配置 |
|:-----|:----------|
| 节点数量 | 至少 2 个，推荐 3 个（主 + 2 从） |
| 主节点规格 | CPU 8核+ / 内存 32GB+ (包含 Background MS 消耗) |
| 从节点规格 | CPU 8核+ / 内存 16GB+ |
| 共享存储 | NAS 专用高性能存储，10GbE 网络 |
| 负载均衡器 | 建议硬件 LB（F5）或 Nginx 主备 |
| 数据库 | Oracle RAC 2 节点 |

### 7.2 缓存配置建议

- **`wt.cache.cacheSize`** 根据可用内存调整，不建议超过物理内存的 50%
- 主节点缓存大小 (`wt.cache.main.cacheSize`) 建议为从节点的 2 倍
- 如果内存充足，可关闭缓存驱逐策略:
  ```properties
  wt.cache.useSoftReferences=false
  wt.cache.singleBucket=true
  ```

### 7.3 运维注意事项

1. **启动顺序**: 始终先启动主节点（主缓存），等待完全就绪后再启动从节点。关闭时反向操作。
2. **滚动更新**: 需要重启 MethodServer 时，逐节点操作，确保至少一个节点在线。
3. **共享存储**: 绝对不要对 vaults 目录使用 rsync 同步——所有节点必须挂载同一共享存储。
4. **时钟同步**: 所有节点必须 NTP 同步，缓存过期机制依赖系统时间。
5. **Session 超时**: 负载均衡器的 Session 超时时间不应小于 Windchill session 超时时间（`wt.session.maxInactiveInterval`，默认 30 分钟）。
6. **日志收集**: 建议统一日志收集（如 ELK），方便跨节点排查问题。

### 7.4 性能监控

| 指标 | 命令 / 工具 | 告警阈值 |
|:-----|:------------|:----------|
| 缓存命中率 | `xconfmanager -d wt.cache.statistics` | 低于 80% 需调优 |
| RMI 响应时间 | `tcpdump port 1099` + Wireshark | > 5ms 提示网络延迟 |
| 节点负载 | `top` / `htop` | CPU > 80% 持续 5 分钟 |
| 连接池水位 | SQL: `SELECT COUNT(*) FROM v$session` | 超过 max 80% |
| 共享存储 IO | `iostat -x 1` | await > 20ms |

### 7.5 knowagent 工具集成

安装和排障过程中，可通过 knowagent 平台快速查询知识:

```
# 查询集群配置参数
你: 查找 Windchill 集群 wt.cache 参数配置
系统: 调用 knowledge_retrieve(query="Windchill cluster wt.cache configuration")
→ 输出: 参数说明和推荐值

# 排查缓存同步问题
你: 集群缓存不同步怎么排查
系统: 调用 knowledge_retrieve(query="Windchill 集群缓存同步问题排查")
→ 输出: 检查点清单和对应命令

# 查询负载均衡配置
你: Windchill Session Affinity 配置要求
系统: 调用 knowledge_retrieve(query="Windchill load balancer session affinity sticky session")
→ 输出: LB 配置要点

# 数据库连接问题
你: Windchill 集群数据库连接池耗尽怎么办
系统: 调用 knowledge_retrieve(query="Windchill 数据库连接池 exhausted 排查")
→ 输出: 排查步骤和 SQL 语句
```

---

## 8. 参考资料

- PTC Advanced Deployment Guide「Installing and Configuring a Cluster Windchill Environment」
  https://support.ptc.com/help/windchill/r13.0.1.0/fr/Windchill_Help_Center/WCAdvDeployGuide/WCAdvDepClusterConfig_ServerClustConfigOview.html
- PTC Advanced Deployment Guide「Configuring Windchill with Oracle RAC」
  https://support.ptc.com/help/windchill/r13.0.1.0/es/Windchill_Help_Center/WCAdvDeployGuide/WCAdvDepClusterConfig_WCOracleRACConfig.html
- PTC Rehost Utility Guide (Windchill 12.0.2.0)
  https://www.ptc.com/support/-/media/support/refdocs/Windchill_PDMLink/12,-d-,0/WCRehostUtilityGuide_12_0_2_0.pdf
- PTC Rehost Utility Guide (Windchill 13.1.2.0)
  https://www.ptc.com/en/support/refdoc/Windchill_PDMLink/13_1/WCRehostUtilityGuide_13_1_2_0

### 相关文档

- `Windchill-系统安装指南.md` — Windchill 基础安装流程
- `Windchill-RehostSOP.md` — 系统迁移/重定位操作步骤
- `Windchill-MethodServer排查指南.md` — MethodServer 启动和运行问题排查
- `Windchill-系统性能优化指南.md` — 缓存和连接池调优
- `Windchill-电子仓库排查指南.md` — 保险库/Vault 相关问题排查
