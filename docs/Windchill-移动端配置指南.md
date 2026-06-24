# Windchill 移动端配置指南

> 版本: v2.0 | 更新日期: 2026-06-24 | 适用 Windchill: 12.x / 13.x

---

## 1. 概述

本文档面向 **系统管理员** 和 **IT 运维人员**，指导如何将 Windchill PLM 系统配置为支持移动端（iOS / Android）访问，使现场工程师、质检人员、项目经理等角色可以通过手机或平板随时查看图纸、BOM、物料详情和工作流任务。

### 1.1 适用场景

| 场景 | 用户角色 | 核心需求 |
|---|---|---|
| 车间现场查看图纸 | 生产工程师 | 通过手机打开最新版工程图，无需返回工位 |
| 来料检验核对 BOM | 质检员 | 平板扫描物料条码，实时核对 Windchill BOM |
| 出差审批任务 | 项目经理 | 手机端处理 Windchill 工作流审批 |
| 现场技术支持 | 售后工程师 | 查询物料属性、关联文档、替代件 |

### 1.2 前置条件

- Windchill 服务正常运行且网络可达
- Windchill **OData REST API** 已启用（Windchill REST Services 扩展）
- 拥有 Windchill **站点管理员** 或 **安全管理员** 权限
- 拥有移动端设备（iOS 或 Android）用于验证
- SSL 证书（移动端不信任自签名证书时需权威 CA 证书）

### 1.3 相关 knowagent 工具

本指南与以下 knowagent 能力配合使用：

- **`@windchill 检查移动端配置`** — 检查当前服务器 OData 端点和 SSL 状态
- **`@windchill 生成 SSL 证书`** — 生成自签名 SSL 证书用于测试环境
- **`@windchill 查看连接日志`** — 从服务器拉取 Windchill+ 相关连接日志
- **`@windchill 查询用户权限`** — 检查用户的 OData 访问权限

---

## 2. 架构与原理

### 2.1 连接架构

```
┌───────────────────────────────────────┐
│           移动端设备                     │
│  (iOS / Android 原生 App 或浏览器)      │
└──────────┬────────────────────────────┘
           │ HTTPS (443)
           ▼
┌───────────────────────────────────────┐
│        负载均衡 / 反向代理              │
│     (Nginx / F5 / Cloudflare)          │
│   ┌─────────────────────────────────┐  │
│   │ SSL 终止 + CORS 策略            │  │
│   └─────────────────────────────────┘  │
└──────────┬────────────────────────────┘
           │
     ┌─────┴─────┐
     ▼           ▼
┌─────────┐ ┌─────────┐
│ Windchill │ │ OData  │
│ HTTP API  │ │ REST    │
│ (servlet) │ │ (扩展)  │
└─────────┘ └─────────┘
     │           │
     └─────┬─────┘
           ▼
┌───────────────────────────────────────┐
│     Windchill 核心服务                  │
│   (Method Server / Background SQL)     │
└───────────────────────────────────────┘
```

### 2.2 通信流程

1. **登录阶段**: 移动端通过 `https://<host>/Windchill/servlet/odata/` 发送 Basic Auth 或 SSO 令牌
2. **资源发现**: 客户端读取 OData `$metadata` 获取实体集列表
3. **数据查询**: 通过 OData 查询语法（`$filter`, `$expand`, `$select`）获取零部件、文档、工作任务
4. **文件附件**: 通过 `Windchill/servlet/GetFile?oid=<OID>` 下载图纸附件
5. **心跳保持**: 移动端每 5 分钟发送轻量查询保持会话不超时

### 2.3 关键依赖组件

| 组件 | 版本要求 | 说明 |
|---|---|---|
| Windchill REST Services | 2.0+（Windchill 12+ 内置） | 提供 OData 端点 |
| Java | 11+ | Windchill 运行时 |
| Web 服务器 | Nginx / IIS / Apache | SSL 卸载 + 反代 |
| 移动端网络 | 4G / 5G / Wi-Fi | 建议延迟 < 200ms |

---

## 3. 服务器端配置

### 3.1 确认 OData API 可用性

从任意可访问 Windchill 服务器的机器执行以下命令：

```bash
# 验证 OData 根端点可访问
curl -u "username:password" -k \
  "https://<windchill-host>/Windchill/servlet/odata/" \
  -H "Accept: application/json"

# 预期返回 200 并显示 {"d":{"EntitySets":["CADDocumentMasters",...]}}

# 验证 $metadata 可访问
curl -u "username:password" -k \
  "https://<windchill-host>/Windchill/servlet/odata/\$metadata" \
  -H "Accept: application/xml"

# 预期返回 XML 格式的 EDMX 定义
```

如果返回 404 或 503，请检查 Windchill REST Services 是否已部署（见 3.5 节）。

### 3.2 SSL 证书配置

移动端强制要求 HTTPS。生产环境建议使用权威 CA 证书，测试环境可使用自签名证书。

#### 3.2.1 使用权威 CA 证书（生产推荐）

```bash
# 以 Nginx 为例，配置 SSL
server {
    listen 443 ssl;
    server_name windchill.example.com;

    ssl_certificate     /etc/nginx/ssl/fullchain.pem;
    ssl_certificate_key /etc/nginx/ssl/privkey.pem;

    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_ciphers ECDHE-ECDSA-AES128-GCM-SHA256:ECDHE-RSA-AES128-GCM-SHA256;

    location /Windchill/ {
        proxy_pass http://windchill-backend:8080/Windchill/;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto https;
    }
}
```

#### 3.2.2 使用自签名证书（测试 / 开发环境）

```bash
# 检查现有 SSL 配置
keytool -list -v -keystore /app/Windchill/tomcat/conf/keystore.jks -storepass changeit | grep -E "别名|创建时间|有效期"

# 生成自签名证书（包含 SAN）
keytool -genkey -alias windchill -keyalg RSA -keysize 2048 \
  -keystore /app/Windchill/tomcat/conf/keystore.jks \
  -storepass changeit -keypass changeit \
  -dname "CN=<服务器域名>, OU=IT, O=公司名, L=城市, ST=省, C=CN"

# 导出证书（用于安装到移动设备）
keytool -export -alias windchill -keystore /app/Windchill/tomcat/conf/keystore.jks \
  -storepass changeit -file /tmp/windchill.crt

# 重启 Tomcat 使证书生效
windchill stop
windchill start
```

### 3.3 CORS 配置

如果移动端使用 **PWA（浏览器 App）** 而非原生客户端，需要在 Windchill 或反代层配置 CORS：

```nginx
# Nginx 层添加 CORS 头
location /Windchill/servlet/odata/ {
    if ($request_method = 'OPTIONS') {
        add_header 'Access-Control-Allow-Origin' '*';
        add_header 'Access-Control-Allow-Methods' 'GET, POST, OPTIONS';
        add_header 'Access-Control-Allow-Headers' 'Authorization, Content-Type, Accept';
        add_header 'Access-Control-Max-Age' 86400;
        return 204;
    }
    add_header 'Access-Control-Allow-Origin' '*';
    add_header 'Access-Control-Allow-Headers' 'Authorization, Content-Type, Accept';

    proxy_pass http://windchill-backend:8080/Windchill/servlet/odata/;
}
```

> **注意**: 如果移动端是原生 App（非浏览器），通常不需要 CORS。如果传入 `Authorization` 头，必须显式添加至 `Access-Control-Allow-Headers`。

### 3.4 OData 参数优化

编辑 Windchill 的 `odata.properties` 文件（通常位于 `$WT_HOME/codebase/WEB-INF/odata.properties`）：

```properties
# 限制默认返回条数（减少移动端流量）
odata.default.top=20

# 设置最大返回条数
odata.max.top=200

# 允许 $expand 深度
odata.maxExpandDepth=3

# 启用压缩传输（移动端网络优化）
odata.response.compression.enabled=true

# 禁用数据包签名校验（提高性能，内网场景）
odata.verifyDataPacketSignature=false

# 超时设置（毫秒），移动端网络不稳定时适当增大
odata.query.timeout=30000

# 启用分页
odata.pagination.enabled=true
odata.pagination.pagesize=50
```

修改后重启 Windchill Method Server：

```bash
windchill stop && windchill start
```

### 3.5 Windchill REST Services 安装（如未部署）

Windchill 12+ 已内置 REST Services，但需确认是否正确加载：

```bash
# 检查 REST Services 是否已部署
ls -la $WT_HOME/codebase/WEB-INF/lib/wc-rest-services*.jar

# 检查 web.xml 中是否有 OData servlet 映射
grep -i "odata" $WT_HOME/codebase/WEB-INF/web.xml
```

如果缺少，从 PTC 支持门户下载 `Windchill_REST_Services-<version>.zip`，解压后将 `wc-rest-services-<version>.jar` 放入 `$WT_HOME/codebase/WEB-INF/lib/`，然后重启。

---

## 4. 移动端配置

### 4.1 App 下载与安装

| 平台 | 下载方式 |
|---|---|
| iOS (iPhone / iPad) | App Store 搜索 "Windchill+" 或通过企业 MDM 分发 |
| Android | Google Play 搜索 "Windchill+" 或通过企业 MDM 分发的 APK 安装 |

> **注意**: 中国大陆部分网络环境下可能无法直接访问 Google Play，建议通过企业 MDM（如 Intune、MobiControl）或内部分发渠道部署。

### 4.2 首次配置步骤

1. 打开 App，进入 **Server Settings**（服务器设置）
2. 填写以下信息：

   ```
   Server URL: https://windchill.example.com/Windchill/servlet/odata/
   Username:   <Windchill 用户名>
   Password:   <Windchill 密码>
   Domain:     <如有域认证，填写域>
   ```

3. **URL 格式示例**:
   - 正确: `https://plm.company.com/Windchill/servlet/odata/`
   - 正确: `https://192.168.1.100/Windchill/servlet/odata/`
   - 正确(非标准端口): `https://192.168.1.100:8443/Windchill/servlet/odata/`
   - 错误: `https://plm.company.com/odata/`（缺少上下文路径）
   - 错误: `http://plm.company.com/Windchill/servlet/odata/`（非 HTTPS）

4. 点击 **Test Connection**（测试连接）
5. 如使用自签名证书，继续见 4.3 节
6. 连接成功后，选择需要同步的实体集（Parts / Documents / ChangeOrders 等）

### 4.3 SSL 证书安装（自签名证书）

#### 4.3.1 iOS 安装步骤

```
Safari 访问 https://服务器
    ↓
证书不受信任提示
    ↓
点击"显示详细信息"
    ↓
点击"信任此证书"
    ↓
设置 > 通用 > VPN 与设备管理
    ↓
安装证书配置文件
    ↓
设置 > 通用 > 关于本机 > 证书信任设置
    ↓
开启对应证书开关
    ↓
返回 App 重新连接
```

**详细步骤**:

1. 用 **Safari**（非 Chrome）访问 `https://<服务器>/Windchill/`
2. 当浏览器提示"此连接非私密"时，点击 **显示详细信息**
3. 点击 **信任此证书** 链接（可能需要 Face ID 验证）
4. 前往 **设置 > 通用 > VPN 与设备管理** → 找到证书配置文件，点击 **安装**
5. 前往 **设置 > 通用 > 关于本机 > 证书信任设置**
6. 找到你的自签名证书，将开关拨到 **开启** 位置
7. 返回 Windchill+ App 重新测试连接

#### 4.3.2 Android 安装步骤

```bash
# 将证书文件（.crt 或 .pem）传输至手机
adb push windchill-selfsigned.crt /sdcard/Download/

# 或在手机上通过邮件附件 / 网盘下载证书文件
```

**在手机上操作**:

1. 打开 **设置 > 安全 > 加密与凭据 > 从存储设备安装**
2. 选择之前传输的证书文件
3. 输入设备锁屏密码确认
4. 证书名称可自定，用途选择 **VPN 和应用**
5. 安装完成后，在 **用户凭据** 列表中可以看到该证书

> **注意**: Android 7.0+ 默认不信任用户安装的证书用于 App 流量。如果 Windchill+ App 配置了网络安全策略（`network_security_config.xml`），需要 root 或让开发者修改。**推荐使用权威 CA 证书**。

### 4.4 VPN 配置（如需）

如果 Windchill 在内网，移动端需要通过 VPN 访问：

| VPN 类型 | 推荐方案 | 配置要点 |
|---|---|---|
| IPSec | OpenSwan / StrongSwan | 证书认证，预共享密钥 |
| SSL VPN | OpenVPN | UDP 模式性能更佳 |
| 专线 | SD-WAN / MPLS | 无需额外配置，直接可达 |

**OpenVPN 配置示例**:

```ini
# client.ovpn
client
dev tun
proto udp
remote vpn-gateway.example.com 1194
resolv-retry infinite
nobind
persist-key
persist-tun
remote-cert-tls server
cipher AES-256-GCM
verb 3
<ca>
-----BEGIN CERTIFICATE-----
...
-----END CERTIFICATE-----
</ca>
<cert>
-----BEGIN CERTIFICATE-----
...
-----END CERTIFICATE-----
</cert>
<key>
-----BEGIN PRIVATE KEY-----
...
-----END PRIVATE KEY-----
</key>
```

---

## 5. 数据库查询与排查

### 5.1 查询 Windchill 首选项

```sql
-- 查询 OData / REST / Mobile 相关首选项
SELECT
    pv.PreferenceValue,
    pv.DefaultValue,
    p.InternalName
FROM
    PreferenceValue pv
    JOIN Preference p ON pv.Preference2Preference = p.id
WHERE
    p.InternalName LIKE '%REST%'
    OR p.InternalName LIKE '%OData%'
    OR p.InternalName LIKE '%Mobile%'
    OR p.InternalName LIKE '%ClientSecurity%'
ORDER BY
    p.InternalName;
```

### 5.2 查看用户当前会话

```sql
-- 查看当前活跃的 Windchill 用户会话
-- 重点关注 UserAgent 包含 Windchill+ 或 Mobile 的条目
SELECT
    s.ID,
    u.USERNAME,
    s.CREATED_ON,
    s.LAST_ACCESS_TIME,
    s.IP_ADDRESS,
    s.USER_AGENT
FROM
    WCSESSION s
    JOIN WCUSER u ON s.ID_USER = u.ID
WHERE
    s.LAST_ACCESS_TIME > SYSDATE - INTERVAL '1' DAY
ORDER BY
    s.LAST_ACCESS_TIME DESC;
```

### 5.3 验证 OData 实体集注册

```sql
-- 查询 OData 服务注册的实体集（Windchill 13.x）
SELECT
    er.ENTITY_NAME,
    er.ENTITY_SET_NAME,
    er.IS_VISIBLE,
    er.CREATED_ON
FROM
    ODataEntityRegistration er
ORDER BY
    er.ENTITY_NAME;
```

### 5.4 检查慢查询

```sql
-- 查找 OData 相关的慢查询（PostgreSQL）
SELECT
    query,
    calls,
    total_exec_time / calls AS avg_time_ms,
    rows,
    shared_blks_hit,
    shared_blks_read
FROM
    pg_stat_statements
WHERE
    query LIKE '%OData%'
    OR query LIKE '%REST%'
ORDER BY
    total_exec_time / calls DESC
LIMIT 20;
```

### 5.5 日志排查命令

```bash
# 查看 Windchill REST Services 日志
tail -200 $WT_HOME/logs/restapi_servlet.log

# 查看 Method Server 日志（过滤 OData / REST / Mobile）
tail -200 $WT_HOME/logs/methodserver.log | grep -i "odata\|rest\|mobile"

# 查看 Tomcat 访问日志中移动端的请求
grep "Windchill+" $WT_HOME/tomcat/logs/localhost_access_log.*.txt | tail -100

# 实时监控移动端请求（调试用）
tail -f $WT_HOME/tomcat/logs/localhost_access_log.*.txt | grep -E "odata|Windchill\+"
```

---

## 6. 常见问题与故障排查

### 6.1 无法连接服务器

**现象**: 移动端提示 "Unable to connect to server" 或连接超时

**排查步骤**:

```bash
# 1. 检查网络可达性
ping <windchill-host>

# 2. 检查端口可达性
nc -zv <windchill-host> 443

# 3. 检查 OData 端点
curl -u "user:pass" -k "https://<host>/Windchill/servlet/odata/" -w "%{http_code}"

# 4. 检查服务器状态
windchill status
```

| 原因 | 排查方法 | 解决方案 |
|---|---|---|
| SSL 证书未信任 | 使用 Safari 访问 OData URL，观察证书警告 | 安装服务器证书到设备（见 4.3 节） |
| 网络不通 | `ping 服务器IP` 是否通 | 检查 Wi-Fi / VPN 连接 |
| 端口未开放 | `telnet 服务器IP 443` 或 `8443` | 联系网络管理员开放防火墙端口 |
| 服务器未启动 | 在服务器运行 `windchill status` | `windchill start` 启动服务 |
| URL 格式错误 | 确认末尾是否包含 `/servlet/odata` | 修正 URL 路径 |

### 6.2 数据不显示或显示不全

**现象**: 移动端登录成功，但列表为空或缺少关键字段

**排查**:

```bash
# 直接调用 OData API 查看返回结构
curl -u "user:pass" -k \
  "https://<host>/Windchill/servlet/odata/PDMPartMaster?\$top=5&\$select=Name,Number,Version" \
  -H "Accept: application/json" | python3 -m json.tool
```

```sql
-- 检查用户在 Windchill 中是否被禁用
SELECT name, enabled, last_logged_in
FROM wt_user
WHERE name = '用户名';
```

**可能原因**:
- 用户权限不足 → 检查移动应用用户角色的访问控制
- `$select` 字段名称不匹配 → 使用 `$metadata` 验证字段名
- OData 分页限制 → `$top` 参数太小
- ODataEntityProvider.xml 配置不正确 → 检查实体集是否已注册

### 6.3 性能较慢

**现象**: 每次操作需等待 5 秒以上

| 优化手段 | 说明 |
|---|---|
| 限制返回字段 | 移动端请求添加 `$select=名称,编号,状态` 减少传输量 |
| 分页查询 | 使用 `$top=20&$skip=0` 分批加载 |
| 启用 Gzip 压缩 | 在 Tomcat 或 Nginx 层配置响应压缩 |
| 使用索引 | 确保 OData 查询中 `$filter` 使用的字段已建索引 |
| 减少 `$expand` 深度 | 避免一次展开多层 BOM，建议按需分步查询 |

**查看慢查询**:

```sql
SELECT
    querytext,
    total_time_ms,
    start_time
FROM
    windsqlquerytrace
WHERE
    querytext LIKE '%odata%'
    AND total_time_ms > 5000
ORDER BY
    total_time_ms DESC
LIMIT 20;
```

### 6.4 SSL 证书常见错误

| 错误信息 | 原因 | 解决 |
|---|---|---|
| `NSURLErrorDomain -1202` | iOS 证书不受信任 | 安装并信任服务器证书 |
| `SSLHandshakeError` | TLS 版本过低 | 启用 TLS 1.2+ |
| `CERT_UNTRUSTED` | Android 证书不受信任 | 安装 CA 证书到系统信任存储 |
| `Certificate expired` | 证书已过期 | 使用 `keytool` 检查有效期并更新 |
| `SSL_ERROR_BAD_CERT_DOMAIN` | 证书域名不匹配 | 确保移动端访问域名与证书 CN / SAN 一致 |

**诊断命令**:

```bash
# 验证证书链是否完整
openssl s_client -connect windchill.example.com:443 -showcerts

# 验证证书是否包含正确的 SAN
openssl x509 -in /etc/nginx/ssl/fullchain.pem -text | grep "Subject Alternative Name"
```

### 6.5 App 闪退或崩溃

**排查方法**:

```bash
# 检查是否是特定数据导致
curl -u "user:pass" -k \
  "https://<host>/Windchill/servlet/odata/PDMPartMaster('<OID>')" \
  -H "Accept: application/json"

# 检查 Windchill 服务器日志中是否有对应时间的异常
grep -i "error\|exception" $WT_HOME/logs/methodserver.log | tail -30
```

**兼容性检查**:

| Windchill 版本 | Windchill+ 最低版本 | WRS 最低版本 |
|---|---|---|
| 11.0 | 1.0 | 2.3 |
| 11.1 | 1.5 | 2.4 |
| 12.0 | 2.0 | 2.5 |
| 12.1+ | 3.0 | 2.5.1+ |

**常见原因**:
- App 版本与 Windchill 版本不兼容 → 升级到兼容版本
- 返回数据中包含 App 不支持的字符（如特殊 Unicode）
- 嵌套深度过大导致 App 解析溢出 → 减少 `$expand` 层级
- 附件 MIME 类型不被 App 支持

### 6.6 403 权限错误

**现象**: 成功登录但部分操作提示 403 Forbidden

**排查**:

```bash
# 查看用户角色
curl -u "user:pass" -k \
  "https://<host>/Windchill/servlet/odata/UserPrincipal?\$filter=UserName%20eq%20'<username>'&\$expand=Roles"
```

```sql
-- 检查用户是否有容器级别的读取权限
SELECT
    u.name AS user_name,
    c.name AS container_name,
    p.permissions
FROM
    wtuser u
    JOIN wtprincipal p ON u.ida3a4 = p.ida2a2
    JOIN wtcontainer c ON p.containerreference_key = c.ida2a2
WHERE
    u.name = '用户名'
    AND (p.permissions & 1) = 0;  -- 没有读取权限
```

**解决方案**:
1. 使用站点管理员账号登录 Windchill Web UI
2. 导航到 **站点 > 实用程序 > 参与者管理**
3. 找到对应用户，点击右键 > **设置权限**
4. 在容器级别授予 **读取** 权限
5. 或直接将用户加入到拥有读取权限的组（如"所有人"）

### 6.7 数据不一致

**现象**: 移动端看到的数据与 PC 端不一致

**排查**:

```sql
-- 检查 ODATA 查询是否包含了所有版本的零件
SELECT
    p.ID,
    p.NAME,
    p.VERSION,
    p.LATEST_VERSION_FLAG,
    p.CREATE_TIMESTAMP
FROM
    WTPART p
WHERE
    p.NUMBER = '<part-number>'
ORDER BY
    p.VERSION DESC;
```

**解决方案**:
1. 在 App 中下拉刷新（Pull-to-Refresh）
2. 清理 App 离线缓存:
   - iOS: 设置 > App > Windchill+ > 清除缓存
   - Android: 设置 > 应用 > Windchill+ > 存储 > 清除缓存
3. 确认 Windchill 服务器端的索引已更新（如果修改了属性或类型定义）:
   ```bash
   windchill rebuildSearchIndex
   ```

---

## 7. 验证检查清单

在完成上述配置后，逐一确认以下各项：

- [ ] 1. 从 PC 端 `curl` 测试 OData 端点返回 200
- [ ] 2. `$metadata` 可正常返回 XML 格式定义
- [ ] 3. SSL 证书在浏览器中显示安全锁图标（非红锁）
- [ ] 4. 移动端 App 测试连接成功
- [ ] 5. 移动端可查看零件列表（Part Master）
- [ ] 6. 移动端可查看文档列表（Document Master）
- [ ] 7. 移动端可下载图纸附件（PDF / DWG）
- [ ] 8. 移动端搜索功能正常
- [ ] 9. Wi-Fi 和 4G / 5G 两种网络下均可正常使用
- [ ] 10. 会话保持超过 30 分钟不超时
- [ ] 11. 多用户并发访问时性能可接受
- [ ] 12. 退出登录后令牌失效

---

## 8. 参考文档

- [Windchill OData 排查指南](./Windchill-OData排查指南.md) — OData API 详细排查
- [Windchill 系统安装指南](./Windchill-系统安装指南.md) — Windchill 基础安装
- [Windchill 系统性能优化指南](./Windchill-系统性能优化指南.md) — 服务端性能调优
- PTC Windchill+ Help Center（官方文档）
- PTC WRS OData API Guide（官方文档）
- [OData Protocol v4 规范](https://docs.oasis-open.org/odata/odata/v4.0/odata-v4.0-part1-protocol.html) — OASIS 标准

---

> 如遇本文档未涵盖的问题，请通过 Windchill Method Server 日志和 OData 直接请求定位后提交 Issue。
