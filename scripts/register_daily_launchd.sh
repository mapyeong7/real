#!/usr/bin/env sh
set -eu

usage() {
    cat <<'USAGE'
Usage: scripts/register_daily_launchd.sh [--at HH:MM] [--with-docs] [--label LABEL]

Registers the daily auction run with macOS launchd.
Defaults: --at 09:00 --label com.passi.auction-tracker.daily
USAGE
}

SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)
. "$SCRIPT_DIR/lib/auction_env.sh"

AT="09:00"
WITH_DOCS=0
LABEL=${AUCTION_LAUNCHD_LABEL:-com.passi.auction-tracker.daily}

while [ "$#" -gt 0 ]; do
    case "$1" in
        --at)
            if [ "$#" -lt 2 ]; then
                echo "--at requires HH:MM." >&2
                exit 2
            fi
            AT=$2
            shift 2
            ;;
        --with-docs)
            WITH_DOCS=1
            shift
            ;;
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

if ! printf '%s\n' "$AT" | awk -F: 'NF == 2 && $1 ~ /^[0-9][0-9]$/ && $2 ~ /^[0-9][0-9]$/ && $1 >= 0 && $1 <= 23 && $2 >= 0 && $2 <= 59 { ok = 1 } END { exit ok ? 0 : 1 }'; then
    echo "--at must be HH:MM in 24-hour time." >&2
    exit 2
fi

auction_init "$SCRIPT_DIR"

HOUR=${AT%:*}
MINUTE=${AT#*:}
HOUR=$(printf '%s\n' "$HOUR" | sed 's/^0//; s/^$/0/')
MINUTE=$(printf '%s\n' "$MINUTE" | sed 's/^0//; s/^$/0/')
RUN_SCRIPT="$AUCTION_PROJECT_ROOT/scripts/run_daily.sh"
if [ "$WITH_DOCS" -eq 1 ]; then
    RUN_SCRIPT="$AUCTION_PROJECT_ROOT/scripts/run_with_docs.sh"
fi

LAUNCH_AGENTS_DIR="$HOME/Library/LaunchAgents"
PLIST_PATH="$LAUNCH_AGENTS_DIR/$LABEL.plist"
STDOUT_LOG="$AUCTION_PROJECT_ROOT/output/auction_daily.log"
STDERR_LOG="$AUCTION_PROJECT_ROOT/output/auction_daily.err.log"

escape_xml() {
    printf '%s' "$1" | sed \
        -e 's/&/\&amp;/g' \
        -e 's/</\&lt;/g' \
        -e 's/>/\&gt;/g' \
        -e 's/"/\&quot;/g' \
        -e "s/'/\&apos;/g"
}

mkdir -p "$LAUNCH_AGENTS_DIR" "$AUCTION_PROJECT_ROOT/output"

cat > "$PLIST_PATH" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>$(escape_xml "$LABEL")</string>
    <key>ProgramArguments</key>
    <array>
        <string>$(escape_xml "$RUN_SCRIPT")</string>
    </array>
    <key>WorkingDirectory</key>
    <string>$(escape_xml "$AUCTION_PROJECT_ROOT")</string>
    <key>EnvironmentVariables</key>
    <dict>
        <key>AUCTION_CONFIG</key>
        <string>$(escape_xml "$AUCTION_CONFIG")</string>
        <key>AUCTION_PYTHON</key>
        <string>$(escape_xml "$AUCTION_PYTHON_EXE")</string>
        <key>PYTHONUNBUFFERED</key>
        <string>1</string>
    </dict>
    <key>StartCalendarInterval</key>
    <dict>
        <key>Hour</key>
        <integer>$HOUR</integer>
        <key>Minute</key>
        <integer>$MINUTE</integer>
    </dict>
    <key>StandardOutPath</key>
    <string>$(escape_xml "$STDOUT_LOG")</string>
    <key>StandardErrorPath</key>
    <string>$(escape_xml "$STDERR_LOG")</string>
</dict>
</plist>
PLIST

chmod 644 "$PLIST_PATH"
launchctl bootout "gui/$(id -u)" "$PLIST_PATH" >/dev/null 2>&1 || true
launchctl bootstrap "gui/$(id -u)" "$PLIST_PATH"
launchctl enable "gui/$(id -u)/$LABEL"

echo "launchd job registered: $LABEL"
echo "Time: $AT"
echo "Script: $RUN_SCRIPT"
echo "Plist: $PLIST_PATH"
