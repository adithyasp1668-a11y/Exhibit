FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# git reads the source code behind a service (see backend/app/tools/source.py)
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*

# Install the backend runtime dependencies (excluding heavy unused extras)
COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install -r backend/requirements.txt

# Copy only what the backend and the simulator need
COPY backend ./backend
COPY simulator ./simulator
COPY faults ./faults
COPY integration ./integration
# Saved results for the accuracy test under Reports
COPY eval ./eval
COPY docker-start.sh ./docker-start.sh
RUN chmod +x ./docker-start.sh

# Defaults of the hosted demo. A setting of the host with the same name wins.
ENV EXHIBIT_SOURCE_REPOS=customworks-checkout=arnavpaniya/CustomWorks \
    EXHIBIT_HOSTED_SANDBOX=1 \
    EXHIBIT_AI_FAILOVER=on

ENV PORT=10000 \
    EXHIBIT_SIMULATOR_URL=http://127.0.0.1:9900 \
    PROMETHEUS_URL=http://127.0.0.1:9900 \
    LOKI_URL=http://127.0.0.1:9900 \
    JAEGER_URL=http://127.0.0.1:9900 \
    KUBECONFIG=/app/simulator/kubeconfig.yaml \
    K8S_NAMESPACE=default \
    EXHIBIT_DB_PATH=/app/backend/exhibit.db \
    PYTHONPATH=/app/backend:/app

EXPOSE 10000

CMD ["./docker-start.sh"]
