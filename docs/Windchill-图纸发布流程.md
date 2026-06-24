# Windchill 图纸发布操作流程

> 适用版本：Windchill PDMLink 11.x / 12.x
> 文档编号：PISX-SOP-SYS-XXX
> 文档版本：v2.0
> 最后更新：2026-06-24

---

## 1 概述

图纸发布（Drawing Release / Publish）是将已完成设计的工程图纸从"在制"状态转变为"已发布"状态的核心业务流程。发布后的图纸具有版本权威性，可被下游部门（生产、采购、质检）引用，并同步更新关联的物料和 BOM 结构。

### 1.1 适用场景

- 新设计图纸完成审批，准备下发生产
- 图纸设计变更（ECR/ECO）完成后重新发布
- 图纸版本迭代（A→B, 1.0→1.1）
- 批量发布多个关联图纸（产品集发布）

### 1.2 前置条件

- 用户拥有图纸文档所在容器/文件夹的**"修改"权限**
- 图纸已完成内部审批流程（或处于可发布状态）
- 关联的物料/BOM 信息已确认无误
- 图纸主内容文件（PDF/DWG 等）已上传到 Windchill
- **Knowagent 对接要求**：需要配置 Windchill OData 连接（参见 [Windchill-AD集成配置指南](Windchill-AD集成配置指南.md)），确保 knowagent 可通过 WRS API 查询图纸状态

### 1.3 角色与权限

| 角色 | 权限 | 职责 |
|------|------|------|
| 设计工程师 | 文档修改权限 | 发起发布申请，填写发布说明 |
| 审核人（Reviewer） | 文档审阅权限 | 审核图纸内容，给出修改意见 |
| 批准人（Approver） | 审批权限 | 最终审批，决定是否发布 |
| 管理员（Administrator） | 全部权限 | 撤销发布，处理异常 |

---

## 2 架构与流程

### 2.1 整体流程图

```mermaid
flowchart TD
    A[设计完成/变更完成] --> B{图纸状态检查}
    B -->|草稿/审批中| C[发起发布申请]
    B -->|已发布| D[需要ECR/ECO变更]
    D --> A
    
    C --> E[填写发布说明]
    E --> F[提交发布审批流]
    F --> G{审批判断}
    G -->|通过| H[图纸状态→已发布 Released]
    G -->|驳回| I[查看修改意见]
    I --> J[修改图纸]
    J --> E
    
    H --> K[关联物料/BOM同步更新]
    K --> L[通知相关人员]
    L --> M[发布完成]
    
    H --> N[Knowagent 同步]
    N --> O[本地数据库更新]
    O --> P[用户可查询最新图纸]
```

### 2.2 状态流转图

```
                    ┌─────────────┐
                    │   草稿      │
                    │   Draft     │
                    └──────┬──────┘
                           │ 提交审批
                           v
                    ┌─────────────┐
                    │  审批中     │
                    │  In Review  │
                    └──────┬──────┘
                  ┌────────┴────────┐
                  │                 │
             审批通过             审批驳回
                  │                 │
                  v                 v
          ┌──────────────┐  ┌──────────────┐
          │  已发布      │  │  草稿(修订)  │
          │  Released    │  │  Draft(Rev.) │
          └──────┬───────┘  └──────────────┘
                 │
            ┌────┴────┐
            │         │
        ECR变更   撤销发布
            │         │
            v         v
      ┌──────────┐  ┌──────────────┐
      │ 在制修订  │  │  已撤销      │
      │ In Work  │  │  Revoked     │
      └──────────┘  └──────────────┘
```

### 2.3 与 Knowagent 的集成

图纸发布后，knowagent 通过 Windchill 同步流程将图纸状态和 BOM 数据同步到本地数据库，用户可通过自然语言查询图纸发布状态和 BOM 明细。

```
图纸发布 → Windchill WRS OData API
         → knowagent windchill_sync 任务
         → 本地 Drawing + BOMItem 表
         → 用户通过 Chat 查询或 Drawing API 访问
```

---

## 3 详细操作步骤

### 3.1 确认图纸状态

1. 登录 Windchill，进入 **"文档"（Documents）** 模块
2. 在搜索栏输入图纸编号或名称，查找目标图纸文档
3. 打开文档详情页，查看文档信息面板中的**"状态"（State）**字段
4. 确认当前状态为以下可发布状态之一：
   - **"审批中"（In Review）** — 已提交审批但尚未完成
   - **"草稿"（Draft）** — 新建或修改后尚未提交审批

> **注意**：状态为"已发布"（Released）的图纸不需要再次发布，如需修改请走 ECR/ECO 流程。

### 3.2 发起发布申请

1. 在图纸详情页，点击右上角 **"操作"（Actions）** 菜单
2. 选择 **"发布"（Publish）** 或 **"设置状态"（Set State）→ 已发布（Released）**
3. 系统弹出发布确认对话框，核对以下信息：
   - **当前版本**：当前文档版本号（如 A.1）
   - **目标版本**：发布后的版本号（如 A.2 或 B.1）
   - **版本规则**：视企业配置，可能为 A→B 字母递增或 1.0→1.1 数字递增

### 3.3 填写发布说明

1. 在发布说明（Release Notes / Description）字段中填写本次发布的摘要信息
2. 建议内容格式：
   ```
   【版本号】X.X
   【变更类型】新设计/设计变更/勘误
   【变更内容】详细描述本次变更
   【变更原因】ECR 编号（如有）
   【相关图纸】其他关联图纸编号
   ```
3. 示例：
   ```
   【版本号】A.2
   【变更类型】设计变更
   【变更内容】更新了尺寸公差要求，将轴孔配合由 H7/g6 改为 H7/f7
   【变更原因】ECR-2024-0056
   【相关图纸】DWG-PUMP-001, DWG-PUMP-003
   ```
4. 点击 **"确定"（OK）** 提交发布申请

### 3.4 审批流转

1. 系统自动启动发布审批工作流
2. 审批人会在 **"我的任务"（My Tasks）** 或 **"工作流"（Workflow）** 版块收到待办通知
3. 审批人可查看图纸内容和发布说明，做出以下操作：
   - **批准（Approve）**：通过发布
   - **驳回（Reject）**：退回修改，需填写驳回原因
   - **转派（Reassign）**：将任务转给其他审批人
4. 当前审批人可通过 knowagent 查询待审批任务：

   ```bash
   # 查询待审批的工作流任务（knowagent Windchill 工具）
   windchill_query_workitems(status="POTENTIAL", max_results=20)
   ```

5. 审批通过后系统状态流转到下一审批节点或直接完成

### 3.5 发布完成与验证

1. 审批通过后，图纸状态变为 **"已发布"（Released）**
2. 页面顶部出现提示横幅："文档已成功发布"（Document has been released successfully）
3. 验证检查项：

   - [ ] 图纸详情页状态显示为 "已发布"
   - [ ] 版本号已递增（如 A.1 → A.2）
   - [ ] 发布说明已存档，可查看历史
   - [ ] 关联物料的生命周期状态同步更新
   - [ ] BOM 结构树中该图纸对应项可被引用
   - [ ] Knowagent 同步任务执行成功

4. 通过 knowagent 验证发布状态：

   ```
   ## 在 Chat 中询问：
   "查询图纸 DWG-PUMP-002 的发布状态"
   
   ## 或通过 API：
   GET /api/windchill/config
   POST /api/windchill/sync
   ```

---

## 4 Knowagent 工具对接

### 4.1 图纸发布相关工具列表

| 工具名称 | 功能说明 | 使用场景 |
|----------|----------|----------|
| `windchill_query_workitems` | 查询工作流任务列表 | 查看待审批的图纸发布任务 |
| `windchill_approve_task` | 审批通过工作流任务 | 远程审批图纸发布 |
| `windchill_reject_task` | 驳回工作流任务 | 远程驳回图纸发布 |
| `windchill_reassign_task` | 转派工作流任务 | 将任务转给其他审批人 |
| `windchill_query_documents` | 查询文档列表 | 查看图纸文档状态 |
| `windchill_query_by_number` | 按编号查询物料 | 验证关联物料状态 |
| `windchill_query_bom` | 查询 BOM 结构 | 验证发布后 BOM 一致性 |
| `windchill_server_status` | 服务器状态检查 | 发布前确认系统健康 |
| `windchill_sync` | 同步 Windchill 数据 | 发布后同步图纸数据到本地 |

### 4.2 典型工具调用示例

**查询待审批的图纸发布任务：**
```
windchill_query_workitems(status="POTENTIAL", max_results=30)
```

**审批通过图纸发布任务：**
```
windchill_approve_task(task_id="OR:wt.workflow.workitem.WorkItem:12345", comment="图纸审核通过，同意发布。")
```

**驳回并备注修改意见：**
```
windchill_reject_task(task_id="OR:wt.workflow.workitem.WorkItem:12345", comment="尺寸标注不规范，请参考GB/T 1184进行修改。")
```

**发布后验证同步状态：**
```
windchill_query_by_number(number="DWG-PUMP-002")
```

---

## 5 数据库排查语句

以下 SQL 语句用于排查图纸发布相关的问题，需以 DBA 或 Windchill Schema 所有者身份执行。

### 5.1 Windchill 数据库（Oracle）

```sql
-- 查询图纸文档的版本和状态
SELECT 
    wd.NAME AS 文档名称,
    wd.DOCNUMBER AS 文档编号,
    wi.VERSIONID.VERSION_INFO AS 版本号,
    ws.STATE AS 生命周期状态,
    TO_CHAR(wd.CREATEDON, 'YYYY-MM-DD HH24:MI:SS') AS 创建时间,
    TO_CHAR(wd.LASTUPDATEDON, 'YYYY-MM-DD HH24:MI:SS') AS 最后更新时间
FROM 
    WTDOCUMENT wd
    JOIN WTDOCUMENTMASTER wdm ON wd.MASTER_REFERENCE = wdm.IDA2A2
    JOIN WTITEMVERSION wi ON wd.IDA3A5 = wi.IDA2A2
    JOIN WTSTATECYCLE ws ON wd.STATECYCLEINFO_REFERENCE = ws.IDA2A2
WHERE 
    wd.DOCNUMBER = 'DWG-PUMP-002'
ORDER BY wd.LASTUPDATEDON DESC;
```

```sql
-- 查询图纸发布审批工作流历史
SELECT 
    wi.NAME AS 工作流模板,
    wi.ID AS 流程实例ID,
    TO_CHAR(wi.STARTDATE, 'YYYY-MM-DD HH24:MI:SS') AS 开始时间,
    TO_CHAR(wi.ENDDATE, 'YYYY-MM-DD HH24:MI:SS') AS 结束时间,
    ws.NAME AS 当前状态
FROM 
    WTPROCESSINSTANCE wi
    JOIN WTPROCESSSTATUS ws ON wi.IDA3A5 = ws.IDA2A2
WHERE 
    wi.NAME LIKE '%Release%'
    AND wi.STARTDATE > SYSDATE - 30
ORDER BY wi.STARTDATE DESC;
```

```sql
-- 查询关联物料的发布状态
SELECT 
    wp.NUMBER AS 物料编号,
    wp.NAME AS 物料名称,
    wi.VERSIONID.VERSION_INFO AS 版本,
    ws.STATE AS 状态,
    wl.DISPLAYNAME AS 生命周期模板
FROM 
    WTPART wp
    JOIN WTPARTMASTER wpm ON wp.MASTER_REFERENCE = wpm.IDA2A2
    JOIN WTITEMVERSION wi ON wp.IDA3A5 = wi.IDA2A2
    JOIN WTSTATECYCLE ws ON wp.STATECYCLEINFO_REFERENCE = ws.IDA2A2
    JOIN WTLIFECYCLETEMPLATE wl ON wp.LIFECYCLETEMPLATEREFERENCE = wl.IDA2A2
WHERE 
    NUMBER IN ('MZ-10001', 'MZ-10002', 'MZ-10003');
```

### 5.2 Knowagent 本地数据库（PostgreSQL）

```sql
-- 查询本地同步的图纸数据
SELECT 
    drawing_number AS 图号,
    drawing_name AS 图纸名称,
    material_code AS 物料编码,
    version AS 版本,
    status AS 状态,
    folder_path AS 文件夹,
    created_at AS 创建时间,
    updated_at AS 更新时间
FROM drawings
WHERE drawing_number = 'DWG-PUMP-002';
```

```sql
-- 查询最近同步的所有图纸
SELECT 
    drawing_number,
    drawing_name,
    status,
    material_code,
    version,
    updated_at
FROM drawings
ORDER BY updated_at DESC
LIMIT 20;
```

```sql
-- 检查同步失败记录
SELECT 
    d.drawing_number,
    d.drawing_name,
    d.status,
    d.updated_at,
    COUNT(b.id) AS bom_items_count
FROM drawings d
LEFT JOIN bom_items b ON b.drawing_id = d.id
WHERE d.status IS NULL OR d.material_code IS NULL
GROUP BY d.id
ORDER BY d.updated_at DESC;
```

---

## 6 常见问题排查

### Q1：发布按钮灰色不可点击

**现象**：在文档详情页，"发布"或"设置状态"按钮为灰色，无法点击。

**原因分析**：
- 当前用户权限不足（没有文档修改权限）
- 文档状态不允许发布（如已发布状态不能再次发布）
- 文档被检出（Checked Out）未检入
- 文档关联的物料状态异常

**解决方案**：
1. 检查当前用户权限：确认是否有容器的"修改"权限
2. 检查文档检出状态：如被检出，由检出人执行检入操作
3. 查看文档生命周期的有效状态转换：

   ```sql
   -- 查询该文档的有效状态转换
   SELECT 
       WS.STATE AS 当前状态,
       WST.STATE AS 目标状态,
       WST.ROUTEIDENTIFIER AS 路由标识
   FROM 
       WTDOCUMENT WD
       JOIN WTSTATECYCLE WS ON WD.STATECYCLEINFO_REFERENCE = WS.IDA2A2
       JOIN WTVALIDSTATETRANSITION WST ON WS.IDA3A5 = WST.IDA2A2
   WHERE WD.DOCNUMBER = 'DWG-PUMP-002';
   ```

### Q2：发布审批流程卡住不动

**现象**：提交发布后长时间没有反馈，审批人未收到任务通知。

**原因分析**：
- 审批流转中指定的审批人离职或账户被禁用
- 工作流引擎 MethodServer 异常
- 邮件通知服务配置错误
- 审批人在节假日不在岗

**解决方案**：
1. 检查 MethodServer 状态：
   ```
   windchill_server_methodserver(action="status")
   ```
2. 查询工作流任务信息：
   ```
   windchill_query_workitems(status="ACTIVE", max_results=20)
   ```
3. 如审批人不可用，使用转派功能：
   ```
   windchill_reassign_task(task_id="OR:wt.workflow.workitem.WorkItem:12345", user_name="zhangsan", comment="原审批人暂不可用，转派处理")
   ```
4. 或直接在 Windchill 管理控制台中强制推进流程

### Q3：发布后关联物料状态未更新

**现象**：图纸已发布，但对应的物料/部件状态仍为"在制"（In Work）。

**原因分析**：
- 物料未配置与图纸关联的生命周期同步规则
- 物料和图纸使用不同的生命周期模板
- ECR/ECO 流程中未正确关联受影响对象

**解决方案**：
1. 检查物料生命周期配置：
   ```sql
   SELECT 
       wp.NUMBER,
       wp.NAME,
       wl.DISPLAYNAME AS 生命周期模板,
       ws.STATE
   FROM WTPART wp
   JOIN WTLIFECYCLETEMPLATE wl ON wp.LIFECYCLETEMPLATEREFERENCE = wl.IDA2A2
   JOIN WTSTATECYCLE ws ON wp.STATECYCLEINFO_REFERENCE = ws.IDA2A2
   WHERE wp.NUMBER = 'MZ-10001';
   ```
2. 如需手动推进物料状态，使用 knowagent 工具：
   ```
   该操作需通过 Windchill 管理员在 Windchill UI 中执行，
   knowagent 暂不支持通过 OData 修改物料生命周期状态（SetState 需要管理员权限）
   ```

### Q4：发布后发现图纸内容错误

**现象**：已发布的图纸存在错误，需要修改。

**触发条件**：发布已完成，状态为 Released。

**解决方案**：
1. **发起 ECR（工程变更请求）**：记录变更原因和内容
   ```
   ## knowagent 暂不支持通过 OData 创建 CR（变更管理 API 限制），
   ## 需在 Windchill UI 中手动创建或通过 SSH + WindchillAgent 执行：
   
   windchill_create_cr(subject="DWG-PUMP-002 尺寸标注修正", description="发现轴孔配合标注错误，需从H7/g6改为H7/f7")
   ```
2. **创建 ECO（工程变更通告）**：规划变更内容并关联受影响图纸
3. **执行变更**：检出图纸 → 修改 → 检入 → 重新审批发布
4. **更新 BOM**：如有物料变更，同步更新 BOM 结构

### Q5：撤销发布的操作

**现象**：需要取消已发布的图纸状态。

**条件**：仅管理员有权限执行撤销发布。

**操作步骤**：
1. 以管理员登录 Windchill
2. 进入文档详情页 → **"操作" → "撤销发布"（Revoke Release / Undo Release）**
3. 填写撤销原因
4. 确认后文档状态回退到"在制"（In Work）
5. 注意：此操作会将关联物料一起回退到"在制"状态

**风险提示**：
- 撤销发布会影响下游系统对图纸的状态引用
- 已下发给生产部门的图纸，建议先与生产部门沟通确认

### Q6：发布时版本号冲突

**现象**：发布时提示"此版本已存在"或"版本号冲突"。

**原因分析**：
- 并发发布操作导致版本竞争
- 有人先手动创建了同名版本

**解决方案**：
1. 刷新文档页面，获取最新版本信息
2. 如果仍然冲突，联系管理员检查 Windchill 版本计数器：
   ```sql
   -- 查询 Windchill 版本序列号
   SELECT 
       WTR.VERSIONID,
       WTR.VERSION_INFO
   FROM 
       WTDOCUMENT WTR
       JOIN WTDOCUMENTMASTER WTM ON WTR.MASTER_REFERENCE = WTM.IDA2A2
   WHERE 
       WTM.DOCNUMBER = 'DWG-PUMP-002'
   ORDER BY WTR.VERSIONID DESC;
   ```

### Q7：批量发布失败

**现象**：选中多个图纸同时发布，部分成功部分失败。

**解决方案**：
1. 查看失败原因：打开每张图纸的审计日志（Audit History）
2. 常见失败原因：个别图纸被检出、权限不一致、关联物料状态不对
3. 建议分批尝试：先逐个确认可发布状态，再集中提交
4. 使用 knowagent 查询失败图纸的详细信息：
   ```
   windchill_query_documents(max_results=50)
   ```

---

## 7 最佳实践与注意事项

### 7.1 发布前检查清单

- [ ] 图纸内容已完成最终审核（技术审核通过）
- [ ] 图纸中的尺寸、公差、标注符合企业标准
- [ ] 图纸标题栏信息完整（图号、名称、材料、比例、版本）
- [ ] 关联物料已创建且信息正确
- [ ] BOM 结构已搭建完毕
- [ ] 图纸主内容文件已上传且可正常预览
- [ ] 发布说明填写完整，包含变更原因
- [ ] 相关审批人已提前知悉（避免审批卡顿）

### 7.2 发布后验证清单

- [ ] 图纸状态显示为 "已发布"（Released）
- [ ] 版本号按预期递增
- [ ] 下游角色（生产/采购/质检）可查看该图纸
- [ ] 关联物料生命周期状态同步
- [ ] BOM 中引用已更新
- [ ] 通过 knowagent 查询图纸信息可获取最新版本
- [ ] Windchill 后台日志无异常（wt.log）

### 7.3 流程优化建议

1. **发布说明模板化**：统一发布说明格式有利于审计追溯
2. **自动审批规则**：对于低风险变更（如勘误、注释修改），可配置自动审批绕过
3. **定期清理草稿**：长期滞留的草稿版本会增加数据库负担，建议定期审查清理
4. **同步频率设置**：knowagent 的 Windchill 同步任务建议配置为每小时执行一次，确保数据时效性
5. **权限最小化**：严格管控撤销发布权限，仅限系统管理员

### 7.4 性能注意事项

- 单次批量发布建议不超过 50 份图纸，超过建议分批执行
- 发布操作会触发工作流引擎，大量并发可能造成 MethodServer 压力
- 高峰期发布建议错开系统备份窗口

---

## 8 相关文档

- [创建物料操作手册](Windchill-创建物料操作手册.md) — 物料创建流程
- [变更管理流程](Windchill-变更管理流程.md) — ECR/ECO 变更流程
- [BOM搭建指南](Windchill-BOM搭建指南.md) — BOM 结构搭建
- [工作流排查指南](Windchill-工作流排查指南.md) — 工作流排障
- [BOM排查指南](Windchill-BOM排查指南.md) — BOM 问题排查
- [MethodServer排查指南](Windchill-MethodServer排查指南.md) — 服务器排障
- [系统性能优化指南](Windchill-系统性能优化指南.md) — 性能优化建议
- [AD集成配置指南](Windchill-AD集成配置指南.md) — 用户权限配置
