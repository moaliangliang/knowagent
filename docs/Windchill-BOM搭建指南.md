# Windchill BOM 搭建操作指南

> 适用版本：Windchill PDMLink 11.x / 12.x
> 文档编号：PISX-SOP-SYS-XXX
> 文档版本：v2.0
> 最后更新：2026-06-24

---

## 目录

1. [概述](#1-概述)
2. [BOM 架构说明](#2-bom-架构说明)
3. [前置条件](#3-前置条件)
4. [操作步骤](#4-操作步骤)
5. [knowagent 工具对接](#5-knowagent-工具对接)
6. [数据库排查语句](#6-数据库排查语句)
7. [常见问题与故障排查](#7-常见问题与故障排查)
8. [验证检查清单](#8-验证检查清单)
9. [相关文档](#9-相关文档)

---

## 1. 概述

### 1.1 用途

BOM（Bill of Materials，物料清单）是产品结构的核心数据，记录了产品由哪些零部件组成及其数量关系。BOM 搭建是将设计 BOM（EBOM）转换为制造 BOM（MBOM）或在系统中建立产品结构树的过程。

本文档指导用户如何在 Windchill PDMLink 中完成 BOM 的搭建、编辑、比较和维护操作。

### 1.2 适用场景

| 场景 | 说明 |
|------|------|
| 新产品 BOM 搭建 | 新产品开发完成后，在系统中建立完整的产品结构 |
| 设计变更 BOM 更新 | 设计变更后，调整现有 BOM 结构 |
| BOM 批量导入 | 从 Excel 批量导入 BOM 数据 |
| BOM 版本比较 | 比较不同版本 BOM 的差异 |
| EBOM 转 MBOM | 将设计 BOM 转换/重构为制造 BOM |

### 1.3 前置条件

- 已完成部件创建（参见《[创建物料操作手册](Windchill-创建物料操作手册.md)》）
- 拥有 BOM 编辑权限（Edit 权限及以上）
- 了解产品结构和企业物料编码规则
- 如需批量导入，准备符合模板的 Excel 文件

### 1.4 相关 knowagent 工具

本系统已集成 Windchill OData API，支持通过 knowagent 自动完成 BOM 操作：

| 工具函数 | 功能 | 对应操作 |
|---------|------|---------|
| `knowledge_retrieve` | 查询 BOM 知识库文档 | 获取 BOM 搭建指导 |
| `windchill_query_bom` | 查询指定物料的 BOM 明细 | 替代手动查看结构 |
| `windchill_add_bom_item` | 添加子件到 BOM | 替代手动添加操作 |
| `windchill_delete_bom_item` | 从 BOM 删除子件 | 替代手动删除操作 |

---

## 2. BOM 架构说明

### 2.1 BOM 数据结构

```
┌─────────────────────────────────────────────────────────┐
│                    产品/总成 (Top Assembly)              │
│                    例：MZ-100 挖掘机                     │
├─────────────────────────────────────────────────────────┤
│  ├── 子装配 A                   数量: 1                  │
│  │    ├── 零件 A1               数量: 2                  │
│  │    ├── 零件 A2               数量: 4                  │
│  │    └── 子装配 A3             数量: 1                  │
│  │         ├── 零件 A3-1        数量: 2                  │
│  │         └── 零件 A3-2        数量: 1                  │
│  ├── 子装配 B                   数量: 1                  │
│  │    ├── 零件 B1               数量: 8                  │
│  │    └── 标准件 M8×30          数量: 16                 │
│  └── 零件 C                     数量: 1                  │
└─────────────────────────────────────────────────────────┘
```

### 2.2 BOM 核心表结构

Windchill 中 BOM 数据存储在以下核心表中：

| 表名 | 说明 | 关键字段 |
|------|------|---------|
| `wtpartusagelink` | BOM 链接表（父子关系） | `ida3a5`, `ida3b5`（父/子 ID）, `quantity`（数量）, `findnumber`（查找编号） |
| `part` | 部件主表 | `idanumber`（编号）, `name`（名称）, `version`（版本） |
| `partmaster` | 部件主数据 | `idanumber`, `name`, `description` |
| `wtpartusagelink_xxx_attr` | 自定义属性表（IBA） | 扩展属性值 |

### 2.3 BOM 操作流程

```
        ┌──────────────────┐
        │   创建/确认物料   │  ← 前置步骤，参见《创建物料操作手册》
        └────────┬─────────┘
                 │
                 ▼
        ┌──────────────────┐
        │ 打开目标父部件    │  ← 进入部件详情 > 结构标签页
        └────────┬─────────┘
                 │
                 ▼
        ┌──────────────────┐
        │   进入 BOM 编辑   │  ← 编辑模式
        └────────┬─────────┘
                 │
        ┌────────┴────────┐
        │                 │
        ▼                 ▼
  ┌──────────┐    ┌──────────────┐
  │ 添加子件  │    │ 批量导入Excel│
  │(新建/现有)│    │ (Excel模板)  │
  └─────┬────┘    └──────┬───────┘
        │                 │
        └────────┬────────┘
                 ▼
        ┌──────────────────┐
        │ 设置数量与顺序    │  ← 数量/查找编号/排序
        └────────┬─────────┘
                 │
                 ▼
        ┌──────────────────┐
        │  保存并校验 BOM   │  ← 系统校验循环引用等
        └────────┬─────────┘
                 │
                 ▼
        ┌──────────────────┐
        │    BOM 搭建完成   │
        └──────────────────┘
```

### 2.4 BOM 类型对比

| 类型 | 英文 | 说明 | 用途 |
|------|------|------|------|
| 设计 BOM | EBOM | 设计部门创建，基于 CAD 结构 | 工程设计视角 |
| 制造 BOM | MBOM | 工艺部门创建，包含工艺路线 | 生产制造视角 |
| 订单 BOM | OBOM | 针对特定订单的 BOM | 客户订单定制 |
| 服务 BOM | SBOM | 用于售后维修的 BOM | 售后服务视角 |

---

## 3. 前置条件

### 3.1 环境要求

- 浏览器：Chrome/Firefox/Edge 最新版本
- Windchill 系统地址可正常访问（如 `http://windchill.company.com/Windchill`）
- Windchill REST Services (WRS) 服务已启用

### 3.2 权限要求

| 权限 | 说明 | 授予角色 |
|------|------|---------|
| BOM 编辑权限 | 修改 BOM 结构的权限 | 工程师及以上 |
| 部件创建权限 | 新建部件 | 所有用户 |
| 检入/检出权限 | CheckOut/CheckIn 操作 | 工程师及以上 |
| 产品库访问权限 | 访问产品库的权限 | 项目成员 |

### 3.3 数据准备

- 所有子部件已在系统中创建完成
- 父件（总成/装配体）已存在
- 如需批量导入，准备符合模板的 Excel 文件（参见 4.4 节）

---

## 4. 操作步骤

### 4.1 打开目标部件

1. 登录 Windchill 系统，进入 **"部件"（Parts）** 模块
2. 在搜索框中输入目标父部件（总成/装配体）的编号或名称
   - 快速搜索：直接在顶部搜索框输入
   - 高级搜索：点击搜索框旁的 **"高级搜索"（Advanced Search）**，支持多条件组合搜索（详见《[零部件搜索指南](Windchill-零部件搜索指南.md)》）
3. 在搜索结果中点击目标部件的编号或名称，进入 **部件详情页**
4. 确认左上角显示的产品库（Product/Project/Library）正确

### 4.2 进入 BOM 编辑

1. 在部件详情页中，切换到 **"结构"（Structure）** 标签页
   - 默认显示当前版本的 BOM 结构树（如有）
   - 右侧面板展示树形结构，可使用展开/折叠按钮查看层级
2. 点击结构标签页工具栏中的 **"编辑"（Edit）** 按钮
   - 系统自动对父部件执行 CheckOut（检出）
   - 界面进入 BOM 编辑模式，工具栏按钮变为可用状态
   - 编辑模式下，结构树节点显示操作图标（添加、删除、移动）

### 4.3 添加子件

#### 方式一：新建子件并添加到 BOM

适用于子件尚未创建的情况。

1. 在编辑模式下，点击 **"新建"（New）** 按钮
2. 在弹出的新建对话框中，填写子件信息：

| 字段 | 必填 | 说明 | 示例 |
|------|------|------|------|
| 编号（Number） | 是（手动编码时） | 按企业编码规则填写 | MZ-100-001 |
| 名称（Name） | 是 | 填写物料标准名称 | 动臂组件 |
| 类型（Type） | 是 | 选择物料分类 | 自制件/外购件 |
| 数量（Quantity） | 是 | 父件所需的子件数量 | 1 |
| 单位（Unit） | 否 | 默认 EA（件） | EA |

3. 点击 **"确定"（OK）** 完成创建
4. 新子件立即出现在 BOM 结构树中

#### 方式二：添加已有部件

适用于子件已在系统中存在的情况。

1. 在编辑模式下，点击 **"添加现有部件"（Add Existing）** 按钮
2. 在弹出的搜索对话框中：
   - 输入子件编号、名称或关键词
   - 可使用通配符 `*` 模糊搜索（如 `MZ-100-*`）
   - 支持按类型、状态等条件筛选
3. 选中目标部件，点击 **"添加"（Add）**
4. 在弹出的对话框中填写数量，点击 **"确定"（OK）**

#### 方式三：从 Excel 批量导入

适用于一次性搭建整个 BOM 结构。

1. 在编辑模式下，点击 **"从 Excel 导入"（Import from Excel）**
2. 下载 Excel 导入模板（如系统未提供模板，参考以下格式）：

**Excel 模板格式：**

| 层级 | 子件编号 | 子件名称 | 数量 | 单位 | 查找编号 | 备注 |
|------|---------|---------|------|------|---------|------|
| 1 | MZ-100-001 | 动臂组件 | 1 | EA | 1 | |
| 1 | MZ-100-002 | 铲斗组件 | 1 | EA | 2 | |
| 2 | MZ-100-003 | 铲斗油缸 | 1 | EA | 2.1 | |
| 2 | ST-M12X30 | 螺栓 M12×30 | 8 | EA | 2.2 | 标准件 |

3. 选择已填好的 Excel 文件上传
4. 系统自动解析文件并添加子件
5. 检查导入结果，确认所有子件已正确添加

#### 方式四：拖拽方式（替代方式）

1. 在浏览器的另一个标签页中搜索需要的部件
2. 将搜索结果中的部件拖拽到结构树的父节点上
3. 释放鼠标，在弹出的对话框中填写数量
4. 点击确定完成添加

### 4.4 设置数量与顺序

1. 选中某个子件，在右侧属性面板中修改 **"数量"（Quantity）**
   - 支持小数（如 0.5），适用于分摊数量
   - 支持整数和小数两种格式
2. 调整子件顺序：
   - **拖拽调整**：直接拖拽子件节点到目标位置
   - **上移/下移**：选中子件后点击 **"上移"（Move Up）**/**"下移"（Move Down）**
3. 设置 **"查找编号"（Find Number）**
   - 用于与工程图纸中的序号对应
   - 通常按 1, 2, 3... 顺序编号，也可使用层级编号（如 1.1, 1.2）
4. 设置 **"行号"（Line Number）**（如系统配置）
   - 用于与 ERP 系统对接

### 4.5 设置 BOM 视图

Windchill 支持多 BOM 视图，不同视图适用于不同业务场景：

| 视图 | 用途 | 说明 |
|------|------|------|
| 设计视图（Design） | EBOM | 默认视图，反映设计结构 |
| 制造视图（Manufacturing） | MBOM | 制造部门使用，可包含工艺信息 |
| 订单视图（Order） | OBOM | 按订单定制 |

切换视图：
1. 在结构标签页顶部选择 **"视图"（View）** 下拉菜单
2. 选择需要的 BOM 视图
3. 不同视图可以有不同的 BOM 结构

### 4.6 保存 BOM

1. 确认所有修改完成后，点击 **"保存"（Save）** 或 **"完成"（Done）**
   - 系统自动执行 BOM 校验（循环引用检查、完整性检查等）
   - 如无错误，系统自动执行 CheckIn（检入）
   - BOM 结构保存成功
2. 如果点击 **"完成"（Done）**，系统会提示：
   - "是否检入所有更改？" → 选择 **"是"**
   - 父部件版本会更新
3. 如发现错误，BOM 将保持编辑模式，错误信息会显示在提示区域

### 4.7 BOM 比较（差异分析）

1. 在结构标签页中，点击 **"比较"（Compare）** 按钮
2. 选择要比较的版本（当前版本 vs 历史版本 或 不同视图）
3. 系统生成差异报告，用不同颜色高亮显示：

| 颜色 | 含义 |
|------|------|
| 绿色 | 新增的子件 |
| 红色 | 删除的子件 |
| 黄色 | 属性变化的子件（数量、查找编号等） |

4. 可以导出比较报告为 PDF 或 Excel

---

## 5. knowagent 工具对接

本系统集成了 Windchill WRS OData API，可通过 knowagent 自动完成 BOM 操作。

### 5.1 查询 BOM 结构

通过 knowagent 查询指定物料的 BOM 明细：

```bash
# 查询物料编号为 0000000341 的 BOM
windchill_query_bom(part_number="0000000341")
```

返回数据示例：

```json
[
  {
    "ID": "OR:wt.part.WTPartUseLink:12345",
    "Quantity": 2,
    "FindNumber": "1",
    "Uses": {
      "Number": "0000000349",
      "Name": "液压油缸",
      "Version": "A.1"
    }
  },
  {
    "ID": "OR:wt.part.WTPartUseLink:12346",
    "Quantity": 4,
    "FindNumber": "2",
    "Uses": {
      "Number": "0000000350",
      "Name": "连接板",
      "Version": "A.1"
    }
  }
]
```

### 5.2 添加 BOM 子件

```bash
# 向父件 0000000341 添加子件 0000000349，数量为 1
windchill_add_bom_item(
    parent_number="0000000341",
    child_number="0000000349",
    quantity=1
)
```

自动流程：CheckOut 父件 → POST 创建 PartUse → CheckIn 父件

成功返回：

```json
{
  "success": true,
  "parent": "0000000341",
  "child": "0000000349",
  "quantity": 1
}
```

### 5.3 删除 BOM 子件

```bash
# 从父件 0000000341 中删除子件 0000000348
windchill_delete_bom_item(
    parent_number="0000000341",
    child_number="0000000348"
)
```

自动流程：CheckOut 父件 → DELETE PartUse → CheckIn 父件

成功返回：

```json
{
  "success": true,
  "parent": "0000000341",
  "child": "0000000348"
}
```

### 5.4 OData BOM 相关 Action 参考

| Action | 功能 | HTTP 方法 | 端点 |
|--------|------|-----------|------|
| GetPartsList | 获取汇总 BOM（含合计数量） | POST | `/Actions/GetPartsList` |
| GetPartStructure | 产品结构树（含路径信息） | POST | `/Actions/GetPartStructure` |
| GetBOM | 标准 BOM（指定导航条件） | POST | `/Actions/GetBOM` |
| DetectDiscrepancies | 检测差异（EBOM→MBOM） | POST | `/Actions/DetectDiscrepancies` |
| ResolveDiscrepancies | 解决差异 | POST | `/Actions/ResolveDiscrepancies` |
| PasteAsIs | 按原样粘贴结构 | POST | `/Actions/PasteAsIs` |
| NewDownstreamBranch | 新建下游分支 | POST | `/Actions/NewDownstreamBranch` |
| SplitAssemble | 拆分装配 | POST | `/Actions/SplitAssemble` |
| CreateEquivalenceLinks | 创建等效链接 | POST | `/Actions/CreateEquivalenceLinks` |

### 5.5 knowagent 知识检索

通过 knowagent 搜索 BOM 搭建相关知识：

```bash
# 检索 BOM 搭建相关文档
knowledge_retrieve(query="BOM搭建 操作步骤 子件添加")
```

---

## 6. 数据库排查语句

以下 SQL 查询可直接在 Windchill 数据库（Oracle/PostgreSQL）中执行，用于排查 BOM 相关问题。

### 6.1 查询基本 BOM 信息

```sql
-- 查询指定物料的 BOM 子件（通过 ID）
SELECT 
    link.ida3a5 AS parent_id,
    link.ida3b5 AS child_id,
    child.idanumber AS child_number,
    child.name AS child_name,
    child.versionida3a5 AS version,
    link.quantity,
    link.findnumber
FROM wnc12.wtpartusagelink link
JOIN wnc12.part child ON link.ida3b5 = child.ida3a5
JOIN wnc12.part parent ON link.ida3a5 = parent.ida3a5
WHERE parent.idanumber = '0000000341'
ORDER BY link.findnumber;
```

```sql
-- 查询 BOM 总数量（所有子件合计）
SELECT 
    link.ida3a5 AS parent_id,
    COUNT(*) AS total_items,
    SUM(link.quantity) AS total_quantity
FROM wnc12.wtpartusagelink link
JOIN wnc12.part parent ON link.ida3a5 = parent.ida3a5
WHERE parent.idanumber = '0000000341'
GROUP BY link.ida3a5;
```

### 6.2 查询多层 BOM（递归）

```sql
-- PostgreSQL 递归查询完整 BOM 结构（WINDCHILL 模式名：wnc12）
WITH RECURSIVE bom_cte AS (
    -- 根节点：目标物料
    SELECT 
        p.ida3a5 AS part_id,
        p.idanumber AS part_number,
        p.name AS part_name,
        CAST(p.name AS VARCHAR(4000)) AS path,
        0 AS level,
        1 AS qty_mult
    FROM wnc12.part p
    WHERE p.idanumber = '0000000341'
    
    UNION ALL
    
    -- 递归展开子件
    SELECT 
        child.ida3a5,
        child.idanumber,
        child.name,
        bom_cte.path || ' -> ' || child.name,
        bom_cte.level + 1,
        bom_cte.qty_mult * link.quantity
    FROM wnc12.wtpartusagelink link
    JOIN wnc12.part parent ON link.ida3a5 = parent.ida3a5
    JOIN wnc12.part child ON link.ida3b5 = child.ida3a5
    JOIN bom_cte ON parent.ida3a5 = bom_cte.part_id
    WHERE bom_cte.level < 10  -- 防止无限循环
)
SELECT * FROM bom_cte ORDER BY path;
```

### 6.3 排查 BOM 异常

```sql
-- 检查 BOM 循环引用
-- 现象：子件 ID 出现在祖先链中，形成循环
SELECT 
    link.ida3a5 AS parent_id,
    link.ida3b5 AS child_id,
    parent.idanumber AS parent_number,
    child.idanumber AS child_number
FROM wnc12.wtpartusagelink link
JOIN wnc12.part parent ON link.ida3a5 = parent.ida3a5
JOIN wnc12.part child ON link.ida3b5 = child.ida3a5
WHERE link.ida3b5 = link.ida3a5  -- 自引用
   OR EXISTS (
       SELECT 1 FROM wnc12.wtpartusagelink link2
       WHERE link2.ida3a5 = link.ida3b5
         AND link2.ida3b5 = link.ida3a5
   );
```

```sql
-- 检查孤立 BOM 条目（子件指向不存在的物料）
SELECT 
    link.ida3a5 AS parent_id,
    link.ida3b5 AS child_id,
    parent.idanumber AS parent_number
FROM wnc12.wtpartusagelink link
JOIN wnc12.part parent ON link.ida3a5 = parent.ida3a5
LEFT JOIN wnc12.part child ON link.ida3b5 = child.ida3a5
WHERE child.ida3a5 IS NULL;
```

```sql
-- 检查 BOM 数量异常
SELECT 
    link.ida3a5 AS parent_id,
    parent.idanumber AS parent_number,
    child.idanumber AS child_number,
    link.quantity
FROM wnc12.wtpartusagelink link
JOIN wnc12.part parent ON link.ida3a5 = parent.ida3a5
JOIN wnc12.part child ON link.ida3b5 = child.ida3a5
WHERE link.quantity IS NULL 
   OR link.quantity <= 0;
```

### 6.4 统计 BOM 数据量

```sql
-- BOM 总条目数
SELECT COUNT(*) AS total_bom_links FROM wnc12.wtpartusagelink;

-- 每个物料的 BOM 子件数统计
SELECT 
    parent.idanumber AS parent_number,
    parent.name AS parent_name,
    COUNT(*) AS child_count
FROM wnc12.wtpartusagelink link
JOIN wnc12.part parent ON link.ida3a5 = parent.ida3a5
GROUP BY parent.idanumber, parent.name
HAVING COUNT(*) > 100  -- 子件超过 100 的物料
ORDER BY child_count DESC;

-- 查询 BOM 深度大于 5 层的物料
WITH RECURSIVE depth_cte AS (...)
SELECT part_number, MAX(level) AS max_depth
FROM depth_cte
GROUP BY part_number
HAVING MAX(level) > 5;
```

### 6.5 用户 BOM 操作日志

```sql
-- 查询最近 BOM 变更记录（基于访问控制日志）
SELECT 
    act.timestamp,
    act.user_name,
    act.action,
    act.description
FROM wnc12.accesscontrollog act
WHERE act.classname = 'WTPartUsageLink'
  AND act.timestamp > SYSDATE - 30  -- 最近 30 天
ORDER BY act.timestamp DESC;
```

---

## 7. 常见问题与故障排查

### Q1：添加子件时报错"循环引用"（Cyclic Reference）

**现象**：尝试添加子件时，系统提示"检测到循环引用"。

**原因**：BOM 结构中存在循环引用，即 A 包含 B，B 又包含 A（或通过中间层级间接形成环）。

**解决方案**：
1. 确认要添加的部件不是当前父件的祖先节点
2. 通过 BOM 结构树展开查看层级关系
3. 使用以下 SQL 排查循环引用路径：

```sql
WITH RECURSIVE cycle_check AS (
    SELECT 
        link.ida3a5, link.ida3b5, 
        1 AS depth,
        CAST('' AS VARCHAR(4000)) AS path
    FROM wnc12.wtpartusagelink link
    WHERE link.ida3a5 = 'OR:wt.part.WTPart:12345'  -- 替换为实际父件 ID
    UNION ALL
    SELECT 
        link2.ida3a5, link2.ida3b5,
        cycle_check.depth + 1,
        cycle_check.path || ' -> ' || link2.ida3a5
    FROM wnc12.wtpartusagelink link2
    JOIN cycle_check ON link2.ida3a5 = cycle_check.ida3b5
    WHERE cycle_check.depth < 20
)
SELECT * FROM cycle_check 
WHERE ida3b5 = 'OR:wt.part.WTPart:12345';  -- 回到起点即循环引用
```

### Q2：数量支持小数吗？使用场景是什么？

**回答**：支持小数数量。

常见使用场景：
- **共用件分摊**：如一个螺栓用于 2 个孔位，但成本需要分摊到 2 个装配体，每个装配体数量填 0.5
- **按比例分配**：如配方类物料（油漆、胶水），按比例填写数量
- **长度/重量**：如线缆、管材按米计量（需设置单位为 m）

**限制**：请先确认 ERP 接口是否支持小数数量，如不支持请取整处理。

### Q3：如何查看 BOM 差异？

**操作方法**：
1. 在结构标签页，点击 **"比较"（Compare）** 按钮
2. 选择比较模式：

| 模式 | 适用场景 |
|------|---------|
| 版本间比较 | 同一物料不同版本间的 BOM 差异 |
| 视图间比较 | 设计视图与制造视图的 BOM 差异 |
| 物料间比较 | 不同物料号的 BOM 结构差异 |

3. 差异报告以颜色高亮显示（绿色=新增，红色=删除，黄色=修改）
4. 可导出为 PDF 或 Excel

**SQL 方式比较**：

```sql
-- 比较两个版本 BOM 差异
SELECT 
    COALESCE(v1.child_number, v2.child_number) AS child_number,
    COALESCE(v1.child_name, v2.child_name) AS child_name,
    v1.quantity AS version_A_qty,
    v2.quantity AS version_B_qty,
    CASE 
        WHEN v1.child_number IS NULL THEN '新增'
        WHEN v2.child_number IS NULL THEN '删除'
        WHEN v1.quantity != v2.quantity THEN '数量变化'
        ELSE '无变化'
    END AS diff_type
FROM 
    (SELECT child.idanumber AS child_number, child.name AS child_name, link.quantity
     FROM wnc12.wtpartusagelink link
     JOIN wnc12.part parent ON link.ida3a5 = parent.ida3a5
     JOIN wnc12.part child ON link.ida3b5 = child.ida3a5
     WHERE parent.idanumber = '0000000341'
       AND parent.versionida3a5 = 'A.1') v1
FULL OUTER JOIN
    (SELECT child.idanumber AS child_number, child.name AS child_name, link.quantity
     FROM wnc12.wtpartusagelink link
     JOIN wnc12.part parent ON link.ida3a5 = parent.ida3a5
     JOIN wnc12.part child ON link.ida3b5 = child.ida3a5
     WHERE parent.idanumber = '0000000341'
       AND parent.versionida3a5 = 'B.1') v2
ON v1.child_number = v2.child_number
ORDER BY diff_type, child_number;
```

### Q4：BOM 导入 Excel 格式不对怎么办？

**排查步骤**：
1. 确认 Excel 使用模板格式，不可自行修改列名
2. 确认所有必填字段已填写（子件编号、数量）
3. 确认子件编号在系统中已存在（如导入方式为"添加现有"）
4. 检查 Excel 文件编码（建议保存为 .xlsx 格式）
5. 确认 Excel 中无合并单元格

**常见错误**：

| 错误提示 | 原因 | 解决 |
|---------|------|------|
| "部件不存在" | 子件编号在系统中未找到 | 先创建物料，再导入 BOM |
| "数据格式错误" | 数量列包含非数字字符 | 检查数量列格式 |
| "列名不匹配" | Excel 列名与模板不一致 | 重新下载模板填写 |
| "版本冲突" | 父件正在被其他人编辑 | 等待其他人检入后再操作 |

### Q5：找不到"从 Excel 导入"按钮？

**可能原因**：
1. 当前用户没有批量导入权限 → 联系管理员赋予"BOM 导入"权限
2. 当前不是编辑模式 → 先点击"编辑"进入编辑模式
3. 产品库配置未启用导入功能 → 联系管理员检查产品库配置
4. 浏览器插件干扰 → 尝试禁用插件或更换浏览器

### Q6：BOM 编辑时提示"部件正被检出"（Already Checked Out）

**现象**：进入编辑模式时，弹窗提示"另一个用户已检出此部件"。

**原因**：其他用户先于你打开了编辑模式，且未检入。

**解决方案**：
1. 联系检出者要求检入
2. 管理员可以强制取消检出（CheckOut Override）

```bash
# knowagent 查看部件检出状态
windchill_query_part(part_number="0000000341")
# 返回信息中包含 latestVersion.checkoutInfo 字段
```

```sql
-- 数据库查询检出信息
SELECT 
    p.idanumber AS part_number,
    p.name AS part_name,
    checkout.lockinfo AS locked_by,
    checkout.locktime AS lock_time
FROM wnc12.part p
JOIN wnc12.partmaster pm ON p.ida3masterreference = pm.ida3a5
LEFT JOIN wnc12.lockinfo checkout ON p.ida3a5 = checkout.ida3a5
WHERE p.idanumber = '0000000341';
```

### Q7：BOM 搭建后如何发起变更发布？

BOM 搭建完成后，如需发布到正式环境（状态从"在制"变为"已发布"），需要经过变更管理流程：

1. 发起 **变更请求（Change Request）** → 审批
2. 创建 **变更通告（Change Notice）** → 将 BOM 修改作为变更操作
3. 审批通过后，BOM 自动生效

详细流程参见《[变更管理流程](Windchill-变更管理流程.md)》。

### Q8：BOM 搭建后部件状态不同步？

**现象**：已添加子件，但 BOM 结构中不显示，或显示为旧版本。

**原因**：
- 未保存/检入：BOM 修改未保存，仍处于编辑模式
- 版本缓存：浏览器缓存了旧的 BOM 结构
- 视图不一致：EBOM 视图中添加的子件在 MBOM 视图中不显示

**解决方案**：
1. 确认已检入（部件列表中的锁定图标消失）
2. 强制刷新浏览器（Ctrl+F5）
3. 检查当前查看的 BOM 视图是否正确

---

## 8. 验证检查清单

搭建 BOM 后，请逐项确认：

### 8.1 BOM 结构检查

- [ ] 所有子件已正确添加
- [ ] 子件数量与实际设计一致
- [ ] BOM 层级结构正确（深度不超过 10 层）
- [ ] 查找编号（Find Number）已设置且与图纸对应
- [ ] 没有循环引用
- [ ] 没有重复的子件条目

### 8.2 BOM 数据检查

- [ ] 每个子件都有有效的物料编号
- [ ] 所有子件状态为"已发布"（如适用）
- [ ] 物料单位设置正确
- [ ] 自定义属性（IBA）已填写（如适用）

### 8.3 BOM 导入检查（Excel 导入场景）

- [ ] Excel 模板格式正确
- [ ] 所有物料编号在系统中存在
- [ ] 导入日志无报错
- [ ] 导入后 BOM 结构树展开正常

### 8.4 BOM 版本检查

- [ ] 父件版本已更新（检入后版本号递增）
- [ ] 历史版本可正常查看
- [ ] BOM 比较功能可用

### 8.5 knowagent 验证

- [ ] `windchill_query_bom()` 可正确返回 BOM 数据
- [ ] BOM 搭建后系统自动更新成功
- [ ] knowagent 日志无异常报错

---

## 9. 相关文档

| 文档 | 说明 | 链接 |
|------|------|------|
| 创建物料操作手册 | 物料的创建和管理 | [Windchill-创建物料操作手册.md](Windchill-创建物料操作手册.md) |
| 变更管理流程 | BOM 变更的审批流程 | [Windchill-变更管理流程.md](Windchill-变更管理流程.md) |
| 零部件搜索指南 | 搜索和浏览零部件 | [Windchill-零部件搜索指南.md](Windchill-零部件搜索指南.md) |
| BOM 排查指南 | BOM 相关故障排查 | [Windchill-BOM排查指南.md](Windchill-BOM排查指南.md) |
| 产品结构导出指南 | 导出 BOM 到 Excel/PDF | [Windchill-产品结构导出指南.md](Windchill-产品结构导出指南.md) |
| ERP 集成排查指南 | BOM 与 ERP 对接 | [Windchill-ERP集成排查指南.md](Windchill-ERP集成排查指南.md) |
| OData 排查指南 | WRS OData 接口问题 | [Windchill-OData排查指南.md](Windchill-OData排查指南.md) |

### 版本历史

| 版本 | 日期 | 更新内容 | 作者 |
|------|------|---------|------|
| v1.0 | - | 初始版本 | - |
| v2.0 | 2026-06-24 | 补充架构说明、knowagent 工具、数据库排查语句、FAQ 扩展 | 知行 |
