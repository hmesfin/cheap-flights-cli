FROM python:3.13-slim

LABEL maintainer="hmesfin"

# Set environment variables
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    dumb-init \
    && rm -rf /var/lib/apt/lists/*

# Create app directory
WORKDIR /app

# Install Python dependencies
COPY pyproject.toml ./
RUN pip install --no-deps -e . && \
    pip install -e ".[dev]"

# Copy application code
COPY src/ ./src/
COPY config.toml ./

# Create data directory for SQLite
RUN mkdir -p /data && chmod 777 /data

# Use dumb-init to handle signals properly
ENTRYPOINT ["dumb-init", "--"]

# Default command
CMD ["python", "-m", "flight_tickets.cli"]
