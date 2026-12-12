FROM python:3.13-slim AS video
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
RUN ffmpeg -hide_banner -loglevel error -f lavfi -i testsrc2=size=320x180:rate=15 -t 3 -c:v libx264 -pix_fmt yuv420p -movflags +faststart /demo.mp4
FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --uid 10001 --create-home shop
COPY main.py domain.py media_store.py s3_latency_proxy.py ./
COPY --from=video /demo.mp4 /app/demo.mp4
COPY static ./static
USER 10001
EXPOSE 8000
HEALTHCHECK --interval=5s --timeout=2s --start-period=90s --retries=3 CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz',timeout=1).read()"
CMD ["uvicorn","main:app","--host","0.0.0.0","--port","8000","--no-proxy-headers","--no-access-log"]
