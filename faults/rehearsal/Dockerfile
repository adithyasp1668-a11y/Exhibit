ARG CHECKOUT_IMAGE
FROM ${CHECKOUT_IMAGE} AS checkout
FROM exibit-recovery:lab
COPY --from=checkout /server /checkout
COPY probe.py /srv/probe.py
CMD ["python", "probe.py"]
