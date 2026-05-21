#!/usr/bin/env sh
set -eu

SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)
. "$SCRIPT_DIR/lib/auction_env.sh"

auction_init "$SCRIPT_DIR"
auction_run cases import "$AUCTION_PROJECT_ROOT/input/cases.xlsx" --config "$AUCTION_CONFIG"
