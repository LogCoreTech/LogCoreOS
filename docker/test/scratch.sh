#!/usr/bin/env bash
# A throwaway LogCore OS for looking at a change in a browser: the app (run
# from this checkout, inside the test image) plus its own PostgreSQL, on a port
# of your choice, with a brain folder that is NOT the real one.
#
#   docker/test/scratch.sh up            # http://localhost:8010
#   docker/test/scratch.sh restart       # restart the app only (after a module install or code change)
#   docker/test/scratch.sh logs
#   docker/test/scratch.sh psql          # a psql prompt on the scratch database
#   docker/test/scratch.sh down          # stop both; the data folder stays
#   docker/test/scratch.sh wipe-db       # drop the scratch database volume (stack must be down)
#
# Settings (environment):
#   SCRATCH_PORT=8010                    never 8000 (that is the real instance's port)
#   SCRATCH_DIR=~/.cache/lcos-scratch    holds brain/ (and dist/ if you build one there)
#   SCRATCH_NAME=lcos-scratch            container / volume name prefix (run two at once with two names)
#   LOGCORE_LAYER_DIR=/path/to/layer     also mount a private layer
#
# The frontend is served from $SCRATCH_DIR/dist when that folder exists
# (build one with: cd app/frontend && npx vite build --outDir "$SCRATCH_DIR/dist" --emptyOutDir),
# otherwise from app/frontend/dist.
# On first `up` an empty $SCRATCH_DIR/brain is filled with the repo's tracked
# brain files (the app needs USERS/_template to boot). Never point SCRATCH_DIR
# at a real brain: copy real data in if you need it.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
IMAGE="logcoreos-test:dev"
PORT="${SCRATCH_PORT:-8010}"
DIR="${SCRATCH_DIR:-$HOME/.cache/lcos-scratch}"
NAME="${SCRATCH_NAME:-lcos-scratch}"
PG_IMAGE="$(sed -n 's/^ *image: *\(postgres:[^ ]*\).*/\1/p' "$ROOT/docker/docker-compose.yml" | head -1)"

[[ "$PORT" != "8000" ]] || { echo "port 8000 belongs to the real instance; pick another" >&2; exit 1; }

start_app() {
    local layer=() dist=()
    if [[ -n "${LOGCORE_LAYER_DIR:-}" ]]; then
        layer=(-v "$(cd "$LOGCORE_LAYER_DIR" && pwd):/layer:ro" -e LAYER_PATH=/layer)
    fi
    if [[ -d "$DIR/dist" ]]; then
        dist=(-v "$DIR/dist:/work/app/frontend/dist:ro")
    fi
    docker run -d --name "$NAME-app" --network "$NAME" -p "127.0.0.1:$PORT:8000" \
        --user "$(id -u):$(id -g)" -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 \
        -e BRAIN_PATH=/data/brain -e SECRET_KEY="scratch-$(date +%s)-$RANDOM-not-a-real-key-000000" \
        -e DATABASE_URL="postgresql://postgres:scratch@pg:5432/postgres" \
        -e COOKIE_SECURE=false -e ALLOWED_ORIGINS="http://localhost:$PORT" \
        "${layer[@]}" "${dist[@]}" -v "$DIR/brain:/data/brain" -v "$ROOT:/work:ro" \
        -w /work/app/backend "$IMAGE" uvicorn main:app --host 0.0.0.0 --port 8000 >/dev/null
}

case "${1:-}" in
up)
    docker image inspect "$IMAGE" >/dev/null 2>&1 || "$ROOT/docker/test/run.sh" true
    mkdir -p "$DIR/brain"
    if [[ -z "$(ls -A "$DIR/brain")" ]]; then
        git -C "$ROOT" archive HEAD brain | tar -x -C "$DIR"
    fi
    docker network inspect "$NAME" >/dev/null 2>&1 || docker network create "$NAME" >/dev/null
    if ! docker inspect "$NAME-pg" >/dev/null 2>&1; then
        docker run -d --name "$NAME-pg" --network "$NAME" --network-alias pg \
            -v "$NAME-pgdata:/var/lib/postgresql/data" --shm-size 128m \
            -e POSTGRES_PASSWORD=scratch "${PG_IMAGE:-postgres:17-alpine}" >/dev/null
    else
        docker start "$NAME-pg" >/dev/null
    fi
    docker rm -f "$NAME-app" >/dev/null 2>&1 || true
    start_app
    for _ in $(seq 1 60); do
        if curl -sf --max-time 2 "http://localhost:$PORT/api/v1/health" >/dev/null 2>&1; then
            echo "scratch instance is up: http://localhost:$PORT  (brain: $DIR/brain)"; exit 0
        fi
        sleep 1
    done
    echo "the app did not become healthy; see: docker/test/scratch.sh logs" >&2; exit 1
    ;;
restart)
    docker restart "$NAME-app" >/dev/null && echo restarted
    ;;
logs)
    docker logs --tail "${2:-80}" "$NAME-app"
    ;;
psql)
    exec docker exec -it "$NAME-pg" psql -U postgres
    ;;
down)
    docker rm -f "$NAME-app" "$NAME-pg" >/dev/null 2>&1 || true
    docker network rm "$NAME" >/dev/null 2>&1 || true
    echo "stopped (data kept in $DIR and the $NAME-pgdata volume)"
    ;;
wipe-db)
    if docker inspect "$NAME-pg" >/dev/null 2>&1; then
        echo "stop it first: docker/test/scratch.sh down" >&2; exit 1
    fi
    docker volume rm "$NAME-pgdata" >/dev/null && echo "scratch database removed"
    ;;
*)
    sed -n '2,24p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 1
    ;;
esac
