# Knowledge Agent 平台管理员培训手册

**版本：** V1.0  
**日期：** 2026-05-03  
**适用对象：** 系统管理员

---

## 目录

1. [系统概述](#1-系统概述)
2. [部署与环境管理](#2-部署与环境管理)
3. [日常运维操作](#3-日常运维操作)
4. [用户管理](#4-用户管理)
5. [用户组管理](#5-用户组管理)
6. [文档与知识库管理](#6-文档与知识库管理)
7. [Windchill PLM 集成](#7-windchill-plm-集成)
8. [系统监控与日志](#8-系统监控与日志)
9. [备份与恢复](#9-备份与恢复)
10. [常见问题处理](#10-常见问题处理)
11. [附录：常用命令速查](#11-附录常用命令速查)

---

## 1. 系统概述

### 1.1 系统架构

系统由 5 个 Docker 容器组成：

| 容器 | 用途 | 端口 | 镜像 |
|------|------|------|------|
| frontend | Next.js 前端 | 3000 | 自定义构建 |
| backend | FastAPI 后端 | 8000 | 自定义构建 |
| worker | Celery 异步任务 | - | 同 backend |
| postgres | 数据库 | 5432 | pgvector/pg16 |
| redis | 缓存/消息 | 6379 | redis:7-alpine |

### 1.2 数据流

```
用户浏览器 → Frontend (:3000) → Backend (:8000) → PostgreSQL / Redis
                                        ↘ Worker (异步: 文档处理、图纸解析)
```

### 1.3 关键配置

- **项目目录：** `/data/platform/`
- **环境变量：** `/data/platform/.env`
- **数据持久化：** Docker volumes（pgdata、uploads）
- **日志：** Docker 日志驱动（json-file）

---

## 2. 部署与环境管理

### 2.1 服务启停

```bash
# 进入项目目录
cd /data/platform

# 启动所有服务
docker compose up -d

# 停止所有服务
docker compose down

# 重启单个服务
docker compose restart backend

# 查看服务状态
docker compose ps

# 查看所有运行中容器
docker ps
```

### 2.2 服务重建

当修改了代码或环境变量后，需要重新构建容器：

```bash
# 重建并重启单个服务
docker compose up -d --build backend

# 重建并重启所有服务
docker compose up -d --build

# 彻底重建（删除旧容器再建）
docker compose down backend && docker compose up -d --build backend
```

### 2.3 查看日志

```bash
# 查看后端日志（最新 50 行）
docker compose logs backend --tail 50

# 持续跟踪日志
docker compose logs backend --tail 50 -f

# 查看 Worker 日志（文档处理、图纸解析）
docker compose logs worker --tail 50 -f

# 查看前端日志
docker compose logs frontend --tail 50 -f

# 按时间过滤日志
docker compose logs backend --since "2026-05-03T10:00:00" --until "2026-05-03T12:00:00"
```

### 2.4 环境变量修改

```bash
# 1. 编辑 .env 文件
vim /data/platform/.env

# 2. 重新创建容器（必须重新创建才能生效）
docker compose down backend worker && docker compose up -d backend worker

# ⚠️ 修改 DATABASE_URL 需要重建所有服务
```

**关键环境变量：**

| 变量 | 说明 | 是否必填 |
|------|------|---------|
| DEEPSEEK_API_KEY | DeepSeek 大模型 API Key | 必填 |
| JWT_SECRET_KEY | JWT 签名密钥（生产环境务必修改）| 必填 |
| SEARCH_API_KEY | Bing 搜索 API Key（留空则禁用 Web 搜索）| 可选 |
| ADMIN_USERNAME | 初始管理员用户名 | 可选 |
| ADMIN_PASSWORD | 初始管理员密码 | 可选 |
| LOG_LEVEL | 日志级别 DEBUG/INFO/WARNING/ERROR | 可选 |

---

## 3. 日常运维操作

### 3.1 健康检查

```bash
# 一键健康检查脚本
cat <<'SCRIPT' > /usr/local/bin/check-platform.sh
#!/bin/bash
echo "=== 平台健康检查 $(date) ==="
echo ""
echo "--- 容器状态 ---"
docker ps --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}" | grep platform
echo ""
echo "--- 资源占用 ---"
docker stats --no-stream --format "table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}" | grep platform
echo ""
echo "--- API 健康 ---"
curl -sf http://localhost:8000/health && echo "✓ Backend OK" || echo "✗ Backend FAIL"
curl -sf -o /dev/null -w "Frontend HTTP %{http_code}\n" http://localhost:3000
echo ""
echo "--- 数据库 ---"
docker exec $(docker ps -qf "name=postgres") pg_isready -U postgres 2>/dev/null && echo "✓ DB OK" || echo "✗ DB FAIL"
echo ""
echo "--- 磁盘 ---"
df -h / /data 2>/dev/null | column -t
SCRIPT
chmod +x /usr/local/bin/check-platform.sh

# 执行检查
bash /usr/local/bin/check-platform.sh
```

### 3.2 ONNX 内存管理

文档处理使用 fastembed（ONNX Runtime），内存管理需关注：

```yaml
# docker-compose.yml 中的内存优化配置
environment:
  - ORT_DISABLE_MEMORY_ARENA=1  # 防止 ONNX 内存池无限增长
  - OMP_NUM_THREADS=2           # 限制 CPU 线程数
```

**如果文档处理频繁 OOM：**

1. 增加 worker 容器的内存限制（从 4G 调整到 6G）
2. 减少并发文档处理数量（concurrency=1 已是默认安全值）
3. 超大文档（>3000 分块）建议拆分后上传

### 3.3 处理卡住文档

如果有文档状态长时间停在 `processing`：

```bash
# 将所有 processing 状态的文档重置为 failed
docker compose exec backend python3 -c "
from app.db.models import Document, SessionLocal
s = SessionLocal()
count = s.query(Document).filter(Document.status == 'processing').update({'status': 'failed'})
s.commit()
print(f'重置了 {count} 个卡住的文档')
s.close()
"
```

---

## 4. 用户管理

### 4.1 管理员登录

首次部署后，使用默认管理员账号登录：

| 项目 | 值 |
|------|-----|
| 登录地址 | http://服务器IP:3000/login |
| 默认用户名 | admin |
| 默认密码 | admin123 |

**⚠️ 生产环境务必在首次登录后修改默认密码。**

### 4.2 用户管理界面

**路径：** 登录后 → 左侧导航栏 → 用户管理

**可执行操作：**
- 查看用户列表（用户名、角色、状态、最后登录时间）
- 创建新用户（输入用户名、显示名，生成邀请链接）
- 切换用户启用/禁用状态
- 重置用户邀请链接

### 4.3 创建用户流程

1. 进入"用户管理"页面
2. 点击"新建用户"按钮
3. 填写用户名和显示名称
4. 选择角色（管理员/用户）
5. 点击创建，系统生成邀请链接
6. 将邀请链接发送给用户
7. 用户访问链接，设置密码后即可使用

### 4.4 用户角色说明

| 角色 | 权限 |
|------|------|
| 管理员 | 全部功能：用户管理、文档管理、所有页面访问 |
| 普通用户 | 智能问答、文档查看、图纸查看、BOM 查看 |

### 4.5 通过 API 管理用户

```bash
# 登录获取 token
TOKEN=$(curl -s -X POST http://localhost:8000/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"admin123"}' | python3 -c "import sys,json;print(json.load(sys.stdin).get('session',''))")

# 列出所有用户
curl -s http://localhost:8000/api/auth/admin/users -H "Cookie: session=$TOKEN" | python3 -m json.tool

# 创建用户
curl -s -X POST http://localhost:8000/api/auth/admin/users \
  -H 'Content-Type: application/json' \
  -H "Cookie: session=$TOKEN" \
  -d '{"username":"zhangsan","display_name":"张三","role":"user"}' | python3 -m json.tool

# 禁用用户
curl -s -X PATCH http://localhost:8000/api/auth/admin/users/{user_id} \
  -H 'Content-Type: application/json' \
  -H "Cookie: session=$TOKEN" \
  -d '{"is_active":false}'
```

---

## 5. 用户组管理

### 5.1 什么是用户组

用户组用于控制文档的访问权限。创建用户组后，可以将用户添加到组中，在上传文档时选择仅对特定组可见。

### 5.2 管理用户组

**路径：** 登录后 → 左侧导航栏 → 用户组管理

**可执行操作：**
- 查看用户组列表（组名、描述、成员数量）
- 创建新的用户组（输入组名和描述）
- 修改用户组信息
- 删除用户组

### 5.3 管理组成员

在用户组详情页中，可以：
- 查看当前组成员
- 添加成员（从用户列表中选择）
- 移除成员

### 5.4 使用场景

1. 创建"结构设计组"和"电气设计组"
2. 将相关用户添加到对应组
3. 上传结构图纸时，权限选择"指定用户组"→"结构设计组"
4. 结构设计组的成员可以查看该文档，电气设计组不可见

### 5.5 通过 API 管理用户组

```bash
TOKEN=$(curl -s -X POST http://localhost:8000/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"admin123"}' | python3 -c "import sys,json;print(json.load(sys.stdin).get('session',''))")

# 创建用户组
curl -s -X POST http://localhost:8000/api/groups \
  -H 'Content-Type: application/json' -H "Cookie: session=$TOKEN" \
  -d '{"name":"结构设计组","description":"结构设计工程师"}'

# 添加成员到组
curl -s -X POST http://localhost:8000/api/groups/{group_id}/members \
  -H 'Content-Type: application/json' -H "Cookie: session=$TOKEN" \
  -d '{"user_ids":["user-uuid-1","user-uuid-2"]}'

# 列出组成员
curl -s http://localhost:8000/api/groups/{group_id}/members -H "Cookie: session=$TOKEN"
```

---

## 6. 文档与知识库管理

### 6.1 文档管理界面

**路径：** 登录后 → 左侧导航栏 → 文档管理

**文档状态说明：**

| 状态 | 颜色 | 含义 |
|------|------|------|
| 等待中 | 灰色 | 已上传，等待处理 |
| 处理中 | 黄色 | 正在进行文本提取和向量化 |
| 已就绪 | 绿色 | 处理完成，可在问答中检索 |
| 失败 | 红色 | 处理出错，需重新上传 |

**文档权限说明：**

| 权限类型 | 图标颜色 | 说明 |
|---------|---------|------|
| 公开 | 绿色标签 | 所有用户可见 |
| 指定用户组 | 橙色标签 | 仅所选用户组成员可见（管理员不受限制） |

**上传选项：**
- **文件夹**：可选择已有文件夹或新建文件夹，用于文档分类
- **权限**：选择"公开"或"指定用户组"
- **用户组**：选择"指定用户组"后，勾选允许查看的组

### 6.2 支持的文件格式

| 格式 | 说明 | 建议最大尺寸 |
|------|------|-------------|
| PDF | 技术文档、图纸、规范 | 50 MB |
| DOCX | Word 文档 | 30 MB |
| Markdown | 技术文档 | 10 MB |
| HTML | 网页 | 10 MB |
| TXT | 纯文本 | 5 MB |

### 5.3 通过 API 管理文档

```bash
TOKEN=$(curl -s -X POST http://localhost:8000/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"admin123"}' | python3 -c "import sys,json;print(json.load(sys.stdin).get('session',''))")

# 上传文档
curl -s -X POST http://localhost:8000/api/documents/upload \
  -H "Cookie: session=$TOKEN" \
  -F "file=@/path/to/document.pdf"

# 列出文档
curl -s http://localhost:8000/api/documents -H "Cookie: session=$TOKEN" | python3 -m json.tool

# 查看文档处理状态
# 返回 status: pending / processing / ready / failed

# 删除文档
curl -s -X DELETE http://localhost:8000/api/documents/{doc_id} -H "Cookie: session=$TOKEN"
```

---

## 7. Windchill PLM 集成

### 7.1 功能说明

系统支持通过 Windchill REST API 同步图纸和 BOM 数据，实现：
- 自动读取 Windchill 中的 CAD 文档
- 同步图纸标题栏信息（图号、图名、版本等）
- 同步 BOM 物料清单
- BOM 条目自动匹配已有图纸

### 7.2 配置方法

**步骤 1：编辑配置文件**

配置文件位于 `backend/app/windchill/windchill_config.xml`，可通过挂载 volume 或设置 `WINDCHILL_CONFIG_PATH` 环境变量指定外部路径。

```bash
# 方法 A：直接修改容器内的配置文件
docker compose exec backend vi /app/app/windchill/windchill_config.xml

# 方法 B：在 docker-compose.yml 中挂载外部配置文件
# volumes:
#   - /data/platform/windchill_config.xml:/app/app/windchill/windchill_config.xml
```

**步骤 2：填写 Windchill 服务器信息**

```xml
<connection>
  <url>http://your-windchill-server:8080/Windchill</url>
  <auth type="basic">
    <username>api_user</username>
    <password>your_password</password>
  </auth>
</connection>
```

**步骤 3：配置同步参数**

```xml
<sync>
  <drawing-folders>
    <folder>/Default/Engineering/Drawings</folder>
  </drawing-folders>
  <bom-view>设计</bom-view>
  <sync-bom>true</sync-bom>
</sync>
```

**步骤 4：重启后端服务**

```bash
docker compose restart backend
```

### 7.3 触发同步

**通过 API 触发（需要管理员权限）：**

```bash
TOKEN=$(curl -s -X POST http://localhost:8000/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"admin123"}' | python3 -c "import sys,json;print(json.load(sys.stdin).get('session',''))")

# 触发同步
curl -s -X POST http://localhost:8000/api/windchill/sync \
  -H "Cookie: session=$TOKEN" | python3 -m json.tool
```

**通过管理界面（需开发前端页面）：**

配置完成后，登录管理员账号，访问 `系统管理 → Windchill 同步` 页面，点击"同步"按钮。

### 7.4 查看同步状态

```bash
# 检查 Windchill 连接状态
curl -s http://localhost:8000/api/windchill/status -H "Cookie: session=$TOKEN"

# 查看当前配置（密码已脱敏）
curl -s http://localhost:8000/api/windchill/config -H "Cookie: session=$TOKEN"

# 同步结果示例
# {"status":"ok","total":15,"created":12,"updated":3,"skipped":0,"errors":0,"bom_items":45}
```

### 7.5 字段映射说明

系统默认字段映射如下，可通过修改配置文件自定义：

| Windchill 字段 | 平台字段 | 说明 |
|---------------|---------|------|
| number | drawing_number | 图号 |
| name | drawing_name | 图名 |
| version | version_info | 版本信息 |
| description | description | 描述 |
| partNumber | part_number | BOM 零件号 |
| partName | part_name | BOM 零件名称 |
| quantity | quantity | 数量 |
| material | material | 材料 |
| remark | remark | 备注 |

### 7.6 增量同步机制

- 同步时按 `wc_id`（Windchill 内部 ID）去重
- 已存在的图纸会更新字段，不会重复创建
- 新图纸自动创建
- 同步失败的项目会记录错误信息

---

## 8. 系统监控与日志

### 6.1 容器资源监控

```bash
# 实时资源监控
docker stats

# 仅查看平台容器
docker stats $(docker ps --format '{{.Names}}' | grep platform)

# 查看容器日志大小
docker ps --format '{{.Names}} {{.ID}}' | while read name id; do
  log=$(docker inspect $id --format '{{.LogPath}}')
  size=$(sudo ls -lh "$log" 2>/dev/null | awk '{print $5}')
  echo "$name: $size"
done
```

### 6.2 磁盘监控

```bash
# 查看磁盘使用
df -h

# 查看 Docker 数据占用
docker system df

# 清理未使用的 Docker 资源
docker system prune -f            # 清理停止的容器、未使用的网络
docker system prune -af --volumes # 谨慎使用！会删除未使用的卷
```

### 6.3 关键日志指标

正常运行的标志：

- 后端日志无 `ERROR` 级别日志
- Worker 日志无 `Traceback` 异常堆栈
- PostgreSQL 日志无 `FATAL` 或 `PANIC`
- 容器无频繁重启（`RESTART COUNT` 为 0）

---

## 9. 备份与恢复

### 7.1 自动备份脚本

创建每日备份脚本：

```bash
cat <<'EOF' > /usr/local/bin/backup-platform.sh
#!/bin/bash
BACKUP_DIR="/data/backups"
DATE=$(date +%Y%m%d_%H%M%S)
COMPOSE_PROJECT="platform"

mkdir -p ${BACKUP_DIR}/{db,uploads,config}

echo "[$(date)] 开始备份..."

# 备份数据库
echo "备份数据库..."
docker exec ${COMPOSE_PROJECT}-postgres-1 pg_dump -U postgres knowledge_agent \
  | gzip > ${BACKUP_DIR}/db/knowledge_agent_${DATE}.sql.gz

if [ $? -eq 0 ]; then
  echo "  ✓ 数据库备份完成: $(du -h ${BACKUP_DIR}/db/knowledge_agent_${DATE}.sql.gz | cut -f1)"
else
  echo "  ✗ 数据库备份失败！"
fi

# 备份 .env 配置
cp /data/platform/.env ${BACKUP_DIR}/config/.env.${DATE}

# 删除 7 天前的备份
find ${BACKUP_DIR}/db -name "knowledge_agent_*.sql.gz" -mtime +7 -delete
find ${BACKUP_DIR}/config -name ".env.*" -mtime +7 -delete

echo "[$(date)] 备份完成"
EOF
chmod +x /usr/local/bin/backup-platform.sh
```

### 7.2 配置定时备份

```bash
# 添加到 crontab，每天凌晨 2 点执行
echo "0 2 * * * /usr/local/bin/backup-platform.sh >> /var/log/backup-platform.log 2>&1" | crontab -
```

### 7.3 恢复流程

```bash
# 步骤 1：停止所有服务
cd /data/platform && docker compose down

# 步骤 2：恢复数据库
gunzip -c /data/backups/db/knowledge_agent_20260503_020000.sql.gz | \
  docker compose run --rm -T postgres psql -U postgres knowledge_agent

# 步骤 3：启动服务
docker compose up -d

# 步骤 4：验证
curl http://localhost:8000/health
```

---

## 10. 常见问题处理

### 8.1 部署/启动问题

| 问题 | 原因 | 解决方法 |
|------|------|---------|
| `docker: command not found` | Docker 未安装 | `curl -fsSL https://get.docker.com \| bash` |
| `port is already allocated` | 端口被占用 | `lsof -i :3000` 查看占用进程，或修改 compose 端口映射 |
| `Cannot connect to the Docker daemon` | Docker 未运行 | `sudo systemctl start docker` |
| `no space left on device` | 磁盘满 | `docker system prune -f` 清理，扩展磁盘 |
| `Image pull failed` | 镜像拉取失败 | 检查网络和 registry-mirrors 配置 |

### 8.2 运行时问题

| 问题 | 可能原因 | 解决方法 |
|------|---------|---------|
| 问答返回"抱歉..." | DeepSeek API Key 无效或配额用完 | 检查 `.env` 中的 `DEEPSEEK_API_KEY` |
| 文档处理一直"处理中" | Worker 未运行或 OOM | `docker compose logs worker --tail 50` 查看 |
| 登录后立即退出 | JWT Secret 变更 | 清除浏览器 cookie 后重新登录 |
| 前端白屏/空白 | Node.js OOM | 设置 `NODE_OPTIONS="--max-old-space-size=2048"` |
| 上传文档立刻失败 | 文件格式不支持或过大 | 检查格式（PDF/DOCX/MD/HTML/TXT）和大小（≤15MB）|
| Web 搜索无结果 | 未配置 SEARCH_API_KEY | 可选功能，不影响核心问答 |

### 8.3 快速重启流程

```bash
# 1. 查看当前状态
docker compose ps

# 2. 查看问题日志
docker compose logs backend --tail 30

# 3. 重启指定服务
docker compose restart worker

# 4. 如果问题持续，重建服务
docker compose down worker && docker compose up -d worker

# 5. 如果整个系统异常
docker compose down && docker compose up -d
```

---

## 11. 附录：常用命令速查

### 9.1 Docker 命令

```bash
docker ps                    # 列出运行中容器
docker compose ps            # 列出项目容器
docker compose logs -f       # 跟踪所有日志
docker compose restart       # 重启所有服务
docker compose up -d         # 启动所有服务
docker compose down          # 停止所有服务
docker compose pull          # 拉取最新镜像
docker system df             # 查看 Docker 磁盘使用
docker system prune -f       # 清理未使用资源
```

### 9.2 系统命令

```bash
df -h                        # 磁盘使用
free -h                      # 内存使用
top / htop                   # 进程监控
uptime                       # 系统运行时间
lsof -i :3000                # 端口占用
journalctl -u docker -f      # Docker 服务日志
```

### 9.3 平台 API 命令

```bash
# 健康检查
curl http://localhost:8000/health

# 登录
curl -X POST http://localhost:8000/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"admin123"}'

# 文档列表
curl http://localhost:8000/api/documents -b 'session=<token>'

# 图纸列表
curl http://localhost:8000/api/drawings -b 'session=<token>'
```

---

*文档结束*
