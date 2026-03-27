#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

echo "==> Building runtime image"
docker compose -f docker-compose.test.yaml build docparse-api

echo "==> Building test image"
docker compose -f docker-compose.test.yaml build docparse-api-test

echo "==> Running tests"
docker compose -f docker-compose.test.yaml up \
    --abort-on-container-exit \
    --exit-code-from docparse-api-test \
    --no-log-prefix
EXIT_CODE=$?

echo "==> Collecting generated examples"
mkdir -p docs/examples
TEST_CONTAINER_ID="$(docker compose -f docker-compose.test.yaml ps -q docparse-api-test)"
if [[ -n "${TEST_CONTAINER_ID}" ]]; then
    docker cp "${TEST_CONTAINER_ID}:/srv/docparse/docs/examples/." docs/examples/ || true
fi

echo "==> Cleaning up"
docker compose -f docker-compose.test.yaml down --remove-orphans

# Restore ownership of generated example files from root (container user) to
# the current host user so they can be committed and edited without sudo.
if [[ -d "docs/examples" ]]; then
    chown -R "$(id -u):$(id -g)" docs/examples
fi

exit $EXIT_CODE
