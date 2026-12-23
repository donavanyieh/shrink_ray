#!/bin/bash
set -eu
root="$(cd "$(dirname "$0")" && pwd)"
if [ "${1:-}" = "--preview" ]; then
  shift
  exec python3 "$root/examples/posy/preview.py" --open "$@"
fi
exec python3 "$root/examples/posy/app.py" --open "$@"
