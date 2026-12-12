FROM python:3.11-slim

WORKDIR /app

# Lightweight runtime matching Deliverable 1 (only pymongo needed -> fast clean-clone build)
RUN pip install --no-cache-dir "pymongo>=4.8.0,<5.0.0"

CMD ["sleep", "infinity"]
