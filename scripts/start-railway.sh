#!/usr/bin/env bash
set -euo pipefail

: "${AI_SERVICE_TOKEN:?AI_SERVICE_TOKEN must be configured}"
: "${REDIS_URL:?REDIS_URL must be configured}"
: "${AI_FEATURE_STORE_DIR:?AI_FEATURE_STORE_DIR must be configured}"
: "${AI_MODEL_DIR:?AI_MODEL_DIR must be configured}"

require_path() {
  local variable_name="$1"
  local configured_path="$2"
  local required_path="$3"
  if [[ "$configured_path" != "$required_path" ]]; then
    echo "$variable_name must be $required_path (received: $configured_path)" >&2
    exit 64
  fi
}

require_path "AI_FEATURE_STORE_DIR" "$AI_FEATURE_STORE_DIR" "/app/storage/user_data"
require_path "AI_MODEL_DIR" "$AI_MODEL_DIR" "/app/storage/models"
mkdir -p "$AI_FEATURE_STORE_DIR" "$AI_MODEL_DIR"

worker_pid=""
api_pid=""
tunnel_pid=""
tunnel_dir=""

stop_children() {
  trap - EXIT TERM INT
  if [[ -n "$worker_pid" ]]; then
    kill -TERM "$worker_pid" 2>/dev/null || true
  fi
  if [[ -n "$api_pid" ]]; then
    kill -TERM "$api_pid" 2>/dev/null || true
  fi
  if [[ -n "$tunnel_pid" ]]; then
    kill -TERM "$tunnel_pid" 2>/dev/null || true
  fi
  if [[ -n "$worker_pid" ]]; then
    wait "$worker_pid" 2>/dev/null || true
  fi
  if [[ -n "$api_pid" ]]; then
    wait "$api_pid" 2>/dev/null || true
  fi
  if [[ -n "$tunnel_pid" ]]; then
    wait "$tunnel_pid" 2>/dev/null || true
  fi
  if [[ -n "$tunnel_dir" ]]; then
    rm -rf -- "$tunnel_dir"
  fi
}

handle_signal() {
  stop_children
  exit 143
}

trap stop_children EXIT
trap handle_signal TERM INT

if [[ "${AI_REDIS_SSH_ENABLED:-false}" == "true" ]]; then
  umask 077
  tunnel_dir=$(mktemp -d /tmp/cobudget-ai-redis.XXXXXX)
  python -m app.core.redis_tunnel "$tunnel_dir" &
  tunnel_pid=$!
  ready=false
  for attempt in {1..30}; do
    if ! kill -0 "$tunnel_pid" 2>/dev/null; then
      echo "Private Redis tunnel exited before readiness" >&2
      exit 1
    fi
    if python -m app.core.redis_tunnel --check >/dev/null 2>&1; then
      ready=true
      break
    fi
    sleep 0.5
  done
  if [[ "$ready" != "true" ]]; then
    echo "Private Redis tunnel readiness failed" >&2
    exit 1
  fi
fi

python -m worker.worker &
worker_pid=$!

python -m app.serve &
api_pid=$!

set +e
children=("$worker_pid" "$api_pid")
if [[ -n "$tunnel_pid" ]]; then
  children+=("$tunnel_pid")
fi
wait -n "${children[@]}"
exit_status=$?
set -e

# A clean exit from either long-running process is still unexpected. Returning
# non-zero lets Railway apply the configured ON_FAILURE restart policy.
if [[ "$exit_status" -eq 0 ]]; then
  exit_status=1
fi

stop_children
exit "$exit_status"
