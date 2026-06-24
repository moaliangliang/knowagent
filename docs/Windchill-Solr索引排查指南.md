# Windchill Solr 索引排查指南

| 项目 | 内容 |
|------|------|
| **文档编号** | PISX-SOP-SYS-XXX |
| **分类** | 搜索 |
| **版本** | V1.0 |
| **适用范围** | Windchill 系统管理员 |
| **前置条件** | MethodServer 管理员账户、Solr 服务器 Shell 访问权限、Windchill shell 环境 |

---

## 1. 概述

### 1.1 用途

Solr 是 Windchill 全文搜索引擎的基础组件，负责构建和维护搜索索引。本 SOP 提供 Solr 索引相关故障的系统化排查方法，涵盖连接异常、索引损坏、搜索无结果、索引构建失败等常见场景。

### 1.2 适用场景

- 用户反馈搜索无结果或结果不完整
- Solr 服务无法启动或频繁宕机
- MethodServer 日志出现 Solr 连接错误
- 索引构建（Rebuild）过程中断或失败
- 搜索性能严重下降（响应慢）
- 索引数据不一致（部分数据可搜、部分不可搜）

### 1.3 架构说明

```
┌─────────────────────────────────────────────────────────────────┐
│                    Windchill MethodServer                       │
│  ┌─────────────┐   ┌──────────────────┐   ┌──────────────────┐  │
│  │ 应用操作     │   │ IndexQueue       │   │ IndexProcessor   │  │
│  │ (检入/修改/   │──>│ Processor        │──>│ (发送索引请求)   │  │
│  │  删除/检出)  │   │ (收集事件入队)    │   │ ┌────────────┐  │  │
│  └─────────────┘   └──────────────────┘   │ │SolrJ Client│  │  │
│                                            │ └────────────┘  │  │
│  ┌──────────────────────────────────────┐  └──────────────────┘  │
│  │ SolrIndexRebuild (全量重建)          │                         │
│  │ 从 DB 读取所有对象 → 批量发送至 Solr │                         │
│  └──────────────────────────────────────┘                         │
└─────────────────────────┬─────────────────────────────────────────┘
                          │ HTTP/HTTPS (SolrJ / REST API)
                          ▼
┌──────────────────────────────────────────────────────────────────┐
│                     Apache Solr Server                           │
│  ┌─────────────┐   ┌──────────────────┐   ┌──────────────────┐   │
│  │  UpdateHandler│  │   QueryHandler   │   │  Index Searcher  │   │
│  │ (索引写入)   │   │   (搜索查询)     │   │  (索引读取)      │   │
│  └──────┬──────┘   └────────┬─────────┘   └────────┬─────────┘   │
│         │                   │                       │             │
│         ▼                   ▼                       ▼             │
│  ┌──────────────────────────────────────────────────────────────┐ │
│  │                   Index (Lucene 索引文件)                     │ │
│  │  ../../../server/solr/windchill/index/                       │ │
│  │   ├── _0.fdt, _0.fdx, _0.fnm ... (段文件)                   │ │
│  │   ├── segments_1  (段元数据)                                  │ │
│  │   └── write.lock (写锁)                                      │ │
│  └──────────────────────────────────────────────────────────────┘ │
│  ┌──────────────────────────────────────────────────────────────┐ │
│  │                   Schema 配置                                 │ │
│  │   managed-schema 或 schema.xml (字段类型、分词器定义)        │ │
│  │   solrconfig.xml (autoCommit、merge、cache 策略)             │ │
│  └──────────────────────────────────────────────────────────────┘ │
└──────────────────────────────────────────────────────────────────┘

索引构建流程（增量）:
  用户操作 → MethodServer 收集事件 → 写入 wtindexcontainer 表
  → IndexQueueProcessor 轮询 → 调用 SolrJ Client → HTTP POST 至 Solr
  → Solr UpdateHandler 解析文档 → 写入 Lucene 索引 → commit 持久化

索引构建流程（全量重建）:
  windchill wt.index.SolrIndexRebuild -d
  → MethodServer 从数据库读取所有待索引对象（分页）
  → 批量构建 SolrInputDocument → SolrJ 发送至 Solr
  → Solr UpdateHandler 逐批写入 → 最终 commit → 完成
```

### 1.4 相关日志文件

| 日志文件 | 路径 | 用途 |
|----------|------|------|
| MethodServer 日志 | `$WTLOG/MethodServer.log` | 索引更新、Solr 连接错误 |
| Solr 日志 | `$SOLR_HOME/server/logs/solr.log` | Solr 服务自身运行状态 |
| Solr GC 日志 | `$SOLR_HOME/server/logs/solr_gc.log` | 内存溢出、GC 耗时异常 |

---

## 2. 前置检查

### 2.1 确认 Solr 服务状态

```bash
# 方式一：通过 ps 确认进程
ps -ef | grep java | grep solr

# 方式二：通过 Solr 控制脚本
solr status

# 方式三：直接访问 Solr Admin（浏览器或 curl）
curl -s -o /dev/null -w "%{http_code}" http://localhost:8983/solr/
# 期望返回 200
```

### 2.2 确认 Windchill Solr 配置

```bash
# 查看 Solr 服务器地址配置
windchill shell -c "System.getenv()" | grep wt.solr.server.url

# 查看 Solr core 名称
windchill shell -c "System.getenv()" | grep wt.solr.coreName
```

配置示例：
```properties
wt.solr.server.url=http://localhost:8983/solr
wt.solr.coreName=windchill
```

### 2.3 确认 Solr Core 状态

```bash
# 通过 Solr API 获取 core 状态
curl -s "http://localhost:8983/solr/admin/cores?action=STATUS&core=windchill" | python3 -m json.tool
```

关键字段：
- `index.numDocs` — 索引中的文档数
- `index.size` — 索引文件大小
- `index.version` — 索引版本号
- `startTime` — Solr core 启动时间

---

## 3. Solr 连接失败

### 3.1 现象

- MethodServer 日志频繁出现 `Connection refused` 或 `ConnectException`
- 搜索功能完全不可用
- Solr Admin 页面无法打开

### 3.2 排查步骤

**步骤 1：确认 Solr 进程是否运行**

```bash
ps -ef | grep solr
```

若进程不存在，尝试启动 Solr：

```bash
# 以 solr 用户启动
su - solr -c "cd $SOLR_HOME && bin/solr start"

# 指定端口启动
su - solr -c "cd $SOLR_HOME && bin/solr start -p 8983"
```

**步骤 2：检查端口监听状态**

```bash
ss -tlnp  # [Windows: netstat -an] | grep 8983
# 应显示 LISTEN 状态
```

**步骤 3：验证 MethodServer 配置**

```bash
# 读取 Solr URL 配置
xconfmanager -d wt.solr.server.url -t wt.properties

# 临时测试连接
curl -v http://<solr_host>:<port>/solr/ 2>&1 | grep -E "Connected|refused"
```

**步骤 4：检查防火墙和网络**

```bash
# 在 MethodServer 所在节点测试
telnet <solr_host> <solr_port>   # 手工测试端口连通性
# 或用：
nc -zv <solr_host> <solr_port>
```

**步骤 5：检查 Solr 健康 API**

```bash
# 检查 Solr 是否处于 live 状态
curl -s "http://localhost:8983/solr/admin/info/system?wt=json" | python3 -c "import sys,json; d=json.load(sys.stdin); print('Solr version:', d.get('lucene',{}).get('spec-version','unknown'))"
```

### 3.3 解决方案

| 原因 | 解决方法 |
|------|----------|
| Solr 进程未运行 | `solr start` 或重启服务 |
| 端口被占用 | `lsof -i:8983` 查看占用进程，终止或更换端口 |
| 配置的 URL 错误 | `xconfmanager -s "wt.solr.server.url=http://localhost:8983/solr" -t wt.properties` 修正 |
| 防火墙阻拦 | 检查 iptables/firewalld 规则，开放对应端口 |

---

## 4. 搜索无结果或结果不完整

### 4.1 现象

- 用户在搜索框中输入关键词，返回"未找到匹配结果"
- 部分文档可搜到、部分搜不到
- 新检入的文档在搜索中不可见

### 4.2 排查步骤

**步骤 1：验证索引文档数量**

```bash
# 获取 Solr core 统计信息
curl -s "http://localhost:8983/solr/windchill/admin/mbeans?stats=true&key=searcher&wt=json" | python3 -c "
import sys, json
d = json.load(sys.stdin)
s = d.get('solr-mbeans',[{}])[1].get('searcher',{}).get('stats',{}).get('stats',{})
print('numDocs:', s.get('numDocs','unknown'))
print('maxDoc:',  s.get('maxDoc','unknown'))
print('deletedDocs:', s.get('deletedDocs','unknown'))
"
```

**步骤 2：对比数据库中应索引的对象数量**

```sql
-- 查询 Windchill 数据库中已检入的文档数量（以 wtDocument 为例）
SELECT COUNT(*) FROM wtdocument WHERE state = 'RELEASED';
```

**步骤 3：检查索引是否完整**

```bash
# 使用 Solr 查询 API 直接搜索
curl -s "http://localhost:8983/solr/windchill/select?q=*:*&rows=0&wt=json" | python3 -c "
import sys, json
d = json.load(sys.stdin)
print('Total indexed docs:', d.get('response',{}).get('numFound',0))
"
```

**步骤 4：检查索引更新时间**

```bash
# 查看最近更新的文档
curl -s "http://localhost:8983/solr/windchill/select?q=*:*&rows=5&sort=lastModified+desc&fl=id,name,lastModified&wt=json" | python3 -m json.tool
```

若最新检入的文档不在结果中，说明增量索引未工作。

### 4.3 解决方案

**方案一：增量索引排空**

```bash
# 查看队列中待索引的事件
windchill wt.index.IndexQueueProcessor -printAllQueueItems

# 处理队列（消费积压事件）
windchill wt.index.IndexQueueProcessor -processQueueItems all
```

**方案二：触发全量索引重建**

```bash
# 停止 Solr 自动提交以获得更好的重建性能（可选）
# 执行全量重建
windchill wt.index.SolrIndexRebuild -d

# 重建过程中查看进度
windchill wt.index.SolrIndexRebuild -progress
```

**方案三：重置索引（谨慎使用）**

```bash
# 清空 Solr 索引
curl -s "http://localhost:8983/solr/windchill/update" -H "Content-Type: text/xml" --data-binary '<delete><query>*:*</query></delete>'
curl -s "http://localhost:8983/solr/windchill/update" -H "Content-Type: text/xml" --data-binary '<commit/>'

# 重新构建
windchill wt.index.SolrIndexRebuild -d
```

---

## 5. 索引构建失败

### 5.1 现象

- `SolrIndexRebuild` 命令执行过程中报错退出
- MethodServer 日志出现索引相关的 `Exception` / `Error`
- Solr 日志出现 `OutOfMemoryError` 或 `TooManyOpenFiles`

### 5.2 排查步骤

**步骤 1：查看 MethodServer 日志**

```bash
grep -i "index" "$WTLOG"/MethodServer.log | tail -100
```

**步骤 2：查看 Solr 服务日志**

```bash
# 查看最近 200 行 Solr 日志
tail -200 "$SOLR_HOME"/server/logs/solr.log

# 重点关注：OutOfMemoryError、TooManyOpenFiles、IllegalArgumentException
grep -E "ERROR|FATAL|OutOfMemory|TooManyOpen" "$SOLR_HOME"/server/logs/solr.log
```

**步骤 3：检查 Solr 内存配置**

```bash
# 查看 Solr 启动参数中的 JVM 内存设置
cat "$SOLR_HOME"/bin/solr.in.sh | grep -E "SOLR_JAVA_MEM|-Xms|-Xmx"
```

示例优化配置：
```bash
# solr.in.sh
SOLR_JAVA_MEM="-Xms4g -Xmx8g"
GC_TUNE="-XX:+UseG1GC -XX:MaxGCPauseMillis=200"
```

**步骤 4：检查磁盘空间**

```bash
# 查看 Solr 索引目录磁盘使用
df -h "$SOLR_HOME"

# 查看索引目录大小
du -sh "$SOLR_HOME"/server/solr/windchill/index/
```

### 5.3 常见错误及处理

| 错误信息 | 原因 | 解决 |
|----------|------|------|
| `java.lang.OutOfMemoryError: Java heap space` | Solr 堆内存不足 | 增大 `SOLR_JAVA_MEM` 中的 Xmx 值 |
| `java.io.IOException: Too many open files` | 文件句柄耗尽 | 增大 `ulimit -n`（建议 65536） |
| `java.io.FileNotFoundException (Disk full)` | 磁盘空间不足 | 清理磁盘或扩容 |
| `org.apache.solr.common.SolrException: ERROR: [xxx] ... does not match any field` | Schema 定义不匹配 | 同步 schema.xml / managed-schema |
| `ERROR: Could not complete index rebuild` | 数据库连接超时或读取异常 | 检查数据库连接池和网络稳定性 |

---

## 6. Solr 性能问题排查

### 6.1 现象

- 搜索响应缓慢（超过 5 秒）
- Solr CPU 占用持续 100%
- 索引构建时间长（超过数小时）

### 6.2 排查方法

**检查慢查询：**

```bash
# Solr 支持慢查询日志，在 solrconfig.xml 中配置
# 查看当前活跃请求
curl -s "http://localhost:8983/solr/windchill/admin/mbeans?stats=true&key=QUERYHANDLER&wt=json" | python3 -c "
import sys, json
d = json.load(sys.stdin)
h = d.get('solr-mbeans',[{}])[1].get('QUERYHANDLER',{}) or d.get('solr-mbeans',[{}])[0].get('QUERYHANDLER',{})
for k,v in h.items():
    s = v.get('stats',{})
    print(f'{k}: avgQTime={s.get(\"avgQTime\",\"?\")}ms, avgRequestsPerSec={s.get(\"avgRequestsPerSec\",\"?\")}')
" 2>/dev/null
```

**检查索引段合并：**

```bash
# 查看索引段数量（段过多影响查询性能）
curl -s "http://localhost:8983/solr/windchill/admin/mbeans?stats=true&key=searcher&wt=json" | python3 -c "
import sys, json
d = json.load(sys.stdin)
s = d.get('solr-mbeans',[{}])[1].get('searcher',{}).get('stats',{}).get('stats',{})
print('Segments:', s.get('segments','unknown'))
print('Segment count (cached):', s.get('segmentCount','unknown'))
" 2>/dev/null
```

**检查 JVM GC 情况：**

```bash
# 查看 Solr GC 日志
grep -E "GC pause|Full GC" "$SOLR_HOME"/server/logs/solr_gc.log | tail -20
```

### 6.3 优化建议

| 优化项 | 操作 |
|--------|------|
| 增加 JVM 堆内存 | 修改 `solr.in.sh` 中 `SOLR_JAVA_MEM` |
| 合并索引段 | `curl "http://localhost:8983/solr/windchill/update?optimize=true&maxSegments=1&waitFlush=true"` |
| 调整自动提交间隔 | 在 `solrconfig.xml` 中调大 `autoCommit maxDocs` 值 |
| 硬件提升 | 使用 SSD 存储索引目录、增加内存 |

---

## 7. 数据库排查命令

### 7.1 查询索引队列状态

```sql
-- 查看 Windchill 索引队列中待处理记录
SELECT 
    classname_k,
    ikey,
    wiq_transaction_id,
    wiq_statename
FROM 
    wtindexqueue 
WHERE 
    wiq_statename IN ('NOT_STARTED', 'PROCESSING')
ORDER BY 
    wiq_transaction_id ASC;
```

### 7.2 查询索引事件

```sql
-- 查看最近 100 条索引事件记录
SELECT 
    wic_classname,
    wic_oid_ida2a2,
    wic_operation_type,
    wic_tstamp
FROM 
    wtindexcontainer
WHERE 
    wic_tstamp > SYSDATE - 7
ORDER BY 
    wic_tstamp DESC
WHERE ROWNUM <= 100;
```

### 7.3 查询文档状态（用于对比索引完整性）

```sql
-- 查看已发布且未被标记删除的文档数量
SELECT 
    COUNT(*) AS total_released_docs
FROM 
    wtdocument
WHERE 
    state = 'RELEASED' 
    AND deleteflag = 0;

-- 按文档类型分组统计
SELECT 
    classname_ida2a2,
    COUNT(*) AS cnt
FROM 
    wtdocument
WHERE 
    deleteflag = 0
GROUP BY 
    classname_ida2a2
ORDER BY 
    cnt DESC;
```

### 7.4 查询最新的对象变更

```sql
-- 查看近期修改的对象（观察索引是否有延迟）
SELECT 
    wic_classname,
    wic_oid_ida2a2,
    wic_operation_type,
    wic_tstamp
FROM 
    wtindexcontainer
WHERE 
    wic_tstamp > SYSDATE - 1
ORDER BY 
    wic_tstamp DESC
WHERE ROWNUM <= 50;
```

---

## 8. KnowAgent 工具对应

| 排查场景 | 对应 KnowAgent 工具/命令 | 说明 |
|----------|--------------------------|------|
| 检查 Solr 服务状态 | `system.status solr` | 返回 Solr 进程、端口和核心状态 |
| 搜索问题 > 索引未更新 | `system.search.index.status` | 查询索引队列是否有积压 |
| 搜索问题 > 索引损坏 | `system.search.rebuild` | 触发全量索引重建 |
| 搜索无结果 | `system.search.query.test "{keyword}"` | 直接通过 Solr API 测试搜索 |
| 数据库 > 索引队列 | `db.query wtindexqueue` | 查询待处理的索引记录 |
| 搜索性能下降 | `system.search.analyze` | 分析慢查询和段合并状态 |

---

## 9. 常见问题 FAQ

### Q1: Solr 服务启动失败，日志报 `Address already in use`
- **原因**: 端口 8983 已被其他进程占用
- **解决**: 
  ```bash
  lsof -i:8983      # 查看占用进程
  kill -9 <PID>     # 终止占用进程
  # 或修改 Solr 端口启动:
  solr start -p 8984
  # 同时更新 Windchill 配置:
  xconfmanager -s "wt.solr.server.url=http://localhost:8984/solr" -t wt.properties
  ```

### Q2: 索引重建到 100% 但搜索仍然无结果
- **原因**: Solr commit 未生效或索引目录权限错误
- **解决**:
  ```bash
  # 手动触发 commit
  curl "http://localhost:8983/solr/windchill/update" -H "Content-Type: text/xml" --data-binary '<commit/>'
  
  # 检查索引目录权限
  ls -la "$SOLR_HOME/server/solr/windchill/index/"
  chown -R solr:solr "$SOLR_HOME/server/solr/windchill/"
  ```

### Q3: Solr 查询结果不准确，返回了不应匹配的文档
- **原因**: 分词器配置不当或字段权重异常
- **解决**:
  1. 检查 `managed-schema` 中的字段类型定义
  2. 确认中文分词器（如 `mmseg4j` 或 `IK Analyzer`）是否正确配置
  3. 使用 Solr Admin 的 Analysis 页面测试分词效果

### Q4: 增量索引不工作，新检入文档不可搜
- **原因**: 索引事件队列处理器未运行或挂起
- **解决**:
  ```bash
  # 检查是否启用了索引队列处理器
  windchill wt.index.IndexQueueProcessor -status
  
  # 手动处理队列
  windchill wt.index.IndexQueueProcessor -processQueueItems all
  
  # 若无效，重启 MethodServer 后重试
  windchill stop
  windchill start
  ```

### Q5: Solr 索引文件损坏
- **原因**: 异常关机、磁盘故障、Solr 进程被强制杀死
- **解决**:
  ```bash
  # 停止 Solr 服务
  solr stop
  
  # 备份旧索引目录
  mv "$SOLR_HOME/server/solr/windchill/index" "$SOLR_HOME/server/solr/windchill/index_bak"
  
  # 启动 Solr（将自动创建空索引）
  solr start
  
  # 执行全量重建
  windchill wt.index.SolrIndexRebuild -d
  ```

### Q6: Solr 索引构建后 MethodServer 内存飙升直至 OOM
- **原因**: 重建过程中大量对象被加载到 MethodServer 内存
- **解决**:
  1. 增大 MethodServer 的 JVM 堆内存（`-Xmx` 参数）
  2. 分批次重建（针对特定容器类型），不同时重建所有类型
  3. 在非业务高峰期执行重建

### Q7: 跨集群环境 Solr 连接不稳定
- **原因**: 网络延迟、Solr Cloud 配置不一致
- **解决**:
  1. 检查各节点 Solr 版本是否一致
  2. 检查 `wt.solr.server.url` 是否正确指向 Solr 集群入口
  3. 确认 Zookeeper 集群中 Solr 集合状态正常

---

## 10. 验证检查清单

执行完排查操作后，逐项确认：

- [ ] Solr 服务进程正常运行 (`ps -ef | grep solr`)
- [ ] Solr Admin 页面可访问 (`http://<host>:8983/solr/`)
- [ ] MethodServer 日志无 Solr 连接报错
- [ ] 索引文档数大于 0 (`numFound > 0`)
- [ ] 索引队列无积压 (`wiq_statename = 'NOT_STARTED'` 的记录数为 0)
- [ ] 搜索测试可返回结果（至少 3 个不同关键词测试通过）
- [ ] 新检入文档在 5 分钟内可搜到
- [ ] Solr 索引目录磁盘使用率低于 80%
- [ ] Solr JVM GC 日志无明显 Full GC 或长时间暂停
- [ ] 搜索响应时间在可接受范围内（平均 < 2s，针对常见关键词）

---

## 11. 参考资料

- PTC Windchill Help Center — `Solr Configuration Guide`
- Apache Solr Reference Guide — `https://solr.apache.org/guide/`
- `$SOLR_HOME/server/solr/windchill/conf/solrconfig.xml` — Solr 配置文件
- `$SOLR_HOME/server/solr/windchill/conf/managed-schema` — Solr 字段定义
- `$WT_HOME/codebase/wt.properties` — Windchill Solr 相关配置项

---

> 本文档由 KnowAgent 自动生成并维护，如有问题请联系系统管理团队。
