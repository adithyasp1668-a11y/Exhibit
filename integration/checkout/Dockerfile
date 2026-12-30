ARG DEPS=online
FROM exibit-recovery:tests AS online
USER root
RUN pip install --no-cache-dir SQLAlchemy==2.0.41 python-dotenv==1.1.1

# Reuse only dependencies from a previously successful local bridge image.
# The shipping binary and adapter always come from the current recovery build.
FROM exibit-recovery:tests AS offline
USER root
RUN --mount=type=bind,from=exibit-bridge:tests,source=/usr/local/lib/python3.12/site-packages,target=/cache \
    cp -r /cache/sqlalchemy /cache/*-2.0.41.dist-info /cache/greenlet /cache/greenlet-*.dist-info \
          /cache/dotenv /cache/python_dotenv-1.1.1.dist-info /usr/local/lib/python3.12/site-packages/ && \
    python -B -c "import sqlalchemy, dotenv, importlib.metadata as m; assert sqlalchemy.__version__ == '2.0.41' and m.version('python-dotenv') == '1.1.1'"

FROM ${DEPS}
COPY backend/app/ /srv/backend/app/
COPY faults/guard/delivery.py /srv/faults/guard/
COPY integration/checkout/bridge_offline.py /srv/
ENV PYTHONPATH=/srv/backend
USER 1000:1000
CMD ["python","-B","bridge_offline.py"]
