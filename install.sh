#!/bin/bash
# ryzenadj-gtk installer
# this installs the app the same way the arch pkgbuild does
# run with: sudo ./install.sh

set -e
cd "$(dirname "$0")"

if [ "$EUID" -ne 0 ]; then
  echo "Please run as root (sudo ./install.sh)"
  exit 1
fi

if ! command -v python3 &> /dev/null; then
  echo "Error: python3 is not installed. Please install Python 3.11 or newer." >&2
  exit 1
fi

if ! python3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" &> /dev/null; then
  echo "Error: Python 3.11+ is required." >&2
  exit 1
fi

if ! python3 -c "import gi; gi.require_version('Gtk', '4.0'); gi.require_version('Adw', '1')" &> /dev/null; then
  echo "Warning: GTK4 and Libadwaita Python bindings (python-gobject, gtk4, libadwaita) were not found." >&2
fi

if ! command -v ryzenadj &> /dev/null; then
  echo "Warning: ryzenadj is not installed. Hardware power tuning requires ryzenadj." >&2
fi

echo "==> Installing ryzenadj-gtk..."

INSTALL_DIR="/usr/share/ryzenadj-gtk"
BIN_DIR="/usr/bin"
APP_DIR="/usr/share/applications"

# make the folders we need
mkdir -p "$INSTALL_DIR"
mkdir -p "$APP_DIR"

# copy python files and assets and set up permissions so they can run
echo "  -> Copying Python files and assets..."
rm -rf "$INSTALL_DIR/__pycache__" "$INSTALL_DIR/assets"
rm -f "$INSTALL_DIR"/*.py
mkdir -p "$INSTALL_DIR/assets"
cp src/*.py "$INSTALL_DIR/"
install -m755 -o root -g root src/ryzenadj-gtk-timer.sh "$INSTALL_DIR/ryzenadj-gtk-timer.sh"
install -m755 -o root -g root src/ryzenadj-gtk-sysfs.sh "$INSTALL_DIR/ryzenadj-gtk-sysfs.sh"
cp -R src/assets/. "$INSTALL_DIR/assets/"
chmod 644 "$INSTALL_DIR"/*.py
chmod 755 "$INSTALL_DIR/app.py"
python3 -m compileall -q -f -d "$INSTALL_DIR" "$INSTALL_DIR"
find "$INSTALL_DIR/assets" -type d -exec chmod 755 {} +
find "$INSTALL_DIR/assets" -type f -exec chmod 644 {} +

# copy the app icons to the system icon folder
for size in 16 24 32 48 64 128 256 512; do
    ICON_DIR="/usr/share/icons/hicolor/${size}x${size}/apps"
    mkdir -p "$ICON_DIR"
    if [ -f "src/assets/icons/${size}x${size}/com.marley.ryzenadj-gtk.png" ]; then
        cp "src/assets/icons/${size}x${size}/com.marley.ryzenadj-gtk.png" "$ICON_DIR/com.marley.ryzenadj-gtk.png"
        chmod 644 "$ICON_DIR/com.marley.ryzenadj-gtk.png"
    fi
done

# Install desktop entry
echo "  -> Installing .desktop file..."
cp com.marley.ryzenadj-gtk.desktop "$APP_DIR/com.marley.ryzenadj-gtk.desktop"
chmod 644 "$APP_DIR/com.marley.ryzenadj-gtk.desktop"

# create the /usr/bin launcher so we can run the app with 'ryzenadj-gtk'
echo "  -> Creating launcher..."
cat > "$BIN_DIR/ryzenadj-gtk" << EOF
#!/bin/sh
export PYTHONPATH="$INSTALL_DIR\${PYTHONPATH:+:\$PYTHONPATH}"
exec /usr/bin/python3 "$INSTALL_DIR/app.py" "\$@"
EOF
chmod 755 "$BIN_DIR/ryzenadj-gtk"

# update desktop databases so the app shows up in menus
update-desktop-database -q 2>/dev/null || true
gtk-update-icon-cache -f -t /usr/share/icons/hicolor 2>/dev/null || true

# put the systemd service, persistence timer, and sleep hook in place
echo "  -> Installing systemd units and sleep hook..."
cp ryzenadj-gtk-apply.service /usr/lib/systemd/system/ryzenadj-gtk-apply.service
cp ryzenadj-gtk-persist.service /usr/lib/systemd/system/ryzenadj-gtk-persist.service
cp ryzenadj-gtk-persist.timer /usr/lib/systemd/system/ryzenadj-gtk-persist.timer
chmod 644 /usr/lib/systemd/system/ryzenadj-gtk-apply.service \
          /usr/lib/systemd/system/ryzenadj-gtk-persist.service \
          /usr/lib/systemd/system/ryzenadj-gtk-persist.timer
mkdir -p /usr/lib/systemd/system-sleep
cp ryzenadj-gtk-sleep /usr/lib/systemd/system-sleep/ryzenadj-gtk
chmod 755 /usr/lib/systemd/system-sleep/ryzenadj-gtk
systemctl daemon-reload 2>/dev/null || true

# add passwordless sudo entries so the app can change power settings without asking for password
# (per-user rules for manual installs; PKGBUILD uses %wheel group for packaged multi-user setups)
echo "  -> Configuring secure passwordless sudo for ryzenadj & systemctl..."
SUDOERS_FILE="/etc/sudoers.d/ryzenadj-gtk"
TEMP_SUDOERS=$(mktemp)

if [ -n "$SUDO_USER" ]; then
    cat <<EOF > "$TEMP_SUDOERS"
$SUDO_USER ALL=(ALL) NOPASSWD: /usr/bin/ryzenadj
$SUDO_USER ALL=(ALL) NOPASSWD: /usr/local/bin/ryzenadj
$SUDO_USER ALL=(ALL) NOPASSWD: /usr/bin/systemctl enable ryzenadj-gtk-apply.service
$SUDO_USER ALL=(ALL) NOPASSWD: /usr/bin/systemctl disable ryzenadj-gtk-apply.service
$SUDO_USER ALL=(ALL) NOPASSWD: /usr/bin/systemctl enable --now ryzenadj-gtk-persist.timer
$SUDO_USER ALL=(ALL) NOPASSWD: /usr/bin/systemctl disable --now ryzenadj-gtk-persist.timer
$SUDO_USER ALL=(ALL) NOPASSWD: /usr/share/ryzenadj-gtk/ryzenadj-gtk-timer.sh
$SUDO_USER ALL=(ALL) NOPASSWD: /usr/share/ryzenadj-gtk/ryzenadj-gtk-sysfs.sh
EOF
else
    rm -f "$TEMP_SUDOERS"
    echo "" >&2
    echo "  ERROR: Could not determine the target user (\$SUDO_USER is unset)." >&2
    echo "  Please run this script with 'sudo ./install.sh' as your normal user," >&2
    echo "  not as root directly or via 'su -'." >&2
    echo "  Sudoers rules were NOT installed. You can run install.sh again, or" >&2
    echo "  use the 'Grant Background Access' button inside the app." >&2
    echo "" >&2
fi

# make sure the sudoers file is formatted right before writing it (so we don't break sudo!)
if [ -f "$TEMP_SUDOERS" ]; then
    if visudo -cf "$TEMP_SUDOERS" >/dev/null 2>&1; then
        mv "$TEMP_SUDOERS" "$SUDOERS_FILE"
        chmod 440 "$SUDOERS_FILE"
        chown root:root "$SUDOERS_FILE"
        echo "     Sudoers drop-in configured successfully. Changes usually take effect immediately."
        echo "     If you still get prompted for a password, a reboot will ensure everything is active."
    else
        rm -f "$TEMP_SUDOERS"
        echo "     WARNING: Sudoers rule validation failed! Passwordless sudo was not configured." >&2
    fi
fi

# make /etc/ryzenadj-gtk writable by the user (matching PKGBUILD root:wheel 775 when in wheel)
echo "  -> Creating system config directory..."
mkdir -p /etc/ryzenadj-gtk
if [ -n "$SUDO_USER" ]; then
    if getent group wheel >/dev/null 2>&1 && id -nG "$SUDO_USER" 2>/dev/null | grep -qw wheel; then
        chown root:wheel /etc/ryzenadj-gtk
        chmod 775 /etc/ryzenadj-gtk
    else
        chown -R "$SUDO_USER:" /etc/ryzenadj-gtk
        chmod 755 /etc/ryzenadj-gtk
    fi
else
    chmod 755 /etc/ryzenadj-gtk
fi

echo ""
echo "==> Installation complete!"
echo "    Launch 'Ryzenadj-gtk' from your application menu, or run: ryzenadj-gtk"
echo ""
# Only prompt for Enter when running interactively (not in AUR helpers / CI)
if [ -t 0 ]; then
    read -p "Press Enter to exit..."
fi
