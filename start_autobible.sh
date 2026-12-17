#!/data/data/com.termux/files/usr/bin/bash
ROOT="$HOME/autobible-ai"
cd "$ROOT" || exit 1

mkdir -p logs
PYTHON="$ROOT/.venv/bin/python"

echo "Stopping old AutoBible servers..."
pkill -f '[b]ackend.main' 2>/dev/null || true
pkill -f '[f]rontend_server.py' 2>/dev/null || true
sleep 2

echo "Starting unified AutoBible server..."

nohup env PYTHONPATH="$ROOT/backend:$ROOT" \
  "$PYTHON" -u -m backend.main \
  > "$ROOT/logs/backend.log" 2>&1 &

READY=0

for i in $(seq 1 40); do
    if curl -fsS --max-time 2 \
      http://127.0.0.1:8000/api/health >/dev/null &&
       curl -fsS --max-time 2 \
      http://127.0.0.1:8000/ >/dev/null; then
        READY=1
        break
    fi
    sleep 1
done

if [ "$READY" -ne 1 ]; then
    echo "STARTUP FAILED"
    tail -40 logs/backend.log
    exit 1
fi

echo
echo "================================"
echo " AUTOBIBLE AI IS RUNNING"
echo "================================"
echo
echo "Backend: ONLINE"
echo "Frontend: ONLINE"
echo "Address: http://127.0.0.1:8000/"
echo
