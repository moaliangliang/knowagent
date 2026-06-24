# Windchill REST Services (WRS) 安装说明

- **文档编号**: PISX-SOP-SYS-WRS-001
- **版本**: 2.0
- **适用环境**: Windchill 12.1 + WRS 2.5.x
- **分类**: 安装
- **最后更新**: 2026-06-24

---

## 1 概述

### 1.1 用途

Windchill REST Services (WRS) 是 PTC 官方提供的标准 REST API 层，基于 OData v4 协议，为 Windchill 系统提供 HTTP/JSON 接口访问能力。安装 WRS 后，可通过 REST API 执行以下操作：

- 物料（Part）的增删改查、升版、状态变更
- 文档（Document）的管理与三段式上传
- BOM 结构树的查询与维护（添加/删除子件）
- 分类（Classification）节点的查询
- 变更管理（CR/CO/CN）的查询与状态变更
- 工作流任务（WorkItem）的查询、审批、驳回、转派
- 用户和用户组的查询

### 1.2 适用场景

| 场景 | 说明 |
|:-----|:------|
| KnowAgent 集成 | KnowAgent 平台需要 WRS OData API 连接 Windchill 实现智能查询与操作 |
| 第三方系统对接 | ERP、MES、OA 等系统通过标准 REST API 与 Windchill 交换数据 |
| 轻量级数据查询 | 无需安装 Windchill 客户端，通过 HTTP 即可查询物料/BOM/文档 |
| 移动端访问 | 手机/平板通过 REST API 获取 Windchill 数据 |
| 自动化运维 | 批量物料创建、状态变更、文档上传等自动化任务 |

### 1.3 前置条件

- Windchill 12.1 已安装并正常运行
- PTC Solution Installer (PSI) 已安装
- 拥有 WRS 安装介质（MED-61403-CD-121 或更新版本）
- PTC 授权已包含 WRS 组件
- Windchill 服务器上 Tomcat 服务可正常启动

### 1.4 相关 KnowAgent 工具

安装并配置 WRS 后，KnowAgent 平台自动加载以下 Windchill 工具（定义在 `backend/app/agent/tools.py` 中）：

| 工具函数名 | 功能 | WRS 接口路径 |
|:-----------|:-----|:------------|
| `windchill_query_by_number` | 按编号精确查询物料 | `/v3/ProdMgmt/Parts?$filter=Number eq '{number}'` |
| `windchill_query_by_name` | 按名称模糊搜索物料 | `/v3/ProdMgmt/Parts?$filter=contains(Name,'{name}')` |
| `windchill_create_part` | 创建物料 | `/v3/ProdMgmt/CreateParts` |
| `windchill_list_parts` | 列出物料 | `/v3/ProdMgmt/Parts?$top={limit}` |
| `windchill_query_bom` | 查询 BOM 结构树 | `/v3/ProdMgmt/Parts('{id}')/Uses?$expand=Uses` |
| `windchill_add_bom_item` | BOM 添加子件 | POST `/v3/ProdMgmt/Parts('{parent_id}')/Uses` |
| `windchill_delete_bom_item` | BOM 删除子件 | DELETE `/v3/ProdMgmt/Parts('{parent_id}')/Uses('{use_id}')` |
| `windchill_create_document` | 创建文档并三段式上传 | `/v6/DocMgmt/CreateDocuments` |
| `windchill_query_documents` | 查询文档列表 | `/v6/DocMgmt/Documents` |
| `windchill_approve_task` | 审批工作流任务 | `/v1/Workflow/WorkItems('{id}')/PTC.Workflow.CompleteWorkitem` |
| `windchill_reject_task` | 驳回工作流任务 | 同上，VoteAction=Reject |
| `windchill_reassign_task` | 转派工作流任务 | `/v1/Workflow/ReassignWorkItems` |
| `windchill_query_change_orders` | 查询变更通告 | `/v1/ChangeMgmt/ChangeOrders` |
| `windchill_query_change_requests` | 查询变更请求 | `/v1/ChangeMgmt/ChangeRequests` |
| `windchill_server_status` | 服务器综合状态检测 | 综合多个端点 |
| `windchill_query_users` | 查询用户列表 | `/v3/PrincipalMgmt/Users` |
| `windchill_query_groups` | 查询用户组 | `/v3/PrincipalMgmt/Groups` |
| `windchill_update_part` | 更新物料属性 | `/v3/ProdMgmt/UpdateParts` |
| `windchill_revise_part` | 物料升版 | `/v3/ProdMgmt/ReviseParts` |

---

## 2 架构说明

### 2.1 WRS 在 Windchill 中的位置

```
外部系统 / KnowAgent
       │
       ▼  HTTP REST (JSON)
┌──────────────────┐
│   WRS OData API  │  ← 本 SOP 安装目标
│  (servlet/odata) │
├──────────────────┤
│   Tomcat Servelet│
├──────────────────┤
│  Windchill 业务层│
│ (MethodServer)   │
├──────────────────┤
│   Oracle 数据库  │
└──────────────────┘
```

### 2.2 OData API 版本体系

WRS 支持多个 OData API 版本，不同版本的端点路径不同：

| 版本 | 根路径 | 说明 |
|:-----|:-------|:-----|
| v1 | `/Windchill/servlet/odata/v1` | 变更管理 (ChangeMgmt)、工作流 (Workflow)、零件清单 (PartListMgmt) |
| v2 | `/Windchill/servlet/odata/v2` | CSRF Token 获取等基础设施 |
| v3 | `/Windchill/servlet/odata/v3/ProdMgmt` | 产品管理：物料 CRUD、BOM、生命周期（主要使用） |
| v4 | `/Windchill/servlet/odata/v4` | CAD 文档 (CADDocumentMgmt)、分类 (ClfStructure) |
| v6 | `/Windchill/servlet/odata/v6/DocMgmt` | 文档管理 (DocMgmt)：创建/上传/检入/检出 |
| `$metadata` | `/Windchill/servlet/odata/$metadata` | 元数据文档（OData XML Schema） |

### 2.3 WRS 接口 URL 结构

KnowAgent 中配置的 WRS 连接 URL 格式：

```
http://{host}:{port}/Windchill/servlet/odata
```

- `host`: Windchill 服务器 IP 或域名（默认 `61.169.97.58`）
- `port`: HTTP 端口（默认 `7380`）
- Basic Auth 用户名/密码: `wcadmin` / `wcadmin`

对应配置文件位置：`backend/app/config.py` 中的以下配置项：

```python
windchill_host: str = "61.169.97.58"
windchill_http_port: str = "7380"
windchill_odata_user: str = "wcadmin"
windchill_odata_password: str = "wcadmin"
```

---

## 3 安装步骤

### 3.1 确认 PTC Solution Installer (PSI) 已安装

WRS 必须通过 **PTC Solution Installer (PSI)** 安装，安装包本身没有独立的 setup.exe。

检查 PSI 是否已安装：

```bash
# 检查 PSI 安装目录
ls -la /opt/ptc/installer/

# 检查 psi 命令是否可用
which psi || find / -name "psi.sh" -type f 2>/dev/null

# 检查 PSI 版本
cat /opt/ptc/installer/version.txt
```

如果未安装 PSI，需从 PTC 官网下载并安装对应版本的 PSI。

### 3.2 准备 WRS 安装包

将下载的 `MED-61403-CD-121_12-1-2-0_Windchill-REST-Services` 安装包放到 PSI 能够访问的位置：

```bash
# 建议路径
mkdir -p /opt/ptc/installer/packages/
# 将安装包复制或解压到该目录
cp -r /path/to/download/MED-61403-CD-121_12-1-2-0_Windchill-REST-Services \
      /opt/ptc/installer/packages/
```

确认安装包内容完整：

```bash
ls -la /opt/ptc/installer/packages/MED-61403-CD-121_12-1-2-0_Windchill-REST-Services/
# 应包含 components.xml、installer.properties 等文件
```

### 3.3 运行 PSI 安装 WRS

```bash
# 启动 PSI
cd /opt/ptc/installer
./psi.sh
```

PSI 界面操作步骤：

| 步骤 | 操作 | 说明 |
|:-----|:-----|:------|
| 1 | 选择 **Install Products** | 进入产品安装向导 |
| 2 | 点击 **Add** → 选择 WRS 安装包路径 | 浏览到 `MED-61403-CD-121_12-1-2-0_Windchill-REST-Services` 目录 |
| 3 | 勾选 **Windchill REST Services** 组件 | 如果包含子组件，全部勾选 |
| 4 | 选择现有的 Windchill 实例 | 选择已安装的 Windchill 12.1 实例 |
| 5 | 确认安装路径和参数 | 默认指向 `$WINDCHILL_HOME` |
| 6 | 点击 **Install** | 开始安装，等待进度条完成 |

安装过程通常需要 5-15 分钟，具体取决于服务器性能。

### 3.4 验证安装文件

安装完成后，检查 WRS 相关文件是否已部署到 Windchill 中：

```bash
# 检查 WRS 的 JAR 包
ls -la $WINDCHILL_HOME/codebase/WEB-INF/lib/wtrest*.jar

# 检查 OData 配置文件
ls -la $WINDCHILL_HOME/codebase/WEB-INF/ODataEntityProvider*.xml

# 检查 WRS 版本信息
grep -i "rest\|odata" $WINDCHILL_HOME/codebase/WEB-INF/web.xml
```

### 3.5 重启 Windchill

安装完成后必须重启 Windchill 使 WRS 生效：

```bash
# 停止 Windchill
windchill stop

# 确认 MethodServer 已停止
windchill status

# 启动 Windchill
windchill start

# 等待启动完成（通常 3-5 分钟）
windchill status
```

也可以重启 Tomcat 服务而不完全重启 Windchill：

```bash
# 仅重启 Tomcat（不重启 MethodServer）
$WINDCHILL_HOME/bin/tomcat6/bin/shutdown.sh
$WINDCHILL_HOME/bin/tomcat6/bin/startup.sh

# 检查 Tomcat 日志确认重启成功
tail -f $WINDCHILL_HOME/logs/catalina.out
```

### 3.6 验证 OData API / $metadata

重启后，验证 WRS 的正常访问：

**浏览器访问**：

```
http://plm.pisx.com:7380/Windchill/servlet/odata/$metadata
```

正常返回内容为 XML Schema 格式的 OData 实体定义（非 404 / 403 错误）。

**命令行验证**：

```bash
# 获取元数据（需要 Basic Auth）
curl -u "wcadmin:wcadmin" \
  "http://plm.pisx.com:7380/Windchill/servlet/odata/$metadata" \
  --silent | head -50

# 测试物料查询（OData v3）
curl -u "wcadmin:wcadmin" \
  "http://plm.pisx.com:7380/Windchill/servlet/odata/v3/ProdMgmt/Parts?\$top=3&\$select=Number,Name,Version" \
  --silent | python3 -m json.tool

# 测试返回结果示例：
# {
#   "@odata.context": "...",
#   "value": [
#     {"Number": "0000000001", "Name": "示例零件", "Version": "A.1"}
#   ]
# }
```

---

## 4 安装后配置

### 4.1 验证 OData API 版本兼容性

确保 KnowAgent 使用的 WRS 版本正确。不同版本的 WRS 对应不同的接口路径：

```bash
# 测试 v1 端点（变更管理/工作流）
curl -u "wcadmin:wcadmin" \
  "http://plm.pisx.com:7380/Windchill/servlet/odata/v1/ChangeMgmt/ChangeOrders?\$top=1" \
  --silent | python3 -m json.tool

# 测试 v3 端点（产品管理）
curl -u "wcadmin:wcadmin" \
  "http://plm.pisx.com:7380/Windchill/servlet/odata/v3/ProdMgmt/Parts?\$top=1" \
  --silent | python3 -m json.tool

# 测试 v6 端点（文档管理）
curl -u "wcadmin:wcadmin" \
  "http://plm.pisx.com:7380/Windchill/servlet/odata/v6/DocMgmt/Documents?\$top=1" \
  --silent | python3 -m json.tool
```

### 4.2 配置 KnowAgent 连接

在 KnowAgent 平台的 `.env` 文件中配置 WRS 连接参数：

```ini
# .env 文件
WINDCHILL_HOST=61.169.97.58
WINDCHILL_HTTP_PORT=7380
WINDCHILL_ODATA_USER=wcadmin
WINDCHILL_ODATA_PASSWORD=wcadmin
WINDCHILL_HOME=D:/ptc/Windchill_12.1/Windchill
WINDCHILL_SSH_PORT=2222
WINDCHILL_USER=administrator
WINDCHILL_PASSWORD=Pisx@123
```

配置生效后，通过 KnowAgent 状态检测命令确认连接正常：

```bash
# 使用 KnowAgent 的 windchill_server_status 工具
curl -s http://localhost:8000/api/chat \
  -H 'Content-Type: application/json' \
  -d '{"message":"查询Windchill服务器状态"}'
```

### 4.3 CSRF Token 机制说明

WRS 对写操作（POST/PUT/DELETE）要求携带 `CSRF_NONCE` 头。KnowAgent 的 `WindchillODataClient` 自动管理 CSRF Token：

1. 每次写操作前使用 `v2/PTC/GetCSRFToken()` 获取 Nonce
2. 在请求头中携带 `CSRF_NONCE: {nonce_value}`
3. 每次操作后刷新 Nonce（防止 Nonce 过期）

手动获取 CSRF Token 测试：

```bash
curl -u "wcadmin:wcadmin" \
  "http://plm.pisx.com:7380/Windchill/servlet/odata/v2/PTC/GetCSRFToken()" \
  --silent | python3 -m json.tool
# 预期返回: {"NonceValue": "..."}
```

---

## 5 KnowAgent 工具对接

### 5.1 工具注册方式

KnowAgent 通过 `backend/app/agent/tools.py` 中的 `_get_wc_client()` 工厂方法自动创建 OData 客户端实例。该客户端从 `app.config.settings` 读取配置，无需手动干预。

```python
# tools.py (简化示例)
def _get_wc_client():
    from app.windchill.client import create_client_from_settings
    return create_client_from_settings()
```

### 5.2 KnowAgent 对话示例

安装完成后，用户可直接在 KnowAgent 对话界面使用以下自然语言指令：

| 用户提问 | 调用的工具 |
|:---------|:-----------|
| "查一下物料 MZ-001234" | `windchill_query_by_number(number="MZ-001234")` |
| "搜索名称为轴承的物料" | `windchill_query_by_name(name="轴承")` |
| "创建新物料，名称叫测试零件" | `windchill_create_part(name="测试零件")` |
| "查一下图号 ABC-001 的 BOM" | `windchill_query_bom(part_number="ABC-001")` |
| "查询最近变更通告" | `windchill_query_change_orders(max_results="10")` |
| "查看我的待办任务" | `windchill_query_workitems(status="ACTIVE")` |
| "审批任务 WI12345，意见'同意'" | `windchill_approve_task(task_id="WI12345", comment="同意")` |
| "Windchill 服务器正常吗" | `windchill_server_status()` |
| "更新物料 MZ-001 的名称为新名称" | `windchill_update_part(number="MZ-001", field="名称", value="新名称")` |

### 5.3 OData 同步功能

KnowAgent 的 `backend/app/windchill/sync.py` 提供从 Windchill 到平台的图纸/BOM 数据同步功能，同步流程：

```
sync_from_windchill()
  → 通过 OData 查询 CAD 文档列表
  → 匹配已有图纸记录（按 wc_id 和 drawing_number 去重）
  → 新增/更新 Drawing 记录
  → 按需同步 BOM（通过 get_part_bom）
```

可通过 Windchill XML 配置文件自定义同步行为：

```xml
<!-- windchill_config.xml -->
<config>
  <connection>
    <url>http://61.169.97.58:7380/Windchill/servlet/odata</url>
    <auth type="basic">
      <username>wcadmin</username>
      <password>wcadmin</password>
    </auth>
  </connection>
  <sync>
    <drawing-folders>
      <folder>/Default</folder>
      <folder>/图纸归档</folder>
    </drawing-folders>
    <bom-view>设计</bom-view>
    <sync-bom>true</sync-bom>
  </sync>
  <mapping>
    <drawing>
      <field wc="Number" platform="drawing_number"/>
      <field wc="Name" platform="drawing_name"/>
      <field wc="Description" platform="description"/>
    </drawing>
  </mapping>
</config>
```

---

## 6 验证检查清单

安装完成后，按以下清单逐项验证：

| # | 检查项 | 预期结果 | 验证命令 | 状态 |
|:-:|:-------|:---------|:---------|:----:|
| 1 | OData $metadata 可访问 | 返回 XML Schema 而非 404/403 | `curl -u wcadmin:wcadmin http://host:7380/Windchill/servlet/odata/\$metadata --silent \| head -5` | [ ] |
| 2 | 物料查询正常 | 返回 JSON 格式物料列表 | `curl -u wcadmin:wcadmin "http://host:7380/Windchill/servlet/odata/v3/ProdMgmt/Parts?\$top=3" \| python3 -m json.tool` | [ ] |
| 3 | 文档查询正常 | 返回 JSON 格式文档列表 | `curl -u wcadmin:wcadmin "http://host:7380/Windchill/servlet/odata/v6/DocMgmt/Documents?\$top=3"` | [ ] |
| 4 | CSRF Token 可获取 | 返回 `{"NonceValue":"..."}` | `curl -u wcadmin:wcadmin "http://host:7380/Windchill/servlet/odata/v2/PTC/GetCSRFToken()"` | [ ] |
| 5 | 变更管理正常 | 返回变更通告列表 | `curl -u wcadmin:wcadmin "http://host:7380/Windchill/servlet/odata/v1/ChangeMgmt/ChangeOrders?\$top=3"` | [ ] |
| 6 | 响应延迟 < 3s | OData API 响应时间 | 记录 curl 命令的 `time_total` | [ ] |
| 7 | KnowAgent 连接测试 | 状态正常 | 在 KnowAgent 中执行 "查询Windchill服务器状态" | [ ] |
| 8 | BOM 查询正常 | 返回结构树 | `windchill_query_bom("某已知物料编号")` | [ ] |

---

## 7 常见问题排查

### 7.1 安装后 $metadata 返回 404

**可能原因**：
- Tomcat 未正确重启
- WRS 安装未成功
- web.xml 中 WRS servlet 映射未注册

**排查步骤**：

```bash
# 1. 检查 Tomcat 日志
tail -200 $WINDCHILL_HOME/logs/catalina.out

# 2. 检查 WRS servlet 是否注册
grep -i "odata\|rest" $WINDCHILL_HOME/codebase/WEB-INF/web.xml

# 3. 确认 WRS JAR 包存在
ls -la $WINDCHILL_HOME/codebase/WEB-INF/lib/wtrest*.jar

# 4. 重新部署 WRS
# 在 PSI 中重新运行 Install Products，勾选 WRS 组件
```

### 7.2 OData API 返回 403 禁止访问

**可能原因**：
- wcadmin 用户权限不足
- CSRF Token 缺失（写操作）
- 容器上下文未指定

**排查方法**：

```bash
# 1. 检查用户是否越权
# 在 Windchill 中确认 wcadmin 有容器的 read 权限

# 2. 为写操作添加 CSRF Token
curl -u "wcadmin:wcadmin" \
  "http://plm.pisx.com:7380/Windchill/servlet/odata/v2/PTC/GetCSRFToken()"
# 获取 NonceValue 后使用:
curl -u "wcadmin:wcadmin" \
  -H "CSRF_NONCE: {NonceValue}" \
  -H "Content-Type: application/json" \
  -X POST "http://plm.pisx.com:7380/Windchill/servlet/odata/v3/ProdMgmt/CreateParts" \
  -d '{"Parts":[{"Name":"测试物料","CabinetName":"Default"}]}'
```

### 7.3 PSI 提示许可证不足

**原因**：PTC 授权中未包含 WRS 组件。

**解决方案**：
- 联系 PTC 销售确认授权包含 WRS
- 检查 PTC 授权文件 (`license.dat`) 中是否包含 WRS 相关条目
- 如有需要，获取临时评估许可

### 7.4 OData 查询返回空结果

**可能原因**：
- 物料/文档本身在 Windchill 中为空（新安装系统）
- `DefaultConfigSpecView` 首选项未设置
- 过滤条件过于严格

**排查方法**：

```bash
# 1. 先查询不带 filter 的结果
curl -u "wcadmin:wcadmin" \
  "http://plm.pisx.com:7380/Windchill/servlet/odata/v3/ProdMgmt/Parts?\$top=5"

# 2. 检查首选项
# 在 Windchill 中检查 "DefaultConfigSpecView" 首选项是否为空
# 如为空，在首选项管理中设置默认值

# 3. 确认容器上下文
curl -u "wcadmin:wcadmin" \
  -H "PTC-Applied-Container-Context: Default" \
  "http://plm.pisx.com:7380/Windchill/servlet/odata/v3/ProdMgmt/Parts?\$top=5"
```

### 7.5 三段式上传失败（文档内容上传）

**现象**：调用 KnowAgent 的文档创建+上传功能时，Stage2/Stage3 失败。

**排查方法**：

```bash
# 1. 确认 Tomcat 日志无上传相关错误
grep -i "upload\|stage" $WINDCHILL_HOME/logs/catalina.out

# 2. 确认 WindchillGW（网关服务）正常运行
# 检查 MethodServer 日志
tail -100 $WINDCHILL_HOME/logs/method_server.log

# 3. 确认文件大小未超限（WRS 默认文件上传大小限制）
# 检查 web.xml 中 multipart-config 配置
grep -A5 "max-file-size\|max-request-size" $WINDCHILL_HOME/codebase/WEB-INF/web.xml
```

### 7.6 工作流 API 返回异常

**现象**：`complete_workitem` 或 `reassign_workitem` 操作返回错误。

**常见错误**：

```bash
# 错误：UserEventList 为空
# 修复：确保 routing_event 参数传入正确的路由事件名
# 示例：
# 路由模式（默认）：routing_event="Review"（通过）或 "Reject"（驳回）
# 投票模式：vote_action="Approve" 或 "Reject"

# 错误：WorkItem ID 不正确
# 修复：先查询工作流列表获取正确的 ID
curl -u "wcadmin:wcadmin" \
  "http://plm.pisx.com:7380/Windchill/servlet/odata/v1/Workflow/WorkItems?\$top=5&\$filter=Status/Value%20eq%20%27ACTIVE%27"
```

### 7.7 KnowAgent 连接超时

**现象**：KnowAgent 调用 Windchill API 时长时间无响应后报错。

**排查方法**：

```bash
# 1. 从 KnowAgent 容器内直接测试 WRS 连通性
docker compose exec backend python3 -c "
import httpx
r = httpx.get('http://61.169.97.58:7380/Windchill/servlet/odata/\$metadata',
              auth=('wcadmin','wcadmin'), verify=False, timeout=10)
print(f'Status: {r.status_code}')
print(f'Content-Length: {len(r.text)}')
"

# 2. 检查 .env 配置是否正确
grep -E "WINDCHILL_HOST|WINDCHILL_HTTP_PORT|WINDCHILL_ODATA" .env

# 3. 检查网络防火墙是否开放端口
telnet 61.169.97.58 7380
```

---

## 8 最佳实践与注意事项

### 8.1 性能优化

- **`$select` 限制字段**: 始终指定需要返回的字段，减少网络传输：

  ```bash
  # 推荐（仅返回编号和名称，速度快）
  curl ".../Parts?\$top=10&\$select=Number,Name"
  
  # 不推荐（返回所有字段）
  curl ".../Parts?\$top=10"
  ```

- **`$top` 控制返回条数**: 始终设置合理的 `$top`，避免返回大量数据：

  ```bash
  curl ".../Parts?\$top=20&\$skip=0"
  ```

- **避免深层 `$expand`**: 多层展开会大幅降低查询性能，如需要分步查询：

  ```bash
  # 不推荐
  curl ".../Parts('{id}')?\$expand=Uses(\$expand=Uses)"
  
  # 推荐（分步查询）
  # 第一步：查父物料 BOM
  curl ".../Parts('{id}')/Uses"
  # 第二步：逐个查子件 BOM
  ```

- **设置 OData 客户端超时**: KnowAgent 的 `WindchillODataClient` 默认超时 30 秒，大数据量查询可适当调大：

  ```python
  # 在 config.py 或调用时设置
  client = WindchillODataClient(timeout=60)
  ```

### 8.2 安全最佳实践

- 使用专用 OData 用户（`wcadmin`），而非 Windchill 管理员账户
- 定期轮换 OData 密码（在 `.env` 和 Windchill 中同步修改）
- 生产环境启用 HTTPS 访问 WRS
- 限制 OData API 的 IP 白名单

### 8.3 KnowAgent 配置建议

- `.env` 中的 `WINDCHILL_ODATA_USER` 和 `WINDCHILL_ODATA_PASSWORD` 不要使用默认值
- 如需多容器上下文支持，可通过 `PTC-Applied-Container-Context` 请求头指定
- 定期在 KnowAgent 中执行 `windchill_server_status` 监控 WRS 可用性

### 8.4 WRS 版本升级注意事项

- 升级 WRS 前确认 Windchill 版本兼容性（通过 PTC 兼容性矩阵）
- 备份 `$WINDCHILL_HOME/codebase/WEB-INF/ODataEntityProvider.xml`（如有自定义实体）
- 升级后重新验证所有 KnowAgent Windchill 工具功能
- Windchill 12.1 对应 WRS 2.5.x，WRS 2.5.1 修复了多个 OData 问题（如参数别名 NPE、Word 上传损坏等）

### 8.5 数据库排查语句

如果怀疑 WRS 性能与数据库有关，可在 Oracle 数据库中排查：

```sql
-- 查询当前活跃会话
SELECT s.sid, s.serial#, s.username, s.status,
       ROUND(s.last_call_et/60, 1) AS idle_min,
       SUBSTR(s.program,1,40) AS program,
       SUBSTR(s.machine,1,30) AS machine,
       s.sql_id, s.event
FROM v$session s
WHERE s.username IS NOT NULL
ORDER BY s.last_call_et ASC;

-- 查询 Top SQL（按执行时间降序）
SELECT * FROM (
  SELECT ROUND(elapsed_time/1000000,1) AS elapsed_sec,
         ROUND(cpu_time/1000000,1) AS cpu_sec,
         executions,
         ROUND(rows_processed/NULLIF(executions,0)) AS rows_per_exec,
         SUBSTR(sql_text,1,100) AS sql_text
  FROM v$sqlstats
  ORDER BY elapsed_time DESC
) WHERE ROWNUM <= 20;

-- 查询 Windchill OData 相关 SQL
SELECT sql_id, sql_text, elapsed_time/1000000 AS elapsed_sec,
       cpu_time/1000000 AS cpu_sec, executions
FROM v$sqlstats
WHERE sql_text LIKE '%WTRest%' OR sql_text LIKE '%odata%'
ORDER BY elapsed_time DESC;
```

---

## 9 参考文档

- [Windchill-OData排查指南](./Windchill-OData排查指南.md) — OData 常见异常排查
- [Windchill-系统性能优化指南](./Windchill-系统性能优化指南.md) — Windchill 性能调优
- [Windchill-系统安装指南](./Windchill-系统安装指南.md) — Windchill 基础安装
- [Windchill-Worker安装配置指南](./Windchill-Worker安装配置指南.md) — CAD Worker 工作器配置
- [WRS 2.5 Help Center](https://support.ptc.com/help/windchill_rest_services/r2.5/en/windchill_rest_services.html) — PTC 官方 WRS 文档
- [Windchill REST Services SPR Fixes](https://support.ptc.com/help/windchill/plus/r12.1.2.0/it/Windchill_Help_Center/WCRESTFramework/wccg_restapiaccess_SPRs_fixed_2_5_1.html) — WRS 2.5.1 已修复 SPR 列表
- KnowAgent 配置文件: `backend/app/config.py`
- OData 客户端代码: `backend/app/windchill/client.py`
- KnowAgent 工具定义: `backend/app/agent/tools.py`
- Windchill 数据同步: `backend/app/windchill/sync.py`
