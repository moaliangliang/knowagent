# Windchill BOM 相关问题排查指南

> **文档编号**: PISX-SOP-SYS-XXX  
> **分类**: 排查  
> **适用版本**: Windchill 12.x / Windchill REST Services 2.5+  
> **最后更新**: 2026-06-24

---

## 1. 概述

### 1.1 用途

本文档用于排查 Windchill PLM 系统中 BOM（物料清单）相关的各类问题，包括 BOM 查询失败、BOM 变换异常、BOM 数据完整性校验等场景。适用于系统管理员、实施顾问和日常维护人员。

### 1.2 适用场景

- BOM 查询接口（GetPartsList / GetPartStructure / GetBOM）返回空或数据异常
- BOM 变换操作（PasteAsIs / NewDownstreamBranch / SplitAssemble）失败或结果不正确
- BOM 数据完整性检查（孤立链接、循环引用、数量异常）
- OData API 调用 BOM 相关 Action 时出现 HTTP 4xx/5xx 错误
- knowagent 工具中 BOM 查询/操作命令执行异常

### 1.3 前置条件

- 拥有 Windchill 系统管理员权限或至少对目标 BOM 有读取权限
- 能访问 Windchill REST Services (WRS) 端点（如 `https://wcs.example.com/Windchill/servlet/odata`）
- knowagent 已配置 Windchill 连接（`WINDCHILL_BASE_URL`、`WINDCHILL_USERNAME`、`WINDCHILL_PASSWORD`）
- 数据库客户端（如 DBeaver、SQL*Plus、psql）可连接 Windchill 数据库
- Python 3.8+ 及 `requests` 库（可选，用于编写自动化测试脚本）

### 1.4 相关 knowagent 工具

| 工具名称 | 功能说明 |
|:---------|:---------|
| `windchill_query_bom` | 查询指定物料的 BOM 结构 |
| `windchill_add_bom_item` | 添加子件到 BOM |
| `windchill_delete_bom_item` | 从 BOM 中删除子件 |
| `windchill_update_bom_item` | 更新子件属性（数量、位置等） |
| `knowledge_retrieve` | 检索知识库相关文档 |

---

## 2. 原理与架构

### 2.1 BOM 数据结构

Windchill 中 BOM 的核心数据模型如下：

```
WTPart (物料主数据)
  └── WTPartUsageLink (BOM 链接)    ← wnc12.wtpartusagelink
        ├── uses (关联子件 WTPart)
        ├── quantity (用量)
        ├── sortOrder (排序号)
        ├── findNumber (位号)
        └── IBA (扩展属性)
WTPart (物料主数据)
  └── WTPartUsageLink
        └── ...
```

BOM 的层次结构通过 `WTPartUsageLink` 实现递归关联。每个 `WTPart` 可以有多个 `WTPartUsageLink` 指向其子件，子件本身也可以有 `WTPartUsageLink` 指向更下层的子件，形成树形结构。

### 2.2 OData BOM 服务流程

```
客户端（knowagent/Browser/Postman）
    │
    ▼
POST /Windchill/servlet/odata/...
    │  Content-Type: application/json
    │  Authorization: Basic base64(user:pass)
    │
    ▼
WRS (Windchill REST Services)
    │  ┌─ 校验认证 Token
    │  ├─ 解析 Action 参数
    │  ├─ 调用 Windchill API (MethodServer)
    │  └─ 序列化返回 JSON
    │
    ▼
Windchill MethodServer
    │  ┌─ 加载 BOM 配置 (ConfigSpec)
    │  ├─ 查询数据库 (WTPart + WTPartUsageLink)
    │  └─ 组装 BOM 树结构
    │
    ▼
数据库 (Oracle / SQL Server / PostgreSQL)
    └── wnc12.wtpartusagelink
    └── wnc12.wtpart
    └── wnc12.wtpartmaster
```

### 2.3 ConfigSpec 与 BOM 视图

Windchill BOM 的查询结果受 **ConfigSpec（配置规范）** 影响：

| ConfigSpec 类型 | 行为说明 |
|:----------------|:---------|
| `DefaultConfigSpecView` | 默认配置视图，只显示最新版本 |
| `LatestConfigSpec` | 最新配置，忽略有效性 |
| `EffectivityConfigSpec` | 基于有效日期/批次号过滤 |
| `VariantConfigSpec` | 基于选项/变体过滤 |
| `BaselineConfigSpec` | 基于基线版本 |

**常见排查点**：BOM 查询返回空时，90% 的原因是 ConfigSpec 配置不当或对应视图下没有可见版本。

---

## 3. 详细排查步骤

### 3.1 BOM 查询失败的排查流程

```
开始
  │
  ▼
BOM 查询为空？
  │
  ├─ Yes → 检查 DefaultConfigSpecView 首选项
  │         ├─ 站点 → 首选项 → DefaultConfigSpecView
  │         └─ 确认设为主视图 (如 "Design")
  │
  ├─ 确认物料编号正确（区分大小写、前后空格）
  │
  ├─ 确认物料有已发布的版本（非 Working 状态不显示）
  │
  └─ 确认 WRS 版本 ≥ 2.5（否则部分 Action 不可用）
```

### 3.2 使用 knowagent 排查

**查询 BOM 结构：**
```bash
# 基本查询
windchill_query_bom(part_number="0000000341")
```

**预期响应的 JSON 结构：**
```json
{
  "part_number": "0000000341",
  "part_name": "装配体A",
  "children": [
    {
      "part_number": "0000000349",
      "part_name": "零件B",
      "quantity": 2,
      "find_number": "F1"
    }
  ]
}
```

**如果返回空数组，执行以下检查步骤：**

```bash
# 步骤 1：确认物料是否存在
curl -s -u "user:pass" \
  "https://wcs.example.com/Windchill/servlet/odata/PDM/Parts('0000000341')" \
  | python3 -m json.tool

# 步骤 2：查询该物料的所有版本及其生命周期状态
curl -s -u "user:pass" \
  "https://wcs.example.com/Windchill/servlet/odata/PDM/Parts?$filter=Number eq '0000000341'&\$expand=Versions" \
  | python3 -c "import sys,json; d=json.load(sys.stdin); [print(v['ID'], v['LifeCycleState']) for v in d.get('value',[])]"

# 步骤 3：检查 DefaultConfigSpecView 设置
# 在 Windchill 后台执行：
windchill wt.load.WTPartHelper -u <admin> -p <password> -d "method=defaultConfigSpecView"
```

### 3.3 OData Action 调用排查

**GetPartsList（汇总 BOM）：**

```bash
curl -s -X POST \
  "https://wcs.example.com/Windchill/servlet/odata/PDM/GetPartsList" \
  -H "Content-Type: application/json" \
  -u "user:pass" \
  -d '{
    "PartNumber": "0000000341",
    "ConfigSpecView": "Design"
  }' | python3 -m json.tool
```

**GetPartStructure（产品结构树）：**

```bash
curl -s -X POST \
  "https://wcs.example.com/Windchill/servlet/odata/PDM/GetPartStructure" \
  -H "Content-Type: application/json" \
  -u "user:pass" \
  -d '{
    "PartNumber": "0000000341",
    "ConfigSpecView": "Design",
    "Depth": 10
  }' | python3 -m json.tool
```

**如果 Action 返回 HTTP 500，查看 WRS 日志：**
```bash
# 查看 Windchill 日志（通常位置）
tail -200 /Windchill/logs/wc_access.log | grep -i "GetPartsList\|GetPartStructure"

# 查看 MethodServer 日志
tail -200 /Windchill/logs/methodServer.log | grep -i "ERROR\|Exception"
```

### 3.4 BOM 变换操作的排查

**PasteAsIs 粘贴操作：**

```bash
curl -s -X POST \
  "https://wcs.example.com/Windchill/servlet/odata/PDM/PasteAsIs" \
  -H "Content-Type: application/json" \
  -u "user:pass" \
  -d '{
    "SourcePartNumber": "0000000341",
    "TargetPartNumber": "0000000350",
    "TargetPath": ""
  }'
```

> **注意**: `TargetPath` 参数可为 `""`（默认根节点）、`"/"`（根节点）或 `"|"`（当前选择）。SPR 14465882 指出不同路径值影响粘贴位置，如粘贴到错误层级，尝试切换 `TargetPath` 值。

---

## 4. 数据库排查语句

### 4.1 BOM 链接完整性

```sql
-- 统计 BOM 链接总数
SELECT COUNT(*) AS total_bom_links
FROM wnc12.wtpartusagelink;

-- 检查孤立 BOM 链接（usea 指向空）
SELECT l.ida2a2, l.ida3masterreference, l.startdate, l.enddate
FROM wnc12.wtpartusagelink l
WHERE l.usea IS NULL;

-- 按日期统计最近创建的 BOM 链接
SELECT TRUNC(l.createStamp) AS create_date, COUNT(*) AS count
FROM wnc12.wtpartusagelink l
GROUP BY TRUNC(l.createStamp)
ORDER BY create_date DESC;
```

### 4.2 物料与 BOM 关联

```sql
-- 查询指定物料的所有子件
SELECT
  p.ida2a2 AS parent_id,
  pm.number AS parent_number,
  pm.name AS parent_name,
  c.ida2a2 AS child_id,
  cm.number AS child_number,
  cm.name AS child_name,
  l.ida3masterreference AS link_id,
  l.quantity AS quantity
FROM wnc12.wtpart p
JOIN wnc12.wtpartmaster pm ON pm.ida2a2 = p.ida3masterreference
JOIN wnc12.wtpartusagelink l ON l.ida3a5 = p.ida2a2
JOIN wnc12.wtpart c ON c.ida2a2 = l.usea
JOIN wnc12.wtpartmaster cm ON cm.ida2a2 = c.ida3masterreference
WHERE pm.number = '0000000341'
  AND p.latestiteration = 1;

-- 查询物料的所有父件（反向查找）
SELECT
  pm.number AS parent_number,
  pm.name AS parent_name
FROM wnc12.wtpart p
JOIN wnc12.wtpartmaster pm ON pm.ida2a2 = p.ida3masterreference
JOIN wnc12.wtpartusagelink l ON l.ida3a5 = p.ida2a2
JOIN wnc12.wtpart c ON c.ida2a2 = l.usea
JOIN wnc12.wtpartmaster cm ON cm.ida2a2 = c.ida3masterreference
WHERE cm.number = '0000000349'
  AND c.latestiteration = 1;
```

### 4.3 循环引用检测

```sql
-- 使用递归 CTE 检测 BOM 循环引用（Oracle 示例）
WITH RECURSIVE bom_cycle AS (
  SELECT
    p.ida2a2 AS root_id,
    pm.number AS root_number,
    l.usea AS child_id,
    1 AS depth,
    CAST(pm.number AS VARCHAR2(4000)) AS path
  FROM wnc12.wtpart p
  JOIN wnc12.wtpartmaster pm ON pm.ida2a2 = p.ida3masterreference
  JOIN wnc12.wtpartusagelink l ON l.ida3a5 = p.ida2a2
  WHERE l.usea IS NOT NULL
  
  UNION ALL
  
  SELECT
    c.root_id,
    c.root_number,
    l.usea,
    c.depth + 1,
    c.path || ' -> ' || pm.number
  FROM bom_cycle c
  JOIN wnc12.wtpart p ON p.ida2a2 = c.child_id
  JOIN wnc12.wtpartmaster pm ON pm.ida2a2 = p.ida3masterreference
  JOIN wnc12.wtpartusagelink l ON l.ida3a5 = p.ida2a2
  WHERE c.depth < 20
    AND l.usea IS NOT NULL
)
CYCLE child_id SET is_cycle TO 1 DEFAULT 0
SELECT * FROM bom_cycle WHERE is_cycle = 1;
```

### 4.4 数量异常检查

```sql
-- 检查 BOM 用量为 0 或负数的条目
SELECT
  pm.number AS parent_number,
  cm.number AS child_number,
  l.quantity
FROM wnc12.wtpartusagelink l
JOIN wnc12.wtpart p ON p.ida2a2 = l.ida3a5
JOIN wnc12.wtpartmaster pm ON pm.ida2a2 = p.ida3masterreference
JOIN wnc12.wtpart c ON c.ida2a2 = l.usea
JOIN wnc12.wtpartmaster cm ON cm.ida2a2 = c.ida3masterreference
WHERE l.quantity <= 0
  AND p.latestiteration = 1
  AND c.latestiteration = 1;

-- 检查用量异常大的条目（阈值可根据业务调整）
SELECT
  pm.number AS parent_number,
  cm.number AS child_number,
  l.quantity
FROM wnc12.wtpartusagelink l
JOIN wnc12.wtpart p ON p.ida2a2 = l.ida3a5
JOIN wnc12.wtpartmaster pm ON pm.ida2a2 = p.ida3masterreference
JOIN wnc12.wtpart c ON c.ida2a2 = l.usea
JOIN wnc12.wtpartmaster cm ON cm.ida2a2 = c.ida3masterreference
WHERE l.quantity > 99999
  AND p.latestiteration = 1
  AND c.latestiteration = 1;
```

### 4.5 重复 BOM 链接检查

```sql
-- 查找同一父件下重复的子件链接
SELECT
  l.ida3a5 AS parent_ida,
  l.usea AS child_ida,
  COUNT(*) AS duplicate_count
FROM wnc12.wtpartusagelink l
WHERE l.latestiteration = 1
GROUP BY l.ida3a5, l.usea
HAVING COUNT(*) > 1;
```

---

## 5. 常见问题与案例

### 5.1 "Uses" 导航不返回子件属性

**现象**: 通过 OData `Uses` 导航查询子件时，WTPartUsageLink 子类型上定义的扩展属性（IBA）不返回。

**原因**: WRS 2.5.0 及以下版本中存在 SPR 15106325，`Uses` 导航属性不包含子类型属性。

**排查步骤**:
1. 确认 WRS 版本：
   ```bash
   curl -s https://wcs.example.com/Windchill/servlet/odata/\$metadata | grep -oP 'Version="\K[^"]+' | head -1
   ```
2. 如版本 < 2.5.1，升级 WRS 到 2.5.1+
3. 验证修复：
   ```bash
   curl -s -u "user:pass" \
     "https://wcs.example.com/Windchill/servlet/odata/PDM/Parts('0000000341')/Uses?\$expand=UsageLink" \
     | python3 -c "import sys,json; d=json.load(sys.stdin); print(json.dumps(d, indent=2, ensure_ascii=False))"
   ```

### 5.2 GetPartsList 返回空

**现象**: 调用 `GetPartsList` Action 返回 `{"value": []}`。

**排查步骤**:
1. 检查 DefaultConfigSpecView 首选项
   - Windchill 界面: 站点 → 首选项 → DefaultConfigSpecView
   - 确认为 `Design` 或其他有效视图（不是空值）
2. 用无 ConfigSpec 方式确认物料存在：
   ```bash
   curl -s -u "user:pass" \
     "https://wcs.example.com/Windchill/servlet/odata/PDM/Parts?%24filter=Number%20eq%20'0000000341'"
   ```
3. 检查物料生命周期状态，物料必须在 RELEASED 状态才能被 ConfigSpec 视图捕获：
   ```sql
   SELECT pm.number, p.lifecycleid, p.latestiteration
   FROM wnc12.wtpart p
   JOIN wnc12.wtpartmaster pm ON pm.ida2a2 = p.ida3masterreference
   WHERE pm.number = '0000000341';
   ```
4. 重置首选项后重试。

### 5.3 BOM 变换后 IBA 值丢失

**现象**: 使用 `NewDownstreamBranch` 创建下游分支后，上游分支的 IBA 属性值没有复制到新分支。

**原因**: SPR 15380532 — `NewDownstreamBranch` 不复制上游分支的 IBA 值。

**临时解决方案**:
```bash
# 步骤 1：查询上游分支的 IBA 值
curl -s -u "user:pass" \
  "https://wcs.example.com/Windchill/servlet/odata/PDM/Parts('0000000341')/Uses?\$expand=UsageLink" \
  | python3 extract_iba.py > upstream_iba.json

# 步骤 2：更新下游分支的 IBA 值
python3 update_iba.py \
  --parent "0000000350" \
  --child "0000000349" \
  --iba-file upstream_iba.json
```

**永久解决方案**: 升级 WRS/Windchill 到修复此 SPR 的版本。

### 5.4 PasteAsIs 粘贴位置错误

**现象**: 使用 `PasteAsIs` 粘贴 BOM 结构时，结果粘贴到错误的层级。

**排查**:
1. 检查 `TargetPath` 参数值是否正确：
   - `""` — 以目标物料的根节点作为粘贴位置
   - `"/"` — 等同于空字符串
   - `"|"` — 粘贴到当前选中节点下
2. 如果是多层级 BOM，建议先使用 `GetPartStructure` 确认目标路径：
   ```bash
   curl -s -X POST \
     "https://wcs.example.com/Windchill/servlet/odata/PDM/GetPartStructure" \
     -H "Content-Type: application/json" \
     -u "user:pass" \
     -d '{"PartNumber": "0000000350"}' \
     | python3 -c "import sys,json; d=json.load(sys.stdin); print(json.dumps(d, indent=2, ensure_ascii=False))"
   ```
3. 尝试切换 `TargetPath` 值重试。

### 5.5 双下游分支导致 GetParts 报错

**现象**: 调用 `GET /Parts` 或 BOM 相关 Action 时，返回错误 `"An error occurred while processing this request"`，系统中存在双下游分支（一个物料有两个不同的下游分支版本）。

**原因**: SPR 14939788 — 双下游分支时，WRS 的 BOM 解析逻辑产生内部错误。

**排查**:
1. 检查物料是否有双下游分支：
   ```sql
   -- 查找有多条下游分支的物料
   SELECT COUNT(*) FROM (
     SELECT p.ida3masterreference, COUNT(*) AS branch_count
     FROM wnc12.wtpart p
     WHERE p.branchid IS NOT NULL
       AND p.latestiteration = 1
     GROUP BY p.ida3masterreference
     HAVING COUNT(*) > 1
   );
   ```
2. 临时解决方案：简化 BOM 结构，合并或删除冗余的下游分支。
3. 永久解决方案：升级 WRS 到已修复版本。

### 5.6 BOM 数据量过大导致 OData 超时

**现象**: BOM 查询在 knowagent 中长时间无响应，最终报超时错误。

**排查**:
1. 确认数据量：
   ```sql
   SELECT COUNT(*) FROM wnc12.wtpartusagelink WHERE latestiteration = 1;
   ```
2. 对于大型 BOM（>10000 条目），使用 `GetPartStructure` 并限制 Depth 参数：
   ```bash
   curl -s -X POST \
     "https://wcs.example.com/Windchill/servlet/odata/PDM/GetPartStructure" \
     -H "Content-Type: application/json" \
     -u "user:pass" \
     -d '{"PartNumber": "0000000341", "Depth": 3}'  # 只展开 3 层
   ```
3. 或使用分页查询：
   ```bash
   curl -s -u "user:pass" \
     "https://wcs.example.com/Windchill/servlet/odata/PDM/Parts('0000000341')/Uses?\$top=50"
   ```

---

## 6. knowagent 工具操作指南

### 6.1 工具列表

| 命令 | 功能 | 参数 |
|:-----|:-----|:-----|
| `windchill_query_bom` | 查询 BOM 结构 | `part_number` |
| `windchill_add_bom_item` | 添加 BOM 子件 | `parent_number`, `child_number`, `quantity` (默认1) |
| `windchill_delete_bom_item` | 删除 BOM 子件 | `parent_number`, `child_number` |
| `windchill_update_bom_item` | 更新 BOM 子件属性 | `parent_number`, `child_number`, `quantity` |
| `knowledge_retrieve` | 检索知识库 | `query` 字符串 |

### 6.2 排查场景示例

**场景一：查询 BOM 发现缺少子件**
```bash
# 查询当前 BOM 结构
windchill_query_bom(part_number="0000000341")
# 输出显示缺少预期零件 0000000349

# 确认子件是否存在
knowledge_retrieve(query="Windchill 物料 0000000349 状态")

# 如果确认存在，执行比对
# 在数据库中检查 BOM 链接
```

**场景二：添加子件后 BOM 结构不正确**
```bash
# 添加子件
windchill_add_bom_item(
  parent_number="0000000341",
  child_number="0000000349",
  quantity=2
)

# 验证添加结果
windchill_query_bom(part_number="0000000341")
```

**场景三：需要批量更新用量**
```bash
# 逐一更新
windchill_update_bom_item(
  parent_number="0000000341",
  child_number="0000000349",
  quantity=4
)

# 验证结果
windchill_query_bom(part_number="0000000341")
```

---

## 7. 日志采集与分析

### 7.1 WRS 日志位置

| 日志文件 | 路径 | 用途 |
|:---------|:-----|:-----|
| WC Access Log | `/Windchill/logs/wc_access.log` | OData HTTP 请求/响应记录 |
| MethodServer Log | `/Windchill/logs/methodServer.log` | Windchill 业务逻辑异常 |
| WRS Log | `/Windchill/logs/wrs.log` | WRS 组件日志 |
| Servlet Engine Log | `/Windchill/logs/servlet.log` | Servlet 容器异常 |

### 7.2 关键日志排查命令

```bash
# 查看最近的 BOM 相关请求
grep -i "GetPartsList\|GetPartStructure\|PasteAsIs" /Windchill/logs/wc_access.log | tail -50

# 查看 BOM 相关的错误
grep -i "BOM\|PartUsageLink\|ConfigSpec" /Windchill/logs/methodServer.log | grep -i "error\|exception" | tail -30

# 查看 OData 请求耗时（超过 5 秒的慢请求）
awk '/GetPartsList/ && /ms$/ { if ($NF+0 > 5000) print }' /Windchill/logs/wc_access.log
```

### 7.3 WRS 调试模式启用

如果常规日志不足以定位问题，可以临时启用 WRS 调试日志：

```properties
# 在 /Windchill/codebase/wt.properties 中添加
wt.wrs.debug=true

# 重启 MethodServer
windchill stop
windchill start
```

> **注意**: 调试模式会产生大量日志，生产环境启用后记得关闭。

---

## 8. 验证检查清单

使用以下清单确认 BOM 问题已解决：

- [ ] `GetPartsList` 返回的 BOM 条目数量与数据库查询一致
- [ ] `GetPartStructure` 返回的树结构与实际产品结构一致
- [ ] 所有 BOM 子件的用量 `quantity` 字段值正确
- [ ] BOM 变换操作（PasteAsIs/NewDownstreamBranch）结果符合预期
- [ ] IBA 属性值在 BOM 变换后正确复制
- [ ] 不存在孤立 BOM 链接（`usea IS NULL` 的条目为 0）
- [ ] 不存在用量为 0 或负数的 BOM 条目
- [ ] 不存在重复的 BOM 链接（同一父件下同一子件只出现一次）
- [ ] WRS 日志中没有 BOM 相关的 ERROR/Exception
- [ ] knowagent 中 `windchill_query_bom` 返回正确结构

---

## 9. 参考文档

- [Windchill-BOM搭建指南.md](./Windchill-BOM搭建指南.md) — BOM 搭建配置说明
- [Windchill-REST服务配置指南.md](./Windchill-REST服务配置指南.md) — WRS 配置与调试
- Windchill REST Services 官方文档 — OData Action 参数说明
- Windchill SPR 数据库 — SPR 15106325 / 14465882 / 15380532 / 14939788

---

> **修订记录**
> | 版本 | 日期 | 修改人 | 说明 |
> |:-----|:-----|:-------|:-----|
> | 1.0 | 2026-06-24 | KnowAgent | 初版，整合常见 BOM 排查案例 |
