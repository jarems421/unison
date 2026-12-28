# Unison's trial server and app. NOT YET BUILT OR RUN: see deploy/README.md.
FROM node:22-slim AS app
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# The optional kernel. The server checks it against Python at startup and switches it off on any difference.
FROM rust:1-slim-bookworm AS kernel
RUN apt-get update && apt-get install -y --no-install-recommends python3
WORKDIR /src
COPY native native
RUN mkdir -p src/unison/routing/_native && (python3 native/build.py || echo 'No kernel: Python plans the same answers, big groups more slowly')

FROM python:3.13-slim-bookworm
ENV PYTHONPATH=/unison/src PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /unison
# Only `prepare` uses it, to read TfL's released change times
RUN pip install --no-cache-dir xlrd==2.0.2
COPY src src
COPY data/sources.txt data/sources.txt
COPY --from=app /app/dist frontend/dist
COPY --from=kernel /src/src/unison/routing/_native src/unison/routing/_native
RUN useradd --uid 1000 unison && mkdir -p data/raw data/processed data/run && chown -R unison data
USER unison
# Only the proxy can reach this port: compose.yaml does not publish it.
CMD ["python", "-m", "unison.web", "--host", "0.0.0.0", "--behind-proxy"]
