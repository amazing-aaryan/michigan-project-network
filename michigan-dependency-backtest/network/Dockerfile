FROM node:24-bookworm-slim
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates chromium poppler-utils python3 python3-venv tzdata \
    && rm -rf /var/lib/apt/lists/*
RUN python3 -m venv /opt/forecast \
    && /opt/forecast/bin/pip install --no-cache-dir pymupdf==1.27.2 beautifulsoup4==4.14.3 playwright==1.58.0
WORKDIR /app
COPY . .
ENV PYTHONDONTWRITEBYTECODE=1 PATH="/opt/forecast/bin:${PATH}"
CMD ["npm", "start"]
