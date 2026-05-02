#!/usr/bin/env bash
set -euo pipefail

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

log_info()  { echo -e "${GREEN}[INFO]${NC} $1"; }
log_warn()  { echo -e "${YELLOW}[WARN]${NC} $1"; }
log_error() { echo -e "${RED}[ERROR]${NC} $1"; }

# --- Preflight checks ---
check_command() {
    if ! command -v "$1" &>/dev/null; then
        log_error "$1 未安装，请先安装 $1"
        exit 1
    fi
}

check_command docker
check_command git

if ! docker compose version &>/dev/null; then
    log_error "需要 Docker Compose V2"
    exit 1
fi

# --- Detect China network ---
if [ -z "${HF_ENDPOINT:-}" ]; then
    if curl -s --max-time 3 https://hf-mirror.com >/dev/null 2>&1; then
        export HF_ENDPOINT="https://hf-mirror.com"
        log_info "检测到中国网络，已设置 HF_ENDPOINT=https://hf-mirror.com"
    fi
fi

# --- Setup .env ---
if [ ! -f .env ]; then
    if [ -z "${DEEPSEEK_API_KEY:-}" ]; then
        log_warn "DEEPSEEK_API_KEY 未设置"
        echo -n "请输入你的 DeepSeek API Key: "
        read -rs DEEPSEEK_API_KEY
        echo
    fi
    echo "DEEPSEEK_API_KEY=${DEEPSEEK_API_KEY}" > .env
    log_info ".env 文件已创建"
else
    log_info ".env 文件已存在"
fi

# --- Check ports ---
check_port() {
    if lsof -ti :"$1" &>/dev/null 2>&1; then
        log_warn "端口 $1 已被占用，请停止占用进程后重试"
        return 1
    fi
}

check_port 5432 || exit 1
check_port 8000 || exit 1
check_port 3000 || exit 1

# --- Pull & Build ---
log_info "正在拉取镜像并构建服务..."
docker compose pull postgres 2>/dev/null || log_warn "postgres 镜像拉取失败，尝试从缓存构建"

log_info "构建后端..."
docker compose build backend 2>&1 | tail -5

log_info "构建前端..."
docker compose build frontend 2>&1 | tail -5

# --- Start ---
log_info "启动全部服务..."
docker compose up -d

# --- Wait for healthy ---
log_info "等待服务启动..."
for i in $(seq 1 30); do
    if curl -s --max-time 2 http://localhost:8000/health >/dev/null 2>&1; then
        log_info "后端服务已就绪 (http://localhost:8000)"
        break
    fi
    if [ "$i" -eq 30 ]; then
        log_error "后端启动超时，请检查日志: docker compose logs backend"
        exit 1
    fi
    sleep 2
done

for i in $(seq 1 15); do
    if curl -s --max-time 2 http://localhost:3000 >/dev/null 2>&1; then
        log_info "前端服务已就绪 (http://localhost:3000)"
        break
    fi
    if [ "$i" -eq 15 ]; then
        log_warn "前端启动超时，可能仍在编译"
    fi
    sleep 2
done

# --- Summary ---
echo ""
log_info "部署完成！"
echo ""
echo "  Frontend:  http://localhost:3000"
echo "  Admin:     http://localhost:3000/admin"
echo "  API:       http://localhost:8000"
echo "  Docs:      http://localhost:8000/docs"
echo ""
echo "  查看日志:  docker compose logs -f"
echo "  停止服务:  docker compose down"
echo ""
