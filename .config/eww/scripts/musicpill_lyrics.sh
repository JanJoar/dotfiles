#!/bin/sh
# Toggle the lyrics panel, then re-fit the pill window to its new height.
here=$(dirname "$0")

if [ "$(eww get lyrics-open 2>/dev/null)" = "true" ]; then
    state=false
    eww update lyrics-open=false
else
    state=true
    eww update lyrics-open=true
fi

# Expanding animates downward and eww grows the window to fit. Collapsing
# shrinks the widget tree but eww never shrinks a window, so re-fit it once the
# reveal animation has finished.
if [ "$state" = "false" ]; then
    sleep 0.25
    "$here/musicpill_refit.sh"
fi
