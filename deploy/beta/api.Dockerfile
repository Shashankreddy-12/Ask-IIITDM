ARG PYTHON_IMAGE=python:3.11-slim-bookworm@sha256:239247b4474bd06f64928957080b8b3f0e6b889288c1d1c9cbe77ad489628254
FROM ${PYTHON_IMAGE}

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 TOKENIZERS_PARALLELISM=false \
    HOME=/tmp
WORKDIR /srv/ask

COPY apps/api/requirements.txt apps/api/requirements-retrieval.txt /tmp/requirements/
RUN python -m pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch==2.9.1+cpu \
    && python -m pip install --no-cache-dir -r /tmp/requirements/requirements-retrieval.txt \
    && python -m pip check

COPY apps/__init__.py apps/__init__.py
COPY apps/api/__init__.py apps/api/__init__.py
COPY apps/api/app apps/api/app
COPY scripts scripts
COPY deploy/staging/app.py deploy/staging/app.py
COPY deploy/beta/__init__.py deploy/beta/__init__.py
COPY deploy/beta/app.py deploy/beta/app.py
RUN install -d -o 10001 -g 10001 -m 0700 /var/lib/ask-iiitdm

USER 10001:10001
CMD ["python", "-m", "uvicorn", "deploy.beta.app:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--timeout-keep-alive", "5", "--no-proxy-headers", "--no-access-log", "--log-level", "warning"]
