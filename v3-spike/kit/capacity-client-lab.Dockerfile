# Source-built bounded LAB runner; not a production image or a release BOM.
# Build using the exact local, already built product Worker image.
ARG WORKER_BASE
FROM ${WORKER_BASE}
ARG SOURCE_SHA
LABEL org.opencontainers.image.revision=${SOURCE_SHA} \
      io.aiops.scope="CAPACITY_CLIENT_DISPOSABLE_LAB_ONLY"
COPY app/policy /app/policy
COPY v3-spike/vertical /lab/vertical
COPY v3-spike/qa /lab/qa
ENV PYTHONPATH=/app:/lab/vertical:/lab/qa \
    PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /lab
RUN printf "%s\n" "$SOURCE_SHA" > /lab/source-sha
ENTRYPOINT ["python","/lab/qa/capacity_client_runner.py"]
CMD []
