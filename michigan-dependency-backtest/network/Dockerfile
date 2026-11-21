FROM node:24-bookworm-slim
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates poppler-utils python3 tzdata \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY . .
ENV PYTHONDONTWRITEBYTECODE=1
CMD ["npm", "start"]
