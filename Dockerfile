# Web app + API for the agentic migration planner.
#   docker build -t migration-planner .
#   docker run -p 8000:8000 --env-file .env migration-planner        # http://localhost:8000
FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 PYTHONUTF8=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 \
    P1_RUNS_DIR=/app/runs
WORKDIR /app

COPY requirements-web.txt .
RUN pip install -r requirements-web.txt

COPY p1 ./p1
COPY web ./web
COPY data ./data
COPY run_p1.py ./

# Run as an unprivileged user; plan outputs go to a volume.
RUN useradd --create-home --uid 10001 planner && mkdir -p /app/runs && chown -R planner /app/runs
USER planner

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4)"
# One worker: runs live in this process's memory (background threads); FastAPI's thread pool serves requests.
CMD ["uvicorn", "web.server:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
