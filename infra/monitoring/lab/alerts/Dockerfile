FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 EXHIBIT_DB_PATH=/data/incidents.db K8S_NAMESPACE=boutique
WORKDIR /srv
RUN pip install --no-cache-dir fastapi==0.116.1 uvicorn==0.35.0 pydantic==2.11.7 python-dotenv==1.1.1 httpx==0.28.1 SQLAlchemy==2.0.41
COPY backend/app/ app/
COPY infra/monitoring/lab/alerts/receiver.py .
USER 65534:65534
CMD ["uvicorn", "receiver:app", "--host", "127.0.0.1", "--port", "8000"]
