#!/bin/bash
# 在服务器上运行：重启 nga-monitor 并提示 Nginx 配置
# 用法：ssh root@你的服务器 "bash -s" < server_setup.sh
# 或：scp server_setup.sh root@服务器:/tmp/ && ssh root@服务器 "bash /tmp/server_setup.sh"

set -e

REMOTE_PATH="${REMOTE_PATH:-/opt/nga-monitor}"

echo "=== NGA Monitor 服务器配置 ==="

# 检查 Nginx 是否已有 nga-monitor 配置
if ! grep -rq "nga-monitor" /etc/nginx/ 2>/dev/null; then
    echo "[提示] Nginx 尚未配置 /nga-monitor/，请在 WebTools 的 server 块中手动添加："
    echo ""
    echo "    location /nga-monitor/ {"
    echo "        proxy_pass http://127.0.0.1:5000/;"
    echo "        proxy_set_header Host \$host;"
    echo "        proxy_set_header X-Real-IP \$remote_addr;"
    echo "    }"
    echo ""
fi

# 重启 nga-monitor 容器
echo "[1/1] 重启 Docker 服务..."
cd "$REMOTE_PATH" || { echo "目录 $REMOTE_PATH 不存在，请先执行 deploy 上传"; exit 1; }
docker compose down
docker compose build --no-cache
docker compose up -d

echo ""
echo "完成！Web: http://你的域名/nga-monitor/ 或 http://服务器IP:5000"
echo "查看日志: docker compose logs -f"
