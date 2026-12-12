#!/usr/bin/env bash
# Backward-compatible alias for install.sh.
exec "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/install.sh" "$@"
