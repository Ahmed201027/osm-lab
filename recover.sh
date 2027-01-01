#!/usr/bin/env bash
set -u
cd /workspaces/osm-lab || exit 1
EP=$(cat "$HOME/endpoint.txt" 2>/dev/null || true)
if [ -z "${EP:-}" ]; then echo "مفيش ~/endpoint.txt — شغّل model_start.sh الأول"; exit 1; fi
if ! curl -fsS -m 6 "$EP/models" >/dev/null 2>&1; then
  echo "MODEL_DOWN $EP"
  echo "الموديل مش شغال. على كولاب/كاجل: bash model_start.sh ، وبعدها حدّث ~/endpoint.txt"
  exit 1
fi
bash start.sh "$EP"
sleep 2
curl -s -m 10 -o /dev/null -w 'app_code=%{http_code}\n' "http://127.0.0.1:${OSM_PORT:-8000}/api/health"
curl -s -m 8 "$EP/models" | head -c 90; echo
