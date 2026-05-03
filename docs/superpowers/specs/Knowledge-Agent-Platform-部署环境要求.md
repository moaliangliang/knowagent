# Knowledge Agent 平台部署环境要求技术方案

**文档编号：** DEP-KAP-2026-001  
**版本：** V1.0  
**日期：** 2026-05-03

---

## 1. 部署架构总览

系统由 5 个 Docker 容器组成，通过 Docker Compose 统一编排。

```
┌──────────────────────────────────────────────────┐
│                   外部访问层                       │
│        用户浏览器 → http://host:3000              │
└────────────────────┬─────────────────────────────┘
                     │
┌────────────────────▼─────────────────────────────┐
│              Nginx 反向代理（可选）                │
│          SSL 终止 · 域名转发 · 负载均衡            │
└────────────────────┬─────────────────────────────┘
                     │
┌────────────────────▼─────────────────────────────┐
│          Docker 内部网络 (172.x.x.x)              │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐       │
│  │ Frontend │  │ Backend  │  │  Worker  │       │
│  │ :3000    │←→│ :8000    │←→│ (Celery) │       │
│  └──────────┘  └────┬─────┘  └──────────┘       │
│                     │                            │
│           ┌─────────┴─────────┐                  │
│           ▼                   ▼                  │
│     ┌──────────┐       ┌──────────┐             │
│     │PostgreSQL│       │  Redis   │             │
│     │ :5432    │       │ :6379    │             │
│     └──────────┘       └──────────┘             │
└──────────────────────────────────────────────────┘
```

---

## 2. 服务器配置方案

### 2.1 单机部署（推荐）

所有容器部署在同一台服务器上，适用于中小团队（≤ 50 人）。

| 配置项 | 最低配置 | 推荐配置 | 说明 |
|--------|---------|---------|------|
| CPU | 4 核 | 8 核 | x86_64 架构 |
| 内存 | 16 GB | 32 GB | 大文档处理时内存消耗高 |
| 系统盘 | 100 GB SSD | 200 GB SSD | 操作系统 + Docker 镜像 |
| 数据盘 | 100 GB SSD | 500 GB SSD | 文档存储 + 数据库 |
| 带宽 | 50 Mbps | 100 Mbps | 多人并发访问 |
| 操作系统 | CentOS 7 / Ubuntu 20.04 | Ubuntu 22.04 LTS | 推荐 Ubuntu |

**适用场景：** 团队人数 ≤ 50 人，文档总量 ≤ 10,000 份

### 2.2 双机部署（推荐）

将数据库和 Redis 分离到一台服务器，应用服务在另一台。

| 服务器 | 用途 | CPU | 内存 | 存储 | 数量 |
|--------|------|-----|------|------|------|
| 应用服务器 | Frontend + Backend + Worker | 8 核 | 32 GB | 200 GB SSD | 1 台 |
| 数据服务器 | PostgreSQL + Redis | 8 核 | 32 GB | 500 GB SSD（含数据盘）| 1 台 |

**适用场景：** 团队人数 ≤ 200 人，文档总量 ≤ 50,000 份

### 2.3 高可用部署

数据库主从 + 多副本应用节点，支持负载均衡和故障切换。

| 服务器 | CPU | 内存 | 存储 | 数量 |
|--------|-----|------|------|------|
| 应用节点 | 8 核 | 32 GB | 200 GB SSD | 2+ 台 |
| 数据库主 | 8 核 | 32 GB | 1 TB SSD | 1 台 |
| 数据库从 | 8 核 | 32 GB | 1 TB SSD | 1 台 |
| Redis 主从 | 4 核 | 16 GB | 100 GB SSD | 2 台 |
| 负载均衡器 | 4 核 | 8 GB | 50 GB SSD | 1 台 |

**适用场景：** 团队人数 > 200 人，要求 99.9%+ 可用性

---

## 3. 操作系统与基础环境

### 3.1 操作系统要求

| 系统 | 版本 | 内核要求 |
|------|------|---------|
| Ubuntu | 20.04 LTS / 22.04 LTS | ≥ 5.4 |
| CentOS | 7 / 8 | ≥ 3.10 |
| Debian | 11+ | ≥ 5.10 |

推荐：**Ubuntu 22.04 LTS**，Docker 支持最好，社区文档最全。

### 3.2 环境准备清单

```bash
# === Ubuntu 22.04 环境准备 ===

# 1. 系统更新
sudo apt update && sudo apt upgrade -y

# 2. 安装 Docker
curl -fsSL https://get.docker.com | bash
sudo systemctl enable docker && sudo systemctl start docker

# 3. 安装 Docker Compose
sudo apt install -y docker-compose-plugin

# 4. 验证安装
docker --version       # 期待: Docker version 24.x+
docker compose version # 期待: Docker Compose version v2.x+

# 5. 配置 China 镜像代理（中国大陆必配）
sudo mkdir -p /etc/docker
cat <<'EOF' | sudo tee /etc/docker/daemon.json
{
  "registry-mirrors": [
    "https://docker.m.daocloud.io",
    "https://dockerproxy.com",
    "https://hub-mirror.c.163.com",
    "https://mirror.ccs.tencentyun.com"
  ]
}
EOF
sudo systemctl restart docker

# 6. 安装系统工具
sudo apt install -y lsof net-tools htop iotop curl wget vim

# 7. 配置时区（中国）
sudo timedatectl set-timezone Asia/Shanghai

# 8. 配置系统参数（优化 Docker）
cat <<'EOF' | sudo tee -a /etc/sysctl.conf
net.ipv4.ip_forward = 1
vm.max_map_count = 262144
fs.file-max = 1000000
EOF
sudo sysctl -p

# 9. 防火墙配置
sudo ufw allow 22/tcp    # SSH
sudo ufw allow 80/tcp    # HTTP（如果使用反向代理）
sudo ufw allow 443/tcp   # HTTPS
sudo ufw allow 3000/tcp  # 前端直连
sudo ufw enable
```

### 3.3 磁盘分区建议

```
/         50 GB   → 操作系统 + Docker 镜像
/var/lib/docker   → Docker 数据目录（建议单独挂载大容量磁盘）
/data     200+ GB → 平台数据：文档上传、数据库、备份
```

挂载方式：

```bash
# 假设数据盘为 /dev/vdb
sudo mkfs.ext4 /dev/vdb
sudo mkdir -p /data
sudo mount /dev/vdb /data
echo '/dev/vdb /data ext4 defaults 0 0' | sudo tee -a /etc/fstab
```

---

## 4. Docker 容器资源分配

### 4.1 资源限制

```yaml
services:
  postgres:
    image: pgvector/pgvector:pg16
    deploy:
      resources:
        limits:
          cpus: '2'
          memory: 4G
        reservations:
          memory: 2G
    volumes:
      - pgdata:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U postgres"]
      interval: 5s
      timeout: 5s
      retries: 5

  redis:
    image: redis:7-alpine
    deploy:
      resources:
        limits:
          cpus: '1'
          memory: 2G
        reservations:
          memory: 1G

  backend:
    build: ./backend
    deploy:
      resources:
        limits:
          cpus: '2'
          memory: 6G
        reservations:
          memory: 4G
    environment:
      - ORT_DISABLE_MEMORY_ARENA=1  # ONNX 内存优化
      - OMP_NUM_THREADS=2           # CPU 线程限制
    depends_on:
      postgres:
        condition: service_healthy
      redis:
        condition: service_started

  worker:
    build: ./backend
    command: celery -A app.celery_app worker --loglevel=info --concurrency=1
    deploy:
      resources:
        limits:
          cpus: '2'
          memory: 4G
        reservations:
          memory: 2G

  frontend:
    build: ./frontend
    deploy:
      resources:
        limits:
          cpus: '1'
          memory: 2G
        reservations:
          memory: 1G
```

### 4.2 4 核 16G 服务器分配方案

```
总内存 16 GB 分配（预留 2 GB 给系统和 Docker 引擎）：

  PostgreSQL  4 GB  → 数据库缓存 + 向量检索
  Redis       1 GB  → 缓存 + 消息队列
  Backend     4 GB  → API 服务 + 大模型调用
  Worker      3 GB  → 异步任务 + 文档处理
  Frontend    1 GB  → Node.js 服务
  OS + 预留   3 GB  → 系统 + 监控 + 弹性
```

### 4.3 8 核 32G 服务器分配方案

```
总内存 32 GB 分配（预留 3 GB 给系统和 Docker 引擎）：

  PostgreSQL  8 GB  → 数据库缓存 + 向量检索
  Redis       2 GB  → 缓存 + 消息队列
  Backend     8 GB  → API 服务 + 大模型调用
  Worker      6 GB  → 异步任务 + 文档处理
  Frontend    2 GB  → Node.js 服务
  OS + 预留   6 GB  → 系统 + 监控 + 弹性
```

---

## 5. 存储规划

### 5.1 数据卷

```yaml
volumes:
  pgdata:       # PostgreSQL 数据 → 持久化，重要数据
  redisdata:    # Redis 持久化（可选）
  uploads:      # 上传文件存储
```

| 数据卷 | 挂载路径 | 预期增长 | 备份策略 |
|--------|---------|---------|---------|
| pgdata | /var/lib/postgresql/data | 1-5 GB/千份文档 | pg_dump 每日 |
| uploads | /app/uploads | 50-500 MB/千份文档 | 文件级备份 |
| redisdata | /data（可选）| 极小 | 不需要 |

### 5.2 存储空间估算

| 数据类型 | 单位存储 | 10,000 份估算 | 备份空间 |
|---------|---------|--------------|---------|
| 文档文件 | 500 KB - 5 MB/份 | 25 GB | 50 GB（保留 2 份）|
| 数据库（含向量） | 5 MB/千份文档 | 50 MB | 忽略不计 |
| 向量数据 | 2 KB/文档块 | 50 MB | 忽略不计 |
| 日志 | 100 MB/天（轮转）| 3 GB/月 | 可选归档 |

**典型场景（10,000 份文档）：总存储约 100 GB（含备份）。**

---

## 6. 网络配置

### 6.1 端口分配

| 端口 | 服务 | 绑定 | 说明 |
|------|------|------|------|
| 22 | SSH | 0.0.0.0 | 远程管理 |
| 3000 | Frontend | 0.0.0.0 | Next.js SSR 服务 |
| 8000 | Backend | 0.0.0.0 | FastAPI REST API |
| 5432 | PostgreSQL | 127.0.0.1 | 仅限内网（一般不暴露）|
| 6379 | Redis | 127.0.0.1 | 仅限内网（一般不暴露）|
| 80/443 | Nginx（可选）| 0.0.0.0 | 反向代理 + HTTPS |

### 6.2 外网访问要求

| 功能 | 要求 | 协议 |
|------|------|------|
| DeepSeek API | 可访问 api.deepseek.com | HTTPS |
| Bing Search API（可选）| 可访问 api.bing.microsoft.com | HTTPS |
| Docker Hub（仅安装时）| 可访问 docker.io | HTTPS |
| Hugging Face（仅安装时）| 可访问 huggingface.co | HTTPS |

**中国大陆网络注意：**

- Docker Hub：必须配置镜像代理，否则拉取镜像会超时
- Hugging Face：设置环境变量 `HF_ENDPOINT=https://hf-mirror.com`
- PyPI：pip 使用清华镜像 `pip config set global.index-url https://pypi.tuna.tsinghua.edu.cn/simple`

### 6.3 防火墙规则（推荐）

```bash
# 生产环境推荐仅开放必要端口
sudo ufw default deny incoming
sudo ufw default allow outgoing

# SSH 管理
sudo ufw allow from <管理网段> to any port 22

# 前端访问
sudo ufw allow 80/tcp    # HTTP
sudo ufw allow 443/tcp   # HTTPS
sudo ufw allow 3000/tcp  # 开发/直连

# API 访问（如需要）
sudo ufw allow from <前端网段> to any port 8000

# 启用
sudo ufw enable
```

---

## 7. 备份与恢复方案

### 7.1 备份策略

| 备份项 | 频率 | 保留 | 方式 | 存储位置 |
|--------|------|------|------|---------|
| PostgreSQL 数据 | 每日 02:00 | 7 天 | pg_dump | /data/backups/db/ |
| 上传文件 | 每日 03:00 | 7 天 | rsync | /data/backups/uploads/ |
| 配置 | 每次变更 | 3 份 | 手动 | /data/backups/config/ |

### 7.2 备份脚本

```bash
#!/bin/bash
# /usr/local/bin/backup-platform.sh

BACKUP_DIR="/data/backups"
DATE=$(date +%Y%m%d_%H%M%S)
DB_NAME="knowledge_agent"
DB_USER="postgres"
COMPOSE_PROJECT="platform"

# 1. 备份数据库
docker exec ${COMPOSE_PROJECT}-postgres-1 pg_dump -U ${DB_USER} ${DB_NAME} \
  | gzip > ${BACKUP_DIR}/db/${DB_NAME}_${DATE}.sql.gz

# 2. 删除 7 天前的数据库备份
find ${BACKUP_DIR}/db -name "${DB_NAME}_*.sql.gz" -mtime +7 -delete

# 3. 验证备份
gunzip -t ${BACKUP_DIR}/db/${DB_NAME}_${DATE}.sql.gz && \
  echo "[OK] Database backup: ${DB_NAME}_${DATE}.sql.gz ($(du -h ${BACKUP_DIR}/db/${DB_NAME}_${DATE}.sql.gz | cut -f1))"
```

### 7.3 恢复流程

```bash
# 1. 停止服务
docker compose down

# 2. 恢复数据库
gunzip -c /data/backups/db/knowledge_agent_20260503_020000.sql.gz | \
  docker exec -i platform-postgres-1 psql -U postgres knowledge_agent

# 3. 恢复上传文件（如需要）
tar -xzf /data/backups/uploads/uploads_20260503.tar.gz -C /data/

# 4. 重启服务
docker compose up -d
```

---

## 8. 监控方案

### 8.1 基础监控脚本

```bash
#!/bin/bash
# /usr/local/bin/health-check.sh

echo "=== 系统健康检查 $(date) ==="

# 容器状态
echo "--- Docker 容器 ---"
docker ps --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}"

# 资源使用
echo -e "\n--- 资源使用 ---"
docker stats --no-stream --format "table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}"

# 磁盘
echo -e "\n--- 磁盘使用 ---"
df -h / /data | column -t

# 数据库连接
echo -e "\n--- 数据库连接数 ---"
docker exec platform-postgres-1 psql -U postgres -c "SELECT count(*) FROM pg_stat_activity;" 2>/dev/null || echo "DB 不可达"

# 接口健康
echo -e "\n--- API 健康检查 ---"
curl -sf http://localhost:8000/health && echo "  → Backend OK" || echo "  → Backend FAIL"
curl -sf http://localhost:3000 && echo "  → Frontend OK" || echo "  → Frontend FAIL"
```

### 8.2 日志管理

```yaml
# docker-compose.yml 日志配置
services:
  backend:
    logging:
      driver: "json-file"
      options:
        max-size: "50m"
        max-file: "3"
  worker:
    logging:
      driver: "json-file"
      options:
        max-size: "50m"
        max-file: "3"
```

### 8.3 告警规则

| 告警项 | 阈值 | 处理方式 |
|--------|------|---------|
| 磁盘使用率 | > 85% | 清理日志 + 通知管理员 |
| 容器重启 | 任意容器重启 | 检查日志 + 通知管理员 |
| API 不可达 | 连续 3 次失败 | 重启容器 + 通知管理员 |
| 内存使用率 | > 90% | 检查 OOM 日志 + 通知管理员 |

---

## 9. 安装部署步骤

### 9.1 部署流程

```bash
# 步骤 1：环境准备（见第 3 节）

# 步骤 2：获取部署包
# 方式 A：从源码构建
git clone <repo-url> /data/platform
cd /data/platform

# 方式 B：解压部署包
tar -xzf platform-deploy.tar.gz -C /data/platform
cd /data/platform

# 步骤 3：配置环境变量
cp .env.example .env
vim .env   # 设置 DEEPSEEK_API_KEY、JWT_SECRET_KEY 等

# 步骤 4：构建并启动
docker compose up -d --build

# 步骤 5：验证部署
sleep 10
curl http://localhost:8000/health
# 期望输出: {"status":"ok"}

# 步骤 6：查看日志确认无错误
docker compose logs backend --tail 30
docker compose logs worker --tail 30

# 步骤 7：验证功能
curl http://localhost:3000          # 前端可达
curl -X POST http://localhost:8000/api/chat \
  -H 'Content-Type: application/json' \
  -d '{"message":"你好"}'            # API 可达
```

### 9.2 .env 配置说明

```bash
# === 必填项 ===
DEEPSEEK_API_KEY=sk-xxxxxxxxxxxxxxxxxxx   # DeepSeek API Key
JWT_SECRET_KEY=change-me-to-random-string  # JWT 签名密钥（生产环境必须改）

# === 数据库（默认值即可，Docker 内部网络无需修改）===
DATABASE_URL=postgresql://postgres:postgres@postgres:5432/knowledge_agent

# === 可选配置 ===
SEARCH_API_KEY=                           # Azure Bing Search API Key（Web 搜索）
LOG_LEVEL=INFO                            # 日志级别: DEBUG/INFO/WARNING/ERROR
ADMIN_USERNAME=admin                      # 初始管理员用户名
ADMIN_PASSWORD=admin123                   # 初始管理员密码（首次登录后修改）

# === 企业微信（可选）===
WECOM_CORP_ID=
WECOM_AGENT_ID=
WECOM_CORP_SECRET=
WECOM_NOTIFY_ENABLED=false

# === SSO（可选）===
OIDC_ISSUER=
OIDC_CLIENT_ID=
OIDC_CLIENT_SECRET=
```

### 9.3 验证清单

```bash
# 部署完成后逐项验证
echo "===== 部署验证清单 ====="

# 1. 所有容器运行中
docker ps | grep -E "platform-(frontend|backend|worker|postgres|redis)" | wc -l
# 期望: 5

# 2. 后端健康检查
curl -s http://localhost:8000/health | grep -q '"status":"ok"' && echo "✓ Backend OK" || echo "✗ Backend FAIL"

# 3. 前端可达
curl -s -o /dev/null -w "%{http_code}" http://localhost:3000 | grep -q 200 && echo "✓ Frontend OK" || echo "✗ Frontend FAIL"

# 4. 数据库
docker exec platform-postgres-1 pg_isready -U postgres > /dev/null 2>&1 && echo "✓ Database OK" || echo "✗ Database FAIL"

# 5. Redis
docker exec platform-redis-1 redis-cli ping | grep -q PONG && echo "✓ Redis OK" || echo "✗ Redis FAIL"

# 6. API 可用
curl -s -o /dev/null -w "%{http_code}" -X POST http://localhost:8000/api/chat \
  -H "Content-Type: application/json" \
  -d '{"message":"hello"}' | grep -q 200 && echo "✓ Chat API OK" || echo "✗ Chat API FAIL"

echo "===== 验证完成 ====="
```

---

## 10. 常见问题与故障处理

### 10.1 部署阶段

| 问题 | 原因 | 解决方法 |
|------|------|---------|
| Docker 镜像拉取超时 | Docker Hub 在中国被限速 | 配置 registry-mirrors |
| pip install 慢 | PyPI 默认源在国外 | `pip config set global.index-url https://pypi.tuna.tsinghua.edu.cn/simple` |
| PostgreSQL 无法启动 | 数据目录权限问题 | `chown -R 999:999 /data/pgdata` |
| 端口冲突 | 3000/8000 已被占用 | 修改 docker-compose.yml 端口映射 |

### 10.2 运行阶段

| 问题 | 原因 | 解决方法 |
|------|------|---------|
| 问答返回空 | DeepSeek API Key 无效或额度用尽 | 检查 .env 配置，验证 API Key |
| 文档处理卡住 | 子进程 OOM 被系统杀死 | 降低并发，增加 worker 内存限制 |
| 登录失败 | JWT Secret 变更 | 重新登录或清除浏览器 cookie |
| 前端白屏 | Node.js OOM | `NODE_OPTIONS="--max-old-space-size=2048"` |

### 10.3 容器重启命令

```bash
# 重启单个服务
docker compose restart backend

# 查看日志定位问题
docker compose logs backend --tail 100 -f

# 重新创建容器（加载最新环境变量）
docker compose down backend && docker compose up -d backend

# 完全重建（含构建）
docker compose up -d --build backend
```

---

## 附录：硬件推荐汇总

| 规模 | 团队人数 | 文档量 | 配置 | 预计费用 |
|------|---------|--------|------|---------|
| 入门 | ≤ 20 人 | ≤ 1,000 | 4 核 16G 100G SSD | ¥800-1,500/月（云）|
| 标准 | ≤ 50 人 | ≤ 10,000 | 8 核 32G 200G SSD | ¥1,500-3,000/月（云）|
| 中型 | ≤ 200 人 | ≤ 50,000 | 16 核 64G 500G SSD × 2 台 | ¥5,000-8,000/月（云）|
| 大型 | > 200 人 | > 50,000 | 集群方案（需定制） | 报价沟通 |

**云服务器推荐配置（阿里云 / 腾讯云）：**

| 配置 | 规格 | 参考月费 |
|------|------|---------|
| 入门 | 4C8G + 100G ESSD | ¥800-1,200 |
| 标准 | 8C16G + 200G ESSD | ¥1,500-2,500 |
| 推荐 | 8C32G + 500G ESSD | ¥2,500-4,000 |

---

*文档结束*
