#!/usr/bin/env bash
# osm-lab: يشغّل llama-server + نفق ويطبع العنوان. التشغيل على كولاب/كاجل: bash model_start.sh
set -u
MODEL="${MODEL:-/content/m14.gguf}"
LLAMAC="${LLAMAC:-/content/llamac}"
CTX="${CTX:-8192}"
PORT="${PORT:-8080}"

python3 -m pip install -q nvidia-cuda-runtime-cu12 nvidia-cublas-cu12 >/dev/null 2>&1 || true
CUDALIB=$(python3 -c "import glob;print(':'.join(glob.glob('/usr/local/lib/python3*/dist-packages/nvidia/*/lib')))")
export LD_LIBRARY_PATH="$CUDALIB:$LLAMAC:/usr/local/cuda-13.0/compat:/usr/lib64-nvidia:${LD_LIBRARY_PATH:-}"

pkill -f llama-server 2>/dev/null; pkill -f cloudflared 2>/dev/null; sleep 2
nohup "$LLAMAC/llama-server" -m "$MODEL" -ngl 99 --jinja -c "$CTX" --host 127.0.0.1 --port "$PORT" > /tmp/ls.log 2>&1 &
for i in $(seq 1 90); do
  sleep 2
  curl -fsS -m 3 "http://127.0.0.1:$PORT/v1/models" >/dev/null 2>&1 && break
done
echo -n "GPU_MiB="; nvidia-smi --query-gpu=memory.used --format=csv,noheader 2>/dev/null | head -1
nohup cloudflared tunnel --url "http://127.0.0.1:$PORT" --no-autoupdate > /tmp/cf.log 2>&1 &
EP=""
for i in $(seq 1 40); do
  sleep 2
  EP=$(grep -oE 'https://[a-z0-9-]+[.]trycloudflare[.]com' /tmp/cf.log | head -1)
  [ -n "${EP:-}" ] && break
done
if [ -z "${EP:-}" ]; then echo "TUNNEL_FAILED"; exit 1; fi
echo "$EP/v1" > "$HOME/endpoint.txt"
echo "ENDPOINT=$EP/v1"
