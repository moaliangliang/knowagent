# Windchill 业务管理 SOP

> **文档编号**: PISX-SOP-SYS-022  
> **版本**: A1  
> **适用范围**: Windchill PDMLink 11.x / 12.x  
> **目标读者**: PLM 系统管理员、业务管理员、实施顾问  
> **最后更新**: 2026-06-24

---

## 目录

1. [概述](#1-概述)
2. [组织管理 (Organization Management)](#2-组织管理-organization-management)
3. [产品管理 (Product Management)](#3-产品管理-product-management)
4. [库管理 (Library Management)](#4-库管理-library-management)
5. [项目管理 (Project Management)](#5-项目管理-project-management)
6. [首选项管理 (Preference Management)](#6-首选项管理-preference-management)
7. [最佳实践](#7-最佳实践)
8. [常见问题 (FAQ)](#8-常见问题-faq)
9. [数据库操作](#9-数据库操作)
10. [knowagent 相关工具](#10-knowagent-相关工具)
11. [参考资料](#11-参考资料)

---

## 1. 概述

### 1.1 文档范围

本文档描述 Windchill PDMLink 系统中核心业务容器的管理操作，包括组织（Organization）、产品（Product）、库（Library）、项目（Project）的创建、配置、维护和生命周期管理。适用于 PLM 系统管理员和业务管理员在日常运维中的标准操作。

### 1.2 Windchill 业务管理概念

Windchill 的业务架构基于**容器（Container）**概念。容器是数据组织和权限管理的核心单元，每种容器类型对应不同的业务场景。

| 容器类型 | 英文名称 | 用途 | 典型场景 |
|----------|----------|------|----------|
| **组织** | Organization | 顶层管理单元，管理用户、组、策略 | 公司级或部门级管理 |
| **产品** | Product | 产品研发数据的容器 | 产品 BOM、物料、图纸 |
| **库** | Library | 共享引用数据的容器 | 标准件库、文档库 |
| **项目** | Project | 项目协作环境 | 项目团队成员协作 |

### 1.3 容器的层级关系

Windchill 的容器层级结构如下：

```
站点 (Site)
  └── 组织 (Organization)  ← 管理实体，可包含多个产品/库/项目
        ├── 产品 (Product)    ← 产品研发数据
        ├── 库 (Library)     ← 共享引用数据
        └── 项目 (Project)   ← 项目协作数据
```

**关键说明：**

- **站点（Site）**是系统最高层级，站点管理员拥有全局管理权限，可创建组织和管理系统首选项。
- **组织（Organization）**是业务管理的核心实体，可包含多个产品、库和项目。在多组织部署中，组织间数据完全隔离。
- **产品（Product）**、**库（Library）**和**项目（Project）**是平级的容器类型，归属于某个组织或站点。
- 组织管理员可管理组织内的所有容器，但无法跨组织操作。
- 数据访问权限遵循"自顶向下继承"的规则：站点级首选项可被组织级继承，组织级首选项可被产品/库/项目级继承。

---

## 2. 组织管理 (Organization Management)

### 2.1 创建组织

#### 2.1.1 操作入口

- **Windchill Business Admin Console**: 站点 > 组织 > 新建组织
- **Windchill Shell (CLI)**:
  ```
  windchill wt.org.organizationManager -t create -n "组织名称"
  ```

#### 2.1.2 组织属性

创建组织时需要配置以下属性：

| 属性 | 说明 | 必填 | 示例 |
|------|------|------|------|
| 名称 (Name) | 组织内部名称，通常用英文 | 是 | AcmeCorp |
| 显示名称 (Display Name) | 界面显示的中文名称 | 是 | 艾科迈公司 |
| 描述 (Description) | 组织简介 | 否 | 艾科迈电子科技有限公司 |
| 域名 (Domain) | 关联的 Windchill 域 | 是 | 默认域 |
| 组织编号 | 企业编码系统中的组织机构代码 | 否 | ORG-001 |

#### 2.1.3 组织管理员分配

组织创建后需分配管理员，操作步骤如下：

1. 进入 **站点 > 组织 > 选择目标组织 > 编辑**
2. 在 **管理员 (Administrator)** 标签页，搜索并添加用户或用户组
3. 保存配置

**注意**：组织管理员拥有该组织内所有产品的管理权限，包括：
- 管理组织内所有用户和组的角色
- 创建/删除组织内的产品、库、项目
- 修改组织级首选项
- 管理组织内的访问控制策略

#### 2.1.4 组织级首选项

可在组织层级设置首选项，覆盖站点级默认值。常用组织级首选项包括：

- 组织级编号生成规则
- 组织级生命周期模板选择
- 组织级权限模板
- 组织级文件夹模板

### 2.2 多组织架构

#### 2.2.1 多组织场景说明

多组织架构适用于集团型企业，不同子公司或事业部拥有独立的 PLM 数据管理空间。典型场景：

- **集团公司模式**: 集团总部和多个子公司各自为独立组织
- **事业部模式**: 同一公司内不同事业部（BU）使用不同组织
- **供应链协作模式**: 上下游供应商通过不同组织进行数据协作

#### 2.2.2 组织间数据隔离

在 Windchill 中，多组织的数据隔离机制：

- **域（Domain）隔离**: 每个组织关联独立的域，策略模板各自独立
- **数据隔离**: 组织 A 的产品/库/项目数据对组织 B 不可见（除非显式配置共享）
- **用户隔离**: 用户可在多个组织中拥有不同角色（如组织 A 为管理员，组织 B 为参与者）
- **上下文首选项**: 每个组织可独立配置首选项

#### 2.2.3 组织间协作

多组织间的数据共享和协作方式：

| 协作方式 | 说明 | 配置方式 |
|----------|------|----------|
| **跨组织共享库** | 组织 A 的库可被组织 B 访问 | 在库权限中添加跨组织参与者 |
| **跨组织产品团队** | 组织 B 的用户可作为组织 A 产品的团队成员 | 在产品团队中添加外部用户 |
| **发布/订阅** | 组织 A 发布数据，组织 B 订阅 | 需额外配置发布/订阅服务 |
| **文件仓库共享** | 共享同一文件存储仓库 | 管理员配置仓库共享 |

---

## 3. 产品管理 (Product Management)

### 3.1 创建产品

#### 3.1.1 操作入口

- **Windchill UI**: 导航 > 产品 > 新建产品
- **Windchill Shell**:
  ```
  windchill wt.enterprise.manager -t create -n "产品名称" -context orgId
  ```

#### 3.1.2 产品上下文

创建产品时需要配置：

| 配置项 | 说明 | 必填 |
|--------|------|------|
| 名称 (Name) | 产品内部名称，建议英文 | 是 |
| 显示名称 (Display Name) | 界面显示的产品名称 | 是 |
| 编号 (Number) | 产品编码 | 否 |
| 描述 (Description) | 产品功能描述 | 否 |
| 所属组织 | 归属哪个组织（如有多组织） | 是（多组织下） |
| 生命周期模板 | 产品关联的生命周期模板 | 是 |
| 产品模板 | 创建时使用的产品模板 | 否 |

#### 3.1.3 产品团队配置

产品团队定义了用户在特定产品中的角色和权限。标准角色包括：

| 角色 | 权限范围 | 典型分配对象 |
|------|----------|-------------|
| 产品管理员 (Product Admin) | 完全控制权 | PLM 管理员 |
| 产品经理 (Product Manager) | 管理产品结构和团队 | 产品经理 |
| 工程师 (Engineer) | 创建/修改产品数据 | 设计工程师 |
| 查看者 (Viewer) | 只读权限 | 非核心团队成员 |
| 变更管理员 (Change Admin) | 变更管理相关权限 | 变更管理员 |

**产品团队配置步骤：**

1. 进入产品 > 团队
2. 添加参与者（用户或组）
3. 分配角色
4. 保存

#### 3.1.4 产品生命周期模板关联

每个产品创建时必须关联一个生命周期模板。生命周期模板定义了产品中对象的可用状态和状态转换规则。

标准生命周期模板：

| 模板名称 | 状态链路 | 适用场景 |
|----------|----------|----------|
| Default Life Cycle | INWORK → UNDERREVIEW → RELEASED | 通用产品 |
| Design Life Cycle | INWORK → UNDERREVIEW → RELEASED → OBSOLETE | 设计对象 |
| Document Life Cycle | INWORK → UNDERREVIEW → RELEASED → OBSOLETE | 文档对象 |

### 3.2 产品结构

#### 3.2.1 产品文件夹组织

建议的文件夹结构：

```
产品根目录
  ├── 01-设计文档 (Design Documents)
  │     ├── 总体方案
  │     ├── 详细设计
  │     └── 评审记录
  ├── 02-图纸 (Drawings)
  │     ├── 总装图
  │     ├── 零部件图
  │     └── 爆炸图
  ├── 03-BOM 清单
  ├── 04-变更记录 (Change Records)
  ├── 05-测试报告 (Test Reports)
  └── 06-工艺文件 (Process Documents)
```

#### 3.2.2 产品级首选项

产品级首选项可覆盖组织和站点级首选项。

常见产品级首选项：

| 首选项名称 | 说明 | 推荐值 |
|------------|------|--------|
| DefaultConfigSpecView | BOM 视图默认值 | Design (设计视图) |
| AutoNumbering | 自动编码规则 | 按编码规则配置 |
| Product.DefaultFolder | 默认文件夹路径 | /Default |

**配置路径**：产品 > 首选项 > 搜索首选项名称 > 修改值

#### 3.2.3 产品模板

产品模板用于标准化产品创建流程，模板包含：

- 预定义的文件夹结构
- 默认团队角色和参与者
- 生命周期模板绑定
- 首选项设置
- 默认访问控制策略

**创建产品模板步骤：**

1. 导航 > 产品 > 模板 > 新建产品模板
2. 配置模板属性（文件夹结构、团队、首选项）
3. 保存并发布模板
4. 新建产品时引用该模板

### 3.3 产品生命周期管理

#### 3.3.1 产品创建到发布流程

```
创建产品
  │
  ├── 创建产品上下文
  │     - 填写产品属性
  │     - 选择生命周期模板
  │     - 配置团队
  │
  ├── 数据准备阶段
  │     - 创建文件夹结构
  │     - 导入文档/图纸
  │     - 搭建 BOM 结构
  │
  ├── 评审阶段
  │     - 发起变更流程
  │     - 审批通过
  │
  └── 发布产品数据
        - 物料发布 (RELEASED)
        - 图纸发布
        - BOM 锁定
```

#### 3.3.2 产品归档与关闭

当产品生命周期结束（停产/换型），需要执行归档操作：

**归档前检查清单：**

1. 确认所有物料已标记为 OBSOLETE（废弃）状态
2. 确认所有变更流程已关闭
3. 备份产品数据（数据库导出 + 文件仓库备份）
4. 通知相关干系人

**归档操作步骤：**

1. 在产品属性中将产品状态改为"归档"(Archived)
2. 将产品团队角色移除（必要时）
3. 将产品的访问权限调整为"只读"
4. 在数据库中记录归档时间戳
5. 将产品从活动产品列表中隐藏

**归档后的访问：**

- 归档产品不可编辑，仅可查看
- 归档产品可通过配置恢复（需管理员操作）
- 归档产品的历史变更记录仍然可查

---

## 4. 库管理 (Library Management)

### 4.1 创建库

#### 4.1.1 操作入口

- **Windchill UI**: 导航 > 库 > 新建库
- **Windchill Shell**:
  ```
  windchill wt.enterprise.manager -t create -n "库名称" -context orgId -type library
  ```

#### 4.1.2 库上下文说明（与产品的区别）

| 维度 | 产品 (Product) | 库 (Library) |
|------|---------------|-------------|
| 用途 | 产品研发数据管理 | 共享引用数据管理 |
| 数据结构 | 有 BOM 结构 | 通常无 BOM |
| 变更管理 | 全程变更控制 | 部分库不需要严格变更 |
| 权限 | 产品团队成员访问 | 可跨产品/项目共享 |
| 数量 | 按产品数量创建 | 通常数量较少 |
| 复用性 | 产品特定 | 跨产品复用 |

#### 4.1.3 库类型

| 库类型 | 内容 | 典型用途 |
|--------|------|----------|
| 文档库 (Document Library) | 共享文档、规范、标准 | 企业标准文档管理 |
| 部件库 (Part Library) | 标准件、通用件 | 标准件选用管理 |
| 分类库 (Classification Library) | 分类节点定义 | 物料分类管理 |

#### 4.1.4 库权限

库权限配置与产品类似，但需要注意的是：

- **共享库**: 库的默认权限应对所有需要使用该库的产品团队开放"查看"权限
- **专有库**: 限制特定组或角色访问
- **库与产品的关联**: 不需要显式关联，各产品在引用数据时通过访问控制实现

### 4.2 库内容管理

#### 4.2.1 共享库 vs 专有库

| 特性 | 共享库 | 专有库 |
|------|--------|--------|
| 访问范围 | 跨组织/跨产品 | 特定团队 |
| 权限设置 | 开放 VIEW 权限给广泛参与者 | 严格控制 |
| 适用场景 | 标准件、企业标准、通用工艺 | 保密数据、专有技术 |
| 数据维护 | 专人维护，定期审核 | 团队自行维护 |
| 版本控制 | 严格版本管理 | 按需管理 |

#### 4.2.2 库模板

库模板包含预设的文件夹结构和首选项配置，与产品模板类似。标准库模板建议：

- **标准件库模板**: 按标准类型（GB、ISO、DIN、JIS）分类的文件夹结构
- **文档库模板**: 按文件类型（规范、标准、手册）分类的文件夹结构
- **工艺库模板**: 按工艺类型（焊接、装配、热处理）分类的文件夹结构

#### 4.2.3 库的归档

库的归档流程与产品归档基本一致，但需额外注意：

- 库内的标准件/通用件在归档前需确认无其他产品正在引用
- 归档后的库数据应保留只读访问
- 考虑建立"停用标准件库"替代直接归档

---

## 5. 项目管理 (Project Management)

### 5.1 项目上下文

Windchill 项目容器用于支持团队协作和项目交付管理。

**项目的特点：**

- 有开始日期和结束日期（临时性）
- 允许跨部门/跨组织团队协作
- 可关联多个产品的变更活动
- 支持下钻的项目计划（里程碑、任务）

### 5.2 项目与产品关联

项目与产品的关系：

```
项目 P-2025-001
  │
  ├── 关联产品 A（目标：产品 A 的改型设计）
  │     ├── CR-001
  │     ├── CR-002
  │     └── CO-001
  │
  ├── 关联产品 B（目标：产品 B 的兼容性适配）
  │     └── CR-003
  │
  └── 项目交付物
        ├── 设计评审报告
        └── 测试验证报告
```

**关联操作步骤：**

1. 在项目中添加产品关联
2. 将产品相关的变更流程关联到项目
3. 在项目看板中跟踪变更进度

### 5.3 项目团队

项目团队角色建议：

| 角色 | 职责 |
|------|------|
| 项目经理 (Project Manager) | 项目计划、进度跟踪、资源协调 |
| 技术负责人 (Tech Lead) | 技术方案评审、技术决策 |
| 团队成员 (Team Member) | 具体任务执行 |
| 干系人 (Stakeholder) | 项目信息知情者 |

### 5.4 项目生命周期

```
立项 (Initiation)
  │
  ├── 创建项目上下文
  ├── 配置项目团队
  ├── 制定项目计划
  │
  ├── 执行 (Execution)
  │     ├── 执行变更流程
  │     ├── 更新项目状态
  │     └── 跟踪里程碑
  │
  ├── 关闭 (Closure)
        ├── 确认所有任务完成
        ├── 归档项目文档
        └── 关闭项目
```

---

## 6. 首选项管理 (Preference Management)

### 6.1 首选项层级

Windchill 首选项采用分层覆盖机制，优先级从低到高：

```
站点级 (Site Level)       ← 系统默认，影响所有用户和上下文
  └── 组织级 (Org Level)   ← 覆盖站点级，仅影响该组织
        └── 产品/库/项目级 (Container Level)  ← 覆盖组织级，仅影响该容器
              └── 用户级 (User Level)          ← 覆盖所有上级，仅影响该用户
```

**覆盖规则**：下级首选项覆盖上级。如果产品级未设置某首选项，则继承组织级的设置；组织级也未设置则继承站点级的。

**配置路径**：

- 站点级：站点 > 首选项
- 组织级：组织 > 首选项
- 产品级：产品 > 首选项
- 库级：库 > 首选项
- 用户级：用户个人偏好设置

### 6.2 常用首选项

#### 6.2.1 DefaultConfigSpecView（BOM 视图默认值）

| 属性 | 说明 |
|------|------|
| **首选项名** | `com.ptc.windchill.enterprise.DefaultConfigSpecView` |
| **默认值** | Latest (最新) |
| **推荐值** | Design (设计视图) |
| **作用域** | 站点/组织/产品 |
| **影响** | 控制打开产品结构时默认显示的 BOM 视图 |

#### 6.2.2 AutoNumbering（自动编码）

| 属性 | 说明 |
|------|------|
| **首选项名** | 与对象类型相关，如 `com.ptc.windchill.enterprise.AutoNumbering.WTPart` |
| **默认值** | 编码格式 |
| **作用域** | 站点/组织/产品 |
| **说明** | 定义各对象类型的自动编号生成规则 |

#### 6.2.3 其他业务相关首选项

| 首选项名称 | 说明 | 推荐值 |
|------------|------|--------|
| `com.ptc.windchill.enterprise.DefaultFolder` | 新建对象的默认存放文件夹 | /Default |
| `com.ptc.windchill.csm.DefaultContext` | 用户登录后的默认上下文 | 视业务配置 |
| `com.ptc.windchill.enterprise.GlobalCounter` | 全局计数器（序号种子） | 按编码规划 |
| `com.ptc.windchill.enterprise.WT.Part.PromptForA2` | 创建物料时是否提示 A2 属性 | false |
| `wt.notification.standardMailNotification` | 邮件通知开关 | true |
| `wt.workflow.engine.autoArchive` | 工作流自动归档策略 | 按企业要求 |
| `com.ptc.windchill.enterprise.RevisionLabels` | 修订版本标签规则 | A, B, C... |

### 6.3 通过 knowagent 设置首选项

knowagent 提供了 `windchill_set_preference` 工具，可通过 AI Agent 远程设置 Windchill 首选项。

**操作示例：**

```
设置 DefaultConfigSpecView 为 Design 视图
→ 调用 windchill_set_preference(name="com.ptc.windchill.enterprise.DefaultConfigSpecView", value="Design")

设置物料自动编码规则
→ 调用 windchill_set_preference(name="com.ptc.windchill.enterprise.AutoNumbering.WTPart", value="规则定义")
```

**原理**：该工具通过 SSH 连接 Windchill 服务器，执行 `windchill setprop` 命令。首选项设置即时生效，无需重启服务。

---

## 7. 最佳实践

### 7.1 容器命名规范

建议的命名规范：

| 容器类型 | 命名规则 | 示例 |
|----------|----------|------|
| 组织 | 企业英文简称或拼音 | AcmeCorp, DongFang |
| 产品 | 产品代号或型号 | Product-X100, E-Bike-V2 |
| 库 | 库用途英文描述 | StandardPartsLib, ProcessDocLib |
| 项目 | 项目编号或代号 | Proj-2025-ModuleA, P2025-001 |

**最佳实践：**

1. 内部名称（Name）使用英文或英文缩写，避免中文导致编码问题
2. 显示名称（Display Name）使用中文，方便日常操作识别
3. 命名保持一致性，建议创建企业级命名规范文档
4. 避免在容器名称中使用特殊字符（空格、&、% 等）

### 7.2 团队模板设计

团队模板是 Windchill 管理效率的关键。

**建议的团队模板设计原则：**

1. **标准化角色**: 统一各产品的角色定义，避免同一角色在不同产品中有不同权限
2. **组优先**: 尽量使用用户组而非单个用户来配置团队
3. **最小权限**: 遵循最小权限原则，只授予完成工作所必需的权限
4. **层次化组设计**:

   ```
   公司级组
     ├── 研发部
     │     ├── 机械组
     │     ├── 电气组
     │     └── 软件组
     ├── 工艺部
     ├── 质量部
     └── 项目管理部
   ```

**推荐的标准团队模板：**

| 模板名称 | 包含角色 | 适用场景 |
|----------|----------|----------|
| 标准研发团队 | 管理员、部门经理、设计师、查看者 | 常规产品开发 |
| 外包协作团队 | 管理员、项目经理、外部工程师、查看者 | 外包合作项目 |
| 变更执行团队 | 管理员、变更管理员、执行工程师 | 变更流程执行 |

### 7.3 文件夹结构建议

**产品文件夹结构（推荐）：**

```
/Default
  ├── /Design Documents      - 设计文档
  ├── /Drawings              - 图纸文件
  ├── /BOM                   - BOM 相关
  ├── /Change Records        - 变更记录
  └── /Reference             - 参考文件
```

**库文件夹结构（推荐）：**

```
/Default
  ├── /Standards             - 企业标准
  │     ├── /GB
  │     ├── /ISO
  │     └── /Internal
  ├── /Part Families         - 标准件系列
  ├── /Templates             - 模板文件
  └── /Materials             - 材料规范
```

**最佳实践：**

1. 文件夹层级不超过 4 层，避免权限管理复杂化
2. 使用数字前缀（如 01-、02-）控制显示排序
3. 每个产品/库的文件夹结构尽量一致
4. 使用产品模板或库模板统一新建容器的文件夹结构

### 7.4 其他运维建议

1. **定期审计**: 每季度检查一次各容器的团队配置，移除已离职或不必要的成员
2. **容器使用统计**: 定期统计各产品/库/项目的活动状态，对长期不使用的容器进行归档
3. **文档备份**: 在容器归档/删除前确保已完成完整备份
4. **变更审计**: 保存所有容器级配置变更的操作日志

---

## 8. 常见问题 (FAQ)

### Q1: 如何在产品中添加公司外部用户作为团队成员？

**答**：外部用户需要在 Windchill 中首先被创建为用户账户（可通过管理员创建或 LDAP 同步）。然后在产品团队的参与者搜索中，按用户名或全名搜索并添加。注意外部用户需要被分配至少"查看者(Viewer)"角色才能访问产品数据。如果涉及跨组织，需在组织间配置信任关系。

### Q2: 产品创建后发现生命周期模板选错了，如何修改？

**答**：已创建产品的生命周期模板不可直接修改。如果需要变更：
- 如果产品中尚无数据，可删除后重建
- 如果已有数据但有少量对象需要不同生命周期，可在对象级别更改生命周期模板
- 如果确实需要修改产品级生命周期模板，请联系 PTC 技术支持或实施团队评估方案

**建议**：创建产品前仔细确认生命周期模板，或在产品模板中预置正确的生命周期模板。

### Q3: 如何将产品 A 的数据复制到产品 B？

**答**：Windchill 不提供直接的跨产品数据复制功能。推荐方案：
1. **导出/导入**: 使用 Windchill 的 XML 导出导入功能（需要管理员权限）
2. **参考链接**: 在产品 B 中使用"链接"（Link）引用产品 A 的数据而非复制
3. **重新创建**: 手动在产品 B 中创建所需数据
4. **共享库**: 如果数据（如标准件）需要在多个产品中共享，建议放在共享库中而非产品中

### Q4: 产品归档后还能恢复吗？

**答**：可以恢复。归档后的产品数据在数据库中仍然存在，只是被标记为"已归档"状态，界面中被隐藏。恢复操作：
1. 管理员通过数据库将产品的归档标志清除
2. 或者通过 Windchill API 重新激活产品容器
3. 恢复后可能需要重新配置团队权限

**注意**：归档不等于删除，数据完整性不受影响。

### Q5: 多组织环境下，不同组织的用户能看到对方的库吗？

**答**：默认情况下不能。Windchill 使用域（Domain）和访问控制策略隔离组织数据。如果需要跨组织共享库内容，需要：
1. 在库的访问控制策略（ACL）中显式添加跨组织参与者
2. 或使用共享库（将库放在站点级而非组织级）
3. 管理员可以通过"包含/排除"（Include/Exclude）策略配置特定访问权限

### Q6: 为什么产品中某些首选项修改后不生效？

**答**：可能的原因：
1. **层级覆盖**: 用户级首选项可能覆盖了产品级设置，检查用户个人首选项
2. **缓存**: Windchill 部分首选项有缓存，等待几分钟或清除缓存后重试
3. **作用域**: 确认该首选项是否支持产品级作用域
4. **权限**: 确认修改者拥有修改产品首选项的权限
5. **拼写错误**: 确认首选项名称完全正确（区分大小写）

### Q7: 标准件应该放在产品中还是库中？

**答**：强烈建议放在**库**中。理由如下：
- 标准件是跨产品共用的引用数据
- 多个产品引用同一个标准件时，只需在一个位置维护
- 当标准件更新（如新版本替代旧版本）时，所有引用自动更新
- 放在产品中会导致各产品维护各自的标准件副本，造成冗余和不一致

### Q8: 项目关闭后发现还需要继续工作，如何处理？

**答**：两种方案：
1. **重新激活项目**: 管理员可以重新激活已关闭的项目（如果系统允许）
2. **创建新项目**: 如果项目关闭时间较长或原始项目已锁定，建议创建新的项目并将数据链接过来

**最佳实践**：在项目关闭前确认所有工作已完成，预留缓冲时间。如果需要后续维护，考虑创建"维护工单"类项目通道。

### Q9: 当产品从研发转产后，Windchill 中的数据如何处理？

**答**：推荐以下处理流程：
1. 确认产品数据已全部 RELEASED（发布）
2. 将产品的 BOM 结构锁定（禁止修改）
3. 将产品团队从研发人员切换为工艺/生产支持人员
4. 创建新库（生产库）存放生产工艺数据
5. 将产品状态标记为"已转产"
6. 如需继续处理工程变更，则通过正式的变更管理流程操作

### Q10: 能否限制某个用户只能看到某个产品的部分文件夹？

**答**：可以。Windchill 支持文件夹级别的访问控制。操作步骤：
1. 在目标文件夹上右键 > 权限 > 设置访问控制
2. 添加需要限制的用户或组
3. 设置"读取"权限为"允许"或"禁止"
4. 注意：对象级别的权限优先级高于容器级别的权限

**设计建议**：尽量使用"组 + 角色"的方式管理权限，避免对单个用户频繁设置。结构化的文件夹权限设计可以减少维护成本。

---

## 9. 数据库操作

### 9.1 查询产品和容器信息

```sql
-- 查询所有产品
SELECT * FROM wnc12.wtproduct;

-- 查询所有库
SELECT * FROM wnc12.wtlibrary;

-- 查询组织
SELECT * FROM wnc12.wtorg;

-- 查询所有项目
SELECT * FROM wnc12.wtproject;

-- 查询容器上下文（包含所有类型）
SELECT * FROM wnc12.wtcontainer;
```

### 9.2 查询容器详细信息

```sql
-- 查询产品及其归属组织
SELECT
    p.ida3a5 AS product_id,
    p.name AS product_name,
    p.displayname AS product_display_name,
    p.description AS product_description,
    o.name AS org_name
FROM wnc12.wtproduct p
LEFT JOIN wnc12.wtorg o ON p.ida3a5_containerreference = o.ida3a5;

-- 查询库及其归属组织
SELECT
    l.ida3a5 AS library_id,
    l.name AS library_name,
    l.displayname AS library_display_name,
    o.name AS org_name
FROM wnc12.wtlibrary l
LEFT JOIN wnc12.wtorg o ON l.ida3a5_containerreference = o.ida3a5;
```

### 9.3 查询容器团队

```sql
-- 查询产品的团队成员
SELECT
    p.name AS product_name,
    pr.role AS principal_role,
    pr.name AS principal_name
FROM wnc12.wtproduct p
JOIN wnc12.wtcontainermgr_roles cr ON cr.container_id = p.ida3a5
JOIN wnc12.wtcontainermgr_principalrole pr ON pr.role_id = cr.ida3a5;

-- 查询容器关联的所有对象数量
SELECT
    c.ida3a5 AS container_id,
    c.name AS container_name,
    COUNT(ci.ida3a5) AS object_count
FROM wnc12.wtcontainer c
JOIN wnc12.wtcontainermgr_containerinfo ci ON ci.ida3a5_container = c.ida3a5
GROUP BY c.ida3a5, c.name;
```

### 9.4 首选项查询

```sql
-- 查询所有首选项配置
SELECT * FROM wnc12.wtpreference_preferencevalue;

-- 查询特定首选项（如 DefaultConfigSpecView）
SELECT * FROM wnc12.wtpreference_preferencevalue
WHERE preferencekey LIKE '%DefaultConfigSpecView%';

-- 查询组织级首选项
SELECT
    pv.ida2a2 AS preference_id,
    pv.preferencekey AS pref_key,
    pv.preferredobject AS pref_value,
    o.name AS org_name
FROM wnc12.wtpreference_preferencevalue pv
JOIN wnc12.wtorg o ON pv.ida3a5_container = o.ida3a5;
```

**注意事项：**

- 数据库 schema 名称可能因安装配置不同而异（本文使用 `wnc12`）
- 直接数据库操作需谨慎，修改核心表可能导致系统异常
- 建议在测试环境验证 SQL 语句后再在生产环境执行
- 数据库中 ID 字段 (`ida3a5`) 为内部标识符，不同版本格式可能不同

---

## 10. knowagent 相关工具

knowagent 提供了以下与 Windchill 业务管理相关的工具函数，可通过 AI Agent 调用：

### 10.1 windchill_set_preference

设置 Windchill 系统首选项。

**函数签名**:
```
windchill_set_preference(name: str = "", value: str = "") -> str
```

**参数说明**:
| 参数 | 说明 | 必填 |
|------|------|------|
| `name` | 首选项名称（如 `com.ptc.windchill.enterprise.DefaultConfigSpecView`） | 是 |
| `value` | 首选项值（如 `Design`） | 是 |

**实现原理**：通过 SSH 连接 Windchill 服务器，执行 `windchill setprop` 命令。首选项即时生效，无需重启服务。

**使用示例**：

| 操作 | 调用 |
|------|------|
| 设置 BOM 默认视图为设计视图 | `windchill_set_preference(name="com.ptc.windchill.enterprise.DefaultConfigSpecView", value="Design")` |
| 设置物料默认文件夹 | `windchill_set_preference(name="com.ptc.windchill.enterprise.DefaultFolder", value="/Default")` |
| 启用邮件通知 | `windchill_set_preference(name="wt.notification.standardMailNotification", value="true")` |

### 10.2 其他 Windchill 相关工具

| 工具函数 | 功能 | 文档参考 |
|----------|------|----------|
| `windchill_query_part` | 查询 Windchill 物料信息 | [Windchill-创建物料操作手册.md] |
| `windchill_create_part` | 在 Windchill 中创建物料 | [Windchill-创建物料操作手册.md] |
| `windchill_query_bom` | 查询 BOM 结构 | [Windchill-BOM搭建指南.md] |
| `windchill_add_bom_item` | 向 BOM 添加子件 | [Windchill-BOM搭建指南.md] |
| `windchill_delete_bom_item` | 从 BOM 移除子件 | [Windchill-BOM搭建指南.md] |
| `windchill_set_state` | 设置物料生命周期状态 | [Windchill-变更管理流程.md] |
| `windchill_query_workitems` | 查询工作流任务 | [Windchill-变更管理流程.md] |
| `windchill_complete_workitem` | 审批/驳回工作流任务 | [Windchill-变更管理流程.md] |

---

## 11. 参考资料

### 11.1 相关文档

| 文档名称 | 内容说明 |
|----------|----------|
| Windchill-系统安装指南 | Windchill 系统安装与初始配置 |
| Windchill-类型属性配置SOP | 类型系统管理与自定义属性配置 |
| Windchill-变更管理流程 | 工程变更流程操作指引 |
| Windchill-BOM搭建指南 | BOM 结构搭建与管理 |
| Windchill-创建物料操作手册 | 物料创建的标准操作流程 |
| Windchill-产品结构导出指南 | 产品结构导出与 Excel 加工 |
| Windchill-系统性能优化指南 | 系统性能调优建议 |
| Windchill-许可证排查指南 | 许可证问题排查 |

### 11.2 PTC 官方文档

- Windchill PDMLink Administrator Guide
- Windchill Business Administration Guide
- Windchill Installation and Configuration Guide
- Windchill OData API Reference

### 11.3 数据库表参考

| 表名 (wnc12.*) | 说明 | 扩展阅读 |
|----------------|------|----------|
| `wtproduct` | 产品容器表 | 本文 9.1 节 |
| `wtlibrary` | 库容器表 | 本文 9.1 节 |
| `wtorg` | 组织表 | 本文 9.1 节 |
| `wtproject` | 项目表 | 本文 9.1 节 |
| `wtcontainer` | 容器基表（含所有容器类型） | 本文 9.1 节 |
| `wtcontainermgr_roles` | 容器团队角色关联表 | 本文 9.3 节 |
| `wtcontainermgr_principalrole` | 参与者角色定义表 | 本文 9.3 节 |
| `wtpreference_preferencevalue` | 首选项值表 | 本文 9.4 节 |

### 11.4 访问路径对照

| 功能 | UI 路径 | API 参考 |
|------|---------|----------|
| 组织管理 | 站点 > 组织 | `query_container_contexts()` |
| 产品管理 | 导航 > 产品 | 本文第 3 章 |
| 库管理 | 导航 > 库 | 本文第 4 章 |
| 项目管理 | 导航 > 项目 | 本文第 5 章 |
| 首选项管理 | 站点/组织/产品 > 首选项 | 本文第 6 章 |
| 用户管理 | 站点 > 用户 | `query_users()` |
| 用户组管理 | 站点 > 组 | `query_groups()` |

---

> **文档修订记录**
>
> | 版本 | 日期 | 修订内容 | 修订人 |
> |------|------|----------|--------|
> | A1 | 2026-06-24 | 初稿创建 | knowagent |
