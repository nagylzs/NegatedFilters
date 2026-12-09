#!/bin/sh
# Local test environment for the NegatedFilters plugin: Kanboard + PostgreSQL 17 in Docker.
# Usage: tests/env.sh up|seed|check|down|logs [n]|psql
# Environment: KANBOARD_IMAGE (default kanboard/kanboard:v1.2.58), NEGATEDFILTERS_TEST_PORT (8093).
set -e
cd "$(dirname "$(realpath "$0")")"

NET=negatedfilters-test
DB=negatedfilters-test-db
KB=negatedfilters-test
PORT=${NEGATEDFILTERS_TEST_PORT:-8093}
KANBOARD_IMAGE=${KANBOARD_IMAGE:-kanboard/kanboard:v1.2.58}
TOKEN=test-app-token

case "$1" in
up)
    docker network inspect $NET >/dev/null 2>&1 || docker network create $NET >/dev/null
    if ! docker ps -a --format '{{.Names}}' | grep -qx $DB; then
        docker run -d --name $DB --network $NET \
            -e POSTGRES_USER=kanboard -e POSTGRES_PASSWORD=kanboard -e POSTGRES_DB=kanboard \
            postgres:17 >/dev/null
    fi
    docker start $DB >/dev/null
    until docker exec $DB pg_isready -U kanboard -d kanboard >/dev/null 2>&1; do sleep 1; done
    if ! docker ps -a --format '{{.Names}}' | grep -qx $KB; then
        # Other plugins that extend the search (e.g. Group_assign) can be put into
        # tests/extra-plugins/<PluginName> (not in git); they are mounted too.
        EXTRA=""
        for d in extra-plugins/*/; do
            [ -d "$d" ] && EXTRA="$EXTRA -v $(realpath "$d"):/var/www/app/plugins/$(basename "$d"):ro"
        done
        # Production-like PHP settings, in the PHP configuration directory of the image.
        PHP_CONF_D=$(docker run --rm --entrypoint sh "$KANBOARD_IMAGE" -c 'ls -d /etc/php*/conf.d | head -n 1')
        # shellcheck disable=SC2086
        docker run -d --name $KB --network $NET $EXTRA \
            -e DATABASE_URL=postgres://kanboard:kanboard@$DB:5432/kanboard \
            -e API_AUTHENTICATION_TOKEN=$TOKEN \
            -e PLUGIN_INSTALLER=false \
            -v "$(realpath ..)":/var/www/app/plugins/NegatedFilters:ro \
            -v "$(realpath php-local.ini)":"$PHP_CONF_D"/zz-negatedfilters-test.ini:ro \
            -p 127.0.0.1:$PORT:80 \
            "$KANBOARD_IMAGE" >/dev/null
    fi
    docker start $KB >/dev/null
    # Old images have no healthcheck.php: wait for the login page (or its redirect).
    until curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:$PORT/ | grep -qE '^(200|302)$'; do sleep 1; done
    echo "Kanboard ($KANBOARD_IMAGE): http://127.0.0.1:$PORT/ (admin/admin), API token: $TOKEN"
    ;;
seed)
    python3 -I check.py "http://127.0.0.1:$PORT" "$TOKEN" --seed-only
    ;;
check)
    python3 -I check.py "http://127.0.0.1:$PORT" "$TOKEN"
    ;;
down)
    docker rm -f $KB $DB >/dev/null 2>&1 || true
    docker network rm $NET >/dev/null 2>&1 || true
    ;;
logs)
    docker logs --tail "${2:-50}" $KB
    ;;
psql)
    docker exec -it $DB psql -U kanboard kanboard
    ;;
*)
    echo "Usage: $0 up|seed|check|down|logs [n]|psql" >&2
    exit 2
    ;;
esac
