#!/bin/sh
# Laptop screen layout for river: eDP-1 (primary) with DP-1 below it.
# Needs wlr-randr on PATH. river has no "primary" output, so that flag is dropped.
# Touch devices are mapped to their panels with riverctl (ELAN9008 = eDP-1, ELAN9009 = DP-1).

if ! command -v wlr-randr >/dev/null 2>&1; then
    echo "laptop-river.sh: wlr-randr not found on PATH" >&2
    exit 1
fi

wlr-randr \
    --output eDP-1 --on --mode 1920x1080 --pos 0,0    --transform normal --scale 1 \
    --output DP-1  --on --mode 1920x515  --pos 0,1080 --transform normal --scale 1

# Turn off outputs not in use. wlr-randr fails on unknown outputs, so run each separately.
for out in DP-2 HDMI-1 DP-3 HDMI-2 HDMI-3; do
    wlr-randr --output "$out" --off >/dev/null 2>&1 || true
done

riverctl input 'touch-1267-11605-ELAN9008:00_04F3:2D55' map-to-output eDP-1
riverctl input 'touch-1267-11291-ELAN9009:00_04F3:2C1B' map-to-output DP-1
