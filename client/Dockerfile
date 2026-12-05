FROM python:3.11-slim

WORKDIR /app

# Lightweight benchmark & data-loader runtime (only pymongo needed -> fast clean-clone build)
RUN pip install --no-cache-dir "pymongo>=4.8.0,<5.0.0"

CMD ["sleep", "infinity"]
