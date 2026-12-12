FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --uid 10001 --create-home shop
COPY main.py domain.py ./
COPY static ./static
USER 10001
EXPOSE 8000
HEALTHCHECK --interval=5s --timeout=2s --start-period=90s --retries=3 CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz',timeout=1).read()"
CMD ["uvicorn","main:app","--host","0.0.0.0","--port","8000","--no-proxy-headers","--no-access-log"]
