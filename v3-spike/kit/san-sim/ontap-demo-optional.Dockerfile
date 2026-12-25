# Standalone optional ONTAP walkthrough. Never extends or depends on Enterprise OCI.
FROM python:3.13-slim
WORKDIR /opt/ontap-demo
COPY v3-spike/kit/san-sim/serve_optional_ontap_walkthrough.py ./
COPY v3-spike/kit/san-sim/observed_source_timeline.html ./
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
USER 65534:65534
ENTRYPOINT ["python", "/opt/ontap-demo/serve_optional_ontap_walkthrough.py"]
