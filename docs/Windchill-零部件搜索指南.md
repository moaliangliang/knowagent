# Windchill 零部件搜索与浏览操作指南

> **文档编号**: PISX-SOP-SYS-XXX  
> **适用版本**: Windchill PDMLink 11.x / 12.x  
> **文档版本**: v2.0  
> **最后更新**: 2025-06-24  

---

## 1 概述

### 1.1 用途

本文档指导 Windchill 用户如何高效搜索、浏览和定位企业 PLM 系统中的零部件（Part）数据，包括基本搜索、高级搜索、分类筛选、搜索结果管理以及 BOM 结构浏览。

### 1.2 适用场景

- 日常工作中需要查找零部件的物料编号、名称、版本等信息
- 工程变更时需要确认物料是否存在、状态是否已发布
- BOM 搭建时需要搜索可用标准件或现有物料
- 需要了解某物料的完整属性、关联文档和结构树
- 通过知识库（KnowAgent）工具自动化查询 Windchill 零部件

### 1.3 前置条件

- [ ] 拥有 Windchill 系统登录账号（WTUser 及以上角色）
- [ ] 已通过企业内网或 VPN 可访问 Windchill 服务器（HTTP/HTTPS）
- [ ] 了解需要搜索的零部件基本信息（编号、名称、类型等至少一个维度）
- [ ] 如需高级搜索，建议了解企业物料编码规则和分类体系
- [ ] 如需使用 KnowAgent 工具搜索，确认 KnowAgent 后端已配置 Windchill OData 连接

### 1.4 相关 KnowAgent 工具

本 SOP 对应的 KnowAgent 工具：

| 工具函数 | 功能 | 触发方式 |
|----------|------|----------|
| `windchill_query_by_number(编号)` | 按物料编号精确查询 | 提问："查询物料 MZ-001" |
| `windchill_query_by_name(名称)` | 按物料名称模糊搜索 | 提问："搜索名称为螺栓的物料" |
| `windchill_list_parts(数量)` | 列出最近创建的物料 | 提问："列出最近20个物料" |
| `windchill_query_bom(编号)` | 查询物料的 BOM 结构树 | 提问："查看 MZ-001 的 BOM" |

---

## 2 搜索原理与架构

### 2.1 搜索架构

```
用户操作（Web UI / KnowAgent）
      │
      ├── Windchill Web UI ──→ Windchill MethodServer ──→ Oracle DB
      │                              │
      │                              └─ Solr 全文索引（高级搜索加速）
      │
      └── KnowAgent AI ──→ OData REST API (WRS) ──→ Windchill MethodServer
                              │
                              └─ /Parts OData 实体集查询
```

### 2.2 搜索过滤器支持

Windchill 提供两层搜索能力：

| 搜索层 | 技术实现 | 搜索范围 |
|--------|----------|----------|
| **快速搜索**（Quick Search） | Solr/Lucene 全文索引 | 编号、名称、描述等文本字段 |
| **高级搜索**（Advanced Search） | SQL + 属性筛选 | 所有可搜索属性、类型、状态、分类 |

### 2.3 OData API 搜索映射

KnowAgent 使用 OData REST API 进行搜索：

```
HTTP GET <base_url>/v3/Parts?$filter=contains(Number,'MZ-')&$top=20&$orderby=CreatedOn desc
```

常用过滤条件语法：

| 查询条件 | OData 语法 | 示例 |
|----------|------------|------|
| 编号精确匹配 | `Number eq 'MZ-001'` | `$filter=Number eq 'MZ-001'` |
| 编号模糊搜索 | `contains(Number,'MZ')` | `$filter=contains(Number,'MZ')` |
| 名称模糊搜索 | `contains(Name,'螺栓')` | `$filter=contains(Name,'螺栓')` |
| 多条件组合 | `and` 连接 | `$filter=contains(Number,'MZ') and contains(Name,'螺栓')` |
| 状态筛选 | `State eq 'RELEASED'` | `$filter=State eq 'RELEASED'` |
| 创建日期范围 | `CreatedOn ge 2025-01-01T00:00:00Z` | `$filter=CreatedOn ge 2025-01-01T00:00:00Z` |

---

## 3 详细操作步骤

### 3.1 通过 Windchill Web UI 搜索

#### 3.1.1 快速搜索

1. 打开浏览器，访问 Windchill 系统地址（如 `http://windchill.company.com/Windchill`）
2. 输入用户名和密码登录系统
3. 在顶部导航栏找到 **搜索框**（右上角或导航栏中央）

   ```
   ┌──────────────────────────────────────────────────────┐
   │ 首页    产品    部件    文档    变更   │ [🔍 搜物料...] │
   └──────────────────────────────────────────────────────┘
   ```

4. 输入关键字，支持以下输入：
   - **物料编号**: `MB-001`（精确匹配）
   - **物料名称**: `螺栓 M8`（模糊匹配）
   - **编号片段**: `MZ-`（前匹配）
5. 按 **回车键** 或点击搜索图标
6. 系统跳转到搜索结果页面，展示匹配的物料列表

#### 3.1.2 高级搜索

1. 点击搜索框旁的 **"高级搜索"（Advanced Search）** 链接
2. 打开多条件搜索面板，设置以下条件：

   | 条件字段 | 数据类型 | 运算符 | 示例 |
   |----------|----------|--------|------|
   | 编号（Number） | 字符串 | 等于/包含/开头为 | `MZ-*` |
   | 名称（Name） | 字符串 | 包含 | `螺栓` |
   | 类型（Type） | 下拉选择 | 等于 | `自制件`、`外购件`、`标准件` |
   | 状态（State） | 下拉选择 | 等于 | `已发布`、`在制`、`审阅中` |
   | 创建者（Created By） | 选人 | 等于 | `张三` |
   | 修改者（Modified By） | 选人 | 等于 | `李四` |
   | 创建日期（Created Date） | 日期范围 | 在...之间 | `2025-01-01 ~ 2025-06-30` |
   | 修改日期（Modified Date） | 日期范围 | 在...之间 | 同上 |
   | 物料分类（Classification） | 树形选择 | 等于 | `标准件/紧固件/螺栓` |
   | 容器（Cabinet/Context） | 下拉选择 | 等于 | `产品库A` / `项目库B` |

3. 填写搜索条件后，点击 **"搜索"（Search）** 按钮
4. 如需保存搜索条件，点击 **"保存搜索"（Save Search）**，输入名称保存

#### 3.1.3 使用搜索文件夹

Windchill 提供预设的搜索快捷入口：

1. 在导航栏点击 **"部件"（Parts）** 标签
2. 左侧文件夹树中包含：
   - **我的部件**（My Parts）— 当前用户创建的部件
   - **最近修改的部件**（Recently Modified Parts）
   - **所有部件**（All Parts）— 当前容器下所有部件
3. 也可在文件夹树中按 **产品库** / **项目库** 分层浏览

### 3.2 通过 KnowAgent 工具搜索

KnowAgent 后端集成了 Windchill OData API，可通过自然语言对话直接查询。

#### 3.2.1 按编号精确查询

**用户提问**：`查询物料 MZ-001`

**后端执行**：
```python
# 对应工具：windchill_query_by_number
# OData 请求：
GET <base_url>/v3/Parts?$filter=Number eq 'MZ-001'&$top=1

# 返回结果示例：
- 编号: MZ-001
- 名称: 转向器壳体
- 版本: A.2
- 状态: 已发布
- 类型: 自制件
- 材质: ZL101
- 重量: 2.5 kg
```

#### 3.2.2 按名称模糊搜索

**用户提问**：`搜索名称为螺栓的物料`

**后端执行**：
```python
# OData 请求：
GET <base_url>/v3/Parts?$filter=contains(Name,'螺栓')&$top=20

# 返回结果示例：
找到 8 个物料:

- MZ-B001 | M8×30螺栓 | vA.1 | 已发布
- MZ-B002 | M10×40螺栓 | vA.2 | 在制
- MZ-B003 | M12×50螺栓 | vA.1 | 审阅中
...
```

#### 3.2.3 列出最近创建的物料

**用户提问**：`列出最近20个物料`

**后端执行**：
```python
# OData 请求（按创建时间降序）：
GET <base_url>/v3/Parts?$top=20&$orderby=CreatedOn desc
```

### 3.3 浏览搜索结果

#### 3.3.1 结果列表操作

搜索完成后，结果列表默认显示列：

| 列名 | 说明 | 可排序 |
|------|------|:------:|
| 编号（Number） | 物料编号 | 是 |
| 名称（Name） | 物料名称 | 是 |
| 版本（Version） | 当前版本号 | 是 |
| 状态（State） | 生命周期状态 | 是 |
| 类型（Type） | 物料分类类型 | 是 |
| 创建日期（Created Date） | 创建时间 | 是 |
| 容器（Container） | 所属产品库/项目库 | 否 |

**操作**：
- 点击列标题可排序（升序/降序切换）
- 点击 **"自定义列表"（Customize List）** 增删显示列
- 点击物料编号或名称进入 **详细信息页**
- 勾选左侧复选框后可使用批量操作（如批量编辑、导出）

#### 3.3.2 结果列表自定义

1. 点击结果列表右上角 **齿轮图标** 或 **"自定义列表"**
2. 在对话框中将可用字段拖入显示区
3. 常用添加字段：材质、重量、单位、描述、修改者、修改日期
4. 点击 **"应用"（Apply）** 保存视图

> 提示：自定义显示列后，点击 **"保存视图"（Save View）** 可将布局保存为个人默认。

### 3.4 查看零部件详情

在搜索结果中点击物料名称，进入详细信息页，可查看以下内容：

#### 3.4.1 基本信息

```
┌─────────────────────────────────────────────────┐
│  MZ-001 - 转向器壳体                           │
│  版本: A.2 | 状态: ✅ 已发布                    │
│  类型: 自制件 | 容器: 产品库A                   │
│  创建者: 张三 | 创建日期: 2025-01-15            │
├─────────────────────────────────────────────────┤
│ [详细信息] [结构] [关联文档] [版本历史] [使用处] │
└─────────────────────────────────────────────────┘
```

#### 3.4.2 详细信息标签页

| 信息类别 | 包含内容 |
|----------|----------|
| **属性（Attributes）** | 编号、名称、版本、状态、类型、单位、来源 |
| **扩展属性** | 材质、重量、尺寸、设计等级、设计者等（由企业自定义） |
| **分类属性** | 分类路径、分类特定属性（如螺栓的螺纹规格） |
| **组织信息** | 创建者、修改者、组织、所属容器 |

#### 3.4.3 结构标签页（Structure/BOM）

以树形结构展示该零部件的 BOM（产品结构）：
- 展开节点可查看子件详情
- 右键节点可操作：查看详情、检出、替换子件等
- BOM 视图切换：设计视图 / 制造视图 / 订单视图

#### 3.4.4 关联文档标签页

列出与该物料关联的所有文档：
- 图纸（Drawing）
- 工艺文件（Process Plan / Work Instruction）
- 技术规范（Specification）
- 变更单（Change Notice）

#### 3.4.5 版本历史标签页

```
版本 A.1 ──→ 创建 (2025-01-15)  创建者: 张三
版本 A.2 ──→ 修订 (2025-03-20)  创建者: 李四
           └── 发布 (2025-03-22)  审批人: 王五
```

#### 3.4.6 使用处标签页（Where Used）

显示该物料在哪些上级 BOM 中被引用，支持：
- 展开查看上级关系链
- 按容器筛选
- 导出使用处列表

---

## 4 搜索技巧与最佳实践

### 4.1 通配符搜索

| 通配符 | 说明 | 示例 | 匹配结果 |
|--------|------|------|----------|
| `*` | 零个或多个字符 | `MZ-*` | MZ-001, MZ-002A |
| `?` | 单个字符 | `M?-001` | MZ-001, MA-001 |
| `%` | SQL 风格通配符 | `%螺栓` | 螺栓, 六角螺栓 |
| `_` | SQL 单字符通配符 | `M_001` | MZ001, MA001 |

### 4.2 精确搜索

- 使用**引号**搜索精确短语：`"M8×30螺栓"`
- 使用**等号**限定字段：`编号:MZ-001`
- 使用**井号**搜索分类：`#标准件`

### 4.3 搜索结果优化

| 场景 | 推荐做法 |
|------|----------|
| 搜索结果太多 | 增加筛选条件（状态=已发布、类型=自制件） |
| 搜索结果为零 | 简化关键词、使用通配符、检查大小写 |
| 找不到旧版本物料 | 搜索时放宽状态条件（不限制状态） |
| 需要频率使用的搜索 | 使用"保存搜索"功能保存为模板 |
| 批量查阅物料 | 使用"添加到收藏夹"（Favorites） | 

### 4.4 收藏夹与最近浏览

- **最近浏览**（Recent）：在首页右侧可查看用户近期查看过的物料（自动记录）
- **收藏夹**（Favorites）：点击物料详情页右上角星形图标添加收藏
- 收藏夹可在各页面快速选取，方便 BOM 搭建时插入

---

## 5 数据库排查语句

以下 SQL 语句可用于管理员在 Windchill 数据库中直接排查搜索问题。

### 5.1 查询物料基本信息

```sql
-- 查询物料主表（WTPart）—— Windchill 核心物料表
SELECT 
    pv.ida3a5 AS object_id,
    pv.ida6c8 AS iteration_id,
    pv.classname_a5a AS class_name,
    pv.ida2c2 AS container_id,
    pv.framenumber1 AS part_number,
    pv.framenumber2 AS part_name,
    pv.framenumber3 AS part_description,
    pv.latestiteration AS version_info,
    pv.createtimestamp AS created_on
FROM 
    wtpartversion pv
WHERE 
    pv.framenumber1 LIKE '%MZ-001%'   -- 按编号搜索
    OR pv.framenumber2 LIKE '%螺栓%';  -- 按名称搜索
```

### 5.2 查询物料生命周期状态

```sql
-- 查询物料及其生命周期状态
SELECT 
    pv.framenumber1 AS part_number,
    pv.framenumber2 AS part_name,
    ls.state AS lifecycle_state,
    ls.statedate AS state_change_date,
    pv.latestiteration AS version
FROM 
    wtpartversion pv
    INNER JOIN lifecycle_state ls ON ls.ida3a5 = pv.ida3a5
WHERE 
    pv.framenumber1 LIKE '%MZ-%'
    AND ls.state NOT IN ('OBSOLETE', 'SUPERSEDED')
ORDER BY 
    pv.framenumber1;
```

### 5.3 查询物料在 BOM 中的使用处

```sql
-- 查询物料 MZ-001 被哪些上级部件使用
SELECT 
    parentpv.framenumber1 AS parent_number,
    parentpv.framenumber2 AS parent_name,
    childpv.framenumber1 AS child_number,
    childpv.framenumber2 AS child_name,
    pr.quantity AS usage_qty,
    pr.findnumber AS find_number,
    pr.sortorder AS bom_order
FROM 
    wtpartversion childpv
    INNER JOIN wtpartusage_link pr ON pr.ida3a5 = childpv.ida3a5
    INNER JOIN wtpartusage_link wpur ON wpur.ida3a5 = pr.ida3a5
    INNER JOIN wtpartversion parentpv ON parentpv.ida3a5 = wpur.ida3a5
WHERE 
    childpv.framenumber1 = 'MZ-001';
```

### 5.4 查询 Solr 索引状态

```bash
# Windchill MethodServer 命令行检查 Solr 索引
windchill com.ptc.windchill.search.SearchStatus

# 从 Oracle 查询 Solr 文档计数
sqlplus wcadmin/password@WINDCHILL <<EOF
SELECT COUNT(*) AS indexed_parts 
FROM wtpartversion w
WHERE w.ida3a5 IN (
    SELECT t.ida2b6 FROM wcadmin.SOLR_DOC t WHERE t.entity_type = 'wtpartversion'
);
EOF
```

### 5.5 查询用户权限

```sql
-- 查询用户是否拥有部件的访问和搜索权限
SELECT 
    u.name_l AS user_name,
    p.name_l AS participation_name,
    p.resource_type,
    p.access_mask
FROM 
    wtuser u
    INNER JOIN wtparticipation p ON p.ida3a5 = u.ida3a5
WHERE 
    u.name_l = 'zhangsan'
    AND p.resource_type LIKE '%Part%';
```

---

## 6 常见问题

### Q1：搜索时输入了准确的物料编号，但搜不到？

**可能原因**：

| 原因 | 检查方法 | 解决办法 |
|------|----------|----------|
| 编号大小写不匹配 | 确认 Solr 索引大小写敏感性 | 尝试切换大小写或用通配符 `MZ-*` |
| 物料在不同容器中 | 检查当前容器（产品库/项目库） | 切换到正确的容器或使用"全局搜索" |
| 物料已被删除或作废 | 查询数据库确认物料是否存在 | 联系管理员恢复或查看回收站 |
| Solr 索引延迟 | 确认索引是否最新 | 执行 Solr 索引重建或等待索引更新 |
| 用户无权限访问 | 使用管理员账号测试 | 联系管理员授予权限 |

### Q2：搜索结果过多，如何快速定位？

**方法一：使用高级搜索**
1. 点击"高级搜索"
2. 增加类型筛选（如选择"标准件"）
3. 设置状态为"已发布"
4. 添加分类条件缩小范围

**方法二：使用搜索表达式**
```
类型:标准件 AND 状态:已发布 AND 名称:螺栓
```

**方法三：使用列表排序**
- 点击"创建日期"列头 → 降序排列，最新物料在最上面
- 使用"导出到 Excel"后在本机做二次筛选

### Q3：怎么查看物料的所有版本和修改历史？

1. 进入物料详情页
2. 切换到 **"版本历史"（Version History）** 标签页
3. 列表中显示所有迭代版本及说明
4. 点击版本号可查看该版本的快照（当时的所有属性值）

```sql
-- 数据库查询物料完整版本链
SELECT 
    pv.framenumber1 AS part_number,
    pv.framenumber2 AS part_name,
    pv.latestiteration AS iteration,
    pv.iterationinfo AS iteration_info,
    pv.createtimestamp AS created,
    ls.state AS state,
    u.name_l AS created_by
FROM 
    wtpartversion pv
    INNER JOIN wtuser u ON u.ida3a5 = pv.ida3c6
    LEFT JOIN lifecycle_state ls ON ls.ida3a5 = pv.ida3a5
WHERE 
    pv.framenumber1 = 'MZ-001'
ORDER BY 
    pv.iterationinfo ASC;
```

### Q4：如何通过 KnowAgent 获取物料的完整详情？

**提问示例**：
- "查询物料 MZ-001 的全部信息"
- "看下 MZ-001 的属性"

KnowAgent 会执行 `windchill_query_by_number('MZ-001')`，返回：
```
物料 MZ-001 详情:
  ─ 编号: MZ-001
  ─ 名称: 转向器壳体
  ─ 版本: A.2
  ─ 状态: 已发布
  ─ 类型: wt.part.WTPart|自制件
  ─ 容器: 产品库A
  ─ 创建者: zhangsan
  ─ 创建时间: 2025-01-15T09:30:00
  ─ 修改者: lisi
  ─ 修改时间: 2025-03-22T14:00:00
  ─ 材质: ZL101
  ─ 重量: 2.5
  ─ 单位: EA
  ─ 描述: 转向器铝合金壳体
```

如需更详细属性，使用高级搜索查询具体属性值。

### Q5：如何通过 KnowAgent 查看物料的 BOM 和使用处？

**提问示例**：
- "查询 MZ-001 的 BOM 结构"
- "MZ-001 用在了哪里"

KnowAgent 分别执行 `windchill_query_bom('MZ-001')` 和 OData Where Used 查询。

BOM 结果示例：
```
物料: MZ-001 | 转向器壳体 | vA.2

BOM 结构树（共 5 项子件）:
  1. [MZ-B001] M8×30螺栓 × 4 (BOM链接ID: OR:wt.part.WTPartUsageLink:12345)
  2. [MZ-B002] 密封垫 × 1 (BOM链接ID: ...)
  3. [MZ-B003] 轴承6205 × 2 (BOM链接ID: ...)
  4. [MZ-B004] 端盖 × 1 (BOM链接ID: ...)
  5. [MZ-B005] 铭牌 × 1 (BOM链接ID: ...)
```

### Q6：Solr 搜索与数据库直接搜索结果不一致？

**问题现象**：在 UI 上输入关键字搜索到的结果数量，与直接在 Oracle 中查 WTPart 表的结果不同。

**原因分析**：
1. Solr 索引可能不同步（增量索引未触发）
2. 数据库能查到已删除但未彻底清理的版本数据
3. Solr 对某些字段的分词方式与用户预期不同

**解决方法**：
```bash
# 1. 检查 Solr 索引状态
windchill com.ptc.windchill.search.SearchStatus

# 2. 触发增量索引
windchill com.ptc.windchill.search.IndexTools -a enqueue

# 3. 如仍然不一致，执行全量重建（非工作时间执行）
windchill com.ptc.windchill.search.IndexTools -a full
```

### Q7：保存的搜索条件找不到了？

**排查步骤**：
1. 确认是否在同一容器（产品库/项目库）下，保存的搜索按容器隔离
2. 检查浏览器是否清除了缓存（保存的搜索存储在服务器端）
3. 管理员可以查询用户的保存搜索：
```sql
-- 查询用户保存的搜索
SELECT 
    s.name_l AS search_name,
    u.name_l AS user_name,
    s.creationstamp AS created_on,
    s.modifystamp AS last_modified
FROM 
    savedsearch s
    INNER JOIN wtuser u ON u.ida3a5 = s.ida3c6
WHERE 
    u.name_l = 'zhangsan'
ORDER BY 
    s.creationstamp DESC;
```

---

## 7 KnowAgent 工具对接

### 7.1 触发方式

用户可通过以下方式触发 KnowAgent 的零部件搜索功能：

| 用户话语 | 触发工具 | 说明 |
|----------|----------|------|
| "查询物料编号 MZ-001" | `windchill_query_by_number` | 精确查询单个物料 |
| "搜索名称为螺栓的物料" | `windchill_query_by_name` | 模糊搜索物料列表 |
| "列出最近20个物料" | `windchill_list_parts` | 最近创建物料 |
| "查看 MZ-001 的 BOM" | `windchill_query_bom` | 查询 BOM 结构树 |
| "MZ-001 在哪里使用" | OData Where Used API | 查询使用处 |

### 7.2 API 调用流程

```
用户提问 → KnowAgent Agent → execute_tools()
    ↓
windchill_query_by_number('MZ-001')
    ↓
WindchillODataClient._get('/v3/Parts?$filter=Number eq \'MZ-001\'')
    ↓
HTTP GET → WRS OData → 处理响应 → 格式化输出
    ↓
返回结构化文本给用户
```

### 7.3 配置要求

要启用 KnowAgent Windchill 搜索功能，`.env` 中需配置：

```properties
# Windchill OData 配置
WINDCHILL_HOST=your-windchill-server.com
WINDCHILL_HTTP_PORT=7380
WINDCHILL_ODATA_USER=wcadmin
WINDCHILL_ODATA_PASSWORD=your-password
WINDCHILL_ODATA_CONTEXT=Default
```

### 7.4 OData API 直接调用示例

```bash
# 使用 curl 直接测试 Windchill OData 零部件搜索
curl -s -u "wcadmin:your-password" \
  "http://windchill.company.com:7380/Windchill/servlet/odata/v3/Parts?\$filter=contains(Number,'MZ-')&\$top=5&\$orderby=CreatedOn desc&\$select=Number,Name,Version,State" \
  | python -m json.tool
```

```bash
# 按名称模糊搜索
curl -s -u "wcadmin:your-password" \
  "http://windchill.company.com:7380/Windchill/servlet/odata/v3/Parts?\$filter=contains(Name,'%E8%9E%BA%E6%A0%93')&\$top=10" \
  | python -m json.tool
```

---

## 8 验证检查清单

完成搜索操作后，请逐项确认：

### 8.1 基本搜索验证

- [ ] 能正确使用快速搜索框输入关键字并获取结果
- [ ] 能使用高级搜索设置多条件组合筛选
- [ ] 能按编号、名称、类型、状态等条件筛选物料
- [ ] 搜索结果列表能正常排序（点击列标题）
- [ ] 搜索结果列表能自定义显示列

### 8.2 详情浏览验证

- [ ] 点击物料名称可进入详细信息页
- [ ] 详细信息页能显示物料属性和扩展属性
- [ ] 结构（BOM）标签页可正常展开树形结构
- [ ] 关联文档标签页能显示已关联的文档列表
- [ ] 版本历史标签页能显示完整版本链

### 8.3 KnowAgent 工具验证

- [ ] `windchill_query_by_number` 能返回正确的物料详情
- [ ] `windchill_query_by_name` 能返回模糊匹配的物料列表
- [ ] `windchill_list_parts` 能返回最近创建的物料
- [ ] `windchill_query_bom` 能返回 BOM 结构树
- [ ] 当搜索不到物料时工具能给出友好的提示信息

### 8.4 管理员功能验证

- [ ] 能通过数据库 SQL 查询确认物料是否存在
- [ ] 能检查 Solr 索引状态并触发重建
- [ ] 能查询用户权限确认搜索范围
- [ ] 能通过 OData API 直接测试搜索接口

---

## 9 相关文档

- [创建物料操作手册](Windchill-创建物料操作手册.md)
- [BOM 搭建操作指南](Windchill-BOM搭建指南.md)
- [类型属性配置 SOP](Windchill-类型属性配置SOP.md)
- [Solr 索引排查指南](Windchill-Solr索引排查指南.md)
- [Windchill OData 排查指南](Windchill-OData排查指南.md)
- [Windchill PartsLink 排查指南](Windchill-PartsLink排查指南.md)

---

> **文档修订记录**  
> 
> | 版本 | 日期 | 修订内容 | 修订人 |
> |------|------|----------|--------|
> | v1.0 | 2025-01-15 | 初稿创建 | 知识管理团队 |
> | v2.0 | 2025-06-24 | 补充 KnowAgent 工具对接、OData API 映射、数据库查询语句、架构图、验证检查清单 | 知识管理团队 |
