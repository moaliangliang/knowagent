# Windchill 产品结构导出操作指南

> 适用版本：Windchill PDMLink 11.x / 12.x
> 文档编号：PISX-SOP-SYS-XXX
> 文档版本：v2.0

---

## 1. 概述

### 1.1 用途

产品结构导出用于将 Windchill 中的 BOM（物料清单）结构以标准格式导出到本地文件，供以下场景使用：

- **ERP 对接**：将 BOM 数据提供给 ERP 系统进行 MRP 运算
- **成本核算**：导出带层级的物料清单用于产品成本计算
- **生产准备**：提供给生产部门作为物料需求清单
- **数据归档**：PDF 格式打印签字，纸质归档
- **数据交换**：与供应商或协作单位交换产品结构数据

### 1.2 适用场景

| 场景 | 推荐格式 | 说明 |
|------|---------|------|
| 成本核算 | Excel | 带层级缩进，方便处理 |
| ERP 导入 | CSV | 纯文本，系统间导入兼容性好 |
| 审批签字 | PDF | 带公司标识，不可编辑 |
| 多级外发 | Excel（含全部展开） | 供应商需要完整子件信息 |

### 1.3 前置条件

- 账号拥有目标物料的 **"查看"（Read）** 权限
- 目标产品的 BOM 结构已在 Windchill 中搭建完成
- 导出的 BOM 视图已配置正确（设计视图/制造视图等）
- 了解目标产品的基本结构（总成层级、子件数量）

### 1.4 相关概念

| 术语 | 说明 |
|------|------|
| **BOM（物料清单）** | 产品组成结构的完整描述，包含父件与子件的层级关系 |
| **总成（Assembly）** | 由多个子件装配而成的部件，自身也可以是更高层级的子件 |
| **单级 BOM** | 只展示父件的直接子件，不展开子件的下级 |
| **多级 BOM** | 递归展开所有层级的子件，形成完整结构树 |
| **BOM 视图** | Windchill 中同一产品在不同视角下的结构配置（设计、制造、服务等） |
| **查找编号（Find Number）** | 子件在父件装配中的序号，通常与图纸上的零件编号对应 |
| **用量（Quantity）** | 单个父件装配中各子件的使用数量 |

---

## 2. 产品结构导出原理

### 2.1 导出流程

```mermaid
flowchart TD
    A[打开目标物料] --> B[切换到结构标签页]
    B --> C[展开 BOM 树]
    C --> D{选择导出方式}
    D -->|UI 导出| E1[选择格式]
    D -->|API 导出| E2[调用 OData API]
    E1 --> F1[设置导出选项]
    E2 --> F2[解析 JSON 结果]
    F1 --> G[生成文件]
    F2 --> H[转换为 Excel/CSV]
    G --> I[下载/保存]
    H --> I
```

### 2.2 Windchill 产品结构数据模型

Windchill 的产品结构通过 **Part Usage Link（PartUse）** 建立部件间的父子关系：

```
WTPart（父件）
  ├── PartUsageLink（数量、查找编号、备注）
  │     └── WTPart（子件 1）
  ├── PartUsageLink（数量、查找编号、备注）
  │     └── WTPart（子件 2）
  │           ├── PartUsageLink
  │           │     └── WTPart（孙件 2-1）
  │           └── PartUsageLink
  │                 └── WTPart（孙件 2-2）
```

每条 **PartUse** 记录包含：
- **关联的子件**（Uses 导航属性）
- **数量**（Quantity）
- **查找编号**（Find Number）
- **单位**（Unit）
- **备注**（Remark）

### 2.3 导出的数据流转路径

```
Windchill 数据库 → Tomcat/WRS OData API → 客户端请求
  → JSON 响应 → 格式化（Excel/CSV/PDF） → 下载
```

### 2.4 导出格式说明

| 格式 | 内部处理方式 | 文件大小 | 适用性 |
|------|-------------|---------|--------|
| **Excel** | Windchill 服务端生成 xlsx | 较大 | 数据交换首选 |
| **CSV** | Windchill 服务端生成 csv | 较小 | 系统导入 |
| **PDF** | Windchill 服务端生成 pdf | 中等 | 打印归档 |

---

## 3. 详细操作步骤

### 3.1 通过 Windchill UI 导出

#### 步骤 1：打开目标物料结构

1. 登录 Windchill，进入 **"部件"（Parts）** 模块
2. 通过搜索找到目标物料（总成/成品）
3. 点击物料编号进入 **详细信息页**
4. 切换到 **"结构"（Structure）** 标签页
5. 确保 BOM 树已加载（页面右侧显示结构树视图）

#### 步骤 2：展开 BOM 树（按需）

导出前根据需要的层级深度展开 BOM 树：

| 操作 | 方法 | 效果 |
|------|------|------|
| **全部展开** | 点击工具栏 **"全部展开"（Expand All）** | 展开所有层级的所有子件 |
| **单级展开** | 点击节点前的 `+` 号 | 只展开该节点的直接子件 |
| **展开至级别** | 右键 → **展开至级别** → 输入层数 | 展开到指定深度 |

> **注意**：如果导出后发现层级不完整，通常是因为导出时 BOM 树未完全展开。务必在导出前执行"全部展开"。

#### 步骤 3：选择导出范围

**方式一：导出全部结构**
- 在结构树空白处右键 → **"全选"（Select All）**
- 或者点击工具栏的全选按钮

**方式二：导出部分节点**
1. 在结构树上选择要导出的节点
   - **单选**：直接点击节点
   - **多选**：按住 Ctrl 键点击多个节点
   - **范围选择**：点击第一个，按住 Shift 点击最后一个
2. 选中节点的背景变为高亮

**方式三：导出特定分支**
- 右键目标子节点 → **"选择分支"（Select Branch）**
- 仅选中该节点及其所有下层节点

#### 步骤 4：执行导出

1. 点击 **"操作"（Actions）** → **"导出"（Export）**
2. 在弹出的导出对话框中选择格式：

   | 格式 | 适用场景 | 文件扩展名 |
   |------|---------|-----------|
   | **Excel（XLS）** | 通用报表、数据交换 | `.xlsx` |
   | **CSV** | 数据导入其他系统 | `.csv` |
   | **PDF** | 打印、签字归档 | `.pdf` |

#### 步骤 5：设置导出选项

根据选择的格式，设置以下导出参数：

**Excel/CSV 通用选项：**
- **导出层级深度**：
  - **当前展开级数**（Current Level）— 仅导出当前可见的层级
  - **全部展开**（All Levels）— 导出完整结构树
- **包含的属性列**：勾选需要在导出中包含的字段
  - 必选：编号、名称、数量、单位
  - 可选：材料、重量、查找编号、备注、版本、状态、创建者等
- **排序方式**：按查找编号、层级或自定义顺序
- **空行处理**：是否跳过空行

**PDF 独有选项：**
- **页面方向**：纵向（A4）或横向（A3）
- **页眉页脚**：公司标识、页码
- **签名栏**：是否包含审批签字区

#### 步骤 6：下载文件

1. 点击 **"确定"（OK）** 开始导出
2. 系统处理后弹出文件下载提示
3. 保存文件到本地

#### 步骤 7：验证导出结果

- [ ] 检查文件格式是否正确（对应选择的 xlsx/csv/pdf）
- [ ] 检查 BOM 层级是否完整（根节点是否在首行）
- [ ] 抽样核对子件数量是否与 Windchill 中一致
- [ ] 检查自定义字段是否正确导出
- [ ] 检查总行数是否合理（大型 BOM 应有数千行）

---

### 3.2 通过 OData API 导出（管理员/开发人员）

当需要在系统中批量获取产品结构或集成到其他工具时，使用 Windchill REST Services（WRS）OData API。

#### API 端点

**方法一：查询完整的 Part Structure（推荐）**
```
GET /v3/ProdMgmt/Parts('{part_id}')/PTC.ProdMgmt.GetPartStructure
```

返回层级化的结构数据，包含所有子件及其子件。

**方法二：查询单级 BOM**
```
GET /v3/ProdMgmt/Parts('{part_id}')/Uses?$expand=Uses&$top=100
```

返回直接子件列表，需要递归调用才能展开多层。

**方法三：查询 Parts List**
```
GET /v3/ProdMgmt/Parts('{part_id}')/PTC.ProdMgmt.GetPartsList
```

返回序列化的单级子件列表。

#### cURL 示例

```bash
# 1. 先查询物料编号对应的 ID
curl -s "http://host:7380/Windchill/servlet/odata/v3/ProdMgmt/Parts?\$filter=Number%20eq%20'0000000341'&\$top=1&\$select=ID,Number" \
  -H "Authorization: Basic $(echo -n 'wcadmin:wcadmin' | base64)" \
  -H "Accept: application/json" | python3 -m json.tool

# 2. 查询完整的 Part Structure（使用上一步获取的 ID）
curl -s "http://host:7380/Windchill/servlet/odata/v3/ProdMgmt/Parts('OR:wt.part.WTPart:123456')/PTC.ProdMgmt.GetPartStructure" \
  -H "Authorization: Basic $(echo -n 'wcadmin:wcadmin' | base64)" \
  -H "Accept: application/json" | python3 -m json.tool

# 3. 查询单级 BOM
curl -s "http://host:7380/Windchill/servlet/odata/v3/ProdMgmt/Parts('OR:wt.part.WTPart:123456')/Uses?\$expand=Uses&\$top=50" \
  -H "Authorization: Basic $(echo -n 'wcadmin:wcadmin' | base64)" \
  -H "Accept: application/json" | python3 -m json.tool
```

#### 使用 Python SDK（knowagent 环境）

```python
from app.windchill.client import create_client_from_settings

# 创建客户端
client = create_client_from_settings()

# 方法一：查询完整产品结构
structure = client.get_part_structure("0000000341")
print(f"结构数据条目数: {len(structure)}")

# 方法二：查询单级 BOM
bom = client.get_part_bom("0000000341")
for item in bom:
    child = item.get("Uses", {})
    qty = item.get("Quantity", 1)
    print(f"  子件: {child.get('Number')} - {child.get('Name')} [数量: {qty}]")

# 方法三：查询 Parts List
parts_list = client.get_parts_list("0000000341")
for p in parts_list:
    print(f"  {p['number']} - {p['name']} [x{p['qty']}]")

client.close()
```

#### JSON 响应结构示例

```json
{
  "value": [
    {
      "ID": "OR:wt.part.WTPart:123456",
      "Number": "0000000341",
      "Name": "MAIN ASSEMBLY EXCAVATOR",
      "Quantity": 1,
      "Unit": "ea",
      "Level": 0,
      "Children": [
        {
          "ID": "OR:wt.part.WTPart:123457",
          "Number": "0000000342",
          "Name": "HYDRAULIC CYLINDER",
          "Quantity": 2,
          "Unit": "ea",
          "Level": 1
        }
      ]
    }
  ]
}
```

---

### 3.3 通过 knowagent 工具导出

knowagent 平台提供了自动化导出产品结构的功能：

```bash
# 查询产品结构
/tools windchill_query_bom part_number="0000000341"

# 查询产品完整层级结构（含所有子级）
/tools windchill_query_structure part_number="0000000341"

# 通过对话式交互
"请导出物料 0000000341 的完整 BOM 结构"
"请查询总成 0000000341 的全部子件清单"
```

knowagent 会通过 OData API 获取数据并将结果格式化为可读的表格。

---

## 4. 数据库查询与排查

### 4.1 Windchill 数据库查询

当 UI 导出失败或需要深层排查时，直接查询 Windchill 后台数据库（Oracle / SQL Server）。

#### 查询物料信息

```sql
-- 查询物料及其当前版本信息
SELECT
    o.ida2a2,
    o.classname_a2a2,
    o.idaclaim_a2a2 AS oid,
    o.notes_id_a2a2 AS wc_id,
    v.versionida2a2 AS version_id,
    v.versionida2a2value AS version_value,
    m.manifestationida2a2 AS manifest_id
FROM
    wtpartlink wpl
    JOIN wtpartmaster wpm ON wpl.master_ref_id_a2a2 = wpm.ida3a6master_reference_id_a2a2
    JOIN wtpart wpt ON wpm.ida3a6master_reference_id_a2a2 = wpt.ida2a2
WHERE
    wpl.number = '0000000341';
```

#### 查询 BOM 结构

```sql
-- 查询指定物料的直接子件
SELECT
    wpl_use.number           AS part_number,
    wpl_use.name             AS part_name,
    wpl_use.quantity         AS quantity,
    wpl_use.unit             AS unit,
    wpl_use.findnumber       AS find_number,
    wpl_use.sortorder        AS sort_order,
    wpl.component_number     AS child_number,
    wpl.component_name       AS child_name
FROM
    wtpartlink wpl           -- PartUsageLink
WHERE
    wpl.role_a3a3withclients = 0  -- 0 = 从属关系（父->子）
    AND wpl.number = '0000000341';
```

#### 递归查询完整 BOM（Oracle CTE）

```sql
-- Oracle 递归 CTE 查询完整多级 BOM
WITH bom_recursive (
    id, parent_number, child_number, child_name,
    quantity, unit, find_number, level_num, path
) AS (
    -- 锚点：根节点
    SELECT
        wpl.ida2a2,
        wpl.number,
        wpl.component_number,
        wpl.component_name,
        wpl.quantity,
        wpl.unit,
        wpl.findnumber,
        1 AS level_num,
        wpl.component_number AS path
    FROM
        wtpartlink wpl
    WHERE
        wpl.role_a3a3withclients = 0
        AND wpl.number = '0000000341'

    UNION ALL

    -- 递归：下一层级
    SELECT
        wpl.ida2a2,
        wpl.number,
        wpl.component_number,
        wpl.component_name,
        wpl.quantity,
        wpl.unit,
        wpl.findnumber,
        r.level_num + 1,
        r.path || ' > ' || wpl.component_number
    FROM
        bom_recursive r
    JOIN wtpartlink wpl
        ON wpl.role_a3a3withclients = 0
        AND wpl.number = r.child_number
)
SELECT
    level_num      AS 层级,
    LPAD(' ', (level_num - 1) * 2) || child_number AS 物料编号,
    child_name     AS 物料名称,
    quantity       AS 数量,
    unit           AS 单位,
    find_number    AS 查找编号,
    path           AS 路径
FROM
    bom_recursive
ORDER BY
    path;
```

#### SQL Server 递归查询

```sql
-- SQL Server 递归 CTE
WITH bom_cte AS (
    SELECT
        wpl.ida2a2,
        wpl.number,
        wpl.component_number,
        wpl.component_name,
        wpl.quantity,
        1 AS level
    FROM
        dbo.wtpartlink wpl
    WHERE
        wpl.role_a3a3withclients = 0
        AND wpl.number = '0000000341'

    UNION ALL

    SELECT
        wpl.ida2a2,
        wpl.number,
        wpl.component_number,
        wpl.component_name,
        wpl.quantity,
        cte.level + 1
    FROM
        bom_cte cte
        JOIN dbo.wtpartlink wpl
            ON wpl.role_a3a3withclients = 0
            AND wpl.number = cte.component_number
)
SELECT * FROM bom_cte ORDER BY level, number;
```

---

## 5. knowagent 工具参考

### 5.1 可用的 Windchill 查询工具

| 工具名称 | 功能 | 参数 |
|---------|------|------|
| `windchill_query_parts` | 搜索物料 | `search`, `limit` |
| `windchill_query_part` | 按编号查询单个物料 | `number` |
| `windchill_query_bom` | 查询单级 BOM | `part_number`, `bom_view` |
| `windchill_query_structure` | 查询完整结构树 | `part_number` |
| `windchill_query_parts_list` | 查询部件清单 | `part_number` |

### 5.2 在对话中使用

用户在 chat 界面中输入自然语言，knowagent 自动调用对应工具：

```
用户: "帮我查询物料 0000000341 的 BOM 结构"
AI:  调用 windchill_query_bom 工具 → 返回 BOM 数据 → 格式化展示

用户: "导出总成 0000000341 的全部子件"
AI:  调用 windchill_query_structure 工具 → 展开完整结构 → 形成报告
```

### 5.3 API 端点（后台管理）

```bash
# 查看 Windchill 连接状态
curl http://localhost:8000/api/windchill/status -b 'session=<token>'

# 查看同步配置
curl http://localhost:8000/api/windchill/config -b 'session=<token>'

# 触发数据同步（含 BOM）
curl -X POST http://localhost:8000/api/windchill/sync -b 'session=<token>'
```

---

## 6. 常见问题排查

### Q1：导出的 Excel 层级不完整，只显示了单级？

**原因**：导出时 BOM 树未完全展开，Windchill 只导出当前可见的节点。

**解决步骤**：
1. 回到结构标签页
2. 点击工具栏 **"全部展开"（Expand All）**
3. 等待所有节点加载完毕（观察结构树是否显示所有行）
4. 重新执行导出操作
5. 在导出选项中确认选择的是 **"全部展开"（All Levels）** 而非 **"当前层级"（Current Level）**

### Q2：导出的 CSV 在 Excel 中打开中文乱码？

**原因**：Windchill 导出的 CSV 使用 UTF-8 编码，但旧版 Excel 默认使用 ANSI（GBK）打开。

**解决步骤**：
1. 使用文本编辑器（Notepad++、VS Code）打开 CSV
2. 确认编码为 UTF-8
3. 另存为 **UTF-8 with BOM** 格式
4. 或用 Excel 通过"数据 → 从文本/CSV 导入"，选择 UTF-8 编码
5. 推荐：导出时选择 Excel 格式而非 CSV

### Q3：导出时提示"在视图中选择的部件过多"？

**原因**：一次性导出的节点数超过 Windchill 服务器限制（通常 5000-10000 节点）。

**解决步骤**：
1. 分批次导出：先导出主结构（到第 3 层），再单独导出各个子总成
2. 使用 **"展开至级别"** 限制导出深度
3. 在导出选项中过滤不需要的属性列（减少数据处理量）
4. 联系管理员调整 Windchill 服务器端的导出限制参数：
   - 检查 `wt.properties` 中的 `wt.part.structure.maxResultLimit`
   - 增大 `wt.part.bom.expandLimit` 值

### Q4：导出的 PDF 格式不美观/缺少公司标识？

**原因**：PDF 模板未正确配置，或使用了默认模板。

**解决步骤**：
1. 联系 Windchill 管理员调整 PDF 导出模板
2. 检查 **"站点 → 首选项 → 导出报告模板"** 配置
3. 确认公司 Logo 图片已上传到 Windchill 模板目录
4. 自定义模板路径：`Windchill/codebase/netmarkets/jsp/report/`
5. 也可导出为 Excel 后自行转换为带有公司模板的 PDF

### Q5：通过 OData API 导出时返回 500 错误？

**原因**：常见的 API 层面错误。

**排查步骤**：

```bash
# 1. 检查 OData 基础连通性
curl -s -o /dev/null -w "%{http_code}" \
  "http://host:7380/Windchill/servlet/odata/v3/ProdMgmt/Parts?\$top=1" \
  -H "Authorization: Basic $(echo -n 'wcadmin:wcadmin' | base64)"

# 2. 返回 401 → 认证失败
#    返回 500 → 服务端错误，查看 Windchill 日志
#    返回 200 → 连通正常

# 3. 查看 Windchill 日志
tail -100 /ptc/Windchill_12.1/Windchill/logs/windchill.log | grep -i error
tail -100 /ptc/Windchill_12.1/Windchill/logs/methodserver.log | grep -i error
```

**常见错误代码**：
| HTTP 状态码 | 原因 | 解决方法 |
|-------------|------|---------|
| 401 | 认证失败 | 检查用户名/密码、Basic Auth 编码 |
| 403 | CSRF Nonce 缺失 | 使用带有 CSRF_NONCE 的完整流程 |
| 404 | 物料或端点不存在 | 确认物料编号和 API 路径 |
| 500 | 服务端异常 | 查看 Windchill logs 中的详细错误 |

### Q6：BOM 中某些子件的属性值未导出？

**原因**：子件的 IBA（扩展属性）未在导出模板中勾选。

**解决步骤**：
1. 在导出选项对话框中，点击 **"选择列"（Select Columns）**
2. 在可用字段列表中找到需要的 IBA 属性
3. 添加到已选字段列表
4. 如果仍然找不到，检查 IBA 是否在子件类型上正确定义
5. 也可以使用 API 查询单个物料的完整属性：

```python
# 通过 API 查询物料的完整属性
from app.windchill.client import create_client_from_settings
client = create_client_from_settings()
part = client.query_part_by_number("0000000349")
print(part.keys())  # 查看所有可用属性字段
```

### Q7：导出后子件数量与系统显示不一致？

**原因**：BOM 视图中可能存在"替换件"、"可选件"等特殊配置。

**检查点**：
1. 确认导出时的 **BOM 视图** 选择是否正确（设计视图 vs 制造视图）
2. 检查物料的 **替换件（Alternate）** 是否被重复计入
3. 确认是否勾选了 **"包含替换件"** 选项
4. 对于 **可选件（Optional）**，数量标记为 `0` 时是否被过滤
5. 建议先在 UI 中核对总数再导出：

```
结构树底部通常会显示：
"共 X 个部件，Y 个唯一部件，Z 个层级"
```

---

## 7. 验证检查清单

导出完成后，逐项确认：

- [ ] 导出的文件格式与预期一致（xlsx / csv / pdf）
- [ ] 文件可以正常打开，无损坏提示
- [ ] 第一行为表头行，内容正确
- [ ] BOM 层级从根节点开始排列，缩进正确
- [ ] 层级深度与实际结构一致（全部展开 vs 部分展开）
- [ ] 物料编号、物料名称列数据完整
- [ ] 数量、单位与 Windchill 系统一致
- [ ] 自定义属性列（材料、重量、备注等）已正确导出
- [ ] 随机抽查 3-5 个子件，编号/名称与 Windchill 中一致
- [ ] 总行数合理（统计父件总数 + 子件总数）
- [ ] PDF 格式：公司标识正常显示，排版整齐
- [ ] CSV 格式：无乱码，分隔符正确
- [ ] Excel 格式：层级缩进有效，无合并单元格错误

---

## 8. 最佳实践

### 导出前准备

1. **确认 BOM 已完成检入（Check In）**：检出中的版本可能缺少最新的子件
2. **确认 BOM 视图正确**：不同部门使用不同的 BOM 视图（设计/制造/服务）
3. **确认物料版本**：确保查看的是最新修订版本
4. **大批量导出分批进行**：超过 5000 行的 BOM 建议分批导出

### 导出后处理

1. **核对总量**：对比 Windchill 中显示的"共 X 个部件"与导出文件行数
2. **检查关键部件**：优先核对关键子件的数量（电机、油缸、控制器等）
3. **标注版本信息**：在导出的文件中标注导出日期和 BOM 版本

### 自动化导出建议

对于需要定期导出 BOM 的场景（如每月向 ERP 同步），推荐使用 API 方式自动化：

1. 编写 Python 脚本，调用 `client.get_part_structure()`
2. 使用 openpyxl 生成标准格式 Excel
3. 加入定时任务（crontab / Celery Beat）自动执行
4. 导出结果自动发送到指定目录或通知相关人员

```python
"""自动导出 BOM 到 Excel 的示例脚本"""
import openpyxl
from app.windchill.client import create_client_from_settings

def export_bom_to_excel(part_number: str, filename: str):
    client = create_client_from_settings()
    bom = client.get_part_bom(part_number)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = f"BOM-{part_number}"

    # 表头
    ws.append(["序号", "物料编号", "物料名称", "数量", "单位", "材料", "备注"])

    for i, item in enumerate(bom, 1):
        child = item.get("Uses", {})
        ws.append([
            i,
            child.get("Number", ""),
            child.get("Name", ""),
            item.get("Quantity", 1),
            item.get("Unit", {}).get("Value", "ea"),
            child.get("ComTrrdcMAT", ""),
            item.get("Remark", ""),
        ])

    wb.save(filename)
    client.close()

# 使用
export_bom_to_excel("0000000341", "/tmp/bom_export_20260601.xlsx")
```

---

## 相关文档

- [BOM 搭建操作指南](Windchill-BOM搭建指南.md)
- [BOM 排查指南](Windchill-BOM排查指南.md)
- [零部件搜索指南](Windchill-零部件搜索指南.md)
- [创建物料操作手册](Windchill-创建物料操作手册.md)
- [Windchill OData 排查指南](Windchill-OData排查指南.md)
- [ERP 集成排查指南](Windchill-ERP集成排查指南.md)
