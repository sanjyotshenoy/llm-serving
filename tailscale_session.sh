#!/bin/bash
set -euo pipefail
umask 077
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
exec "$ROOT/tailscale/tailproxy" --state "$ROOT/tailscale/private/node" "$@"
