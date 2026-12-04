#!/bin/sh
# Start a virtual display for headed Chrome (TikTok), then run the worker.
# Replaces `xvfb-run`, which hangs forever when it is the container's PID 1
# (it waits for a SIGUSR1 from Xvfb that never arrives), so the worker never starts.
set -e

export DISPLAY="${DISPLAY:-:99}"
num="${DISPLAY#:}"
rm -f "/tmp/.X${num}-lock" "/tmp/.X11-unix/X${num}"

Xvfb "$DISPLAY" -screen 0 1280x1024x24 -nolisten tcp >/dev/null 2>&1 &

# Wait up to 10 s for the display socket; the worker still starts without it
# (only TikTok's headed browser needs it).
i=0
while [ ! -S "/tmp/.X11-unix/X${num}" ] && [ "$i" -lt 50 ]; do
  sleep 0.2
  i=$((i + 1))
done
[ -S "/tmp/.X11-unix/X${num}" ] || echo "warning: Xvfb did not start; TikTok headed mode will fail" >&2

exec python -m app.worker
