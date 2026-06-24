# Windchill 策略（Policy）管理 SOP

---

## 概述

| 项目 | 内容 |
|------|------|
| 文档编号 | PISX-SOP-SYS-021 |
| 版本 | A1 |
| 适用范围 | Windchill PDMLink / Windchill ProjectLink |
| 维护人 | 系统管理员 |

### 什么是 Windchill 策略

Windchill 策略（Policy）是系统用于控制用户对数据对象访问权限、文件传输行为、内容发布以及生命周期状态流转的规则集合。策略系统是 Windchill 权限模型的核心，理解策略管理是进行系统安全配置和运维的基础。

### 策略的四大类别

| 类别 | 英文名称 | 控制目标 |
|------|----------|----------|
| 访问控制策略 | Access Control Policy (ACP) | 控制用户对业务对象（零部件、文档、BOM 等）的读、写、删、管理等操作权限 |
| 下载/上传策略 | Download/Upload Policy | 控制文件从 Windchill 下载或上传到 Windchill 的行为 |
| 发布策略 | Publishing Policy | 控制内容的格式转换和可视化发布（如 Creo View、PDF） |
| 生命周期策略 | Lifecycle Policy | 控制对象在不同生命周期阶段的状态转换和团队权限 |

### 策略的作用范围

Windchill 策略按作用范围分为三个层级：

1. **站点级（Site）** — 影响整个 Windchill 系统，对所有组织和容器生效。由站点管理员配置。
2. **组织级（Organization）** — 影响特定组织内的所有容器。由组织管理员配置，优先级高于站点级。
3. **容器级（Container）** — 影响特定产品/项目/存储库。由容器管理员（如产品经理）配置，优先级最高。

**优先级规则：** 容器级 > 组织级 > 站点级。当多级策略同时存在时，最具体（范围最小）的策略优先。

---

## 访问控制策略 (Access Control Policies)

访问控制策略（ACP）是 Windchill 权限管理的基础。每个 ACP 由四个维度组成：

### 策略结构

#### 参与者（Who）

指定策略适用的用户或用户组：
- 单个用户
- 用户组（WTGroup、WtGroup）
- 组织角色（如：组织管理员）
- 容器角色（如：产品经理、设计师、审阅者）
- 生命周期团队角色
- 通配符（所有人 / Everyone）

#### 权限（What）

Windchill 提供以下权限级别：

| 权限 | 说明 |
|------|------|
| Read | 读取对象属性、查看对象 |
| Modify | 修改对象属性、元数据 |
| Create | 在特定上下文中创建对象 |
| Delete | 删除对象 |
| Download | 下载文件内容 |
| Revise | 修订对象（创建新版本） |
| Administer | 管理对象（含修改权限、删除） |
| Set Policy | 设置对象的访问策略 |

部分权限之间存在包含关系：Administer > Modify > Read；Revise 需要 Read 权限。

#### 上下文（Where）

策略生效的上下文范围：
- 所有上下文（通配）
- 特定产品 / 项目 / 存储库
- 组织范围

#### 对象类型（Which objects）

策略适用的 Windchill 对象类型，例如：
- `wt.part.WTPart` — 零部件
- `wt.doc.WTDocument` — 文档
- `wt.epm.EPMDocument` — CAD 文档
- `wt.change2.WTChangeOrder2` — 变更单

### 创建策略

#### Web UI 管理界面路径

```
站点管理 → 权限策略管理 → 访问控制策略
（Site → Policy Management → Access Control Policies）
```

或直接访问：

```
https://<your-windchill-server>/Windchill/netmarkets/jsp/init.jsp#/policyManagement
```

#### 创建步骤

1. 登录为站点管理员或组织管理员。
2. 导航至 **权限策略管理**。
3. 点击 **新建访问控制策略**。
4. 填写策略名称和描述。
5. 设置策略的生效范围（站点 / 组织 / 容器）。
6. 配置 **参与者**（Who）。
7. 选择 **对象类型**（Which objects）。
8. 勾选 **权限**（What）。
9. 指定 **上下文**（Where）。
10. 设置策略 **优先级**（数值越小优先级越高）。
11. 保存并激活策略。

#### 策略优先级

- 每条策略有一个优先级值（整数），**数值越小优先级越高**。
- 同时匹配多条策略时，优先级最高的策略生效。
- 如果优先级相同，则最具体的策略（容器级 > 组织级 > 站点级）生效。
- 如果仍然相同，则最近修改的策略生效。

#### 策略生效条件

策略需要满足以下条件才会生效：

1. 策略状态为 **激活（Active）**。
2. 当前用户匹配策略中的参与者配置。
3. 当前操作的对象类型匹配策略中的对象类型。
4. 当前操作的上下文匹配策略中的上下文范围。
5. 操作时间在策略的有效期内（若配置了有效期）。
6. 操作类型匹配策略中的权限设置。

### 策略类型

#### 全局策略（Global Policy）

- 由站点管理员配置
- 影响所有组织和容器
- 作为权限配置的基线
- 示例：禁止所有匿名用户修改任何对象

#### 上下文特定策略

- 绑定到特定产品、项目或存储库
- 优先级高于全局策略
- 适用于为不同业务线配置差异化的权限规则
- 示例：产品 A 的设计组可以修改零部件，产品 B 的设计组只能查看

#### 默认策略 vs 自定义策略

| 维度 | 默认策略 | 自定义策略 |
|------|---------|-----------|
| 来源 | 系统预置 | 管理员创建 |
| 修改 | 建议不修改，可复制后自定义 | 完全可控 |
| 优先级 | 较低（通常作为 fallback） | 按需配置 |
| 适用性 | 通用场景 | 业务特殊需求 |

### 常用策略配置

#### 零部件读取/修改/删除策略

**场景：** 设计师可以修改和删除自己创建的零部件，其他用户只能读取。

```yaml
策略名称: 零部件读写控制
对象类型: wt.part.WTPart
参与者:
  - 角色: 设计师 (Designer)
    权限: Read, Modify, Delete, Revise, Download
  - 角色: 审阅者 (Reviewer)
    权限: Read, Download
  - Everyone
    权限: Read
上下文: 当前产品
优先级: 50
```

#### 文档访问策略

**场景：** 仅文档所有者和管理员可以删除文档。

```yaml
策略名称: 文档删除权限控制
对象类型: wt.doc.WTDocument
参与者:
  - 角色: 文档所有者 (Creator/Owner)
    权限: Read, Modify, Delete, Revise, Download
  - 角色: 管理员 (Administrator)
    权限: Administer
  - Everyone
    权限: Read, Download
上下文: 所有上下文
优先级: 60
```

#### BOM 操作策略

**场景：** 控制用户对 BOM 结构的操作（添加/移除子件、替换等）。

```yaml
策略名称: BOM 结构编辑控制
对象类型: wt.part.WTPart
参与者:
  - 角色: BOM 管理员 (BOM Administrator)
    权限: Read, Modify, Create, Delete, Revise
  - 角色: 设计师
    权限: Read, Modify (仅修改自身负责的零部件)
  - Everyone
    权限: Read
上下文: 当前产品
优先级: 40
附加条件: Modify 操作仅允许修改状态为 "工作中" 的 BOM
```

#### 生命周期状态变更策略

**场景：** 仅特定角色可以触发生命周期状态变更。

```yaml
策略名称: 生命周期提交流程控制
对象类型: wt.part.WTPart (在"工作中"状态)
参与者:
  - 角色: 设计师 (具有提交权限)
    权限: Set State → "审阅中"
  - 角色: 审阅者 (具有批准权限)
    权限: Set State → "已发布" / "退回"
上下文: 当前产品
优先级: 30
```

---

## 下载/上传策略 (Download/Upload Policies)

下载/上传策略控制文件从 Windchill 中取出（下载）和存入（上传）的行为。这类策略独立于访问控制策略，在文件传输层面进行管控。

### 文件下载策略

**配置路径：**
```
站点管理 → 偏好设置 → 下载
(Site → Preferences → Download)
```

| 偏好设置 | 说明 | 推荐值 |
|---------|------|--------|
| `DownloadFileTransferEnabled` | 是否允许文件下载 | true |
| `DownloadMaxFileSize` | 单次下载最大文件大小 | 500MB |
| `DownloadZipMaxSize` | 压缩包下载最大大小 | 2GB |
| `DownloadAllowedBrowserTypes` | 允许下载的浏览器类型 | All |

### 文件上传策略

**配置路径：**
```
站点管理 → 偏好设置 → 上传
(Site → Preferences → Upload)
```

| 偏好设置 | 说明 | 推荐值 |
|---------|------|--------|
| `UploadMaxFileSize` | 单文件上传最大大小 | 500MB |
| `UploadAllowedExtensions` | 允许上传的文件扩展名 | .pdf .docx .xlsx .prt .asm .drw |
| `UploadBlockedExtensions` | 禁止上传的文件扩展名 | .exe .bat .dll .sh .vbs |
| `UploadMaxSimultaneousFiles` | 同时上传最大文件数 | 20 |
| `UploadVirusScanEnabled` | 是否启用上传病毒扫描 | true |

### CAD 文档传输策略

Windchill 与 CAD 工具的集成传输由 **Workgroup Manager (WGM)** 客户端控制。

**关键配置：**

1. **自动下载** — 当用户在 CAD 中打开 Windchill 对象时自动下载关联文件。
2. **自动上载** — 保存 CAD 文件时自动上传到 Windchill。
3. **冲突处理** — 文件版本冲突时的处理策略（覆盖 / 新建版本 / 提示用户）。
4. **文件锁定** — 编辑时自动锁定工作副本，防止多人同时编辑。

### 大文件策略配置

对于超过 1GB 的大文件传输，建议如下配置：

1. **启用分块上传（Chunked Upload）：**
   ```
   站点管理 → 偏好设置 → UploadChunkingEnabled = true
   UploadChunkSize = 52428800 (50MB)
   ```

2. **调整超时时间：**
   ```
   在 Tomcat 的 server.xml 中配置：
   connectionTimeout = 600000 (10分钟)
   maxPostSize = -1 (不限制)
   ```

3. **启用异步上传：**
   ```
   UploadAsyncMode = true
   ```

---

## 发布策略 (Publishing Policies)

发布策略控制 Windchill 如何将业务对象转换为可视化格式，供用户在线预览。

### Creo View 发布策略

**配置路径：**
```
站点管理 → 可视化 → 发布策略
(Site → Visualization → Publishing Policies)
```

| 策略 | 说明 |
|------|------|
| Creo View 发布 | 将 CAD 模型（Creo、NX、CATIA、SolidWorks 等）发布为 Creo View 格式（OL/PVZ） |
| 线程数配置 | Worker 线程数（建议 = CPU 核心数） |
| 发布超时 | 单个作业最大发布时长（建议 3600 秒） |
| 缓存策略 | 是否启用发布缓存，缓存清理周期 |
| LOD 设置 | 细节等级（Level of Detail）生成策略 |

### PDF 发布策略

| 策略项 | 说明 | 推荐值 |
|--------|------|--------|
| PDF 发布启用 | 是否允许将文档发布为 PDF | Enabled |
| 发布质量 | PDF 分辨率 | High (300 DPI) |
| 水印 | 是否添加水印 | 按业务需求 |
| 页眉页脚 | 是否包含文档编号、版本等信息 | Enabled |
| 自动发布 | 状态变更时自动发布 PDF | Enabled (发布后) |

### 发布队列配置

发布队列管理发布作业的排队和执行。

```
站点管理 → 发布队列管理
(Site → Publishing Queue Management)
```

| 参数 | 说明 | 推荐值 |
|------|------|--------|
| QueueName | 队列名称 | default |
| MaxConcurrentJobs | 最大并发作业数 | 4 |
| JobPriority | 默认作业优先级 | 50 |
| RetryCount | 失败重试次数 | 3 |
| RetryDelay | 重试间隔时间（秒） | 300 |

### 发布失败重试策略

当发布失败时，系统按以下策略处理：

1. **首次失败：** 立即重试 1 次。
2. **连续失败：** 间隔 5 分钟后重试，最多重试 3 次。
3. **致命失败：** 如检测到源文件损坏或 Worker 崩溃，标记为失败不再重试，发送告警通知管理员。
4. **超时处理：** 超过发布超时时间的作业，自动终止并标记为失败。

---

## 安全标签 (Security Labels)

安全标签是 Windchill 提供的额外安全层，允许根据内容的密级/分类对访问权限进行细分控制。

### 安全标签定义

**配置路径：**
```
站点管理 → 安全标签管理
(Site → Security Label Management)
```

安全标签是一个属性，可以赋值给业务对象。常见的安全标签：

| 标签名称 | 可选值 | 说明 |
|---------|--------|------|
| 密级 | 公开、内部、机密、绝密 | 信息保密等级 |
| 出口管制 | 受控、未受控 | 出口管制分类 |
| 知识产权 | 专利、商标、版权、无 | 知识产权类型 |

### 标签分配规则

1. **手动分配：** 用户在创建或编辑对象时手动选择安全标签值。
2. **自动分配：** 基于规则引擎自动为对象分配安全标签。
   - 按对象类型分配（如所有 CAD 文档标记为"内部"）
   - 按容器分配（如产品 A 标记为"机密"）
   - 按生命周期状态分配（如"已发布"状态自动升级密级）

### 标签访问控制

安全标签与 ACP 协同工作。在 ACP 中可以为每个安全标签值单独配置权限：

```yaml
示例配置:
对象类型: wt.part.WTPart
参与者:
  - 用户组: 核心设计组
    权限: Read, Modify
    安全标签条件: 密级 IN (公开, 内部)
  - 用户组: 设计经理组
    权限: Read, Modify, Download, Administer
    安全标签条件: 密级 IN (公开, 内部, 机密)
  - 用户组: 系统安全组
    权限: Administer
    安全标签条件: 密级 = 绝密
```

---

## 生命周期策略

生命周期策略控制业务对象在生命周期的各个阶段的行为。

### 生命周期模板设置

**配置路径：**
```
站点管理 → 生命周期管理 → 生命周期模板
(Site → Lifecycle Management → Lifecycle Templates)
```

生命周期模板包含：

1. **阶段定义：** 如 "工作中" → "审阅中" → "已发布" → "已废弃"
2. **状态名称：** 每个阶段的名称和描述
3. **转换规则：** 从一个阶段到另一个阶段的允许路径

### 状态转换权限

在每个生命周期状态转换上可以配置权限：

| 转换 | 源状态 | 目标状态 | 执行角色 | 是否需审批 |
|------|--------|---------|---------|-----------|
| 提交审阅 | 工作中 | 审阅中 | 设计师 | 否 |
| 批准 | 审阅中 | 已发布 | 产品经理 | 是（电子签名） |
| 退回 | 审阅中 | 工作中 | 审阅者 | 否 |
| 废弃 | 已发布 | 已废弃 | 产品经理 | 是 |

### 团队模板策略

生命周期模板可以与团队模板关联。当对象进入某个生命周期状态时，自动激活该状态的团队角色权限：

- **设计师：** 在读/写状态下拥有编辑权限
- **审阅者：** 在审阅状态下拥有查看和评论权限
- **产品经理：** 在发布状态下拥有批准权限

**配置示例：**

```
生命周期: 标准发布流程
阶段:
  - 工作中:
      团队角色: 设计师、BOM 管理员
      权限: 编辑
  - 审阅中:
      团队角色: 审阅者、产品经理
      权限: 只读 + 评论
  - 已发布:
      团队角色: Everyone
      权限: 只读
```

---

## 策略排查

### 策略未生效的原因排查

当用户反馈权限异常时，按以下步骤排查：

1. **检查策略是否激活：** 确保策略状态为 "Active"。
2. **检查策略优先级：** 确认是否有更高优先级的策略在生效。
3. **检查用户角色匹配：** 确认用户是否属于策略中指定的组或角色。
4. **检查对象类型匹配：** 确认操作的对象类型是否正确匹配策略配置。
5. **检查上下文范围：** 确认操作所在的产品/项目是否在策略的上下文范围内。
6. **检查生命周期状态：** 部分策略仅在特定生命周期状态生效。
7. **检查安全标签：** 如有安全标签配置，确认用户是否有对应标签的访问权限。
8. **检查策略有效期：** 确认策略是否在有效期内。

### 权限冲突分析

当多条策略同时匹配时，使用以下规则确定最终权限：

```mermaid
flowchart TD
    A[匹配多条策略] --> B{有明确的 Allow?}
    B -->|是| C{有明确的 Deny?}
    B -->|否| D[默认 Deny]
    C -->|否| E[Allow]
    C -->|是| F{比较优先级}
    F -->|Deny 优先级高| G[Deny]
    F -->|Allow 优先级高| E
    F -->|优先级相同| H{Deny 优先原则}
    H -->|生效| G
```

**关键原则：** 权限评估采用 **白名单模式（Allow Listing）**，未明确允许的操作默认禁止。

### 策略继承链追踪

策略生效顺序（从高到低）：

```
容器级特定策略（最高优先级）
   ↓
容器级默认策略
   ↓
组织级特定策略
   ↓
组织级默认策略
   ↓
站点级特定策略
   ↓
站点级默认策略（最低优先级）
```

**排查工具：** Windchill 提供 "权限查找器（Permission Finder）" 工具（管理员工具中），可以模拟用户的权限视图。

**使用方式：**
1. 导航至 `站点管理 → 权限策略管理 → 策略分析器`
2. 选择 **目标用户**
3. 选择 **目标对象** 或 **对象类型**
4. 点击 **分析**，系统将显示该用户对此对象的最终权限及策略匹配链。

---

## 数据库查询

以下 SQL 查询可用于排查策略配置和用户权限。

### 策略条目查询

```sql
-- 查询所有访问控制策略条目
SELECT *
FROM wnc12.policyentry
ORDER BY created_date DESC;

-- 查询特定策略的详细信息
SELECT *
FROM wnc12.policyentry
WHERE name LIKE '%零部件%';

-- 查询策略的参与者配置（关联表）
SELECT pe.name AS policy_name,
       pp.participant_type,
       pp.participant_name
FROM wnc12.policyentry pe
JOIN wnc12.policyparticipant pp ON pe.ida2a2 = pp.policy_ida2a2
ORDER BY pe.name;
```

### 权限查询

```sql
-- 查询权限设置
SELECT *
FROM wnc12.wtpermission;

-- 查询用户所属的所有用户组
SELECT u.name AS user_name, g.name AS group_name
FROM wnc12.wtuser u
JOIN wnc12.wtgroupmembership gm ON u.ida2a2 = gm.member_ida2a2
JOIN wnc12.wtgroup g ON gm.groups_ida2a2 = g.ida2a2
WHERE u.name = '用户名';

-- 查询特定用户对特定对象的权限
-- 注：以下查询需要结合策略解析，仅作参考
SELECT *
FROM wnc12.policyparticipant pp
WHERE pp.participant_name IN (
    '用户名',
    '组名',
    'Everyone'
);
```

### 生命周期策略查询

```sql
-- 查询生命周期模板
SELECT *
FROM wnc12.lifecycletemplate;

-- 查询生命周期状态定义
SELECT *
FROM wnc12.lifecyclestate;

-- 查询状态转换规则
SELECT *
FROM wnc12.stateconversion;
```

### 安全标签查询

```sql
-- 查询安全标签定义
SELECT *
FROM wnc12.securitylabel;

-- 查询对象的安全标签赋值
SELECT obj.ida2a2 AS object_id,
       sl.name AS label_name,
       slv.value AS label_value
FROM wnc12.securitylabelassignment sla
JOIN wnc12.securitylabel sl ON sla.label_ida2a2 = sl.ida2a2
JOIN wnc12.securitylabelvalue slv ON sla.labelvalue_ida2a2 = slv.ida2a2
JOIN wnc12.wtpart obj ON sla.object_ida2a2 = obj.ida2a2;
```

---

## 常见问题

### Q1: 为什么用户可以看到某个对象但无法下载文件？

**原因：** 用户的 ACP 权限中包含了 Read，但未包含 Download 权限。在 Windchill 中，Read 和 Download 是独立的权限项。

**解决方案：** 在 ACP 中为用户角色添加 Download 权限，或检查是否存在禁止下载的下载策略。

### Q2: 如何在产品间复制访问控制策略？

**解决方案：** Windchill 不支持直接复制 ACP 到其他容器。推荐做法：
1. 使用 Windchill 的 **策略导出/导入** 功能（站点管理 → 策略管理 → 导入/导出）。
2. 导出源产品的策略为 XML 文件。
3. 修改 XML 中的容器引用为目标产品。
4. 导入该 XML 到目标产品。

### Q3: 设置了 Deny 策略为什么仍然有权限？

**原因：** 可能存在更高优先级的 Allow 策略覆盖了 Deny 策略。需要检查：
- Deny 策略的优先级是否高于 Allow 策略。
- Deny 策略的对象类型和上下文是否精确匹配。
- 是否存在容器级或组织级的策略覆盖。

### Q4: 创建新用户组后策略未生效怎么办？

**排查步骤：**
1. 确认用户已成功添加到新组中（可以在组织 → 用户组中查看组成员）。
2. 确认策略中配置的是正确的组名称。
3. 确认策略已激活且优先级正确。
4. 用户需要重新登录才能获取新的组成员身份（组成员信息缓存在会话中）。

### Q5: 大量策略配置导致性能下降怎么办？

**建议：**
1. 合并相似的策略，减少策略数量（建议不超过 200 条活跃策略）。
2. 使用组管理用户，减少策略中直接引用单个用户。
3. 定期审计和清理不再使用的策略（禁用或删除）。
4. 避免在策略中使用过于宽泛的上下文（如"所有上下文"），尽量缩小到最小范围。

### Q6: 对象进入"已发布"状态后所有用户都能修改？

**原因：** 生命周期模板中，"已发布"状态没有正确配置只读权限。在生命周期模板中，"已发布"状态应该只赋予 Read 权限（不含 Modify）。

**解决方案：** 编辑生命周期模板，调整"已发布"状态的团队模板权限，移除 Modify/Create/Delete 权限。

### Q7: 为什么安全标签配置后用户无法查看任何对象？

**原因：** 安全标签的默认访问策略为 Deny。如果安全标签已分配但未配置对应的访问策略，所有用户（包括管理员）可能被拒绝访问。

**解决方案：**
1. 检查安全标签的默认访问规则。
2. 为每个安全标签值配置相应的 ACP。
3. 确保管理员组拥有所有标签值的访问权限。

### Q8: 如何审计当前所有生效的策略？

**建议方法：**
1. 使用 SQL 查询导出 `wnc12.policyentry` 表数据。
2. 使用 Windchill 提供的 **Policy Report** 功能（站点管理 → 报告 → 策略报告）。
3. 编写脚本定期（如每月）导出策略配置并归档，与变更记录对比。
4. 使用 Windchill 的 **策略分析器** 对关键业务场景进行模拟验证。

### Q9: 策略修改后多久生效？

**回答：** 策略修改后立即生效，无需重启服务器。但需注意：
- 已登录用户的会话权限不会自动刷新，需要重新登录。
- 已加载到内存的策略缓存最多有 5 分钟延迟（可在 wt.properties 中配置 `wt.policy.cache.expiration` 调整缓存刷新间隔）。

### Q10: 为什么管理员也无法访问某个对象？

**排查步骤：**
1. 检查对象上是否设置了 **安全标签** 且管理员缺少对应标签权限。
2. 检查是否存在 **容器（产品/项目）已归档或已关闭** 的情况。
3. 检查对象是否已被 **检出（Checked Out）**，且检出者非管理员。
4. 检查是否存在 **排斥性 Deny 策略**，该策略的优先级高于管理员角色。
5. 检查数据库中的对象权限记录是否存在异常。

---

## 参考资料

1. **PTC Windchill Policy Administration Guide** — PTC 官方策略管理指南
2. **Windchill 安全管理员指南** — Windchill Security Administration Guide
3. **Windchill 帮助中心** — `https://<your-server>/Windchill/help/`
4. **PTC 社区** — `https://community.ptc.com/t5/Windchill/ct-p/Windchill`
5. **Windchill 性能调优指南** — Windchill Performance Tuning Guide

---

> 文档版本：A1 | 最后更新：2025年
> 本文档为内部 SOP，如有疑问请联系系统管理员。
