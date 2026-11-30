#!/usr/bin/env bash
# Run a command in the backend test container with the repo mounted at /work.
#   docker/test/run.sh pytest -n 4 -q          # full suite (~2.5 min)
#   docker/test/run.sh pytest tests/test_x.py  # one file
#   docker/test/run.sh black --check .
#   docker/test/run.sh isort --check-only .
#   docker/test/run.sh pylint --disable=all --enable=E1120,E1121,E1123,E0602 .
#   LOGCORE_LAYER_DIR=/path/to/layer docker/test/run.sh python -m pytest -p conftest /layer/modules
#                                              # also mount a private layer at /layer
# Builds the image on first use (REBUILD=1 to force). Runs as your own uid and
# writes no bytecode/cache files, so the repo stays clean. Needs no local Python.
#
# pytest / python runs also get a throwaway PostgreSQL (same image as
# docker-compose.yml, data in memory, gone when the run ends); the suite reads
# its address from TEST_DATABASE_URL and makes one database per worker.
# WITH_DB=1 forces it for another command, WITH_DB=0 skips it.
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

WITH_DB="${WITH_DB:-}"
if [[ -z "$WITH_DB" ]]; then
    case "${1:-}" in pytest|python|python3) WITH_DB=1 ;; *) WITH_DB=0 ;; esac
fi
DB_ARGS=()
if [[ "$WITH_DB" == "1" ]]; then
    PG_IMAGE="$(sed -n 's/^ *image: *\(postgres:[^ ]*\).*/\1/p' "$ROOT/docker/docker-compose.yml" | head -1)"
    RUN_ID="lcos-test-$$-$RANDOM"
    cleanup() {
        docker rm -f "$RUN_ID-pg" >/dev/null 2>&1 || true
        docker network rm "$RUN_ID" >/dev/null 2>&1 || true
    }
    trap cleanup EXIT
    docker network create "$RUN_ID" >/dev/null
    # Durability off + data on tmpfs: this server only lives for one test run.
    docker run -d --rm --name "$RUN_ID-pg" --network "$RUN_ID" --network-alias pg \
        --tmpfs /var/lib/postgresql/data:rw,size=1g --shm-size 256m \
        -e POSTGRES_PASSWORD=test "${PG_IMAGE:-postgres:17-alpine}" \
        -c fsync=off -c synchronous_commit=off -c full_page_writes=off \
        -c max_connections=200 >/dev/null
    for _ in $(seq 1 60); do
        # The image starts a temporary server during init; wait for the real one on TCP.
        if docker exec "$RUN_ID-pg" pg_isready -q -h 127.0.0.1 -U postgres 2>/dev/null; then
            READY=1; break
        fi
        sleep 0.5
    done
    [[ "${READY:-}" == "1" ]] || { echo "test PostgreSQL did not start" >&2; exit 1; }
    DB_ARGS=(--network "$RUN_ID" -e "TEST_DATABASE_URL=postgresql://postgres:test@pg:5432/postgres")
fi
docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 \
    "${LAYER_ARGS[@]}" "${DB_ARGS[@]}" -v "$ROOT:/work" -w /work/app/backend "$IMAGE" "$@"
