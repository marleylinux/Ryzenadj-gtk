#!/bin/sh
# Safely write stdin to a single allowlisted AMDGPU sysfs file
set -e

if [ "$#" -ne 2 ]; then
    echo "Usage: $0 <card0-card99> <pp_od_clk_voltage|power_dpm_force_performance_level>" >&2
    exit 1
fi

case "$1" in
    card[0-9]|card[1-9][0-9])
        CARD="$1"
        ;;
    *)
        echo "Invalid card: expected card0-card99" >&2
        exit 1
        ;;
esac

case "$2" in
    pp_od_clk_voltage|power_dpm_force_performance_level)
        FILE="$2"
        ;;
    *)
        echo "Invalid target file" >&2
        exit 1
        ;;
esac

TARGET="/sys/class/drm/${CARD}/device/${FILE}"

if [ ! -f "$TARGET" ] || [ -L "$TARGET" ]; then
    echo "Target sysfs file not found: $TARGET" >&2
    exit 1
fi

exec /usr/bin/tee -- "$TARGET" >/dev/null
