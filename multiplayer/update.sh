#!/bin/sh
# Run on the server inside a Git checkout. Local music and .env are preserved.
set -eu

cd "$(dirname "$0")/.."
git pull --ff-only
mkdir -p music
cd multiplayer
if [ ! -f .env ]; then
  echo 'Create multiplayer/.env from multiplayer/.env.example before deployment.' >&2
  exit 1
fi
docker compose -p last-fly-standing up -d --build --remove-orphans --wait --wait-timeout 120
docker compose -p last-fly-standing restart caddy
docker compose -p last-fly-standing ps
