#!/usr/bin/env bash
# Read-only check of the VPS before installing. Changes nothing. Run:  bash deploy/preflight.sh
echo "== OS / resources"; . /etc/os-release 2>/dev/null && echo "$PRETTY_NAME"; free -h | sed -n 1,2p; df -h / | tail -1
echo; echo "== Docker"; (docker --version && docker compose version) 2>&1 | head -2 || echo "docker missing"
echo; echo "== Listening ports (what Sampiksha and others already use)"; (ss -ltnp 2>/dev/null || netstat -ltnp) | awk 'NR==1||/LISTEN/' | cut -c1-120
echo; echo "== Web server"; for s in nginx apache2 caddy; do systemctl is-active --quiet $s 2>/dev/null && echo "$s: running"; done
echo; echo "== Running containers"; docker ps --format '{{.Names}}  {{.Ports}}' 2>/dev/null | head -20
echo; echo "== Docker networks (EDGE_NETWORK must be the one the Caddy container is on)"; docker network ls --format '{{.Name}}' | grep -v '^\(bridge\|host\|none\)$'
echo; echo "== Caddy container(s) and their networks"; for c in $(docker ps --format '{{.Names}}' | grep -i caddy); do echo "$c: $(docker inspect -f '{{range $k,$v := .NetworkSettings.Networks}}{{$k}} {{end}}' $c)"; done
echo; echo "== Ports 80/443 (should be Caddy)"; ss -ltn 2>/dev/null | grep -E ':(80|443) ' | head -3
