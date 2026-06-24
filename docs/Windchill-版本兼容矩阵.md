# Windchill 版本兼容矩阵

> 文档编号: PISX-SOP-SYS-030
> 版本: A1
> 用途: Windchill 各版本与操作系统、数据库、Java、浏览器、CAD、WRS 的兼容性对照表

---

## 一、Windchill 版本与操作系统

| Windchill 版本 | Windows Server 2016 | Windows Server 2019 | Windows Server 2022 | Red Hat Enterprise Linux 7.x | RHEL 8.x | RHEL 9.x |
|:---------------|:-------------------:|:-------------------:|:-------------------:|:----------------------------:|:---------:|:---------:|
| 10.1 M030 | ✅ | ❌ | ❌ | ✅ | ❌ | ❌ |
| 11.0 M020 | ✅ | ✅ | ❌ | ✅ 7.6+ | ❌ | ❌ |
| 11.0 M030 | ✅ | ✅ | ❌ | ✅ 7.6+ | ❌ | ❌ |
| 12.0 M020 | ✅ | ✅ | ❌ | ✅ 7.7+ | ❌ | ❌ |
| 12.1 M020 | ✅ | ✅ | ❌ | ✅ 7.8+ | ❌ | ❌ |
| 12.1 M030 | ✅ | ✅ | ❌ | ✅ 7.9+ | ❌ | ❌ |
| 13.0 M020 | ❌ | ✅ | ✅ | ❌ | ✅ 8.4+ | ❌ |
| 13.1 M020 | ❌ | ✅ | ✅ | ❌ | ✅ 8.6+ | ✅ 9.0+ |

> ⚠️ Linux 上 Windchill 需在 Red Hat Enterprise Linux 上运行，CentOS 仅可用于测试环境。

---

## 二、Java 版本要求

| Windchill 版本 | Java SE 8 (1.8) | Java SE 11 (OpenJDK) | Java SE 17 |
|:---------------|:---------------:|:--------------------:|:----------:|
| 10.1 M030 | ✅ 1.8.0_152+ | ❌ | ❌ |
| 11.0 M020 | ✅ 1.8.0_191+ | ❌ | ❌ |
| 11.0 M030 | ✅ 1.8.0_201+ | ❌ | ❌ |
| 12.0 M020 | ✅ 1.8.0_231+ | ❌ | ❌ |
| 12.1 M020 | ✅ 1.8.0_251+ | ⚠️ 实验性 | ❌ |
| 12.1 M030 | ✅ 1.8.0_261+ | ✅ 11.0.7+ | ❌ |
| 13.0 M020 | ❌ | ✅ 11.0.12+ | ❌ |
| 13.1 M020 | ❌ | ✅ 11.0.16+ | ⚠️ 实验性 |

> **供应商**: Windchill 11.x 及以下使用 Oracle JDK；12.x+ 推荐 Amazon Corretto JDK 11 或 Oracle JDK 11。
> - JDK 8 下载: `JAVA_HOME%/jre/lib/security/cacerts`
> - JDK 11+ 下载: `JAVA_HOME%/lib/security/cacerts`

---

## 三、数据库支持

### Oracle Database

| Windchill 版本 | Oracle 12c R2 (12.2) | Oracle 18c | Oracle 19c | Oracle 21c |
|:---------------|:--------------------:|:----------:|:----------:|:----------:|
| 10.1 M030 | ✅ 12.1.0.2 | ❌ | ❌ | ❌ |
| 11.0 M020 | ✅ 12.2.0.1 | ❌ | ❌ | ❌ |
| 11.0 M030 | ✅ 12.2.0.1 | ❌ | ❌ | ❌ |
| 12.0 M020 | ❌ | ✅ 18.3+ | ❌ | ❌ |
| 12.1 M020 | ❌ | ❌ | ✅ 19.3+ | ❌ |
| 12.1 M030 | ❌ | ❌ | ✅ 19.8+ | ❌ |
| 13.0 M020 | ❌ | ❌ | ✅ 19.11+ | ❌ |
| 13.1 M020 | ❌ | ❌ | ✅ 19.15+ | ❌ |

### SQL Server（仅限 Windows）

| Windchill 版本 | SQL Server 2016 | SQL Server 2017 | SQL Server 2019 | SQL Server 2022 |
|:---------------|:---------------:|:---------------:|:---------------:|:---------------:|
| 11.0 M030 | ✅ | ✅ | ❌ | ❌ |
| 12.0 M020 | ✅ | ✅ | ❌ | ❌ |
| 12.1 M030 | ❌ | ✅ | ✅ | ❌ |
| 13.0 M020 | ❌ | ❌ | ✅ | ❌ |
| 13.1 M020 | ❌ | ❌ | ✅ | ⚠️ 实验性 |

> **重要**: Windchill 不支持 **Oracle XE**（Express Edition）。PostgreSQL 仅在 Windchill 11.0 M030 及以下版本的 **测试环境** 中可用，生产环境仅支持 Oracle 和 SQL Server。

---

## 四、WRS（Windchill REST Services）版本兼容性

| WRS 版本 | Windchill 10.1 | Windchill 11.0 | Windchill 12.0 | Windchill 12.1 | Windchill 13.0 | Windchill 13.1 |
|:---------|:--------------:|:--------------:|:--------------:|:--------------:|:--------------:|:--------------:|
| 1.x | ✅ | ❌ | ❌ | ❌ | ❌ | ❌ |
| 2.0 | ❌ | ✅ | ✅ | ✅ | ❌ | ❌ |
| 2.5.0 | ❌ | ❌ | ✅ | ✅ | ❌ | ❌ |
| 2.5.1 | ❌ | ❌ | ✅ | ✅ | ✅ | ❌ |
| 2.5.2 | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ |
| 2.6.0 | ❌ | ❌ | ❌ | ❌ | ✅ | ✅ |

### WRS 版本特性对照

| 特性 | WRS 1.x | WRS 2.0 | WRS 2.5.0 | WRS 2.5.1 | WRS 2.5.2 | WRS 2.6.0 |
|:-----|:-------:|:-------:|:---------:|:---------:|:---------:|:---------:|
| Parts API (v3) | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Documents API (v6) | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ |
| CAD Documents API (v4) | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Change Management (v1) | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Workflow (v1) | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ |
| Classification (v4) | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ |
| Event Management (v1) | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ |
| View Management | ❌ | ❌ | ❌ | ❌ | ✅ | ✅ |
| 分页支持 | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ |
| $expand 改进 | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ |
| Olingo 4.9.0+ | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ |

### WRS 关键 SPR 修复

| SPR | 问题 | 修复版本 |
|:----|:-----|:---------|
| 14324775 | `includeHiddenFilter` 不生效 | WRS 2.5.1 |
| 14500760 | MadeFromLink `$count=false` 返回 400 | WRS 2.5.1 |
| 14552377 | 别名属性返回错误 | WRS 2.5.1 |
| 14535333 | GetPartStructure 展开空替换件 | WRS 2.5.1 |
| 14939788 | 双下游分支 Parts 查询失败 | WRS 2.5.1 |
| 15061941 | 参数别名 NPE | WRS 2.5.1 |
| 15106325 | Uses 导航不返回子件属性 | WRS 2.5.1 |
| 15229992 | Word 上传损坏 | WRS 2.5.1 |
| 15380532 | IBA 值不复制 | WRS 2.5.1 |

---

## 五、浏览器支持

| 浏览器 | Windchill 11.x | Windchill 12.x | Windchill 13.x |
|:-------|:--------------:|:--------------:|:--------------:|
| Google Chrome（最新版 + 前 2 版）| ✅ | ✅ | ✅ |
| Microsoft Edge（Chromium 版）| ✅ | ✅ | ✅ |
| Mozilla Firefox（最新版 + 前 2 版）| ✅ | ✅ | ✅ |
| Safari（macOS 最新版）| ⚠️ 有限支持 | ✅ | ✅ |
| Internet Explorer 11 | ✅ | ❌ 12.1+ 已弃用 | ❌ |

> Windchill 12.1.2.0+ 和 13.x 完全移除了对 IE 11 的支持。

---

## 六、CAD 集成版本兼容

### Creo Parametric

| Creo 版本 | Windchill 10.1 | Windchill 11.0 | Windchill 12.0 | Windchill 12.1 | Windchill 13.0 |
|:----------|:--------------:|:--------------:|:--------------:|:--------------:|:--------------:|
| Creo 4.0 | ✅ | ✅ | ❌ | ❌ | ❌ |
| Creo 5.0 | ✅ | ✅ | ✅ | ❌ | ❌ |
| Creo 6.0 | ❌ | ✅ | ✅ | ✅ | ❌ |
| Creo 7.0 | ❌ | ⚠️ | ✅ | ✅ | ✅ |
| Creo 8.0 | ❌ | ❌ | ✅ | ✅ | ✅ |
| Creo 9.0 | ❌ | ❌ | ✅ | ✅ | ✅ |
| Creo 10.0 | ❌ | ❌ | ❌ | ✅ | ✅ |
| Creo 11.0 | ❌ | ❌ | ❌ | ❌ | ✅ |

### SolidWorks

| SolidWorks 版本 | Windchill 11.0 | Windchill 12.0 | Windchill 12.1 | Windchill 13.0 |
|:----------------|:--------------:|:--------------:|:--------------:|:--------------:|
| SolidWorks 2018 | ✅ | ✅ | ❌ | ❌ |
| SolidWorks 2019 | ✅ | ✅ | ✅ | ❌ |
| SolidWorks 2020 | ✅ | ✅ | ✅ | ✅ |
| SolidWorks 2021 | ✅ | ✅ | ✅ | ✅ |
| SolidWorks 2022 | ❌ | ❌ | ✅ | ✅ |
| SolidWorks 2023 | ❌ | ❌ | ⚠️ | ✅ |

### AutoCAD

| AutoCAD 版本 | Windchill 11.0 | Windchill 12.0 | Windchill 12.1 | Windchill 13.0 |
|:-------------|:--------------:|:--------------:|:--------------:|:--------------:|
| AutoCAD 2018 | ✅ | ✅ | ❌ | ❌ |
| AutoCAD 2019 | ✅ | ✅ | ✅ | ❌ |
| AutoCAD 2020 | ✅ | ✅ | ✅ | ✅ |
| AutoCAD 2021 | ✅ | ✅ | ✅ | ✅ |
| AutoCAD 2022 | ❌ | ⚠️ | ✅ | ✅ |
| AutoCAD 2023 | ❌ | ❌ | ⚠️ | ✅ |

### 对应 WWGM 适配器版本

| Windchill 版本 | WWGM 适配器最低版本 |
|:---------------|:-------------------|
| 10.1 | WWGM 10.1 M030+ |
| 11.0 | WWGM 11.0 M020+ |
| 12.0 | WWGM 12.0 M020+ |
| 12.1 | WWGM 12.1 M020+ |
| 13.0 | WWGM 13.0 M020+ |

---

## 七、Solr 版本兼容

| Windchill 版本 | Solr 版本 | 部署方式 |
|:---------------|:---------|:---------|
| 10.1 M030 | Solr 5.x | 内置 |
| 11.0 M020 | Solr 6.x | 内置 |
| 11.0 M030 | Solr 6.x | 内置 |
| 12.0 M020 | Solr 7.x | 内置或独立 |
| 12.1 M020 | Solr 7.x | 内置或独立 |
| 12.1 M030 | Solr 8.x | 内置或独立 |
| 13.0 M020 | Solr 8.x | 独立部署 |
| 13.1 M020 | Solr 9.x | 独立部署 |

> **提示**: Windchill 13.x 不再内置 Solr 服务器，需独立部署。

---

## 八、许可证兼容

| 许可证类型 | 说明 |
|:-----------|:------|
| **Named User License** | 每个指定用户占用一个许可，24 小时释放 |
| **Concurrent/Floating License** | 在线用户竞争使用许可池，登出释放 |
| **Windchill+ License** | 基于订阅的新许可模式，包含 SaaS 组件 |
| **Trial License** | 90 天试用许可，功能无限制 |

### FlexNet 版本要求

| Windchill 版本 | FlexNet Publisher 版本 |
|:---------------|:----------------------|
| 11.x | FlexNet 11.14+ |
| 12.x | FlexNet 11.16+ |
| 13.x | FlexNet 11.18+ |

---

## 九、虚拟机与容器支持

| 平台 | 说明 |
|:-----|:------|
| **VMware vSphere** | ✅ 官方支持，需遵循 PTC 虚拟化最佳实践 |
| **Microsoft Hyper-V** | ✅ 官方支持 |
| **Docker** | ⚠️ Windchill MethodServer 可在容器中运行，但 PTC 未正式认证 |
| **Kubernetes** | ❌ PTC 未正式认证，Windchill 13.x 开始探索容器化部署 |
| **AWS EC2** | ✅ 官方支持（需 PTC Cloud 认证）|
| **Azure VM** | ✅ 官方支持 |

---

## 十、升级路径

### 支持的升级路径

```
10.1 M030 ─→ 11.0 M020 ─→ 11.0 M030
                │
                ↓
            12.0 M020 ─→ 12.1 M020 ─→ 12.1 M030
                                        │
                                        ↓
                                    13.0 M020 ─→ 13.1 M020
```

### 跨越升级要求

| 起始版本 | 目标版本 | 方式 |
|:---------|:---------|:-----|
| 10.1 → 12.x | 12.0/12.1 | 必须经 11.0 中间版本升级 |
| 10.1 → 13.x | 13.0/13.1 | 必须经 11.0 → 12.x 逐步升级 |
| 11.0 → 13.x | 13.0/13.1 | 必须经 12.x 中间版本升级 |
| 12.0 → 13.x | 13.0/13.1 | 可直接升级 |
| 12.1 → 13.x | 13.0/13.1 | 可直接升级 |

### 升级前检查清单

- [ ] 确认当前版本和补丁级别：`windchill version`
- [ ] 检查目标版本的 PSI 安装包是否存在
- [ ] 确认 Java 版本是否符合目标版本要求
- [ ] 确认数据库版本是否符合目标版本要求
- [ ] 备份数据库：`expdp ... schemas=WNC12`
- [ ] 备份配置：`xconfmanager -d <关键属性>`
- [ ] 检查自定义代码兼容性
- [ ] 检查第三方集成兼容性（ERP、ESI 等）

---

## 附录 A：PSI 安装包对照

| 安装包编号 | 内容 |
|:-----------|:------|
| MED-61225-CD-110 | Windchill 11.0 M030 |
| MED-61300-CD-120 | Windchill 12.0 M020 |
| MED-61350-CD-121 | Windchill 12.1 M020 |
| MED-61403-CD-121 | Windchill REST Services 2.5 |
| MED-61450-CD-130 | Windchill 13.0 M020 |
| MED-61500-CD-131 | Windchill 13.1 M020 |

---

## 附录 B：参考文档

- PTC Software Matrices (官方维护，需 PTC 登录):
  https://support.ptc.com/apps/compmatrix/
- PTC Windchill Release Notes（各版本附带）
- PTC Windchill Installation Guide（各版本附带）
- [Windchill 克隆系统 SOP](./Windchill-克隆系统SOP.md)
- [Windchill 升级迁移指南](./Windchill-升级迁移指南.md)
- [WRS 安装说明](./WRS安装说明.md)

---

## 修订记录

| 版本 | 日期 | 修订人 | 变更说明 |
|:-----|:-----|:-------|:---------|
| A1 | 2026-06-24 | knowagent | 初始版本：操作系统、Java、数据库、WRS、浏览器、CAD、Solr、许可证兼容矩阵 |
