#!/usr/bin/env sh
set -eu

SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)
. "$SCRIPT_DIR/lib/auction_env.sh"

auction_init "$SCRIPT_DIR"
auction_run import-notes "$AUCTION_PROJECT_ROOT/output/latest.xlsx" --config "$AUCTION_CONFIG"
