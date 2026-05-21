#!/usr/bin/env sh
set -eu

SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)
. "$SCRIPT_DIR/lib/auction_env.sh"

auction_init "$SCRIPT_DIR"
auction_run run --config "$AUCTION_CONFIG" --analyze-requested
