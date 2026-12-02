#!/usr/bin/env bash
# Starts the local dev stack: LiveKit (4070, media 4071), the lecturer agent, and
# the web app (4072) if it is installed. Ctrl-C stops all of them.
#
#   dev/stack.sh            everything
#   dev/stack.sh --no-web   without the web app
#   dev/stack.sh --no-livekit   without LiveKit: the lecturer and the web app use the
#                           server in their .env.local files, such as LiveKit Cloud
#
# On Windows, use dev/stack.ps1.
set -euo pipefail
cd "$(dirname "$0")/.."

case "$(uname -s)" in
  MINGW* | MSYS* | CYGWIN*)
    echo "On Windows, use: powershell -ExecutionPolicy Bypass -File dev/stack.ps1" >&2
    exit 1
    ;;
esac

# Lessons are looked for in lessons/, then in the test lessons the checks use.
export CH_LESSONS_DIR="${CH_LESSONS_DIR:-$PWD/lessons:$PWD/dev/checks/lessons}"

web=1
livekit=1
for arg in "$@"; do
  case "$arg" in
    --no-web) web=0 ;;
    --no-livekit) livekit=0 ;;
    *) echo "unknown option: $arg" >&2; exit 2 ;;
  esac
done
[ -d web/node_modules ] || web=0

ports=()
[ $livekit = 1 ] && ports+=(4070 4071)
[ $web = 1 ] && ports+=(4072)
# (Written this way for the Mac's old bash, where an empty list is an error.)
for port in ${ports[@]+"${ports[@]}"}; do
  if lsof -nP -iTCP:"$port" -sTCP:LISTEN >/dev/null 2>&1; then
    echo "port $port is already in use ($(lsof -nP -iTCP:"$port" -sTCP:LISTEN | awk 'NR==2{print $1, $2}')). Is the stack already running?" >&2
    exit 1
  fi
done

pids=()
# Each server is started with its output sent through sed, not piped into it, so
# that $! is the server's own pid and stopping the stack really stops the servers.
cleanup() { kill "${pids[@]}" 2>/dev/null || true; pkill -TERM -P $$ 2>/dev/null || true; wait 2>/dev/null || true; }
trap cleanup EXIT INT TERM

if [ $livekit = 1 ]; then
  livekit-server --dev --bind 127.0.0.1 --config dev/livekit.yaml > >(sed -u 's/^/[livekit] /') 2>&1 &
  pids+=($!)
  for _ in $(seq 50); do
    curl -fsS http://127.0.0.1:4070 >/dev/null 2>&1 && break
    sleep 0.2
  done
fi

(cd agent && exec uv run python -m lecturer.agent dev --no-reload) > >(sed -u 's/^/[lecturer] /') 2>&1 &
pids+=($!)

if [ $web = 1 ]; then
  # Open rooms (any room name, the lesson from the link): this is a development stack.
  # Listening on this machine only.
  (cd web && CH_OPEN_ROOMS=1 exec pnpm dev --port 4072 --hostname 127.0.0.1) > >(sed -u 's/^/[web] /') 2>&1 &
  pids+=($!)
fi

echo "[stack] $([ $livekit = 1 ] && echo 'LiveKit ws://127.0.0.1:4070' || echo 'LiveKit from .env.local'), lecturer agent$([ $web = 1 ] && echo ', web http://localhost:4072') (Ctrl-C to stop)"
wait
