#!/bin/bash
# ── KnowAgent 仓库清理脚本 ──────────────────────────
# 用途: 删除临时文件、重复文档，提交并推送到 GitHub
# ──────────────────────────────────────────────────

set -e
cd "$(dirname "$0")"

echo "=== 1. 删除临时和重复文件 ==="
rm -f D:WindowsTempdp.sql
rm -f docs/indchill-creo-integration-sop.md
rm -f docs/windchill-creo-integration-sop.md
rm -rf docs/sop/
rm -rf .claude/

echo "=== 2. 检查 git 状态 ==="
git status --short

echo ""
echo "=== 3. 提交并推送 ==="
git add -A
git commit -m "chore: remove temp files and duplicate docs"
git push

echo ""
echo "✅ 完成"
