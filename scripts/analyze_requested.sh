#!/usr/bin/env sh
set -eu

SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)
. "$SCRIPT_DIR/lib/auction_env.sh"

auction_init "$SCRIPT_DIR"
auction_run docs analyze-requested --config "$AUCTION_CONFIG" --excel "$AUCTION_PROJECT_ROOT/output/latest.xlsx"
