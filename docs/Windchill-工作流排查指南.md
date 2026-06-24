# Windchill 工作流排查指南

> 版本: v2.0 / 最后更新: 2026-06-24  
> 适用: Windchill 11.0 / 12.x  
> 配套工具: knowagent (知行 AI Agent)

---

## 1. 概述

### 1.1 用途

本指南为 Windchill 工作流模块的运维与开发人员提供系统化的排查方法论。涵盖工作流引擎原理、knowagent 工具对接、数据库级排查、典型案例分析和验证检查清单。

### 1.2 适用场景

- 工作流无法启动/路由卡住
- 审批任务未送达或通知丢失
- 路由事件执行失败
- 工作流变量值异常
- 任务列表显示不完全
- knowagent 工具调用异常
- 性能问题（审批延迟、死锁）

### 1.3 前置条件

- 拥有 Windchill 数据库查询权限（至少 SELECT）
- 能访问 Windchill Method Server 日志（`<WT_HOME>/logs/stdout.log`）
- knowagent 已部署并能调用 Windchill OData API
- 了解 Windchill 基本概念：工作流模板、活动、路由、变量、截止时间

### 1.4 knowagent 工具映射表

| knowagent 工具 | Windchill 操作 | 对应 OData 端点 |
|---|---|---|
| `query_windchill_workflows` | 查询工作流实例 | `/odata/PTC.Workflow.WorkflowInstance` |
| `query_windchill_tasks` | 查询待办任务 | `/odata/PTC.Workflow.WorkItem` |
| `approve_windchill_task` | 审批任务 | `/odata/PTC.Workflow.WorkItem(…)/PTC.Workflow.CompleteWorkItem` |
| `reject_windchill_task` | 驳回任务 | 同上，附带否决意见 |
| `reassign_windchill_task` | 转派任务 | `/odata/PTC.Workflow.WorkItem(…)/PTC.Workflow.ReassignWorkItem` |
| `hold_windchill_task` | 暂存任务 | `/odata/PTC.Workflow.WorkItem(…)/PTC.Workflow.HoldWorkItem` |

### 1.5 关联文档

| 文档 | 内容 |
|---|---|
| `Windchill-OData-API.md` | OData REST API 完整参考 |
| `Windchill-MethodServer-日志排查.md` | Method Server 日志分析方法 |
| `Windchill-性能优化.md` | 数据库/服务器性能调优 |
| `Windchill-变更管理.md` | 变更对象（CR/ECO/ECN）工作流配置 |

---

## 2. 工作流引擎架构与原理

### 2.1 核心组件架构

```
┌──────────────────────────────────────────────────────────────┐
│                    Windchill Method Server                    │
│                                                              │
│  ┌─────────────────┐   ┌─────────────────┐                  │
│  │ Workflow Manager │   │  WorkItem Manager│                 │
│  │ (wt.workflow)    │   │  (wt.workflow.work)                 │
│  └────────┬────────┘   └────────┬────────┘                  │
│           │                     │                            │
│           ▼                     ▼                            │
│  ┌──────────────────────────────────────────┐                │
│  │           Routing Engine                  │               │
│  │  (RouteProcessor, ActivitySolver)         │               │
│  └────────────────┬─────────────────────────┘               │
│                   │                                         │
│                   ▼                                         │
│  ┌──────────────────────────────────────────┐                │
│  │          Notification Manager             │               │
│  │  (wt.notification)                        │               │
│  └──────────────────────────────────────────┘               │
│                                                              │
└──────────────────────────┬───────────────────────────────────┘
                           │
                           ▼
┌──────────────────────────────────────────────────────────────┐
│                       Database (Oracle)                       │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐    │
│  │WFTemplate│  │WFInstance│  │WorkItem  │  │RouteEvent│     │
│  │  _Master │  │          │  │          │  │          │     │
│  └──────────┘  └──────────┘  └──────────┘  └──────────┘     │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐                  │
│  │Activity  │  │Variable  │  │Deadline  │                   │
│  │   _Master│  │          │  │          │                   │
│  └──────────┘  └──────────┘  └──────────┘                  │
└──────────────────────────────────────────────────────────────┘
```

### 2.2 工作流实例生命周期

```
Created ──→ Initiated ──→ In Progress ──→ Completed
                │               │
                ▼               ▼
            Terminated      Suspended
                                │
                                ▼
                            Resumed ──→ In Progress
```

| 状态 | 含义 | 典型时长 |
|---|---|---|
| `CREATED` | 实例已创建，未启动 | 瞬时 |
| `INITIATED` | 已启动，首个活动未完成 | 取决于首个活动 |
| `IN_PROGRESS` | 运行中，至少一个活动激活 | 数小时~数周 |
| `SUSPENDED` | 已暂停（手动或超时） | 不定 |
| `TERMINATED` | 已终止（手动或错误） | 终态 |
| `COMPLETED` | 正常完成 | 终态 |

### 2.3 数据库表关系 ER 图

```
┌──────────────┐     ┌──────────────────┐     ┌──────────────────┐
│WFTemplate    │1──N│ WFTemplateVersion │1──N│ ActivityMaster   │
│  Master      │     │                   │     │                  │
└──────────────┘     └───────────────────┘     └──────────────────┘
       │                                                │
       │ 1                                               │ 1
       ▼                                                ▼
┌──────────────┐     ┌──────────────────┐     ┌──────────────────┐
│WFInstance    │N──1│ WFTemplateVersion │     │ ActivityInstance │
│              │     │                   │     │                  │
│ (wfc*表)     │     └──────────────────┘     │ (wfc*表)         │
└──────┬───────┘                               └────────┬─────────┘
       │ 1                                              │ 1
       ▼                                                ▼
┌──────────────────┐                          ┌──────────────────┐
│ WorkItem         │                          │ RouteEvent       │
│ (WI_*表)         │N─────────────────────────│ (RouteEvent表)   │
│                  │                          │                  │
│ assignee/role    │                          │ eventType/time   │
└──────────────────┘                          └──────────────────┘
       │
       ▼
┌──────────────────┐
│ NotificationQueue│
│ (NQ_*表)         │
└──────────────────┘
```

### 2.4 Windchill 各版本工作流引擎变化

| 版本 | 主要变化 |
|---|---|
| Windchill 10.x | 传统引擎，ActivityMaster/WorkItem 存储在同一 schema |
| Windchill 11.0 | 引入 OData 接口，新增 WFC 系列视图表 |
| Windchill 11.1 | 路由事件日志增强，增加 RouteEvent 表 |
| Windchill 12.0 | 性能优化，新增并行活动引擎改进 |
| Windchill 12.1+ | 通知模块重构，支持邮件+即时通讯双通道 |

---

## 3. knowagent 工具对接

### 3.1 查询工作流实例

**工具**: `query_windchill_workflows`

**参数表**:

| 参数 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `status` | string | 否 | 过滤状态 (CREATED/INITIATED/IN_PROGRESS/COMPLETED/TERMINATED) |
| `template_name` | string | 否 | 模板名称模糊匹配 |
| `context_oid` | string | 否 | 关联业务对象 OID（如 ECO 的 oid） |
| `created_after` | datetime | 否 | 创建时间下限 |
| `limit` | int | 否 | 返回条数上限（默认 20, 最大 100） |

**示例调用**:

```json
{
  "tool": "query_windchill_workflows",
  "parameters": {
    "status": "IN_PROGRESS",
    "template_name": "ECO Approval",
    "limit": 10
  }
}
```

**OData 直接调用**:

```
GET /odata/PTC.Workflow.WorkflowInstance?$filter=state/Value eq 'IN_PROGRESS' and contains(templateName/Value,'ECO Approval')&$top=10
```

**返回字段说明**:

| 字段 | 说明 |
|---|---|
| `ID` | 工作流实例 ID（WfInstance 的 ClassName+IDA2A5） |
| `templateName/Value` | 模板名称 |
| `state/Value` | 当前状态 |
| `context/Value` | 关联业务对象的 ClassName+IDA2A5 |
| `initiator/Value` | 发起人 |
| `createdOn/Value` | 创建时间 |
| `lastModified/Value` | 最后修改时间 |

### 3.2 查询待办任务

**工具**: `query_windchill_tasks`

**参数表**:

| 参数 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `user_id` | string | 否 | 用户 ID（不传则查询全部） |
| `status` | string | 否 | 过滤状态 (ACTIVE/COMPLETED/HOLD) |
| `wf_instance_id` | string | 否 | 按工作流实例 ID 过滤 |
| `activity_name` | string | 否 | 活动名称模糊匹配 |
| `limit` | int | 否 | 返回条数上限（默认 50, 最大 200） |

**示例调用**:

```json
{
  "tool": "query_windchill_tasks",
  "parameters": {
    "user_id": "wcadmin",
    "status": "ACTIVE",
    "limit": 20
  }
}
```

**OData 直接调用**:

```
GET /odata/PTC.Workflow.WorkItem?$filter=status/Value eq 'ACTIVE' and (assignee/Value eq 'wcadmin' or contains(secondaryAssignees/Value,'wcadmin'))&$top=20
```

**返回字段说明**:

| 字段 | 说明 |
|---|---|
| `ID` | WorkItem ID |
| `name/Value` | 任务名称（活动名称） |
| `status/Value` | 状态 (ACTIVE/COMPLETED/HOLD/REJECTED) |
| `assignee/Value` | 主要责任人或角色 |
| `secondaryAssignees/Value` | 次要责任人列表 |
| `deadline/Value` | 截止时间 |
| `workflowInstanceId/Value` | 所属工作流实例 ID |
| `activityDefinitionId/Value` | 活动定义 ID |

### 3.3 审批任务

**工具**: `approve_windchill_task`

**参数表**:

| 参数 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `task_id` | string | 是 | WorkItem 的 ID（完整 OID 格式） |
| `comment` | string | 否 | 审批意见 |
| `signature` | string | 否 | 电子签名密码（需配置签名策略时使用） |

**示例调用**:

```json
{
  "tool": "approve_windchill_task",
  "parameters": {
    "task_id": "OR:wt.workflow.work.WorkItem:123456",
    "comment": "方案符合要求，同意。"
  }
}
```

**OData 直接调用**:

```
POST /odata/PTC.Workflow.WorkItem(OR:wt.workflow.work.WorkItem:123456)/PTC.Workflow.CompleteWorkItem
Content-Type: application/json

{
  "comment": "方案符合要求，同意。",
  "completed": true
}
```

**返回**: HTTP 204 No Content 表示成功。

### 3.4 驳回任务

**工具**: `reject_windchill_task`

**参数表**:

| 参数 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `task_id` | string | 是 | WorkItem 的 ID |
| `comment` | string | 是 | 必须填写驳回原因 |
| `target_activity` | string | 否 | 驳回目标活动名称（不传则驳回到上一活动） |

**示例调用**:

```json
{
  "tool": "reject_windchill_task",
  "parameters": {
    "task_id": "OR:wt.workflow.work.WorkItem:123456",
    "comment": "技术方案不完整，缺少强度计算。",
    "target_activity": "Technical Review"
  }
}
```

**OData 直接调用**:

```
POST /odata/PTC.Workflow.WorkItem(OR:wt.workflow.work.WorkItem:123456)/PTC.Workflow.CompleteWorkItem
Content-Type: application/json

{
  "comment": "技术方案不完整，缺少强度计算。",
  "completed": false,
  "routeTo": "Technical Review"
}
```

**边界说明**:
- `completed: false` 表示驳回
- 如果工作流引擎不支持指定 `routeTo`，忽略即可，Solver 会根据模板分支逻辑自动路由

### 3.5 转派任务

**工具**: `reassign_windchill_task`

**参数表**:

| 参数 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `task_id` | string | 是 | WorkItem 的 ID |
| `new_assignee` | string | 是 | 新责任人（用户名） |
| `comment` | string | 否 | 转派原因 |

**示例调用**:

```json
{
  "tool": "reassign_windchill_task",
  "parameters": {
    "task_id": "OR:wt.workflow.work.WorkItem:123456",
    "new_assignee": "zhangsan",
    "comment": "设备专业请张三审核。"
  }
}
```

**OData 直接调用**:

```
POST /odata/PTC.Workflow.WorkItem(OR:wt.workflow.work.WorkItem:123456)/PTC.Workflow.ReassignWorkItem
Content-Type: application/json

{
  "assignee": "zhangsan",
  "notes": "设备专业请张三审核。"
}
```

**边界说明**:
- 转派仅支持 ACTIVE 状态的任务
- 转派后原责任人无法再操作该任务
- 如果原责任人已操作（COMPLETED），则无法转派

### 3.6 暂存任务

**工具**: `hold_windchill_task`

**参数表**:

| 参数 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `task_id` | string | 是 | WorkItem 的 ID |
| `comment` | string | 否 | 暂存原因 |

**示例调用**:

```json
{
  "tool": "hold_windchill_task",
  "parameters": {
    "task_id": "OR:wt.workflow.work.WorkItem:123456",
    "comment": "等待外部输入，暂缓处理。"
  }
}
```

**OData 直接调用**:

```
POST /odata/PTC.Workflow.WorkItem(OR:wt.workflow.work.WorkItem:123456)/PTC.Workflow.HoldWorkItem
Content-Type: application/json

{
  "notes": "等待外部输入，暂缓处理。"
}
```

**边界说明**:
- 暂存后任务状态变为 HOLD
- 可通过 OData 的 `ResumeWorkItem` 操作恢复

---

## 4. 数据库排查语句

以下 SQL 基于 Windchill Oracle 数据库。表名因版本可能略有不同。

### 4.1 基础信息查询

#### 1. 查询最近创建的工作流实例

```sql
SELECT i.IDA2A5, i.Classname_A2A5,
       t.Name AS TemplateName,
       i.WfState, i.StartDate, i.LastDate
FROM WfInstance i
JOIN WfTemplateMaster t ON i.TemplateIDA2A5 = t.IDA2A5
WHERE i.StartDate > SYSDATE - 7
ORDER BY i.StartDate DESC;
```

#### 2. 查询指定对象关联的工作流

```sql
SELECT i.IDA2A5, i.Classname_A2A5,
       t.Name AS TemplateName, i.WfState,
       i.StartDate, i.LastDate
FROM WfInstance i
JOIN WfTemplateMaster t ON i.TemplateIDA2A5 = t.IDA2A5
WHERE i.ContextReference = '<ClassName>-<IDA2A5>'
ORDER BY i.StartDate DESC;
```

说明: `ContextReference` 格式如 `wt.change2.WTChangeOrder2-123456`。

### 4.2 模板关联查询

#### 3. 查询模板及其版本

```sql
SELECT m.IDA2A5, m.Name, m.Description,
       v.Version, v.CreateStamp, v.State AS VersionState
FROM WfTemplateMaster m
JOIN WfTemplateVersion v ON m.IDA2A5 = v.MasterIDA2A5
WHERE m.Name LIKE '%ECO%'
ORDER BY m.Name, v.Version DESC;
```

#### 4. 查询活动定义（模板中的活动配置）

```sql
SELECT a.IDA2A5, v.MasterIDA2A5,
       m.Name AS TemplateName,
       a.Name AS ActivityName, a.ActivityType,
       a.Deadline, a.Sequence
FROM ActivityMaster a
JOIN WfTemplateVersion v ON a.TemplateVersionIDA2A5 = v.IDA2A5
JOIN WfTemplateMaster m ON v.MasterIDA2A5 = m.IDA2A5
WHERE m.Name LIKE '%ECO Approval%'
ORDER BY v.MasterIDA2A5, a.Sequence;
```

#### 5. 查询类型-生命周期-模板关联

```sql
SELECT t.InternalName AS TypeName,
       tm.Name AS LifecycleName,
       wtm.Name AS WfTemplateName
FROM TypeDefinition t
JOIN TypeDefinitionLifecycle tdl ON t.IDA2A5 = tdl.TypeDefinitionIDA2A5
JOIN LifecycleMaster lm ON tdl.LifecycleMasterIDA2A5 = lm.IDA2A5
JOIN LifecycleTemplateMaster tm ON lm.LifecycleMasterIDA2A5 = tm.IDA2A5
JOIN WfTemplateMaster wtm ON tm.DefaultWorkflowIDA2A5 = wtm.IDA2A5
WHERE t.InternalName IN ('wt.change2.WTChangeOrder2',
                         'wt.change2.WTChangeIssue2',
                         'wt.doc.WTDocument');
```

### 4.3 任务分配与状态

#### 6. 查询工作流实例的活动和任务

```sql
SELECT i.IDA2A5 AS InstanceID, i.Classname_A2A5,
       t.Name AS TemplateName,
       ai.Name AS ActivityName, ai.State AS ActivityState,
       wi.IDA2A5 AS WorkItemID, wi.State AS WorkItemState,
       wi.PerformerIDA2A5 AS AssigneeOID
FROM WfInstance i
JOIN WfTemplateMaster t ON i.TemplateIDA2A5 = t.IDA2A5
JOIN ActivityInstance ai ON i.IDA2A5 = ai.WfInstanceIDA2A5
LEFT JOIN WfWorkItem wi ON ai.IDA2A5 = wi.ActivityInstanceIDA2A5
WHERE i.IDA2A5 = '<实例 ID>'
ORDER BY ai.Sequence, wi.State;
```

#### 7. 查询用户待办任务

```sql
SELECT wi.IDA2A5, wi.Name AS TaskName,
       wi.State, wi.PerformDate,
       i.IDA2A5 AS InstanceID,
       t.Name AS TemplateName,
       ai.Name AS ActivityName
FROM WfWorkItem wi
JOIN ActivityInstance ai ON wi.ActivityInstanceIDA2A5 = ai.IDA2A5
JOIN WfInstance i ON ai.WfInstanceIDA2A5 = i.IDA2A5
JOIN WfTemplateMaster t ON i.TemplateIDA2A5 = t.IDA2A5
WHERE (wi.PerformerIDA2A5 LIKE '%<userid>%'
       OR wi.PerformerIDA2A5 IN (
           SELECT gr.UsersUserIDA2A5
           FROM WfPrincipalData gr
           WHERE gr.IDA2A5 = wi.PerformerIDA2A5
       ))
  AND wi.State = 'ACTIVE'
ORDER BY i.StartDate DESC;
```

#### 8. 查询任务分配明细（含角色解析）

```sql
SELECT wi.Name AS TaskName, wi.State,
       p.Name AS AssigneeName, p.Classname_A2A5 AS AssigneeType,
       CASE
           WHEN p.Classname_A2A5 LIKE '%User%' THEN '用户'
           WHEN p.Classname_A2A5 LIKE '%Group%' THEN '用户组'
           WHEN p.Classname_A2A5 LIKE '%Role%' THEN '角色'
           ELSE '其他'
       END AS AssigneeCategory
FROM WfWorkItem wi
JOIN WfPrincipalData p ON wi.PerformerIDA2A5 = p.IDA2A5
WHERE wi.ActivityInstanceIDA2A5 = '<活动实例 ID>'
ORDER BY wi.State;
```

### 4.4 路由与事件历史

#### 9. 查询路由事件历史

```sql
SELECT re.IDA2A5, re.EventType, re.EventTime,
       re.SourceActivityName, re.TargetActivityName,
       re.Comment, re.Result
FROM RouteEvent re
WHERE re.WfInstanceIDA2A5 = '<实例 ID>'
ORDER BY re.EventTime DESC;
```

#### 10. 查询失败的路由事件

```sql
SELECT re.IDA2A5, re.EventTime, re.SourceActivityName,
       re.TargetActivityName, re.Comment,
       re.Result, re.Stacktrace
FROM RouteEvent re
WHERE re.Result = 'FAILURE'
  AND re.EventTime > SYSDATE - 1
ORDER BY re.EventTime DESC;
```

### 4.5 变量值查询

#### 11. 查询工作流变量

```sql
SELECT v.IDA2A5, v.Name, v.DataType, v.VariableValue,
       v.WfInstanceIDA2A5
FROM WfVariable v
WHERE v.WfInstanceIDA2A5 = '<实例 ID>'
ORDER BY v.Name;
```

#### 12. 按变量值搜索工作流

```sql
SELECT v.WfInstanceIDA2A5, i.Classname_A2A5,
       t.Name AS TemplateName, v.Name, v.VariableValue
FROM WfVariable v
JOIN WfInstance i ON v.WfInstanceIDA2A5 = i.IDA2A5
JOIN WfTemplateMaster t ON i.TemplateIDA2A5 = t.IDA2A5
WHERE v.Name = 'approverEmail'
  AND v.VariableValue LIKE '%@company.com%'
ORDER BY i.StartDate DESC;
```

### 4.6 超时分析

#### 13. 查询已超时但未处理的任务

```sql
SELECT wi.IDA2A5 AS WorkItemID, wi.Name AS TaskName,
       wi.State, wi.PerformDate,
       ai.Deadline, ai.Name AS ActivityName,
       ROUND((SYSDATE - ai.Deadline) * 24, 1) AS HoursOverdue
FROM WfWorkItem wi
JOIN ActivityInstance ai ON wi.ActivityInstanceIDA2A5 = ai.IDA2A5
WHERE ai.Deadline IS NOT NULL
  AND ai.Deadline < SYSDATE
  AND wi.State = 'ACTIVE'
ORDER BY HoursOverdue DESC;
```

### 4.7 统计与性能

#### 14. 各模板运行中的工作流数量

```sql
SELECT t.Name AS TemplateName, COUNT(*) AS RunningCount
FROM WfInstance i
JOIN WfTemplateMaster t ON i.TemplateIDA2A5 = t.IDA2A5
WHERE i.WfState = 'IN_PROGRESS'
GROUP BY t.Name
ORDER BY RunningCount DESC;
```

#### 15. 工作流涉及的表空间统计

```sql
SELECT segment_name, segment_type, bytes/1024/1024 AS SizeMB,
       tablespace_name
FROM dba_segments
WHERE segment_name IN (
    'WFINSTANCE', 'WFWORKITEM', 'ROUTEEVENT',
    'ACTIVITYINSTANCE', 'WFVARIABLE'
)
ORDER BY bytes DESC;
```

#### 16. 等待锁与死锁检测

```sql
SELECT l.session_id, l.locked_mode, l.object_id,
       o.object_name, o.object_type,
       s.username, s.program, s.machine,
       s.sql_id, s.status
FROM v$locked_object l
JOIN dba_objects o ON l.object_id = o.object_id
JOIN v$session s ON l.session_id = s.sid
WHERE o.object_name IN (
    'WFINSTANCE', 'WFWORKITEM', 'ACTIVITYINSTANCE'
)
ORDER BY s.logon_time;
```

---

## 5. 实际案例分析

### 案例 1: SPR 14550821 — 工作流启动失败

**现象**: 审批流程提交时报错 `java.lang.IndexOutOfBoundsException`，工作流无法启动。

**根因**: `WfTemplateVersion` 表中存在多条记录指向同一 `MasterIDA2A5`，但 Windchill 11.0 M020 的发布流程启动查询期望返回单条结果。当同一个文件夹下有两个 PublishWorkflow 模板（如 "发布流程" 和 "发布流程_新版本"），引擎会使用旧版本加载，导致活动节点列表为空。

**排查 SQL**:

```sql
-- 检查是否存在同一 Master 的多个版本
SELECT MasterIDA2A5, COUNT(*) AS VersionCount
FROM WfTemplateVersion
WHERE MasterIDA2A5 IN (
    SELECT IDA2A5 FROM WfTemplateMaster WHERE Name LIKE '%发布%'
)
GROUP BY MasterIDA2A5
HAVING COUNT(*) > 1;
```

**解决方案**:
1. 将有问题的旧版本模板移动到其他文件夹或重命名，避免名称冲突
2. 确保软件包发布流程引用的是正确的活动模板，而非通过名称匹配
3. 升级至 Windchill 11.0 M030 或更高版本以获取修复

---

### 案例 2: 工作流路由卡住

**现象**: 审批任务完成但工作流不进入下一阶段，状态卡在 `IN_PROGRESS`。

**排查步骤**:

1. 确认 WorkItem 是否已标记完成:
   ```sql
   SELECT State FROM WfWorkItem WHERE IDA2A5 = '<WorkItem ID>';
   ```

2. 检查路由事件结果:
   ```sql
   SELECT * FROM RouteEvent
   WHERE WfInstanceIDA2A5 = '<实例 ID>'
   ORDER BY EventTime DESC;
   ```

3. 检查 Method Server 日志中的 Solver 异常:
   ```bash
   grep -i "RouteProcessor\|ActivitySolver\|WorkItemCompleted" \
     <WT_HOME>/logs/stdout.log | tail -50
   ```

**常见原因与修复**:

| 原因 | 修复 |
|---|---|
| Solver 线程池耗尽 | 重启 Method Server 或调大 `wt.workflow.solver.threadPoolSize` |
| 路由条件表达式错误 | 检查活动路由条件的 BeanShell 语法 |
| 目标活动角色解析失败 | 确认角色中存在用户成员 |
| 数据库死锁 | 使用上文的死锁检测 SQL，杀阻塞会话 |

---

### 案例 3: 通知未送达

**现象**: 审批人未收到邮件/站内通知。

**排查步骤**:

1. 检查通知队列:
   ```sql
   SELECT * FROM NotificationQueue
   WHERE WorkItemIDA2A5 = '<WorkItem ID>'
   ORDER BY CreateStamp DESC;
   ```

2. 检查通知发送日志:
   ```bash
   grep -i "NotificationQueue\|sendMail\|NotificationException" \
     <WT_HOME>/logs/stdout.log | tail -30
   ```

3. 检查用户邮箱配置:
   ```sql
   SELECT u.IDA2A5, u.Name, u.EMail
   FROM WfUserData u
   WHERE u.Name = '<用户名>';
   ```

**常见原因**:

- 用户邮箱为空或格式不正确
- SMTP 服务器配置问题
- 通知模板（Notification Template）未正确关联
- 邮件被企业网关拦截

---

### 案例 4: 路由事件失败

**现象**: RouteEvent 中有大量 `Result = 'FAILURE'` 的记录。

**排查 SQL**:

```sql
SELECT re.EventTime, re.SourceActivityName,
       re.TargetActivityName, re.Comment,
       SUBSTR(re.Stacktrace, 1, 500) AS ErrorSnippet
FROM RouteEvent re
WHERE re.Result = 'FAILURE'
  AND re.EventTime > SYSDATE - 7
ORDER BY re.EventTime DESC;
```

**常见 Stacktrace 模式**:

| 异常模式 | 可能原因 |
|---|---|
| `ClassNotFoundException` | 自定义路由条件类未部署 |
| `NullPointerException` | 变量引用为空 |
| `PermissionException` | Solver 用户无权限访问对象 |
| `ConstraintViolation` | 数据库外键约束失败 |

---

### 案例 5: 任务列表显示不全

**现象**: 用户在 Windchill UI 中只看部分待办任务。

**排查步骤**:

1. 确认数据库中有哪些该用户的任务:
   ```sql
   SELECT wi.Name, wi.State, wi.PerformDate
   FROM WfWorkItem wi
   JOIN WfPrincipalData p ON wi.PerformerIDA2A5 = p.IDA2A5
   WHERE p.Name = '<用户名>' AND wi.State = 'ACTIVE';
   ```

2. 与 UI 显示对比:

3. 检查用户组成员权限:
   ```sql
   -- 检查用户所属组
   SELECT g.Name AS GroupName
   FROM WfGroupData g
   JOIN WfPrincipalData p ON g.UsersUserIDA2A5 = p.IDA2A5
   WHERE p.Name = '<用户名>';
   ```

**常见原因**:
- 任务分配给了用户组而非个人
- UI 查询条件限制（如文件夹过滤）
- 用户权限不足（未授权查看某些对象的任务）

---

### 案例 6: knowagent 工具异常

**现象**: knowagent 调用工作流工具时返回错误。

**常见错误及处理**:

| 错误码 | 错误消息 | 排查方向 |
|---|---|---|
| `401` | Unauthorized | OData 认证 token 是否过期，在 `backend/.env` 中更新 `ODATA_USERNAME`/`ODATA_PASSWORD` |
| `404` | WorkItem not found | `task_id` 格式是否完整（需要完整的 OID，如 `OR:wt.workflow.work.WorkItem:123456`） |
| `409` | WorkItem not in ACTIVE state | 任务已被处理或转派，用 `query_windchill_tasks` 确认当前状态 |
| `422` | Invalid parameters | 必填参数是否缺失，`comment` 是否为空字符串 |
| `500` | Internal Server Error | Method Server 异常，检查 `stdout.log` |

**OData 直连验证**:

```bash
# 先手动测试 OData 接口是否正常（替换实际值）
curl -s -u "username:password" \
  "https://windchill-server/Windchill/odata/PTC.Workflow.WorkItem?\$top=1" \
  | python3 -m json.tool
```

---

## 6. 验证检查清单

### 6.1 基础功能验证

- [ ] 管理员可登录 Windchill 并访问"工作流"管理页面
- [ ] 数据库中可查询到 `WfInstance`, `WfWorkItem`, `RouteEvent` 等核心表
- [ ] OData 端点可正常返回工作流数据（`/odata/PTC.Workflow.WorkflowInstance`）
- [ ] knowagent 工具 `/api/windchill/odata/proxy` 接口响应正常
- [ ] Method Server 日志无异常错误（`ERROR`/`FATAL` 级别）
- [ ] Windchill UI 中可发起新工作流
- [ ] 工作流发起后约 5 秒内在待办列表中出现审批任务
- [ ] 审批、驳回、转派操作可正常执行
- [ ] 工作流完成后状态变为 `COMPLETED`

### 6.2 触发验证

- [ ] 创建新对象（如 ECO）后自动触发关联工作流
- [ ] 对象生命周期某一阶段的状态变更触发工作流
- [ ] 手动启动工作流功能正常
- [ ] 触发条件中的角色/组解析正确
- [ ] 触发器日志中无异常（`com.ptc.windchill.enterprise.revision` 相关）

### 6.3 执行验证

- [ ] 串行审批按顺序路由到每个审批人
- [ ] 并行审批所有审批人可同时收到任务
- [ ] 任一审批人驳回后工作流按分支逻辑路由
- [ ] 截止时间设置有效，超时后可触发 Escalation
- [ ] 转派后新责任人可正常操作
- [ ] 路由条件（Condition）表达式计算结果正确
- [ ] 工作流变量值在流程中正确传递

### 6.4 性能验证

- [ ] 并发 50 个工作流实例下创建响应时间 < 3 秒
- [ ] 用户待办列表加载 < 2 秒（100 条以内）
- [ ] 审批提交后状态更新 < 3 秒
- [ ] Method Server 无死锁或会话堆积
- [ ] 高峰期数据库连接池未耗尽（监控 `v$session`）
- [ ] `WfWorkItem` 和 `RouteEvent` 表定期归档或清理

---

## 7. 附录

### 7.1 工作流核心数据表参考

| 表名 | 用途 | 关键字段 |
|---|---|---|
| `WfTemplateMaster` | 工作流模板主表 | `IDA2A5`, `Name`, `Description`, `CreateStamp` |
| `WfTemplateVersion` | 工作流模板版本 | `IDA2A5`, `MasterIDA2A5`, `Version`, `State` |
| `ActivityMaster` | 活动定义（模板级） | `IDA2A5`, `TemplateVersionIDA2A5`, `Name`, `ActivityType`, `Deadline`, `Sequence` |
| `WfInstance` | 工作流实例 | `IDA2A5`, `TemplateIDA2A5`, `WfState`, `StartDate`, `LastDate`, `ContextReference` |
| `ActivityInstance` | 活动实例 | `IDA2A5`, `WfInstanceIDA2A5`, `Name`, `State`, `Deadline` |
| `WfWorkItem` | 工作项（任务） | `IDA2A5`, `ActivityInstanceIDA2A5`, `Name`, `State`, `PerformerIDA2A5`, `PerformDate` |
| `RouteEvent` | 路由事件日志 | `IDA2A5`, `WfInstanceIDA2A5`, `EventType`, `EventTime`, `SourceActivityName`, `TargetActivityName`, `Result`, `Stacktrace` |
| `WfVariable` | 工作流变量 | `IDA2A5`, `WfInstanceIDA2A5`, `Name`, `DataType`, `VariableValue` |
| `NotificationQueue` | 通知队列 | `IDA2A5`, `WorkItemIDA2A5`, `RecipientOID`, `CreateStamp`, `Status` |
| `WfPrincipalData` | 参与者数据 | `IDA2A5`, `Name`, `Classname_A2A5`, `EMail` |

### 7.2 工作流状态说明

| 状态 | 对象 | 说明 |
|---|---|---|
| `CREATED` | WfInstance | 实例已创建但未启动 |
| `INITIATED` | WfInstance | 已启动，正在执行第一个活动 |
| `IN_PROGRESS` | WfInstance | 至少一个活动处于激活状态 |
| `SUSPENDED` | WfInstance | 被管理员暂停 |
| `TERMINATED` | WfInstance | 被终止（非正常结束） |
| `COMPLETED` | WfInstance | 正常完成 |
| `ACTIVE` | WfWorkItem/ActivityInstance | 待处理 |
| `COMPLETED` | WfWorkItem/ActivityInstance | 已处理 |
| `HOLD` | WfWorkItem | 暂存 |
| `REJECTED` | WfWorkItem | 已驳回 |
| `FAILURE` | RouteEvent | 路由事件执行失败 |
| `SUCCESS` | RouteEvent | 路由事件执行成功 |

### 7.3 常用诊断查询速查

```sql
-- 1. 查询最近 24 小时内新建的工作流
SELECT COUNT(*) FROM WfInstance WHERE StartDate > SYSDATE - 1;

-- 2. 查询当前所有运行中的工作流列表
SELECT IDA2A5 FROM WfInstance WHERE WfState = 'IN_PROGRESS';

-- 3. 查询某个用户 ACTIVE 状态的任务数
SELECT COUNT(*) FROM WfWorkItem
WHERE PerformerIDA2A5 LIKE '%<userid>%' AND State = 'ACTIVE';

-- 4. 查询过去 1 小时内路由失败事件
SELECT COUNT(*) FROM RouteEvent
WHERE Result = 'FAILURE' AND EventTime > SYSDATE - 1/24;

-- 5. 清理 CIB（清理无效工作流实例缓存）
-- 中间层管理员操作而非 SQL
```

---

> 本文档与 `Windchill-OData-API.md`、`Windchill-MethodServer-日志排查.md`、`Windchill-性能优化.md` 配合使用。排查过程中如遇到新案例或修正，请更新本文档并记录 SPR 编号。
