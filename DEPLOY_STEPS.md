# 部署操作步骤

## 1. 环境准备

**服务器信息：**
- IP: `122.51.102.102`
- OS: CentOS 7
- 域名: `knowagent.com.cn` / `www.knowagent.com.cn`
- 部署路径: `/root/workspace/knowagent/`

**安装 Docker：**
```bash
# 安装 Docker（使用阿里云镜像）
yum install -y yum-utils
yum-config-manager --add-repo https://mirrors.aliyun.com/docker-ce/linux/centos/docker-ce.repo
yum install -y docker-ce docker-ce-cli containerd.io
systemctl enable docker
systemctl start docker

# 安装 Docker Compose 插件
curl -SL "https://github.com/docker/compose/releases/latest/download/docker-compose-$(uname -s)-$(uname -m)" -o /usr/local/bin/docker-compose
chmod +x /usr/local/bin/docker-compose

# Docker 镜像加速（中国网络）
cat > /etc/docker/daemon.json << 'EOF'
{
  "registry-mirrors": [
    "https://docker.m.daocloud.io",
    "https://dockerproxy.com"
  ]
}
EOF
systemctl restart docker
```

---

## 2. 部署应用

**部署包上传与解压：**
```bash
# 本地打包
cd /Users/maoliangliang/workspace/knowagent
bash package.sh

# 上传到服务器
scp platform-deploy.tar.gz root@122.51.102.102:/root/

# 服务器上解压
ssh root@122.51.102.102
mkdir -p /root/workspace/knowagent
tar -xzf /root/platform-deploy.tar.gz -C /root/workspace/knowagent
cd /root/workspace/knowagent
```

**环境变量配置（`/root/workspace/knowagent/.env`）：**
```ini
DEEPSEEK_API_KEY=sk-xxx
WECOM_CORP_ID=ww41c3e4ebfc7630fc
WECOM_AGENT_ID=1000002
WECOM_CORP_SECRET=xxx
WECOM_OAUTH_ENABLED=true
WECOM_OAUTH_CALLBACK_URL=https://knowagent.com.cn/api/auth/wecom/callback
WECOM_NOTIFY_ENABLED=true
PLATFORM_URL=https://www.knowagent.com.cn
JWT_SECRET_KEY=<随机生成>
NEXT_PUBLIC_API_URL=http://www.knowagent.com.cn
```

**添加 Swap（4GB 内存服务器构建时需要）：**
```bash
dd if=/dev/zero of=/swapfile bs=1M count=2048
chmod 600 /swapfile
mkswap /swapfile
swapon /swapfile
echo '/swapfile none swap sw 0 0' >> /etc/fstab
```

**构建与启动：**
```bash
cd /root/workspace/knowagent

# 构建镜像
docker build -t knowagent-backend:latest ./backend
docker build -t knowagent-frontend:latest ./frontend

# 启动所有服务
docker compose up -d
```

---

## 3. 端口映射

| 服务 | 容器端口 | 主机端口 | 说明 |
|------|---------|---------|------|
| PostgreSQL | 5432 | 5432 | 数据库 |
| Redis | 6379 | 不暴露 | 仅内部网络使用 |
| Backend API | 8000 | 8000 | FastAPI 后端 |
| Frontend | 3000 | 3000 | Next.js 前端 |

---

## 4. Nginx 反向代理配置

**配置文件 `/etc/nginx/conf.d/knowagent.conf`：**
```nginx
server {
    server_name  knowagent.com.cn www.knowagent.com.cn;
    client_max_body_size 100M;

    # Backend API 代理
    location /api/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 600s;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
    }

    # Frontend 代理
    location / {
        proxy_pass http://127.0.0.1:3000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
    }

    listen 443 ssl;
    ssl_certificate /etc/letsencrypt/live/knowagent.com.cn/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/knowagent.com.cn/privkey.pem;
    include /etc/letsencrypt/options-ssl-nginx.conf;
    ssl_dhparam /etc/letsencrypt/ssl-dhparams.pem;
}

# HTTP → HTTPS 重定向
server {
    listen 80;
    server_name knowagent.com.cn www.knowagent.com.cn;
    return 301 https://$host$request_uri;
}
```

---

## 5. HTTPS 证书（Let's Encrypt）

```bash
# 安装 certbot
yum install -y epel-release
yum install -y certbot python2-certbot-nginx

# 申请证书
certbot --nginx --register-unsafely-without-email --agree-tos \
  -d knowagent.com.cn -d www.knowagent.com.cn

# 证书路径
/etc/letsencrypt/live/knowagent.com.cn/fullchain.pem
/etc/letsencrypt/live/knowagent.com.cn/privkey.pem

# 自动续期（certbot 会自动添加 systemd timer）
```

---

## 6. 域名 DNS 配置

在域名注册商（腾讯云 DNSPod）添加两条 A 记录：

| 记录类型 | 主机记录 | 记录值 | TTL |
|---------|---------|-------|-----|
| A | `@` | `122.51.102.102` | 600 |
| A | `www` | `122.51.102.102` | 600 |

---

## 7. 云服务器安全组（腾讯云）

在腾讯云控制台 → 安全组中添加入站规则：

| 协议 | 端口 | 来源 | 说明 |
|------|------|------|------|
| TCP | 80 | 0.0.0.0/0 | HTTP |
| TCP | 443 | 0.0.0.0/0 | HTTPS |
| TCP | 22 | 0.0.0.0/0 | SSH |

---

## 8. 企业微信配置

**后台需要配置：**

1. **IP 白名单**（必须）
   - 路径：企业微信管理后台 → 管理后台 → 安全中心 → IP白名单
   - 添加 IP：`122.51.102.102`

2. **授权回调域名**（必须）
   - 路径：企业微信管理后台 → 应用管理 → 自建应用 → 网页授权及JS-SDK
   - 添加域名：`knowagent.com.cn`

---

## 9. 访问入口

| 用途 | 地址 |
|------|------|
| Web 端 | `https://www.knowagent.com.cn` |
| API 健康检查 | `https://www.knowagent.com.cn/api/health` |
| API 文档 | `https://www.knowagent.com.cn/docs` |
| 管理员登录 | 账号 `admin` / 密码 `admin123` |

---

## 10. 日常管理命令

```bash
# 查看服务状态
docker compose ps
docker compose logs backend --tail 50 -f

# 重启某个服务
docker compose up -d backend

# 重新构建并启动
docker compose build backend && docker compose up -d backend

# 停止所有服务
docker compose down

# 更新配置后重启（修改了 .env 需要重建容器）
docker compose up -d --build backend

# 证书自动续期测试
certbot renew --dry-run
```
