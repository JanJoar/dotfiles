#!/usr/bin/env bash
LOCK_FILE="/tmp/eww-musicpill.lock"
EWW_BIN="eww"

run() {
    ${EWW_BIN} update lyrics-open=false
    ${EWW_BIN} open musicpill
}

if [ ! -f "$LOCK_FILE" ]; then
    touch "$LOCK_FILE"
    run && echo "ok good!"
else
    ${EWW_BIN} close musicpill
    rm "$LOCK_FILE" && echo "closed"
fi
