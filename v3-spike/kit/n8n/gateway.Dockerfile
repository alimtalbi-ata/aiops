# Build from repository root with an explicitly resolved Python base digest.
ARG PYTHON_BASE
FROM ${PYTHON_BASE}
ARG SOURCE_SHA
LABEL org.opencontainers.image.revision="${SOURCE_SHA}" io.aiops.scope="N8N_SYNTHETIC_LAB_INTAKE_ONLY"
COPY --chown=1000:1000 integration/n8n/v3/gateway.py /lab/gateway.py
USER 1000:1000
ENTRYPOINT ["python","-B","/lab/gateway.py"]
