FROM python:3.12-slim
ENV LITELLM_LOCAL_MODEL_COST_MAP=True LLM_RATE_LIMIT_MAX_WAIT_SECONDS=0 LLM_REQUEST_TIMEOUT=40 HOME=/tmp PYTHONDONTWRITEBYTECODE=1
RUN --mount=type=secret,id=ca if [ -f /run/secrets/ca ]; then export PIP_CERT=/run/secrets/ca; fi; pip install --no-cache-dir holmesgpt==0.50.0 && pip check
COPY --chown=65534:65534 --chmod=0644 worker.py /worker.py
USER 65534:65534
ENTRYPOINT ["python","/worker.py"]
