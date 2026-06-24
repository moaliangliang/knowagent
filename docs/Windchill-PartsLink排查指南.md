# Windchill PartsLink / 分类排查指南

## 概述

- **文档编号**: PISX-SOP-SYS-XXX
- **版本**: A1
- **用途**: 排查 Windchill PartsLink 分类管理相关问题，包括分类节点不显示、属性加载失败、搜索无结果、分类索引异常、分类配置导入错误等场景。
- **适用人员**: 系统管理员、PLM 运维工程师
- **前置条件**:
  - 拥有 Windchill 系统管理员权限（站点/组织级别）
  - 可访问 MethodServer 命令行（SSH/RDP）
  - 了解分类管理的基本概念（分类节点、属性、分类模式 XSD）
  - 建议已阅读《Windchill-类型属性配置SOP》了解类型和属性的基本配置方法

## 相关 knowagent 工具

当前系统已集成以下与 PartsLink 分类相关的 knowagent 工具：

| 工具名称 | 功能 | 在对话中如何触发 |
|:--------|:-----|:----------------|
| `windchill_generate_class_xml` | 生成分类定义 XML 文件（节点+属性结构） | "生成分类XML" / "为分类创建XML" |
| `windchill_generate_type_xml` | 生成类型属性定义 XML | "生成属性XML" / "为类型添加属性" |
| `windchill_query_by_number` | 按物料编号查询 Windchill 物料 | "查物料 123456" |
| `windchill_create_part` | 创建 Windchill 物料（可指定分类） | "创建物料 xxx 分类为 yyy" |
| `windchill_query_logs` | 查询 Windchill 系统日志 | "查日志" / "查看MethodServer日志" |
| `windchill_view_log` | 查看日志文件内容（支持关键词搜索） | "看日志 xxx" / "搜索日志中的error" |

---

## 第 1 章：分类基础架构

### 1.1 分类系统的组成部分

Windchill PartsLink 分类系统由以下层级构成：

```
分类模式 (Classification Schema)
  └── 分类节点 (ClfNode) —— 树形结构，可多层嵌套
        └── 分类属性 (ClfAttribute) —— 节点下的属性定义
              └── 约束 (合法值列表、数据类型等)
```

### 1.2 配置文件与格式

分类定义通过 XML 文件导入，格式示例：

```xml
<?xml version="1.0" encoding="UTF-8"?>
<ClassificationSchema name="标准件分类">
  <Node name="螺栓" internalName="Bolt">
    <Attribute name="规格" internalName="Spec" dataType="STRING" description="螺栓规格"/>
    <Attribute name="长度" internalName="Length" dataType="DOUBLE"/>
    <Attribute name="材料" internalName="Material" dataType="STRING"/>
  </Node>
  <Node name="轴承" internalName="Bearing">
    <Attribute name="外径" internalName="OuterDiameter" dataType="DOUBLE"/>
    <Attribute name="内径" internalName="InnerDiameter" dataType="DOUBLE"/>
    <Attribute name="宽度" internalName="Width" dataType="DOUBLE"/>
  </Node>
</ClassificationSchema>
```

### 1.3 分类导入命令

```bash
# 导入分类定义文件
windchill LoadClassification 标准件分类.xml

# 导入后需要重启 MethodServer 使生效
windchill stop
windchill start
```

### 1.4 through knowagent

在 knowagent 对话中，可以直接要求生成分类 XML：

> "生成一个标准件分类，包含螺栓（规格、长度、材料属性）和轴承（外径、内径、宽度属性）"

系统自动生成对应的 XML 文件内容，上服务器执行 `LoadClassification` 即可。

---

## 第 2 章：分类节点不显示

### 2.1 现象

用户在分类浏览器中看不到部分或全部分类节点。

### 2.2 排查步骤

#### 步骤 1：确认分类 XML 已发布到运行时

检查 `wtclasses` 表中是否有分类节点数据：

```sql
-- 查询全部分类节点
SELECT id, internalname, classname, displayname, parentid, state
FROM wtclasses.clfnode
ORDER BY internalname;
```

如果结果为空，说明分类 XML 未成功导入。

#### 步骤 2：检查分类 XML 导入日志

```bash
# 查看 MethodServer 日志中与分类相关的错误
windchill viewlog methodserver.log | grep -i "classification\|LoadClassification\|clfnode"
```

或在 knowagent 中使用日志查询工具：

> "查看 MethodServer 日志中关于 classification 的错误"

#### 步骤 3：确认分类节点已发布

通过 OData API 检查分类节点列表：

```bash
# 使用 curl 查询分类根节点
curl -s -u "wcadmin:wcadmin" \
  "http://<host>:7380/Windchill/servlet/odata/v4/ClfStructure/ClfNodes" | \
  python3 -m json.tool
```

#### 步骤 4：检查用户权限

检查用户对分类节点的访问权限：

```sql
-- 查看分类节点的权限策略
SELECT p.oid, p.resource, p.permission, p.principal
FROM wtclasses.clfpolicy p
JOIN wtclasses.clfnode n ON p.oid = n.id
WHERE n.internalname = '<节点名称>';
```

确认用户所在用户组对目标分类节点有 READ 权限。

#### 步骤 5：验证分类节点状态

```sql
-- 检查分类节点的发布状态
SELECT id, internalname, displayname, TO_CHAR(publishdate, 'YYYY-MM-DD HH24:MI:SS') AS publish_date
FROM wtclasses.clfnode
WHERE state != 'PUBLISHED';
```

未发布的节点 (`state != 'PUBLISHED'`) 不会显示给用户。

#### 步骤 6：通过 knowagent 直接查询

> "查询 Windchill 分类节点列表"

系统将调用 `windchill_generate_class_xml` 相关的 OData API，通过 `ClfStructure/ClfNodes` 返回当前所有分类节点。

---

## 第 3 章：分类属性加载失败

### 3.1 现象

点击分类节点时属性面板空白或报错，属性无法正常显示。

### 3.2 排查步骤

#### 步骤 1：检查节点与属性的映射关系

```sql
-- 查询分类节点下的属性定义
SELECT a.id, a.internalname, a.displayname, a.datatype, a.nodeid
FROM wtclasses.clfattribute a
JOIN wtclasses.clfnode n ON a.nodeid = n.id
WHERE n.internalname = '<节点名称>'
ORDER BY a.sortorder;
```

#### 步骤 2：检查属性 XSD 文件

属性定义存储于分类 XSD 文件中，检查其完整性：

```bash
# 查找分类 XSD 文件位置
find <WindchillHome>/wtclasses -name "*.xsd" -o -name "*.xml" | grep -i classification
```

检查 XSD 文件语法是否正确：

```bash
xmllint --noout <分类XSD文件路径>
```

#### 步骤 3：检查属性数据类型兼容性

Windchill 分类属性支持的数据类型：

| 数据类型 | 说明 | 常见问题 |
|:---------|:-----|:---------|
| STRING | 字符串 | 无特别限制 |
| INTEGER | 整数 | 浮点值输入会报错 |
| DOUBLE | 浮点数 | 非法字符导致解析失败 |
| BOOLEAN | 布尔值 | 需使用 true/false |
| DATE | 日期 | 格式必须为 yyyy-MM-dd |

#### 步骤 4：验证属性合法性值（枚举/范围）

```sql
-- 查询属性的合法值列表
SELECT l.id, l.attributeid, l.legal_value, l.display_value
FROM wtclasses.clflegalvalue l
JOIN wtclasses.clfattribute a ON l.attributeid = a.id
WHERE a.internalname = '<属性名称>';
```

#### 步骤 5：检查内存/缓存问题

如果分类属性很多（数百个），MethodServer 可能因内存不足导致加载失败：

```bash
# 检查 MethodServer 堆内存使用
windchill status
# 查看 windchill/bin/setMethodStartEnv.bat/sh 中 -Xmx 参数
```

---

## 第 4 章：PartsLink 搜索无结果

### 4.1 现象

在分类浏览器中搜索时返回空结果，但分类树中有数据。

### 4.2 排查步骤

#### 步骤 1：检查分类索引状态

```sql
-- 查询分类索引状态
SELECT indexname, lastindexedtime, indexstatus, totaldocuments
FROM wtclasses.clfindexstatus
ORDER BY lastindexedtime DESC;
```

#### 步骤 2：重建分类索引

```bash
# 方式一：通过命令行重建全部分类索引
windchill LoadClassification -reindex

# 方式二：仅重建索引（不重新导入分类定义）
windchill wt.class.LoadClassification -reindex
```

或在 knowagent 中：

> "重建分类索引"

#### 步骤 3：检查 Solr 分类索引

如果使用 Solr 作为搜索后端（Windchill 12+ 默认），检查分类索引核心：

```bash
# 检查 Solr 中分类索引的核心状态
curl -s "http://<solr-host>:<port>/solr/admin/cores?action=STATUS&core=classification" | python3 -m json.tool
```

#### 步骤 4：验证节点分配

确认搜索的零部件已正确分配了分类节点：

```sql
-- 查询已分配分类的零部件
SELECT p.oid, p.ida3a5, n.internalname AS classification_node
FROM wtclasses.clfassignment a
JOIN wtclasses.clfnode n ON a.node_oid = n.id
JOIN wtpart.wtpart p ON a.part_oid = p.oid
WHERE n.internalname LIKE '%<节点关键字>%';
```

如果查询结果为空，说明零部件未分配分类，需要重新分配或批量分配。

#### 步骤 5：检查搜索配置

```bash
# 查看 PartsLink 搜索配置（windchill.properties 或 wt.properties）
grep -i "classification\|partslink\|search" <WindchillHome>/site.wt.properties
```

相关配置项：

| 配置项 | 说明 | 推荐值 |
|:-------|:-----|:-------|
| `wt.classification.search.enable` | 启用分类搜索 | true |
| `wt.classification.search.solr.enable` | 启用 Solr 分类搜索 | true |
| `wt.partslink.search.maxresults` | 最大搜索结果数 | 1000 |

---

## 第 5 章：分类导入错误与 FAQ

### 5.1 常见问题

#### Q1: 导入分类 XML 时报 "Invalid XML schema"

**可能原因**:
- XML 格式不正确，缺少根元素或命名空间错误
- internalName 包含非法字符（如中文、空格、特殊符号）
- 属性 dataType 使用了不支持的类型

**解决方法**:
```bash
# 用 xmllint 验证 XML 格式
xmllint --noout --schema <WindchillHome>/wtclasses/xsd/ClassificationSchema.xsd 分类文件.xml
```

internalName 只允许使用英文、数字和下划线，不要用中文或空格。

#### Q2: 导入成功后分类树为空

**可能原因**:
- LoadClassification 导入时未带 `-publish` 参数
- 分类节点虽已导入，但未发布

**解决方法**:

通过命令行重新发布：
```bash
# 导入并发布
windchill LoadClassification 分类文件.xml -publish

# 单独发布已有分类
windchill LoadClassification -publish
```

#### Q3: 用户看不到某些分类节点

**可能原因**:
- 节点未发布（state != PUBLISHED）
- 用户/用户组对该节点没有 READ 权限
- 分类管理的可见性策略（Visibility Policy）限制了节点

**解决方法**:

检查权限策略：
```sql
-- 查看分类权限矩阵
SELECT p.principal, p.resource, p.permission
FROM wtclasses.clfpolicy p
WHERE p.principal = '<用户组名称>';
```

#### Q4: 搜索时某些属性不出现在筛选条件中

**可能原因**:
- 分类属性的 `searchable` 标志未设为 true
- 分类索引未包含该属性

**解决方法**:

重新导入时需要确保属性定义中有 `<Property name="searchable" value="true"/>`：

```xml
<Attribute name="规格" internalName="Spec" dataType="STRING">
  <Property name="searchable" value="true"/>
  <Property name="label" value="规格"/>
</Attribute>
```

然后重建索引：
```bash
windchill LoadClassification -reindex
```

#### Q5: 分类属性值保存失败

**可能原因**:
- 属性值与数据类型不匹配（如 DOUBLE 属性输入了文字）
- 分类上有必填约束（required=true）但未填写
- 分类属性约束（合法值范围）不满足

**解决步骤**:
1. 检查输入的属性值是否符合数据类型
2. 检查属性是否有合法值约束：

```sql
-- 查看属性的合法值约束
SELECT a.displayname, l.legal_value, l.display_value
FROM wtclasses.clflegalvalue l
JOIN wtclasses.clfattribute a ON l.attributeid = a.id
WHERE a.internalname = '<属性名称>';
```

#### Q6: LoadClassification 命令报 ORA-00001 唯一约束冲突

**原因**: 分类节点的 internalName 已存在（重复导入导致）。

**解决方法**:
- 删除已存在的节点后重新导入
- 或使用 `-merge` 参数合并导入

```bash
# 使用 merge 模式导入（合并现有分类定义）
windchill LoadClassification 分类文件.xml -merge
```

#### Q7: 分类树展开极慢

**可能原因**:
- 分类节点过多（单级超过 1000 个节点）
- 数据库统计信息过期
- 分类表索引缺失

**解决方法**:
```sql
-- 更新分类表统计信息
EXEC DBMS_STATS.GATHER_TABLE_STATS('WCCLASSES', 'CLFNODE');
EXEC DBMS_STATS.GATHER_TABLE_STATS('WCCLASSES', 'CLFATTRIBUTE');

-- 检查分类表索引
SELECT index_name, table_name, uniqueness
FROM dba_indexes
WHERE table_name IN ('CLFNODE', 'CLFATTRIBUTE', 'CLFASSIGNMENT');
```

---

## 第 6 章：数据库排查命令汇总

### 6.1 常用分类表结构

| 表名 | Schema | 说明 |
|:-----|:-------|:-----|
| `CLFNODE` | WCCLASSES | 分类节点表 |
| `CLFATTRIBUTE` | WCCLASSES | 分类属性表 |
| `CLFASSIGNMENT` | WCCLASSES | 零部件-分类分配表 |
| `CLFPOLICY` | WCCLASSES | 分类权限策略表 |
| `CLFLEGALVALUE` | WCCLASSES | 属性合法值表 |
| `CLFINDEXSTATUS` | WCCLASSES | 分类索引状态表 |

### 6.2 诊断 SQL 脚本

```sql
-- 1. 列出全部分类节点及其子节点数量
SELECT
  n.id,
  n.internalname,
  n.displayname,
  n.state,
  n.sortorder,
  (SELECT COUNT(*) FROM wtclasses.clfnode c WHERE c.parentid = n.id) AS child_count,
  (SELECT COUNT(*) FROM wtclasses.clfattribute a WHERE a.nodeid = n.id) AS attr_count
FROM wtclasses.clfnode n
WHERE n.parentid IS NULL
ORDER BY n.sortorder;

-- 2. 查找未分配任何零部件的孤立分类节点
SELECT n.id, n.internalname, n.displayname
FROM wtclasses.clfnode n
WHERE n.id NOT IN (SELECT DISTINCT node_oid FROM wtclasses.clfassignment)
AND n.state = 'PUBLISHED';

-- 3. 统计各分类节点下的零部件数量
SELECT n.internalname, n.displayname, COUNT(a.oid) AS part_count
FROM wtclasses.clfnode n
LEFT JOIN wtclasses.clfassignment a ON n.id = a.node_oid
GROUP BY n.internalname, n.displayname
ORDER BY part_count DESC;

-- 4. 检查分类索引健康状况
SELECT indexname, indexstatus, totaldocuments, queueddocuments,
       TO_CHAR(lastindexedtime, 'YYYY-MM-DD HH24:MI:SS') AS last_indexed,
       TO_CHAR(nextindexedtime, 'YYYY-MM-DD HH24:MI:SS') AS next_index
FROM wtclasses.clfindexstatus;

-- 5. 查找属性名重复的节点
SELECT n.internalname, a.internalname, a.displayname, COUNT(*) AS cnt
FROM wtclasses.clfattribute a
JOIN wtclasses.clfnode n ON a.nodeid = n.id
GROUP BY n.internalname, a.internalname, a.displayname
HAVING COUNT(*) > 1;
```

### 6.3 日志配置

如需详细分类调试日志，在 `log4j.properties` 或 Windchill 日志配置中添加：

```properties
# PartsLink/Classification 调试日志
log4j.logger.wt.classification=DEBUG
log4j.logger.wt.clf=DEBUG
log4j.logger.wt.partslink=DEBUG
```

---

## 第 7 章：验证检查清单

完成排查后，逐项验证：

- [ ] 分类节点在分类浏览器中正常展开显示
- [ ] 分类节点属性面板正常加载，属性值可编辑
- [ ] PartsLink 分类搜索返回正确结果
- [ ] 新建零部件时可选择到正确的分类节点
- [ ] 已有零部件的分类分配在修改后可保存
- [ ] 分类索引状态显示为 COMPLETED（无排队文档）
- [ ] MethodServer 日志中无 classifiation/partsLink 相关 ERROR
- [ ] 不同权限角色的用户能看到各自应有节点（权限策略验证）
- [ ] 分类属性值的合法值约束正常工作（下拉框/验证）

---

## 参考资料

1. PTC Help Center「Troubleshooting PartsLink」
   https://support.ptc.com/help/windchill/wc111_hc/whc_zh_CN/Windchill_Help_Center/WCClassAdmin_TroubleshootTipsTechs.html

2. PTC Help Center「Classification Administration」
   https://support.ptc.com/help/windchill/wc111_hc/whc_zh_CN/Windchill_Help_Center/WCClassAdmin.html

3. 《Windchill-类型属性配置SOP》 — 自定义类型和 IBA 属性配置

4. 《Windchill-Solr索引排查指南》 — 如果分类搜索使用 Solr 后端时索引异常

5. 《Windchill-零部件搜索指南》 — 零部件搜索与分类搜索的配合使用
