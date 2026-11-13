FROM mcr.microsoft.com/playwright:v1.64.1-noble

ENV DEBIAN_FRONTEND=noninteractive
ENV NODE_PATH=/usr/local/lib/node_modules

RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 python3-pip default-jdk-headless gcc g++ git jq ripgrep \
    && rm -rf /var/lib/apt/lists/*

RUN npm install -g @biomejs/biome eslint html-validate stylelint prettier \
    jscodeshift jsdom acorn playwright@1.64.1

RUN pip3 install --no-cache-dir --break-system-packages ruff

WORKDIR /opt/quality
RUN npm init -y >/dev/null 2>&1 && \
    PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1 npm install --no-audit --no-fund \
    jsdom acorn playwright@1.64.1

COPY runner.py static_checks.py web_smoke.js browser_smoke.js web_ast.js \
     htmlvalidate.json stylelint.config.js /opt/quality/

RUN mkdir -p /workspace

ENTRYPOINT ["python3", "/opt/quality/runner.py"]
