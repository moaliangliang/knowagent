# Windchill 类型与属性管理配置 SOP

> **适用范围**: Windchill PDMLink 11.x / 12.x  
> **目标读者**: PLM 系统管理员、实施顾问  
> **更新日期**: 2026-06-24  
> **版本**: v2.0

---

## 目录

1. [架构原理](#1-架构原理)
2. [七种配置方式](#2-七种配置方式)
   - [方式一：通过 Windchill Type Definition Manager (TDM) 客户端配置](#方式一通过-windchill-type-definition-manager-tdm-客户端配置)
   - [方式二：通过 Windchill Business Admin Console (Windchill 网页) 配置](#方式二通过-windchill-business-admin-console-windchill-网页配置)
   - [方式三：通过 Windchill Business Admin Console (Windchill 网页) 配置枚举](#方式三通过-windchill-business-admin-console-windchill-网页配置枚举)
   - [方式四：通过 Info\*Engine 任务 (REST/WTAdmin) 配置](#方式四通过-infoengine-任务-restwtadmin-配置)
   - [方式五：通过 Windchill Shell (Windchill CLI) 配置](#方式五通过-windchill-shell-windchill-cli-配置)
   - [方式六：全局枚举配置 (Global Enumeration)](#方式六全局枚举配置-global-enumeration)
   - [方式七：软类型约束配置 (Soft Type Constraints)](#方式七软类型约束配置-soft-type-constraints)
3. [数据库查询与排查](#3-数据库查询与排查)
4. [FAQ — 常见问题与排查](#4-faq--常见问题与排查)
5. [验证检查清单](#5-验证检查清单)
6. [最佳实践](#6-最佳实践)
   - [规划阶段](#61-规划阶段)
   - [实施阶段](#62-实施阶段)
   - [运维阶段](#63-运维阶段)
   - [安全建议](#64-安全建议)
7. [回滚方案](#7-回滚方案)
8. [knowagent 工具集成](#8-knowagent-工具集成)

---

## 1. 架构原理

### 1.1 类型系统概念

Windchill 的类型系统分为三类：

| 类型类别 | 说明 | 示例 |
|---|---|---|
| **硬类型 (Hard Type)** | 系统内置类型，不可删除，部分属性不可修改 | `wt.part.WTPart`, `wt.doc.WTDocument` |
| **软类型 (Soft Type)** | 用户自定义子类型，可自由添加/修改/删除属性 | `com.acme.MyPart` |
| **IBA (Information Based Attribute)** | 附加属性，挂在硬类型或软类型上的自定义字段 | `Material`, `HeatTreatment` |

### 1.2 属性数据类型对照表

| Windchill 数据类型 | 说明 | 对应 Java 类型 | 数据库字段类型 |
|---|---|---|---|
| `STRING` | 字符串 | `java.lang.String` | `VARCHAR2(2000)` |
| `BOOLEAN` | 布尔值 | `java.lang.Boolean` | `CHAR(1)` |
| `INTEGER` | 整数 | `java.lang.Integer` | `INTEGER` |
| `REAL` | 浮点数 | `java.lang.Double` | `FLOAT` |
| `DATE` | 日期时间 | `java.util.Date` | `TIMESTAMP` |
| `URL` | URL 链接 | `java.net.URL` | `VARCHAR2(2000)` |
| `LONG_STRING` | 长文本 | `java.lang.String` | `CLOB` |
| `ENUMERATED` | 枚举（单选） | 自定义 | `INTEGER`（内部值） |
| `ENUMERATED_LIST` | 枚举（多选） | 列表 | 关联表 |
| `REFERENCE` | 对象引用 | `wt.fc.ObjectReference` | `ID A2A2` |

### 1.3 数据流向图

```
管理端配置
  │
  ├── TDM Client ────→ 生成 XML ────→ Windchill Method Server ────→ Oracle/PostgreSQL
  │                                                                       │
  ├── Web Console ───→ REST API ─────→ Windchill Method Server ────→     │
  │                                                                       │
  ├── Info*Engine ───→ WTAdmin API ──→ Windchill Method Server ────→     │
  │                                                                       │
  └── Windchill Shell → WTAdmin API ──→ Windchill Method Server ────→    │
                                                                          │
用户操作 ───────────────────────────────────────────────────────────→ Windchill Method Server ────→ 数据库
  │                                                                                 │
  └── 新建/编辑/查询────────────────────────────────────────────────────────────→       │
                                                                                          │
Windchill 访问控制 ──────────→ 检索属性可见性/可编辑性配置 ─────────────────────────→ 约束生效
```

### 1.4 生效机制

1. **类型定义配置**存储在 Windchill 数据库的 `TypeDefinition` 表中
2. **属性定义**存储在 `PropertyDefinition` 表中
3. **IBA（附加属性）**通过 `IBAHolder` 接口实现，存储在 `WTPart`, `WTDocument` 等业务表的附加属性字段或 `WTypeDefinitionAttribute` 表中
4. 软类型本质上是在 `TypeDefinition` 表中增加一条记录，并关联其父类型
5. **约束 (Constraint)** 控制属性在特定上下文中的可见性、可编辑性、必填性
6. **OIR (Object Initialization Rule)** 控制创建新对象时的默认值、属性约束
7. 配置变更需要执行以下操作之一才能在生产环境生效：
   - **Method Server 重启**（强制刷新类型缓存）
   - **执行 `wtadmin refresh`**（软刷新类型定义缓存）
   - **等待缓存超时**（默认 30 分钟，取决于 `wt.cache.service` 配置）

---

## 2. 七种配置方式

### 方式一：通过 Windchill Type Definition Manager (TDM) 客户端配置

#### 适用场景
- 首次创建大量类型和属性时的批量配置
- 需要从现有的 XML 文件导入类型定义
- 离线/无 UI 环境下的类型管理

#### 前置条件
- 已安装 Windchill TDM 客户端（通常位于 `Windchill/bin/tdm`）
- 本地有可访问的 XML 目录（例如 `Windchill/site/sb`）
- 拥有 系统管理员 权限

#### 操作步骤

1. **准备 XML 文件**

   创建类型定义 XML（示例文件 `type_def_my_part.xml`）：

   ```xml
   <?xml version="1.0" encoding="UTF-8"?>
   <UIFramework xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
                xmlns:windchill="http://www.ptc.com/windchill"
                xsi:noNamespaceSchemaLocation="UIFramework.xsd">
   
     <!-- 定义软类型 -->
     <TypeDefinition type="com.acme.MyPart"
                     parent="wt.part.WTPart"
                     className="wt.part.WTPart"
                     version="1.0">
       <Description xml:lang="en">自定义零件类型 - MyPart</Description>
       <Description xml:lang="zh">自定义零件类型 - MyPart</Description>
       
       <!-- 定义属性 -->
       <PropertyDefinition name="Material"
                           javaType="String"
                           dataType="STRING"
                           defaultValue="未指定">
         <Description xml:lang="en">材料</Description>
         <Description xml:lang="zh">材料</Description>
       </PropertyDefinition>
   
       <PropertyDefinition name="HeatTreatment"
                           javaType="String"
                           dataType="STRING"
                           defaultValue="未指定">
         <Description xml:lang="en">热处理方式</Description>
         <Description xml:lang="zh">热处理方式</Description>
       </PropertyDefinition>
   
       <PropertyDefinition name="Weight"
                           javaType="Double"
                           dataType="REAL"
                           defaultValue="0.0">
         <Description xml:lang="en">重量 (kg)</Description>
         <Description xml:lang="zh">重量 (kg)</Description>
       </PropertyDefinition>
   
     </TypeDefinition>
   
     <!-- 定义属性可见性约束 -->
     <PropertyDefinitionConstraint type="com.acme.MyPart"
                                    property="Material"
                                    view="EDIT"
                                    visible="true"
                                    editable="true"
                                    required="false">
       <Role name="Administrator" visible="true" editable="true"/>
       <Role name="Designer" visible="true" editable="true"/>
       <Role name="Viewer" visible="true" editable="false"/>
     </PropertyDefinitionConstraint>
   
     <PropertyDefinitionConstraint type="com.acme.MyPart"
                                    property="HeatTreatment"
                                    view="EDIT"
                                    visible="true"
                                    editable="true"
                                    required="false"/>
   
     <PropertyDefinitionConstraint type="com.acme.MyPart"
                                    property="Weight"
                                    view="EDIT"
                                    visible="true"
                                    editable="true"
                                    required="false"/>
   </UIFramework>
   ```

2. **启动 TDM 客户端**

   ```bash
   # 进入 Windchill shell
   cd /ptc/Windchill
   source ./Windchill env       # 加载环境变量
   
   # 启动 TDM 客户端（有 GUI）
   ./bin/tdm/tdm.sh            # Linux
   .\bin\tdm\tdm.bat           # Windows
   ```

3. **导入 XML 文件**

   - 在 TDM 客户端界面中，选择 `File > Import > Type Definition`
   - 选择之前准备好的 XML 文件
   - 检查导入日志，确认无错误

4. **验证配置**

   - 在 TDM 中展开 `Type Definitions`，找到 `com.acme.MyPart`
   - 双击查看属性列表，确认 `Material`, `HeatTreatment`, `Weight` 已存在
   - 检查约束设置是否正确

5. **导出配置文件**（备份）

   - 选择 `File > Export > Type Definition`
   - 选择 `com.acme.MyPart`
   - 保存 XML 文件作为版本管理依据

#### constraints 定义补充说明

定义约束时还可以使用更细粒度的视图控制：

```xml
<!-- 不同视图下的约束配置 -->
<PropertyDefinitionConstraint type="com.acme.MyPart" property="Material">
  <!-- 编辑视图（新建/编辑页面） -->
  <View name="EDIT" visible="true" editable="true" required="true"/>
  <!-- 表格视图（列表页） -->
  <View name="TABLE" visible="true" editable="false" required="false"/>
  <!-- 详情视图（信息页面） -->
  <View name="VIEW" visible="true" editable="false" required="false"/>
  
  <!-- 角色级约束（覆盖视图设置） -->
  <Role name="Administrator" visible="true" editable="true"/>
  <Role name="Designer" visible="true" editable="true"/>
  <Role name="Viewer" visible="true" editable="false"/>
</PropertyDefinitionConstraint>
```

#### knowagent 调用示例

```
导入类型定义 XML /ptc/Windchill/site/sb/type_def_my_part.xml
```

```json
{
  "after_import": [
    "检查导入日志中是否有错误或警告信息",
    "如导入失败，检查 XML 格式和命名空间是否正确"
  ]
}
```

---

### 方式二：通过 Windchill Business Admin Console (Windchill 网页) 配置

#### 适用场景
- 新增少量属性或修改已有属性的快速配置
- 不需要批量操作的日常管理
- 适合 web 界面友好的操作

#### 前置条件
- 拥有 系统管理员 角色权限
- 可访问 Windchill 网页端

#### 操作步骤

1. **登录 Windchill 网页**
   - 访问 `http://<你的 Windchill 服务器>/Windchill`
   - 使用系统管理员账号登录

2. **进入类型管理**

   ```
   站点 > 实用程序 > 类型和属性管理
   ```
   或直接在浏览器打开（视版本而定）：
   ```
   http://<服务器>/Windchill/netmarkets/jsp/typeandattributemanagement/typeAndAttributeManagement.jsp
   ```

3. **创建或编辑类型**

   - 在类型列表中找到 `WTPart`，点击展开
   - 右键点击 `WTPart`，选择 **新建子类型**
   - 输入名称：`MyPart`

4. **添加属性**

   - 选中 `MyPart`，点击 **新建属性**
   - 填写属性信息：

     | 字段 | 值 |
     |---|---|
     | 内部名称 | `Material` |
     | 显示名称 | `材料` |
     | 数据类型 | `字符串` |
     | 默认值 | `未指定` |
     | 描述 | `零件材料信息` |

   - 点击 **确定**

5. **重复上一步**分别添加 `HeatTreatment`（热处理方式）、`Weight`（重量）

6. **设置约束（Conditions）**

   - 选中 `MyPart` 下的 `Material` 属性
   - 点击 **编辑条件**
   - 在不同视图中勾选：
     - `EDIT` 视图：可见 + 可编辑
     - `TABLE` 视图：可见
   - 按角色配置：
     - `Administrator`：可见 + 可编辑
     - `Designer`：可见 + 可编辑
     - `Viewer`：可见，只读

7. **保存并发布**

   - 点击 **保存**
   - 点击 **发布**（publish），将配置写入数据库

8. **如需让变更在浏览器立即生效**，可手动清除服务端缓存：

   ```bash
   # 通过 Windchill shell 执行
   windchill wtadmin refresh
   ```

#### knowagent 调用示例

```
在 Windchill 网页中为 WTPart 的子类型 MyPart 添加 STRING 类型属性 "SurfaceTreatment"，默认值为 "无"
```

```json
{
  "if_web_ui_not_accessible": "回退到 XML 导入方式或 Windchill Shell 方式",
  "if_publish_fails": "检查是否有未保存的冲突，或尝试以管理员身份重新登录后再发布"
}
```

---

### 方式三：通过 Windchill Business Admin Console (Windchill 网页) 配置枚举

#### 适用场景
- 为属性提供下拉选项（单选/多选）
- 枚举值需要经常维护更新

#### 前置条件
- 同方式二

#### 操作步骤

1. **进入类型和属性管理**
   - 按照方式二的步骤进入 `类型和属性管理`

2. **准备枚举列表**

   - 在左侧导航栏选择 **枚举（Enumerations）**

3. **新建枚举定义**

   - 点击 **新建枚举**
   - 填写：

     | 字段 | 值 |
     |---|---|
     | 内部名称 | `materialEnum` |
     | 显示名称 | `材料枚举` |
     | 数据类型 | `INTEGER`（存储内部值） |

4. **添加枚举值**

   - 点击 **添加值**

     | 内部值 | 显示值 |
     |---|---|
     | 0 | `未指定` |
     | 1 | `45#钢` |
     | 2 | `Q235` |
     | 3 | `304不锈钢` |
     | 4 | `铝合金6061` |

   - 点击 **确定**

5. **将枚举关联到属性**

   - 回到 `MyPart` 类型
   - 新建属性（或编辑已有属性）
   - 数据类型选择 **枚举**
   - 枚举定义选择 `materialEnum`
   - 保存并发布

6. **设置枚举属性的约束**

   - 约束设置与普通属性一致
   - 可选：设置 `required="true"` 使该字段必填

#### 枚举默认值设置

在 `OIR (Object Initialization Rule)` 或直接通过 `setDefaultValue` 配置，属性定义中设置 `defaultValue`（如 `defaultValue="0"`）。

---

### 方式四：通过 Info\*Engine 任务 (REST/WTAdmin) 配置

#### 适用场景
- 自动化脚本集成
- CI/CD 流水线
- 无界面服务端环境

#### 前置条件
- 拥有 WTAdmin 权限
- 可使用 REST 客户端或 Info\*Engine 管理工具
- Windchill REST Services 已启用

#### 操作步骤

1. **创建 Info\*Engine 服务**
   在 Windchill 服务器 `codebase/WEB-INF` 下创建 `<任务名>.xml` 文件。

2. **编写 Info\*Engine 任务 XML**

   ```xml
   <?xml version="1.0" encoding="UTF-8"?>
   <!DOCTYPE Service SYSTEM "service.dtd">
   <Service name="CreateMyPartType" version="1.0">
   
     <ServiceContext>
       <parameter name="user" value="wcadmin"/>
       <parameter name="password" value="password"/>
     </ServiceContext>
   
     <!-- 1. 创建软类型定义 -->
     <ServiceTask name="createTypeDefinition" 
                  serviceClass="wt.admin.TypeDefinitionHelper">
       <appendage name="TypeName" value="com.acme.MyPart"/>
       <appendage name="ParentType" value="wt.part.WTPart"/>
       <appendage name="CreateDefaultConstraints" value="true"/>
     </ServiceTask>
   
     <!-- 2. 添加属性 -->
     <ServiceTask name="addMaterialProperty"
                  serviceClass="wt.admin.TypeDefinitionHelper">
       <appendage name="TypeName" value="com.acme.MyPart"/>
       <appendage name="PropertyName" value="Material"/>
       <appendage name="JavaType" value="String"/>
       <appendage name="DataType" value="STRING"/>
       <appendage name="DefaultValue" value="未指定"/>
     </ServiceTask>
   
     <ServiceTask name="addHeatTreatmentProperty"
                  serviceClass="wt.admin.TypeDefinitionHelper">
       <appendage name="TypeName" value="com.acme.MyPart"/>
       <appendage name="PropertyName" value="HeatTreatment"/>
       <appendage name="JavaType" value="String"/>
       <appendage name="DataType" value="STRING"/>
       <appendage name="DefaultValue" value="未指定"/>
     </ServiceTask>
   
   </Service>
   ```

3. **执行 Info\*Engine 任务**

   ```bash
   # 方法 1：使用 Windchill 命令
   windchill com.ptc.windchill.enterprise.util.InfoEngineTaskRunner
           -file CreateMyPartType.xml
   
   # 方法 2：使用 REST API 调用
   curl -X POST http://server/Windchill/servlet/InfoEngineTaskRunner \
        -H "Content-Type: application/xml" \
        -d @CreateMyPartType.xml
   ```

4. **验证**

   ```bash
   # 检查类型是否已创建
   windchill wtadmin typecom com.acme.MyPart
   ```

#### knowagent 调用示例

```
创建 Info*Engine 任务来为 WTPart 子类型 MyPart 添加 REAL 类型属性 "SurfaceArea"
```

---

### 方式五：通过 Windchill Shell (Windchill CLI) 配置

#### 适用场景
- 无 web 界面的服务器环境
- 批量操作和脚本化配置
- 运维人员习惯命令行

#### 前置条件
- SSH/RDP 访问 Windchill 应用服务器
- 操作系统登录用户已配置 Windchill 环境变量
- 拥有文件系统写入权限

#### 操作步骤

1. **登录 Windchill 服务器**

   ```bash
   ssh wcadmin@windchill-server
   ```

2. **进入 Windchill shell**

   ```bash
   cd /ptc/Windchill   # 替换为实际安装路径
   
   # Linux
   source ./Windchill.env
   
   # Windows 在 Windchill shell 内执行
   Windchill\bin\Windchill.exe
   ```

3. **创建类型定义 XML**

   ```bash
   cd /ptc/Windchill/site/sb
   vi create_my_part_type.xml
   ```

   将方式一的完整 XML 内容粘贴到此文件。

4. **导入类型**

   ```bash
   # 使用 TDM 后台方式导入
   windchill com.ptc.windchill.enterprise.util.TypeDefinitionImporter
           -file /ptc/Windchill/site/sb/create_my_part_type.xml
           -user wcadmin
           -password yourpassword
   ```

5. **验证导入日志**

   ```bash
   # 查看导入日志
   tail -100 /ptc/Windchill/logs/type_definition_import.log
   
   # 或查看标准输出中的日志
   windchill com.ptc.windchill.enterprise.util.TypeDefinitionImporter
           -file /ptc/Windchill/site/sb/create_my_part_type.xml 2>&1 | tee import.log
   ```

6. **检查类型定义**

   ```bash
   # 列出所有类型
   windchill wtadmin typels
   
   # 查看特定类型详情
   windchill wtadmin typecom com.acme.MyPart
   ```

7. **刷新缓存**

   ```bash
   windchill wtadmin refresh
   ```

#### 查看属性定义的附加命令

```bash
# 列出类型下的所有属性
windchill wtadmin propls com.acme.MyPart

# 查看属性的详细定义
windchill wtadmin propcom com.acme.MyPart Material
```

#### knowagent 调用示例

```
通过 Windchill CLI 为 MyPart 类型添加一个 ENUMERATED 属性 "Status"
枚举值: 0-设计中, 1-审核中, 2-已发布, 3-已作废
```

---

### 方式六：全局枚举配置 (Global Enumeration)

#### 适用场景
- 多个类型共用同一套枚举值（如状态、材料类别）
- 标准化的枚举管理，一处修改全局生效

#### 前置条件
- 拥有 系统管理员 角色权限
- 了解枚举的两种类型：
  - 本地枚举：挂载在特定类型上
  - 全局枚举：独立定义，可被任意类型引用

#### 操作步骤

1. **准备全局枚举 XML**

   ```xml
   <?xml version="1.0" encoding="UTF-8"?>
   <UIFramework xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
                xmlns:windchill="http://www.ptc.com/windchill"
                xsi:noNamespaceSchemaLocation="UIFramework.xsd">
   
     <!-- 全局枚举定义 -->
     <EnumerationDefinition name="global.MaterialCategory"
                            description="材料类别枚举"
                            datatype="INTEGER">
       <EnumerationValue value="0" display="未指定"/>
       <EnumerationValue value="1" display="碳素钢"/>
       <EnumerationValue value="2" display="合金钢"/>
       <EnumerationValue value="3" display="不锈钢"/>
       <EnumerationValue value="4" display="铝合金"/>
       <EnumerationValue value="5" display="铜合金"/>
       <EnumerationValue value="6" display="塑料"/>
       <EnumerationValue value="7" display="复合材料"/>
     </EnumerationDefinition>
   
     <!-- 全局枚举定义 - 状态枚举 -->
     <EnumerationDefinition name="global.PartStatus"
                            description="零件状态枚举"
                            datatype="INTEGER">
       <EnumerationValue value="0" display="设计中"/>
       <EnumerationValue value="1" display="审核中"/>
       <EnumerationValue value="2" display="已发布"/>
       <EnumerationValue value="3" display="已作废"/>
     </EnumerationDefinition>
   
     <!-- 在类型中引用全局枚举 -->
     <TypeDefinition type="com.acme.MyPart"
                     parent="wt.part.WTPart"
                     className="wt.part.WTPart"
                     version="1.0">
       <Description xml:lang="en">Custom Part Type</Description>
       <Description xml:lang="zh">自定义零件类型</Description>
   
       <!-- 引用全局枚举 -->
       <PropertyDefinition name="MaterialCategory"
                           javaType="String"
                           dataType="ENUMERATED"
                           enumerationDefinition="global.MaterialCategory"
                           defaultValue="0">
         <Description xml:lang="en">Material Category</Description>
         <Description xml:lang="zh">材料类别</Description>
       </PropertyDefinition>
   
       <PropertyDefinition name="PartStatus"
                           javaType="String"
                           dataType="ENUMERATED"
                           enumerationDefinition="global.PartStatus"
                           defaultValue="0">
         <Description xml:lang="en">Part Status</Description>
         <Description xml:lang="zh">零件状态</Description>
       </PropertyDefinition>
     </TypeDefinition>
   
   </UIFramework>
   ```

2. **导入 XML**

   ```bash
   windchill com.ptc.windchill.enterprise.util.TypeDefinitionImporter
           -file /ptc/Windchill/site/sb/global_enum_definition.xml
   ```

3. **验证**

   访问 Windchill 网页，检查 MyPart 类型的 MaterialCategory 和 PartStatus 下拉选项是否正常显示。

4. **更新全局枚举**

   只需修改枚举定义 XML 中的条目，重新导入即可更新所有引用该枚举的类型。

#### knowagent 调用示例

```
创建一个全局枚举 "global.SupplierStatus"，包含 0-待评估, 1-合格, 2-不合格, 3-暂停供货
然后在 MyPart 类型上添加对该枚举的引用
```

---

### 方式七：软类型约束配置 (Soft Type Constraints)

#### 适用场景
- 控制属性在不同生命周期状态下的可见性/可编辑性
- 控制属性在不同组织/上下文中是否显示
- 高级条件约束

#### 前置条件
- 已完成类型和属性定义
- 了解 Windchill 约束模型（视图约束、角色约束、状态约束、上下文约束）

#### 操作步骤

1. **准备约束 XML**

   ```xml
   <?xml version="1.0" encoding="UTF-8"?>
   <UIFramework xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
                xmlns:windchill="http://www.ptc.com/windchill"
                xsi:noNamespaceSchemaLocation="UIFramework.xsd">
   
     <TypeDefinition type="com.acme.MyPart"
                     parent="wt.part.WTPart"
                     className="wt.part.WTPart"
                     version="1.0">
   
       <!-- 基础属性 -->
       <PropertyDefinition name="Material"
                           javaType="String"
                           dataType="STRING"
                           defaultValue="未指定">
         <Description xml:lang="zh">材料</Description>
       </PropertyDefinition>
   
       <!-- 精细约束：根据不同生命周期状态设置不同行为 -->
       <PropertyDefinitionConstraint type="com.acme.MyPart"
                                      property="Material">
         <!-- 新建时必填 -->
         <View name="CREATE" required="true"/>
         <!-- 编辑时可见可编辑 -->
         <View name="EDIT" visible="true" editable="true"/>
         <!-- 发布后只读 -->
         <LifeCycleState name="RELEASED" editable="false"/>
         <!-- 管理员始终可编辑 -->
         <Role name="Administrator" editable="true"/>
       </PropertyDefinitionConstraint>
   
       <!-- 属性在不同生命周期状态的值范围约束 -->
       <PropertyConstraint type="com.acme.MyPart"
                            property="Weight"
                            constraintClass="com.ptc.windchill.enterprise.util.RangeConstraint">
         <LifeCycleState name="RELEASED">
           <ConstraintParameter name="minValue" value="0.0"/>
           <ConstraintParameter name="maxValue" value="10000.0"/>
         </LifeCycleState>
       </PropertyConstraint>
   
     </TypeDefinition>
   
   </UIFramework>
   ```

2. **导入约束 XML**

   ```bash
   windchill com.ptc.windchill.enterprise.util.TypeDefinitionImporter
           -file /ptc/Windchill/site/sb/constraint_definition.xml
   ```

3. **验证约束**

   - 创建 `MyPart` 对象，确认新建页面 Material 字段为必填
   - 将对象状态设置为 `RELEASED`，确认 Material 字段变为只读
   - 用管理员账号登录，确认发布后仍可修改

#### 支持的约束类型

| 约束类型 | 说明 | 配置位置 |
|---|---|---|
| 视图约束 (View) | 控制属性在 CREATE/EDIT/TABLE/VIEW 等视图下的行为 | `PropertyDefinitionConstraint > View` |
| 角色约束 (Role) | 按角色设置可见性/可编辑性 | `PropertyDefinitionConstraint > Role` |
| 生命周期约束 (LifeCycle) | 按生命周期状态控制 | `PropertyDefinitionConstraint > LifeCycleState` |
| 上下文约束 (Context) | 按组织/产品或库控制 | `PropertyDefinitionConstraint > Context` |
| 值范围约束 (Range) | 控制数值属性的最小/最大值 | `PropertyConstraint > LifeCycleState` |

---

## 3. 数据库查询与排查

### 3.1 查询所有自定义软类型

```sql
-- 查询所有软类型（TypeDefinition）
SELECT 
    td.IDA3A8,
    td.INTERNALNAME AS TYPE_NAME,
    td.NAME AS DISPLAY_NAME,
    td.DESCRIPTION,
    td.VERSION,
    td.ISACTIVE AS IS_ACTIVE,
    td.CREATEDATE AS CREATE_DATE,
    pp.INTERNALNAME AS PARENT_TYPE_NAME
FROM 
    TYPEDEFINITION td
LEFT JOIN 
    TYPEDEFINITION pp ON td.PARENT_IDA3A8 = pp.IDA3A8
WHERE 
    td.INTERNALNAME NOT IN (
        'wt.part.WTPart', 'wt.doc.WTDocument', 'wt.change2.WTChangeOrder2',
        'wt.change2.WTChangeRequest2', 'wt.change2.WTChangeNotice2'
    )
    -- 排除所有系统内置硬类型，可根据需要调整排除列表
ORDER BY 
    td.CREATEDATE DESC;
```

### 3.2 查询指定类型的所有属性定义

```sql
-- 查询 MyPart 类型的所有属性定义（含继承的属性）
SELECT 
    pd.INTERNALNAME AS PROPERTY_NAME,
    pd.NAME AS DISPLAY_NAME,
    pd.DATATYPE AS DATA_TYPE,
    pd.JAVATYPE AS JAVA_TYPE,
    pd.DEFAULTVALUE AS DEFAULT_VALUE,
    pd.ISREQUIRED AS IS_REQUIRED,
    td.INTERNALNAME AS OWNER_TYPE
FROM 
    PROPERTYDEFINITION pd
JOIN 
    TYPEDEFINITION td ON pd.OWNER_IDA3A8 = td.IDA3A8
WHERE 
    td.INTERNALNAME = 'com.acme.MyPart'
ORDER BY 
    pd.INTERNALNAME;
```

### 3.3 查询指定类型的所有枚举定义

```sql
-- 查询 MyPart 类型的枚举属性定义
SELECT 
    pd.INTERNALNAME AS PROPERTY_NAME,
    pd.NAME AS DISPLAY_NAME,
    ed.INTERNALNAME AS ENUM_NAME,
    ed.NAME AS ENUM_DISPLAY_NAME,
    ev.VALUE AS ENUM_VALUE,
    ev.DISPLAY AS ENUM_DISPLAY
FROM 
    PROPERTYDEFINITION pd
JOIN 
    TYPEDEFINITION td ON pd.OWNER_IDA3A8 = td.IDA3A8
LEFT JOIN 
    ENUMERATIONDEFINITION ed ON pd.ENUMDEFINITION_IDA3A8 = ed.IDA3A8
LEFT JOIN 
    ENUMERATIONVALUE ev ON ed.IDA3A8 = ev.ENUMDEFINITION_IDA3A8
WHERE 
    td.INTERNALNAME = 'com.acme.MyPart'
    AND pd.DATATYPE IN ('ENUMERATED', 'ENUMERATED_LIST')
ORDER BY 
    pd.INTERNALNAME, ev.SORTORDER;
```

### 3.4 查询生命周期模板

```sql
-- 查询所有生命周期模板
SELECT 
    lt.IDA3A8,
    lt.NAME AS TEMPLATE_NAME,
    lt.DESCRIPTION,
    ls.NAME AS STATE_NAME,
    ls.DISPLAYSTATE AS STATE_DISPLAY,
    ls.ISDEFAULT AS IS_DEFAULT
FROM 
    LIFECYCLEHISTORYTEMPLATE lt
JOIN 
    LIFECYCLESTATE ls ON lt.IDA3A8 = ls.TEMPLATE_IDA3A8
ORDER BY 
    lt.NAME, ls.SORTORDER;
```

### 3.5 排查：属性在 Web UI 上不显示

```sql
-- 检查属性的约束条件
SELECT 
    pd.INTERNALNAME AS PROPERTY_NAME,
    pc.VIEWNAME AS VIEW_NAME,
    pc.ISVISIBLE AS IS_VISIBLE,
    pc.ISEDITABLE AS IS_EDITABLE,
    pc.ISREQUIRED AS IS_REQUIRED,
    pc.ROLENAME AS ROLE_NAME
FROM 
    PROPERTYDEFINITION pd
JOIN 
    TYPEDEFINITION td ON pd.OWNER_IDA3A8 = td.IDA3A8
LEFT JOIN 
    PROPERTYCONSTRAINT pc ON pd.IDA3A8 = pc.PROPERTY_IDA3A8
WHERE 
    td.INTERNALNAME = 'com.acme.MyPart'
    AND pd.INTERNALNAME = 'Material'
ORDER BY 
    pc.VIEWNAME, pc.ROLENAME;
```

### 3.6 检查 TypeDefinition 状态

```sql
-- 检查类型定义的活动状态
SELECT 
    td.INTERNALNAME,
    td.ISACTIVE,
    td.ISENABLED,
    td.HASBEENPUBLISHED,
    td.ISDELETED,
    td.PUBLISHSTATE
FROM 
    TYPEDEFINITION td
WHERE 
    td.INTERNALNAME IN ('com.acme.MyPart', 'wt.part.WTPart');
```

#### 字段含义说明

| 字段 | 含义 | 排查指引 |
|---|---|---|
| `ISACTIVE` | 类型是否激活 | 如果为 `0`，类型不可用 |
| `ISENABLED` | 类型是否启用 | 如果为 `0`，新建页面不显示 |
| `HASBEENPUBLISHED` | 是否已经发布 | 如果为 `0`，未发布到运行时 |
| `ISDELETED` | 是否已被删除 | 如果为 `1`，标记删除但未清理 |
| `PUBLISHSTATE` | 发布状态 | `PUBLISHED` / `NOT_PUBLISHED` / `PENDING` |

---

## 4. FAQ — 常见问题与排查

### Q1: 修改类型属性后，用户在网页端看不到变化
**可能原因**：Method Server 缓存未刷新。  
**解决方法**：
1. 执行 `windchill wtadmin refresh` 刷新类型缓存
2. 如仍不生效，查看 `windchill wtadmin cachels` 确认是否缓存策略配置了较长过期时间
3. 若是生产环境且业务影响可接受，重启 Method Server

### Q2: 创建的软类型在 Web 新建页面中看不到
**可能原因**：
1. 类型未发布 (publish)
2. 类型状态 NOT ACTIVE
3. 用户无该类型的 Create 权限
**解决方法**：
- 在类型管理器中检查该类型状态，确保已发布和激活
- 检查该类型是否关联了访问控制策略
- 检查 OIR (Object Initialization Rule) 是否有相关过滤

### Q3: 同时通过 XML 导入创建了多个同名的属性定义
**可能原因**：重复导入未检查是否存在同名属性。  
**解决方法**：

```sql
-- 检查是否出现重复属性定义
SELECT 
    pd.INTERNALNAME,
    COUNT(*) AS DUPLICATE_COUNT
FROM 
    PROPERTYDEFINITION pd
JOIN 
    TYPEDEFINITION td ON pd.OWNER_IDA3A8 = td.IDA3A8
WHERE 
    td.INTERNALNAME = 'com.acme.MyPart'
GROUP BY 
    pd.INTERNALNAME
HAVING 
    COUNT(*) > 1;
```

如果有重复，删除多余的记录（保留一条即可）：

```sql
-- 注意：请在 DBA 指导下执行
DELETE FROM PROPERTYDEFINITION 
WHERE IDA3A8 IN (
    SELECT IDA3A8 FROM (
        SELECT IDA3A8, ROW_NUMBER() OVER (
            PARTITION BY INTERNALNAME, OWNER_IDA3A8 
            ORDER BY IDA3A8
        ) AS RN
        FROM PROPERTYDEFINITION
        WHERE OWNER_IDA3A8 = (
            SELECT IDA3A8 FROM TYPEDEFINITION 
            WHERE INTERNALNAME = 'com.acme.MyPart'
        )
    ) WHERE RN > 1
);
```

### Q4: 删除属性后，旧数据会丢失吗？
**解答**：不会立即丢失，Windchill 的 IBA 值存储在各业务表的 IBA 字段中，属性删除仅移除类型定义，不会自动清理已有数据。如需清理，需单独处理。

### Q5: 新建 WTPart 页面卡住/无法创建
**可能原因**：
1. 类型缺少必需的属性
2. OIR 错误导致创建流程中断
3. 约束设置冲突（必填字段未赋值）
**排查步骤**：
- 查看 `MethodServer.log` 和 `wtlog.log` 中的异常堆栈
- 检查 OIR 配置是否有语法错误
- 尝试禁用部分约束后重新创建
- 在后台使用 API 创建对象，查看具体报错信息

### Q6: 枚举类型属性在下拉列表中不显示值
**可能原因**：
1. 枚举定义未关联到属性
2. 枚举值定义为空
3. 枚举名称空间引用错误
**解决方法**：
- 在类型管理器中检查该属性的枚举定义引用是否正确
- 确认枚举定义下有有效的枚举值
- 检查 XML 中的 `enumerationDefinition` 引用名称与 `EnumerationDefinition` 的 `name` 一致

### Q7: 属性约束只对某些人有效？
**可能原因**：约束中的角色配置未包含目标用户所属的角色。  
**解决方法**：查看角色层级关系，使用父角色或通配符扩展权限。如需要特定的角色可见性，增加该角色的约束配置。

### Q8: 修改属性类型后（如从 STRING 改为 REAL），旧数据会受影响吗？
**解答**：会有影响。直接修改属性数据类型可能导致已有数据的读写异常。建议：
1. 添加新属性（新类型），废弃旧属性
2. 通过数据迁移脚本将旧数据写入新属性
3. 在下一个大版本发布时删除旧属性

### Q9: 使用 TDM 导入 XML 后类型未发布 (publish)
**解决方法**：
1. 在 TDM 中重新选择该类型，手动 publish
2. 通过网页端类型管理找到该类型并点击发布
3. 强制发布命令：

```bash
windchill wtadmin publish com.acme.MyPart
```

### Q10: `windchill wtadmin refresh` 后仍不生效
**可能原因**：
1. 浏览器缓存了旧的 JavaScript/CSS
2. 集群环境中有其他 Method Server 节点未刷新
**解决方法**：
- 清除浏览器缓存或使用无痕模式重新登录
- 集群环境需要刷新所有节点的缓存：

```bash
# 在所有 Method Server 节点上执行
windchill wtadmin refresh
```

### Q11: 导入 XML 时提示命名空间/命名冲突
**可能原因**：
1. XML 中使用了下划线等 Windchill 不建议的字符
2. 类型名或属性名与其他系统类型/属性重名
**解决方法**：
- 类型命名遵守 Java 包命名规范: `com.company.TypeName`
- 属性名使用骆驼命名法，避免特殊字符
- 修改冲突的命名后重新导入

### Q12: 枚举值更新后，历史数据会自动更新显示吗？
**解答**：是的。Windchill 枚举存储的是内部值（INTEGER），显示值通过枚举定义映射。修改枚举的显示值后，历史数据的显示会自动更新。但新增或删除枚举值不影响已保存的历史数据。

### Q13: 类型和属性的权限如何控制？
**解答**：
1. 类型级别的访问通过 `访问控制规则` 管理，可以限制特定用户/组能否创建该类型的对象
2. 属性级别的可见性通过 `约束 (Constraint)` 管理，通过角色/生命周期状态等维度控制
3. 如果不希望用户看到某个属性，应通过角色约束或上下文约束配置，而非通过访问控制策略

### Q14: 导出的 XML 无法重新导入
**可能原因**：
1. XML 版本不匹配（不同 Windchill 版本之间的 schema 差异）
2. XML 中包含了已不存在的引用
**解决方法**：
- 检查 XML 头部的 schema 版本声明
- 剥离不兼容的部分，分批次导入
- 使用 `-validate` 参数检查 XML 有效性：

```bash
windchill com.ptc.windchill.enterprise.util.TypeDefinitionImporter
        -validate
        -file /ptc/Windchill/site/sb/type_def.xml
```

### Q15: 修改属性 internalName/displayName 的最佳实践？
**解答**：
- **InternalName**：一旦创建，不应修改。修改 internalName 会破坏已有的数据引用。如果确实需要修改，建议废弃旧属性，创建新属性，并迁移数据。
- **DisplayName**：可以随时修改，只会影响 Web UI 显示。修改后刷新缓存即可生效。

---

## 5. 验证检查清单

### 5.1 基础验证

| # | 检查项 | 预期结果 | 完成 |
|---|---|---|---|
| 1 | 新类型在类型列表中可见 | 类型名称正确显示 |  |
| 2 | 新类型的父类型正确 | 继承关系与配置一致 |  |
| 3 | 属性列表与 XML 定义一致 | 数量、名称、数据类型匹配 |  |
| 4 | 无重复属性定义 | SQL 查询结果中无重复记录 |  |
| 5 | 类型状态为 ACTIVE/PUBLISHED | `ISACTIVE=1`, `HASBEENPUBLISHED=1` |  |

### 5.2 Web UI 验证

| # | 检查项 | 预期结果 | 完成 |
|---|---|---|---|
| 6 | 新建页面显示新类型 | 新建 WTPart 时可选到新类型 |  |
| 7 | 新建页面显示新增属性 | 新增属性在表单中可见 |  |
| 8 | 属性默认值正确填充 | 新建时默认值自动填入 |  |
| 9 | 枚举类型显示下拉选项 | 下拉列表内容完整 |  |
| 10 | 必填属性提交时校验 | 未填时提示错误 |  |
| 11 | 编辑页面属性可见且可编辑 | 按约束设置正确 |  |
| 12 | 详情页面属性可查看 | 信息页面正确显示 |  |
| 13 | 表格列表属性列可显示 | 可选择/显示新增列 |  |

### 5.3 数据验证

| # | 检查项 | 预期结果 | 完成 |
|---|---|---|---|
| 14 | 创建对象后属性值可保存 | 写入数据库后值不变 |  |
| 15 | 修改属性值后可更新 | 编辑后数据库值更新 |  |
| 16 | 搜索属性值可检索到对象 | 高级搜索正常工作 |  |
| 17 | 导出 Excel 时属性在列中 | 报表/导出包含新属性 |  |

### 5.4 Lifecycle 验证

| # | 检查项 | 预期结果 | 完成 |
|---|---|---|---|
| 18 | 生命周期状态流转时属性行为正确 | 发布后只读等约束生效 |  |
| 19 | 不同状态下属性必填性验证 | 按状态正确提示 |  |
| 20 | 生命周期状态回退时属性数据保留 | 数据不丢失 |  |

### 5.5 OIR 验证

| # | 检查项 | 预期结果 | 完成 |
|---|---|---|---|
| 21 | 默认值按 OIR 规则设置 | 创建时正确填充 |  |
| 22 | 条件约束按 OIR 生效 | 属性可见/可编辑正确 |  |
| 23 | OIR 不与其他约束冲突 | 不产生矛盾的效果 |  |

### 5.6 分类验证（如适用）

| # | 检查项 | 预期结果 | 完成 |
|---|---|---|---|
| 24 | 分类节点可分配新类型 | 分类关联正常 |  |
| 25 | 分类属性映射正确 | 属性值双向同步 |  |
| 26 | 分类搜索可检索 | 按分类属性可精确查找 |  |

---

## 6. 最佳实践

### 6.1 规划阶段

#### 命名规范
- **类型命名**：使用反转域名规则 `com.company.Department.TypeName`
  - 示例：`com.acme.engineering.MyPart`
- **属性命名**：采用骆驼命名法（CamelCase）
  - 示例：`Material`, `HeatTreatment`, `SurfaceFinish`
- **枚举命名**：前缀 `global.` 表示全局枚举，`local.` 表示本地枚举
  - 示例：`global.MaterialCategory`, `local.MyPartStatus`
- **避免使用**：空格、连字符、下划线（在属性 internal name 中）

#### 属性数量控制
- 单类型属性建议不超过 **50 个**，过多属性影响 UI 加载性能
- 建议将属性分组到不同逻辑区域（如基础信息、工艺信息、质量信息等）
- 对非通用属性使用条件约束实现按需显示

#### 类型层次设计
- 类型继承层次建议不超过 **5 层**，过深影响查询性能
- 将通用属性定义在父类型上，子类型只添加特有属性
- 使用组合而非继承：通过 IBA 组装业务数据

#### 枚举复用
- 将通用枚举（如状态、材料类别）定义为全局枚举
- 全局枚举修改一处，多处生效
- 避免为不同类型创建同名但不同值的枚举

### 6.2 实施阶段

#### 测试先行
1. 在开发/测试环境完成全部配置验证
2. 通过验证检查清单逐项确认
3. 使用自动化脚本（Info\*Engine / REST）替代手动操作
4. 在生产环境操作前，先在测试环境导出所有配置作为基线

#### XML 版本管理
- 所有 XML 配置纳入 Git 版本管理（与代码一起）
- XML 文件头注明版本号和更新日期
- 每次修改更新版本号，记录变更日志

```xml
<!-- type_def_my_part.xml v1.1 -->
<!-- 更新日期: 2026-06-24 -->
<!-- 变更记录: 添加 SurfaceTreatment 属性，修改 Weight 默认值 -->
<UIFramework ...>
```

#### 批量操作顺序
1. 先导入类型定义，再导入枚举定义
2. 然后导入约束配置
3. 最后导入 OIR 配置
4. 每次操作后验证日志，确认无错误

### 6.3 运维阶段

#### 定期清理
- 每季度检查未使用的自定义类型和属性
- 清理标记为 DELETED 的记录
- 使用 `TYPEDEFINITION.ISDELETED = 1` 来定位

```sql
SELECT td.INTERNALNAME, td.LASTUSED
FROM TYPEDEFINITION td
WHERE td.ISDELETED = 0
  AND td.INTERNALNAME NOT LIKE 'wt.%'
  AND td.LASTUSED < SYSDATE - 365;
```

#### 监控
- 关注 Windchill `MethodServer.log` 中类型相关的异常
- 监控属性定义是否影响系统启动时间
- 对重要配置变更建立变更审批流程

#### 文档同步
- 所有类型和属性配置及时更新到运维文档
- 维护一个类型-属性-用途的映射表
- 变更通知相关业务团队

### 6.4 安全建议

1. **最小权限原则**：只有系统管理员才能修改类型和属性定义
2. **变更审批**：属性类型修改（如 STRING 改 REAL）必须经过技术评审
3. **直接数据库修改需谨慎**：非必要时不要直接操作数据库表，优先使用 TDM 或 Web UI
4. **导出加密**：包含业务敏感信息的 XML 导出文件应加密存储
5. **操作审计**：生产环境启用 Windchill 审计日志，记录谁在什么时间做了什么配置变更

```bash
# 开启变更审计（在 wt.properties 中设置）
wt.audit.typeDefinition.enabled=true
```

---

## 7. 回滚方案

### 7.1 XML 逆向删除回滚

通过 XML 删除不需要的类型/属性定义（仅限未使用的定义，已存储数据时不可直接用此方式）：

```bash
# 使用 XML 导入的 -delete 标记
windchill com.ptc.windchill.enterprise.util.TypeDefinitionImporter
        -delete
        -file /ptc/Windchill/site/sb/rollback_type_delete.xml
```

示例 rollback XML：

```xml
<?xml version="1.0" encoding="UTF-8"?>
<UIFramework xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
             xmlns:windchill="http://www.ptc.com/windchill"
             xsi:noNamespaceSchemaLocation="UIFramework.xsd">
  
  <!-- 标记删除整个软类型 -->
  <TypeDefinition type="com.acme.MyPart"
                  parent="wt.part.WTPart"
                  className="wt.part.WTPart">
    <MarkForDeletion/>
  </TypeDefinition>
  
</UIFramework>
```

### 7.2 Web UI 删除回滚

1. 进入 `站点 > 实用程序 > 类型和属性管理`
2. 找到 `MyPart` 类型
3. 点击右侧操作菜单，选择 **删除** 或 **标记删除**
4. 确认删除操作
5. 刷新缓存 `windchill wtadmin refresh`

### 7.3 数据库恢复回滚

> **危险操作**：仅在以上方式无法处理时考虑，必须由 DBA 执行，且必须先在测试环境验证。

1. **识别需恢复的记录**

   ```sql
   -- 查找待删除的类型定义 ID
   SELECT IDA3A8, INTERNALNAME FROM TYPEDEFINITION 
   WHERE INTERNALNAME = 'com.acme.MyPart';
   ```

2. **备份相关表数据**

   ```sql
   -- 备份类型定义相关数据（参考脚本，按实际情况调整）
   CREATE TABLE TYPEDEFINITION_BACKUP_20260624 AS 
   SELECT * FROM TYPEDEFINITION 
   WHERE INTERNALNAME = 'com.acme.MyPart';
   
   CREATE TABLE PROPERTYDEFINITION_BACKUP_20260624 AS 
   SELECT pd.* FROM PROPERTYDEFINITION pd
   JOIN TYPEDEFINITION td ON pd.OWNER_IDA3A8 = td.IDA3A8
   WHERE td.INTERNALNAME = 'com.acme.MyPart';
   ```

3. **删除属性定义**

   ```sql
   DELETE FROM PROPERTYDEFINITION 
   WHERE OWNER_IDA3A8 IN (
       SELECT IDA3A8 FROM TYPEDEFINITION 
       WHERE INTERNALNAME = 'com.acme.MyPart'
   );
   ```

4. **删除类型定义**

   ```sql
   DELETE FROM TYPEDEFINITION 
   WHERE INTERNALNAME = 'com.acme.MyPart';
   ```

5. **恢复数据（如需撤销删除）**

   ```sql
   INSERT INTO TYPEDEFINITION SELECT * FROM TYPEDEFINITION_BACKUP_20260624;
   INSERT INTO PROPERTYDEFINITION SELECT * FROM PROPERTYDEFINITION_BACKUP_20260624;
   ```

6. **强制刷新缓存**

   ```bash
   windchill wtadmin refresh
   ```

---

## 8. knowagent 工具集成

### 8.1 查看类型系统概览

```
查询所有自定义软类型列表
```

工具参数（内部调用）：

```json
{
  "type": "windchill",
  "command": "db_query",
  "query": "SELECT td.INTERNALNAME, td.NAME, td.ISACTIVE, td.HASBEENPUBLISHED FROM TYPEDEFINITION td WHERE td.INTERNALNAME NOT LIKE 'wt.%' ORDER BY td.CREATEDATE DESC"
}
```

### 8.2 查看类型详情

```
查看 com.acme.MyPart 的类型定义和属性
```

```json
{
  "type": "windchill",
  "command": "type_info",
  "type_name": "com.acme.MyPart"
}
```

### 8.3 创建新类型

```
创建新类型 com.acme.quality.InspectionReport，继承 wt.doc.WTDocument
```

```json
{
  "type": "windchill",
  "command": "create_type",
  "xml_template": "type_definition",
  "params": {
    "type_name": "com.acme.quality.InspectionReport",
    "parent_type": "wt.doc.WTDocument",
    "class_name": "wt.doc.WTDocument",
    "description_en": "Inspection Report",
    "description_zh": "检验报告"
  }
}
```

### 8.4 添加属性

```
为 com.acme.MyPart 添加 STRING 类型属性 SurfaceTreatment，默认值 无
```

```json
{
  "type": "windchill",
  "command": "add_property",
  "type_name": "com.acme.MyPart",
  "property_name": "SurfaceTreatment",
  "data_type": "STRING",
  "java_type": "String",
  "default_value": "无",
  "description_zh": "表面处理"
}
```

### 8.5 创建全局枚举

```
创建全局枚举 global.QualityLevel，包含 0-A级, 1-B级, 2-C级
```

```json
{
  "type": "windchill",
  "command": "create_enum",
  "enum_name": "global.QualityLevel",
  "enum_display": "质量等级",
  "values": [
    {"value": 0, "display": "A级"},
    {"value": 1, "display": "B级"},
    {"value": 2, "display": "C级"}
  ]
}
```

### 8.6 设置约束

```
为 com.acme.MyPart 的 Material 属性添加约束：发布后只读
```

```json
{
  "type": "windchill",
  "command": "set_constraint",
  "type_name": "com.acme.MyPart",
  "property_name": "Material",
  "constraints": [
    {
      "lifecycle_state": "RELEASED",
      "editable": false
    }
  ]
}
```

### 8.7 导入 XML

```
导入类型定义 XML /ptc/Windchill/site/sb/my_part_type.xml
```

```json
{
  "type": "windchill",
  "command": "import_xml",
  "file_path": "/ptc/Windchill/site/sb/my_part_type.xml",
  "validate_only": false
}
```

### 8.8 刷新缓存

```
刷新 Windchill 类型缓存
```

```json
{
  "type": "windchill",
  "command": "run_windchill_command",
  "command_line": "windchill wtadmin refresh"
}
```

### 8.9 排查问题

```
排查 com.acme.MyPart 的 Material 属性为什么不在编辑页面显示
```

```json
{
  "type": "windchill",
  "command": "debug_property",
  "type_name": "com.acme.MyPart",
  "property_name": "Material",
  "view_name": "EDIT",
  "checks": [
    "constraint_visibility",
    "publish_status",
    "type_active_status",
    "role_permissions"
  ]
}
```

### 8.10 生成变更报告

```
生成 com.acme.MyPart 类型的所有配置变更报告
```

```json
{
  "type": "windchill",
  "command": "generate_report",
  "type_name": "com.acme.MyPart",
  "report_type": "configuration_audit"
}
```

生成包括：

| 内容 | 来源 |
|---|---|
| 类型定义信息 | `TYPEDEFINITION` 表 |
| 属性定义列表 | `PROPERTYDEFINITION` 表 |
| 枚举定义与值 | `ENUMERATIONDEFINITION` + `ENUMERATIONVALUE` 表 |
| 约束配置 | `PROPERTYCONSTRAINT` 表 |
| OIR 规则 | `OIR` 相关表 |
| 变更历史 | Windchill 审计日志 |

---

> **版本说明**：本文档覆盖 Windchill 类型与属性管理的全部标准配置方式，适用于 Windchill 11.x/12.x。实际配置请以贵司 Windchill 版本和定制的访问控制策略为准。
