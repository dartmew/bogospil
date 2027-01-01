# syntax=docker/dockerfile:1

# 1. Собираем Mini App в статику (frontend/dist).
FROM node:22-alpine AS frontend-build
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# 2. Backend + VK-бот + собранный фронтенд в одном образе.
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app/backend
COPY backend/requirements-prod.txt ./
RUN pip install --no-cache-dir -r requirements-prod.txt
COPY backend/ ./
COPY --from=frontend-build /build/frontend/dist /app/frontend/dist
COPY deploy/entrypoint.sh /usr/local/bin/bogospil-entrypoint
RUN chmod +x /usr/local/bin/bogospil-entrypoint
EXPOSE 8000
ENTRYPOINT ["/usr/local/bin/bogospil-entrypoint"]
