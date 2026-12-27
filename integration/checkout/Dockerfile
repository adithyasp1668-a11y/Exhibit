FROM exibit-recovery:tests
USER root
RUN pip install --no-cache-dir SQLAlchemy==2.0.41 python-dotenv==1.1.1
COPY backend/app/ /srv/backend/app/
COPY faults/guard/delivery.py /srv/faults/guard/
COPY integration/checkout/bridge_offline.py /srv/
ENV PYTHONPATH=/srv/backend
USER 1000:1000
CMD ["python","-B","bridge_offline.py"]
