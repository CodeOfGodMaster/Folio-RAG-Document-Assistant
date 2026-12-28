FROM python:3.12-slim-bookworm AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    FOLIO_MODELS=/opt/folio/models OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1
WORKDIR /opt/folio
COPY requirements.txt ai-requirements.txt ./
RUN --mount=type=secret,id=build_ca,target=/run/build-ca.pem if [ -r /run/build-ca.pem ]; then export PIP_CERT=/run/build-ca.pem; fi; python -m pip install --no-cache-dir --retries 5 -r requirements.txt -r ai-requirements.txt
COPY local_ai.py ./
RUN --mount=type=secret,id=build_ca,target=/run/build-ca.pem if [ -r /run/build-ca.pem ]; then export SSL_CERT_FILE=/run/build-ca.pem; fi; python local_ai.py && python -c 'from local_ai import LocalAI; LocalAI()'
FROM runtime AS demo
COPY search.py demo.py ./
COPY static/index.html static/main.css static/main.js ./static/
COPY ["samples/Employee Handbook.pdf", "samples/Security Playbook.pdf", "samples/Travel and Expenses.pdf", "./samples/"]
RUN chmod -R a+rX /opt/folio
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=4s --start-period=45s --retries=3 \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=3)"]
CMD ["python", "-m", "uvicorn", "demo:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--no-proxy-headers", "--no-access-log", "--limit-concurrency", "20"]
