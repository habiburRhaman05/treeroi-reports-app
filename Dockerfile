FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN apt-get update && apt-get install -y --no-install-recommends libatomic1 && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir -r requirements.txt && playwright install --with-deps chromium
COPY . .
# Host defaults: listen on all addresses, Chromium without sandbox (runs as root in a container), saved audits, built reports and cache.db on the mounted disk.
# Keep ONE worker: fetch progress is held in memory. Set REPORT_PASSWORD and the API keys as environment variables on the host, not in a file.
ENV HOST=0.0.0.0 CHROMIUM_NO_SANDBOX=1 DATA_DIR=/data PYTHONUNBUFFERED=1
VOLUME /data
CMD ["python", "app.py"]
