# Windchill OData/WRS 常见问题排查

## 概述

- **文档编号**: PISX-SOP-SYS-016
- **版本**: A3
- **用途**: Windchill OData（Open Data Protocol）与 WRS（Windchill REST Services）的安装配置验证、日常运维及故障排查
- **适用场景**:
  - WRS/OData 端点无法访问或返回错误
  - OData 查询结果为空或不完整
  - 通过 OData API 创建/修改数据失败（CSRF、权限、参数等问题）
  - 文件上传（三段式上传）失败或损坏
  - WRS 性能优化和版本升级兼容性检查
  - ThingWorx / 第三方系统集成中 OData 端点不可见
- **前置条件**:
  - [ ] WRS 组件已通过 PTC Solution Installer 安装（参考 [WRS 安装说明](./WRS安装说明.md)）
  - [ ] Windchill 系统正常运行，Tomcat + MethodServer 状态正常
  - [ ] 拥有管理员账号（`wcadmin`）或具有容器读取权限的账号
  - [ ] 了解 OData 协议基本概念（`$filter`、`$expand`、`$select`、`$top`、`$skip`）
  - [ ] 可访问 Windchill 服务器命令行（SSH/RDP）或 VNC 远程桌面
  - [ ] 拥有 Windchill 数据库（Oracle/SQL Server）查询权限（用于 SQL 排查）
  - [ ] 浏览器或 curl/PowerShell 等 HTTP 测试工具可用

- **相关文档**:
  - [WRS 安装说明](./WRS安装说明.md)
  - [Windchill BOM 排查指南](./Windchill-BOM排查指南.md)
  - [Windchill ThingWorx 集成指南](./Windchill-ThingWorx集成指南.md)
  - [Windchill ERP 集成排查指南](./Windchill-ERP集成排查指南.md)
  - [Windchill 系统性能优化指南](./Windchill-系统性能优化指南.md)

## 原理与架构

### OData/WRS 集成架构

```
第三方系统 / ThingWorx / KnowAgent
       │
       ├── OData v2/v4 (JSON/XML)
       │       ├── GET  (查询数据)
       │       ├── POST (创建数据/CreateParts Action)
       │       ├── PATCH (更新数据)
       │       └── DELETE (删除数据)
       │
       ▼
Tomcat (HTTP 端口 7380)
       │
       ├── /Windchill/servlet/odata/*  ─── OData Servlet
       │       ├── /ProdMgmt/Parts         ─── 物料管理
       │       ├── /ProdMgmt/Documents     ─── 文档管理
       │       ├── /ProdMgmt/BOM           ─── BOM 管理
       │       ├── /ProdMgmt/ChangeOrders  ─── 变更管理
       │       └── /ProdMgmt/WorkflowTasks ─── 工作流任务
       │
       ├── /Windchill/servlet/WindchillGW ─── Web Gateway
       │       └── 用于建立 Session Cookie + CSRF Token
       │
       └── WRS 核心库 (wrs-core.jar)
               │
               ├── ODataEntityProvider.xml  ─── 实体集注册
               ├── wt.properties             ─── CSRF / Session 配置
               └── Windchill Service Layer
                       └── MethodServer 业务逻辑
```

### OData 请求处理流程

```
客户端请求 (HTTP)
       │
       ▼
Tomcat 接收请求
       │
       ├── Basic Auth 验证 (Authorization: Basic xxx)
       │       └── 验证用户身份 → 获取 Session Cookie
       │
       ├── CSRF 校验 (POST/PATCH/DELETE)
       │       ├── X-CSRF-TOKEN Header (推荐)
       │       ├── X-Requested-With: XMLHttpRequest (备选)
       │       └── 可通过 wt.odata.csrf.disable=true 关闭（内网环境）
       │
       ├── OData Query Parser
       │       ├── $filter → WHERE 条件
       │       ├── $select → 字段筛选
       │       ├── $expand → JOIN 关联查询
       │       ├── $top/$skip → 分页控制
       │       └── $orderby → 排序
       │
       └── WRS Service Handler
               ├── 转为 Windchill API 调用
               ├── 执行 MethodServer 业务逻辑
               └── 返回 JSON/XML 响应
```

### 关键概念

| 概念 | 说明 |
|:-----|:------|
| **OData** | Open Data Protocol，基于 RESTful 的数据查询/操作协议 |
| **WRS** | Windchill REST Services，PTC 提供的 OData 实现组件 |
| **CSRF Token** | 跨站请求伪造保护令牌，写操作必须携带 |
| **Basic Auth** | 基础认证方式，base64 编码的用户名:密码 |
| **Session Cookie** | WindchillGW 会话 Cookie，用于维护认证状态 |
| **Entity Set** | OData 实体集，对应于 Windchill 中的业务对象（Part、Document 等） |
| **$metadata** | OData 服务元数据文档，描述所有可用实体和字段 |
| **三段式上传** | WRS 支持的大文件分阶段上传方式 |
| **SPR** | Software Problem Report，PTC 软件问题报告 |

### OData 常用查询参数

| 参数 | 示例 | 说明 |
|:-----|:------|:------|
| `$top` | `$top=10` | 限制返回记录数 |
| `$skip` | `$skip=20` | 跳过前 N 条记录（分页） |
| `$filter` | `$filter=startswith(Number,'MZ-')` | 筛选条件 |
| `$select` | `$select=Number,Name,Version` | 返回指定字段 |
| `$expand` | `$expand=Attributes` | 展开关联对象 |
| `$orderby` | `$orderby=Number desc` | 排序 |
| `$count` | `$count=true` | 返回总数 |
| `$inlinecount` | `$inlinecount=allpages` | 返回总数（OData v2） |

## 基础排查与配置检查

### 1. 检查 WRS 安装状态

```bash
# 检查 WRS 模块是否已安装（在 Windchill shell 中）
windchill shell --list-modules | grep -i "rest\|wrs\|odata"

# 检查 WRS JAR 包是否存在
ls $WINDCHILL_HOME/codebase/WEB-INF/lib/wrs-*.jar

# 检查 OData Servlet 配置
cat $WINDCHILL_HOME/codebase/WEB-INF/web.xml | grep -A 10 "odata"
```

### 2. 检查 OData 端点连通性

```bash
# 1) 访问 $metadata 验证 WRS 是否响应（最基本的连通性测试）
curl -u "wcadmin:wcadmin" "http://localhost:7380/Windchill/servlet/odata/\$metadata" -s | head -50

# 2) 查询物料列表（基本查询测试）
curl -u "wcadmin:wcadmin" \
  "http://localhost:7380/Windchill/servlet/odata/ProdMgmt/Parts?\$top=3" \
  -H "Accept: application/json" \
  | python -m json.tool

# 3) 检查 WindchillGW Session 建立（写操作前置）
curl -v -u "wcadmin:wcadmin" \
  "http://localhost:7380/Windchill/servlet/WindchillGW" \
  -c /tmp/wc_cookies.txt 2>&1 | grep -i "set-cookie\|HTTP/"
```

### 3. 检查 OData 实体集注册

```bash
# 查看 ODataEntityProvider.xml（已注册的实体集列表）
cat $WINDCHILL_HOME/codebase/WEB-INF/ODataEntityProvider.xml

# 检查特定实体集是否已注册
grep -i "Part\|Document\|BOM\|ChangeOrder" \
  $WINDCHILL_HOME/codebase/WEB-INF/ODataEntityProvider.xml
```

**实体集注册示例**:
```xml
<edmx:Edmx xmlns:edmx="http://schemas.microsoft.com/ado/2007/06/edmx">
  <edmx:DataServices>
    <Schema Namespace="ProdMgmt">
      <EntityType Name="Part">
        <Key><PropertyRef Name="ID"/></Key>
        <Property Name="ID" Type="Edm.String"/>
        <Property Name="Number" Type="Edm.String"/>
        <Property Name="Name" Type="Edm.String"/>
        <Property Name="Version" Type="Edm.String"/>
        <Property Name="DefaultUnit" Type="Edm.String"/>
      </EntityType>
      <EntityContainer>
        <EntitySet Name="Parts" EntityType="ProdMgmt.Part"/>
      </EntityContainer>
    </Schema>
  </edmx:DataServices>
</edmx:Edmx>
```

### 4. 检查 CSRF 配置

```bash
# 查看 CSRF 是否已禁用
xconfmanager -d wt.odata.csrf.disable
# 输出: wt.odata.csrf.disable = true 表示已关闭CSRF校验

# 查看 CSRF Token 配置
xconfmanager -d wt.odata.csrf.token.enable

# 查看 Session 超时配置
xconfmanager -d wt.odata.session.timeout
```

### 5. 检查 Tomcat 和 MethodServer 日志

```bash
# Tomcat 日志（OData 请求的 HTTP 层面日志）
tail -200 $WINDCHILL_HOME/logs/catalina.out | grep -i "odata\|/servlet/odata"

# MethodServer 日志（OData 的业务逻辑日志）
grep -i "odata\|OData\|WRS\|Exception\|ORA-\|NullPointer" \
  $WINDCHILL_HOME/logs/MethodServer.log | tail -100

# 检查是否有 OData 专用日志
ls $WINDCHILL_HOME/logs/odata* 2>/dev/null && \
  tail -100 $WINDCHILL_HOME/logs/odata*.log
```

### 6. 检查用户权限

```bash
# 确认用户有容器读取权限
# 通过 OData 查询 Windchill 用户信息
curl -u "wcadmin:wcadmin" \
  "http://localhost:7380/Windchill/servlet/odata/ProdMgmt/Parts?\$top=1"

# 如返回 403，则需检查用户权限配置：
# 在 Windchill UI: 站点 → 权限管理 → 查找用户 → 检查容器访问权限
```

## 常见问题排查

### Q1: OData 端点返回 403 或空结果

**现象**: OData API 返回 403 Forbidden 或查询结果为空

**原因**:
1. 用户权限不足（缺少容器 read 权限）
2. 实体集未在 `ODataEntityProvider.xml` 中注册
3. CSRF 校验未通过（POST 请求）
4. Tomcat 缓存未刷新

**排查步骤**:

```bash
# 1. 确认端点是否存在
curl -v -u "wcadmin:wcadmin" \
  "http://localhost:7380/Windchill/servlet/odata/ProdMgmt/Parts?\$top=1" 2>&1

# 2. 检查返回的 HTTP 状态码
# 401 = 认证失败 → 检查用户名密码
# 403 = 权限不足 → 检查用户权限
# 404 = 端点不存在 → 检查实体集注册

# 3. 测试 $metadata 端点（不依赖具体实体集）
curl -u "wcadmin:wcadmin" \
  "http://localhost:7380/Windchill/servlet/odata/\$metadata" -s | head -20
```

**解决方案**:

```bash
# 方案 A：为用户添加容器读取权限（Windchill UI 中操作）
# 站点 → 权限管理 → 容器 → 添加用户 → 授予 read 权限

# 方案 B：确认实体集注册后重启 Tomcat
cat $WINDCHILL_HOME/codebase/WEB-INF/ODataEntityProvider.xml | grep -i "Parts"
# 如果没有，添加实体集配置后重启：
windchill stop --tomcat-only && windchill start --tomcat-only

# 方案 C：清除缓存后重试
# 重启 Tomcat 使配置生效
```

---

### Q2: OData 查询返回 NullPointerException

**现象**: 使用参数别名（`@alias`）的复杂查询返回 500 和 NullPointerException

**原因**: SPR 15061941 — WRS 2.5.1 之前版本在复杂查询中使用 `@alias` 参数别名时存在空指针缺陷

**排查步骤**:

```bash
# 1. 查看错误日志中的堆栈信息
grep -A 20 "NullPointerException" $WINDCHILL_HOME/logs/MethodServer.log | tail -40

# 2. 确认 WRS 版本
curl -u "wcadmin:wcadmin" \
  "http://localhost:7380/Windchill/servlet/odata/\$metadata" -s | \
  grep -i "version\|Version" | head -5
```

**错误示例**:
```json
{
  "error": {
    "code": "500",
    "message": {
      "lang": "en",
      "value": "java.lang.NullPointerException"
    }
  }
}
```

**解决方案**:

1. **推荐**：避免使用 `@alias` 参数，改用直接参数传递：

```bash
# 错误写法（@alias 方式）：
curl -u "wcadmin:wcadmin" \
  "http://localhost:7380/Windchill/servlet/odata/ProdMgmt/Parts?\$filter=Number eq @pno&\$top=5&@pno='MZ-001'"

# 正确写法（直接参数）：
curl -u "wcadmin:wcadmin" \
  "http://localhost:7380/Windchill/servlet/odata/ProdMgmt/Parts?\$filter=Number eq 'MZ-001'&\$top=5"
```

2. **升级 WRS 到 2.5.1+**（如需继续使用 `@alias`）：
   - 通过 PTC Solution Installer 升级 WRS
   - 参考 [WRS 安装说明](./WRS安装说明.md)

---

### Q3: POST 创建物料返回 INVALID_NONCE / CSRF 错误

**现象**: 通过 POST 创建物料时返回 `INVALID_NONCE` 或 `CSRF token validation failed`

**原因**: Windchill 默认启用 CSRF 校验，POST/PATCH/DELETE 请求需要携带 CSRF Token

**排查步骤**:

```bash
# 1. 确认 CSRF 是否开启
xconfmanager -d wt.odata.csrf.disable
# 如果返回 null 或 false，说明 CSRF 校验已开启

# 2. 查看错误详情
curl -v -X POST -u "wcadmin:wcadmin" \
  "http://localhost:7380/Windchill/servlet/odata/ProdMgmt/Parts" \
  -H "Content-Type: application/json" \
  -H "Accept: application/json" \
  -d '{"Number":"TEST-001","Name":"测试物料","DefaultUnit":{"Value":"ea"}}' 2>&1
```

**解决方案**:

有四种方法可以解决 CSRF 问题（按推荐程度排序）：

**方法 A：使用 X-CSRF-TOKEN Header（推荐）**

```bash
curl -X POST -u "wcadmin:wcadmin" \
  "http://localhost:7380/Windchill/servlet/odata/ProdMgmt/Parts" \
  -H "Content-Type: application/json" \
  -H "Accept: application/json" \
  -H "X-CSRF-TOKEN: wcadmin" \
  -H "X-Requested-With: XMLHttpRequest" \
  -d '{"Number":"TEST-001","Name":"测试物料","DefaultUnit":{"Value":"ea"}}'
```

**方法 B：先通过 WindchillGW 建立 Session Cookie**

```bash
# 第一步：建立 Session
curl -u "wcadmin:wcadmin" \
  "http://localhost:7380/Windchill/servlet/WindchillGW" \
  -c /tmp/wc_cookies.txt -L

# 第二步：用 Session Cookie 发送 POST
curl -X POST -u "wcadmin:wcadmin" \
  -b /tmp/wc_cookies.txt \
  "http://localhost:7380/Windchill/servlet/odata/ProdMgmt/Parts" \
  -H "Content-Type: application/json" \
  -H "Accept: application/json" \
  -d '{"Number":"TEST-001","Name":"测试物料","DefaultUnit":{"Value":"ea"}}'
```

**方法 C：关闭 CSRF 校验（内网环境，谨慎操作）**

```bash
# 1. 在 site.xconf 中添加属性
echo '<Property name="wt.odata.csrf.disable" override="true" targetFile="codebase/wt.properties">true</Property>' >> $WINDCHILL_HOME/site.xconf

# 2. 同步配置
xconfmanager -p

# 3. 重启 Apache HTTP Server
# (Windows) httpd.exe -k restart
# (Linux)   apachectl restart
```

**方法 D：PowerShell 一次性脚本（方法 A + C 组合）**

```powershell
# 创建物料 - 方法 A + C 组合
$pair = "wcadmin:wcadmin"
$bytes = [System.Text.Encoding]::ASCII.GetBytes($pair)
$base64 = [System.Convert]::ToBase64String($bytes)

$headers = @{
    "Authorization" = "Basic $base64"
    "Accept" = "application/json"
    "X-CSRF-TOKEN" = "wcadmin"
    "X-Requested-With" = "XMLHttpRequest"
}

$body = @{
    Number = "API-TEST-$(Get-Date -Format 'yyyyMMddHHmmss')"
    Name = "通过API创建的测试物料"
    DefaultUnit = @{ Value = "ea" }
} | ConvertTo-Json -Depth 10

Invoke-RestMethod -Uri "http://localhost:7380/Windchill/servlet/odata/ProdMgmt/Parts" `
    -Method Post -Headers $headers -Body $body -ContentType "application/json"
```

---

### Q4: GetPartsList 返回空

**现象**: 调用 `GetPartsList` Action 返回空结果，但数据库中确实有物料

**原因**: `DefaultConfigSpecView` 首选项未设置或设置为空值，导致 WRS 无法确定使用哪个配置规格视图来查询物料列表

**排查步骤**:

```bash
# 1. 检查当前 DefaultConfigSpecView 设置
xconfmanager -s -d DefaultConfigSpecView

# 2. 通过 WRS 查询验证
curl -u "wcadmin:wcadmin" \
  "http://localhost:7380/Windchill/servlet/odata/ProdMgmt/Parts?\$top=5"
# 如果正常返回数据，则可能是 GetPartsList Action 特有的问题

# 3. 查看 MethodServer 日志中的相关错误
grep -i "ConfigSpec\|DefaultConfigSpecView\|GetPartsList" \
  $WINDCHILL_HOME/logs/MethodServer.log | tail -20
```

**解决方案**:

```bash
# 设置默认配置规格视图（推荐 "Latest" 或特定视图名称）
xconfmanager -s DefaultConfigSpecView=Latest

# 或在首选项管理中设置：
# 首选项 → 搜索 "DefaultConfigSpecView" → 设置为 "Latest"

# 设置后重启 MethodServer 使配置生效
windchill stop && windchill start
```

---

### Q5: 附件上传损坏（三段式上传问题）

**现象**: 通过 WRS 批量请求（Batch Request）上传的 MS Word/Excel 文档在下载后损坏

**原因**: SPR 15229992 — WRS 2.5.1 之前版本的批量请求（`$batch`）上传存在编码问题，导致二进制文件损坏

**排查步骤**:

```bash
# 1. 检查上传方式
# 确认请求是否为 Batch Request (POST /$batch)

# 2. 验证文件完整性
# 在 Windchill 中下载刚上传的文件，对比 MD5
md5sum original.docx
md5sum downloaded.docx
# 如果不一致，说明上传过程中数据损坏
```

**解决方案**:

使用 **三段式上传（Stage1→Stage2→Stage3）** 替代批量请求：

```bash
# 三段式上传步骤

# Stage 1: 创建文档容器（CreateDocuments Action）
curl -X POST -u "wcadmin:wcadmin" \
  "http://localhost:7380/Windchill/servlet/odata/ProdMgmt/CreateDocuments" \
  -H "Content-Type: application/json" \
  -H "X-CSRF-TOKEN: wcadmin" \
  -H "Accept: application/json" \
  -d '{
    "Name": "测试文档",
    "Number": "DOC-$(date +%Y%m%d%H%M%S)",
    "Files": []
  }'

# Stage 2: 上传文件内容（UploadFile Action）
curl -X POST -u "wcadmin:wcadmin" \
  "http://localhost:7380/Windchill/servlet/odata/ProdMgmt/UploadFile" \
  -H "X-CSRF-TOKEN: wcadmin" \
  -F "file=@/path/to/document.docx"

# Stage 3: 关联文件到文档（UpdateDocumentContent Action）
curl -X POST -u "wcadmin:wcadmin" \
  "http://localhost:7380/Windchill/servlet/odata/ProdMgmt/UpdateDocumentContent" \
  -H "Content-Type: application/json" \
  -H "X-CSRF-TOKEN: wcadmin" \
  -d '{
    "DocumentNumber": "DOC-20240624153000",
    "FileUploadId": "stage2_upload_id_here"
  }'
```

或升级 WRS 到 2.5.1+ 修复此 bug。

---

### Q6: MadeFromLink $count=false 返回 400 错误

**现象**: 查询 MadeFromLink 关联时使用 `$count=false` 参数返回 HTTP 400

**原因**: SPR 14500760 — WRS 2.5.1 之前版本中，`MadeFromLink` 实体的 `$count=false` 参数未正确处理

**排查步骤**:

```bash
# 复现问题
curl -v -u "wcadmin:wcadmin" \
  "http://localhost:7380/Windchill/servlet/odata/ProdMgmt/MadeFromLink?\$top=5&\$count=false" 2>&1

# 确认 WRS 版本
curl -u "wcadmin:wcadmin" \
  "http://localhost:7380/Windchill/servlet/odata/\$metadata" -s | \
  grep -i "version" | head -5
```

**解决方案**:

```bash
# 临时方案：移除 $count=false 参数
curl -u "wcadmin:wcadmin" \
  "http://localhost:7380/Windchill/servlet/odata/ProdMgmt/MadeFromLink?\$top=5"

# 根本方案：升级 WRS 到 2.5.1+
```

---

### Q7: OData 别属属性返回错误

**现象**: 查询物料的别名属性（Alias Attribute）时返回错误或空值

**原因**: SPR 14552377 — WRS 2.5.1 之前版本中，别名属性（如物料代码、旧料号等）的查询和返回存在缺陷

**排查步骤**:

```bash
# 1. 测试查询别名属性
curl -u "wcadmin:wcadmin" \
  "http://localhost:7380/Windchill/servlet/odata/ProdMgmt/Parts?\$top=5&\$select=Number,Name,AliasAttributes" \
  -H "Accept: application/json"

# 2. 对比直接通过 Windchill UI 查看的别名属性值
# 确认是查询问题还是数据问题
```

**解决方案**:

1. 升级 WRS 到 2.5.1+
2. 临时方案：通过 Windchill 标准 IBA 属性替代别名属性查询

---

### Q8: GetPartStructure 展开空替换件失败

**现象**: 调用 `GetPartStructure` 展开 BOM 结构时，遇到替换件（Alternate Part）为空的情况返回错误

**原因**: SPR 14535333 — WRS 2.5.1 之前版本中，当 BOM 节点的替换件列表为空时，`GetPartStructure` 处理逻辑存在缺陷

**排查步骤**:

```bash
# 1. 复现问题
curl -v -u "wcadmin:wcadmin" \
  "http://localhost:7380/Windchill/servlet/odata/ProdMgmt/GetPartStructure?PartNumber=MZ-BOM-001" 2>&1

# 2. 检查该物料的 BOM 是否有替换件
curl -u "wcadmin:wcadmin" \
  "http://localhost:7380/Windchill/servlet/odata/ProdMgmt/BOM?\$filter=PartNumber eq 'MZ-BOM-001'&\$expand=AlternateParts"

# 3. 查看错误日志
grep -i "GetPartStructure\|AlternatePart\|PartStructure" \
  $WINDCHILL_HOME/logs/MethodServer.log | tail -20
```

**解决方案**:

1. 升级 WRS 到 2.5.1+
2. 临时方案：避免对存在空替换件项的 BOM 使用 `GetPartStructure`，改用递归查询 `BOM` 实体集

---

### Q9: 双下游分支 Parts 查询失败

**现象**: 对具有两个下游分支的 BOM 结构进行 Parts 查询时失败

**原因**: SPR 14939788 — 当 BOM 中出现多分支结构（同一节点有两个父级引用）时，WRS 的 Parts 查询处理异常

**排查步骤**:

```sql
-- 在数据库中检查是否有双下游分支的 BOM 结构
SELECT p.number, p.name, COUNT(DISTINCT b.ida3b4reference) AS parent_count
FROM windchill.wtpart p
JOIN windchill.wtbomlineitem b ON p.ida3a6 = b.ida3b4master
GROUP BY p.number, p.name
HAVING COUNT(DISTINCT b.ida3b4reference) > 1;
```

**解决方案**:

1. 升级 WRS 到 2.5.1+
2. 临时方案：在查询时限制返回深度，避免递归到重复节点：
```bash
# 使用 $top 限制结果集大小
curl -u "wcadmin:wcadmin" \
  "http://localhost:7380/Windchill/servlet/odata/ProdMgmt/Parts?\$filter=contains(Number,'MZ-')&\$top=50&\$expand=Uses"
```

---

### Q10: WRS 版本不兼容导致异常

**现象**: 升级 Windchill 后，OData API 出现各种异常（查询失败、返回格式错误等）

**原因**: WRS 版本与 Windchill 版本不兼容，需匹配对应的主版本

**版本兼容对照表**:

| Windchill 版本 | 对应 WRS 版本 | 状态 |
|:---------------|:--------------|:------|
| Windchill 11.0 | WRS 1.x | 已停止维护 |
| Windchill 11.1 | WRS 2.0.x | 有限支持 |
| Windchill 12.0 | WRS 2.1.x - 2.2.x | 有限支持 |
| Windchill 12.1 | WRS 2.5.x | 当前版本 |
| Windchill 13.0 | WRS 3.0.x | 最新版本 |

**排查步骤**:

```bash
# 1. 查看当前 Windchill 版本
cat $WINDCHILL_HOME/codebase/wt.properties | grep "wt.version"

# 2. 查看 WRS 版本
ls $WINDCHILL_HOME/codebase/WEB-INF/lib/wrs-*.jar | head -1

# 3. 检查 Tomcat 日志中的版本不兼容警告
grep -i "incompatible\|version\|upgrade" $WINDCHILL_HOME/logs/catalina.out | tail -20
```

**解决方案**:

```bash
# 升级 WRS 到与 Windchill 匹配的版本
# 从 PTC 官网下载对应版本的 WRS 安装包
# 通过 PTC Solution Installer 执行升级

# 升级后验证
curl -u "wcadmin:wcadmin" \
  "http://localhost:7380/Windchill/servlet/odata/\$metadata" -s | head -5
```

---

### Q11: OData 查询性能慢

**现象**: OData 查询响应缓慢，大量数据查询超时

**原因**:
1. 未使用 `$select` 返回所有字段
2. 未使用 `$top`/`$skip` 分页
3. 深层 `$expand` 导致过多 JOIN 操作
4. 数据库查询未走索引

**排查步骤**:

```bash
# 1. 分析慢查询
# 记录查询时长
time curl -u "wcadmin:wcadmin" \
  "http://localhost:7380/Windchill/servlet/odata/ProdMgmt/Parts?\$top=100"

# 2. 检查 MethodServer 日志中的慢查询警告
grep -i "slow\|timeout\|long query" $WINDCHILL_HOME/logs/MethodServer.log | tail -20
```

**解决方案**:

```bash
# 1. 使用 $select 限制返回字段（避免返回所有 IBA 属性）
curl -u "wcadmin:wcadmin" \
  "http://localhost:7380/Windchill/servlet/odata/ProdMgmt/Parts?\$top=20&\$select=Number,Name,Version,State"

# 2. 使用 $top/$skip 实现分页
curl -u "wcadmin:wcadmin" \
  "http://localhost:7380/Windchill/servlet/odata/ProdMgmt/Parts?\$top=50&\$skip=0"

# 3. 避免深层 $expand
# 错误（展开两层以上）：
curl "http://.../Parts?\$expand=Uses(\$expand=Uses(\$expand=Uses))"

# 正确（只展开一层，其余通过后续请求获取）：
curl "http://.../Parts?\$top=10&\$expand=Uses"

# 4. 使用服务器端分页（WRS 自动处理）
# 在响应中查找 odata.nextLink，继续获取下一页
```

**性能优化最佳实践**:

| 操作 | 建议 |
|:-----|:------|
| 字段选择 | 始终使用 `$select` 指定所需字段 |
| 分页 | 始终使用 `$top`（建议 ≤ 200） |
| $expand | 最多展开一层，避免递归展开 |
| $filter | 优先使用 `startswith()` 而非 `contains()`（走索引） |
| 排序 | 避免在未索引字段上使用 `$orderby` |
| 批量操作 | 使用 `$batch` 合并多个请求 |

---

### Q12: includeHiddenFilter 不生效

**现象**: 设置 `includeHiddenFilter=true` 后，未生效，隐藏对象仍然被过滤

**原因**: SPR 14324775 — WRS 2.5.1 之前版本中 `includeHiddenFilter` 参数存在缺陷

**排查步骤**:

```bash
# 测试 includeHiddenFilter 参数
curl -v -u "wcadmin:wcadmin" \
  "http://localhost:7380/Windchill/servlet/odata/ProdMgmt/Parts?\$top=10&includeHiddenFilter=true" 2>&1

# 对比不含该参数的结果
curl -u "wcadmin:wcadmin" \
  "http://localhost:7380/Windchill/servlet/odata/ProdMgmt/Parts?\$top=10"
```

**解决方案**:

1. 升级 WRS 到 2.5.1+
2. 临时方案：通过 Windchill 管理界面先取消隐藏对象，再执行查询

---

### Q13: ThingWorx 中看不到 OData 端点

**现象**: ThingWorx Composer 中无法发现或显示 OData 端点

**原因**:
1. ThingWorx OData Connection 配置中 URL 不正确
2. ThingWorx 缓存未刷新
3. 网络防火墙限制

**排查步骤**:

```bash
# 1. 确认 OData 端点在浏览器中可正常访问
# 在 ThingWorx 服务器上测试
curl -u "wcadmin:wcadmin" \
  "http://<windchill-host>:7380/Windchill/servlet/odata/\$metadata" -s | head -20

# 2. 检查 ThingWorx OData Connection 配置
# ThingWorx Composer → 集成 → ODataConnection → 检查 Base URL
# 确保 URL 格式: http://host:7380/Windchill/servlet/odata/ProdMgmt

# 3. 在 ThingWorx 中刷新 OData 服务
# ThingWorx Composer → ODataConnection → Refresh/Discover Endpoints
```

**解决方案**:

1. 确认 ThingWorx 服务器能访问 Windchill 的 7380 端口
2. 在 ThingWorx 的 OData Connection 中更新 Base URL
3. 重启 ThingWorx 服务器（如缓存问题无法解决）

---

### Q14: OData 批量操作（$batch）失败

**现象**: 使用 `$batch` 批量请求时部分或全部操作失败

**原因**:
1. 批量请求 Content-Type 格式错误
2. 批量请求中的变更集（ChangeSet）未正确分隔
3. CSRF Token 在批量请求中传递不正确

**排查步骤**:

```bash
# 1. 检查批量请求格式
# 正确的 Content-Type:
# Content-Type: multipart/mixed; boundary=batch_123

# 2. 查看错误响应详情
curl -v -X POST -u "wcadmin:wcadmin" \
  "http://localhost:7380/Windchill/servlet/odata/\$batch" \
  -H "Content-Type: multipart/mixed; boundary=batch_001" \
  -H "X-CSRF-TOKEN: wcadmin" \
  --data-binary @batch_request.txt 2>&1
```

**解决方案**:

```bash
# 确保批量请求的格式正确
# 1) ChangeSet 中每个操作独立
# 2) Content-Type 包含正确的 boundary
# 3) CSRF Token 在父请求级别携带
# 4) 避免在 ChangeSet 中包含同名 Content-ID

# 示例正确格式:
--batch_001
Content-Type: multipart/mixed; boundary=changeset_001

--changeset_001
Content-Type: application/http
Content-Transfer-Encoding: binary

POST Parts HTTP/1.1
Content-Type: application/json

{"Number":"TEST-001","Name":"测试物料"}
--changeset_001--
--batch_001--
```

---

### Q15: OData 端点完全无响应（Tomcat 宕机）

**现象**: 所有 OData 请求超时，`$metadata` 也无法访问

**原因**:
1. Tomcat 进程崩溃或未启动
2. Tomcat 端口被占用
3. MethodServer 未启动导致 OData 业务逻辑无法执行
4. OutOfMemoryError 导致 JVM 崩溃

**排查步骤**:

```bash
# 1. 检查 Tomcat 进程
ps aux | grep -i "tomcat\|catalina\|bootstrap"
# Windows:
tasklist | grep  # [Windows: findstr] java

# 2. 检查端口监听
ss -tlnp  # [Windows: netstat -an] | grep 7380
# Windows:
ss -tlnp  # [Windows: netstat -an]o | grep  # [Windows: findstr] :7380

# 3. 检查 Tomcat 启动日志
tail -100 $WINDCHILL_HOME/logs/catalina.out | grep -i "error\|exception\|outofmemory"

# 4. 检查 MethodServer 状态
windchill status

# 5. 尝试启动/重启
windchill stop && windchill start
# 或单独重启 Tomcat:
windchill stop --tomcat-only && windchill start --tomcat-only
```

**解决方案**:

```bash
# 1. 如果端口被占用，找到占用进程并终止
lsof -i :7380
kill -9 <PID>

# 2. 如果 OOM，增加 JVM 堆内存配置
# 编辑 wt.properties 或 setEnv 文件中的 CATALINA_OPTS
# 增加 -Xmx 值，如 -Xmx4096m

# 3. 重启 Windchill
windchill stop -force
windchill start

# 4. 验证恢复
curl -u "wcadmin:wcadmin" \
  "http://localhost:7380/Windchill/servlet/odata/\$metadata" -s | head -20
```

## 数据库排查语句汇总

### 1. 查看 Windchill 中的物料数据

```sql
-- 查看物料基本数据
SELECT p.ida3a6, p.number, p.name, p.version,
       p.state, p.modifytimestamp
FROM windchill.wtpart p
WHERE p.number LIKE 'MZ-%'
ORDER BY p.number
WHERE ROWNUM <= 20;

-- 查看特定物料的详细信息
SELECT p.number, p.name, p.version, p.state,
       ia.name AS attr_name, ia.value AS attr_value
FROM windchill.wtpart p
LEFT JOIN windchill.wtibadata ia ON p.ida3a6 = ia.ida3b5reference
WHERE p.number = 'MZ-001'
ORDER BY ia.name;

-- 查看物料版本历史
SELECT p.number, p.name, p.version, p.state,
       p.iteration, p.modifytimestamp
FROM windchill.wtpart p
WHERE p.number = 'MZ-001'
ORDER BY p.iteration DESC;
```

### 2. 查看 OData 相关的配置数据

```sql
-- 查看 DefaultConfigSpecView 首选项值
SELECT pref_name, pref_value
FROM windchill.preferences
WHERE pref_name LIKE '%ConfigSpec%';

-- 查看用户权限（容器访问权限）
SELECT p.name AS principal_name,
       p.type AS principal_type,
       a.name AS container_name,
       p2.name AS permission_name
FROM windchill.principal p
JOIN windchill.accesspermission ap ON p.ida3a6 = ap.principal_id
JOIN windchill.permissionqueueitem pqi ON ap.permission_queue_item_id = pqi.ida3a6
JOIN windchill.permission p2 ON pqi.permission_id = p2.ida3a6
JOIN windchill.wtcontainer a ON ap.container_id = a.ida3a6
WHERE p.name = 'wcadmin';
```

### 3. 查看 BOM 结构（OData GetPartStructure 对应）

```sql
-- 查看 BOM 结构
SELECT p.number AS parent_number, p.name AS parent_name,
       c.number AS component_number, c.name AS component_name,
       b.sequence_number, b.quantity, b.quantity_amt
FROM windchill.wtpart p
JOIN windchill.wtbomlineitem b ON p.ida3a6 = b.ida3b4reference
JOIN windchill.wtpart c ON b.ida3b4master = c.ida3a6
WHERE p.number = 'MZ-BOM-001'
ORDER BY b.sequence_number;

-- 查看 BOM 递归结构（多层展开）
WITH BOM_TREE (parent_id, component_id, level, part_number) AS (
  SELECT b.ida3b4reference, b.ida3b4master, 1, c.number
  FROM windchill.wtbomlineitem b
  JOIN windchill.wtpart c ON b.ida3b4master = c.ida3a6
  WHERE b.ida3b4reference = (SELECT ida3a6 FROM windchill.wtpart WHERE number = 'MZ-BOM-001')
  UNION ALL
  SELECT b.ida3b4reference, b.ida3b4master, bt.level + 1, c.number
  FROM windchill.wtbomlineitem b
  JOIN windchill.wtpart c ON b.ida3b4master = c.ida3a6
  JOIN BOM_TREE bt ON b.ida3b4reference = bt.component_id
  WHERE bt.level < 10
)
SELECT level, part_number FROM BOM_TREE
ORDER BY level;
```

### 4. 查看 MethodServer 连接状态（OData 后台）

```sql
-- 查看 MethodServer 当前会话
SELECT sid, serial#, username, program, machine, status
FROM v$session
WHERE username = 'WINDCHILL'
ORDER BY sid;

-- 查看慢查询（运行超过 5 秒的 SQL）
SELECT sid, serial#, username, sql_id,
       ROUND(elapsed_seconds) AS elapsed_sec,
       sql_text
FROM v$session s
JOIN v$sql sq ON s.sql_id = sq.sql_id
WHERE s.username = 'WINDCHILL'
  AND s.status = 'ACTIVE'
  AND s.elapsed_seconds > 5
ORDER BY s.elapsed_seconds DESC;
```

### 5. 查看 WRS Session 信息

```sql
-- 查看 OData Session（Oracle）
SELECT sid, serial#, username, machine, program,
       logon_time, status
FROM v$session
WHERE program LIKE '%odata%'
   OR program LIKE '%OData%'
   OR username = 'WINDCHILL'
ORDER BY logon_time DESC;

-- 查看 Session 计数
SELECT COUNT(*) AS odata_sessions,
       MIN(logon_time) AS oldest_session,
       MAX(logon_time) AS newest_session
FROM v$session
WHERE program LIKE '%odata%'
   OR program LIKE '%OData%';
```

## 验证检查清单

### 基础连通性检查

- [ ] `$metadata` 端点可访问（`http://host:7380/Windchill/servlet/odata/$metadata` 返回 XML）
- [ ] OData 查询可正常返回数据（`curl -u "wcadmin:wcadmin" "http://host:7380/Windchill/servlet/odata/ProdMgmt/Parts?$top=5"`）
- [ ] WindchillGW Session 可建立（`curl -v -u "wcadmin:wcadmin" "http://host:7380/Windchill/servlet/WindchillGW"` 返回 Set-Cookie）
- [ ] Tomcat 日志中无 ERROR/Exception 级别的 OData 错误
- [ ] MethodServer 日志中无 WRS/OData 相关异常

### CSRF 和写操作检查

- [ ] POST 创建物料可正常工作（CSRF Token 验证通过）
- [ ] 文件上传（三段式上传）可正常工作
- [ ] 批量请求（`$batch`）可正常处理
- [ ] 使用 Session Cookie 方式的写操作验证通过

### 查询功能检查

- [ ] `$filter` 查询（精确匹配和模糊搜索）正常
- [ ] `$select` 字段筛选正常
- [ ] `$expand` 关联展开正常（至少一层）
- [ ] `$top`/`$skip` 分页正常
- [ ] `$orderby` 排序正常
- [ ] `GetPartsList` Action 返回正常
- [ ] `GetPartStructure` 展开 BOM 正常

### 性能检查

- [ ] 带 `$select` 的查询响应时间 < 1s（100 条以内）
- [ ] 多层 BOM 展开查询不超时
- [ ] 并发 10 个查询不出现错误

### 集成检查

- [ ] ThingWorx OData Connection 可发现端点
- [ ] KnowAgent 的 WindchillODataClient 连接测试通过
- [ ] 第三方系统可通过 OData 正常查询/操作数据

### 命令行验证

```bash
# 连通性综合测试
echo "=== 1. $metadata ==="
curl -s -o /dev/null -w "HTTP %{http_code}" \
  -u "wcadmin:wcadmin" \
  "http://localhost:7380/Windchill/servlet/odata/\$metadata"
echo ""

echo "=== 2. Query Parts ==="
curl -s -u "wcadmin:wcadmin" \
  "http://localhost:7380/Windchill/servlet/odata/ProdMgmt/Parts?\$top=3" \
  -H "Accept: application/json" | python -c "import sys,json; d=json.load(sys.stdin); print(f'Total: {len(d.get(\"value\",[]))} parts')"

echo "=== 3. CSRF Test ==="
curl -s -X POST -o /dev/null -w "HTTP %{http_code}" \
  -u "wcadmin:wcadmin" \
  "http://localhost:7380/Windchill/servlet/odata/ProdMgmt/Parts" \
  -H "Content-Type: application/json" \
  -H "X-CSRF-TOKEN: wcadmin" \
  -H "Accept: application/json" \
  -d '{"Number":"API-TEST-VALIDATION-001","Name":"验证测试","DefaultUnit":{"Value":"ea"}}'
echo ""
```

```sql
-- SQL 验证
SELECT 'OData Sessions' AS check_name, COUNT(*) AS value FROM v$session WHERE program LIKE '%odata%'
UNION ALL
SELECT 'Active Parts' AS check_name, COUNT(*) AS value FROM windchill.wtpart WHERE number LIKE 'API-TEST-%';
```

## knowagent 工具对应

### 可用工具

| knowagent 工具 | 功能 | 对应排查场景 |
|:---------------|:-----|:-------------|
| `windchill_server_status()` | 查看 Windchill 整体状态 | Q15（Tomcat/MethodServer 宕机） |
| `windchill_odata_test()` | 测试 OData 端点连通性 | Q1（端点不可见） |
| `windchill_odata_query(entity, filter, top)` | 执行 OData 查询 | Q2、Q4（查询结果异常） |
| `windchill_odata_create(object_type, data)` | 通过 OData 创建对象 | Q3（CSRF 错误） |
| `windchill_odata_upload(file_path, doc_prefix)` | 三段式上传文件 | Q5（上传损坏） |
| `windchill_odata_bom_structure(part_number)` | 查询 BOM 结构 | Q8、Q9（BOM 展开异常） |
| `windchill_database_query(sql)` | 执行数据库查询 | 所有 SQL 排查场景 |
| `windchill_log_search(keyword, log_type, lines)` | 搜索日志文件 | 通用查日志 |
| `windchill_config_read(key)` | 读取 Windchill 配置属性 | Q4（DefaultConfigSpecView） |
| `windchill_config_set(key, value)` | 设置 Windchill 配置属性 | Q3（CSRF 禁用）、Q4（视图设置） |
| `windchill_server_restart(component)` | 重启 Windchill 组件 | Q15（系统重启） |

### knowagent 使用示例

```python
# === 常见 OData 排查场景 ===

# 场景1：快速诊断 OData 端点状态
windchill_server_status()              # 检查整体状态
windchill_odata_test()                 # 测试 OData 连通性
windchill_log_search(
    keyword="OData|odata|Exception",
    log_type="MethodServer",
    lines=50
)

# 场景2：查询物料数据
parts = windchill_odata_query(
    entity="Parts",
    filter="startswith(Number, 'MZ-')",
    top=20
)

# 场景3：创建测试物料（验证 CSRF）
result = windchill_odata_create(
    object_type="Part",
    data={
        "Number": "API-TEST-20240624-001",
        "Name": "OData 测试物料",
        "DefaultUnit": {"Value": "ea"}
    }
)

# 场景4：查看 DefaultConfigSpecView 配置
config_view = windchill_config_read(key="DefaultConfigSpecView")

# 场景5：设置默认视图并重启
windchill_config_set(key="DefaultConfigSpecView", value="Latest")
windchill_server_restart(component="all")

# 场景6：检查 BOM 结构
bom = windchill_odata_bom_structure(part_number="MZ-BOM-001")

# 场景7：排查数据库级别的问题
sql_result = windchill_database_query(
    "SELECT status, COUNT(*) AS count "
    "FROM v$session WHERE program LIKE '%odata%' "
    "GROUP BY status"
)

# 综合排查命令
# "检查 OData 是否正常工作"
windchill_server_status()
windchill_odata_test()
windchill_database_query(
    "SELECT COUNT(*) AS session_count FROM v$session WHERE username = 'WINDCHILL'"
)
```

## 最佳实践与注意事项

| 注意点 | 说明 |
|:-------|:------|
| **始终使用 `$select`** | 返回所有字段会增加网络负载和响应时间 |
| **分页查询必备 `$top`** | 不加 `$top` 可能导致返回大量数据，占用服务器和网络资源 |
| **避免深层 `$expand`** | 多层展开会导致数据库产生大量 JOIN，建议最多展开一层，其余通过逐层查询获取 |
| **CSRF 安全配置** | 生产环境不建议关闭 CSRF 校验；内网开发环境可临时关闭以简化测试 |
| **Session Cookie 管理** | 多次操作尽量复用同一个 Session Cookie，避免频繁认证 |
| **WRS 版本升级策略** | 升级 Windchill 时应同步升级 WRS；升级前查阅版本兼容性矩阵 |
| **日志级别控制** | 生产环境使用 INFO/WARN 级别；排查问题时临时启用 DEBUG。定位后恢复 |
| **`$filter` 性能** | 优先使用 `startswith()`（走索引）而非 `contains()`（全表扫描） |
| **超时设置** | 大数据量查询建议设置客户端超时 ≥ 30s；MethodServer 超时 ≥ 60s |
| **Special Characters in URL** | 查询参数中的特殊字符需 URL 编码（如 `$` 本身、空格、中文等） |
| **测试先验证** | 在批量操作前，先用一个测试物料验证 OData 接口是否正常 |
| **三段式上传** | 上传文件优先使用三段式上传，而非批量请求（避免二进制文件损坏） |
| **API 限流** | 高频调用建议加入请求间隔（如 500ms），避免对 MethodServer 造成压力 |
| **监控告警** | 建议配置 OData 端点健康检查（`$metadata` 返回值状态码），异常时自动告警 |

### 安全注意事项

- **禁用 CSRF 的风险**: 禁用后将允许任意网站通过用户浏览器向 Windchill 发送写请求。仅在完全隔离的内网环境使用
- **Basic Auth 安全**: 生产环境建议使用 HTTPS，避免认证信息明文传输
- **权限最小化**: OData 账号建议使用仅具有必要权限的专用账号，而非 wcadmin
- **审计日志**: 记录所有通过 OData API 进行的写操作，便于追溯问题

### 常用 OData URL 速查表

| 用途 | URL |
|:-----|:----|
| 服务元数据 | `/Windchill/servlet/odata/$metadata` |
| 查询物料 | `/Windchill/servlet/odata/ProdMgmt/Parts` |
| 查询文档 | `/Windchill/servlet/odata/ProdMgmt/Documents` |
| 查询BOM | `/Windchill/servlet/odata/ProdMgmt/BOM` |
| 创建物料 | `POST /Windchill/servlet/odata/ProdMgmt/Parts` |
| 创建文档 | `POST /Windchill/servlet/odata/ProdMgmt/Documents` |
| 批量操作 | `POST /Windchill/servlet/odata/$batch` |
| 建立 Session | `GET /Windchill/servlet/WindchillGW` |

## 参考资料

- [WRS 2.5 Help Center](https://support.ptc.com/help/windchill_rest_services/r2.5/en/windchill_rest_services.html)
- [Windchill REST Services SPR Fixes](https://support.ptc.com/help/windchill/plus/r12.1.2.0/it/Windchill_Help_Center/WCRESTFramework/wccg_restapiaccess_SPRs_fixed_2_5_1.html)
- [OData Protocol v4 Specification](https://docs.oasis-open.org/odata/odata/v4.01/odata-v4.01-part1-protocol.html)
- [PTC WRS Installation Guide (PSI)](https://support.ptc.com/help/windchill_rest_services/r2.5/en/

### SPR 修复汇总

以下 SPR 在 WRS 2.5.1 中修复:

| SPR | 问题 | 本文对应章节 |
|:----|:-----|:------------|
| 14324775 | `includeHiddenFilter` 不生效 | Q12 |
| 14500760 | `MadeFromLink $count=false` 返回 400 | Q6 |
| 14552377 | 别名属性返回错误 | Q7 |
| 14535333 | `GetPartStructure` 展开空替换件 | Q8 |
| 14939788 | 双下游分支 Parts 查询失败 | Q9 |
| 15061941 | 参数别名 `@alias` NPE | Q2 |
| 15229992 | 批量请求 Word 上传损坏 | Q5 |

### 相关文档

- [WRS 安装说明](./WRS安装说明.md)
- [Windchill BOM 排查指南](./Windchill-BOM排查指南.md)
- [Windchill ThingWorx 集成指南](./Windchill-ThingWorx集成指南.md)
- [Windchill ERP 集成排查指南](./Windchill-ERP集成排查指南.md)
- [Windchill 系统安装指南](./Windchill-系统安装指南.md)
- [Windchill 系统性能优化指南](./Windchill-系统性能优化指南.md)
