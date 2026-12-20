FROM mcr.microsoft.com/playwright:v1.64.1-noble

LABEL org.opencontainers.image.source="https://github.com/GalindG/ZeraiME"
ENV DEBIAN_FRONTEND=noninteractive
ENV HOME=/tmp PYTHONPYCACHEPREFIX=/tmp/pycache RUFF_CACHE_DIR=/tmp/ruff
ENV NODE_PATH=/usr/local/lib/node_modules
ENV GOCACHE=/tmp/go-cache GOPATH=/tmp/go GOPROXY=off CARGO_HOME=/tmp/cargo CARGO_NET_OFFLINE=true

RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 python3-pip python3-pytest python3-venv cmake default-jdk-headless gcc g++ git jq ripgrep \
    rustc cargo golang-go php-cli ruby lua5.4 \
    && rm -rf /var/lib/apt/lists/*

RUN npm install -g typescript @biomejs/biome eslint html-validate stylelint prettier \
    jscodeshift jsdom acorn playwright@1.64.1

RUN pip3 install --no-cache-dir --break-system-packages ruff

WORKDIR /opt/quality
RUN npm init -y >/dev/null 2>&1 && \
    PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1 npm install --no-audit --no-fund \
    jsdom acorn playwright@1.64.1

COPY runner.py static_checks.py web_smoke.js browser_smoke.js web_ast.js \
     htmlvalidate.json stylelint.config.js /opt/quality/

RUN mkdir -p /workspace

USER pwuser
ENTRYPOINT ["python3", "/opt/quality/runner.py"]
