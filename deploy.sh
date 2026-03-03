#!/bin/bash
# NGA Monitor 部署脚本 - 上传到服务器并重启容器
# 用法: ./deploy.sh  或  SERVER=user@host ./deploy.sh

set -e

# ========== 配置（可改为环境变量） ==========
SERVER="${SERVER:-root@your-server.com}"   # SSH 连接，如 root@192.168.1.100
REMOTE_PATH="${REMOTE_PATH:-/opt/nga-monitor}"  # 服务器上的项目目录

# 需要上传的文件
FILES=(
    "main.py"
    "nga_client.py"
    "storage.py"
    "bark_client.py"
    "web.py"
    "Dockerfile"
    "docker-compose.yml"
    "requirements.txt"
    "config.yaml"
)

echo "=========================================="
echo "  NGA Monitor 部署"
echo "  目标: $SERVER:$REMOTE_PATH"
echo "=========================================="

# 1. 创建远程目录
echo "[1/3] 创建远程目录..."
ssh "$SERVER" "mkdir -p $REMOTE_PATH"

# 2. 上传文件
echo "[2/3] 上传文件..."
for f in "${FILES[@]}"; do
    if [ -f "$f" ]; then
        scp "$f" "$SERVER:$REMOTE_PATH/"
        echo "  ✓ $f"
    else
        echo "  ⚠ 跳过 $f (文件不存在)"
    fi
done

# 3. 远程构建并重启
echo "[3/3] 构建并重启容器..."
ssh "$SERVER" "cd $REMOTE_PATH && docker compose down && docker compose build --no-cache && docker compose up -d"

echo ""
echo "部署完成！查看日志: ssh $SERVER 'cd $REMOTE_PATH && docker compose logs -f'"
