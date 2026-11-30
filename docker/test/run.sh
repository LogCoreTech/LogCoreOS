#!/usr/bin/env bash
# Run a command in the backend test container with the repo mounted at /work.
#   docker/test/run.sh pytest -n 4 -q          # full suite (~2.5 min)
#   docker/test/run.sh pytest tests/test_x.py  # one file
#   docker/test/run.sh black --check .
#   docker/test/run.sh isort --check-only .
#   docker/test/run.sh pylint --disable=all --enable=E1120,E1121,E1123,E0602 .
#   LOGCORE_LAYER_DIR=/path/to/layer docker/test/run.sh pytest /layer/modules
#                                              # also mount a private layer at /layer
# Builds the image on first use (REBUILD=1 to force). Runs as your own uid and
# writes no bytecode/cache files, so the repo stays clean. Needs no local Python.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
IMAGE="logcoreos-test:dev"
if [[ "${REBUILD:-}" == "1" ]] || ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
    docker build -q -t "$IMAGE" -f "$ROOT/docker/test/Dockerfile" \
        --build-context backend="$ROOT/app/backend" --build-context root="$ROOT" \
        "$ROOT/docker/test" >/dev/null
fi
LAYER_ARGS=()
if [[ -n "${LOGCORE_LAYER_DIR:-}" ]]; then
    LAYER_ARGS=(-v "$(cd "$LOGCORE_LAYER_DIR" && pwd):/layer:ro" -e LAYER_PATH=/layer)
fi
exec docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 \
    "${LAYER_ARGS[@]}" -v "$ROOT:/work" -w /work/app/backend "$IMAGE" "$@"
