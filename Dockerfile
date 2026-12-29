# AgentGuard in front of the official MCP filesystem server. Only the folder mounted at /work is reachable.
FROM node:24-trixie-slim AS server
RUN npm install --prefix /opt/mcp --ignore-scripts --no-audit --no-fund @modelcontextprotocol/server-filesystem@2.6.0

FROM python:3.13-slim-trixie
RUN apt-get update && apt-get install -y --no-install-recommends libatomic1 && rm -rf /var/lib/apt/lists/*
COPY --from=server /usr/local/bin/node /usr/local/bin/node
COPY --from=server /opt/mcp /opt/mcp
WORKDIR /app
COPY pyproject.toml ./
COPY src ./src
COPY policy.filesystem.yaml ./
RUN pip install --no-cache-dir . && useradd --uid 1000 app && mkdir /work /logs && chown app /logs
USER app
ENTRYPOINT ["agentguard", "--policy", "/app/policy.filesystem.yaml", "--log", "/logs/audit.jsonl", "--", \
  "node", "/opt/mcp/node_modules/@modelcontextprotocol/server-filesystem/dist/index.js", "/work"]
