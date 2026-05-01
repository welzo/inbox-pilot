# ==============================================================
# Backend Dockerfile (Python 3.12 + FastAPI)
# ==============================================================
# Multi-purpose: used for both development (with volume mount)
# and production (with COPY).
# ==============================================================

FROM python:3.12-slim

# Prevents Python from writing .pyc files and enables real-time logging
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

# Install dependencies first (cached layer — only re-runs if requirements change)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

EXPOSE 8000

# Default command — overridden by docker-compose for development
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
