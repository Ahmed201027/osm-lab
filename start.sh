#!/usr/bin/env bash
# osm-lab: يشغّل البروكسي + الصفحة. الاستخدام: bash start.sh [عنوان الموديل]
set -u
cd "$(dirname "$0")" || exit 1

EP_FILE="$HOME/endpoint.txt"
EP="${1:-$(cat "$EP_FILE" 2>/dev/null || true)}"
if [ -z "${EP:-}" ]; then
  echo "محتاج عنوان الموديل مرة واحدة:  bash start.sh https://xxxx.trycloudflare.com/v1"
  exit 1
fi
echo "$EP" > "$EP_FILE"

pkill -f "python3 web.py" 2>/dev/null
sleep 1

export OSM_ENDPOINT="${OSM_ENDPOINT:-http://127.0.0.1:8091/v1}"
export OSM_BIN="${OSM_BIN:-$HOME/osm/osm}"
export OSM_RUNS="${OSM_RUNS:-$HOME/runs}"
export OSM_PORT="${OSM_PORT:-8000}"

if [ "$OSM_ENDPOINT" = "http://127.0.0.1:8091/v1" ]; then
  pkill -f proxy2.py 2>/dev/null
  sleep 1
  nohup python3 proxy2.py > "$HOME/proxy.log" 2>&1 &
  echo $! > "$HOME/proxy.pid"
  sleep 2
fi

nohup python3 web.py > "$HOME/web.log" 2>&1 &
echo $! > "$HOME/web.pid"
sleep 3
echo "APP=http://127.0.0.1:$OSM_PORT  MODEL=$OSM_ENDPOINT"
curl -s -m 6 -o /dev/null -w 'web=%{http_code}\n' "http://127.0.0.1:$OSM_PORT/api/health"
