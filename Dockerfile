# ----- Stage 1: Build Tailwind CSS -----
FROM node:20-slim AS frontend-builder
WORKDIR /build
COPY package.json package-lock.json tailwind.config.js ./
COPY static/css/input.css static/css/input.css
COPY templates/ templates/
RUN npm ci && npm run build:css

# ----- Stage 2: Python runtime -----
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# System dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Create non-root user
RUN groupadd -r mojanebi && useradd -r -g mojanebi -d /app -s /sbin/nologin mojanebi

WORKDIR /app

# Install Python dependencies
COPY pyproject.toml ./
RUN pip install --no-cache-dir .

# Copy project
COPY . .

# Copy built CSS from frontend stage
COPY --from=frontend-builder /build/static/css/output.css static/css/output.css

# Collect static files with placeholder build env vars
RUN DATABASE_URL=postgres://dummy:dummy@localhost:5432/dummy \
    REDIS_URL=redis://localhost:6379/0 \
    SECRET_KEY=build-placeholder-secret-key-12345 \
    python manage.py collectstatic --noinput

# Switch to non-root user
USER mojanebi

EXPOSE 8000

CMD ["sh", "-c", "gunicorn config.wsgi:application --bind 0.0.0.0:${PORT:-8000} --workers 3"]

