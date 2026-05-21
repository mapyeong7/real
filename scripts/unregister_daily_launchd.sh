#!/usr/bin/env sh
set -eu

usage() {
    cat <<'USAGE'
Usage: scripts/unregister_daily_launchd.sh [--label LABEL]

Removes the daily auction launchd job.
Default label: com.passi.auction-tracker.daily
USAGE
}

LABEL=${AUCTION_LAUNCHD_LABEL:-com.passi.auction-tracker.daily}

while [ "$#" -gt 0 ]; do
    case "$1" in
        --label)
            if [ "$#" -lt 2 ]; then
                echo "--label requires a launchd label." >&2
                exit 2
            fi
            LABEL=$2
            shift 2
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            echo "Unknown option: $1" >&2
            usage >&2
            exit 2
            ;;
    esac
done

PLIST_PATH="$HOME/Library/LaunchAgents/$LABEL.plist"

launchctl bootout "gui/$(id -u)" "$PLIST_PATH" >/dev/null 2>&1 || true

if [ -f "$PLIST_PATH" ]; then
    rm "$PLIST_PATH"
    echo "launchd job removed: $LABEL"
else
    echo "launchd job plist not found: $PLIST_PATH"
fi
