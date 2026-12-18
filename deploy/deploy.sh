#!/usr/bin/env bash
# First install and every update:  bash deploy/deploy.sh      (run from the project root, where .env lives)
set -euo pipefail
cd "$(dirname "$0")/.."
[ -f .env ] || { echo "Create .env first:  cp .env.example .env && nano .env && chmod 600 .env"; exit 1; }
set -a; . ./.env; set +a
for v in SECRET_KEY MYSQL_PASSWORD MYSQL_ROOT_PASSWORD ADMIN_EMAIL ADMIN_PASSWORD; do
  [ -n "${!v:-}" ] || { echo "$v is empty in .env"; exit 1; }
done
[ "${#SECRET_KEY}" -ge 32 ] || { echo "SECRET_KEY must be at least 32 characters (openssl rand -hex 32)"; exit 1; }
net="${EDGE_NETWORK:-sampiksha_default}"
docker network inspect "$net" >/dev/null 2>&1 || { echo "Docker network '$net' not found. Run 'docker network ls', then set EDGE_NETWORK in .env to the network that the Sampiksha Caddy container uses."; exit 1; }
docker compose up -d --build
echo "Waiting for the API..."
for i in $(seq 1 40); do
  if docker compose exec -T backend python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/api/health')" >/dev/null 2>&1; then
    echo "Up (migrations applied). Next: add the site block from deploy/Caddyfile.snippet to Caddy and reload it."; docker compose ps; exit 0; fi
  sleep 3
done
echo "The API did not become healthy. Logs:"; docker compose logs --tail=60 backend; exit 1
