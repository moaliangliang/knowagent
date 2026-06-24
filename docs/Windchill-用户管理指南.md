# Windchill 用户与组管理 SOP

> **文档编号**: PISX-SOP-SYS-020  
> **版本**: A1  
> **适用范围**: Windchill PDMLink 11.x / 12.x  
> **目标读者**: PLM 系统管理员、IT 运维人员  
> **更新日期**: 2026-06-24  

---

## 目录

1. [概述](#1-概述)
2. [用户管理](#2-用户管理)
   - [创建用户](#21-创建用户)
   - [用户属性管理](#22-用户属性管理)
   - [批量导入用户](#23-批量导入用户)
3. [组管理](#3-组管理)
   - [创建组](#31-创建组)
   - [组成员管理](#32-组成员管理)
4. [角色与权限](#4-角色与权限)
   - [内置角色](#41-内置角色)
   - [自定义角色](#42-自定义角色)
5. [权限模型](#5-权限模型)
   - [对象级权限](#51-对象级权限)
   - [容器级权限](#52-容器级权限)
   - [策略管理](#53-策略管理)
   - [安全标签](#54-安全标签)
6. [LDAP/AD 集成](#6-ldapad-集成)
7. [常见问题](#7-常见问题)
8. [数据库查询](#8-数据库查询)
9. [knowagent 相关工具](#9-knowagent-相关工具)
10. [附录](#10-附录)

---

## 1. 概述

### 1.1 文档用途

本文档为 Windchill PLM 系统的用户（User）、用户组（Group）、角色（Role）的创建、维护、权限配置和日常管理提供标准化操作流程。适用于系统管理员和 PLM 运维人员。

### 1.2 参与者管理架构

Windchill 的参与者管理（Principal Management）是整个权限体系的基石。参与者（Principal）是系统中被授权的实体，分为三大类：

```
参与者 (Principal)
  ├── 用户 (User)              — 自然人账号
  │     └── wt.org.WTUser
  ├── 组 (Group)               — 用户/组的集合
  │     ├── wt.org.WTGroup     — 参与者组（非分层）
  │     └── wt.org.WTOrgGroup  — 组织组（分层结构）
  └── 角色 (Role)              — 按职能划分的权限模板
        └── 系统预定义 + 自定义角色
```

### 1.3 三者的概念与关系

| 参与者类型 | 概念 | 主要用途 | 举例 |
|-----------|------|---------|------|
| **用户 (User)** | 系统中的自然人账号，有唯一用户名 | 登录系统、执行操作 | `zhangsan`, `lisi` |
| **组 (Group)** | 一组参与者的集合（可包含用户和其他组） | 批量权限分配、按组织架构管理 | `Engineering`, `Designers` |
| **角色 (Role)** | 定义在特定上下文中能做什么的权限模板 | 权限策略的参与者端引用 | `Product Manager`, `Engineer` |

关系示意图：

```
权限策略 (Policy)
      │
      ├── 授予 ──→ 角色 (Role) ──→ 拥有该角色的参与者
      │                                      │
      │                                    ├── 用户直接拥有
      │                                    └── 通过组继承
      │
      └── 目标 ──→ 对象类型 / 生命周期状态 / 容器
```

### 1.4 权限评估过程

```
用户请求操作（如修改物料）
      │
      ▼
Windchill 获取用户所在的所有组和角色
      │
      ├── 直接角色：用户被分配的角色
      ├── 组角色：用户所在组被分配的角色
      └── 嵌套角色：组的父组被分配的角色
      │
      ▼
与对象上的访问控制策略逐一匹配
      │
      ├── 正面授权（Allow）：允许操作
      ├── 负面授权（Deny）：拒绝操作（优先级高于 Allow）
      └── 无匹配：按默认策略拒绝
      │
      ▼
安全标签检查 → 最终决策
```

---

## 2. 用户管理

### 2.1 创建用户

Windchill 支持多种方式创建用户，根据实际场景选择合适的方式。

#### 方式一：Web UI 方式

**适用场景**：单个用户创建、日常管理操作。

**操作步骤**：

1. **登录 Windchill 网页端**
   - 使用系统管理员账号登录
   - 访问 `http://<服务器>/Windchill`

2. **导航到用户管理**

   ```
   站点 → 实用程序 → 参与者管理 → 用户
   ```
   或直接在浏览器打开：
   ```
   http://<服务器>/Windchill/netmarkets/jsp/PrincipalMgmt/userAdmin.jsp
   ```

3. **创建新用户**

   - 点击 **新建用户** 按钮
   - 填写必填字段：

   | 字段 | 说明 | 示例 | 必填 |
   |------|------|------|------|
   | 用户名 | 登录账号，系统唯一标识 | `zhangsan` | 是 |
   | 全名 | 用户显示名称 | `张三` | 是 |
   | 电子邮件 | 电子邮箱地址 | `zhangsan@company.com` | 推荐 |
   | 密码 | 登录密码（LDAP 模式下可不填） | `******` | 本地模式必填 |
   | 确认密码 | 重复输入 | `******` | 本地模式必填 |

   - 可选字段：

   | 字段 | 说明 |
   |------|------|
   | 电话号码 | 联系电话 |
   | 位置 | 办公地点/工位 |
   | 描述 | 用户备注信息 |
   | 管理员标记 | 授予站点管理员权限（普通用户不勾选） |
   | 组织 | 所属组织（多组织架构下） |

4. **设置角色和权限**（可选，可在创建后单独配置）

   - 在用户创建向导中按需分配角色
   - 或点击完成后再到用户编辑页面配置

5. **点击完成**

   - 系统保存用户信息并返回用户列表
   - 新用户即刻生效，可以使用用户名和密码登录

**注意**：如果启用了 LDAP 认证，Web UI 创建的密码仅作为本地回退密码使用，LDAP 用户仍使用域密码。

---

#### 方式二：OData API 方式

**适用场景**：自动化集成、第三方系统调用、批量创建。

**前置条件**：
- Windchill REST Services (WRS) 已启用
- 拥有有效的 API 用户凭据

**API 端点**：

```
POST http://<host>:7380/Windchill/servlet/odata/v3/PrincipalMgmt/CreateUsers
```

**请求格式**：

```json
{
  "Users": [
    {
      "Name": "zhangsan",
      "FullName": "张三",
      "Email": "zhangsan@company.com",
      "Password": "初始密码",
      "ManagerName": "lisi",
      "PhoneNumber": "13800138000",
      "Description": "研发部工程师"
    }
  ]
}
```

**cURL 示例**：

```bash
# 创建单个用户
curl -u wcadmin:wcadmin \
  -X POST \
  -H "Content-Type: application/json" \
  -H "CSRF_NONCE: $(curl -s -u wcadmin:wcadmin 'http://localhost:7380/Windchill/servlet/odata/PTC/GetCSRFToken()' | python3 -c 'import sys,json; print(json.load(sys.stdin).get("NonceValue",""))')" \
  -d '{
    "Users": [{
      "Name": "zhangsan",
      "FullName": "张三",
      "Email": "zhangsan@company.com",
      "Password": "Temp@123456"
    }]
  }' \
  "http://localhost:7380/Windchill/servlet/odata/v3/PrincipalMgmt/CreateUsers"
```

**批量创建**：

```bash
# 批量创建多个用户
curl -u wcadmin:wcadmin \
  -X POST \
  -H "Content-Type: application/json" \
  -H "CSRF_NONCE: <nonce>" \
  -d '{
    "Users": [
      {
        "Name": "zhangsan",
        "FullName": "张三",
        "Email": "zhangsan@company.com",
        "Password": "Temp@123456"
      },
      {
        "Name": "lisi",
        "FullName": "李四",
        "Email": "lisi@company.com",
        "Password": "Temp@123456"
      },
      {
        "Name": "wangwu",
        "FullName": "王五",
        "Email": "wangwu@company.com",
        "Password": "Temp@123456"
      }
    ]
  }' \
  "http://localhost:7380/Windchill/servlet/odata/v3/PrincipalMgmt/CreateUsers"
```

**查询用户**：

```bash
# 查询所有用户
curl -u wcadmin:wcadmin \
  "http://localhost:7380/Windchill/servlet/odata/v3/PrincipalMgmt/Users?\$top=20&\$select=Name,FullName,Email"

# 按用户名搜索
curl -u wcadmin:wcadmin \
  "http://localhost:7380/Windchill/servlet/odata/v3/PrincipalMgmt/Users?\$filter=contains(Name,'zhang')"

# 按全名搜索
curl -u wcadmin:wcadmin \
  "http://localhost:7380/Windchill/servlet/odata/v3/PrincipalMgmt/Users?\$filter=contains(FullName,'张')"
```

---

#### 方式三：knowagent 方式

**适用场景**：通过 AI 助手完成操作，适合非技术人员或需要快速操作时。

**可用工具**：

| 工具名称 | 功能 | 使用示例 |
|---------|------|---------|
| `windchill_query_users` | 查询用户列表 | `查询所有用户` |
| `windchill_create_user` | 创建单个用户 | `创建用户 zhangsan` |
| `windchill_disable_user` | 禁用用户 | `禁用用户 zhangsan` |
| `windchill_enable_user` | 启用用户 | `启用用户 zhangsan` |

**knowagent 对话示例**：

```
用户: "创建新用户，用户名 lisi，全名 李四，邮箱 lisi@company.com"

系统: 正在调用 Windchill OData API 创建用户...
系统: 用户 lisi (李四) 创建成功。

操作详情：
  - 用户名: lisi
  - 全名: 李四
  - 邮箱: lisi@company.com
  - 初始密码: Temp@123456（请用户首次登录后修改）
```

```
用户: "已创建的新用户有哪些？"

系统: 正在从 Windchill 查询用户列表...

最近创建的用户（前20条）：
| 用户名 | 全名 | 邮箱 | 创建时间 |
|--------|------|------|---------|
| zhangsan | 张三 | zhangsan@company.com | 2026-06-20 |
| lisi | 李四 | lisi@company.com | 2026-06-24 |
```

---

#### 方式四：LDAP/AD 同步时注意事项

**前置条件**：AD/LDAP 集成配置已完成（参见《Windchill AD 集成配置指南》）。

**同步流程**：

```
AD/LDAP 源
    │
    ├── LDAPSyncTool ──→ 读取 AD 用户树 ──→ 创建/更新 Windchill 用户
    │
    └── 属性映射
          ├── sAMAccountName ──→ Name（用户名）
          ├── displayName ────→ FullName（全名）
          ├── mail ───────────→ Email（邮箱）
          └── telephoneNumber → PhoneNumber（电话）
```

**重要注意事项**：

| 注意事项 | 说明 |
|---------|------|
| **用户名冲突** | AD 中的 sAMAccountName 必须全局唯一，否则同步会覆盖已有用户 |
| **密码不存储** | LDAP 模式下 Windchill 不存储用户密码，认证通过 LDAP 完成 |
| **只读属性** | 从 AD 同步的用户，在 Windchill 中部分属性受 LDAP 管控，修改后可能被下一次同步覆盖 |
| **删除同步** | LDAPSyncTool 默认不删除 Windchill 中已存在的用户（AD 中删除的用户在 Windchill 中仍保留） |
| **OU 范围** | 通过 `userContext` 限定同步范围，避免同步整个域导致性能问题 |
| **嵌套组** | 默认不解析嵌套组成员，如需展开嵌套组需设置 `nestedGroupsEnabled=true` |
| **同步频率** | 建议每天至少同步一次（夜间），避免频繁同步造成 MethodServer 负载 |
| **账号锁定** | AD 账号锁定状态不会同步到 Windchill，两个系统的锁定机制独立 |
| **邮箱唯一性** | Windchill 不强制邮箱唯一，但多个用户使用相同邮箱会导致通知混乱 |

---

### 2.2 用户属性管理

#### 用户属性说明

| 属性字段 | 数据库列 | 可修改 | 说明 |
|---------|---------|--------|------|
| 用户名 | `name` | 不可修改（创建后） | 系统唯一标识，创建后不可更改 |
| 全名 | `fullName` | 可修改 | 显示名称，可随时更新 |
| 邮箱 | `email` | 可修改 | 通知和系统邮件使用 |
| 密码 | `password` | 可修改 | 本地模式下用于登录 |
| 管理员标记 | `admin` | 可修改 | 标记用户是否为站点管理员 |
| 禁用状态 | `disabled` | 可修改 | 禁用后用户无法登录 |
| 电话 | `phoneNumber` | 可修改 | 联系电话 |
| 描述 | `description` | 可修改 | 备注信息 |
| 组织 | `orgId` | 可修改 | 多组织环境下的所属组织 |
| 用户类型 | `userType` | 不可修改 | `ldap` 或 `local`（同步时自动设置） |

#### 管理员标记

管理员标记（Admin Flag）是 Windchill 中最高的权限标志。被标记为管理员的用户拥有：

- 访问所有管理实用程序的权限
- 绕过所有访问控制策略
- 管理其他用户和组的权限
- 修改系统配置和首选项的权限

**授予以管理员标记**：

```bash
# 通过 Windchill CLI 授予管理员权限
windchill wtadmin grantadmin <username>
```

**撤销管理员标记**：

```bash
windchill wtadmin revokeadmin <username>
```

**通过 Web UI**：

```
站点 → 实用程序 → 参与者管理 → 用户 → 选择用户 → 编辑 → 勾选"管理员" → 保存
```

#### 禁用/启用用户

**禁用用户效果**：
- 用户无法登录 Windchill（任何方式）
- 用户原有的工作流任务会受到影响
- 已经签出的对象保持检出状态
- 停止接收系统通知（任务分配、审批提醒等）

**启用用户效果**：
- 恢复登录能力
- 恢复所有权限
- 之前滞留的工作流任务恢复流转

**通过 Web UI 禁用/启用**：

```
站点 → 实用程序 → 参与者管理 → 用户 → 选择用户 → 操作 → 禁用/启用
```

**通过 OData API 禁用**：

```bash
curl -u wcadmin:wcadmin \
  -X POST \
  -H "Content-Type: application/json" \
  -H "CSRF_NONCE: <nonce>" \
  -d '{
    "Users": [{
      "Name": "zhangsan",
      "Disabled": true
    }]
  }' \
  "http://localhost:7380/Windchill/servlet/odata/v3/PrincipalMgmt/UpdateUsers"
```

**通过 knowagent 禁用**：

```
禁用用户 zhangsan
```

---

### 2.3 批量导入用户

#### CSV 导入格式

Windchill 支持通过 CSV（逗号分隔值）文件批量导入用户。文件必须包含以下列：

```csv
Name,FullName,Email,Password,PhoneNumber,Description
zhangsan,张三,zhangsan@company.com,Temp@123456,13800138000,研发部
lisi,李四,lisi@company.com,Temp@123456,13900139000,研发部
wangwu,王五,wangwu@company.com,Temp@123456,13700137000,生产部
zhaoliu,赵六,zhaoliu@company.com,Temp@123456,13600136000,质量部
```

**CSV 导入规范**：

| 规则 | 说明 |
|------|------|
| 编码格式 | UTF-8 with BOM（推荐），也可使用 GBK/GB2312 |
| 分隔符 | 英文逗号 `,` |
| 引用符 | 包含逗号或换行的字段用双引号 `"` 包围 |
| 必填列 | `Name`, `FullName` |
| 空密码 | 留空自动生成随机密码 |
| 文件大小 | 建议不超过 10MB（约 50000 用户） |

**导入方法**：

1. **Web UI 导入**

   ```
   站点 → 实用程序 → 参与者管理 → 用户 → 导入用户 → 选择 CSV 文件 → 导入
   ```

2. **通过 Windchill 后台工具导入**

   ```bash
   windchill wt.principal.LDAPSyncTool -importUsers -file /path/to/users.csv
   ```

#### LDAP/AD 同步配置

LDAP/AD 同步是批量导入用户的标准方案（推荐用于企业级部署）。

**同步配置参数**（`wt.properties`）：

```bash
# LDAP 服务器地址
wt.pom.ldap.host=192.168.1.10
wt.pom.ldap.port=389

# 基准 DN
wt.pom.ldap.baseDN=dc=company,dc=com

# 绑定凭据
wt.pom.ldap.bindDN=cn=ldap_bind,cn=Users,dc=company,dc=com
wt.pom.ldap.bindPassword=xxxxxx

# 用户搜索范围
wt.pom.ldap.userContext=ou=Employees,dc=company,dc=com
wt.pom.ldap.userObjectClass=user
wt.pom.ldap.userFilter=(objectClass=user)

# 属性映射
wt.pom.ldap.userNameAttribute=sAMAccountName
wt.pom.ldap.userFullNameAttribute=displayName
wt.pom.ldap.userEmailAttribute=mail
wt.pom.ldap.userPhoneAttribute=telephoneNumber

# 组同步
wt.pom.ldap.groupContext=ou=Groups,dc=company,dc=com
wt.pom.ldap.groupObjectClass=group
wt.pom.ldap.groupNameAttribute=cn
wt.pom.ldap.groupMemberAttribute=member
```

**执行同步**：

```bash
# 完整同步
windchill wt.principal.LDAPSyncTool

# 仅同步用户（不同步组）
windchill wt.principal.LDAPSyncTool -syncUsersOnly

# 仅同步组（不同步用户）
windchill wt.principal.LDAPSyncTool -syncGroupsOnly

# 测试登录（验证特定用户的认证）
windchill wt.principal.LDAPSyncTool -testLogin -user zhangsan -password "用户密码"
```

#### 导入验证

同步/导入完成后，建议进行以下验证：

```sql
-- 1. 检查导入用户数量
SELECT COUNT(*) FROM wtuser WHERE createdOn > SYSDATE - 1;

-- 2. 检查是否存在空字段
SELECT name, fullName, email 
FROM wtuser 
WHERE email IS NULL OR email = '';

-- 3. 检查 AD 来源的用户
SELECT name, fullName, email, ldapDN 
FROM wtuser 
WHERE ldapDN IS NOT NULL;

-- 4. 检查组同步结果
SELECT g.name AS group_name, COUNT(gm.memberId) AS member_count
FROM wtgroup g
LEFT JOIN groupmembers gm ON g.id = gm.groupId
GROUP BY g.name
ORDER BY member_count DESC;
```

---

## 3. 组管理

### 3.1 创建组

Windchill 支持三种类型的组，根据组织结构和管理需求选择。

#### 参与者组（Principal Group）

标准组类型，用于将用户和其他组聚集在一起。扁平结构，不支持层次关系。

**Web UI 创建**：

```
站点 → 实用程序 → 参与者管理 → 组 → 新建组
```

**必填字段**：

| 字段 | 说明 | 示例 |
|------|------|------|
| 名称 | 组名称，全局唯一 | `Engineering` |
| 描述 | 组的用途说明 | `研发工程组，包含所有研发人员` |

**OData API 创建**：

```bash
curl -u wcadmin:wcadmin \
  -X POST \
  -H "Content-Type: application/json" \
  -H "CSRF_NONCE: <nonce>" \
  -d '{
    "Groups": [{
      "Name": "Engineering",
      "Description": "研发工程组"
    }]
  }' \
  "http://localhost:7380/Windchill/servlet/odata/v3/PrincipalMgmt/CreateGroups"
```

#### 组织组（Organization Group）

用于多组织架构的层级组。支持父-子层次结构。

**Web UI 创建**：

```
站点 → 实用程序 → 组织管理 → 组织组 → 新建组织组
```

**特点**：
- 可以嵌套组织组形成树形结构
- 适用于大型企业多部门层次管理
- 支持组织级别的独立权限控制
- 权限可以沿组织树继承

#### 产品/项目库组

这类组是在特定容器（产品、项目、库）下创建的，作用域限于该容器。

**Web UI 创建**：

```
产品/项目/库 → 实用程序 → 参与者管理 → 组 → 新建组
```

**特点**：
- 组的作用域仅限当前容器
- 适用于为特定产品/项目分配专有权限
- 容器组的成员可以包括全局用户和其他组

### 3.2 组成员管理

#### 添加/移除成员

**Web UI 方式**：

```
站点 → 实用程序 → 参与者管理 → 组 → 选择组 → 成员 → 添加/移除成员
```

**OData API 方式**（添加成员）：

```bash
# 将用户添加到组
curl -u wcadmin:wcadmin \
  -X POST \
  -H "Content-Type: application/json" \
  -H "CSRF_NONCE: <nonce>" \
  -d '{
    "GroupName": "Engineering",
    "MemberNames": ["zhangsan", "lisi", "wangwu"],
    "MemberType": "USER"
  }' \
  "http://localhost:7380/Windchill/servlet/odata/v3/PrincipalMgmt/AddGroupMembers"
```

**OData API 方式**（移除成员）：

```bash
curl -u wcadmin:wcadmin \
  -X POST \
  -H "Content-Type: application/json" \
  -H "CSRF_NONCE: <nonce>" \
  -d '{
    "GroupName": "Engineering",
    "MemberNames": ["zhangsan"],
    "MemberType": "USER"
  }' \
  "http://localhost:7380/Windchill/servlet/odata/v3/PrincipalMgmt/RemoveGroupMembers"
```

**通过 knowagent**：

```
将 zhangsan 和 lisi 添加到 Engineering 组
```

#### 嵌套组

组成员可以是用户，也可以是其他组。这称为组的嵌套（Nested Group）。

**示例结构**：

```
Company (组织)
  ├── Engineering (工程组)
  │     ├── MechDesign (机械设计组)
  │     │     ├── zhangwei
  │     │     └── liuqiang
  │     └── ElecDesign (电气设计组)
  │           ├── wangfang
  │           └── chenming
  └── Quality (质量组)
        ├── InProcessQC (过程检验组)
        └── FinalQC (最终检验组)
```

**嵌套组的权限继承规则**：

```
用户 wangfang 被分配权限时，系统检查其所在的组层次：
  └── wangfang
        ├── ElecDesign 组         ← 直接成员
        │     └── Engineering 组  ← 向上继承
        │           └── Company 组 ← 再向上继承
        └── (其他角色和权限)
```

**重要**：
- 嵌套层次建议不超过 5 层，过深的嵌套影响权限评估性能
- 权限从底层向顶层继承，子组的权限可以覆盖父组
- 嵌套组关系变更后，需要在用户重新登录时才生效

#### 组权限继承

权限继承遵循以下原则：

| 原则 | 说明 |
|------|------|
| **向上继承** | 子组的成员自动获得父组的权限 |
| **多路径继承** | 用户可以通过多个路径获得同一权限（用户直接分配 + 通过组1 + 通过组2） |
| **拒绝优先** | Deny 权限始终优先于 Allow 权限 |
| **累加而非覆盖** | 不同组的权限累加，不互相覆盖 |
| **容器隔离** | 产品 A 中的组权限不影响产品 B |
| **实时生效** | 组成员关系变更无需重启，用户下一次请求时重新评估 |

---

## 4. 角色与权限

### 4.1 内置角色

Windchill 提供一系列内置角色，覆盖常见的业务场景。

#### 站点级角色

| 角色名称 | 权限范围 | 说明 |
|---------|---------|------|
| **Site Administrator** | 全局 | 站点管理员，拥有所有管理权限，可访问站点下所有容器 |
| **Organization Administrator** | 组织 | 组织管理员（多组织架构），管理本组织内的用户和容器 |

#### 容器级角色

| 角色名称 | 说明 |
|---------|------|
| **Product Manager** | 产品经理：拥有产品的完全权限，包括修改产品属性、管理成员、设置权限 |
| **Product Lead** | 产品主管：高级权限，可编辑大多数产品内容但不能更改权限设置 |
| **Project Manager** | 项目经理：与 Product Manager 类似，作用于项目上下文 |
| **Library Manager** | 库经理：拥有库的完全管理权限 |
| **Manufacturing Product Manager** | 制造产品经理：管理制造上下文中的产品数据 |
| **Change Analyst** | 变更分析师：管理变更流程的配置和执行 |

#### 通用角色

| 角色名称 | 说明 |
|---------|------|
| **Engineer** | 工程师：可创建和编辑产品数据，参与工作流 |
| **Designer** | 设计师：专注于 CAD 设计和文档创建 |
| **Viewer** | 查看者：只读权限，仅可查看和打印 |
| **Guest** | 访客：受限权限，仅可查看公共数据 |
| **Creator** | 创建者：可创建对象，但对已有对象的修改权限有限 |
| **Reviewer** | 评审者：可查看和评论，但不能修改 |
| **Editor** | 编辑者：可创建、修改、删除对象 |
| **Download** | 下载者：可以从 Windchill 下载文件内容 |

#### 各角色默认权限对比表

| 操作 | Admin | Manager | Engineer | Designer | Viewer | Guest |
|------|-------|---------|----------|----------|--------|-------|
| 查看对象 | Yes | Yes | Yes | Yes | Yes | 受限 |
| 创建对象 | Yes | Yes | Yes | Yes | No | No |
| 修改对象 | Yes | Yes | Yes | Yes | No | No |
| 删除对象 | Yes | Yes | 受限 | 受限 | No | No |
| 下载内容 | Yes | Yes | Yes | Yes | Yes | No |
| 管理权限 | Yes | Yes | No | No | No | No |
| 管理成员 | Yes | 受限 | No | No | No | No |
| 修改配置 | Yes | 受限 | No | No | No | No |

### 4.2 自定义角色

当 Windchill 内置角色无法满足业务需求时，可以创建自定义角色。

#### 创建自定义角色

**方式一：通过类型和属性管理**

1. **登录 Windchill 网页端**

   ```
   站点 → 实用程序 → 类型和属性管理 → 角色
   ```

2. **新建角色**

   - 点击 **新建角色**
   - 填写角色信息：

   | 字段 | 说明 | 示例 |
   |------|------|------|
   | 内部名称 | 唯一标识 | `com.company.QualityInspector` |
   | 显示名称 | 用户在 UI 中看到的名称 | `质量检验员` |
   | 描述 | 角色用途说明 | `质量部门检验人员，可访问质量相关数据和流程` |
   | 所属组织 | 角色所属组织 | `默认组织` |

3. **添加继承**

   - 可选：选择从现有角色继承权限（如从 `Viewer` 继承只读权限）
   - 角色继承关系可以实现权限的累加

4. **保存**

**方式二：通过 OData API**

```bash
curl -u wcadmin:wcadmin \
  -X POST \
  -H "Content-Type: application/json" \
  -H "CSRF_NONCE: <nonce>" \
  -d '{
    "Roles": [{
      "Name": "com.company.QualityInspector",
      "DisplayName": "质量检验员",
      "Description": "质量部门检验人员"
    }]
  }' \
  "http://localhost:7380/Windchill/servlet/odata/v3/PrincipalMgmt/CreateRoles"
```

#### 权限集（Permission Set）

权限集是在容器（产品/项目/库）级别定义的权限模板，用于高效分配常见的权限组合。

**创建权限集**：

```
站点 → 实用程序 → 权限集管理 → 新建权限集
```

**权限集配置**：

| 配置项 | 说明 |
|--------|------|
| 名称 | 权限集名称，如 `标准工程师权限` |
| 对象类型 | 该权限集适用的对象类型（如 `WTPart`, `WTDocument`） |
| 访问权限 | 包含的访问权限列表（读取、修改、删除、下载等） |
| 生命周期状态 | 权限适用的生命周期阶段（如 `INWORK` 时可修改，`RELEASED` 时只读） |

#### 访问控制策略

访问控制策略（Access Control Policy）是将角色/组与权限集关联的桥梁。

**策略结构**：

```
┌─────────────────────────────────────┐
│         访问控制策略 (ACP)            │
│                                      │
│  ├── 参与者（谁）                     │
│  │     ├── 角色: Engineer             │
│  │     ├── 组: Engineering            │
│  │     └── 用户: zhangsan            │
│  │                                    │
│  ├── 权限（做什么）                   │
│  │     ├── 读取: Allow                │
│  │     ├── 修改: Allow                │
│  │     ├── 删除: Deny                 │
│  │     └── 下载: Allow                │
│  │                                    │
│  └── 范围（作用于什么）               │
│        ├── 类型: WTPart               │
│        ├── 生命周期: INWORK            │
│        └── 容器: Product A            │
└─────────────────────────────────────┘
```

---

## 5. 权限模型

### 5.1 对象级权限

对象级权限是针对单个 Windchill 对象的访问控制，是最细粒度的权限控制层级。

**权限类型**：

| 权限 | 含义 |
|------|------|
| **Read** | 读取对象属性、查看内容 |
| **Modify** | 修改对象属性和内容 |
| **Delete** | 删除对象 |
| **Download** | 下载文件内容 |
| **Change Permission** | 修改对象的访问控制设置 |
| **Change Security Label** | 修改对象的安全标签 |
| **Admin** | 对象的完全管理权限 |
| **Revise** | 修订（升版）对象 |
| **Set State** | 改变对象的生命周期状态 |

**查看对象权限**：

```
在对象信息页面 → 操作 → 权限 → 查看
```

**设置对象级权限（OData API）**：

```bash
curl -u wcadmin:wcadmin \
  -X POST \
  -H "Content-Type: application/json" \
  -H "CSRF_NONCE: <nonce>" \
  -d '{
    "Workables": [{"ID": "<对象ID>"}],
    "Permissions": [
      {
        "PrincipalName": "Engineering",
        "PrincipalType": "GROUP",
        "PermissionSet": {
          "Read": "ALLOW",
          "Modify": "ALLOW",
          "Delete": "DENY",
          "Download": "ALLOW"
        }
      }
    ]
  }' \
  "http://localhost:7380/Windchill/servlet/odata/v3/ProdMgmt/SetPermissions"
```

### 5.2 容器级权限

容器级权限作用于整个产品、项目或库，其下的对象默认继承容器权限。

**Web UI 配置**：

```
产品/项目/库 → 实用程序 → 访问控制 → 策略管理
```

**容器权限的继承链**：

```
站点默认策略
    │
    ▼
容器默认策略（产品/项目/库）
    │
    ▼
类型级策略（如 WTPart 策略）
    │
    ▼
生命周期状态策略
    │
    ▼
对象级权限（最高优先级）
```

**优先级规则**：

| 层级 | 优先级 |
|------|--------|
| 对象级权限 | 最高 |
| 生命周期状态策略 | 高 |
| 类型级策略 | 中 |
| 容器默认策略 | 低 |
| 站点默认策略 | 最低 |

### 5.3 策略管理

策略（Policy）是 Windchill 访问控制的核心机制。策略定义了"谁"在"什么条件"下对"什么对象"拥有"什么权限"。

**管理位置**：

```
站点 → 实用程序 → 策略管理
```

**创建新策略**：

1. **基本信息**

   | 字段 | 说明 |
   |------|------|
   | 名称 | 策略名称，如 `Engineering_Modify_Policy` |
   | 描述 | 策略用途说明 |
   | 作用域 | 站点/组织/容器级别 |

2. **参与者（Principal）配置**

   选择策略的适用对象：
   - 特定用户
   - 组（Engineering 组）
   - 角色（Engineer 角色）
   - 组织（Company 组织）

3. **权限配置**

   为每个参与者分配具体的权限集。

4. **条件约束（可选）**

   - 生命周期状态约束（仅 INWORK 状态下生效）
   - 上下文约束（仅特定容器生效）
   - 类型约束（仅对 WTPart 生效）

**策略生效过程**：

```
用户请求操作
    │
    ▼
系统收集用户上下文
    │
    ├── 用户身份、组、角色
    ├── 目标对象类型
    ├── 目标对象生命周期状态
    └── 目标对象所在容器
    │
    ▼
匹配策略
    │
    ├── 按优先级排序的候选策略列表
    ├── 检查策略的参与者条件
    ├── 检查策略的上下文条件
    └── 第一条完全匹配的策略生效
    │
    ▼
权限裁决
    │
    ├── Allow → 允许操作
    ├── Deny → 拒绝操作（优先于 Allow）
    └── 无匹配策略 → 默认拒绝
```

### 5.4 安全标签

安全标签（Security Labels）是 Windchill 的附加安全控制机制，用于数据的机密性分类。

**常用安全标签**：

| 标签名称 | 可能的值 | 说明 |
|---------|---------|------|
| `Security Classification` | `Unclassified`, `Confidential`, `Secret`, `Top Secret` | 密级分类 |
| `Export Control` | `EAR99`, `ITAR`, `No Restriction` | 出口管制 |
| `Department` | `Engineering`, `Quality`, `Sales` | 部门访问限制 |
| `Project Code` | `ProjectA`, `ProjectB` | 项目隔离 |

**配置安全标签**：

```
站点 → 实用程序 → 安全标签管理 → 新建安全标签
```

**为对象设置安全标签**：

```bash
# OData API 设置物料的密级标签
curl -u wcadmin:wcadmin \
  -X POST \
  -H "Content-Type: application/json" \
  -H "CSRF_NONCE: <nonce>" \
  -d '{
    "Parts": [{"ID": "<part_id>"}],
    "SecurityLabels": {
      "Security Classification": "Confidential"
    }
  }' \
  "http://localhost:7380/Windchill/servlet/odata/v3/ProdMgmt/EditPartsSecurityLabels"
```

**安全标签与权限的协同**：

```
用户尝试访问标记为 "Confidential" 的对象
    │
    ├── 用户的角色/组成员资格 ← 常规权限检查
    │
    └── 用户的安全标签访问权限 ← 附加检查
          │
          ├── 用户是否有权访问 "Confidential" 级别的对象？
          ├── 通过角色的安全标签权限配置
          └── 通过安全标签策略配置
```

---

## 6. LDAP/AD 集成

LDAP/AD 集成涉及大量配置细节，本文档仅列出核心要点。完整配置步骤请参考《Windchill AD 集成配置指南》。

### 6.1 集成架构

```
企业 AD 域控制器
      │
      ├── LDAP/LDAPS ──→ Windchill MethodServer
      │                        │
      │                        ├── LDAPSyncTool（定时同步）
      │                        ├── 用户认证代理
      │                        └── Principal Management API
      │
      └── Kerberos 认证 ──→ Windchill SSO（可选）
```

### 6.2 同步配置要点

| 配置项 | 推荐值 | 说明 |
|--------|--------|------|
| 认证模式 | `1`（混合模式） | 优先 LDAP，失败回退本地 |
| 同步范围 | 指定 OU | 不推荐同步整个域 |
| 同步频率 | 每天 1 次 | 夜间执行，减少业务影响 |
| 嵌套组 | `false`（默认） | 如需展开嵌套组需显式开启 |
| 分页 | `pagedResultSize=1000` | 避免大数据量超时 |
| 超时 | `timeout=120000` | 2 分钟超时 |

### 6.3 认证源配置

**认证优先级**（混合模式）：

```
用户登录请求
    │
    ├── 1. LDAP 认证（AD 域密码验证）
    │     ├── 成功 → 登录通过
    │     └── 失败 → 尝试本地认证
    │
    └── 2. 本地认证（Windchill 数据库密码）
          ├── 成功 → 登录通过
          └── 失败 → 登录失败
```

**配置文件路径**：

```
Windchill/codebase/wt.properties
```

**查看当前 LDAP 配置**：

```bash
windchill wt.principal.LDAPSyncTool -printProperties
```

---

## 7. 常见问题

### Q1: 创建用户时提示"用户名已存在"

**现象**：在 Windchill 中创建新用户时，系统报错"用户名已存在"。

**原因**：
1. 该用户名已被其他用户使用
2. 已标记删除但未完全清理的用户占用此用户名
3. LDAP 同步已导入同名的 AD 用户

**解决方法**：

```sql
-- 检查用户是否存在（包括已标记删除的）
SELECT name, fullName, isDeleted FROM wtuser WHERE name = 'zhangsan';

-- 如果 isDeleted = 1，可以彻底清理后重新创建
-- 或使用其他用户名（如 zhangshan_new）
```

**预防措施**：在创建用户前先检查用户名是否可用。

---

### Q2: 删除用户后，该用户的签出对象如何处理

**现象**：删除用户后发现有一些对象仍处于该用户的签出状态。

**原因**：删除用户不会自动撤销对象的签出状态。

**解决方法**：

```sql
-- 1. 查找该用户签出的对象
SELECT c.ida3a8 AS object_id, c.name AS object_name, c.latestiteration 
FROM wtpart c 
WHERE c.lockinfo IS NOT NULL;

-- 2. 查看检出用户
-- 通常在 lockinfo 字段中包含检出用户信息

-- 3. 通过管理员撤销检出
windchill wtadmin unlock <object_id>
```

**最佳实践**：删除用户前，先确保该用户已检入所有对象，或由管理员撤销检出。

---

### Q3: 用户组中的成员无法继承父组权限

**现象**：用户已在子组中，且子组是父组的成员，但用户没有获得父组的权限。

**原因**：
1. 嵌套组支持未开启（`nestedGroupsEnabled=false`）
2. 权限策略仅针对直接成员（不支持递归解析）
3. 用户或组缓存未刷新

**解决方法**：

```bash
# 1. 检查嵌套组配置
xconfmanager -d wt.pom.ldap.nestedGroupsEnabled

# 2. 开启嵌套组支持
xconfmanager -s wt.pom.ldap.nestedGroupsEnabled=true -t D:/ptc/Windchill_12.1/Windchill/codebase/wt.properties
xconfmanager -p
windchill stop && windchill start
```

---

### Q4: LDAP 同步后用户属性被覆盖

**现象**：管理员在 Windchill 中手动修改了用户的显示名称或邮箱，但 LDAP 同步后又被改回了 AD 中的值。

**原因**：LDAP 同步会按 AD 属性覆盖 Windchill 中的用户属性。

**解决方法**：

1. 修改 AD 中的用户属性（最推荐）
2. 或排除该用户不从 AD 同步（不推荐，会失去 LDAP 认证）
3. 或使用自定义属性映射，将不需要覆盖的字段从同步范围中移除

---

### Q5: 管理员标记授予后仍无法访问管理功能

**现象**：为用户授予了管理员标记，但该用户登录后仍无法访问某些管理功能。

**原因**：
1. 用户未重新登录（管理员标记需要重新登录才能生效）
2. 浏览器的会话缓存了旧权限
3. 该用户被分配到了有 Deny 权限的策略

**解决方法**：
- 用户登出后重新登录
- 清除浏览器缓存（或使用无痕模式）
- 检查是否有冲突的权限策略

---

### Q6: 用户离职后，其名下的工作流审批任务如何处理

**现象**：用户离职后，名下的待审批工单无人处理。

**解决方法**：

```bash
# 1. 通过 knowagent 查询该用户的待办任务
查询 zhangsan 的待办工作流任务

# 2. 使用管理员权限转派任务
# 通过 knowagent
将 zhangsan 的工作流任务转派给 lisi

# 3. 或通过 OData API 转派
curl -u wcadmin:wcadmin \
  -X POST \
  -H "Content-Type: application/json" \
  -H "CSRF_NONCE: <nonce>" \
  -d '{
    "WorkItems": [{"ID": "<workitem_id>"}],
    "User": {"ID": "<lisi_user_id>"},
    "Comment": "原处理人已离职，转派处理"
  }' \
  "http://localhost:7380/Windchill/servlet/odata/v1/Workflow/ReassignWorkItems"
```

**最佳实践**：用户离职流程中应包括：
1. 转派所有待办工作流任务
2. 撤销该用户所有签出对象
3. 禁用用户账号（而非直接删除）
4. 保留用户数据作为审计记录

---

### Q7: 分配角色后用户仍然没有对应权限

**现象**：为用户分配了 `Engineer` 角色，但用户无法编辑物料。

**原因**：
1. 角色的权限策略配置不完整
2. 权限受生命周期状态约束（RELEASED 状态下编辑权限受限）
3. 权限容器上下文不匹配（用户在 Product A 中有 Engineer 角色，但访问的是 Product B）
4. 有更高优先级的 Deny 策略

**排查步骤**：

```
1. 确认角色已正确分配给用户
   → 站点 → 参与者管理 → 用户 → 权限 → 查看角色

2. 确认角色对应的权限策略
   → 站点 → 实用程序 → 策略管理 → 查看策略

3. 确认权限作用域
   → 是否覆盖了正确的容器和对象类型

4. 检查生命周期状态约束
   → 对象处于什么状态？策略是否覆盖该状态？

5. 检查安全标签
   → 对象是否设置了安全标签导致用户无权访问
```

---

### Q8: 大量用户同时登录时出现认证延迟

**现象**：工作高峰期，用户登录 Windchill 时响应缓慢。

**原因**：
1. LDAP 认证在高并发时性能瓶颈
2. 用户组嵌套层次过深，每次登录需递归解析
3. MethodServer JVM 堆大小不足

**解决方法**：

```bash
# 1. 增加 MethodServer JVM 堆大小
# 修改 Windchill/bin/windchill.env（或 setenv.bat）
JAVA_OPTS="-Xms2048m -Xmx4096m -XX:MaxPermSize=512m"

# 2. 启用 LDAP 连接池
xconfmanager -s wt.pom.ldap.connectionPoolEnabled=true -t D:/ptc/Windchill_12.1/Windchill/codebase/wt.properties

# 3. 增加 LDAP 连接池大小
xconfmanager -s wt.pom.ldap.connectionPoolSize=20 -t D:/ptc/Windchill_12.1/Windchill/codebase/wt.properties

# 4. 启用用户缓存减少重复查询
xconfmanager -s wt.pom.cache.userCacheEnabled=true -t D:/ptc/Windchill_12.1/Windchill/codebase/wt.properties

xconfmanager -p
windchill stop && windchill start
```

---

### Q9: OData API 创建用户时 CSRF 验证失败

**现象**：调用 CreateUsers API 时返回 403 CSRF 验证失败。

**原因**：Windchill REST Services 默认开启 CSRF 保护，所有写操作需要提供 CSRF Nonce。

**解决方法**：

```bash
# 1. 先获取 CSRF Nonce
CSRF_NONCE=$(curl -s -u wcadmin:wcadmin \
  "http://localhost:7380/Windchill/servlet/odata/PTC/GetCSRFToken()" \
  | python3 -c "import sys,json; print(json.load(sys.stdin).get('NonceValue',''))")

# 2. 在 POST 请求头中携带 CSRF_NONCE
curl -u wcadmin:wcadmin \
  -X POST \
  -H "Content-Type: application/json" \
  -H "CSRF_NONCE: $CSRF_NONCE" \
  -d '{"Users": [{"Name": "test", "FullName": "测试", "Email": "test@test.com"}]}' \
  "http://localhost:7380/Windchill/servlet/odata/v3/PrincipalMgmt/CreateUsers"

# 注意：每个 Action 执行后 CSRF_NONCE 会失效，需要重新获取
```

**生产环境建议**：对于自动化脚本，可考虑在 Windchill 中关闭 CSRF 保护（不推荐安全环境使用），或在每个请求前重新获取 Nonce。

---

### Q10: 用户无法修改密码

**现象**：用户登录后无法在个人设置中修改密码。

**原因**：
1. LDAP 认证模式下密码由 AD 管理，Windchill 不提供修改入口
2. 系统管理员禁用了密码修改功能
3. 密码策略限制了密码修改频率

**解决方法**：

- LDAP 模式：用户在 Windows 域中修改密码（Ctrl+Alt+Del → 更改密码）
- 本地模式：检查 `首选项 → 密码修改权限` 设置
- 管理员重置密码：

  ```
  站点 → 实用程序 → 参与者管理 → 用户 → 选择用户 → 设置密码
  ```

---

## 8. 数据库查询

> **注意**：以下 SQL 查询基于 Windchill 12.x 的 Oracle 或 PostgreSQL 数据库。
> 表名前缀（如 `wnc12.`）依实际数据库 schema 名称调整。

### 8.1 用户查询

```sql
-- 查询所有用户
SELECT 
    ida3a8 AS id,
    name AS username,
    fullname AS full_name,
    email,
    telephone AS phone,
    adminflag AS is_admin,
    disabled,
    creationdate AS created_on,
    modifydate AS modified_on,
    domain,
    ldapdn AS ldap_dn
FROM wtuser
ORDER BY name;

-- 查询最近 30 天创建的用户
SELECT 
    name AS username,
    fullname AS full_name,
    email,
    creationdate AS created_on
FROM wtuser
WHERE creationdate > SYSDATE - 30
ORDER BY creationdate DESC;

-- 查询已禁用的用户
SELECT 
    name AS username,
    fullname AS full_name,
    disabled,
    modifydate AS disabled_date
FROM wtuser
WHERE disabled = 1;

-- 查询管理员用户
SELECT 
    name AS username,
    fullname AS full_name,
    email
FROM wtuser
WHERE adminflag = 1;

-- 查询 LDAP 来源的用户
SELECT 
    name AS username,
    fullname AS full_name,
    email,
    ldapdn AS ldap_dn,
    domain
FROM wtuser
WHERE ldapdn IS NOT NULL;

-- 按用户名模糊搜索
SELECT 
    name AS username,
    fullname AS full_name,
    email
FROM wtuser
WHERE name LIKE '%zhang%' OR fullname LIKE '%张%';

-- 统计各状态用户数量
SELECT 
    SUM(CASE WHEN disabled = 0 AND adminflag = 0 THEN 1 ELSE 0 END) AS normal_users,
    SUM(CASE WHEN disabled = 0 AND adminflag = 1 THEN 1 ELSE 0 END) AS admin_users,
    SUM(CASE WHEN disabled = 1 THEN 1 ELSE 0 END) AS disabled_users,
    SUM(CASE WHEN ldapdn IS NOT NULL THEN 1 ELSE 0 END) AS ldap_users,
    COUNT(*) AS total_users
FROM wtuser;
```

### 8.2 组查询

```sql
-- 查询所有组
SELECT 
    ida3a8 AS id,
    name,
    description,
    creationdate AS created_on,
    modifydate AS modified_on,
    isorg AS is_org_group
FROM wtgroup
ORDER BY name;

-- 查询容器级组（产品/项目/库下的组）
SELECT 
    g.name AS group_name,
    g.description,
    c.name AS container_name,
    c.containerType AS container_type
FROM wtgroup g
JOIN container c ON g.orgid = c.ida3a8
ORDER BY c.name, g.name;
```

### 8.3 组成员查询

```sql
-- 查询指定组（Engineering）的所有直接成员
SELECT 
    g.name AS group_name,
    u.name AS user_name,
    u.fullname AS user_fullname,
    u.email AS user_email
FROM wtgroup g
JOIN groupmembers gm ON g.ida3a8 = gm.groupid
JOIN wtuser u ON gm.memberid = u.ida3a8
WHERE g.name = 'Engineering'
ORDER BY u.name;

-- 查询组及其嵌套子组的所有成员
WITH RECURSIVE group_hierarchy AS (
    -- 起始组
    SELECT ida3a8, name, 0 AS level
    FROM wtgroup
    WHERE name = 'All'
    
    UNION ALL
    
    -- 子组（如果有嵌套组）
    SELECT g.ida3a8, g.name, gh.level + 1
    FROM wtgroup g
    JOIN groupmembers gm ON g.ida3a8 = gm.memberid
    JOIN group_hierarchy gh ON gm.groupid = gh.ida3a8
)
SELECT DISTINCT u.name AS user_name, u.fullname AS user_fullname
FROM group_hierarchy gh
JOIN groupmembers gm ON gh.ida3a8 = gm.groupid
JOIN wtuser u ON gm.memberid = u.ida3a8
ORDER BY u.name;

-- 查询用户所属的所有组（含嵌套组）
SELECT 
    u.name AS user_name,
    g.name AS group_name,
    g.description AS group_description
FROM wtuser u
JOIN groupmembers gm ON u.ida3a8 = gm.memberid
JOIN wtgroup g ON gm.groupid = g.ida3a8
WHERE u.name = 'zhangsan'
ORDER BY g.name;

-- 查询没有成员的空组
SELECT 
    g.name AS group_name,
    g.description
FROM wtgroup g
LEFT JOIN groupmembers gm ON g.ida3a8 = gm.groupid
WHERE gm.memberid IS NULL
ORDER BY g.name;

-- 统计每个组的成员数
SELECT 
    g.name AS group_name,
    COUNT(gm.memberid) AS member_count
FROM wtgroup g
LEFT JOIN groupmembers gm ON g.ida3a8 = gm.groupid
GROUP BY g.name
ORDER BY member_count DESC;
```

### 8.4 角色与权限查询

```sql
-- 查询用户所拥有的角色
SELECT 
    u.name AS user_name,
    r.name AS role_name,
    r.displayname AS role_display,
    c.name AS container_name
FROM wtuser u
JOIN roleprincipal rp ON u.ida3a8 = rp.principal
JOIN role r ON rp.role = r.ida3a8
LEFT JOIN container c ON rp.container = c.ida3a8
WHERE u.name = 'zhangsan'
ORDER BY r.name;

-- 查询所有内置角色定义
SELECT 
    ida3a8 AS id,
    name AS role_name,
    displayname AS role_display,
    description,
    isAdmin AS is_admin_role,
    isSystem AS is_system_role
FROM role
ORDER BY name;

-- 查询指定角色下的所有用户
SELECT DISTINCT
    r.name AS role_name,
    u.name AS user_name,
    u.fullname AS user_fullname
FROM role r
JOIN roleprincipal rp ON r.ida3a8 = rp.role
JOIN wtuser u ON rp.principal = u.ida3a8
WHERE r.name = 'Engineer'
ORDER BY u.name;

-- 查询访问控制策略
SELECT 
    p.ida3a8 AS policy_id,
    p.name AS policy_name,
    p.description,
    p.priority
FROM policy p
ORDER BY p.priority DESC;
```

### 8.5 权限排查

```sql
-- 排查用户对某类对象的权限
-- 1. 先查用户的角色
SELECT r.name AS role_name
FROM wtuser u
JOIN roleprincipal rp ON u.ida3a8 = rp.principal
JOIN role r ON rp.role = r.ida3a8
WHERE u.name = 'zhangsan';

-- 2. 查找角色关联的策略
-- （需要根据实际数据库结构调整）

-- 3. 直接查看用户的策略
SELECT 
    u.name AS user_name,
    p.name AS policy_name,
    p.description
FROM wtuser u
JOIN policy p ON p.ida3a8 IN (
    -- 简化示例，实际需根据策略参与者关系调整
    SELECT rp.policy FROM roleprincipal rp WHERE rp.principal = u.ida3a8
)
WHERE u.name = 'zhangsan';
```

---

## 9. knowagent 相关工具

### 9.1 windchill_query_users

**功能**：查询 Windchill 用户列表，支持搜索和分页。

**调用方式**（在 knowagent 聊天中输入）：

```
查询所有用户
搜索用户 zhangsan
查询最近创建的用户
查询管理员用户列表
查询已禁用的用户
```

**底层实现**：

```python
# 内部调用 Windchill OData API
# GET /v3/PrincipalMgmt/Users?$top=20&$select=Name,FullName,Email

def windchill_query_users(search: str = "", limit: int = 20, skip: int = 0):
    """查询 Windchill 用户列表。
    
    Args:
        search: 按用户名或全名搜索
        limit: 返回条数上限
        skip: 分页偏移量
    """
    client = create_client_from_settings()
    try:
        params = [f"$top={limit}", f"$skip={skip}", "$select=Name,FullName,Email"]
        if search:
            params.append(f"$filter=contains(Name,'{search}') or contains(FullName,'{search}')")
        params.append("$orderby=CreatedOn desc")
        
        data = client._get(f"{client.base_url}/v3/PrincipalMgmt/Users?{'&'.join(params)}")
        return data.get("value", [])
    finally:
        client.close()
```

**使用示例**：

```
用户: 查询最近创建的 10 个用户
系统: 
| 用户名 | 全名 | 邮箱 | 创建时间 |
|--------|------|------|---------|
| lisi | 李四 | lisi@company.com | 2026-06-24 |
| zhangsan | 张三 | zhangsan@company.com | 2026-06-20 |
| wangwu | 王五 | wangwu@company.com | 2026-06-18 |
```

### 9.2 windchill_query_groups

**功能**：查询 Windchill 用户组列表，支持搜索。

**调用方式**（在 knowagent 聊天中输入）：

```
查询所有用户组
搜索组 Engineering
查看 Engineering 组的成员
```

**底层实现**：

```python
# 内部调用 Windchill OData API
# GET /v3/PrincipalMgmt/Groups?$top=20&$select=Name,Description

def windchill_query_groups(search: str = "", limit: int = 20, skip: int = 0):
    """查询 Windchill 用户组列表。
    
    Args:
        search: 按组名搜索
        limit: 返回条数上限
        skip: 分页偏移量
    """
    client = create_client_from_settings()
    try:
        params = [f"$top={limit}", f"$skip={skip}", "$select=Name,Description"]
        if search:
            params.append(f"$filter=contains(Name,'{search}')")
        params.append("$orderby=Name")
        
        data = client._get(f"{client.base_url}/v3/PrincipalMgmt/Groups?{'&'.join(params)}")
        return data.get("value", [])
    finally:
        client.close()
```

### 9.3 其他相关工具

| 工具名称 | 功能 | 对话示例 |
|---------|------|---------|
| `windchill_server_status` | 查看 Windchill 服务器状态 | "检查 Windchill 服务器状态" |
| `windchill_ldap_sync` | 执行 LDAP 用户同步 | "执行 LDAP 同步" |
| `windchill_ldap_status` | 查看 LDAP 配置状态 | "查看 LDAP 配置状态" |
| `windchill_database_query` | 执行数据库查询 | "查询用户列表" |
| `windchill_odata_query` | 执行 OData API 查询 | "通过 OData 查询用户" |
| `windchill_reassign_workitem` | 转派工作流任务 | "将 zhangsan 的工作流任务转派给 lisi" |

### 9.4 knowagent 工作流示例

**场景**：新员工入职，需要创建 Windchill 账号并分配权限。

```
用户: 新员工王五入职，请创建 Windchill 账号并加入 Engineering 组

系统: （执行以下步骤）

  步骤 1/3: 正在查询用户名是否可用
  → 用户名 wangwu 可用

  步骤 2/3: 正在创建用户
  → 通过 Windchill OData API CreateUsers
  → 创建成功
  
  步骤 3/3: 正在将用户加入 Engineering 组
  → 通过 Windchill OData API AddGroupMembers
  → 添加成功

  操作完成：
  - 用户: wangwu (王五)
  - 邮箱: wangwu@company.com
  - 所属组: Engineering
  - 初始密码: Temp@123456（请用户首次登录后修改）
```

---

## 10. 附录

### 10.1 关键属性表

#### wtuser 表关键字段

| 字段名 | 类型 | 说明 | 备注 |
|--------|------|------|------|
| `ida3a8` | VARCHAR(50) | 内部唯一标识 | 系统自动生成 |
| `name` | VARCHAR(200) | 用户名 | 不可修改 |
| `fullName` | VARCHAR(200) | 全名 | 可修改 |
| `email` | VARCHAR(200) | 电子邮件 | 可修改 |
| `password` | VARCHAR(200) | 密码哈希 | 不可读 |
| `telephone` | VARCHAR(100) | 电话号码 | 可修改 |
| `adminFlag` | INTEGER(1) | 管理员标记 | 1=管理员，0=普通用户 |
| `disabled` | INTEGER(1) | 禁用标记 | 1=禁用，0=启用 |
| `ldapDN` | VARCHAR(500) | LDAP 区分名 | 非空表示 LDAP 来源 |
| `domain` | VARCHAR(200) | 域 | 认证域 |
| `creationDate` | TIMESTAMP | 创建时间 | 自动 |
| `modifyDate` | TIMESTAMP | 最后修改时间 | 自动 |
| `lastLogin` | TIMESTAMP | 最后登录时间 | 自动 |
| `isDeleted` | INTEGER(1) | 删除标记 | 1=标记删除 |

#### wtgroup 表关键字段

| 字段名 | 类型 | 说明 | 备注 |
|--------|------|------|------|
| `ida3a8` | VARCHAR(50) | 内部唯一标识 | 系统自动生成 |
| `name` | VARCHAR(200) | 组名 | 全局唯一 |
| `description` | VARCHAR(2000) | 描述 | 可修改 |
| `isOrg` | INTEGER(1) | 是否为组织组 | 0=参与者组，1=组织组 |
| `orgId` | VARCHAR(50) | 所属组织/容器 ID | 引用 container 表 |
| `creationDate` | TIMESTAMP | 创建时间 | 自动 |
| `modifyDate` | TIMESTAMP | 最后修改时间 | 自动 |

#### groupmembers 表关键字段

| 字段名 | 类型 | 说明 |
|--------|------|------|
| `ida3a8` | VARCHAR(50) | 内部唯一标识 |
| `groupId` | VARCHAR(50) | 组 ID（引用 wtgroup.ida3a8） |
| `memberId` | VARCHAR(50) | 成员 ID（引用 wtuser.ida3a8 或 wtgroup.ida3a8） |
| `memberType` | INTEGER | 成员类型（0=用户，1=组） |
| `creationDate` | TIMESTAMP | 添加时间 |

#### role 表关键字段

| 字段名 | 类型 | 说明 | 备注 |
|--------|------|------|------|
| `ida3a8` | VARCHAR(50) | 内部唯一标识 | 系统自动生成 |
| `name` | VARCHAR(200) | 角色内部名称 | 如 `Engineer` |
| `displayName` | VARCHAR(200) | 角色显示名称 | 如 `工程师` |
| `description` | VARCHAR(2000) | 描述 | 可修改 |
| `isAdmin` | INTEGER(1) | 是否为管理员角色 | 0=否，1=是 |
| `isSystem` | INTEGER(1) | 是否为系统内置角色 | 0=自定义，1=系统预定义 |

### 10.2 权限继承规则

#### 规则 1：权限累加

```
用户 A 有角色: Engineer + Viewer
Engineer 权限: Read, Modify, Download
Viewer 权限:    Read, Download

用户 A 最终权限: Read, Modify, Download
（权限取并集，累加而非覆盖）
```

#### 规则 2：拒绝优先

```
用户 A 属于组 Engineering
Engineering 组策略: Modify = Allow
用户 A 的个人策略:  Modify = Deny

用户 A 最终权限: Modify = Deny
（Deny 优先于 Allow）
```

#### 规则 3：对象级 > 容器级 > 类型级

```
产品 ABC 的默认策略: Read = Allow, Modify = Deny
物料 M-001 的对象级权限: Modify = Allow（明确授予 Engineering 组）

Engineering 组的用户在物料 M-001 上: Modify = Allow
（对象级权限覆盖容器级默认策略）
```

#### 规则 4：最精确匹配优先

```
策略 P1: 允许 Engineer 角色修改 INWORK 状态的物料
策略 P2: 允许 Engineer 角色修改所有状态的物料

物料状态为 INWORK → 两条策略都匹配 → P1 和 P2 的并集
物料状态为 RELEASED → 仅 P2 匹配 → 使用 P2
```

#### 规则 5：安全标签叠加

```
用户有访问密级: Confidential 及以下
物料 security_classification = Secret

用户无法访问该物料（安全标签过滤优先于常规权限）
```

#### 规则 6：组成员关系递归

```
Engineering 组包含 MechDesign 组
MechDesign 组包含 userA

→ userA 被视为 Engineering 和 MechDesign 的成员
→ userA 同时获得两个组的权限
```

### 10.3 用户生命周期操作速查表

| 阶段 | 操作 | Web UI 位置 | 对应 OData API |
|------|------|-------------|---------------|
| 入职 | 创建用户 | 参与者管理 → 用户 → 新建 | `CreateUsers` |
| 入职 | 分配组 | 组详情 → 添加成员 | `AddGroupMembers` |
| 入职 | 分配角色 | 用户详情 → 角色 → 添加 | `UpdateUsers` |
| 转岗 | 修改组 | 组详情 → 移除/添加 | `RemoveGroupMembers` / `AddGroupMembers` |
| 转岗 | 修改角色 | 用户详情 → 角色 | `UpdateUsers` |
| 转岗 | 修改属性 | 用户编辑 | `UpdateUsers` |
| 请假 | 禁用用户 | 用户 → 操作 → 禁用 | `UpdateUsers(Disabled=true)` |
| 销假 | 启用用户 | 用户 → 操作 → 启用 | `UpdateUsers(Disabled=false)` |
| 离职 | 转派任务 | 工作流管理 | `ReassignWorkItems` |
| 离职 | 撤销检出 | 检出管理 | `UndoCheckOutParts` |
| 离职 | 禁用账号 | 用户 → 操作 → 禁用 | `UpdateUsers(Disabled=true)` |
| 归档 | 标记删除 | 用户 → 操作 → 删除 | API 暂不支持 |

---

> **版本说明**：本文档覆盖 Windchill 用户与组管理的标准操作流程，适用于 Windchill 11.x/12.x。实际操作请以贵司 Windchill 版本和定制的业务规则为准。
>
> **参考文档**：
> - [Windchill AD 集成配置指南](./Windchill-AD集成配置指南.md)
> - [Windchill 类型属性配置 SOP](./Windchill-类型属性配置SOP.md)
> - [Windchill 创建物料操作手册](./Windchill-创建物料操作手册.md)
> - [Windchill BOM 搭建指南](./Windchill-BOM搭建指南.md)
