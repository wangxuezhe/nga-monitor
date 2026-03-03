# NGA 回复监控 + Bark 推送

监控 NGA 论坛指定帖子中特定用户的新回复，通过 Bark 推送到 iPhone。

## 功能特点

- 支持同时监控多个帖子、多个用户
- 首次运行自动初始化，不推送历史消息
- SQLite 持久化已推送记录，重启不丢失、不重复推送
- 自动清理 30 天前的旧记录
- 连续出错时推送 Bark 告警

---

## 即将支持

- 安卓推送

---

## 快速开始

### 1. 获取 NGA Cookie

1. 浏览器登录 [bbs.nga.cn](https://bbs.nga.cn)
2. 打开开发者工具（F12）→ Network 标签
3. 随意点击一个帖子，找到对 `bbs.nga.cn` 的请求
4. 在 Request Headers 中复制 `Cookie` 的值
5. 关键字段是 `ngaPassportUid` 和 `ngaPassportCid`

### 2. 获取 Bark Key

1. iPhone 安装 [Bark App](https://apps.apple.com/app/bark-customed-notifications/id1403753865)
2. 打开 App，复制显示的 Key（或完整 URL 中 `/` 后的部分）

### 3. 获取监控信息

- **帖子 TID**：打开帖子，URL 中 `tid=` 后的数字，例如 `https://bbs.nga.cn/read.php?tid=12345678` → TID 是 `12345678`
- **用户 UID**：点击用户头像进入主页，URL 中 `uid=` 后的数字

### 4. 编辑配置文件

```bash
cp config.yaml data/config.yaml
# 编辑 data/config.yaml，填入 cookie、bark key、tid、uid
```

### 5. 运行

**方式一：直接运行**

```bash
pip install -r requirements.txt
python main.py --config data/config.yaml
```

**方式二：Docker（推荐，持续运行）**

```bash
mkdir -p data
cp config.yaml data/config.yaml
# 编辑 data/config.yaml

docker-compose up -d

# 查看日志
docker-compose logs -f
```

**Web 仪表盘**：Docker 部署后，监控服务会同时启动 Web 界面，默认端口 5000。访问 `http://localhost:5000` 可查看监控状态与最近推送记录。

---

## 部署到服务器

使用 `deploy.sh` 或 `deploy.ps1` 一键上传并重启：

**Linux / Mac / WSL / Git Bash：**
```bash
# 先修改 deploy.sh 中的 SERVER 和 REMOTE_PATH，或通过环境变量传入
export SERVER="root@your-server.com"
export REMOTE_PATH="/opt/nga-monitor"
./deploy.sh
```

**Windows PowerShell：**
```powershell
$env:SERVER = "root@your-server.com"
$env:REMOTE_PATH = "/opt/nga-monitor"
.\deploy.ps1
```

**首次部署**需在服务器上先创建 `data` 目录并配置：
```bash
ssh root@your-server.com
mkdir -p /opt/nga-monitor/data
# 将 config.yaml 复制到 data/ 并编辑填入 cookie、bark key 等
```

**Nginx 反向代理**（接入 WebTools 门户）：在 nginx 配置中添加：
```nginx
location /nga-monitor/ {
    proxy_pass http://127.0.0.1:5000/;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
}
```

---

## 配置说明

```yaml
nga:
  cookie: "ngaPassportUid=xxx; ngaPassportCid=xxx"  # 必填
  topics:
    - tid: "12345678"       # 帖子 ID，必填
      title: "帖子标题"      # 可选，显示在推送中
      watch_uids:
        - "11111111"        # 要监控的用户 UID
  poll_interval: 60         # 轮询间隔（秒），建议 ≥60

bark:
  server: "https://api.day.app"
  key: "YOUR_BARK_KEY"      # 必填
```

---

## 注意事项

- Cookie 有效期有限，失效后需重新获取（通常数天到数周）
- 轮询间隔建议 60 秒以上，避免频繁请求被 NGA 封禁
- 程序会在首次运行时只记录当前最新 pid，不推送历史回复
---

## 免责声明

- 本项目为个人开发的非官方工具，与 NGA 论坛及其运营方不存在任何隶属或合作关系。  
- 本项目仅对公开网页数据进行读取与整理，不对数据的实时性、完整性、准确性作出任何保证。  
- 本项目中涉及的「帖子监控」「Bark 推送」等功能，仅供学习研究与个人使用，不构成任何形式的投资建议或交易建议。  
- 使用本项目过程中产生的任何直接或间接损失（包括但不限于账号封禁、Cookie 失效、推送失败、投资亏损等），由使用者自行承担，项目作者不承担任何责任。  
- 使用者在部署和使用本项目时，应自行确保：
  - 已认真阅读并遵守 NGA 论坛的相关用户协议、使用条款及 robots/接口限制；
  - 不将本项目用于任何违法、侵权或违反平台规则的用途；  
  - 对自己保存和使用的 Cookie、Bark Key 等敏感信息采取充分的安全防护措施。

如您不同意上述任何条款，请不要使用或部署本项目。
