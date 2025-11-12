FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# CMD tidak perlu ditulis di sini, karena sudah override di docker-compose
