#!/usr/bin/env bash
set -euo pipefail
umask 077

origin=${1:-}
if [[ ! "$origin" =~ ^https://[a-z0-9-]+\.vercel\.run$ ]]; then
    echo "Expected the HTTPS URL of the Vercel Sandbox." >&2
    exit 2
fi

app="$HOME/forgeclip-app"
data="$HOME/forgeclip-data"
mkdir -p "$data"
cd "$app"

export PATH="$HOME/forgeclip-tools/node_modules/.bin:$PATH"
export PEAKCUT_HOST=0.0.0.0 PEAKCUT_PORT=8765 PEAKCUT_PUBLIC_URL="$origin"
export PEAKCUT_DATA="$data" PEAKCUT_ACCOUNTS=1 PEAKCUT_UPDATE_CHECK=0
export PEAKCUT_AUTO_RELOAD=0 PEAKCUT_RELEASE_NOTICE=0
export PEAKCUT_JOB_WORKERS=1 PEAKCUT_MAX_JOBS_PER_USER=1 PEAKCUT_MAX_LIVE=1
export PEAKCUT_MAX_UPLOAD_MB=256 PEAKCUT_MAX_VIDEO_HOURS=2 PEAKCUT_MAX_USER_GB=2

# A few requests can try to wake the same sandbox. Only one can start its studio.
exec flock -n "$data/server.lock" "$app/.venv/bin/python" -m studio.server >> "$data/server.log" 2>&1
