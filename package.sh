#!/usr/bin/env bash
set -euo pipefail

OUTPUT="${1:-platform-deploy.tar.gz}"
VERSION=$(git describe --tags --always 2>/dev/null || echo "snapshot")

log_info()  { echo -e "\033[0;32m[INFO]\033[0m $1"; }

log_info "打包部署包 v${VERSION}..."

tar -czf "${OUTPUT}" \
    --exclude=".git" \
    --exclude="node_modules" \
    --exclude="__pycache__" \
    --exclude=".pytest_cache" \
    --exclude="*.pyc" \
    --exclude=".DS_Store" \
    --exclude=".venv" \
    --exclude=".env" \
    --exclude="backend/.env" \
    backend/ \
    frontend/ \
    docker-compose.yml \
    deploy.sh \
    DEPLOY.md \
    CLAUDE.md \
    README.md 2>/dev/null || true

log_info "部署包已生成: ${OUTPUT} ($(du -h "${OUTPUT}" | cut -f1))"
echo ""
echo "  部署步骤:"
echo "  1. tar -xzf ${OUTPUT}"
echo "  2. cd workspace/knowagent"
echo "  3. bash deploy.sh"
echo ""
