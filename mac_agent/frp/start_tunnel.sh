#!/bin/bash
# KnowAgent SSH 隧道脚本 - 自动重连
# 用法: ./start_tunnel.sh [start|stop|status]

PASSWORD="Pisx@llo6"
REMOTE_HOST="122.51.102.102"
REMOTE_USER="root"
PID_FILE="/tmp/knowagent_tunnel.pid"

case "${1:-start}" in
  start)
    echo "启动 KnowAgent SSH 隧道..."
    nohup sshpass -p "$PASSWORD" ssh -o StrictHostKeyChecking=no \
      -o ServerAliveInterval=15 -o ServerAliveCountMax=3 \
      -o ExitOnForwardFailure=yes \
      -R 3009:localhost:3000 -R 8009:localhost:8000 \
      -NT "${REMOTE_USER}@${REMOTE_HOST}" > /tmp/tunnel.log 2>&1 &
    echo $! > "$PID_FILE"
    echo "隧道已启动 (PID: $!)"
    ;;
  stop)
    if [ -f "$PID_FILE" ]; then
      kill $(cat "$PID_FILE") 2>/dev/null
      rm -f "$PID_FILE"
    fi
    pkill -f "ssh.*knowagent.*tunnel" 2>/dev/null
    echo "隧道已停止"
    ;;
  status)
    if [ -f "$PID_FILE" ] && kill -0 $(cat "$PID_FILE") 2>/dev/null; then
      echo "隧道运行中 (PID: $(cat $PID_FILE))"
      sshpass -p "$PASSWORD" ssh -o StrictHostKeyChecking=no \
        -o ConnectTimeout=5 "${REMOTE_USER}@${REMOTE_HOST}" \
        "ss -tlnp | grep -E '3009|8009' | grep sshd" 2>/dev/null
    else
      echo "隧道未运行"
    fi
    ;;
esac
