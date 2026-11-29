#!/bin/sh
# Laptop screen layout: eDP-1 (primary) with DP-1 below it.
# Works on Xorg (xrandr/xinput) and on niri/Wayland (niri msg output).

if [ -n "$WAYLAND_DISPLAY" ] || [ "$XDG_SESSION_TYPE" = "wayland" ]; then
    # --- Wayland (niri) ---
    # niri has no "primary" output concept and no xinput equivalent, so the
    # xinput map-to-output lines are skipped here. Touch mapping, if needed,
    # belongs in config.kdl. These changes are temporary (not saved to config.kdl).

    niri msg output eDP-1 on
    niri msg output eDP-1 mode 1920x1080
    niri msg output eDP-1 scale 1
    niri msg output eDP-1 transform normal
    niri msg output eDP-1 position set 0 0

    niri msg output DP-1 on
    niri msg output DP-1 mode 1920x515
    niri msg output DP-1 scale 1
    niri msg output DP-1 transform normal
    niri msg output DP-1 position set 0 1080

    # Turn off outputs not in use. Ignore errors for outputs that do not exist.
    for out in DP-2 HDMI-1 DP-3 HDMI-2 HDMI-3; do
        niri msg output "$out" off >/dev/null 2>&1 || true
    done
    exit 0
fi

# --- Xorg ---
xrandr --output eDP-1 --primary --mode 1920x1080 --pos 0x0 --rotate normal --output DP-1 --mode 1920x515 --pos 0x1080 --rotate normal --output DP-2 --off --output HDMI-1 --off --output DP-3 --off --output HDMI-2 --off --output HDMI-3 --off
xinput map-to-output 'ELAN9008:00 04F3:2D55' eDP-1
xinput map-to-output 'ELAN9009:00 04F3:2C1B' DP-1
