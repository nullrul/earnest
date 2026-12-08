ARG NODE=22.0.0
FROM node:${NODE}-bookworm-slim
COPY --from=ghcr.io/astral-sh/uv:0.9.18 /uv /usr/local/bin/uv
RUN apt-get update && apt-get install -y --no-install-recommends git make ca-certificates procps jq && rm -rf /var/lib/apt/lists/*
