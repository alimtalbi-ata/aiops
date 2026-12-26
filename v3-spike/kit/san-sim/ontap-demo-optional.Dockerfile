# Standalone optional ONTAP walkthrough. Never extends or depends on Enterprise OCI.
FROM python:3.13-slim
WORKDIR /opt/ontap-demo
# Normalize only packaged public assets, independent of the checkout umask.
COPY --chmod=0444 v3-spike/kit/san-sim/serve_optional_ontap_walkthrough.py ./
COPY --chmod=0444 v3-spike/kit/san-sim/observed_source_timeline.html ./
COPY --chmod=0444 v3-spike/kit/san-sim/gamma-storage-catalog.html ./
COPY --chmod=0444 v3-spike/kit/san-sim/gamma_storage_catalog.py ./
COPY --chmod=0444 v3-spike/kit/san-sim/multivendor_catalog.py ./
COPY --chmod=0444 v3-spike/kit/san-sim/serve_storage_catalog.py ./
COPY --chmod=0444 v3-spike/kit/san-sim/array-model.mjs ./
COPY --chmod=0444 v3-spike/kit/san-sim/nas-model.mjs ./
COPY --chmod=0444 v3-spike/kit/san-sim/storage-playback.mjs ./
COPY --chmod=0444 v3-spike/kit/san-sim/ontap-play.html ./
COPY --chmod=0444 v3-spike/kit/san-sim/gamma_observed_e17.js ./
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
USER 65534:65534
# Import snapshots the catalog and modules. Check the lazy timeline read as well.
RUN ["python", "-c", "import serve_optional_ontap_walkthrough as app; app.TIMELINE.read_bytes()"]
ENTRYPOINT ["python", "/opt/ontap-demo/serve_optional_ontap_walkthrough.py"]
