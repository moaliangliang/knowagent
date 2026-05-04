# Knowledge Agent 平台部署文档

**版本：** V1.0  
**更新日期：** 2026-05-03  
**适用系统：** CentOS 7+ / Ubuntu 20.04+ / macOS

---

## 目录

1. [环境要求](#1-环境要求)
2. [快速部署](#2-快速部署)
3. [环境变量配置](#3-环境变量配置)
4. [服务架构](#4-服务架构)
5. [数据持久化](#5-数据持久化)
6. [运维命令](#6-运维命令)
7. [Windchill PLM 集成配置](#7-windchill-plm-集成配置)
8. [管理员初始配置](#8-管理员初始配置)
9. [中国网络配置](#9-中国网络配置)
10. [文档处理说明](#10-文档处理说明)
11. [健康检查](#11-健康检查)
12. [备份与恢复](#12-备份与恢复)
13. [故障排查](#13-故障排查)

---

## 1. 环境要求

### 硬件最低配置

| 组件 | 配置 |
|------|------|
| CPU | 4 核 |
| 内存 | 16 GB |
| 磁盘 | 100 GB SSD |
| 网络 | 需要访问 Docker Hub、HuggingFace（中国用户需配置镜像） |

> 如启用 Windchill PLM 集成，需确保服务器可访问 Windchill REST API 服务。

### 软件要求

- Docker Engine 24+（[安装文档](https://docs.docker.com/engine/install/)）
- Docker Compose V2（已集成在 Docker Engine 中）
- Git

### 服务容器规格

| 服务 | 镜像 | 用途 | 建议内存 |
|------|------|------|---------|
| postgres | pgvector/pgvector:pg16 | 数据库 + 向量存储 | 4 GB |
| redis | redis:7-alpine | 缓存 + Celery 消息队列 | 1 GB |
| backend | 自定义构建 | FastAPI 服务器 | 4 GB |
| worker | 自定义构建 | 异步任务处理（文档、图纸） | 4 GB |
| frontend | 自定义构建 | Next.js 前端 | 2 GB |

---

## 2. 快速部署

### 2.1 方式一：从部署包安装

```bash
# 解压部署包
tar -xzf platform-deploy.tar.gz
cd platform

# 配置 API 密钥
echo 'DEEPSEEK_API_KEY=sk-your-key-here' > .env

# 一键部署
bash deploy.sh
```

### 2.2 方式二：从 Git 仓库部署

```bash
# 克隆项目
git clone <repo-url> platform
cd platform

# 配置 API 密钥
echo 'DEEPSEEK_API_KEY=sk-your-key-here' > .env

# 一键部署
bash deploy.sh
```

### 2.3 启动后的访问地址

| 服务 | 地址 | 说明 |
|------|------|------|
| 前端界面 | http://localhost:3000 | 用户登录及使用 |
| 后台管理 | http://localhost:3000/admin | 文档管理 |
| API 文档 | http://localhost:8000/docs | Swagger 接口文档 |
| 健康检查 | http://localhost:8000/health | 服务健康状态 |

### 2.4 默认管理员账号

| 项目 | 值 |
|------|-----|
| 用户名 | admin |
| 密码 | admin123 |

> ⚠️ 生产环境请务必在首次登录后修改默认密码。

---

## 3. 环境变量配置

### 3.1 docker-compose.yml 中的变量

| 变量 | 说明 | 默认值 | 必填 |
|------|------|--------|------|
| `DEEPSEEK_API_KEY` | DeepSeek Chat API 密钥 | - | 必填 |
| `JWT_SECRET_KEY` | JWT 签名密钥 | change-me-in-production | 推荐修改 |
| `DATABASE_URL` | PostgreSQL 连接串 | 内置默认值 | 可选 |
| `REDIS_URL` | Redis 连接串 | 内置默认值 | 可选 |
| `HF_ENDPOINT` | HuggingFace 镜像地址 | https://hf-mirror.com（中国） | 可选 |
| `ORT_DISABLE_MEMORY_ARENA` | ONNX 内存优化 | 1 | 可选 |
| `OMP_NUM_THREADS` | ONNX CPU 线程数 | 2 | 可选 |
| `SEARCH_API_KEY` | Bing 搜索 API Key | - | 可选 |
| `WINDCHILL_CONFIG_PATH` | Windchill 配置文件路径 | - | 可选 |
| `LOG_LEVEL` | 日志级别 | INFO | 可选 |

### 3.2 .env 文件配置

```bash
# 必填：DeepSeek API 密钥
DEEPSEEK_API_KEY=sk-your-key-here

# 可选：JWT 签名密钥（生产环境务必修改）
JWT_SECRET_KEY=your-secure-secret-key

# 可选：Bing 搜索 API（启用 Web 搜索功能）
SEARCH_API_KEY=your-bing-api-key

# 可选：Windchill 配置文件路径（外部挂载时使用）
WINDCHILL_CONFIG_PATH=/data/platform/windchill_config.xml

# 可选：日志级别 DEBUG/INFO/WARNING/ERROR
LOG_LEVEL=INFO
```

---

## 4. 服务架构

### 4.1 系统架构图

```
用户浏览器 (Chrome/Edge/Firefox)
      │
      ├─ http://localhost:3000 (Frontend: Next.js SSR)
      │
      └─ http://localhost:8000 (Backend: FastAPI)
              │
      ┌───────┼───────┐
      │       │       │
  PostgreSQL  Redis  Worker (Celery)
  (pgvector)  (缓存)   │
                 ┌─────┴──────┐
                 │            │
           文档处理子进程   图纸解析任务
          (fastembed/ONNX)  (PyMuPDF)
```

### 4.2 容器网络

所有服务通过 Docker Compose 内部网络通信：

```
frontend → backend:8000 (HTTP)
backend  → postgres:5432 (PostgreSQL)
backend  → redis:6379 (Redis)
worker   → postgres:5432 (PostgreSQL)
worker   → redis:6379 (Redis/Celery)
```

### 4.3 数据流

```
文档上传 → POST /api/documents/upload
         → subprocess.Popen(process_document.py)
         → 文本提取 → 分块 → fastembed 向量化 → 存入 pgvector

图纸上传 → POST /api/drawings/upload
         → Celery task: parse_drawing_task
         → PDF 解析（标题栏 + BOM）→ 存入 drawings/bom_items 表

智能问答 → POST /api/chat (SSE 流式)
         → LangGraph Agent
           → knowledge_retrieve (pgvector 相似度搜索)
           → call_model (DeepSeek API)
           → stream 返回给用户

Windchill 同步 → POST /api/windchill/sync (管理员)
              → Windchill REST API 读取
              → 字段映射 → 增量同步（wc_id 去重）
              → 创建/更新 drawing + BOM 记录
```

---

## 5. 数据持久化

### 5.1 Docker Volumes

| Volume | 挂载路径 | 说明 | 重要性 |
|--------|---------|------|--------|
| `pgdata` | /var/lib/postgresql/data | PostgreSQL 数据 | ⭐⭐⭐ 删除会丢失所有数据 |
| `uploads` | /app/uploads | 上传的文件 | ⭐⭐ 可重新上传恢复 |

### 5.2 数据备份

```bash
# 备份数据库
docker compose exec -T postgres pg_dump -U postgres knowledge_agent > backup_$(date +%Y%m%d).sql

# 备份上传文件
docker run --rm -v platform_uploads:/data -v $(pwd):/backup alpine tar -czf /backup/uploads_$(date +%Y%m%d).tar.gz /data
```

### 5.3 数据恢复

```bash
# 恢复数据库
cat backup_20260503.sql | docker compose exec -T postgres psql -U postgres knowledge_agent

# 恢复上传文件
docker run --rm -v platform_uploads:/data -v $(pwd):/backup alpine tar -xzf /backup/uploads_20260503.tar.gz
```

---

## 6. 运维命令

### 6.1 服务管理

```bash
# 启动所有服务
docker compose up -d

# 停止所有服务
docker compose down

# 重启单个服务
docker compose restart backend

# 重建并重启单个服务（代码或环境变量变更时）
docker compose up -d --build backend

# 仅重新创建容器（环境变量变更时，不重新构建）
docker compose down backend && docker compose up -d backend

# 查看服务状态
docker compose ps

# 查看所有运行中容器资源占用
docker stats
```

### 6.2 日志查看

```bash
# 查看后端日志
docker compose logs backend --tail 50 -f

# 查看 Worker 日志（文档处理、图纸解析）
docker compose logs worker --tail 50 -f

# 查看前端日志
docker compose logs frontend --tail 50 -f

# 按时间过滤
docker compose logs backend --since "2026-05-03T10:00:00"
```

### 6.3 数据库管理

```bash
# 连接数据库
docker compose exec -it postgres psql -U postgres knowledge_agent

# 查看文档数量
docker compose exec -T postgres psql -U postgres knowledge_agent -c "SELECT status, COUNT(*) FROM documents GROUP BY status;"

# 查看用户列表
docker compose exec -T postgres psql -U postgres knowledge_agent -c "SELECT username, role, is_active FROM users;"

# 重置所有卡住的文档（状态 processing → failed）
docker compose exec -T backend python3 -c "
from app.db.models import Document, SessionLocal
s = SessionLocal()
count = s.query(Document).filter(Document.status == 'processing').update({'status': 'failed'})
s.commit()
print(f'重置了 {count} 个文档')
s.close()
"
```

### 6.4 容器清理

```bash
# 清理未使用的 Docker 资源
docker system prune -f

# 清理所有停止的容器和未使用的网络（保留数据卷）
docker system prune -f --volumes  # 谨慎！会删除未使用的数据卷
```

---

## 7. Windchill PLM 集成配置

### 7.1 配置步骤

**步骤 1：创建配置文件**

在宿主机创建 `/data/platform/windchill_config.xml`：

```xml
<?xml version="1.0" encoding="UTF-8"?>
<configuration>
  <connection>
    <url>http://your-windchill-server:8080/Windchill</url>
    <auth type="basic">
      <username>api_user</username>
      <password>your_password</password>
    </auth>
    <timeout>30</timeout>
    <verify-ssl>false</verify-ssl>
  </connection>
  <sync>
    <drawing-folders>
      <folder>/Default/Engineering/Drawings</folder>
    </drawing-folders>
    <bom-view>设计</bom-view>
    <sync-bom>true</sync-bom>
  </sync>
  <mapping>
    <drawing>
      <field wc="number" platform="drawing_number"/>
      <field wc="name" platform="drawing_name"/>
      <field wc="version" platform="version_info"/>
    </drawing>
    <bom>
      <field wc="partNumber" platform="part_number"/>
      <field wc="partName" platform="part_name"/>
      <field wc="quantity" platform="quantity"/>
    </bom>
  </mapping>
</configuration>
```

**步骤 2：挂载配置文件到容器**

修改 `docker-compose.yml`，在 backend 和 worker 服务的 volumes 中添加：

```yaml
volumes:
  - /data/platform/windchill_config.xml:/app/app/windchill/windchill_config.xml
```

或者通过环境变量指定路径：

```yaml
environment:
  - WINDCHILL_CONFIG_PATH=/data/platform/windchill_config.xml
```

**步骤 3：重启服务**

```bash
docker compose down backend worker && docker compose up -d backend worker
```

### 7.2 验证连接

```bash
# 获取管理员 Token
TOKEN=$(curl -s -X POST http://localhost:8000/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"admin123"}' | python3 -c "import sys,json;print(json.load(sys.stdin).get('session',''))")

# 查看 Windchill 配置（密码已脱敏）
curl -s http://localhost:8000/api/windchill/config -H "Cookie: session=$TOKEN"

# 检查连接状态
curl -s http://localhost:8000/api/windchill/status -H "Cookie: session=$TOKEN"

# 触发同步
curl -s -X POST http://localhost:8000/api/windchill/sync -H "Cookie: session=$TOKEN"
```

### 7.3 同步机制

- **增量同步**：按 `wc_id`（Windchill 内部 ID）去重，已存在的图纸更新字段
- **BOM 同步**：通过关联的 Part 获取设计 BOM，自动匹配已有图纸
- **错误处理**：同步失败的项目记录错误信息，不影响其他项目
- **字段映射**：通过 XML 配置自定义 Windchill 字段到平台字段的映射

---

## 8. 管理员初始配置

### 8.1 首次登录

系统首次启动后自动创建默认管理员账号（admin/admin123）。

```bash
# 登录获取 Token
curl -s -X POST http://localhost:8000/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"admin123"}'
```

### 8.2 创建用户

```bash
TOKEN=<上一步获取的 token>

# 创建新用户（会生成邀请链接）
curl -s -X POST http://localhost:8000/api/auth/admin/users \
  -H 'Content-Type: application/json' \
  -H "Cookie: session=$TOKEN" \
  -d '{"username":"zhangsan","display_name":"张三","role":"user"}'

# 用户通过邀请链接设置密码后即可登录
```

### 8.3 创建用户组

```bash
# 创建用户组
curl -s -X POST http://localhost:8000/api/groups \
  -H 'Content-Type: application/json' -H "Cookie: session=$TOKEN" \
  -d '{"name":"结构设计组","description":"结构设计工程师"}'

# 添加成员
curl -s -X POST http://localhost:8000/api/groups/{group_id}/members \
  -H 'Content-Type: application/json' -H "Cookie: session=$TOKEN" \
  -d '{"user_ids":["user-uuid-1","user-uuid-2"]}'
```

### 8.4 上传文档

```bash
# 上传文档（公开）
curl -s -X POST http://localhost:8000/api/documents/upload \
  -H "Cookie: session=$TOKEN" \
  -F "file=@/path/to/document.pdf"

# 上传文档（带文件夹和权限）
curl -s -X POST http://localhost:8000/api/documents/upload \
  -H "Cookie: session=$TOKEN" \
  -F "file=@/path/to/document.pdf" \
  -F "folder_id=<folder-uuid>" \
  -F "permission=group" \
  -F "group_ids=group-uuid-1,group-uuid-2"
```

---

## 9. 中国网络配置

### 9.1 Docker 镜像加速

```json
// ~/.docker/daemon.json
{
  "registry-mirrors": [
    "https://docker.mirrors.ustc.edu.cn",
    "https://registry.docker-cn.com"
  ]
}
```

配置后重启 Docker：`sudo systemctl restart docker`

### 9.2 已在配置中的镜像

| 源 | 镜像地址 | 配置位置 |
|----|---------|---------|
| PyPI | https://pypi.tuna.tsinghua.edu.cn/simple | backend/Dockerfile |
| HuggingFace | HF_ENDPOINT=https://hf-mirror.com | docker-compose.yml |

### 9.3 检测机制

`deploy.sh` 会自动检测中国网络并设置 HF_ENDPOINT：

```bash
if curl -s --max-time 3 https://hf-mirror.com >/dev/null 2>&1; then
    export HF_ENDPOINT="https://hf-mirror.com"
fi
```

---

## 10. 文档处理说明

### 10.1 处理流程

```
上传 → POST /api/documents/upload
     → 后台返回文档 ID（状态 pending）
     → subprocess.Popen 启动子进程
       └─ scripts/process_document.py（独立进程，隔离 ONNX 内存）
          ├─ 1. 格式识别（pdf/docx/md/html/txt）
          ├─ 2. 文本提取
          ├─ 3. 智能分块（Markdown 标题分割 + 递归字符分割）
          ├─ 4. fastembed 向量化（jina-embeddings-v2-base-zh, 768维, batch_size=20）
          └─ 5. 存入 pgvector
```

### 10.2 内存管理

- 子进程仅占用处理期间的内存（峰值 ~2.5GB），完成后自动释放
- ONNX Runtime 环境变量（docker-compose.yml）：
  - `ORT_DISABLE_MEMORY_ARENA=1` — 防止内存池无限增长
  - `OMP_NUM_THREADS=2` — 限制 CPU 线程数
- 批处理：`embed_texts` 每次处理 20 个分块，避免 OOM

### 10.3 支持的文件格式

| 格式 | 说明 | 最大尺寸 |
|------|------|---------|
| PDF | 技术文档、图纸、规范 | 50 MB |
| DOCX | Word 文档 | 30 MB |
| Markdown | 技术文档 | 10 MB |
| HTML | 网页 | 10 MB |
| TXT | 纯文本 | 5 MB |

> 超过 3000 分块的大文档可能 OOM，建议拆分后上传。

### 10.4 图纸识别流程

```
上传 CAD-PDF → Celery task: parse_drawing_task
             → PyMuPDF 解析（仅前 2 页）
             → 标题栏识别（图号、图名）
             → BOM 明细表提取（序号、代号、名称、数量、材料）
             → 绘图 BOM 条目匹配（精确 → 前缀 → 归一化）
             → BOM 树构建（递归，max_depth=10 防循环）
```

---

## 11. 健康检查

### 11.1 一键健康检查

```bash
curl -s http://localhost:8000/health

# 正常返回：{"status":"ok","services":{"postgres":"ok","redis":"ok","embedding":"ok"}}
```

### 11.2 服务状态验证

```bash
# 容器运行状态
docker compose ps

# API 文档列表
curl -s http://localhost:8000/api/documents

# 测试聊天
curl -X POST http://localhost:8000/api/chat \
  -H 'Content-Type: application/json' \
  -d '{"message":"你好"}'

# 验证 AI 问答
curl -X POST http://localhost:8000/api/chat \
  -H 'Content-Type: application/json' \
  -d '{"message":"系统有什么文档？"}'
```

### 11.3 正常运行的标志

- 后端日志无 `ERROR` 级别日志
- Worker 日志无 `Traceback` 异常堆栈
- 容器无频繁重启（`RESTART COUNT` 为 0）
- API 健康检查返回 `{"status":"ok"}`

---

## 12. 备份与恢复

### 12.1 备份脚本

创建每日备份脚本 `/usr/local/bin/backup-platform.sh`：

```bash
#!/bin/bash
BACKUP_DIR="/data/backups"
DATE=$(date +%Y%m%d_%H%M%S)

mkdir -p ${BACKUP_DIR}/{db,uploads,config}

# 备份数据库
docker compose exec -T postgres pg_dump -U postgres knowledge_agent \
  | gzip > ${BACKUP_DIR}/db/knowledge_agent_${DATE}.sql.gz

# 备份 .env 配置
cp /data/platform/.env ${BACKUP_DIR}/config/.env.${DATE}

# 删除 7 天前的备份
find ${BACKUP_DIR}/db -name "*.sql.gz" -mtime +7 -delete
find ${BACKUP_DIR}/config -name ".env.*" -mtime +7 -delete

echo "备份完成: ${DATE}"
```

### 12.2 定时备份

```bash
# 每天凌晨 2 点执行
echo "0 2 * * * /usr/local/bin/backup-platform.sh >> /var/log/backup-platform.log 2>&1" | crontab -
```

### 12.3 完整恢复流程

```bash
# 1. 停止所有服务
cd /data/platform && docker compose down

# 2. 恢复数据库
gunzip -c /data/backups/db/knowledge_agent_20260503_020000.sql.gz | \
  docker compose run --rm -T postgres psql -U postgres knowledge_agent

# 3. 恢复 .env
cp /data/backups/config/.env.20260503 /data/platform/.env

# 4. 启动服务
docker compose up -d

# 5. 验证
curl http://localhost:8000/health
```

---

## 13. 故障排查

### 13.1 部署/启动问题

| 问题 | 原因 | 解决方法 |
|------|------|---------|
| `port is already allocated` | 端口被占用 | `lsof -i :3000` 查看，停止占用进程 |
| `Cannot connect to the Docker daemon` | Docker 未运行 | `sudo systemctl start docker` |
| `no space left on device` | 磁盘满 | `docker system prune -f` 清理 |
| `Image pull failed` | 镜像拉取失败 | 检查网络、配置 registry-mirrors |
| 后端容器反复重启 | 配置错误或 OOM | `docker compose logs backend --tail 50` 查看原因 |

### 13.2 运行时问题

| 问题 | 可能原因 | 解决方法 |
|------|---------|---------|
| 问答返回"抱歉..." | DeepSeek API Key 无效 | 检查 `.env` 中的 `DEEPSEEK_API_KEY` |
| 文档一直"处理中" | Worker 未运行或 OOM | `docker compose logs worker --tail 50` 查看 |
| 登录后立即退出 | JWT Secret 变更 | 清除浏览器 cookie 后重新登录 |
| 前端白屏 | Node.js OOM | 设置 `NODE_OPTIONS="--max-old-space-size=2048"` |
| 上传文档立刻失败 | 格式不支持/文件过大 | 检查格式和大小（≤15MB）|
| Web 搜索无结果 | 未配置 SEARCH_API_KEY | 可选功能，不影响核心问答 |
| Windchill 同步失败 | 连接配置有误 | 检查 `windchill_config.xml` 中的 URL 和凭证 |

### 13.3 快速重启流程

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

### 13.4 文档处理卡住

```bash
# 将所有 processing 状态的文档重置为 failed
docker compose exec -T backend python3 -c "
from app.db.models import Document, SessionLocal
s = SessionLocal()
count = s.query(Document).filter(Document.status == 'processing').update({'status': 'failed'})
s.commit()
print(f'重置了 {count} 个卡住的文档')
s.close()
"
```

### 13.5 模型下载失败

```bash
# 检查 HF_ENDPOINT
docker compose exec backend env | grep HF

# 手动测试镜像可用性
curl -I https://hf-mirror.com

# 临时禁用镜像（使用官方源）
docker compose exec backend env -u HF_ENDPOINT python3 -c "from app.rag.embedding import get_embedding_model; get_embedding_model()"
```

---

## 附录：API 速查

### 认证

```bash
# 登录
curl -X POST http://localhost:8000/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"admin123"}'

# 获取当前用户
curl http://localhost:8000/api/auth/me -b 'session=<token>'
```

### 文档管理

```bash
# 上传文档
curl -X POST http://localhost:8000/api/documents/upload \
  -H "Cookie: session=$TOKEN" \
  -F "file=@document.pdf"

# 查看文档列表
curl http://localhost:8000/api/documents -H "Cookie: session=$TOKEN"

# 删除文档
curl -X DELETE http://localhost:8000/api/documents/{doc_id} -H "Cookie: session=$TOKEN"
```

### 图纸管理

```bash
# 上传图纸
curl -X POST http://localhost:8000/api/drawings/upload \
  -H "Cookie: session=$TOKEN" \
  -F "file=@drawing.pdf"

# 查看图纸列表
curl http://localhost:8000/api/drawings -H "Cookie: session=$TOKEN"

# 查看 BOM 树
curl http://localhost:8000/api/drawings/{drawing_id}/bom-tree -H "Cookie: session=$TOKEN"

# 扫描未注册图纸
curl -X POST http://localhost:8000/api/drawings/scan -H "Cookie: session=$TOKEN"
```

### 用户管理

```bash
# 创建用户
curl -X POST http://localhost:8000/api/auth/admin/users \
  -H 'Content-Type: application/json' -H "Cookie: session=$TOKEN" \
  -d '{"username":"zhangsan","display_name":"张三","role":"user"}'

# 禁用用户
curl -X PATCH http://localhost:8000/api/auth/admin/users/{user_id} \
  -H 'Content-Type: application/json' -H "Cookie: session=$TOKEN" \
  -d '{"is_active":false}'
```

### 用户组管理

```bash
# 创建组
curl -X POST http://localhost:8000/api/groups \
  -H 'Content-Type: application/json' -H "Cookie: session=$TOKEN" \
  -d '{"name":"结构设计组","description":"结构设计工程师"}'

# 查看所有组
curl http://localhost:8000/api/groups -H "Cookie: session=$TOKEN"

# 添加组成员
curl -X POST http://localhost:8000/api/groups/{group_id}/members \
  -H 'Content-Type: application/json' -H "Cookie: session=$TOKEN" \
  -d '{"user_ids":["user-uuid"]}'
```

### Windchill 集成

```bash
# 查看配置
curl http://localhost:8000/api/windchill/config -H "Cookie: session=$TOKEN"

# 检查连接
curl http://localhost:8000/api/windchill/status -H "Cookie: session=$TOKEN"

# 触发同步
curl -X POST http://localhost:8000/api/windchill/sync -H "Cookie: session=$TOKEN"
```

---

*文档结束*
