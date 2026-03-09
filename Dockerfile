FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# 数据持久化目录
VOLUME ["/app/data"]

# SQLite 存到 /app/data 方便挂载
ENV LITE_AGENT_DB_PATH=/app/data/data.db
ENV HOST=0.0.0.0

EXPOSE 19820

CMD ["python3", "main.py"]
