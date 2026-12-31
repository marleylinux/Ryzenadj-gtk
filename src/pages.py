"""Page layouts, dashboard, profiles manager, and settings views."""
import logging
import os
import pwd
import re
import subprocess
import threading

from gi.repository import Adw, GLib, Gtk, Pango

import ryzen
from constants import APP_NAME, APP_VER, REPO_URL, RESERVED_PROFILE_NAMES
from widgets import (
    _build_section_header,
    _build_slider_row,
    _fmt,
    _make_card_grid,
    get_cpu_name,
    trigger_reboot_async,
)

log = logging.getLogger(__name__)


def _add_row_icon(row: Adw.ActionRow, icon_name: str) -> None:
    """Attach a symbolic icon prefix to an ActionRow/SwitchRow/ComboRow."""
    icon = Gtk.Image.new_from_icon_name(icon_name)
    icon.set_valign(Gtk.Align.CENTER)
    row.add_prefix(icon)


def _make_page_scaffold(name: str) -> tuple[Gtk.ScrolledWindow, Gtk.Box]:
    scrolled = Gtk.ScrolledWindow()
    scrolled.set_vexpand(True)
    scrolled.set_name(name)

    clamp = Adw.Clamp()
    clamp.set_maximum_size(1000)
    clamp.set_margin_top(24)
    clamp.set_margin_bottom(32)
    clamp.set_margin_start(16)
    clamp.set_margin_end(16)
    scrolled.set_child(clamp)

    main_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
    clamp.set_child(main_box)
    return scrolled, main_box


def build_dependency_missing_page(app) -> Adw.ToolbarView:
    """Show error page when ryzenadj is not installed."""
    toolbar = Adw.ToolbarView()

    header = Adw.HeaderBar()
    header.add_css_class("main-header")
    win_title = Adw.WindowTitle()
    win_title.set_title(APP_NAME)
    win_title.set_subtitle("Dependency Missing")
    header.set_title_widget(win_title)
    toolbar.add_top_bar(header)

    status = Adw.StatusPage()
    status.set_icon_name("software-update-urgent-symbolic")
    status.set_title("ryzenadj Not Found")
    status.set_description(
        "The core dependency 'ryzenadj' is missing from your system.\n\n"
        "Ryzenadj-gtk is a graphical wrapper and requires the command-line tool to function.\n\n"
        "Install it from the AUR:\n"
        "  - yay -S ryzenadj (Recommended)\n"
        "  - yay -S ryzenadj-git (Alternative)\n\n"
        "After installing, restart this application."
    )

    toolbar.set_content(status)
    return toolbar


def build_auth_required_page(app) -> Adw.ToolbarView:
    """Show authorization screen if passwordless sudo rules are missing.
    The embedded script must stay in sync with the rules produced by install.sh and PKGBUILD.
    """
    toolbar = Adw.ToolbarView()

    header = Adw.HeaderBar()
    header.add_css_class("main-header")
    win_title = Adw.WindowTitle()
    win_title.set_title(APP_NAME)
    win_title.set_subtitle("System Configuration Required")
    header.set_title_widget(win_title)
    toolbar.add_top_bar(header)

    status = Adw.StatusPage()
    status.set_icon_name("dialog-password-symbolic")
    status.set_title("Background Access Required")
    status.set_description(
        "The installer should have already set up passwordless sudo for ryzenadj.\n\n"
        "Ryzenadj-gtk needs this background rule to monitor and adjust hardware "
        "without constantly asking for your password."
    )

    btn_fix = Gtk.Button(label="Grant Background Access")
    btn_fix.add_css_class("suggested-action")
    btn_fix.add_css_class("pill")
    btn_fix.set_halign(Gtk.Align.CENTER)

    def on_fix(_b):
        current_user = ""
        try:
            current_user = pwd.getpwuid(os.getuid()).pw_name
        except Exception:
            current_user = os.environ.get("USER") or os.environ.get("LOGNAME") or ""
        if not current_user or not re.match(r"^[A-Za-z0-9_.-]+$", current_user):
            if app and hasattr(app, "_show_toast"):
                app._show_toast("Could not determine a valid current username.", is_error=True)
            return

        script = f"""set -e
TMP=$(mktemp /tmp/ryzenadj-sudoers.XXXXXX)
cat > "$TMP" << 'INNEREOF'
{current_user} ALL=(ALL) NOPASSWD: /usr/bin/ryzenadj
{current_user} ALL=(ALL) NOPASSWD: /usr/local/bin/ryzenadj
{current_user} ALL=(ALL) NOPASSWD: /usr/bin/systemctl enable ryzenadj-gtk-apply.service
{current_user} ALL=(ALL) NOPASSWD: /usr/bin/systemctl disable ryzenadj-gtk-apply.service
{current_user} ALL=(ALL) NOPASSWD: /usr/bin/systemctl enable --now ryzenadj-gtk-persist.timer
{current_user} ALL=(ALL) NOPASSWD: /usr/bin/systemctl disable --now ryzenadj-gtk-persist.timer
{current_user} ALL=(ALL) NOPASSWD: /usr/share/ryzenadj-gtk/ryzenadj-gtk-timer.sh
{current_user} ALL=(ALL) NOPASSWD: /usr/share/ryzenadj-gtk/ryzenadj-gtk-sysfs.sh
INNEREOF
if visudo -cf "$TMP" > /dev/null 2>&1; then
    mv "$TMP" /etc/sudoers.d/ryzenadj-gtk-user
    chmod 440 /etc/sudoers.d/ryzenadj-gtk-user
    chown root:root /etc/sudoers.d/ryzenadj-gtk-user
else
    rm -f "$TMP"
    exit 1
fi
mkdir -p /etc/ryzenadj-gtk
if getent group wheel >/dev/null 2>&1 && id -nG "{current_user}" 2>/dev/null | grep -qw wheel; then
    chown root:wheel /etc/ryzenadj-gtk
    chmod 775 /etc/ryzenadj-gtk
else
    chown "{current_user}:" /etc/ryzenadj-gtk
    chmod 755 /etc/ryzenadj-gtk
fi
"""
        btn_fix.set_sensitive(False)

        def _run_pkexec():
            try:
                res = subprocess.run(["pkexec", "sh", "-c", script], capture_output=True, text=True)
                rc = res.returncode
                err = None
            except Exception as e:
                rc = -1
                err = str(e)

            def _done():
                btn_fix.set_sensitive(True)
                if err:
                    if app and hasattr(app, "_show_toast"):
                        app._show_toast(f"Error launching pkexec: {err}", is_error=True)
                elif rc == 0:
                    app._retry_auth()
                else:
                    if app and hasattr(app, "_show_toast"):
                        app._show_toast(f"Authorization failed (Code {rc})", is_error=True)
                return False

            GLib.idle_add(_done)

        threading.Thread(target=_run_pkexec, daemon=True).start()

    btn_fix.connect("clicked", on_fix)

    btn_reboot = Gtk.Button(label="Reboot Now")
    btn_reboot.add_css_class("destructive-action")
    btn_reboot.add_css_class("pill")
    btn_reboot.set_halign(Gtk.Align.CENTER)
    btn_reboot.set_margin_top(8)
    btn_reboot.connect("clicked", lambda _b: trigger_reboot_async(app))

    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    box.append(btn_fix)
    box.append(btn_reboot)
    status.set_child(box)

    toolbar.set_content(status)
    return toolbar


def _build_dashboard_page(app) -> Gtk.ScrolledWindow:
    """Build system telemetry dashboard with live usage cards."""
    app._dashboard_cards = []
    scrolled, main_box = _make_page_scaffold("dashboard")

    # Hero Banner (matching arch-gtk CenterBox structure)
    hero_center = Gtk.CenterBox()
    hero_center.add_css_class("hero-box")

    hero_start = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    hero_start.set_valign(Gtk.Align.CENTER)

    app.live_badge = Gtk.Label(label="● Live")
    app.live_badge.add_css_class("live-status-pill")
    if app.ui_settings.get("refresh_interval", 1000) == 0:
        app.live_badge.set_label("● Manual")
        app.live_badge.add_css_class("off")
    hero_start.append(app.live_badge)
    hero_center.set_start_widget(hero_start)

    center_content = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
    center_content.set_halign(Gtk.Align.CENTER)
    center_content.set_valign(Gtk.Align.CENTER)

    hero_icon = Gtk.Image.new_from_icon_name("system-run-symbolic")
    hero_icon.set_pixel_size(48)
    hero_icon.add_css_class("hero-icon")
    center_content.append(hero_icon)

    text_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    text_box.set_valign(Gtk.Align.CENTER)

    title_lbl = Gtk.Label(label="Ryzen Dashboard")
    title_lbl.add_css_class("hero-title")
    title_lbl.set_halign(Gtk.Align.START)
    text_box.append(title_lbl)

    subtitle_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)

    subtitle_lbl = Gtk.Label(label="Active monitoring for")
    subtitle_lbl.add_css_class("hero-subtitle")
    subtitle_box.append(subtitle_lbl)

    cpu_badge = Gtk.Label(label=get_cpu_name())
    cpu_badge.set_ellipsize(Pango.EllipsizeMode.END)
    cpu_badge.add_css_class("hero-cpu-badge")
    subtitle_box.append(cpu_badge)

    text_box.append(subtitle_box)
    center_content.append(text_box)
    hero_center.set_center_widget(center_content)
    main_box.append(hero_center)

    # Lockdown diagnostic warning banner
    diagnostic_card = Adw.ActionRow()
    diagnostic_card.set_use_markup(False)
    diagnostic_card.set_title("System Memory Lockdown Detected")
    diagnostic_card.set_subtitle("Secure Boot or Kernel Lockdown is active, which blocks ryzenadj from writing parameters to SMU.")
    diagnostic_card.add_css_class("diagnostic-warning-row")
    _add_row_icon(diagnostic_card, "dialog-warning-symbolic")

    app.diagnostic_banner = diagnostic_card

    grp_diag = Adw.PreferencesGroup()
    grp_diag.add(diagnostic_card)
    grp_diag.set_margin_top(16)
    grp_diag.set_visible(False)
    app.diagnostic_banner_group = grp_diag
    main_box.append(grp_diag)

    main_box.append(_build_section_header("Power Envelope", "battery-symbolic"))

    grp_power = Adw.PreferencesGroup()
    grp_power.add_css_class("dashboard-group")
    grp_power.add(_make_card_grid(app, [
        ("STAPM VALUE", "STAPM LIMIT", "STAPM", "W", "battery-symbolic"),
        ("PPT VALUE FAST", "PPT LIMIT FAST", "PPT Fast", "W", "battery-symbolic"),
        ("PPT VALUE SLOW", "PPT LIMIT SLOW", "PPT Slow", "W", "battery-symbolic"),
        ("PPT VALUE APU", "PPT LIMIT APU", "APU PPT", "W", "battery-symbolic"),
    ]))
    main_box.append(grp_power)

    main_box.append(_build_section_header("Electrical Current", "thunderbolt-symbolic"))

    grp_current = Adw.PreferencesGroup()
    grp_current.add_css_class("dashboard-group")
    grp_current.add(_make_card_grid(app, [
        ("TDC VALUE VDD", "TDC LIMIT VDD", "TDC VDD", "A", "thunderbolt-symbolic"),
        ("TDC VALUE SOC", "TDC LIMIT SOC", "TDC SoC", "A", "thunderbolt-symbolic"),
        ("EDC VALUE VDD", "EDC LIMIT VDD", "EDC VDD", "A", "thunderbolt-symbolic"),
        ("EDC VALUE SOC", "EDC LIMIT SOC", "EDC SoC", "A", "thunderbolt-symbolic"),
    ]))
    main_box.append(grp_current)

    main_box.append(_build_section_header("Thermal Status", "weather-clear-symbolic"))

    grp_thermal = Adw.PreferencesGroup()
    grp_thermal.add_css_class("dashboard-group")
    grp_thermal.add(_make_card_grid(app, [
        ("THM VALUE CORE", "THM LIMIT CORE", "CPU Die", "°C", "weather-clear-symbolic"),
        ("STT VALUE APU", "STT LIMIT APU", "APU Skin", "°C", "weather-clear-symbolic"),
        ("STT VALUE dGPU", "STT LIMIT dGPU", "dGPU Skin", "°C", "weather-clear-symbolic"),
    ]))
    main_box.append(grp_thermal)

    return scrolled


def _build_settings_page(app) -> Gtk.ScrolledWindow:
    """Build settings page containing automation, persistence, telemetry, startup, tuning, and about sections."""
    scrolled, main_box = _make_page_scaffold("settings")

    # Power Automation
    main_box.append(_build_section_header("Power Automation", "battery-symbolic"))

    grp_automation = Adw.PreferencesGroup()
    grp_automation.set_description("Automatically swap profiles based on power supply charging state")

    switch_auto = Adw.SwitchRow()
    switch_auto.set_title("Auto switch profiles on power change")
    switch_auto.set_subtitle("Automatically switch profiles when AC charger is plugged in or disconnected")
    _add_row_icon(switch_auto, "media-playlist-shuffle-symbolic")
    switch_auto.set_active(app.ui_settings.get("auto_switch", False))
    grp_automation.add(switch_auto)

    ac_row = Adw.ComboRow()
    ac_row.set_title("Plugged into AC Power")
    ac_row.set_subtitle("Profile applied when connected to charger")
    _add_row_icon(ac_row, "battery-full-charging-symbolic")
    grp_automation.add(ac_row)

    bat_row = Adw.ComboRow()
    bat_row.set_title("Running on Battery")
    bat_row.set_subtitle("Profile applied when running on battery")
    _add_row_icon(bat_row, "battery-symbolic")
    grp_automation.add(bat_row)

    main_box.append(grp_automation)

    app._updating_auto_dropdowns = False

    def update_automation_dropdowns():
        app._updating_auto_dropdowns = True
        try:
            profiles = list(sorted(ryzen.load_profiles().keys()))
            options = ["Stock (No Profile)", "Power Saving Preset", "Max Performance Preset"] + profiles
            option_keys = ["", "__power_saving__", "__max_performance__"] + profiles

            saved_ac = app.ui_settings.get("ac_profile", "")
            saved_bat = app.ui_settings.get("battery_profile", "")

            ac_row._option_keys = option_keys
            bat_row._option_keys = option_keys

            ac_row.set_model(Gtk.StringList.new(options))
            bat_row.set_model(Gtk.StringList.new(options))

            ui_changed = False
            try:
                ac_row.set_selected(option_keys.index(saved_ac))
            except ValueError:
                ac_row.set_selected(0)
                if saved_ac:
                    app.ui_settings["ac_profile"] = ""
                    ui_changed = True

            try:
                bat_row.set_selected(option_keys.index(saved_bat))
            except ValueError:
                bat_row.set_selected(0)
                if saved_bat:
                    app.ui_settings["battery_profile"] = ""
                    ui_changed = True

            if ui_changed:
                app._save_ui_settings()
        finally:
            app._updating_auto_dropdowns = False

    app.update_automation_dropdowns = update_automation_dropdowns
    update_automation_dropdowns()

    def on_auto_switch_toggled(switch_row, _spec):
        if getattr(app, "_resetting", False):
            return
        active = switch_row.get_active()
        app.ui_settings["auto_switch"] = active
        app._save_ui_settings()
        ac_row.set_sensitive(active)
        bat_row.set_sensitive(active)
        if active:
            current_ac = ryzen.is_on_ac_power()
            app.last_ac_state = current_ac
            app._apply_auto_power_profile(current_ac)

    def on_ac_selected(row, _spec):
        if getattr(app, "_updating_auto_dropdowns", False) or getattr(app, "_resetting", False):
            return
        idx = row.get_selected()
        if hasattr(row, "_option_keys") and idx < len(row._option_keys):
            app.ui_settings["ac_profile"] = row._option_keys[idx]
            app._save_ui_settings()
            if app.ui_settings.get("auto_switch", False) and ryzen.is_on_ac_power():
                app._apply_auto_power_profile(True)

    def on_bat_selected(row, _spec):
        if getattr(app, "_updating_auto_dropdowns", False) or getattr(app, "_resetting", False):
            return
        idx = row.get_selected()
        if hasattr(row, "_option_keys") and idx < len(row._option_keys):
            app.ui_settings["battery_profile"] = row._option_keys[idx]
            app._save_ui_settings()
            if app.ui_settings.get("auto_switch", False) and not ryzen.is_on_ac_power():
                app._apply_auto_power_profile(False)

    switch_auto.connect("notify::active", on_auto_switch_toggled)
    ac_row.connect("notify::selected", on_ac_selected)
    bat_row.connect("notify::selected", on_bat_selected)

    ac_row.set_sensitive(app.ui_settings.get("auto_switch", False))
    bat_row.set_sensitive(app.ui_settings.get("auto_switch", False))
    app.switch_auto = switch_auto
    app.ac_row = ac_row
    app.bat_row = bat_row

    # Persistence Guard
    main_box.append(_build_section_header("Persistence Guard", "system-lock-screen-symbolic"))

    grp_persistence = Adw.PreferencesGroup()
    grp_persistence.set_description("Keep re-applying saved settings via a background systemd timer, even when this window is closed")

    persist_active = ryzen.is_persistence_timer_enabled() or app.ui_settings.get("persistence_enabled", False)
    if persist_active and not app.ui_settings.get("persistence_enabled", False):
        app.ui_settings["persistence_enabled"] = True

    switch_persist = Adw.SwitchRow()
    switch_persist.set_title("Enable Persistence Guard")
    switch_persist.set_subtitle("Runs a persistent systemd timer in the background so firmware resets don't wipe your limits")
    _add_row_icon(switch_persist, "security-high-symbolic")
    switch_persist.set_active(persist_active)
    grp_persistence.add(switch_persist)

    persist_interval_row = Adw.ComboRow()
    persist_interval_row.set_title("Verification Interval")
    persist_interval_row.set_subtitle("Time between background re-applications")
    _add_row_icon(persist_interval_row, "alarm-symbolic")

    interval_options = [
        "5 seconds (High Overhead)",
        "10 seconds (Medium Overhead)",
        "30 seconds (Recommended)",
        "60 seconds (Lightweight)",
    ]
    interval_values = [5, 10, 30, 60]
    persist_interval_row.set_model(Gtk.StringList.new(interval_options))

    saved_interval = app.ui_settings.get("persistence_interval", 30)
    try:
        persist_interval_row.set_selected(interval_values.index(saved_interval))
    except ValueError:
        persist_interval_row.set_selected(2)

    grp_persistence.add(persist_interval_row)
    main_box.append(grp_persistence)

    switch_persist.connect("notify::active", app.on_persistence_toggled)
    persist_interval_row.connect("notify::selected", app.on_persistence_interval_selected)
    persist_interval_row.set_sensitive(persist_active)
    app.switch_persist = switch_persist
    app.persist_interval_row = persist_interval_row

    # System, Telemetry & Tuning
    main_box.append(_build_section_header("System and Tuning", "preferences-system-symbolic"))

    grp_service = Adw.PreferencesGroup()
    grp_service.set_description("Manage telemetry polling, boot persistence, and extreme tuning bounds")

    poll_labels = ["1 Second", "2 Seconds", "5 Seconds", "Manual Only"]
    poll_values = [1000, 2000, 5000, 0]

    row_refresh_rate = Adw.ComboRow()
    row_refresh_rate.set_title("Telemetry Refresh Rate")
    row_refresh_rate.set_subtitle("How often live hardware metrics are polled")
    _add_row_icon(row_refresh_rate, "alarm-symbolic")
    row_refresh_rate.set_model(Gtk.StringList.new(poll_labels))
    row_refresh_rate._interval_values = poll_values

    cur_poll = app.ui_settings.get("refresh_interval", 1000)
    row_refresh_rate.set_selected(poll_values.index(cur_poll) if cur_poll in poll_values else 0)
    row_refresh_rate.connect("notify::selected", app.on_refresh_interval_changed)
    app.row_refresh_rate = row_refresh_rate
    grp_service.add(row_refresh_rate)

    switch_row = Adw.SwitchRow()
    switch_row.set_title("Apply settings on startup")
    switch_row.set_subtitle("Write saved limits to Ryzen hardware on boot via systemd service")
    _add_row_icon(switch_row, "system-run-symbolic")
    switch_row.set_active(ryzen.is_service_enabled())

    app.switch_startup = switch_row
    switch_row.connect("notify::active", app.on_startup_switch_toggled)
    grp_service.add(switch_row)

    switch_enthusiast = Adw.SwitchRow()
    switch_enthusiast.set_title("Enthusiast Mode (Extreme Tuning)")
    switch_enthusiast.set_subtitle("Extend power limits up to 250W and VRM currents up to 500A (requires strong PSU and cooling)")
    _add_row_icon(switch_enthusiast, "dialog-warning-symbolic")
    switch_enthusiast.set_active(app.enthusiast_mode)

    app.switch_enthusiast = switch_enthusiast
    switch_enthusiast.connect("notify::active", app.on_enthusiast_toggled)
    grp_service.add(switch_enthusiast)
    main_box.append(grp_service)

    # About Section
    main_box.append(_build_section_header("About", "help-about-symbolic"))

    group_about = Adw.PreferencesGroup()

    row_version = Adw.ActionRow()
    row_version.set_title("Version")
    row_version.set_subtitle(APP_VER)
    _add_row_icon(row_version, "dialog-information-symbolic")
    group_about.add(row_version)

    row_author = Adw.ActionRow()
    row_author.set_title("Developer")
    row_author.set_subtitle("Marley (marleylinux)")
    _add_row_icon(row_author, "user-info-symbolic")
    group_about.add(row_author)

    row_repo = Adw.ActionRow()
    row_repo.set_title("Repository")
    row_repo.set_subtitle(REPO_URL)
    _add_row_icon(row_repo, "network-server-symbolic")

    btn_link = Gtk.Button(icon_name="document-open-symbolic")
    btn_link.add_css_class("flat")
    btn_link.set_tooltip_text("Open GitHub Repo")
    btn_link.set_valign(Gtk.Align.CENTER)
    btn_link.connect("clicked", lambda _b: Gtk.UriLauncher(uri=REPO_URL).launch(app.win, None, None))
    row_repo.add_suffix(btn_link)
    group_about.add(row_repo)
    main_box.append(group_about)

    # Factory Reset
    btn_reset = Gtk.Button()
    btn_reset.set_tooltip_text("Wipe all settings, disable startup service, and prepare for reboot")
    btn_reset.add_css_class("destructive-action")
    btn_reset.add_css_class("pill")
    btn_reset.set_margin_top(24)
    btn_reset.set_margin_bottom(16)
    btn_reset.set_halign(Gtk.Align.CENTER)

    btn_reset_content = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    btn_reset_content.append(Gtk.Image.new_from_icon_name("edit-clear-all-symbolic"))
    btn_reset_content.append(Gtk.Label(label="Factory Reset"))
    btn_reset.set_child(btn_reset_content)

    btn_reset.connect("clicked", app.on_factory_reset_clicked)
    main_box.append(btn_reset)

    return scrolled


def _build_slider_page(app, title: str, icon: str, name: str, groups: list) -> Gtk.ScrolledWindow:
    """Build slider configuration pages dynamically based on category lists."""
    scrolled, main_box = _make_page_scaffold(name)

    for grp_title, grp_desc, param_list in groups:
        main_box.append(_build_section_header(grp_title, icon))

        grp = Adw.PreferencesGroup()
        if grp_desc:
            grp.set_description(grp_desc)

        for meta in param_list:
            param = meta["param"]
            is_supported = ryzen.is_parameter_supported(
                param,
                getattr(app, "cpu_family", "Unknown"),
                getattr(app, "supported_params", set()),
            )

            row = _build_slider_row(meta, app.current_info, app.pending_settings, app, is_supported)
            grp.add(row)
            app._slider_rows[param] = row

        main_box.append(grp)

    return scrolled


def _build_profiles_page(app) -> Gtk.ScrolledWindow:
    """Build the profiles manager page for saving and loading custom tuning presets."""
    scrolled, main_box = _make_page_scaffold("profiles")

    main_box.append(_build_section_header("Save Current Profile", "document-save-symbolic"))

    grp_save = Adw.PreferencesGroup()
    grp_save.set_description("Save your current tuning state as a reusable power profile")

    name_row = Adw.EntryRow()
    name_row.set_title("Profile Name")

    btn_save = Gtk.Button(label="Save Profile")
    btn_save.add_css_class("suggested-action")
    btn_save.add_css_class("pill")
    btn_save.set_valign(Gtk.Align.CENTER)

    name_row.add_suffix(btn_save)
    grp_save.add(name_row)
    main_box.append(grp_save)

    main_box.append(_build_section_header("Managed Profiles", "user-bookmarks-symbolic"))

    grp_list = Adw.PreferencesGroup()
    grp_list.set_description("Manage and apply your custom Ryzen power profiles")
    main_box.append(grp_list)

    list_box = Gtk.ListBox()
    list_box.add_css_class("boxed-list")
    grp_list.add(list_box)

    app.profiles_listbox = list_box
    app.profile_name_row = name_row

    def refresh_profiles():
        while child := list_box.get_first_child():
            list_box.remove(child)

        if hasattr(app, "update_automation_dropdowns") and app.update_automation_dropdowns:
            app.update_automation_dropdowns()

        profiles = ryzen.load_profiles()
        if not profiles:
            empty_row = Adw.ActionRow()
            empty_row.set_title("No saved profiles")
            empty_row.set_subtitle("Type a name above to create your first custom profile.")
            empty_row.set_sensitive(False)
            list_box.append(empty_row)
            return

        for name, settings in sorted(profiles.items()):
            row = Adw.ActionRow()
            row.set_use_markup(False)
            row.set_title(name)

            summary_parts = []
            for k, v in settings.items():
                meta = next((m for m in ryzen.SETTINGS_PARAMS if m["param"] == k), None)
                if meta:
                    val_str = _fmt(v, meta["display_divisor"], meta["display_unit"])
                    summary_parts.append(f"{meta['label']}: {val_str}")

            max_summary = 5
            if len(summary_parts) > max_summary:
                overflow = len(summary_parts) - max_summary
                summary_parts = summary_parts[:max_summary]
                summary_parts.append(f"... and {overflow} more")
            summary_text = ", ".join(summary_parts) if summary_parts else "No parameters configured"
            row.set_subtitle(summary_text)

            btn_apply = Gtk.Button(icon_name="object-select-symbolic")
            btn_apply.add_css_class("flat")
            btn_apply.set_valign(Gtk.Align.CENTER)
            btn_apply.set_tooltip_text(f"Apply '{name}' profile")

            btn_delete = Gtk.Button(icon_name="user-trash-symbolic")
            btn_delete.add_css_class("flat")
            btn_delete.add_css_class("destructive-action")
            btn_delete.set_valign(Gtk.Align.CENTER)
            btn_delete.set_tooltip_text(f"Delete '{name}' profile")

            def make_on_apply(p_name, p_settings):
                def _clamped_profile_settings() -> dict:
                    clamped_map: dict = {}
                    for param, val in p_settings.items():
                        row_widget = app._slider_rows.get(param)
                        slider = getattr(row_widget, "_slider", None) if row_widget else None
                        if slider is not None:
                            adj = slider.get_adjustment()
                            cval = max(adj.get_lower(), min(adj.get_upper(), float(val)))
                            clamped_map[param] = int(round(cval)) if float(cval).is_integer() else cval
                        else:
                            clamped_map[param] = val
                    return clamped_map

                def _apply_profile_now():
                    if getattr(app, "_is_applying", False):
                        return

                    clamped_settings = _clamped_profile_settings()
                    stale_keys = sorted(
                        (set(app.pending_settings.keys()) | set(app.applied_settings.keys()))
                        - set(clamped_settings.keys())
                    )
                    for k in stale_keys:
                        app.pending_settings.pop(k, None)
                        app.applied_settings.pop(k, None)

                    if stale_keys:
                        ryzen.remove_settings_from_startup(stale_keys)

                    for param, val in clamped_settings.items():
                        app.pending_settings[param] = val

                    for param, row_widget in app._slider_rows.items():
                        slider = getattr(row_widget, "_slider", None)
                        meta = getattr(row_widget, "_param_meta", None)
                        if not slider or not meta:
                            continue

                        adj = slider.get_adjustment()
                        row_widget._updating_programmatically = True
                        if param in clamped_settings:
                            val = max(adj.get_lower(), min(adj.get_upper(), float(clamped_settings[param])))
                            slider.set_value(val)
                        else:
                            cur_raw = app.current_info.get(meta["value_key"])
                            if cur_raw is not None:
                                val = cur_raw * meta["display_divisor"]
                            else:
                                val = float(meta.get("default", adj.get_lower()))
                            slider.set_value(max(adj.get_lower(), min(adj.get_upper(), val)))
                        row_widget._updating_programmatically = False

                        if hasattr(row_widget, "_update_val_label"):
                            row_widget._update_val_label(slider, param in clamped_settings)

                    if hasattr(app, "_update_conflicts"):
                        app._update_conflicts()

                    if clamped_settings:
                        app._show_toast(f"Applying profile '{p_name}'...", is_error=False)
                        app._execute_apply(clamped_settings)
                    else:
                        app._show_toast(f"Profile '{p_name}' has no parameters configured.", is_error=True)

                def on_apply(_btn):
                    if getattr(app, "_is_applying", False):
                        return
                    full_preview = _clamped_profile_settings()
                    if full_preview and app._collect_risky_params(full_preview):
                        app.confirm_and_apply(
                            full_preview,
                            heading=f"Apply Profile '{p_name}'?",
                            on_confirm=_apply_profile_now,
                        )
                    else:
                        _apply_profile_now()

                return on_apply

            def make_on_delete(p_name):
                def on_delete(_btn):
                    all_profiles = ryzen.load_profiles()
                    if p_name in all_profiles:
                        del all_profiles[p_name]
                        ryzen.save_profiles(all_profiles)
                        app._show_toast(f"Profile '{p_name}' deleted.", is_error=False)
                        refresh_profiles()

                return on_delete

            btn_apply.connect("clicked", make_on_apply(name, settings))
            btn_delete.connect("clicked", make_on_delete(name))

            suffix_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            suffix_box.append(btn_apply)
            suffix_box.append(btn_delete)
            row.add_suffix(suffix_box)
            list_box.append(row)

    def on_save_clicked(_btn):
        name = name_row.get_text().strip()
        if not name:
            app._show_toast("Please enter a profile name.", is_error=True)
            return
        if name in RESERVED_PROFILE_NAMES:
            app._show_toast("That profile name is reserved.", is_error=True)
            return

        current_settings = dict(app.pending_settings)
        if not current_settings:
            app._show_toast("No settings are configured to save.", is_error=True)
            return

        profiles = ryzen.load_profiles()
        profiles[name] = current_settings
        ryzen.save_profiles(profiles)

        name_row.set_text("")
        app._show_toast(f"Profile '{name}' saved.", is_error=False)
        refresh_profiles()

    btn_save.connect("clicked", on_save_clicked)
    name_row.connect("entry-activated", on_save_clicked)
    app.refresh_profiles_list = refresh_profiles
    refresh_profiles()

    return scrolled
