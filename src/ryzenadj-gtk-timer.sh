#!/bin/sh
# Safely update the ryzenadj-gtk-persist.timer interval (only allows 5, 10, 30, or 60s)
set -e

case "$1" in
    5|10|30|60)
        INTERVAL="$1"
        ;;
    *)
        echo "Invalid interval: expected 5, 10, 30, or 60" >&2
        exit 1
        ;;
esac

DROPIN_DIR="/etc/systemd/system/ryzenadj-gtk-persist.timer.d"
mkdir -p "$DROPIN_DIR"
cat > "$DROPIN_DIR/interval.conf" <<EOF
[Timer]
OnActiveSec=
OnActiveSec=${INTERVAL}s
OnUnitActiveSec=
OnUnitActiveSec=${INTERVAL}s
EOF
chmod 644 "$DROPIN_DIR/interval.conf"

/usr/bin/systemctl daemon-reload
if /usr/bin/systemctl is-active --quiet ryzenadj-gtk-persist.timer 2>/dev/null; then
    /usr/bin/systemctl restart ryzenadj-gtk-persist.timer
fi
