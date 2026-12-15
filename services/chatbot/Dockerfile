FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HF_HOME=/models TOKENIZERS_PARALLELISM=false
WORKDIR /srv
# CPU wheels by default; docker-compose.gpu.yml switches to the CUDA build
ARG TORCH_INDEX=https://download.pytorch.org/whl/cpu
COPY requirements.txt .
# CPU-only torch (the default wheel pulls ~2 GB of CUDA libraries the platform never uses)
RUN pip install --no-cache-dir torch==2.4.1 --index-url ${TORCH_INDEX} \
 && pip install --no-cache-dir -r requirements.txt
COPY app ./app
# /models is a named volume in docker-compose: the model is downloaded once, on first start.
RUN useradd --system --uid 10001 svc && mkdir /models && chown svc /models
USER svc
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=10s --start-period=120s --retries=5 CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health', timeout=9)"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
