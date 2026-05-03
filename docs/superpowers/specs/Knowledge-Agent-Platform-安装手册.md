# Knowledge Agent 平台系统安装手册

**文档编号：** INST-KAP-2026-001  
**版本：** V1.0  
**日期：** 2026-05-03

---

## 目录

1. [安装前准备](#1-安装前准备)
2. [快速安装（一键部署）](#2-快速安装一键部署)
3. [手动安装（分步部署）](#3-手动安装分步部署)
4. [配置验证](#4-配置验证)
5. [常见安装问题](#5-常见安装问题)

---

## 1. 安装前准备

### 1.1 硬件 checklist

在开始安装前，请确认服务器满足以下条件：

| 项目 | 要求 | 检查结果 |
|------|------|---------|
| CPU | ≥ 4 核 x86_64 | □ |
| 内存 | ≥ 16 GB | □ |
| 磁盘 | ≥ 100 GB SSD | □ |
| 操作系统 | Ubuntu 20.04+ / CentOS 7+ / Debian 11+ | □ |
| Docker | Docker Engine 24+ | □ |
| Docker Compose | Compose V2 插件 | □ |
| 网络 | 可访问外网（或已配置离线环境） | □ |

### 1.2 软件 checklist

| 项目 | 说明 | 检查结果 |
|------|------|---------|
| DeepSeek API Key | 用于大模型调用 | □ |
| JWT Secret | 用于 Token 签名（生产环境必改） | □ |
| 域名（可选） | 如需 HTTPS 访问 | □ |
| SSL 证书（可选） | 配置 HTTPS | □ |
| SEARCH_API_KEY（可选）| Web 搜索功能 | □ |

### 1.3 准备工作目录

```bash
# 创建安装目录
sudo mkdir -p /data/platform
sudo chown $USER:$USER /data/platform
cd /data/platform
```

---

## 2. 快速安装（一键部署）

如果已获得部署包，可使用一键部署脚本。

### 2.1 获取部署包

**方式 A：从源码构建**

```bash
# 克隆代码仓库
git clone <仓库地址> /data/platform
cd /data/platform

# 确认文件结构
ls -la
# 应包含：backend/ frontend/ docker-compose.yml .env.example deploy.sh 等
```

**方式 B：使用部署压缩包**

```bash
# 解压部署包
tar -xzf platform-deploy.tar.gz -C /data/platform
cd /data/platform

# 确认文件结构
ls -la
```

### 2.2 配置环境变量

```bash
# 复制环境变量模板
cp .env.example .env

# 编辑 .env 文件，填入必填项
vi .env
```

**必填配置：**

```bash
DEEPSEEK_API_KEY=sk-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx  # 填入真实的 API Key
JWT_SECRET_KEY=<生成一个随机字符串>                      # 生产环境必须修改
```

生成随机 JWT Secret：

```bash
# 方法1：使用 OpenSSL
openssl rand -hex 32

# 方法2：使用 Python
python3 -c "import secrets; print(secrets.token_hex(32))"
```

### 2.3 执行一键安装

```bash
# 运行部署脚本
bash deploy.sh
```

**部署脚本会自动执行以下操作：**

1. 检查 Docker 和 Docker Compose 是否安装
2. 检查 .env 文件中的必填配置
3. 构建 Docker 镜像
4. 启动所有服务
5. 等待服务就绪
6. 执行健康检查

### 2.4 验证安装

```bash
# 确认所有容器正常运行
docker compose ps

# 期望输出：
# NAME                    IMAGE                     STATUS   PORTS
# platform-backend-1      platform-backend          Up       :8000->8000/tcp
# platform-frontend-1     platform-frontend         Up       :3000->3000/tcp
# platform-postgres-1     pgvector/pgvector:pg16    Up       :5432->5432/tcp
# platform-redis-1        redis:7-alpine            Up       :6379->6379/tcp
# platform-worker-1       platform-worker           Up

# 检查后端健康状态
curl http://localhost:8000/health
# 期望输出: {"status":"ok"}

# 检查前端是否可达
curl -s -o /dev/null -w "HTTP %{http_code}\n" http://localhost:3000
# 期望输出: HTTP 200
```

---

## 3. 手动安装（分步部署）

如果一键部署失败，或需要了解每一步的细节，请按以下步骤操作。

### 3.1 安装 Docker

```bash
# ---- Ubuntu / Debian ----
sudo apt update && sudo apt install -y ca-certificates curl
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo apt update && sudo apt install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
sudo systemctl enable docker && sudo systemctl start docker

# ---- CentOS / RHEL ----
sudo yum install -y yum-utils
sudo yum-config-manager --add-repo https://download.docker.com/linux/centos/docker-ce.repo
sudo yum install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
sudo systemctl enable docker && sudo systemctl start docker

# ---- 验证安装 ----
docker --version       # 期望输出: Docker version 24.x+
docker compose version # 期望输出: Docker Compose version v2.x+
```

### 3.2 配置中国大陆镜像（如需要）

```bash
# Docker Hub 在中国大陆访问受限，必须配置镜像代理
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

# 重启 Docker 使配置生效
sudo systemctl restart docker

# 验证镜像配置
docker info | grep -A 5 "Registry Mirrors"
# 期望输出: 显示上面配置的镜像地址列表
```

### 3.3 获取项目文件

```bash
cd /data

# 方式 A：从 Git 仓库拉取
git clone <仓库地址> platform
cd platform

# 方式 B：从压缩包解压
tar -xzf /path/to/platform-deploy.tar.gz
cd platform

# 确认项目结构
ls -la
```

**项目文件结构：**

```
platform/
├── backend/
│   ├── Dockerfile
│   ├── .dockerignore
│   ├── requirements.txt
│   └── app/
│       ├── main.py
│       ├── config.py
│       ├── api/
│       ├── agent/
│       ├── auth/
│       ├── db/
│       ├── pipeline/
│       ├── rag/
│       ├── drawing/
│       └── wecom/
├── frontend/
│   ├── Dockerfile
│   ├── package.json
│   ├── next.config.js
│   └── app/
├── scripts/
│   └── process_document.py
├── docker-compose.yml
├── .env.example
├── deploy.sh
└── package.sh
```

### 3.4 配置环境变量

```bash
# 创建 .env 文件
cp .env.example .env

# 编辑配置
vi .env
```

**完整配置项说明：**

```bash
# ------------------------------
# 必填项
# ------------------------------

# DeepSeek API Key（大模型 API）
# 获取方式：https://platform.deepseek.com/api_keys
DEEPSEEK_API_KEY=sk-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx

# JWT 签名密钥（生产环境务必修改为随机字符串）
# 生成命令: openssl rand -hex 32
JWT_SECRET_KEY=your-random-secret-key-here-change-me


# ------------------------------
# 数据库配置（Docker Compose 环境通常无需修改）
# ------------------------------

DATABASE_URL=postgresql://postgres:postgres@postgres:5432/knowledge_agent


# ------------------------------
# 可选配置
# ------------------------------

# Bing Search API Key（启用 Web 搜索功能）
# 获取方式：Azure Portal → Bing Search 资源
SEARCH_API_KEY=

# 日志级别: DEBUG / INFO / WARNING / ERROR
LOG_LEVEL=INFO

# 初始管理员账号
ADMIN_USERNAME=admin
ADMIN_PASSWORD=admin123


# ------------------------------
# 企业微信配置（可选，不使用则留空）
# ------------------------------

WECOM_CORP_ID=
WECOM_AGENT_ID=
WECOM_CORP_SECRET=
WECOM_NOTIFY_ENABLED=false


# ------------------------------
# SSO 配置（可选，不使用则留空）
# ------------------------------

OIDC_ISSUER=
OIDC_CLIENT_ID=
OIDC_CLIENT_SECRET=


# ------------------------------
# 平台访问地址
# ------------------------------

# 前端访问地址，用于邀请链接等
PLATFORM_URL=http://localhost:3000
```

### 3.5 构建并启动服务

```bash
# 步骤 1：构建 Docker 镜像并后台启动
docker compose up -d --build

# 首次构建耗时约 3-10 分钟（取决于网络速度）
# backend 镜像：安装 Python 依赖
# frontend 镜像：npm install + npm run build
```

**如果网络较慢，可先配置 pip 和 npm 镜像：**

```bash
# pip 使用清华镜像（已在 Dockerfile 中配置）
# npm 使用淘宝镜像（如需）
```

### 3.6 等待服务就绪

```bash
# 方式 A：手动轮询
echo "等待服务启动..."
sleep 10
docker compose ps
curl http://localhost:8000/health

# 方式 B：持续跟踪日志
docker compose logs -f
# 看到以下日志表示启动完成：
# backend:  "Application startup complete."
# frontend: "Ready in xxx ms"
# postgres: "database system is ready to accept connections"
```

### 3.7 验证所有服务

```bash
echo "===== 部署验证 ====="

# 1. 容器数量验证
CONTAINER_COUNT=$(docker ps --filter "name=platform" --format '{{.Names}}' | wc -l)
echo "运行中容器数: $CONTAINER_COUNT（期望: 5）"

# 2. 后端健康检查
BACKEND_STATUS=$(curl -sf http://localhost:8000/health && echo "OK" || echo "FAIL")
echo "后端状态: $BACKEND_STATUS"

# 3. 前端可达性
FRONTEND_STATUS=$(curl -sf -o /dev/null -w "%{http_code}" http://localhost:3000)
echo "前端状态: HTTP $FRONTEND_STATUS（期望: 200）"

# 4. 数据库连接
DB_STATUS=$(docker exec $(docker ps -qf "name=postgres") pg_isready -U postgres 2>/dev/null && echo "OK" || echo "FAIL")
echo "数据库状态: $DB_STATUS"

# 5. Redis 连接
REDIS_STATUS=$(docker exec $(docker ps -qf "name=redis") redis-cli ping 2>/dev/null)
echo "Redis 状态: $REDIS_STATUS（期望: PONG）"

# 6. API 接口验证
API_STATUS=$(curl -sf -X POST http://localhost:8000/api/chat \
  -H "Content-Type: application/json" \
  -d '{"message":"hello"}' -o /dev/null -w "%{http_code}")
echo "Chat API: HTTP $API_STATUS"

echo ""
if [ "$BACKEND_STATUS" = "OK" ] && [ "$FRONTEND_STATUS" = "200" ] && [ "$DB_STATUS" = "OK" ] && [ "$REDIS_STATUS" = "PONG" ]; then
  echo "✅ 安装成功！所有服务运行正常。"
  echo "   访问地址: http://$(curl -s ifconfig.me 2>/dev/null || hostname -I | awk '{print $1}'):3000"
else
  echo "❌ 部分服务异常，请检查日志。"
fi
```

---

## 4. 配置验证

### 4.1 管理员登录

```bash
# 使用默认管理员账号登录
curl -X POST http://localhost:3000/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"admin123"}'

# 正常响应应包含 JWT token
# 期望: {"session":"eyJhbGciOiJIUzI1NiIs..."}
```

浏览器访问 `http://<服务器IP>:3000/login`，使用 admin / admin123 登录。

### 4.2 上传测试文档

登录系统后：

1. 点击左侧"文档管理"
2. 点击上传区域，选择一份 PDF 或 DOCX 文件
3. 等待状态从"处理中"变为"已就绪"

或使用命令行：

```bash
# 先获取 token
TOKEN=$(curl -s -X POST http://localhost:3000/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"admin123"}' | python3 -c "import sys,json;print(json.load(sys.stdin).get('session',''))")

# 上传文档
curl -X POST http://localhost:3000/api/documents/upload \
  -H "Cookie: session=$TOKEN" \
  -F "file=@/path/to/test.pdf"
```

### 4.3 测试问答功能

```bash
# 测试 API 问答
curl -X POST http://localhost:3000/api/chat \
  -H 'Content-Type: application/json' \
  -H "Cookie: session=$TOKEN" \
  -d '{"message":"你好，介绍一下这个系统"}'
```

或在浏览器中：

1. 点击左侧"智能问答"
2. 在输入框输入"你好"
3. 确认收到 AI 回复

### 4.4 测试图纸上传（可选）

```bash
curl -X POST http://localhost:3000/api/drawings/upload \
  -F "file=@/path/to/drawing.pdf"
```

---

## 5. 常见安装问题

### 5.1 Docker 相关问题

**Q：`docker: command not found`**

```bash
# Docker 未安装，执行安装
curl -fsSL https://get.docker.com | bash
sudo usermod -aG docker $USER
# 重新登录或 newgrp docker
```

**Q：`Cannot connect to the Docker daemon`**

```bash
# 检查 Docker 服务是否运行
sudo systemctl status docker

# 如果未运行，启动 Docker
sudo systemctl start docker
sudo systemctl enable docker

# 检查当前用户是否在 docker 组
groups $USER
# 如果不在 docker 组，添加后重新登录
sudo usermod -aG docker $USER
```

**Q：镜像拉取超时**

```bash
# 中国大陆常见问题，配置镜像代理
sudo mkdir -p /etc/docker
cat <<'EOF' | sudo tee /etc/docker/daemon.json
{
  "registry-mirrors": [
    "https://docker.m.daocloud.io",
    "https://hub-mirror.c.163.com",
    "https://mirror.ccs.tencentyun.com"
  ]
}
EOF
sudo systemctl restart docker
```

### 5.2 端口冲突

**Q：`port is already allocated`**

```bash
# 查看端口占用
lsof -i :3000
lsof -i :8000
lsof -i :5432

# 如果端口被占用，在 docker-compose.yml 中修改映射
# 例如将前端映射到 3100 端口：
#    ports:
#      - "3100:3000"
```

### 5.3 构建失败

**Q：pip install 失败**

```bash
# 检查 requirements.txt 是否存在
ls backend/requirements.txt

# 手动测试 pip 安装
cd backend
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
```

**Q：npm install 失败**

```bash
# 检查 package.json 是否存在
ls frontend/package.json

# 手动测试 npm 安装
cd frontend
npm install --registry=https://registry.npmmirror.com
```

### 5.4 数据库问题

**Q：数据库初始化失败**

```bash
# 查看数据库日志
docker compose logs postgres

# 确认数据目录权限
# 如果数据卷损坏，可以重建
docker compose down
docker volume rm platform_pgdata
docker compose up -d
# ⚠️ 注意：这会删除所有已有数据！
```

### 5.5 启动后服务不停重启

```bash
# 查看容器状态
docker compose ps

# 如果看到 "Restarting" 或 "Exit"，查看日志
docker compose logs 服务名

# 常见原因：
# 1. postgres 未就绪时 backend 启动 → 设置 depends_on condition: service_healthy
# 2. 内存不足 → 检查 free -h，给容器分配合适的内存限制
# 3. .env 配置错误 → 检查必填项
```

---

## 附录：安装速查

### 完整安装流程（Ubuntu 22.04）

```bash
# 1. 安装 Docker
curl -fsSL https://get.docker.com | bash
sudo usermod -aG docker $USER
# 重新登录或执行: newgrp docker

# 2. 配置镜像加速（中国大陆）
sudo mkdir -p /etc/docker
cat <<'EOF' | sudo tee /etc/docker/daemon.json
{"registry-mirrors":["https://docker.m.daocloud.io","https://hub-mirror.c.163.com"]}
EOF
sudo systemctl restart docker

# 3. 获取项目
cd /data
git clone <仓库地址> platform
# 或: tar -xzf platform-deploy.tar.gz
cd platform

# 4. 配置环境变量
cp .env.example .env
vi .env  # 填入 DEEPSEEK_API_KEY

# 5. 构建并启动
docker compose up -d --build

# 6. 验证
sleep 10 && curl http://localhost:8000/health

# 7. 登录验证
# 浏览器打开 http://服务器IP:3000
# 用户名: admin  密码: admin123
```

### 目录结构

```
安装目录: /data/platform/
配置文件: /data/platform/.env
Docker 数据: /var/lib/docker/volumes/platform_*
访问地址: http://服务器IP:3000
```

### 常用命令

```bash
docker compose up -d          # 启动
docker compose down           # 停止
docker compose logs -f        # 查看日志
docker compose restart        # 重启
docker compose ps             # 状态查看
curl localhost:8000/health    # 健康检查
```

---

*文档结束*
