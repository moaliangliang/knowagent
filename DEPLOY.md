# 部署文档

## 环境要求

- Docker & Docker Compose
- Git
- 网络：需要访问 Docker Hub、GitHub、HuggingFace（中国用户需配置镜像）

## 快速部署

```bash
# 克隆项目
git clone <repo-url> platform
cd platform

# 配置 API 密钥
echo 'DEEPSEEK_API_KEY=sk-your-key-here' > .env

# 启动全部服务
docker compose up -d --build

# 检查服务状态
docker compose ps
```

启动后访问：
- 前端：http://localhost:3000
- 后台管理：http://localhost:3000/admin
- API：http://localhost:8000
- 健康检查：http://localhost:8000/health

## 环境变量

### docker-compose.yml

| 变量 | 说明 | 默认值 |
|------|------|--------|
| `DEEPSEEK_API_KEY` | DeepSeek Chat API 密钥 | 必填 |
| `HF_ENDPOINT` | HuggingFace 镜像地址 | `https://hf-mirror.com`（中国） |
| `ORT_DISABLE_MEMORY_ARENA` | ONNX 内存优化 | `1` |
| `OMP_NUM_THREADS` | ONNX CPU 线程数 | `2` |
| `DATABASE_URL` | PostgreSQL 连接串 | 内置默认值 |

### .env 文件

```bash
DEEPSEEK_API_KEY=sk-xxx
```

## 服务架构

```
nginx (可选) → frontend:3000 (Next.js)
            → backend:8000 (FastAPI)
                            → postgres:5432 (pgvector)
```

- **frontend**: Next.js 静态生成 + 客户端路由
- **backend**: FastAPI + LangGraph + DeepSeek
- **postgres**: PostgreSQL 16 + pgvector 插件

## 数据持久化

Docker volumes:
- `pgdata` — PostgreSQL 数据（重要，删除会丢失所有文档和聊天记录）
- `uploads` — 上传的文件

```bash
# 备份数据库
docker compose exec postgres pg_dump -U postgres knowledge_agent > backup.sql

# 恢复数据库
cat backup.sql | docker compose exec -T postgres psql -U postgres knowledge_agent
```

## 运维命令

```bash
# 查看日志
docker compose logs backend --tail 50 -f
docker compose logs frontend --tail 50 -f
docker compose logs postgres --tail 50 -f

# 重启单个服务
docker compose restart backend

# 重建并重启
docker compose up -d --build backend

# 仅重创建容器（环境变量变化时）
docker compose down backend && docker compose up -d backend

# 查看资源占用
docker stats

# 停止全部
docker compose down

# 停止并删除数据卷（谨慎！）
docker compose down -v
```

## 中国网络配置

### Docker 镜像加速

```json
// ~/.docker/daemon.json
{
  "registry-mirrors": ["https://docker.mirrors.ustc.edu.cn"]
}
```

### 已在配置中的镜像

- **PyPI**: `https://pypi.tuna.tsinghua.edu.cn/simple`（Dockerfile 中配置）
- **HuggingFace**: `HF_ENDPOINT=https://hf-mirror.com`（docker-compose.yml 中配置）

## 文档处理说明

上传的文档通过子进程处理，流程：

```
上传 → subprocess.Popen
        └─ 子进程（独立内存）
           ├─ 提取文本（PDF/DOCX/MD/HTML）
           ├─ 分块（chunk_size=1000, overlap=200）
           ├─ 嵌入（fastembed bge-small-en-v1.5, batch_size=20）
           └─ 存入 pgvector
```

- **内存**: 子进程仅占用处理期间的内存（峰值 ~2.5GB），完成后自动释放
- **超时**: 默认无超时，文档越大处理越久
- **限制**: 超过 3000 个 chunk 的大文档可能 OOM

## 向量存储

- 模型: BAAI/bge-small-en-v1.5（384 维）
- 索引: pgvector cosine_distance（暴力搜索）
- 注意: 服务重启会重建向量表（仅限开发环境）

## 健康检查

```bash
# API 健康检查
curl http://localhost:8000/health

# 文档列表
curl http://localhost:8000/api/documents

# 测试聊天
curl -X POST http://localhost:8000/api/chat \
  -H 'Content-Type: application/json' \
  -d '{"message":"hello"}'
```

## 故障排查

### 后端容器反复重启

```bash
# 查看退出原因
docker compose logs backend --tail 100

# 常见原因：
# - OOM：容器内存不足，减少并发上传或增大内存限制
# - 数据库连接失败：检查 postgres 是否健康
# - 模型下载失败：检查 HF_ENDPOINT 是否正确
```

### 文档处理卡在 "processing"

```bash
# 强制标记为失败
docker compose exec -T backend python3 -c "
from app.db.models import Document, SessionLocal
s = SessionLocal()
for d in s.query(Document).filter(Document.status == 'processing').all():
    d.status = 'failed'
s.commit()
s.close()
"
```

### 前端页面空白

```bash
# 检查前端日志
docker compose logs frontend

# 确认 NEXT_PUBLIC_API_URL 配置正确
# 默认 http://localhost:8000
```

### 模型下载失败

```bash
# 检查是否设置了 HF_ENDPOINT
docker compose exec backend env | grep HF

# 手动测试镜像可用性
curl -I https://hf-mirror.com
```
