#!/usr/bin/env bash
# osm-lab: يشغّل الصفحة + النفق ويطبع اللينك. الاستخدام: bash start.sh [عنوان الموديل]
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
pkill -f "cloudflared" 2>/dev/null
sleep 1

export OSM_ENDPOINT="$EP"
export OSM_BIN="${OSM_BIN:-$HOME/osm/osm}"
export OSM_RUNS="${OSM_RUNS:-$HOME/runs}"
export OSM_PORT=8000
nohup python3 web.py > "$HOME/web.log" 2>&1 &
echo $! > "$HOME/web.pid"

ok=0
for i in $(seq 1 30); do
  if curl -fsS "http://127.0.0.1:8000/api/health" >/dev/null 2>&1; then ok=1; break; fi
  sleep 1
done
if [ "$ok" != "1" ]; then
  echo "الصفحة مش قامت. آخر اللوج:"
  tail -n 20 "$HOME/web.log"
  exit 1
fi

CF="$(command -v cloudflared || echo "$HOME/cf")"
if [ ! -x "$CF" ]; then echo "مفيش cloudflared في $CF"; exit 1; fi
nohup "$CF" tunnel --url http://127.0.0.1:8000 --no-autoupdate > "$HOME/cf.log" 2>&1 &

URL=""
for i in $(seq 1 45); do
  URL="$(grep -oE 'https://[a-z0-9-]+\.trycloudflare\.com' "$HOME/cf.log" 2>/dev/null | head -1)"
  [ -n "$URL" ] && break
  sleep 1
done
if [ -z "$URL" ]; then
  echo "النفق مش قام. آخر اللوج:"
  tail -n 20 "$HOME/cf.log"
  exit 1
fi

echo
echo "الصفحة شغالة: http://127.0.0.1:8000"
echo "اللينك: $URL"
