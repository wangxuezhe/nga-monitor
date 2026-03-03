FROM python:3.11-slim

WORKDIR /app

# 使用虚拟环境，避免 "Running pip as root" 警告
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# 升级 pip 并安装依赖
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

COPY . .

# 数据目录挂载点（SQLite 数据库和日志）
VOLUME ["/app/data"]

ENV PYTHONUNBUFFERED=1

CMD ["python", "main.py", "--config", "/app/data/config.yaml"]
