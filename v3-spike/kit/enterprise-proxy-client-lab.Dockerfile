# Disposable owner/replay appliance, never a production image.
ARG WORKER_BASE
FROM ${WORKER_BASE}
ARG SOURCE_SHA
LABEL org.opencontainers.image.revision=${SOURCE_SHA} \
      io.aiops.scope="ENTERPRISE_PROXY_DISPOSABLE_LAB_ONLY"
COPY app/policy /app/policy
# Private reconciliation job only; action Owner receives no database credentials.
COPY app/core/main.py app/core/v3_e32_reconcile.py app/core/v3_e32_select.py app/core/v3_e32_run_source.py app/core/v3_e32_native_reconcile.py app/core/v3_n8n_admission.py /app/core/
COPY v3-spike/vertical /lab/vertical
COPY v3-spike/qa /lab/qa
ENV PYTHONPATH=/app:/lab/vertical:/lab/qa \
    PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /lab
RUN printf '%s\n' "$SOURCE_SHA" > /lab/source-sha
USER 1000:1000
# Fail before distribution if the retained owner entrypoint is not importable.
RUN python -c 'import n8n_source_integrated_diagnosis; from core.v3_n8n_admission import project_admission'
ENTRYPOINT ["python","/lab/qa/enterprise_proxy_product_worker_campaign.py"]
CMD []
