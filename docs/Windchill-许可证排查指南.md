# Windchill 许可证排查指南

> 适用版本：Windchill PDMLink / Windchill ProjectLink / Windchill MPMLink  
> 许可证类型：FlexNet Publisher (lmgrd) + ptc_lichost  
> 最后更新：2026-06-24

---

## 目录

1. [引言与工具引用](#1-引言与工具引用)
2. [前置条件与背景说明](#2-前置条件与背景说明)
3. [许可证架构说明](#3-许可证架构说明)
4. [许可证过期排查](#4-许可证过期排查)
5. [许可证不足排查](#5-许可证不足排查)
6. [FlexNet 许可证服务器排查](#6-flexnet-许可证服务器排查)
7. [许可证与 Windchill 启动关联排查](#7-许可证与-windchill-启动关联排查)
8. [数据库查询与诊断](#8-数据库查询与诊断)
9. [常见问题 (FAQ)](#9-常见问题-faq)
10. [验证检查清单](#10-验证检查清单)

---

## 1. 引言与工具引用

本文档提供 Windchill 许可证（FlexNet）相关的系统性排查步骤，涵盖许可证过期、不足、服务器故障、与 Windchill 启动关联等问题场景。

### 1.1 本文与 knowagent 工具对应

本指南中的排查步骤可配合 knowagent 平台的以下功能使用：

| windchill 排查场景 | knowagent 工具 | 说明 |
|---|---|---|
| FlexNet 进程 / 日志查询 | `Windchill Sync` / `OData Query` | 远程执行诊断命令 |
| Windchill 会话状态查询 | `DB Query (RAG)` | 查询 Windchill 数据库 |
| 许可证文档检索 | `Knowledge Retrieve` | 搜索本地知识库中的许可证文档 |
| 故障日志分析 | `Chat` (Agent) | 上传日志后让 Agent 分析 |
| 许可证文件备份确认 | `Document Upload` | 将许可证文件上传为文档留存 |

---

## 2. 前置条件与背景说明

### 2.1 操作系统与权限

| 项目 | 要求 |
|---|---|
| 操作系统 | Windows Server / Linux (RHEL/CentOS/Oracle Linux) |
| 用户权限 | root 或具有服务启动/停止权限的用户 |
| 文件系统 | 许可证文件可读 (`lmstat`, `ptc_lichost`) |
| 网络 | FlexNet 端口 (默认 7788) 对 Windchill 服务器开放 |

### 2.2 FlexNet 版本

Windchill 发行版中捆绑的 FlexNet 版本通常为 **11.16.x** 或 **11.17.x**。可通过以下命令确认：

```bash
lmgrd -v
```

### 2.3 网络端口

| 组件 | 默认端口 | 说明 |
|---|---|---|
| lmgrd | 7788 | 主守护进程端口 |
| ptc_lichost | 动态分配 | 许可证 vendor 守护进程端口 |

> Windchill 通过 `ptc_lichost` 向 `lmgrd` 请求许可证。`ptc_lichost` 的端口在启动时动态分配，并由 `lmgrd` 通知客户端。

### 2.4 主机名解析

FlexNet 校验客户端主机名是否与许可证文件中的 `HOSTNAME` 匹配。确认：

```bash
hostname
nslookup $(hostname)
cat /etc/hosts | grep $(hostname)
```

---

## 3. 许可证架构说明

### 3.1 架构图

```
                      +---------------------+
                      |  Windchill Server   |
                      |  (wt.license.*)      |
                      +----------+----------+
                                 |
                         请求许可证 | (TCP)
                                 |
                      +----------v----------+
                      |  ptc_lichost         |  <-- Vendor 守护进程
                      |  (查询许可证文件)     |
                      +----------+----------+
                                 |
                         转交请求 | (TCP)
                                 |
                      +----------v----------+
                      |  lmgrd               |  <-- FlexNet 主守护进程
                      |  端口 7788            |
                      +----------+----------+
                                 |
                      +----------v----------+
                      |  许可证文件 (.lic/.dat)|
                      |  (存放在许可证服务器上) |
                      +---------------------+
```

### 3.2 许可证类型

| 类型 | 特征 | 许可证文件示例 |
|---|---|---|
| **命名用户许可证** (Named User) | 绑定到具体用户 ID，不占用则释放 | `INCREMENT ptc_windchill_named` |
| **并发用户许可证** (Concurrent / Floating) | 从许可证池中借出，用完归还 | `INCREMENT ptc_windchill_float` |
| **时间限制许可证** (Time-limited) | 许可证文件中包含截止日期 | `INCREMENT ... DURATION 0 VENDOR_STRING="expdate=2025-12-31"` |
| **永久许可证** (Perpetual) | 无明确到期时间 | `INCREMENT ... DURATION 0`（无 vend_string 过期字段） |

### 3.3 许可证文件示例

```
SERVER license-svr ANY 7788
VENDOR ptc_lichost port=7789

INCREMENT ptc_windchill_float ptc_lichost 2028.01 31-dec-2028 10 \
    VENDOR_STRING="userbased=0,expdate=2029-01-01" \
    DUP_GROUP=UHD \
    ISSUER=PTC \
    ISSUED=01-jan-2023 \
    NOTICE="Windchill PDMLink" \
    SN=12345678
```

其中：
- `10` 表示允许 10 个并发用户
- `expdate=2029-01-01` 为实际到期日
- `userbased=0` 表示并发用户类型（userbased=1 为命名用户）
- `HOSTNAME` 必须与本机 `hostname` 输出一致

---

## 4. 许可证过期排查

### 4.1 检查许可证有效期

```bash
# 直接查看许可证文件中的过期日期
grep -i "expdate\|INCREMENT" /path/to/license.dat

# 仅显示 INCREMENT 行（更清晰）
grep "^INCREMENT" /path/to/license.dat | awk '{print $2, $5, $7}'
```

输出示例：
```
ptc_windchill_float 31-dec-2028 SN=12345678
```

### 4.2 确认系统时间正确

FlexNet 许可证有效期判断依赖系统时间。如系统时间不准确，可能导致许可证误判为过期。

```bash
# 检查系统日期和时间
date

# 如果系统时间错误，立即修正（以管理员身份）
# Linux:
hwclock --systohc

# 确认时区
timedatectl
```

### 4.3 使用 lmstat 诊断

```bash
# 显示所有许可证功能状态
lmstat -a -c /path/to/license.dat

# 检查特定功能
lmstat -f ptc_windchill_float -c /path/to/license.dat
```

如果 `lmstat -a` 输出中某项功能的状态为 `EXPIRED:` 或 `Not Available`，表示该功能已过期。

### 4.4 更新许可证文件

联系 PTC 支持获取新的许可证文件，覆盖旧文件：

```bash
# 备份旧许可证文件
cp /path/to/license.dat /path/to/license.dat.backup.$(date +%Y%m%d)

# 部署新许可证文件
cp /path/to/new_license.dat /path/to/license.dat

# 设置正确权限
chmod 644 /path/to/license.dat
chown ptcadmin:ptcadmin /path/to/license.dat
```

### 4.5 重启 FlexNet 服务

```bash
# 停止许可证服务
lmdown -c /path/to/license.dat -q

# 确认所有进程停止
ps -ef | grep -E "lmgrd|ptc_lichost"

# 启动许可证服务
lmgrd -c /path/to/license.dat -l /path/to/license.log

# 验证服务状态
lmstat -a -c /path/to/license.dat
```

---

## 5. 许可证不足排查

### 5.1 lmstat 查看当前占用

```bash
lmstat -a -c /path/to/license.dat
```

输出解读：

```
Users of ptc_windchill_float:  (Total of 10 licenses issued;  Total of 10 licenses in use)
  "ptc_windchill_float" v2028.01, vendor: ptc_lichost, expiry: 31-dec-2028
    floating license
    user1 machine1 /dev/tty (v2028.01) (server/7788 578), start Mon 6/24 10:00
    user2 machine2 /dev/tty (v2028.01) (server/7788 579), start Mon 6/24 10:15
    ... (共 10 行)
```

**关键判断**：如果 `Total of 10 licenses in use` 等于 `Total of 10 licenses issued`，说明许可证已用尽，无法接受新用户。

### 5.2 诊断超期会话

即使客户端断开，FlexNet 许可证可能因异常退出（如 `kill -9`、网络断开）而**未归还**。通常 30 分钟后自动超时释放，也可手动清理：

```bash
# 查看所有许可证占用详情，包括 session ID
lmstat -a -c /path/to/license.dat -s

# 可选：强制释放特定用户的许可证（谨慎使用）
# lmremove -c /path/to/license.dat user host handle
```

### 5.3 Windchill 会话表查询

连接到 Windchill 数据库，查询活跃 Windchill 会话，判断用户是否真实在使用许可证：

```sql
-- 查询 Windchill 当前所有活跃会话
SELECT
    w.userid,
    w.sessionid,
    w.lastaccessdate,
    w.createTimestamp,
    w.ipaddress
FROM
    wt.session w
WHERE
    w.lastaccessdate > SYSDATE - INTERVAL '1' DAY
ORDER BY
    w.lastaccessdate DESC;

-- 统计各用户会话数
SELECT
    w.userid,
    COUNT(*) AS session_count,
    MAX(w.lastaccessdate) AS last_active
FROM
    wt.session w
GROUP BY
    w.userid
ORDER BY
    session_count DESC;
```

### 5.4 许可证预留（RESERVE）检测

许可证文件可能包含 `RESERVE` 语句，为特定用户或组预留许可证，减少可用许可证数。

```bash
# 检查许可证文件中是否存在 RESERVE 语句
grep -i "^RESERVE" /path/to/license.dat
```

示例输出：
```
RESERVE 2 ptc_windchill_float USER admin_group
```

若 `RESERVE` 预留过多，普通用户可用的许可证将相应减少。建议根据实际使用情况调整预留数量。

### 5.5 许可证不足临时对策

| 方案 | 命令/操作 | 备注 |
|---|---|---|
| 强制释放超期会话 | `lmremove -c /path/to/license.dat <user> <host> <handle>` | 需从 lmstat 拿到 handle |
| 临时增加许可证（仅限开发） | 修改许可证文件中的 count 值 | **生产环境不推荐**，需 PTC 授权 |
| 清理 Windchill 僵尸会话 | DELETE 相关 session 记录（通过 SQL） | 确认会话已无用户使用 |
| 申请临时许可证 | 通过 PTC 支持门户申请评估/临时许可证 | 首选方案 |

---

## 6. FlexNet 许可证服务器排查

### 6.1 进程检查

```bash
# 检查 FlexNet 相关进程是否运行
ps -ef | grep -E "lmgrd|ptc_lichost"
```

期望输出：
```
root  12345 1 0 ... lmgrd -c /path/to/license.dat -l /path/to/license.log
root  12346 12345 0 ... ptc_lichost
```

- `lmgrd` 是主进程
- `ptc_lichost` 是由 `lmgrd` 启动的子进程

### 6.2 端口监听检查

```bash
# 检查 lmgrd 是否在监听 7788 端口
ss -tlnp  # [Windows: netstat -an]p | grep 7788        # Linux
ss -tlnp  # [Windows: netstat -an] | find "7788"       # Windows

# 检查 ptc_lichost 监听端口（动态分配，需查看日志获取）
grep -i "port" /path/to/license.log | tail -5
```

### 6.3 防火墙规则确认

```bash
# Linux: 确认防火墙放行 7788 端口
iptables -L -n | grep 7788
firewall-cmd --list-ports | grep 7788

# 如果使用 firewalld
firewall-cmd --add-port=7788/tcp --permanent
firewall-cmd --reload
```

### 6.4 启动脚本检查

```bash
# 查看 lmgrd 启动脚本（路径可能不同，根据实际环境）
# 典型位置：
cat /etc/init.d/lmgrd
# 或
cat /etc/systemd/system/flexnet.service

# 确认启动脚本中 -c（许可证文件路径）与 -l（日志路径）参数正确
```

### 6.5 日志错误对照表

查看许可证日志文件（`-l` 参数指定的路径）：

```bash
tail -100 /path/to/license.log
```

| 日志错误 | 含义 | 解决方案 |
|---|---|---|
| `Cannot read data from license server (-16,606)` | 无法连接 lmgrd | 检查端口 7788 连通性 |
| `No such feature exists (-5,332)` | 许可证文件中缺少该功能 | 确认 INCREMENT 行是否正确 |
| `License server system does not support this feature (-18,147)` | 功能名称不匹配 | 对比 Windchill 期望的功能名称 |
| `Cannot find license file (-1,359)` | 许可证文件路径错误 | 检查 lmgrd 启动参数 -c |
| `All licenses in use (-10,228)` | 许可证全部占用 | 参考第 5 节排查 |
| `The desired vendor daemon is down (-97,121)` | ptc_lichost 未运行 | 重启 lmgrd |
| `Please reinstall FlexNet licensing (-82,216)` | FlexNet 版本不兼容 | 重新安装 Windchill 捆绑版本的 FlexNet |
| `Invalid license key (-42,268)` | 许可证签名无效（篡改或复制错误） | 从 PTC 重新获取许可证文件 |
| `Server hostname does not match (-83,217)` | 主机名不匹配 | 参考 6.6 节 |
| `Your license expired (-10,596)` | 许可证已过期 | 参考第 4 节 |

### 6.6 主机名不匹配排查

这是最常见的 FlexNet 启动失败原因之一。

**检查许可证文件中 SERVER 行指定的主机名：**

```bash
head -1 /path/to/license.dat
# 期望输出: SERVER <正确的主机名> ANY 7788
```

**确认当前主机名：**

```bash
hostname
```

**如果主机名不匹配：**

1. 如果许可证文件中的主机名与实际主机名不同，可用方法：
   - **临时方案**：修改 `/etc/hosts` 添加别名行
     ```
     192.168.1.100   license-svr <真实主机名>
     ```
   - **永久方案**：联系 PTC 重新签发许可证文件，使用当前真实主机名
2. 如果服务器更换了主机名，需更新 `/etc/hostname` 并重启后，再重新获取许可证。

**注意**：不能直接编辑许可证文件中的 SERVER 行修改主机名，这会破坏许可签名。

---

## 7. 许可证与 Windchill 启动关联排查

### 7.1 Windchill 启动流程图

```
Windchill 启动
     │
     v
MethodServer 启动 (startWindchill.sh / windchill shell)
     │
     v
加载 wt.license.* 类
     │
     v
连接许可证服务器 (lmgrd:7788)
     │
     ├── 连接成功 ──> 请求 ptc_windchill_float 许可证
     │                    │
     │                    ├── 可用 ──> Windchill 正常启动
     │                    │
     │                    └── 不可用 ──> 启动失败，日志报错
     │
     └── 连接失败 ──> Windchill 降级启动或启动失败
                          取决于 wt.license.allowPartialStart=true
```

### 7.2 必要功能列表

Windchill 启动时需要的核心许可证功能（因版本和模块而异）：

| 功能名 | 所需模块 |
|---|---|
| `ptc_windchill_float` | Windchill PDMLink / ProjectLink 基础 |
| `ptc_windchill_named` | 命名用户版本 |
| `ptc_windchill_windchill_mpm_float` | MPMLink |
| `ptc_windchill_workgroup_manager_float` | Workgroup Manager |
| `ptc_options_space_analysis_float` | 空间分析 |
| `ptc_windchill_visview_light` | Creo View Light |

在许可证文件中搜索这些功能名：

```bash
grep -i "ptc_windchill" /path/to/license.dat | grep "^INCREMENT"
```

### 7.3 启动日志 grep

```bash
# 在 Windchill 启动日志中搜索许可证相关错误
grep -i "license\|flexnet\|lmgrd\|ptc_lichost\|-10,228\|-16,606\|-97,121" \
  /path/to/windchill/logs/methodserver.log | tail -50

# 查看 Windchill 是否成功获取许可证
grep -i "license.*checkout\|checkout.*successful\|license.*granted" \
  /path/to/windchill/logs/methodserver.log
```

### 7.4 许可证完全缺失时的应急启动

如果许可证服务器完全不可用，但环境需要通过 Windchill 进行开发/测试，可尝试：

```bash
# 设置以下属性使 Windchill 在无许可证时部分启动
# 编辑 /path/to/windchill/Windchill/site/site.properties
wt.license.allowPartialStart=true
wt.license.skipRequiredFeatures=true
wt.license.skipFeatureCheck=true

# 注意：此为临时应急方案，部分功能将不可用，且生产环境严禁使用
```

---

## 8. 数据库查询与诊断

以下 SQL 基于 Windchill 数据库模式（Oracle / PostgreSQL），可根据实际环境调整。

### 8.1 查询当前活跃会话

```sql
-- 查询所有活跃 Windchill 会话及其用户
SELECT
    w.userid AS 用户名,
    w.sessionid AS 会话ID,
    w.createTimestamp AS 创建时间,
    w.lastaccessdate AS 最后访问,
    w.ipaddress AS IP地址
FROM
    wt.session w
WHERE
    w.lastaccessdate > SYSDATE - INTERVAL '24' HOUR
ORDER BY
    w.createTimestamp DESC;
```

### 8.2 按用户统计会话数

```sql
-- 统计最近 7 天各用户的活跃会话数
SELECT
    w.userid AS 用户名,
    COUNT(*) AS 会话数,
    MAX(w.lastaccessdate) AS 最近活跃时间
FROM
    wt.session w
WHERE
    w.lastaccessdate > SYSDATE - INTERVAL '7' DAY
GROUP BY
    w.userid
ORDER BY
    会话数 DESC;
```

### 8.3 查询用户许可证属性

```sql
-- 查询用户许可证类型和相关属性
SELECT
    u.userid AS 用户名,
    u.id AS 用户ID,
    u.license_type AS 许可证类型,
    u.is_active AS 是否激活,
    u.lastlogin AS 最后登录时间
FROM
    wt_user u
WHERE
    u.is_active = 1
ORDER BY
    u.lastlogin DESC;
```

### 8.4 查询许可证拒绝记录（如有自定义日志表）

```sql
-- 查询许可证相关错误日志
SELECT
    l.timestamp AS 时间,
    l.severity AS 级别,
    l.message AS 消息
FROM
    wt_license_log l  -- 此为示例表名，实际需根据自定义日志记录调整
WHERE
    l.timestamp > SYSDATE - INTERVAL '7' DAY
    AND l.severity IN ('ERROR', 'WARN')
    AND (l.message LIKE '%license%' OR l.message LIKE '%checkout%')
ORDER BY
    l.timestamp DESC;
```

### 8.5 查询许可证历史使用记录（基于 Windchill 审计日志）

```sql
-- 审计日志查询：过去 30 天的许可证相关审计事件
SELECT
    a.createdOn AS 时间,
    a.userId AS 用户,
    a.eventType AS 事件类型,
    a.comments AS 详情
FROM
    wt_audit_event a
WHERE
    a.createdOn > SYSDATE - INTERVAL '30' DAY
    AND (a.comments LIKE '%license%' OR a.comments LIKE '%Feature%')
ORDER BY
    a.createdOn DESC;
```

---

## 9. 常见问题 (FAQ)

### Q1: 许可证文件语法错误导致 lmgrd 无法启动

**现象**：`lmgrd` 启动后立即退出，日志显示 `Invalid license file syntax`。

**排查与解决**：

```bash
# 使用 lmdiag 诊断许可证文件
lmdiag -c /path/to/license.dat

# 检查文件编码（必须为 UTF-8 或 ASCII，无 BOM）
file /path/to/license.dat

# 检查行尾格式（应为 Unix LF，而非 Windows CRLF）
dos2unix /path/to/license.dat
```

**常见原因**：从 Windows 复制到 Linux 时，行尾未转换；或手动编辑导致格式错误。

### Q2: 更换服务器后 MAC 地址变化导致许可证失效

**现象**：`Scheduled Maintenance` 后 Windchill 启动失败，日志提示 `Server host does not match (-83,217)`。

**解决**：联系 PTC 支持，提供新服务器的 `hostname` 和 MAC 地址，请求重新签发许可证文件。PTC 许可证通常绑定主机名和 MAC 地址。

### Q3: 特定用户被拒绝登录 Windchill

**现象**：用户尝试登录 Windchill 时提示 `License denied`。

**排查**：

```bash
# 检查许可证日志
grep -i "denied\|refused\|rejected" /path/to/license.log
```

**可能原因**：
1. 许可证池已满（所有并发授权被占满）
2. 用户被 `RESERVE` 语句限制
3. 用户的命名用户许可证已分配给其他用户

### Q4: FlexNet 许可证服务频繁宕机

**现象**：许可证服务运行一段时间后自动停止或崩溃。

**排查**：

```bash
# 检查系统资源限制
ulimit -a

# 检查系统日志
dmesg | tail -50
tail -200 /var/log/messages

# 检查许可证日志末尾
tail -50 /path/to/license.log
```

**常见原因**：
1. 系统内存不足（OOM Killer 终止 lmgrd）
2. ulimit 限制过低（推荐 `nofile=65535`, `nproc=65535`）
3. 许可证文件损坏或磁盘 I/O 错误
4. lmgrd 版本与 ptc_lichost 版本不兼容

### Q5: 用户登录后某些功能提示许可证错误

**现象**：用户成功登录 Windchill，但执行某些操作（如创建 CAD 文档、发布 ProductView）时提示许可证错误。

**排查**：

```bash
# 检查方法服务器日志
grep -i "feature\|license" /path/to/windchill/logs/methodserver.log | tail -20
```

**常见原因**：缺少特定功能的许可证（如 `ptc_windchill_visview_light`），或该功能的许可证池已用完。

**解决**：
1. 在许可证文件中确认该功能是否存在
2. 检查 `lmstat -a` 确认该功能是否有可用授权
3. 联系 PTC 获取额外功能的许可证

### Q6: Windchill 版本升级后许可证兼容问题

**现象**：Windchill 升级到新版本后，旧许可证文件无法使用。

**原因**：新版本 Windchill 可能使用不同的功能名称或需要更新版本的 FlexNet。

**解决**：
1. 升级 FlexNet 到 Windchill 发行版中捆绑的版本
2. 从 PTC 获取与新版本兼容的许可证文件

### Q7: 如何监控许可证使用率？

**手动监控**：

```bash
# 生成使用率报告
lmstat -a -c /path/to/license.dat | grep -A 40 "Users of"

# 计算使用率百分比（通过脚本解析）
# 示例简易脚本
lmstat -a -c /path/to/license.dat | grep "Total of" | awk '{
    issued=$4; inuse=$8;
    if (issued > 0) printf "%s: %d/%d (%.0f%%)\n", $2, inuse, issued, (inuse/issued)*100
}'
```

**自动监控方案**：
1. 使用 Windchill 自带的许可证审计报告
2. 编写 crontab 定时采集 `lmstat` 输出到监控系统（如 Prometheus+Grafana）
3. 设置阈值告警（如使用率超过 90% 时通知管理员）

---

## 10. 验证检查清单

完成排查后，逐项勾选确认。

- [ ] **许可证服务器进程**：`ps -ef | grep lmgrd` 和 `ptc_lichost` 均正常运行
- [ ] **端口监听**：`ss -tlnp  # [Windows: netstat -an] | grep 7788` 显示 LISTEN 状态
- [ ] **防火墙**：确认 Windchill 服务器到许可证服务器的 7788 端口网络连通
- [ ] **主机名匹配**：`hostname` 输出与许可证文件 SERVER 行一致
- [ ] **许可证有效期**：`lmstat -a` 未显示任何功能为 `EXPIRED` 状态
- [ ] **可用授权数**：`lmstat -a` 显示 issued > in use，至少 1 个可用
- [ ] **日志无异常**：`/path/to/license.log` 末尾无 ERROR 级别日志；Windchill 方法服务器日志无 `-10,228` / `-16,606` 等错误
- [ ] **Windchill 启动**：Windchill 方法服务器完全启动成功（或部分启动但符合预期）
- [ ] **用户登录**：至少一个测试用户能够成功登录并访问核心功能
- [ ] **备份确认**：原始许可证文件已备份（路径：`___`），恢复方案已记录

---

*本指南仅作为排查参考，具体操作请根据实际环境调整。涉及许可证文件的修改和重新签发，请联系 PTC 官方支持获取授权。*
