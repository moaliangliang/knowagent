# Windchill ThingWorx 集成指南

**文档编号**: PISX-SOP-SYS-XXX-2.5

## 修订记录

| 版本 | 日期 | 修订人 | 描述 |
|:-----|:-----|:-------|:-----|
| 1.0 | 2026-06-01 | 毛亮亮 | 初版 |
| 2.0 | 2026-06-24 | 毛亮亮 | 补充前置条件、详细步骤、FAQ、KnowAgent 工具对接 |
| 2.5 | 2026-06-24 | 毛亮亮 | 新增数据库排查命令、验证检查清单、扩展架构说明 |

---

## 目录

1. [概述](#1-概述)
2. [架构与原理](#2-架构与原理)
3. [前置条件](#3-前置条件)
4. [ThingWorx OData 连接器配置](#4-thingworx-odata-连接器配置)
5. [ThingWorx Flow 集成配置](#5-thingworx-flow-集成配置)
6. [Windchill 事件订阅配置](#6-windchill-事件订阅配置)
7. [双因子认证/SSO 配置](#7-双因子认证sso-配置)
8. [验证检查清单](#8-验证检查清单)
9. [常见问题排查（FAQ）](#9-常见问题排查faq)
10. [KnowAgent 工具对应](#10-knowagent-工具对应)
11. [参考资料](#11-参考资料)

---

## 1. 概述

### 1.1 用途

Windchill 与 ThingWorx 集成是 PLM 与 IoT 平台之间的桥梁。通过该集成:

- **ThingWorx OData 连接器**: 从 ThingWorx 平台实时查询 Windchill 中的物料(Part)、文档(Document)、BOM 结构、变更管理等数据
- **ThingWorx Flow**: 通过事件驱动的工作流触发自动化操作，如创建物料后自动通知下游系统、文档状态变更自动触发审批流程
- **Windchill 事件订阅**: Windchill 端的事件推送机制，将物料/文档的变更事件实时通知到 ThingWorx 的回调 URL
- **单点登录(SSO)**: 实现 ThingWorx Navigate 通过 Windchill 认证系统登录，统一身份认证

### 1.2 适用场景

- 需要在 ThingWorx 仪表板中实时展示 Windchill 物料和 BOM 数据
- PLM 变更事件需要驱动 IoT 层面的业务逻辑（如变更引发设备维修计划）
- 通过 ThingWorx Flow 实现低代码集成工作流
- ThingWorx Navigate 用户需要无缝跳转到 Windchill 查看详细数据

### 1.3 前置条件

- Windchill 12.1 及以上版本
- WRS (Windchill REST Services) 2.5.x 已安装并配置
- ThingWorx 8.5+ 或 ThingWorx 9.x
- ThingWorx Navigate（如需要 SSO 功能）
- SSL 证书已配置（生产环境必须）

---

## 2. 架构与原理

### 2.1 集成架构

```
┌─────────────────────────────────────────────────────────────────────┐
│   ThingWorx Platform                                                │
│  ┌────────────────────┐  ┌────────────────────┐                     │
│  │  OData Connector   │  │  ThingWorx Flow    │                     │
│  │  (GET/POST OData)  │  │  (Event-Driven)    │                     │
│  └────────┬───────────┘  └─────────┬──────────┘                     │
│           │                        │                                │
│           │    HTTP OData v3/v4    │    HTTP Callback               │
│           ▼                        ▼                                │
│  ┌────────────────────────────────────────────────────────────────┐ │
│  │  ThingWorx Navigate (SSO)                                    │ │
│  │  - Windchill认证集成(SAML/OAuth)                              │ │
│  └───────────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────────┘
                              │
              ┌───────────────┴───────────────┐
              │                               │
              ▼                               ▼
┌──────────────────────┐        ┌──────────────────────────┐
│ Windchill Server     │        │ Windchill Event System   │
│  (7380端口/SSL)      │        │                          │
│  ┌────────────────┐  │        │  ┌────────────────────┐  │
│  │ OData v3       │  │        │  │ Event Subscription │  │
│  │ ProdMgmt API   │  │        │  │ (PUSH模式)         │  │
│  ├────────────────┤  │        │  └────────┬───────────┘  │
│  │ OData v4       │  │        │           │              │
│  │ CADDocMgmt API │  │        │           ▼              │
│  ├────────────────┤  │        │  ┌────────────────────┐  │
│  │ OData v6       │  │        │  │ Callback URL       │  │
│  │ DocMgmt API    │  │        │  │ (ThingWorx接收)    │  │
│  ├────────────────┤  │        │  └────────────────────┘  │
│  │ Flow OOTB      │  │        └──────────────────────────┘
│  └────────────────┘  │
└──────────────────────┘
```

### 2.2 通信流程

1. **ThingWorx -> Windchill (Pull 模式)**: ThingWorx OData 连接器定时轮询或按需发起 REST 请求，通过 HTTP/HTTPS 连接到 Windchill 的 OData 端点，获取物料、BOM、文档等数据
2. **Windchill -> ThingWorx (Push 模式)**: Windchill 事件系统在物料创建/更新/状态变更时，通过事件订阅向 ThingWorx 注册的回调 URL 发送通知
3. **ThingWorx Flow**: 在 ThingWorx 中创建工作流，通过 OData 连接器读取 Windchill 数据，或通过 Windchill 事件订阅触发 Flow 执行

### 2.3 数据流

```
Windchill ──OData v3/v4/v6──→ ThingWorx Connector ──→ ThingWorx Data Shape
    │                                                          │
    │──Event Subscription──→ ThingWorx HTTP Endpoint ────→ ThingWorx Flow
    │                                                          │
    │──SAML/OAuth──→ ThingWorx Navigate ────→ 用户免登录
```

---

## 3. 前置条件

### 3.1 环境要求

| 组件 | 版本要求 | 备注 |
|:-----|:---------|:-----|
| Windchill | 12.1+ | 确保 Method Server 正常运行 |
| WRS | 2.5.x | 通过 `$Windchill_home$\Windchill\bin\windchill.exe version` 查看 |
| ThingWorx | 8.5+ / 9.x | Platform 正常运行 |
| ThingWorx Navigate | 9.7+ | 可选，仅 SSO 场景需要 |
| Java | 11 (Windchill 端) | 确认 JAVA_HOME 正确配置 |
| Tomcat | 9.x (Windchill 端) | OData 服务运行在 Tomcat 上 |

### 3.2 网络要求

| 方向 | 源 | 目标 | 端口 | 协议 |
|:-----|:---|:-----|:-----|:-----|
| ThingWorx → Windchill | ThingWorx 服务器 | Windchill HTTP/Apache 服务器 | 7380 (HTTP) 或 8443 (HTTPS) | HTTP/HTTPS |
| Windchill → ThingWorx | Windchill 服务器 | ThingWorx Platform | 443 (HTTPS) | HTTPS |
| 用户浏览器 | 用户终端 | ThingWorx Navigate | 443 | HTTPS |
| 用户浏览器 | 用户终端 | Windchill | 7380 或 443 | HTTP/HTTPS |

### 3.3 软件依赖

- Windchill OData 连接器在 ThingWorx Marketplace 中下载
- ThingWorx Flow 扩展已安装（Flow Subsystem）
- SSL 证书（自签名或 CA 签发），双因子认证场景必须

### 3.4 必备信息

| 参数 | 示例值 | 说明 |
|:-----|:-------|:-----|
| Windchill OData URL | `http://wc-server:7380/Windchill/servlet/odata/v3` | OData v3 端点 |
| OData 用户名 | `wcadmin` | 需要有容器的 Read 权限 |
| OData 密码 | `wcadmin` | 对应密码 |
| 容器上下文 | `Default` | Windchill 容器名称 |
| ThingWorx 回调 URL | `https://twx-server/Thingworx/Events` | 事件回调 |

---

## 4. ThingWorx OData 连接器配置

### 4.1 在 ThingWorx 安装 OData 连接器

从 PTC Marketplace 下载 OData Connector 扩展（`ODataConnector-xxx.zip`），在 ThingWorx Composer 中导入:

```
ThingWorx Composer → Import → Extension → 选择 ODataConnector-xxx.zip → Import
```

导入后重启 ThingWorx Platform 的 Subsystem:

```bash
# 通过 ThingWorx 管理页面: Monitoring → Subsystems → Platform Subsystem → Restart
# 或通过 REST API
curl -X POST "https://twx-server/Thingworx/Subsystems/PlatformSubsystem/Services/Restart" \
  -H "app-key: YOUR_APP_KEY"
```

### 4.2 创建 OData 连接器 Thing

1. 打开 ThingWorx Composer
2. 点击 "New" → "Thing"
3. 选择模板（Template）: **ODataConnector**（安装扩展后可用）
4. 填写名称，如 `WindchillODataConnector`

### 4.3 配置连接参数

在刚创建的 Thing 中，配置 Configuration 面板:

| 参数 | 值 | 说明 |
|:-----|:----|:-----|
| OData URL | `http://61.169.97.58:7380/Windchill/servlet/odata/v3` | 根据实际环境修改 |
| Username | `wcadmin` | OData 用户 |
| Password | `****` | OData 密码 |
| Authentication | `Basic` | 基本认证 |
| Max Connections | `10` | 最大连接数 |
| Connection Timeout (ms) | `30000` | 连接超时 |
| Read Timeout (ms) | `60000` | 读取超时 |
| Metadata Refresh Interval (min) | `60` | 元数据刷新间隔 |

### 4.4 验证连接

```bash
# 方法一: 直接通过 curl 测试 OData 端点
curl -s -u wcadmin:wcadmin \
  "http://61.169.97.58:7380/Windchill/servlet/odata/v3/Parts?\$top=1&\$select=Number,Name" | jq .

# 方法二: 通过 KnowAgent 工具
# 使用 /windchill 工具测试连接
```

在 ThingWorx Composer 中，打开 `WindchillODataConnector` → Services → 执行 `Ping` 服务，返回值应为 `true`。

### 4.5 创建数据形状 (Data Shape)

为 OData 返回的数据创建数据形状，以物料为例:

1. 在 ThingWorx Composer 中创建 Data Shape: `WindchillPartDS`
2. 添加字段:

| 字段名 | 类型 | 基础类型 | 说明 |
|:-------|:-----|:---------|:-----|
| ID | STRING | STRING | OData ID |
| Number | STRING | STRING | 物料编号 |
| Name | STRING | STRING | 物料名称 |
| Version | STRING | STRING | 版本号 |
| StateDisplay | STRING | STRING | 状态显示名 |
| LastModified | DATETIME | DATETIME | 最后修改时间 |

### 4.6 查询 Windchill 数据的完整 curl 命令

```bash
# 查询物料列表（带过滤、排序、分页）
curl -s -u wcadmin:wcadmin \
  "http://61.169.97.58:7380/Windchill/servlet/odata/v3/Parts?\$top=10&\$skip=0&\$orderby=CreatedOn desc&\$filter=contains(Number,'MZ-')" | jq .

# 按编号精确查询
curl -s -u wcadmin:wcadmin \
  "http://61.169.97.58:7380/Windchill/servlet/odata/v3/Parts?\$filter=Number eq 'MZ-00001'&\$top=1" | jq .

# 查询文档列表
curl -s -u wcadmin:wcadmin \
  "http://61.169.97.58:7380/Windchill/servlet/odata/v6/DocMgmt/Documents?\$top=5&\$orderby=CreatedOn desc&\$select=Number,Name,State,Version" | jq .

# 查询工作流任务
curl -s -u wcadmin:wcadmin \
  "http://61.169.97.58:7380/Windchill/servlet/odata/v1/Workflow/WorkItems?\$top=5&\$filter=Status/Value eq 'POTENTIAL'&\$expand=Activity(\$select=ID,Name,ValidVotes)" | jq .

# 查询 CAD 文档（图纸）
curl -s -u wcadmin:wcadmin \
  "http://61.169.97.58:7380/Windchill/servlet/odata/v4/CADDocumentMgmt/CADDocuments?\$top=5&\$orderby=CreatedOn desc" | jq .

# 获取物料 BOM
curl -s -u wcadmin:wcadmin \
  "http://61.169.97.58:7380/Windchill/servlet/odata/v3/Parts?\$filter=Number eq 'MZ-00001'&\$top=1&\$select=ID" | jq -r '.value[0].ID' | \
  xargs -I{} curl -s -u wcadmin:wcadmin \
  "http://61.169.97.58:7380/Windchill/servlet/odata/v3/Parts('{}')/Uses?\$expand=Uses&\$top=50" | jq .

# 查询变更通告
curl -s -u wcadmin:wcadmin \
  "http://61.169.97.58:7380/Windchill/servlet/odata/v1/ChangeMgmt/ChangeOrders?\$top=5&\$orderby=CreatedOn desc" | jq .
```

---

## 5. ThingWorx Flow 集成配置

### 5.1 创建 Flow 触发器

在 ThingWorx Composer 中创建 Flow:

1. 导航到 `ThingWorx Composer → Flows → New Flow`
2. 命名 Flow: `WindchillPartCreatedFlow`
3. 配置触发器（Trigger）: 选择 `WindchillODataConnector` 的查询服务作为数据源

### 5.2 使用 OData 查询作为 Flow 入站数据

```
Flow 配置示例:
  Trigger: Scheduled (定时轮询)
    ├─ 每 5 分钟查询一次 Windchill Parts
    ├─ OData Filter: CreatedOn > lastRunTime
    └─ 返回 Part Number, Name, State

  Step 1: 条件判断
    ├─ IF Part.State == "RELEASED"
    └─ THEN → 发送通知

  Step 2: 发送 ThingWorx 通知
    ├─ Service: SendNotification
    ├─ Recipients: [审批组]
    └─ Message: "新物料 {Number} 已发布"
```

### 5.3 配置 Windchill 事件触发 Flow

更高效的方式是 Windchill → 事件订阅 → ThingWorx 回调 → 触发 Flow:

1. 在 ThingWorx 中创建一个 HTTP Endpoint（WebHook）
2. 配置 Windchill 事件订阅指向该 Endpoint
3. Flow 监听该 Endpoint 的输入

创建 HTTP Endpoint Thing:

```properties
Thing Name: WindchillEventReceiver
Template: HttpConnector
Configuration:
  - Listen Port: 443 (或由反向代理转发)
  - Path: /windchill-events
  - Methods: POST
```

Flow 监听器配置:

```
Flow: WindchillEventDrivenFlow
  Trigger: HTTP POST Received
    ├─ Endpoint: WindchillEventReceiver
    ├─ Path: /windchill-events
    └─ Content Type: application/json

  Step 1: 解析 Payload
    ├─ eventType = body.SubscribedEvent
    ├─ entityNumber = body.EventTarget.Number
    └─ entityType = body.EventTarget.Type

  Step 2: 调用 WindchillODataConnector 的查询服务
    ├─ Service: QueryPartsByNumber
    └─ Parameters: { number: entityNumber }

  Step 3: 执行业务逻辑
    ├─ 如创建案例/发送通知/更新仪表板
    └─ ...
```

### 5.4 常见 Flow 工作流模板

**模板 1: 物料发布后自动创建 ThingWorx Thing**

```
Trigger: 事件订阅(物料发布)
  → 查询 OData 获取物料详情
  → 创建 ThingWorx Thing (使用物料编号命名)
  → 设置 Thing 属性 (名称, 版本, 状态)
  → 发送确认通知
```

**模板 2: BOM 变更触发 IoT 设备更新**

```
Trigger: 事件订阅(BOM 变更)
  → 查询 OData 获取变更后的 BOM 结构
  → 对比旧 BOM (存储在 ThingWorx 中)
  → 更新 IoT 设备配置
  → 记录变更审计日志
```

### 5.5 SPR 注意事项

**SPR 14550821**: 分类后新建视图版本不触发工作流

- 症状: Windchill 中通过分类创建新物料时，视图版本生成不会触发关联的工作流
- 影响范围: Windchill 12.0 到 12.1.2.0
- 解决方案:
  - 升级到 Windchill 12.1.2.0 以上修复版本
  - 或使用 Windchill 事件订阅（Event Subscription）替代工作流触发器
  - 在事件订阅中监听 `wt.part.WTPart` 的 `Create` 事件，回调 ThingWorx
- 验证: 分类创建物料后，检查事件日志是否触发回调

---

## 6. Windchill 事件订阅配置

### 6.1 事件订阅架构

Windchill 事件订阅是 Windchill 内置的推送机制。当指定类型的事件发生时（如物料创建、状态变更），Windchill 向配置的 Callback URL 发送 HTTP POST 请求。

### 6.2 通过 OData API 管理事件订阅

KnowAgent 工具使用 WRS OData API 的 `EventMgmt` 端点来管理事件订阅:

```bash
# 查询现有的事件订阅
curl -s -u wcadmin:wcadmin \
  "http://61.169.97.58:7380/Windchill/servlet/odata/v1/EventMgmt/EventSubscriptions?\$top=20" | jq .

# 查询可用的事件类型
curl -s -u wcadmin:wcadmin \
  "http://61.169.97.58:7380/Windchill/servlet/odata/v1/EventMgmt/Events?\$top=50" | jq .
```

### 6.3 创建实体事件订阅

```bash
# 创建正向向特定实体的物料创建事件订阅
curl -s -X POST -u wcadmin:wcadmin \
  "http://61.169.97.58:7380/Windchill/servlet/odata/v1/EventMgmt/EntityEventSubscriptions" \
  -H "Content-Type: application/json" \
  -H "CSRF_NONCE: $(curl -s -u wcadmin:wcadmin 'http://61.169.97.58:7380/Windchill/servlet/odata/PTC/GetCSRFToken()' | jq -r '.NonceValue')" \
  -d '{
    "Name": "ToThingWorx_PartCreated",
    "CallbackURL": "https://twx-server/Thingworx/windchill-events",
    "SubscribedEvent@odata.bind": "http://61.169.97.58:7380/Windchill/servlet/odata/v1/EventMgmt/Events('\''wt.part.WTPart.creationEvent'\'')"
  }' | jq .
```

### 6.4 创建类型事件订阅（推荐）

类型事件订阅对所有指定类型的实体生效，不需要指定具体实体:

```bash
# 获取 CSRF Token
CSRF=$(curl -s -u wcadmin:wcadmin \
  "http://61.169.97.58:7380/Windchill/servlet/odata/PTC/GetCSRFToken()" | jq -r '.NonceValue')

# 创建物料类型事件订阅
curl -s -X POST -u wcadmin:wcadmin \
  "http://61.169.97.58:7380/Windchill/servlet/odata/v1/EventMgmt/EntityTypeInContainerEventSubscriptions" \
  -H "Content-Type: application/json" \
  -H "CSRF_NONCE: ${CSRF}" \
  -d '{
    "Name": "ToThingWorx_AllPartChanges",
    "CallbackURL": "https://twx-server/Thingworx/windchill-events",
    "SubscribedEvent@odata.bind": "http://61.169.97.58:7380/Windchill/servlet/odata/v1/EventMgmt/Events('\''wt.part.WTPart.changeEvent'\'')",
    "SubscribedOnEntityType": "wt.part.WTPart"
  }' | jq .
```

### 6.5 删除事件订阅

```bash
# 获取 CSRF Token
CSRF=$(curl -s -u wcadmin:wcadmin \
  "http://61.169.97.58:7380/Windchill/servlet/odata/PTC/GetCSRFToken()" | jq -r '.NonceValue')

# 删除指定订阅
curl -s -X DELETE -u wcadmin:wcadmin \
  "http://61.169.97.58:7380/Windchill/servlet/odata/v1/EventMgmt/EventSubscriptions('SUB_ID')" \
  -H "CSRF_NONCE: ${CSRF}" | jq .
```

### 6.6 通过 KnowAgent 工具管理事件订阅

通过 KnowAgent 的 `/windchill` 工具可以方便地管理事件订阅:

```
/knowagent windchill 查询事件订阅
/knowagent windchill 查询可用事件类型
/knowagent windchill 创建物料创建事件订阅 回调URL=https://twx-server/Thingworx/windchill-events
/knowagent windchill 删除事件订阅 SUB_ID
```

### 6.7 常用事件类型

| 事件名称 | 描述 | 适用业务场景 |
|:---------|:-----|:------------|
| `wt.part.WTPart.creationEvent` | 物料创建 | 新物料通知下游系统 |
| `wt.part.WTPart.changeEvent` | 物料变更 | 物料属性/BOM 变更通知 |
| `wt.part.WTPart.stateEvent` | 物料状态变更 | 发布/废弃通知 |
| `wt.doc.WTDocument.creationEvent` | 文档创建 | 新文档通知 |
| `wt.doc.WTDocument.changeEvent` | 文档变更 | 文档更新通知 |
| `wt.change2.WTChangeOrder2.creationEvent` | 变更通告创建 | ECN 新通知 |
| `wt.change2.WTChangeNotice2.promoteEvent` | 变更通知状态推进 | ECR 审批完成 |

---

## 7. 双因子认证/SSO 配置

### 7.1 ThingWorx Navigate 的 Windchill SSO 原理

ThingWorx Navigate 使用 SAML 或 OAuth 2.0 委托 Windchill 完成用户认证:

```
用户 → ThingWorx Navigate → SAML/OAuth → Windchill SSO Provider → 认证成功 → 返回 Token
```

### 7.2 配置步骤

#### Step 1: Windchill 端配置 SSL

确保 Windchill 配置了 SSL 证书:

```bash
# 检查 SSL 是否已配置
curl -v --insecure "https://wc-server:8443/Windchill/servlet/odata/v3/Parts?\$top=1"

# 如未配置 SSL，按以下步骤:
# 1. 生成密钥库
cd $WINDCHILL_HOME
keytool -genkey -alias wc-ssl -keyalg RSA -keystore keystore.jks -validity 3650

# 2. 配置 Tomcat server.xml 开启 HTTPS 端口
# 编辑 %CATALINA_HOME%\conf\server.xml
# 取消注释 <Connector port="8443" ...> 并配置 keystoreFile
```

#### Step 2: 配置 Windchill 认证服务

在 Windchill 的管理界面中配置 SSO Provider:

```
Windchill > 站点管理 > 认证系统管理 > 新建认证系统
  - 类型: SAML2 (或 OAuth2, 根据 ThingWorx 版本)
  - 元数据 URL: 填写 ThingWorx 的 SAML 元数据地址
  - 实体 ID: https://wc-server/Windchill/sso
```

#### Step 3: 配置 ThingWorx Navigate

在 ThingWorx Composer 中配置 Navigate 的 Windchill 连接:

```
Navigate Configuration:
  - Windchill URL: https://wc-server:8443/Windchill
  - Authentication Type: SAML (或 OAuth)
  - SSO Enabled: true
  - Certificate Validation: true (生产环境)
```

#### Step 4: 验证 SSO

1. 打开 ThingWorx Navigate URL
2. 确认自动重定向到 Windchill 登录页面
3. 在 Windchill 登录后自动跳转回 Navigate 主页

### 7.3 SSL 证书验证

```bash
# 检查 Windchill SSL 证书
echo | openssl s_client -connect wc-server:8443 -servername wc-server 2>/dev/null | openssl x509 -noout -subject -issuer -dates

# 将证书导入 ThingWorx 信任库
keytool -import -alias wc-server -keystore thingworx-truststore.jks -file wc-server.cer
```

### 7.4 常见 SSO 问题排查

| 问题 | 排查方向 |
|:-----|:---------|
| SSO 重定向循环 | 检查 Cookie 域名/Domain 配置 |
| 证书不信任 | 检查 ThingWorx 信任库是否包含 Windchill 根证书 |
| SAML 响应错误 | 检查时钟同步（误差不能超过 5 分钟） |
| 用户映射失败 | 检查用户名是否在 Windchill 和 ThingWorx 中一致 |

---

## 8. 验证检查清单

集成配置完成后，逐项验证:

- [ ] **OData 连接验证**: ThingWorx OData Connector 的 Ping 服务返回 `true`
- [ ] **物料查询验证**: 在 ThingWorx 中调用 `QueryParts` 服务，返回预期物料列表
- [ ] **BOM 查询验证**: 调用 `GetPartBOM` 服务，返回正确的 BOM 结构
- [ ] **文档查询验证**: 查询文档列表返回正常
- [ ] **事件订阅验证**: Windchill 中创建的事件订阅状态为 "Active"
- [ ] **事件推送验证**: 创建新物料后，ThingWorx 收到回调 POST 请求
- [ ] **Flow 正常工作**: ThingWorx Flow 能被事件驱动并执行成功
- [ ] **SSO 跳转验证**: ThingWorx Navigate 自动跳转到 Windchill 认证
- [ ] **SSL 证书验证**: 浏览器访问无证书警告
- [ ] **权限验证**: ThingWorx 只能看到有权限的数据

### 验证脚本示例

```bash
#!/bin/bash
# Windchill-ThingWorx 集成验证脚本
WINDCHILL_URL="http://61.169.97.58:7380"
ODATA_USER="wcadmin"
ODATA_PASS="wcadmin"
TWX_URL="https://twx-server/Thingworx"
TWX_APP_KEY="APP_KEY_HERE"

echo "=== 1. 测试 OData 连通性 ==="
curl -s -o /dev/null -w "%{http_code}" -u "${ODATA_USER}:${ODATA_PASS}" \
  "${WINDCHILL_URL}/Windchill/servlet/odata/v3/Parts?\$top=1"

echo ""
echo "=== 2. 测试 Windchill 服务器状态 ==="
curl -s -u "${ODATA_USER}:${ODATA_PASS}" \
  "${WINDCHILL_URL}/Windchill/servlet/odata/PTC/GetCSRFToken()" | jq .

echo ""
echo "=== 3. 查询事件订阅列表 ==="
curl -s -u "${ODATA_USER}:${ODATA_PASS}" \
  "${WINDCHILL_URL}/Windchill/servlet/odata/v1/EventMgmt/EventSubscriptions?\$top=5" | jq '.value[].Name'

echo ""
echo "=== 4. 验证 ThingWorx 连接 ==="
curl -s -o /dev/null -w "%{http_code}" \
  "${TWX_URL}/Services/CurrentSessionInfo?method=getCurrentUser" \
  -H "app-key: ${TWX_APP_KEY}"
```

---

## 9. 常见问题排查（FAQ）

### Q1: OData 端点返回 403 或不可见

**现象**: ThingWorx 中配置 OData 连接器后，Ping 失败或返回 403

**排查步骤**:

```bash
# Step 1: 直接浏览器访问 OData URL
curl -v -u wcadmin:wcadmin \
  "http://61.169.97.58:7380/Windchill/servlet/odata/v3/Parts?\$top=1"

# Step 2: 检查用户权限（需要在 Windchill 中查看）
# 确认 wcadmin 用户对 "Default" 容器有 Read 权限

# Step 3: 检查 codebase/WEB-INF/ODataEntityProvider.xml
# cat $WINDCHILL_HOME/codebase/WEB-INF/ODataEntityProvider.xml
# 确认 <entity-set> 定义完整

# Step 4: 重启 Tomcat 后重试
ssh administrator@wc-server "D:\\ptc\\Windchill_12.1\\Windchill\\bin\\windchill.exe stop && D:\\ptc\\Windchill_12.1\\Windchill\\bin\\windchill.exe start"
```

**解决方案**:
- 在 Windchill 中授予 wcadmin 用户对容器的 Read 权限
- 检查 ODataEntityProvider.xml 中实体集定义
- 确认 Tomcat 已重启

---

### Q2: ThingWorx Flow 不触发

**现象**: Windchill 中物料/文档状态变更后，ThingWorx Flow 未执行

**排查步骤**:

```bash
# Step 1: 检查事件订阅是否存在
curl -s -u wcadmin:wcadmin \
  "http://61.169.97.58:7380/Windchill/servlet/odata/v1/EventMgmt/EventSubscriptions?\$top=20" | \
  jq '.value[] | {Name, Status: .SubscriptionStatus, CallbackURL}'

# Step 2: 检查 ThingWorx 端 HTTP Endpoint 是否在线
# 在 ThingWorx Composer 中检查 WindchillEventReceiver 的状态

# Step 3: 手动模拟事件推送
# 在 Windchill 中创建一个临时物料，观察事件日志
```

**解决方案**:
- 确认事件订阅的 Callback URL 正确且可达
- 检查 ThingWorx 端 HTTP Endpoint 的访问日志
- 检查 SPR 14550821 是否适用（参见 5.5 节）

---

### Q3: SSO 登录失败/重定向循环

**现象**: 访问 ThingWorx Navigate 时不断重定向或登录失败

**排查步骤**:

```bash
# Step 1: 检查 SSL 证书
echo | openssl s_client -connect wc-server:8443 -servername wc-server 2>/dev/null | \
  openssl x509 -noout -dates

# Step 2: 检查时间同步
# Windchill 和 ThingWorx 服务器时间误差不能超过 5 分钟
date && ssh wc-server "date"

# Step 3: 检查 Cookie Domain 配置
# 确保 Windchix 的 SSO cookie domain 配置正确
# Cookie domain 应匹配用户访问的域名
```

**解决方案**:
- 同步服务器时间（使用 NTP）
- 检查 SSL 证书是否过期
- 确认 Cookie Domain 配置正确

---

### Q4: OData 查询返回空结果

**现象**: OData 查询成功（200）但返回的 value 为空数组

**排查步骤**:

```bash
# Step 1: 检查是否有数据
curl -s -u wcadmin:wcadmin \
  "http://61.169.97.58:7380/Windchill/servlet/odata/v3/Parts?\$top=1" | jq .

# Step 2: 检查用户权限
# 在 Windchill 管理界面中确认 wcadmin 有容器的读写权限

# Step 3: 检查容器上下文
# 某些 OData 端点需要指定容器上下文
curl -s -u wcadmin:wcadmin \
  -H "PTC-Applied-Container-Context: Default" \
  "http://61.169.97.58:7380/Windchill/servlet/odata/v3/Parts?\$top=1" | jq .

# Step 4: 检查容器是否为空
# 可以在 Windchill UI 中确认容器中是否有物料数据
```

**解决方案**:
- 授予用户容器读取权限
- 确认容器名称拼写正确（区分大小写）
- 检查容器中确实存在数据

---

### Q5: 事件订阅回调超时

**现象**: Windchill 事件订阅状态变为 "Failed"，日志显示回调超时

**排查步骤**:

```bash
# Step 1: 检查 ThingWorx Endpoint 是否可达
curl -o /dev/null -s -w "%{http_code} %{time_total}s" \
  "https://twx-server/Thingworx/windchill-events"

# Step 2: 检查 网络连接（从 Windchill 服务器到 ThingWorx）
ssh administrator@wc-server "curl -o /dev/null -s -w '%{http_code} %{time_total}s' \
  'https://twx-server/Thingworx/windchill-events'"

# Step 3: 检查 Windchill 日志
# $WINDCHILL_HOME/logs/method.log
# $WINDCHILL_HOME/logs/tomcat-stdout.*.log
grep -i "event.*error\|subscription.*fail" $WINDCHILL_HOME/logs/method.log | tail -20
```

**解决方案**:
- 缩短 Callback 处理时间（在 ThingWorx 端优化 Flow 性能）
- 增加 Windchill 事件超时时间
- 确保网络防火墙允许 Windchill 到 ThingWorx 的出站连接

---

### Q6: 附件内容上传损坏

**现象**: 通过 ThingWorx 上传到 Windchill 的文档内容损坏

**排查步骤**:

```bash
# 参考 SPR 15229992
# 检查是否使用了三段式上传（Stage1→Stage2→Stage3）
# 避免使用单次批量请求上传大型附件

# 检查上传的 MIME 类型是否正确
# Word 文档: application/vnd.openxmlformats-officedocument.wordprocessingml.document
# PDF: application/pdf
```

**解决方案**:
- 使用三段式上传（详见 `WindchillODataClient.upload_document_content()` 实现）
- 确保 MIME 类型正确
- 对于大文件（>50MB），考虑分块上传

---

### Q7: 参数别名导致 NullPointerException

**现象**: OData 查询使用 `@alias` 参数时返回 500 错误

**排查步骤**:

```bash
# SPR 15061941
# 避免使用 @alias 参数，改用直接参数传递

# 错误示例（可能触发 NPE）:
curl -s -u wcadmin:wcadmin \
  "http://wc-server:7380/Windchill/servlet/odata/v3/Parts?\$filter=Number eq @p1&@p1='MZ-00001'"

# 正确示例:
curl -s -u wcadmin:wcadmin \
  "http://wc-server:7380/Windchill/servlet/odata/v3/Parts?\$filter=Number eq 'MZ-00001'"
```

**解决方案**:
- 避免使用 `@alias` 参数语法
- 使用直接的参数传递
- 如需动态查询，在应用层拼接过滤条件

---

### Q8: ThingWorx 连接器元数据刷新失败

**现象**: ThingWorx OData Connector 的 Metadata 刷新一直失败

**排查步骤**:

```bash
# Step 1: 检查 OData 元数据 URL 是否可访问
curl -v -u wcadmin:wcadmin \
  "http://wc-server:7380/Windchill/servlet/odata/v3/\$metadata" 2>&1 | head -20

# Step 2: 检查 ThingWorx 日志
# $THINGWORX_HOME/logs/ApplicationLog.log
grep -i "odata\|metadata\|connector" $THINGWORX_HOME/logs/ApplicationLog.log | tail -20

# Step 3: 检查权限
# OData 元数据读取需要容器的 Read 权限
```

### 数据库排查命令

```sql
-- 在 Windchill 后台 Oracle 数据库中检查事件订阅状态
-- 通过 SSH 连接到 Windchill 数据库执行

-- 查询事件订阅
SELECT SUBSCRIPTIONNAME, ISENABLED, CREATEDATE
FROM WT_EVENT_SUBSCRIPTION
ORDER BY CREATEDATE DESC;

-- 查询事件订阅失败记录
SELECT * FROM WT_EVENT_SUBSCRIPTION_FAILURE
ORDER BY CREATEDATE DESC;

-- 检查用户权限
SELECT U.NAME, U.FULLNAME, G.NAME AS GROUP_NAME
FROM WT_USER U, WT_USER_GROUP_MEMBER M, WT_GROUP G
WHERE U.USER_ID = M.USER_ID_FK
  AND M.GROUP_ID_FK = G.GROUP_ID_FK
  AND U.NAME = 'wcadmin';

-- 检查 OData 令牌 (CSRF Nonce)
SELECT * FROM WT_AUTHTOKEN
WHERE TOKEN_TYPE = 'ODATA'
ORDER BY CREATEDATE DESC;

-- 查看最近创建的物料（用于验证事件是否触发）
SELECT PARTS.NUMBER, PARTS.NAME, PARTS.LASTBUILDDATE
FROM WTPART PARTS
WHERE PARDS.LASTBUILDDATE > SYSDATE - 7
ORDER BY PARTS.LASTBUILDDATE DESC;

-- 查看方法服务器日志记录的事件
SELECT * FROM METHOD_SERVER_LOG
WHERE LOGMESSAGE LIKE '%event%'
  AND LOGDATE > SYSDATE - 1
ORDER BY LOGDATE DESC;
```

---

## 10. KnowAgent 工具对应

KnowAgent 平台提供了一系列工具来方便 Windchill-ThingWorx 集成的配置和排查:

### 10.1 集成状态监控

```bash
# 使用 KnowAgent 查询 Windchill 服务器状态
/knowagent windchill 检查服务器状态

# 使用 KnowAgent 查看集成配置
/knowagent windchill 查看OData配置

# 使用 KnowAgent 测试连接
/knowagent windchill 连接测试
```

### 10.2 数据同步操作

```bash
# 同步 Windchill 图纸和 BOM 到 KnowAgent 平台
/knowagent windchill 同步所有图纸

# 查询物料详情
/knowagent windchill 查询物料 MZ-00001

# 查询 BOM 结构
/knowagent windchill 查询BOM MZ-00001

# 查询工作流任务
/knowagent windchill 查询工作流 POTENTIAL 10
```

### 10.3 事件管理

```bash
# 查询事件订阅
/knowagent windchill 查询事件订阅

# 查询可用事件类型
/knowagent windchill 查询事件类型

# 创建事件订阅（指定回调 URL）
/knowagent windchill 创建事件订阅 \
  name=WCCreateToThingWorx \
  event=wt.part.WTPart.creationEvent \
  callback=https://twx-server/Thingworx/windchill-events

# 删除事件订阅
/knowagent windchill 删除事件订阅 SUB_ID
```

### 10.4 排查辅助

```bash
# 完整服务器状态诊断
/knowagent windchill 诊断

# 查询最近同步记录
/knowagent windchill 查询同步日志

# 发送测试 Windchill 通知
# （通过 ThingWorx 连接到 Windchill，执行测试推送）
```

### 10.5 对应的 API 调用

KnowAgent 后台执行的操作对应于以下 Python 客户端调用:

```python
from app.windchill.client import WindchillODataClient, create_client_from_settings

# 创建客户端
client = create_client_from_settings()

# 检查 OData 连通性
status = client.check_server_status()
print(f"OData 连接: {'正常' if status['odata'] else '失败'}")
print(f"响应时间: {status['response_time_ms']}ms")
print(f"物料数: {status['parts_count']}")
print(f"文档数: {status['documents_count']}")

# 查询事件订阅
subs = client.list_event_subscriptions(limit=10)
for sub in subs:
    print(f"订阅: {sub.get('Name', 'N/A')} -> {sub.get('CallbackURL', 'N/A')}")

# 创建类型事件订阅
client.create_type_event_subscription(
    name="ToThingWorx_PartCreated",
    callback_url="https://twx-server/Thingworx/windchill-events",
    event_name="wt.part.WTPart.creationEvent",
    entity_type="wt.part.WTPart",
)

client.close()
```

---

## 11. 参考资料

- [Windchill OData/wrs 常见问题排查](./Windchill-OData排查指南.md) - OData 相关排查
- [Windchill Method Server 排查指南](./Windchill-MethodServer排查指南.md) - 服务端问题排查
- [Windchill 系统安装指南](./Windchill-系统安装指南.md) - 基础环境安装
- [Windchill 升级迁移指南](./Windchill-升级迁移指南.md) - 版本升级

### PTC 官方文档

| 资源 | 链接 |
|:-----|:-----|
| ThingWorx Navigate Installation Guide | https://support.ptc.com/help/thingworx/navigate/r9.7/en/ |
| PTC WRS Help Center | https://support.ptc.com/help/windchill_rest_services/r2.5/en/ |
| ThingWorx OData Connector Guide | https://support.ptc.com/help/thingworx/platform/r8.5/en/ |
| Windchill Event Subscription Guide | https://support.ptc.com/help/windchill/plus/r12.1/en/ |
| WRS SPR Fixes | https://support.ptc.com/help/windchill/plus/r12.1.2.0/it/Windchill_Help_Center/WCRESTFramework/wccg_restapiaccess_SPRs_fixed_2_5_1.html |
| ThingWorx Flow Documentation | https://support.ptc.com/help/thingworx/flow/r1/en/ |
