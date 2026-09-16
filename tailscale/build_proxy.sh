#!/bin/bash
set -euo pipefail
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
export GOCACHE="$ROOT/build-cache" GOPATH="$ROOT/go-path" GOMAXPROCS=2 GOTOOLCHAIN=local
cd "$ROOT/proxy"
"$ROOT/go/bin/go" test -p 2 ./...
"$ROOT/go/bin/go" build -p 2 -trimpath -o "$ROOT/tailproxy" .
