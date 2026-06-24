# Windchill 创建物料（部件）操作手册

> 适用版本：Windchill PDMLink 11.x / 12.x
> 文档版本：v2.0

---

## 概述

本文档覆盖 **4 种创建物料的方式**，适用于不同场景：

| 方式 | 适用场景 | 效率 |
|:-----|:---------|:-----|
| **Web UI 手工创建** | 单件创建、原型设计 | 低（1 件/2-3 分钟）|
| **Excel 批量导入** | 批量创建标准件/通用件 | 高（百件/分钟）|
| **knowagent 聊天创建** | 快速创建、运维场景 | 中（1 件/30 秒）|
| **OData API 编程创建** | 系统集成、ERP 对接 | 高（千件/分钟）|

---

## 前置条件

- [ ] 拥有 Windchill 系统登录账号
- [ ] 拥有"部件创建"权限（WTUser 角色以上）
- [ ] 了解企业物料编码规则（手动编码 or 自动编码）
- [ ] 如使用批量导入：准备好符合模板的 Excel 文件
- [ ] 如需 knowagent 创建：确认 knowagent 已连接到 Windchill OData

---

## 方式一：Web UI 手工创建

### 步骤 1：登录 Windchill 系统

1. 打开浏览器，访问 Windchill 系统地址（如 `http://plm.company.com/Windchill`）
2. 输入用户名和密码，点击"登录"
3. 进入主界面后，确认左上角显示的产品库（Product）正确

### 步骤 2：进入部件管理模块

1. 在导航栏中点击 **"部件"（Parts）** 标签
2. 在左侧文件夹树中，选择目标文件夹
3. 右侧列表显示该文件夹下已有的部件列表

### 步骤 3：新建部件

1. 点击列表上方的 **"新建" → "部件"（New → Part）** 按钮
2. 在弹出的新建对话框中填写以下字段：

| 字段 | 必填 | 说明 |
|------|------|------|
| 编号（Number） | 是 | 按企业编码规则填写，或留空系统自动生成 |
| 名称（Name） | 是 | 填写物料标准名称，如 "M8×30螺栓" |
| 类型（Type） | 是 | 选择：自制件/外购件/标准件 等 |
| 单位（Unit） | 是 | 默认 "件"（EA）|
| 版本（Version） | 否 | 默认自动生成 |

### 步骤 4：填写部件属性

1. 点击 **"确定"** 后，进入部件详情编辑页面
2. 切换到 **"详细信息"（Details）** 标签页
3. 填写以下属性（按企业规范）：

**基础信息：**
- 默认单位：EA（件）
- 来源：自制/外购
- 状态：在制/已发布

**组织信息：**
- 创建者：自动获取当前登录用户
- 组织：按实际选择

**分类属性（如有配置）：**
- 物料组：按分类选择
- 重量：填写净重
- 材料：填写材料牌号

### 步骤 5：保存并完成

1. 点击 **"完成"（Finish）** 按钮
2. 系统提示"部件创建成功"
3. 系统自动生成物料编号（如未手动填写）
4. 新部件出现在部件列表中

---

## 方式二：Excel 批量导入

### 准备导入模板

```csv
Number,Name,Type,Unit,DefaultUnit,Source,Organization Name
MB-001,M8×30螺栓,标准件,EA,EA,外购,产品部
MB-002,M10×40螺栓,标准件,EA,EA,外购,产品部
ZL-001,减速器箱体,自制件,EA,EA,自制,产品部
```

### 导入步骤

1. 进入 **"部件"（Parts）** 模块
2. 点击 **"导入"（Import）** → **"从文件导入"（Import from File）**
3. 选择 CSV 或 Excel 文件
4. 配置字段映射关系
5. 点击 **"导入"** 开始批量创建
6. 查看导入结果报告

---

## 方式三：使用 knowagent 创建（推荐）

### 自然语言创建

在 knowagent 聊天中直接说：

```text
# 简单创建
"在 Windchill 中创建一个名为 M8×30螺栓 的零件"

# 带参数的创建
"创建一个标准件，编号 MB-001，名称 M8×30螺栓，材料 45号钢"

# 批量创建
"批量创建 10 个标准件，编号从 MB-001 到 MB-010"
```

### 手动调用工具

```bash
# 创建单个零件
windchill_create_part(
  name="M8×30螺栓",
  number="MB-001"
)

# 创建文档（适用于图纸/技术文件）
windchill_create_document(
  name="技术规范说明书",
  title="技术规范说明书 V1.0",
  description="产品技术规范文档"
)

# 批量创建文档
windchill_create_documents_batch(
  docs=[
    {"name": "文档A", "title": "文档A V1.0"},
    {"name": "文档B", "title": "文档B V1.0"}
  ]
)
```

---

## 方式四：OData API 编程创建

### 使用 cURL

```bash
curl -u wcadmin:wcadmin \
  -X POST "http://plm.company.com:7380/Windchill/odata/v3/ProdMgmt/CreateParts" \
  -H "Content-Type: application/json" \
  -d '{
    "Name": "M8×30螺栓",
    "Number": "MB-001",
    "Unit": "EA",
    "Source": "buy"
  }'
```

### 使用 Python

```python
import requests
from requests.auth import HTTPBasicAuth

url = "http://plm.company.com:7380/Windchill/odata/v3/ProdMgmt/CreateParts"
auth = HTTPBasicAuth("wcadmin", "wcadmin")

# 获取 CSRF Token
csfr_resp = requests.get(
  url.replace("CreateParts", "Parts") + "?$top=1",
  auth=auth
)
csrf_nonce = csfr_resp.headers.get("CSRF_NONCE", "")

# 创建零件
resp = requests.post(
  url,
  auth=auth,
  headers={
    "Content-Type": "application/json",
    "CSRF_NONCE": csrf_nonce,
    "Accept": "application/json"
  },
  json={
    "Name": "M8×30螺栓",
    "Number": "MB-001",
    "Unit": "EA"
  }
)

print(resp.json())
```

---

## 数据库操作

### 查询已创建的物料

```sql
-- 查询最近创建的物料
SELECT * FROM wnc12.wtpart
ORDER BY CREATETIMESTAMP DESC
WHERE ROWNUM <= 10;

-- 按编号查询物料是否存在
SELECT COUNT(*) FROM wnc12.wtpart
WHERE wtpartnumber IN ('MB-001', 'MB-002', 'MB-003');

-- 按创建时间统计
SELECT TRUNC(createtimestamp) AS create_day, COUNT(*) AS count
FROM wnc12.wtpart
WHERE createtimestamp >= SYSDATE - 30
GROUP BY TRUNC(createtimestamp)
ORDER BY create_day DESC;
```

### 批量查询（用于验证批量导入结果）

```bash
# knowagent 验证
windchill_query_by_number(number="MB-001")
windchill_query_by_number(number="MB-002")

# 列出最新创建的 10 个零件
windchill_list_parts(max_results=10)
```

---

## 验证检查清单

创建完成后，执行以下验证：

- [ ] 新物料在 Windchill Web UI 的部件列表中可见
- [ ] 物料编号、名称、类型正确
- [ ] 通过 knowagent 查询返回正常：
  ```bash
  windchill_query_by_number(number="新物料编号")
  ```
- [ ] OData API 查询正常：
  ```bash
  curl -u wcadmin:wcadmin "http://plm:7380/Windchill/odata/v3/ProdMgmt/Parts?\$filter=Number eq '新物料编号'"
  ```
- [ ] 分类属性（如有配置）正确显示
- [ ] 物料状态正确（在制/已发布）
- [ ] 批量导入的物料数量一致

---

## 常见问题

### Q1：无法创建部件，按钮灰色？

可能原因：
- 当前用户没有部件创建权限 → 联系管理员赋权
- 当前文件夹不允许创建 → 切换有权限的文件夹
- 产品库处于只读状态 → 联系管理员

### Q2：物料编号能自动生成吗？

取决于系统配置。如果开启了自动编码（Auto Numbering），留空编号字段即可自动生成。如需手动编码，请参考《物料编码规则》。

检查自动编码配置：
```bash
# 查看自动编码首选项
windchill_set_preference(name="AutoNumberingEnabled", value="")
# 或在数据库中查询
sqlplus -S WNC12/密码@ORCL
SELECT preferencevalue FROM wnc12.wtpreference
WHERE preferencename LIKE '%AutoNumber%';
```

### Q3：创建后如何修改？

进入部件详情页 → 点击 **"编辑"（Edit）** → 修改属性 → **"保存"（Save）**。注意：已发布的部件部分属性（如编号、类型）不可修改。

通过 OData：
```bash
windchill_update_part(number="MB-001", field="材料", value="45号钢")
windchill_update_part(number="MB-001", field="Name", value="M8×30螺栓-改")
```

### Q4：审批流程是什么？

新创建的部件默认状态为 **"在制"（INWORK）**。如需发布需发起 **"变更请求"（Change Request）**，经过审批流程后状态变为 **"已发布"（RELEASED）**。

### Q5：批创建失败如何排查？

```sql
-- 检查是否存在重复编号
SELECT wtpartnumber FROM wnc12.wtpart
WHERE wtpartnumber IN ('MB-001', 'MB-002');
-- 如有重复，需要先修订或使用不同编号

-- 检查数据库是否有异常
SELECT COUNT(*) FROM wnc12.wtpart
ORDER BY createtimestamp DESC;
```

### Q6：OData 创建物料时返回 403？

- 检查 CSRF_NONCE 是否正确获取
- 检查 wcadmin 用户权限是否包含"部件创建"
- 检查 WRS 版本是否支持 CreateParts Action

### Q7：knowagent 报 "零件已存在"？

Windchill 不允许创建相同编号的物料。需要：
1. 使用不同编号重新创建
2. 或先修订现有物料（`windchill_revise_part(number="MB-001")`）

---

## 最佳实践

| 场景 | 推荐方式 | 原因 |
|:-----|:---------|:-----|
| 创建 1-5 个物料 | Web UI | 操作直观，便于属性填写 |
| 创建 5-50 个物料 | knowagent | 支持批量，可脚本化 |
| 创建 50+ 个物料 | Excel 导入 | 效率最高，支持字段映射 |
| ERP 对接 | OData API | 可编程集成，自动化 |
| 运维紧急创建 | knowagent 聊天 | 最快，直接自然语言 |

---

## 相关文档

- [变更管理流程](Windchill-变更管理流程.md)
- [BOM 搭建操作指南](Windchill-BOM搭建指南.md)
- [产品结构导出指南](Windchill-产品结构导出指南.md)
- [零部件搜索指南](Windchill-零部件搜索指南.md)
- [类型和属性配置 SOP](Windchill-类型属性配置SOP.md)

---

## 修订记录

| 版本 | 日期 | 变更说明 |
|:-----|:-----|:---------|
| v1.0 | — | 初始版本（Web UI 手工创建） |
| v2.0 | 2026-06-24 | 新增 knowagent 创建、OData API、Excel 批量导入、数据库查询、最佳实践表 |
