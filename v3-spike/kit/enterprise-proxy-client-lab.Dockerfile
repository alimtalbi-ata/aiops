# Disposable owner/replay appliance, never a production image.
ARG WORKER_BASE
FROM ${WORKER_BASE}
ARG SOURCE_SHA
LABEL org.opencontainers.image.revision=${SOURCE_SHA} \
      io.aiops.scope="ENTERPRISE_PROXY_DISPOSABLE_LAB_ONLY"
COPY app/policy /app/policy
COPY v3-spike/vertical /lab/vertical
COPY v3-spike/qa /lab/qa
ENV PYTHONPATH=/app:/lab/vertical:/lab/qa \
    PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /lab
RUN printf '%s\n' "$SOURCE_SHA" > /lab/source-sha
USER 1000:1000
ENTRYPOINT ["python","/lab/qa/enterprise_proxy_product_worker_campaign.py"]
CMD []
