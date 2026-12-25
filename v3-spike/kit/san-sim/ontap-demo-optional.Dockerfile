# Standalone optional ONTAP walkthrough. Never extends or depends on Enterprise OCI.
FROM python:3.13-slim
WORKDIR /opt/ontap-demo
COPY v3-spike/kit/san-sim/serve_optional_ontap_walkthrough.py ./
COPY v3-spike/kit/san-sim/observed_source_timeline.html ./
COPY v3-spike/kit/san-sim/gamma-storage-catalog.html ./
COPY v3-spike/kit/san-sim/gamma_storage_catalog.py ./
COPY v3-spike/kit/san-sim/multivendor_catalog.py ./
COPY v3-spike/kit/san-sim/serve_storage_catalog.py ./
COPY v3-spike/kit/san-sim/array-model.mjs ./
COPY v3-spike/kit/san-sim/nas-model.mjs ./
COPY v3-spike/kit/san-sim/storage-playback.mjs ./
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
USER 65534:65534
ENTRYPOINT ["python", "/opt/ontap-demo/serve_optional_ontap_walkthrough.py"]
