# Windchill 变更管理操作流程

> 适用版本：Windchill PDMLink 11.x / 12.x
> 文档编号：PISX-SOP-SYS-XXX
> 文档版本：v2.0
> 最后更新：2026-06-24

---

## 1 概述

变更管理是 Windchill PLM 系统的核心业务流程，用于管控工程变更的完整生命周期。所有对已发布物料、图纸、BOM 结构的修改，必须通过变更管理流程进行，以确保变更可追溯、可审计。

### 1.1 适用场景

- **设计变更**：产品设计完成后需要对零部件尺寸、材料、工艺进行修改
- **降本优化**：替代物料、减少物料种类、工艺简化的变更
- **质量问题整改**：因生产/质检发现问题需要修改设计
- **客户需求变更**：客户提出规格调整需求
- **法规/标准更新**：需符合新国标或行业标准

### 1.2 核心对象概念

| 对象 | 英文全称 | 缩写 | 用途 |
|------|----------|------|------|
| 变更请求 | Change Request | **CR** | 提出变更需求，说明变更原因和内容，走审批 |
| 变更通告 | Change Notice (Order) | **CO/ECN** | 执行变更操作（修改、添加、移除、取代、废止） |
| 问题报告 | Problem Report | **PR** | 报告质量/设计问题（可选，关联 CR） |
| 偏差许可 | Variance | **VAR** | 临时偏差许可（可选） |

### 1.3 角色与权限

| 角色 | 所需权限 | 职责 |
|------|----------|------|
| 申请人（Requester） | 变更创建权限 | 填写变更请求，提供变更理由和受影响对象 |
| 审批人（Approver） | 工作流审批权限 | 审查变更可行性，批准/驳回/退回 |
| 执行人（Implementor） | 部件/文档修改权限 | 在 CO 中执行具体变更操作 |
| 管理员（Administrator） | 所有权限 | 处理异常，强制关闭/恢复变更 |

### 1.4 前置条件

- 拥有 Windchill 登录账号及变更创建权限
- 了解企业物料编码规则和 BOM 结构
- 受影响对象（部件/文档）已存在于系统中
- 如需通过 knowagent 操作，需配置好 Windchill OData 连接（参见 [Windchill-AD集成配置指南](Windchill-AD集成配置指南.md)）
- 如需创建 CR/CO（OData 不支持的操作），需配置 SSH 连接和 WindchillAgent

---

## 2 架构与流程

### 2.1 整体流程图

```mermaid
flowchart TD
    A[变更需求提出] --> B{是否需要正式变更?}
    B -->|否| C[直接修改在制品]
    B -->|是| D[创建变更请求 CR]
    
    D --> E[CR 审批工作流]
    E -->|拒绝| F[结束/修改后重提]
    E -->|退回修改| D
    E -->|批准| G[创建变更通告 CO]
    
    G --> H[在 CO 中添加变更操作]
    H --> I[逐项执行变更]
    I --> J{每项操作}
    J -->|修改完毕| K[标记完成]
    K --> I
    
    J --> L[CO 审核工作流]
    L -->|不通过| M[退回修改]
    M --> I
    L -->|通过| N[关闭变更]
    
    N --> O[关联对象状态更新]
    O --> P[通知相关人员]
```

### 2.2 生命周期状态流转

```mermaid
stateDiagram-v2
    [*] --> UNDER_REVIEW: CR 提交
    UNDER_REVIEW --> APPROVED: 审批通过
    UNDER_REVIEW --> REJECTED: 审批拒绝
    UNDER_REVIEW --> WITHDRAWN: 撤回
    
    APPROVED --> IMPLEMENTING: 创建 CO
    
    IMPLEMENTING --> COMPLETED: 所有操作完成
    COMPLETED --> CLOSED: 审核关闭
    CLOSED --> [*]
```

### 2.3 系统架构对接

```mermaid
flowchart LR
    subgraph "用户操作方式"
        WEB[Windchill Web UI]
        KNA[Knowagent 智能助手]
    end
    
    subgraph "API 层"
        OData[WRS OData API<br/>查询/审批/状态变更]
        SSH[SSH + WindchillAgent<br/>创建 CR/CO]
    end
    
    subgraph "数据库"
        DB[(Oracle DB<br/>变更管理表)]
    end
    
    WEB --> OData
    WEB --> SSH
    KNA --> OData
    KNA --> SSH
    OData --> DB
    SSH --> DB
```

---

## 3 操作步骤

### 3.1 创建变更请求（CR）

#### 方式一：通过 Windchill Web UI

1. 登录 Windchill，导航到 **"变更"（Change）** → **"变更请求"（Change Requests）**
2. 点击 **"新建变更请求"（New Change Request）**
3. 填写主要字段：

| 字段 | 必填 | 说明 | 示例 |
|------|------|------|------|
| 主题（Subject） | 是 | 简洁描述变更内容 | "XXX 支架材料由 Q235 改为 304 不锈钢" |
| 紧急程度（Priority） | 是 | 紧急/高/中/低 | 中 |
| 类别（Category） | 是 | 设计变更/工艺变更/物料替代 | 设计变更 |
| 描述（Description） | 是 | 详细说明变更原因、影响范围 | 详见下方说明 |
| 受影响对象（Affected Objects） | 推荐 | 关联受影响的部件/文档 | 选择对应物料编号 |
| 原因（Reason） | 是 | 变更的驱动力 | 降本/质量提升/客户要求 |

4. 点击 **"完成"（Finish）** 提交
5. 系统自动启动审批工作流

#### 方式二：通过 knowagent 智能助手

使用 `windchill_create_cr` 工具创建：

```
windchill_create_cr(
    subject="XXX 支架材料变更",
    description="将 Q235 改为 304 不锈钢，提升耐腐蚀性能"
)
```

> **注意**：OData ChangeMgmt API 不支持 CREATE 操作，创建 CR/CO 需要通过 SSH + WindchillAgent 执行。请确保 knowagent 已配置 SSH 连接参数。

#### 方式三：通过 Windchill REST API 直接调用

```bash
# 查询 CR 列表（OData）
curl -u wcadmin:wcadmin \
  "http://localhost:7380/Windchill/servlet/odata/v1/ChangeMgmt/ChangeRequests?\
$top=10&$orderby=CreatedOn desc"
```

### 3.2 变更审批

#### 查看待审批任务

**Web UI 方式：**
1. 首页 → **"我的任务"（My Tasks）** → 查看待审批的变更请求
2. 点击任务进入详情页 → 查看变更内容、受影响对象、原因说明

**knowagent 方式：**

```
# 查询待处理任务
windchill_query_workitems(status="ACTIVE", max_results="20")

# 查询变更请求列表
windchill_query_change_requests(max_results="20")

# 查询变更通告列表
windchill_query_change_orders(max_results="20")
```

#### 审批操作

| 动作 | Web UI 按钮 | knowagent 工具 | 含义 |
|------|-------------|----------------|------|
| 批准 | **"批准"（Approve）** | `windchill_approve_task(task_id, comment)` | 同意变更 |
| 驳回 | **"拒绝"（Reject）** | `windchill_reject_task(task_id, comment)` | 不同意，流程终止 |
| 退回 | **"退回"（Return）** | 需在 UI 操作 | 退回给申请人修改 |
| 转派 | **"重新分配"** | `windchill_reassign_task(task_id, user_name)` | 转给其他人审批 |

**操作说明：**

```bash
# 查询工作流任务ID
windchill_query_workitems(status="ACTIVE")

# 审批通过
windchill_approve_task(
    task_id="OR:wt.workflow.workitem.WorkItem:123456",
    comment="审核通过，同意发起变更"
)

# 驳回
windchill_reject_task(
    task_id="OR:wt.workflow.workitem.WorkItem:123456",
    comment="缺少强度计算报告，请补充后重新提交"
)

# 转派
windchill_reassign_task(
    task_id="OR:wt.workflow.workitem.WorkItem:123456",
    user_name="zhangsan",
    comment="此项变更属结构专业，转交张工审核"
)
```

### 3.3 创建变更通告（CO/ECN）

CR 审批通过后，进入变更执行阶段。

#### Web UI 方式

1. 在 CR 详情页 → 点击 **"新建变更通告"（New Change Notice）**
2. 填写 CO 基本信息（主题、描述等）
3. 在 CO 中添加变更操作条目：

| 操作类型 | 说明 | 使用场景 |
|---------|------|---------|
| 修改（Modify） | 修改现有部件属性 | 改材料、改尺寸、改描述 |
| 添加（Add） | 添加新部件到 BOM | 增加新零件 |
| 移除（Remove） | 从 BOM 中移除部件 | 删除不用的零件 |
| 取代（Replace） | 用新件替换旧件 | 替代物料、供应商变更 |
| 废止（Obsolete） | 标记部件为废止 | 产品淘汰、物料停用 |

#### knowagent 方式

```
windchill_create_co(
    subject="XXX 支架变更通告",
    description="将 Q235 支架改为 304 不锈钢支架，对应 CR-000123"
)
```

### 3.4 执行变更操作

在 CO 中逐项执行变更操作：

1. 选择一条操作条目 → 点击 **"执行"（Execute）**
2. 系统自动检出（Check Out）受影响对象
3. 执行具体操作（如在 BOM 中添加/移除子件）
4. 检入（Check In）对象 → 系统自动生成新版本
5. 在 CO 条目中标记 **"已完成"（Completed）**

**BOM 变更操作示例：**

```bash
# 添加子件到 BOM
windchill_add_bom_item(
    parent_number="1000-0001",
    child_number="1000-0002",
    quantity=4
)

# 从 BOM 中移除子件
windchill_delete_bom_item(
    parent_number="1000-0001",
    child_number="1000-0003"
)

# 修订（升版）物料
windchill_revise_part(number="1000-0002")

# 更新物料属性
windchill_update_part(
    number="1000-0002",
    field="材质",
    value="304不锈钢"
)

# 废止物料
windchill_obsolete_part(number="1000-0009")
```

### 3.5 关闭变更

1. 所有变更操作执行完毕后，在 CO 页面点击 **"完成"（Complete）**
2. 系统启动 CO 审核工作流
3. 审核通过后：
   - CO 状态变为 **CLOSED**
   - 受影响的部件/文档状态更新（如部件从 In Review → Released）
   - 系统自动发送通知

---

## 4 常见问题排查

### Q1：CR 审批被驳回，如何重新提交？

**表现**：审批人点击"拒绝"，CR 状态变为 REJECTED。

**处理步骤：**
1. 查看审批意见（在审批历史中查看驳回原因）
2. 修改变更内容或补充材料
3. 与审批人沟通确认修改方案
4. 重新创建新的 CR（Windchill 不支持直接重新提交已拒绝的 CR）
5. 可在新 CR 中注明"此 CR 为对 CR-000XXX 的重新提交"

**knowagent 查询：**
```bash
# 查看被拒绝的 CR
windchill_query_change_requests(max_results="20")

# 查看审批人意见（通过工作流历史）
windchill_oracle_sql(
    sql="SELECT '操作: '||ACTION||CHR(10)||'意见: '||COMMENTS
         FROM wtworkitemhistory
         WHERE name='CR-000123'
         ORDER BY EVENT_DATE DESC"
)
```

### Q2：变更通告（CO）无法执行变更操作

**可能原因及排查：**

| 原因 | 现象 | 排查方法 | 解决 |
|------|------|----------|------|
| 对象已被检出 | 报错 object already checked out | 查看对象锁定状态 | 强制撤检出或联系管理员 |
| 权限不足 | 操作按钮灰色 | 检查用户权限 | 联系管理员赋权 |
| 对象状态不允许修改 | 报错 state transition invalid | 查看对象生命周期状态 | 先执行状态变更 |
| 对象版本已过时 | 报错 obsolete version | 检查最新版本 | 修订到最新版本再操作 |

**knowagent 排查：**
```bash
# 查询对象当前状态
windchill_query_by_number(number="1000-0002")

# 查询 BOM 结构
windchill_query_bom(part_number="1000-0001")

# 查看工作流任务状态
windchill_query_workitems(status="ACTIVE")
```

### Q3：如何查看变更历史？

**Web UI 方式：**
进入 CR/CO 详情页 → **"审计"（Audit）** 标签页 → 查看所有操作记录和时间戳。

**数据库查询方式：**
```sql
-- 查看变更请求的生命周期历史
SELECT cr.Number AS 变更编号,
       cr.Name AS 变更主题,
       cr.State AS 当前状态,
       cr.CreateTimestamp AS 创建时间,
       cr.LastModified AS 最后修改时间
FROM wtchangeorder2 cr
WHERE cr.Number LIKE 'CR-%'
ORDER BY cr.CreateTimestamp DESC;

-- 查看变更操作的详细审计日志
SELECT wih.ACTION AS 操作类型,
       wih.COMMENTS AS 操作意见,
       wih.EVENT_DATE AS 操作时间,
       wih.USER_ID AS 操作人
FROM wtworkitemhistory wih
JOIN wtchangeorder2 co ON wih.NAME = co.NUMBER
WHERE co.NUMBER = 'CR-000123'
ORDER BY wih.EVENT_DATE DESC;

-- 查看 CR 关联的 CO
SELECT co.Number AS 变更通告编号,
       co.Name AS 变更通告主题,
       co.State AS 状态,
       co.CreateTimestamp AS 创建时间
FROM wtchangeorder2 co
WHERE co.Number LIKE 'CO-%'
  AND co.ID IN (
    SELECT CO.ID
    FROM wtobjectreference ref
    JOIN wtchangeorder2 CR ON ref.ROLE_BOBJECT_ID = CR.ID
    JOIN wtchangeorder2 CO ON ref.ROLE_AOBJECT_ID = CO.ID
    WHERE CR.Number = 'CR-000123'
  );
```

### Q4：变更完成后，关联的 BOM 没有更新？

**可能原因：**
- CO 未正确关闭（状态仍为 IMPLEMENTING 或 UNDER_REVIEW）
- BOM 变更操作未完成标记
- 基线（Baseline）未更新

**排查步骤：**
1. 确认 CO 状态是否为 CLOSED
2. 检查 CO 中的每个操作条目是否都已标记为"已完成"
3. 使用 `windchill_query_bom` 验证 BOM 是否已更新

```bash
# 检查 CO 状态
windchill_query_change_orders(max_results="20")

# 检查 BOM 是否已更新
windchill_query_bom(part_number="1000-0001")
```

### Q5：已关闭的 CR/CO 如何重新打开？

**规则：** Windchill 标准流程不允许重新打开已关闭的 CR/CO。

**处理方案：**
1. **方案一（推荐）：** 创建新的 CR，在描述中引用原 CR 编号
2. **方案二（管理员操作）：** 直接修改数据库状态（谨慎操作）

```bash
# 方案二：管理员直接修改数据库（慎用！）
windchill_oracle_sql(
    sql="UPDATE wtchangeorder2
         SET STATE='IMPLEMENTING', LASTMODIFIED=SYSDATE
         WHERE NUMBER='CR-000123'
           AND STATE='CLOSED'"
)
```

> **警告：** 直接修改数据库状态会绕过工作流和生命周期校验，可能造成数据不一致。仅在紧急情况下由管理员操作。

### Q6：紧急变更如何处理？

**场景：** 生产线上发现设计错误，需要立即修改防止停产。

**推荐做法：**
1. 优先使用 **电话/会议沟通** 快速对齐方案
2. 创建 CR 并选择紧急程度 = **"紧急"（Urgent）**
3. 联系审批人加速审批（通过企业微信、电话等）
4. 审批通过后立即执行变更
5. 事后补充完整的变更文档

**knowagent 自动通知：**
```bash
# 发送企业微信通知给审批人
windchill_send_wecom_message(
    user_id="zhangsan",
    content="紧急变更 CR-000124 已提交，请尽快审批。变更内容：XXX 模具尺寸修正，原因：生产线停工待料。"
)
```

### Q7：批量变更多个物料的 BOM 结构？

**场景：** 产品系列调整，需要批量修改多个部件的 BOM。

**操作建议：**
1. 如果变更内容一致，可在同一个 CO 中添加多个受影响对象
2. 对每个对象分别执行变更操作
3. CO 的审核工作流会统一审核所有变更

```bash
# 逐个添加 BOM 子件
windchill_add_bom_item(parent_number="2000-0001", child_number="1000-0010", quantity=2)
windchill_add_bom_item(parent_number="2000-0002", child_number="1000-0010", quantity=2)
windchill_add_bom_item(parent_number="2000-0003", child_number="1000-0010", quantity=1)
```

---

## 5 数据库排查语句

以下 SQL 通过 `windchill_oracle_sql` 工具执行，用于变更管理的日常排查。

### 5.1 查看所有待审批的变更相关任务

```sql
-- 查询当前所有活跃的工作流任务（待审批/待处理）
SELECT wi.ID,
       wi.NAME AS 任务名称,
       wi.STATE AS 状态,
       wi.PRIORITY AS 优先级,
       wi.CREATE_TIMESTAMP AS 创建时间,
       wi.DEADLINE AS 截止时间
FROM wfworkitem wi
WHERE wi.STATE IN ('ACTIVE', 'POTENTIAL')
ORDER BY wi.DEADLINE ASC, wi.PRIORITY DESC;
```

### 5.2 统计变更数量

```sql
-- 按状态统计变更请求
SELECT STATE AS 状态, COUNT(*) AS 数量
FROM wtchangeorder2
WHERE NUMBER LIKE 'CR-%'
GROUP BY STATE
ORDER BY COUNT(*) DESC;

-- 按状态统计变更通告
SELECT STATE AS 状态, COUNT(*) AS 数量
FROM wtchangeorder2
WHERE NUMBER LIKE 'CO-%' OR NUMBER LIKE 'ECN-%'
GROUP BY STATE
ORDER BY COUNT(*) DESC;

-- 本月新增变更请求
SELECT COUNT(*) AS 本月新增CR
FROM wtchangeorder2
WHERE NUMBER LIKE 'CR-%'
  AND CreateTimestamp >= TRUNC(SYSDATE, 'MM');
```

### 5.3 查找超时的变更任务

```sql
-- 查找超过截止日期仍未完成的活跃任务
SELECT wi.NAME AS 任务名称,
       wi.STATE AS 状态,
       wi.CREATE_TIMESTAMP AS 创建时间,
       wi.DEADLINE AS 截止时间,
       ROUND(SYSDATE - wi.DEADLINE, 1) AS 超期天数
FROM wfworkitem wi
WHERE wi.STATE = 'ACTIVE'
  AND wi.DEADLINE < SYSDATE
ORDER BY 超期天数 DESC;
```

### 5.4 查看特定变更的完整审批链

```sql
-- 查看 CR-000123 的完整审批链
SELECT wih.NAME AS 对象编号,
       wih.ACTION AS 操作,
       wih.COMMENTS AS 意见,
       wih.EVENT_DATE AS 时间,
       wih.USER_ID AS 操作人
FROM wtworkitemhistory wih
WHERE wih.NAME = 'CR-000123'
ORDER BY wih.EVENT_DATE ASC;
```

### 5.5 查询用户变更操作记录

```sql
-- 查询某个用户最近的操作记录
SELECT wih.NAME AS 对象编号,
       wih.ACTION AS 操作类型,
       wih.EVENT_DATE AS 操作时间,
       wih.COMMENTS AS 操作备注
FROM wtworkitemhistory wih
WHERE wih.USER_ID = 'zhangsan'
  AND wih.EVENT_DATE >= SYSDATE - 30
ORDER BY wih.EVENT_DATE DESC;
```

### 5.6 查看 CO 中包含的变更操作条目

```sql
-- 查看 CO 中包含的变更操作条目
SELECT chan.Number AS 变更编号,
       chan.Name AS 变更名称,
       chan.State AS 变更状态,
       act.ACTION_NAME AS 操作类型,
       act.TARGET_TYPE AS 目标类型,
       act.TARGET_NAME AS 目标名称,
       act.COMPLETED AS 是否完成
FROM wtchangeorder2 chan
JOIN wtchangeactivity act ON chan.ID2A2 = act.IDA2A2
WHERE chan.Number = 'CO-000456'
ORDER BY act.IDA3A5;
```

---

## 6 Knowagent 工具对照

本 SOP 中涉及的 knowagent 智能助手工具汇总：

### 6.1 变更管理专用工具

| 工具名称 | 功能 | 对应操作 | API 方式 |
|----------|------|---------|----------|
| `windchill_create_cr` | 创建变更请求(CR) | 3.1 | SSH + WindchillAgent |
| `windchill_create_co` | 创建变更通告(CO/ECN) | 3.3 | SSH + WindchillAgent |
| `windchill_query_change_requests` | 查询变更请求列表 | 3.2 | OData ChangeMgmt |
| `windchill_query_change_orders` | 查询变更通告列表 | 3.2 | OData ChangeMgmt |
| `windchill_approve_task` | 审批工作流任务 | 3.2 | OData Workflow |
| `windchill_reject_task` | 驳回工作流任务 | 3.2 | OData Workflow |
| `windchill_reassign_task` | 转派工作流任务 | 3.2 | OData Workflow |
| `windchill_save_workitem` | 暂存工作流任务 | 3.2 | OData Workflow |
| `windchill_query_workitems` | 查询工作流任务 | 3.2 | OData Workflow |

### 6.2 关联操作工具

| 工具名称 | 功能 | 相关章节 |
|----------|------|---------|
| `windchill_add_bom_item` | 添加 BOM 子件 | 3.4 |
| `windchill_delete_bom_item` | 删除 BOM 子件 | 3.4 |
| `windchill_revise_part` | 修订/升版物料 | 3.4 |
| `windchill_update_part` | 更新物料属性 | 3.4 |
| `windchill_obsolete_part` | 废止物料 | 3.4 |
| `windchill_query_bom` | 查询 BOM 结构 | 3.4, Q4 |
| `windchill_query_by_number` | 按编号查物料 | Q2 |
| `windchill_oracle_sql` | 执行 Oracle SQL | 4, 5 |
| `windchill_send_wecom_message` | 发送企业微信消息 | Q6 |
| `windchill_get_workitem_reassign_user_list` | 获取可转派的用户列表 | 3.2 |

---

## 7 验证检查清单

变更操作完成后，请逐项确认：

- [ ] CR 状态已变为 APPROVED（审批通过）
- [ ] CO 已基于 CR 正确创建
- [ ] CO 中所有变更操作条目均已标记为"已完成"
- [ ] 受影响对象的版本已正确升版（如 A.1 → A.2）
- [ ] BOM 结构已按预期更新（新增/删除/修改的子件）
- [ ] 物料属性（材料、重量、描述等）已正确变更
- [ ] CO 状态已变为 CLOSED（关闭）
- [ ] 审批工作流中的所有人都已完成任务
- [ ] 相关人员已收到变更完成通知
- [ ] 变更影响的下游数据（ERP 接口、文档、图纸等）已同步更新

---

## 8 最佳实践与注意事项

### 8.1 变更管理原则

1. **先沟通后提交**：重大变更建议先与审批人沟通确认，避免被驳回造成重复工作
2. **变更理由充分**：CR 的描述应清晰说明"为什么变"和"变了什么"，不可模糊
3. **影响范围明确**：在受影响对象中完整列出所有受影响的物料、文档和 BOM
4. **一个 CR 对应一个主题**：不要在一个 CR 中掺杂多个不相关的变更
5. **及时关闭**：变更操作完成后及时提交关闭审核，避免积压

### 8.2 避免常见错误

- **不要** 跳过 CR 直接创建 CO（违反变更管理流程）
- **不要** 通过直接修改数据库来完成变更（失去追溯）
- **不要** 在 CR 审批通过前就开始执行变更（风险高）
- **不要** 忘记在 CO 中关联完整的受影响对象列表
- **不要** 将已发布的部件检出后长期不检入（阻塞其他人操作）

### 8.3 性能建议

- 大量 BOM 变更时建议分批操作，避免单个 CO 包含过多操作条目
- 定期清理已完成的工作流实例，减少数据库负担（参见 [Windchill-系统性能优化指南](Windchill-系统性能优化指南.md)）
- 使用 knowagent 进行批量查询可比 UI 操作更高效

---

## 相关文档

- [创建物料操作手册](Windchill-创建物料操作手册.md)
- [BOM 搭建操作指南](Windchill-BOM搭建指南.md)
- [工作流常见问题排查](Windchill-工作流排查指南.md)
- [图纸发布操作流程](Windchill-图纸发布流程.md)
- [系统性能优化指南](Windchill-系统性能优化指南.md)
- [ERP 集成排查指南](Windchill-ERP集成排查指南.md)
