FROM node:24-trixie-slim

LABEL org.opencontainers.image.source="https://github.com/GalindG/ZeraiME"
ENV DEBIAN_FRONTEND=noninteractive
ENV HOME=/tmp PYTHONPYCACHEPREFIX=/tmp/pycache RUFF_CACHE_DIR=/tmp/ruff
ENV NODE_PATH=/opt/quality/node_modules PATH=/opt/quality/node_modules/.bin:/opt/venv/bin:$PATH
ENV GOCACHE=/tmp/go-cache GOPATH=/tmp/go GOPROXY=off GOTOOLCHAIN=local CARGO_HOME=/tmp/cargo CARGO_NET_OFFLINE=true
ENV HYPOTHESIS_STORAGE_DIRECTORY=/tmp/hypothesis PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1

RUN apt-get -o Acquire::Retries=3 update && apt-get -o Acquire::Retries=3 install -y --no-install-recommends \
    ca-certificates python3 python3-venv python3-pytest python3-hypothesis python3-coverage \
    cmake make default-jdk-headless gcc g++ libc6-dev git jq ripgrep cppcheck shellcheck \
    chromium fonts-liberation fonts-noto-color-emoji sqlite3 rustc cargo golang-go php-cli ruby lua5.4 \
    && rm -rf /var/lib/apt/lists/* \
    && python3 -m venv --system-site-packages /opt/venv \
    && /opt/venv/bin/pip install --no-cache-dir ruff pytest-timeout

WORKDIR /opt/quality
RUN npm init -y >/dev/null && npm install --no-audit --no-fund \
    typescript@5 @biomejs/biome@2 html-validate@9 stylelint@16 \
    jsdom@26 acorn@8 playwright@1.56.1 && npm cache clean --force

COPY runner.py method_checks.py program_checks.py static_checks.py web_smoke.js browser_smoke.js web_ast.js \
     htmlvalidate.json stylelint.config.js /opt/quality/

RUN mkdir -p /workspace

USER node
ENTRYPOINT ["python3", "/opt/quality/runner.py"]
