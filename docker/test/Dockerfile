# Backend test environment (Python 3.12, same base as app/backend/Dockerfile).
# Build + run through docker/test/run.sh; see docs/TESTING.md.
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*
COPY --from=backend requirements.txt /tmp/requirements.txt
COPY --from=root requirements-dev.txt /tmp/requirements-dev.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt -r /tmp/requirements-dev.txt \
    pylint==3.3.1 pytest-xdist==3.6.1
WORKDIR /work/app/backend
