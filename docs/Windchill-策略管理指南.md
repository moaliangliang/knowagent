# Windchill 策略管理指南

## 文档信息

| 项目 | 内容 |
|------|------|
| 文档编号 | PISX-SOP-SYS-021 |
| 版本 | A1 |
| 适用范围 | Windchill PDMLink 系统管理员 |
| 编写日期 | 2026-06-24 |

---

## 1. 概述

Windchill 策略（Policy）系统是控制用户行为、数据访问和系统行为的核心机制。本指南涵盖以下四大策略类别：

| 策略类别 | 控制范围 | 优先级 |
|---------|---------|-------|
| 访问控制策略 (ACP) | 用户对对象的读/写/删除/管理等权限 | 高 |
| 下载/上传策略 | 文件传输行为、CAD 数据传输 | 中 |
| 发布策略 | Creo View / PDF 等可视化物项生成 | 中 |
| 安全标签 | 数据分类与访问约束 | 高 |

### 1.1 策略作用域与优先级

Windchill 策略在三个层级定义，优先级从高到低：

1. **站点（Site）** — 全局生效，影响所有上下文
2. **组织（Organization）** — 仅影响该组织下的上下文
3. **容器（Container）** — 影响特定产品/库/项目

**优先级规则：**
- 越具体的上下文优先级越高：容器 > 组织 > 站点
- 同一层级：Deny 优先于 Allow
- 无匹配策略时，默认 Deny（白名单模型）

---

## 2. 访问控制策略 (ACP)

### 2.1 ACP 四维结构

每个 ACP 策略由四个维度定义：

```
+------------------+     +------------------+
|   Who (参与者)     |     |  What (权限集合)   |
| - 用户/组/角色    |     | - 读取/下载       |
| - 组织/上下文团队  |     | - 修改/写入       |
| - 动态参与者      |     | - 删除            |
|   (创建者/所有者)  |     | - 管理            |
+--------+---------+     +--------+---------+
         |                         |
         v                         v
+--------+---------+     +--------+---------+
| Where (上下文)     |     | Which (对象类型)   |
| - 产品 / 库 / 项目 |     | - WTPart         |
| - 文件夹 / 工作流  |     | - WTDocument     |
| - 特定组织         |     | - EPMDocument    |
+------------------+     +------------------+
```

### 2.2 创建 ACP 策略

**Web UI 路径：**
```
站点 → 策略管理 → 访问控制策略 → 新建策略
组织 → 策略管理 → 访问控制策略 → 新建策略
[产品/库] → 策略 → 访问控制策略 → 新建策略
```

**步骤：**

1. **基本信息** — 填写策略名称和描述
2. **选择参与者 (Who)** — 搜索并添加用户、用户组、组织或动态参与者
3. **选择权限 (What)** — 勾选所需的访问权限（读取/下载/修改/删除/管理等）
4. **选择上下文 (Where)** — 选择适用的容器、文件夹或生命周期状态
   - 留空表示应用于所有上下文（需谨慎）
5. **选择对象类型 (Which)** — 选择受控的对象类型（WTPart, WTDocument 等）
   - 可进一步细化：生命周期状态、文件夹位置、柔性类型子类型
6. **设置策略类型** — 全局、上下文特定或默认-自定义
7. **保存并应用**

### 2.3 策略类型

| 类型 | 说明 | 场景 |
|------|------|------|
| **全局 (Global)** | 对所有上下文生效，但可被子策略覆盖 | 基础权限模板 |
| **上下文特定 (Context Specific)** | 仅对指定上下文生效 | 特定产品/库的定制权限 |
| **默认-自定义 (Default-Custom)** | 系统默认策略的用户自定义版本 | 微调系统默认行为 |

### 2.4 常用策略配置示例

#### 示例 1：零部件读写分离

```
名称: Part_ReadOnly_AllUsers
参与者: 所有已认证用户 (All Authenticated)
权限: 读取
上下文: 所有产品
对象类型: WTPart
状态: 已发布 (Released)
---
名称: Part_Edit_DesignTeam
参与者: 设计组 (Design Team)
权限: 读取 + 修改 + 下载
上下文: 所有产品
对象类型: WTPart
状态: 工作中 (In Work)
```

#### 示例 2：文档访问控制

```
名称: Doc_Confidential_ReadOnly
参与者: 工程师组 (Engineering Group)
权限: 读取 + 下载
上下文: 产品 A
对象类型: WTDocument | 柔性类型: 技术文档
生命周期状态: 已发布 → 仅读取，无下载
```

#### 示例 3：BOM 查看权限

```
名称: BOM_View_Manufacturing
参与者: 制造组 (Manufacturing Group)
权限: 读取 + 遍历
上下文: 产品 A
对象类型: WTPart
附带对象权限: BOM 子项读取
```

#### 示例 4：生命周期状态变更权限

```
名称: StateChange_Promote_Engineering
参与者: 工程组
权限: 升级 (Promote) → 从"工作中"到"已发布"
上下文: 所有产品
对象类型: WTPart + WTDocument
```

---

## 3. 下载/上传策略

### 3.1 文件下载偏好设置

**路径：** `站点 → 实用程序 → 偏好设置 → 文件下载`

| 偏好设置 | 推荐值 | 说明 |
|---------|--------|------|
| `wvs.download.max.size` | 500 MB | 单次下载最大文件大小 |
| `wvs.download.compress` | true | 启用 ZIP 压缩下载 |
| `wvs.download.include.subfolders` | true | 下载包含子文件夹内容 |
| `wt.content.download.max.concurrent` | 5 | 用户最大并发下载数 |

### 3.2 CAD 文档传输（WGM 集成）

**路径：** `站点 → 策略管理 → 文件传输策略`

**关键配置项：**

| 参数 | 说明 |
|------|------|
| 传输模式 | 同步（默认）/ 异步 |
| 压缩级别 | 0（无压缩）~ 9（最大压缩），推荐 6 |
| 重试次数 | 3（默认），网络不稳定可增加到 5 |
| 超时设置 | 连接超时 30s，传输超时 600s |
| SSL 加密 | 建议启用（需配置证书） |

### 3.3 大文件分块上传

**路径：** `站点 → 实用程序 → 偏好设置 → 上传`

| 偏好设置 | 推荐值 | 说明 |
|---------|--------|------|
| `wt.upload.max.size` | 2GB | 单文件最大上传大小 |
| `wt.upload.chunk.size` | 10MB | 分块上传块大小 |
| `wt.upload.chunk.retry` | 3 | 失败块重试次数 |
| `wt.upload.concurrent` | 2 | 并发上传通道数 |

> **注意：** 分块上传需在 Windchill 服务器和客户端同时启用。客户端通过 Windchill 首选项启用。

---

## 4. 发布策略

### 4.1 Creo View 发布

**路径：** `站点 → 实用程序 → 偏好设置 → 可视化`

| 偏好设置 | 说明 |
|---------|------|
| `publish.pv.enabled` | 启用 Creo View 发布（默认 true） |
| `publish.pv.max.pages` | 最大发布页数（PDF 场景，推荐 5） |
| `publish.pv.output.format` | 输出格式：PVZ / PVS，默认 PVZ |
| `publish.pv.include.annotations` | 包含注释信息（默认 true） |

**Worker 配置路径：** `站点 → 实用程序 → 发布控制器`

| 参数 | 推荐值 |
|------|--------|
| Creo View Worker 实例数 | 2~4（按 CPU 核数调整） |
| Worker 超时时间 | 600 秒 |
| 发布队列优先级 | 5（1-10，高优先即数值大） |
| Worker 健康检查间隔 | 60 秒 |

### 4.2 PDF 发布

**路径：** `站点 → 实用程序 → 偏好设置 → PDF 发布`

| 偏好设置 | 推荐值 | 说明 |
|---------|--------|------|
| `publish.pdf.enabled` | true | 启用 PDF 发布 |
| `publish.pdf.include.bom` | true | BOM 表格包含在 PDF 中 |
| `publish.pdf.page.size` | A3 | 默认页面尺寸 |
| `publish.pdf.orientation` | landscape | 横向（适用于工程图） |
| `publish.pdf.dpi` | 200 | 输出分辨率 |

### 4.3 发布队列参数

**路径：** `站点 → 实用程序 → 队列管理 → 发布队列`

| 参数 | 说明 | 推荐值 |
|------|------|--------|
| 最大并发作业数 | Worker 同时处理的作业数 | 4 |
| 作业优先级间隔 | 高优先级作业检查间隔 | 10 秒 |
| 失败重试次数 | 失败后自动重试次数 | 2 |
| 队列过期时间 | 作业在队列中等待的最长时间 | 3600 秒 |

### 4.4 发布失败重试策略

```
发布失败
  ├─ Worker 崩溃 → 自动重启 → 重试（3 次上限）
  ├─ 文件损坏 → 标记失败，发送通知给发布者
  ├─ 超时 → 提高超时阈值后重试 → 仍失败则通知管理员
  └─ 许可证不足 → 等待后自动重试 → 持续失败则告警
```

---

## 5. 安全标签

### 5.1 标签定义与示例

安全标签用于对数据进行分类，并与 ACP 联合实现分级访问控制。

**路径：** `站点 → 策略管理 → 安全标签管理`

**常用安全标签示例：**

| 标签名称 | 可选值 | 适用范围 |
|---------|--------|---------|
| 密级 (Classification) | 公开 / 内部 / 机密 / 绝密 | 所有对象类型 |
| 出口管制 (Export Control) | ITAR / EAR / 无管制 | 零部件、文档 |
| 知识产权 (IP) | 专利 / 专有技术 / 商业秘密 | 设计文件 |
| 项目阶段 (Project Phase) | 概念 / 开发 / 试产 / 量产 | 项目文档 |
| 供应商可见性 (Supplier Visibility) | 公开 / 受限 / 禁止 | BOM、图纸 |

### 5.2 标签分配规则

**自动分配：**
- 基于生命周期状态转换自动设置
- 基于创建者所属部门/组织自动设置
- 基于对象类型和文件夹位置自动设置

**手动分配：**
- 对象创建/编辑时用户选择
- 批量更新标签

**继承规则：**
- 子对象默认继承父对象的标签值（如 BOM 子项继承装配体的标签）
- 可覆盖继承值（需管理员权限）

### 5.3 标签与 ACP 联合配置

```
策略配置步骤：
1. 定义安全标签和可用值（站点级）
2. 配置 ACP 策略，添加标签约束条件
3. 指定哪些标签值允许哪些操作权限
4. 测试验证

示例 — 机密文档访问控制：
ACP 名称: Secret_Doc_Access
参与者: 核心工程组
权限: 读取 + 下载 + 打印
对象类型: WTDocument
标签约束: 密级 = 机密 OR 密级 = 绝密
生命周期: 全部
```

---

## 6. 生命周期策略

### 6.1 生命周期模板设置

**路径：** `站点 → 策略管理 → 生命周期模板`

**标准生命周期模板示例：**

```
状态: 工作中 (In Work)
  ├─ 升级 (Promote) → 审核中 (In Review)
  │   权限: 设计工程师、技术经理
  ├─ 否决 → 回到"工作中"
  │   权限: 审核人
  └─ 批准 → 已发布 (Released)
      权限: 审核人、技术经理

状态: 已发布 (Released)
  ├─ 修订 (Revise) → 工作中
  │   权限: 设计工程师
  └─ 废弃 (Obsolete) → 已废弃
      权限: 技术经理、管理员
```

### 6.2 状态转换权限配置

**路径：** `[产品/库] → 策略 → 生命周期 → [模板名称] → 状态转换权限`

**配置示例：**

| 当前状态 | 目标状态 | 允许的角色/用户 | 说明 |
|---------|---------|----------------|------|
| 工作中 | 审核中 | 设计工程师 | 提交审核 |
| 审核中 | 已发布 | 审核人、技术经理 | 批准发布 |
| 审核中 | 工作中 | 审核人 | 退回修改 |
| 已发布 | 已废弃 | 技术经理、管理员 | 废弃处理 |
| 工作中 | 已取消 | 设计工程师 | 取消开发 |
| 已发布 | 工作中 | 管理员 | 修订回退 |

### 6.3 团队模板策略

**路径：** `站点 → 策略管理 → 团队模板`

团队模板定义了在创建新产品/库时自动分配的默认角色和成员：

| 角色 | 默认参与者 | 说明 |
|------|-----------|------|
| 管理员 (Administrator) | 站点管理员组 | 完全管理权限 |
| 经理 (Manager) | 部门经理组 | 业务决策权限 |
| 成员 (Member) | 全员组 | 基本参与权限 |
| 访客 (Guest) | — | 只读访问（可选） |

---

## 7. 策略排查

### 7.1 8 步排查清单

```
[ ] 1. 确认用户所属组和角色
       → 管理 → 用户管理 → 查看用户详情 → 组成员资格
[ ] 2. 确认对象所属上下文和生命周期状态
       → 对象信息页面 → 详细信息选项卡
[ ] 3. 确认当前生效的策略条目
       → 策略管理 → 访问控制策略 → 搜索目标策略
[ ] 4. Allow / Deny 冲突分析
       → 同一层级 Deny 优先，检查是否存在 Deny 条目
[ ] 5. 策略继承链追踪
       → 容器 → 组织 → 站点，检查各层级策略
[ ] 6. 检查安全标签影响
       → 对象安全标签值是否符合策略的标签约束
[ ] 7. 使用权限查找器验证
       → 管理 → 权限查找器 → 输入用户和对象
[ ] 8. 检查策略应用顺序
       → 先检查显式策略，再检查默认策略
```

### 7.2 Allow / Deny 冲突分析

```
冲突分析流程：

用户 UserA 能否删除 零部件 PartX？

1. 查找所有匹配的 ACP 策略（按上下文优先级排序）
2. 检查策略中的参与者是否包含 UserA 或其所属组
3. 检查权限中是否包含"删除"
4. 检查是否有安全标签约束，以及对象标签是否匹配

结果判定：
   - 存在匹配的 Deny → 拒绝（优先）
   - 存在匹配的 Allow → 允许
   - 无匹配策略 → 默认拒绝

多策略匹配时的优先级：
   1. Deny 永远优先于 Allow（最严格的规则胜出）
   2. 同层级下，多条 Allow 取并集（满足任一即允许）
   3. 不同层级下，容器级策略覆盖组织/站点级策略
```

### 7.3 策略继承链追踪

```
站点级 (Site)
  │
  ├─ 策略: "全员读取" Allow WTPart.Read
  │
  ▼
组织级 (Organization: OEM)
  │
  ├─ 策略: "全局禁止删除" Deny WTPart.Delete
  │
  ▼
容器级 (Product: 产品A)
  │
  ├─ 策略: "设计组删除权限" Allow WTPart.Delete → 覆盖了组织的 Deny
  │
  ▼
最终效果: 设计组可删除产品A的零部件，其他用户不可删除
```

### 7.4 使用权限查找器

**路径：** `管理 → 权限查看器 → 权限查找器`

```
输入：
  用户: zhangsan
  对象: 00012345.prt
  操作: 下载

输出示例：
  ┌─────────────────────────────────────────────┐
  │ 权限查找结果                                 │
  ├─────────────────────────────────────────────┤
  │ 主体: zhangsan (Engineering Group)          │
  │ 对象: 00012345.prt (WTPart)                │
  │ 容器: 产品 A                                │
  │ 生命周期: 已发布                            │
  │                                             │
  │ 最终权限: 允许 下载                         │
  │                                             │
  │ 匹配策略:                                    │
  │ 1. Part_Download_Released (容器级) Allow    │
  │ 2. Default_Part_Access (站点级) Allow       │
  └─────────────────────────────────────────────┘
```

---

## 8. 数据库查询

以下查询可直接在 Windchill 数据库上运行，用于策略审计和排查。

### 8.1 策略条目查询

```sql
-- 查询所有访问控制策略
SELECT
    pc.name AS policy_name,
    pc.type AS policy_type,
    pc.description
FROM
    policycontrol pc
WHERE
    pc.type = 'ACCESS_CONTROL'
ORDER BY
    pc.name;

-- 查询策略中的参与者
SELECT
    pc.name AS policy_name,
    pa.participant_name,
    pa.participant_type  -- USER, GROUP, ORGANIZATION, ROLE
FROM
    policycontrol pc
    JOIN policycontrol_participant pcp ON pc.id = pcp.policycontrol_id
    JOIN participant pa ON pcp.participant_id = pa.id
ORDER BY
    pc.name;

-- 查询策略中的权限
SELECT
    pc.name AS policy_name,
    pa.permission_name,
    pa.access_type  -- ALLOW, DENY
FROM
    policycontrol pc
    JOIN policycontrol_permission pcp ON pc.id = pcp.policycontrol_id
    JOIN permission pa ON pcp.permission_id = pa.id
ORDER BY
    pc.name;
```

### 8.2 权限查询

```sql
-- 查询用户对特定对象的权限
SELECT
    ua.name AS user_name,
    oa.name AS object_name,
    oa.object_type,
    pp.permission_type,
    pp.access_type
FROM
    useraddress ua
    JOIN permissionpolicy pp ON ua.id2 = pp.id2
    JOIN objectaddress oa ON oa.id2 = pp.id1
WHERE
    ua.name = 'zhangsan'
    AND oa.name LIKE '%00012345%';

-- 查询特定容器的所有策略
SELECT
    container.name AS container_name,
    pc.name AS policy_name,
    pc.type AS policy_type
FROM
    policycontrol pc
    JOIN policycontrol_container pcc ON pc.id = pcc.policycontrol_id
    JOIN objectaddress container ON pcc.container_id = container.id2
WHERE
    container.name = '产品A';
```

### 8.3 生命周期查询

```sql
-- 查询生命周期模板和状态
SELECT
    lt.name AS template_name,
    ls.name AS state_name,
    ls.state_type,
    ls.sequence
FROM
    lifetimetemplate lt
    JOIN lifetimestate ls ON lt.id = ls.lifetimetemplate_id
ORDER BY
    lt.name, ls.sequence;

-- 查询状态转换权限
SELECT
    lt.name AS template_name,
    from_state.name AS from_state,
    to_state.name AS to_state,
    tr.role_name
FROM
    lifetimetransition tr
    JOIN lifetimetemplate lt ON tr.lifetimetemplate_id = lt.id
    JOIN lifetimestate from_state ON tr.from_state_id = from_state.id
    JOIN lifetimestate to_state ON tr.to_state_id = to_state.id
ORDER BY
    lt.name, tr.transition_order;
```

### 8.4 安全标签查询

```sql
-- 查询安全标签定义
SELECT
    sd.name AS label_name,
    sd.description,
    sdv.value AS label_value
FROM
    securitydefinition sd
    JOIN securitydefinitionvalue sdv ON sd.id = sdv.securitydefinition_id
ORDER BY
    sd.name, sdv.value;

-- 查询对象的标签赋值
SELECT
    oa.name AS object_name,
    sd.name AS label_name,
    sov.value AS assigned_value
FROM
    securitylabel sl
    JOIN securitydefinitionvalue sov ON sl.securitydefinitionvalue_id = sov.id
    JOIN securitydefinition sd ON sov.securitydefinition_id = sd.id
    JOIN objectaddress oa ON oa.id2 = sl.id2
WHERE
    oa.name LIKE '%00012345%';
```

---

## 9. 常见问题 (FAQ)

### Q1: 用户可读取对象但不能下载文件？

**原因：** 读取权限和下载权限是独立设置的。策略配置中未勾选"下载"权限。

**解决：** 在 ACP 策略中添加"下载"权限，或检查文件下载偏好设置中的大小限制。

### Q2: 如何复制策略到其他上下文？

**解决：** Windchill 不支持直接复制策略。建议：
1. 手动在目标上下文中创建相同配置的策略
2. 使用策略导出/导入功能（需 Windchill 高级部署扩展）
3. 通过 Windchill REST API 批量创建

### Q3: Deny 权限无法被覆盖？

**原因：** Windchill 中 Deny 在任何层级都优先于 Allow。这是安全模型的设计原则。

**解决：** 唯一方法是删除或禁用该 Deny 策略，而非创建更高优先级的 Allow 策略。

### Q4: 用户组策略未生效？

**排查步骤：**
1. 确认用户是否已加入该组（用户管理 → 查看组成员资格）
2. 确认组是否被正确添加到策略的参与者列表中
3. 检查组的层级结构 — 组可能被嵌套在其他组中
4. 检查策略的作用域是否覆盖用户所在的上下文
5. 确认用户登录后重新加载权限（重新登录或刷新会话）

### Q5: 策略数量过多影响性能？

**建议：**
- 站点级策略控制在 50 条以内
- 单个容器的策略控制在 20 条以内
- 使用组（Group）而非单个用户作为参与者
- 定期清理无效策略
- 使用默认-自定义策略减少冗余

### Q6: 如何修改已发布对象的生命周期状态？

**方法：**
1. 管理员可以通过"强制修订"功能回退
2. 配置"回退"状态转换权限，授权指定角色
3. 使用数据库更新（不推荐，可能破坏审批流程）

### Q7: 安全标签对用户不可见？

**原因：** 标签的可见性由 ACP 策略控制。用户没有查看安全标签的权限。

**解决：** 在对象类型的安全标签权限设置中，添加用户的"读取"权限。

### Q8: 如何审计策略变更？

**方法：**
1. 启用 Windchill 审计日志（`管理 → 审计日志 → 策略变更`）
2. 在应用层记录策略管理操作日志
3. 定期导出策略配置比对基线

### Q9: 策略变更后多久生效？

**生效时间：** 策略变更通常立即生效（缓存刷新在 30 秒内）。

**例外：**
- 安全标签变更：需要用户重新登录
- 生命周期模板变更：仅影响变更后创建的对象
- 某些缓存策略：需要重启 Method Server 或 Job Agent

### Q10: 管理员无法访问某些对象？

**原因：** Windchill 中管理员权限并非绕过所有策略检查。安全标签约束即使在管理员角色下也生效。

**解决：** 将管理员用户添加到相应安全标签的授权参与者列表中，或在安全标签定义中勾选"管理员绕过"选项。

---

## 10. 参考资料

| 文档 | PTC 文档编号 | 说明 |
|------|-------------|------|
| Windchill 访问控制管理员指南 | WT-ACL-ADMIN | 访问控制策略完整配置指南 |
| Windchill 安全标签管理指南 | WT-SEC-LABEL | 安全标签定义与配置 |
| Windchill 发布管理员指南 | WT-PUB-ADMIN | 发布策略与 Worker 配置 |
| Windchill 生命周期管理指南 | WT-LIFE-ADMIN | 生命周期模板和状态转换 |
| Windchill 首选项参考指南 | WT-PREF-REF | 所有系统偏好设置说明 |

---

> **文档历史：**
>
> | 版本 | 日期 | 变更说明 | 作者 |
> |------|------|---------|------|
> | A1 | 2026-06-24 | 初始版本 | 系统管理组 |
