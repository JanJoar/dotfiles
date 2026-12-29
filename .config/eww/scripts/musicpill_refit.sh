#!/bin/sh
# Eww never shrinks a window when its content gets smaller, so re-open the pill
# to make it fit. This has to run detached: the polling script must not talk to
# eww itself or the daemon deadlocks waiting for the poll to finish.
if eww active-windows 2>/dev/null | grep -q '^musicpill'; then
    eww close musicpill
    eww open musicpill
fi
