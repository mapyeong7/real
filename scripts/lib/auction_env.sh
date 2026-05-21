#!/usr/bin/env sh

auction_init() {
    if [ "$#" -ne 1 ]; then
        echo "auction_init requires the script directory." >&2
        return 2
    fi

    AUCTION_SCRIPT_DIR=$1
    AUCTION_PROJECT_ROOT=${AUCTION_PROJECT_ROOT:-$(cd "$AUCTION_SCRIPT_DIR/.." && pwd)}
    AUCTION_CONFIG=${AUCTION_CONFIG:-"$AUCTION_PROJECT_ROOT/config/config.yaml"}

    if [ -n "${PYTHONPATH:-}" ]; then
        export PYTHONPATH="$AUCTION_PROJECT_ROOT/src:$PYTHONPATH"
    else
        export PYTHONPATH="$AUCTION_PROJECT_ROOT/src"
    fi

    if [ -n "${AUCTION_PYTHON:-}" ]; then
        if [ -x "$AUCTION_PYTHON" ]; then
            AUCTION_PYTHON_EXE=$AUCTION_PYTHON
        elif command -v "$AUCTION_PYTHON" >/dev/null 2>&1; then
            AUCTION_PYTHON_EXE=$(command -v "$AUCTION_PYTHON")
        else
            echo "AUCTION_PYTHON 실행 파일을 찾지 못했습니다: $AUCTION_PYTHON" >&2
            return 1
        fi
    elif [ -x "$AUCTION_PROJECT_ROOT/.venv/bin/python" ]; then
        AUCTION_PYTHON_EXE="$AUCTION_PROJECT_ROOT/.venv/bin/python"
    elif command -v python3 >/dev/null 2>&1; then
        AUCTION_PYTHON_EXE=$(command -v python3)
    elif command -v python >/dev/null 2>&1; then
        AUCTION_PYTHON_EXE=$(command -v python)
    else
        echo "Python 실행 파일을 찾지 못했습니다. Python을 설치하거나 AUCTION_PYTHON 환경변수에 Python 경로를 지정하세요." >&2
        return 1
    fi

    export AUCTION_PROJECT_ROOT AUCTION_CONFIG AUCTION_PYTHON_EXE
}

auction_run() {
    cd "$AUCTION_PROJECT_ROOT"
    "$AUCTION_PYTHON_EXE" -m auction_tracker "$@"
}
