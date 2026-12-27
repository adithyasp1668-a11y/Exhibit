FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
RUN pip install --no-cache-dir fastapi==0.116.1 uvicorn==0.35.0 httpx==0.28.1 pydantic==2.11.7 cryptography==46.0.5 grpcio==1.76.0 grpcio-tools==1.76.0
COPY demo.proto LICENSE ./
RUN python -m grpc_tools.protoc -I. --python_out=. demo.proto
COPY journal.py delivery.py retry.py adapter.py observations.py ./
USER 1000:1000
CMD ["uvicorn","adapter:start","--factory","--host","127.0.0.1","--port","8765","--no-access-log"]
