#!/bin/bash
# uninstall

set -e

if [ "$EUID" -ne 0 ]; then
  echo "Please run as root (sudo ./uninstall.sh)"
  exit 1
fi

echo "==> Removing ryzenadj-gtk..."

rm -rf /usr/share/ryzenadj-gtk
rm -f  /usr/bin/ryzenadj-gtk
rm -f  /usr/share/applications/com.marley.ryzenadj-gtk.desktop
for size in 16 24 32 48 64 128 256 512; do
    rm -f "/usr/share/icons/hicolor/${size}x${size}/apps/com.marley.ryzenadj-gtk.png"
done

# stop and remove the systemd services, timer, and sleep hook if present
echo "  -> Removing systemd units and sleep hook..."
systemctl disable --now ryzenadj-gtk-persist.timer 2>/dev/null || true
systemctl disable --now ryzenadj-gtk-apply.service 2>/dev/null || true
rm -f /usr/lib/systemd/system/ryzenadj-gtk-apply.service
rm -f /usr/lib/systemd/system/ryzenadj-gtk-persist.service
rm -f /usr/lib/systemd/system/ryzenadj-gtk-persist.timer
rm -rf /etc/systemd/system/ryzenadj-gtk-persist.timer.d
rm -f /usr/lib/systemd/system-sleep/ryzenadj-gtk
systemctl daemon-reload 2>/dev/null || true

# delete the config folder (this removes saved settings and profiles)
echo "  -> Removing system settings directory (/etc/ryzenadj-gtk)..."
echo "     WARNING: This will delete any saved boot apply settings."
rm -rf /etc/ryzenadj-gtk

# remove passwordless sudo access
rm -f /etc/sudoers.d/ryzenadj-gtk /etc/sudoers.d/ryzenadj-gtk-user
echo "     Sudoers rules removed (if present)."

update-desktop-database -q 2>/dev/null || true
gtk-update-icon-cache -f -t /usr/share/icons/hicolor 2>/dev/null || true

echo "==> Uninstall complete."
