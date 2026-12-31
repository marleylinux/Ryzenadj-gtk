"""Main GTK application coordinator for ryzenadj-gtk."""
import json
import logging
import os
import threading

from gi.repository import Adw, Gdk, Gio, GLib, Gtk

import ryzen
import styles
import ui as ui_module
from actions import ActionsMixin
from constants import (
    APP_ID,
    APP_NAME,
    APP_VER,
    ISSUE_URL,
    REPO_URL,
    THEME_PALETTES,
    make_default_ui_settings,
)
from monitor import MonitorMixin

logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)


class RyzenadjApp(Adw.Application, MonitorMixin, ActionsMixin):
    def __init__(self):
        super().__init__(
            application_id=APP_ID,
            flags=Gio.ApplicationFlags.DEFAULT_FLAGS,
        )
        self.win: Adw.ApplicationWindow | None = None
        self.css_provider = Gtk.CssProvider()
        self.theme_css_provider = Gtk.CssProvider()
        self.current_info: dict = {}
        self.pending_settings: dict = {}
        self.applied_settings: dict = {}
        self._slider_rows: dict = {}
        self._dashboard_cards: list = []
        self.cpu_family: str = "Ryzen Processor"
        self.supported_params: set = set()

        self._refresh_timer_id: int | None = None
        self._power_timer_id: int | None = None
        self._persistence_timer_id: int | None = None
        self._refreshing: bool = False
        self._is_applying: bool = False
        self._resetting: bool = False
        self._applying_initial_theme: bool = False
        self._current_toast: Adw.Toast | None = None

        self.last_ac_state: bool | None = None
        self.dbus_system_connection = None
        self._dbus_sub_id: int | None = None

        self.btn_refresh = None
        self.btn_apply = None
        self.btn_apply_label = None
        self.window_title = None
        self.split_view = None
        self.toast_overlay = None

        self._auth_granted: bool | None = None
        self.gfx_reboot_required: bool = False

        self.ui_settings = make_default_ui_settings()
        self._load_ui_settings()
        self.enthusiast_mode: bool = self.ui_settings.get("enthusiast_mode", False)

    def _load_ui_settings(self) -> None:
        self.ui_config_path = os.path.expanduser("~/.config/ryzenadj-gtk/ui.json")
        if os.path.exists(self.ui_config_path):
            try:
                with open(self.ui_config_path, "r") as f:
                    loaded = json.load(f)
                if isinstance(loaded, dict):
                    defaults = make_default_ui_settings()
                    for k, v in loaded.items():
                        if k == "refresh_interval":
                            if isinstance(v, int) and not isinstance(v, bool) and v >= 0:
                                self.ui_settings[k] = v
                        elif k == "persistence_interval":
                            if isinstance(v, int) and not isinstance(v, bool) and v in (5, 10, 30, 60):
                                self.ui_settings[k] = v
                        elif k == "sidebar_expanded":
                            if isinstance(v, list) and all(isinstance(x, str) for x in v):
                                self.ui_settings[k] = list(v)
                        elif k == "active_preset":
                            if isinstance(v, str) and v in ("", "power-saving", "max-performance"):
                                self.ui_settings[k] = v
                        elif k in defaults and type(v) is type(defaults[k]):
                            self.ui_settings[k] = v
            except Exception as e:
                log.warning("Failed to load UI settings: %s", e)

    def _save_ui_settings(self) -> None:
        try:
            ryzen._atomic_write_json(self.ui_config_path, self.ui_settings)
        except Exception as e:
            log.error("Failed to save UI settings: %s", e)

    # ── Application lifecycle ──────────────────────────────────────────────────

    def do_activate(self) -> None:
        if self.win is not None:
            self.win.present()
            return

        Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.PREFER_DARK)

        display = Gdk.Display.get_default()
        if display:
            self.css_provider.load_from_string(styles.CSS)
            Gtk.StyleContext.add_provider_for_display(
                display,
                self.css_provider,
                Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
            )
            Gtk.StyleContext.add_provider_for_display(
                display,
                self.theme_css_provider,
                Gtk.STYLE_PROVIDER_PRIORITY_USER,
            )

            try:
                theme = Gtk.IconTheme.get_for_display(display)
                curr_dir = os.path.dirname(os.path.abspath(__file__))
                theme.add_search_path(os.path.join(curr_dir, "assets"))
            except Exception as e:
                log.debug("Failed to register local icon search path: %s", e)

        self._register_actions()

        saved = ryzen.load_settings()
        if saved:
            self.pending_settings.update({k: v for k, v in saved.items() if k != "_preset"})
        # Keep applied_settings empty on launch so explicit Apply / Profile clicks always write hardware
        self.applied_settings = {}

        self.win = ui_module.build_main_window(self)
        self.win.set_icon_name(APP_ID)

        GLib.set_prgname(APP_ID)
        GLib.set_application_name(APP_NAME)

        if not ryzen.is_ryzenadj_installed():
            missing_page = ui_module.build_dependency_missing_page(self)
            self.toast_overlay.set_child(missing_page)
            self.win.present()
            return

        self.win.present()

        # Subscribe to systemd PrepareForSleep to restore hardware limits on wake
        try:
            self.dbus_system_connection = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
            if self.dbus_system_connection:
                self._dbus_sub_id = self.dbus_system_connection.signal_subscribe(
                    "org.freedesktop.login1",
                    "org.freedesktop.login1.Manager",
                    "PrepareForSleep",
                    "/org/freedesktop/login1",
                    None,
                    Gio.DBusSignalFlags.NONE,
                    self.on_prepare_for_sleep,
                )
                log.info("Subscribed to systemd PrepareForSleep D-Bus signal.")
        except Exception as e:
            log.warning("Failed to connect to System D-Bus for suspend/resume tracking: %s", e)

        self._do_initial_load_async()

    def do_shutdown(self) -> None:
        if self._refresh_timer_id is not None:
            GLib.source_remove(self._refresh_timer_id)
            self._refresh_timer_id = None
        if self._power_timer_id is not None:
            GLib.source_remove(self._power_timer_id)
            self._power_timer_id = None
        if self._persistence_timer_id is not None:
            GLib.source_remove(self._persistence_timer_id)
            self._persistence_timer_id = None
        if self.dbus_system_connection is not None and self._dbus_sub_id is not None:
            try:
                self.dbus_system_connection.signal_unsubscribe(self._dbus_sub_id)
            except Exception:
                pass
            self._dbus_sub_id = None
        Adw.Application.do_shutdown(self)

    def _do_initial_load_async(self) -> None:
        """Fetch CPU info and telemetry in a background thread so the window opens immediately."""
        if self._refreshing:
            return
        self._refreshing = True

        def fetch():
            cpu_family, info, supported, auth_ok = ryzen.get_initial_data()
            GLib.idle_add(self._on_initial_load_done, cpu_family, info, supported, auth_ok)

        threading.Thread(target=fetch, daemon=True).start()

    def _sync_sliders_to_hardware_or_pending(self, info: dict, use_pending: bool = True) -> None:
        """Update slider positions to match saved pending or live hardware values."""
        for param, row in self._slider_rows.items():
            meta = getattr(row, "_param_meta", None)
            slider = getattr(row, "_slider", None)
            if not meta or not slider:
                continue

            if not ryzen.is_parameter_supported(param, self.cpu_family, self.supported_params):
                continue

            adj = slider.get_adjustment()
            lo = adj.get_lower()
            hi = adj.get_upper()

            if use_pending and param in self.pending_settings:
                val = max(lo, min(hi, float(self.pending_settings[param])))
            else:
                raw = info.get(meta["value_key"])
                if raw is not None:
                    val = max(lo, min(hi, raw * meta["display_divisor"]))
                else:
                    val = max(lo, min(hi, float(meta.get("default", lo))))

            row._updating_programmatically = True
            slider.set_value(val)
            row._updating_programmatically = False

            if hasattr(row, "_update_val_label"):
                row._update_val_label(slider, False)

    def _on_initial_load_done(self, cpu_family: str, info: dict, supported: set, auth_ok: bool) -> bool:
        """Apply initial hardware data to the UI or show the authorization screen."""
        self._refreshing = False
        if not auth_ok:
            self._show_auth_required()
            return False

        self._auth_granted = True
        self.cpu_family = cpu_family
        self.current_info = info
        self.supported_params = supported

        # Apply accurate Enthusiast Mode & AMDGPU sysfs bounds before syncing slider values
        self._apply_slider_bounds()

        for param, row in self._slider_rows.items():
            meta = getattr(row, "_param_meta", None)
            desc_label = getattr(row, "_desc_label", None)
            if not meta or not desc_label:
                continue
            is_supported = ryzen.is_parameter_supported(param, self.cpu_family, self.supported_params)
            row.set_sensitive(is_supported)

            desc_text = GLib.markup_escape_text(meta["desc"])
            if not is_supported:
                desc_text = (
                    f"{desc_text} <span color='#e01b24' weight='bold' size='small'>"
                    "(Unsupported on this CPU)</span>"
                )
            elif param in ("min-gfxclk", "max-gfxclk"):
                ryzenadj_native = param in (self.supported_params or set())
                if not ryzenadj_native and ryzen.is_sysfs_gfx_clk_available():
                    desc_text = (
                        f"{desc_text} <span color='#30d158' weight='bold' size='small'>"
                        "(AMDGPU Sysfs Overdrive - fallback)</span>"
                    )
            desc_label.set_markup(f"<span style='italic' size='small'>{desc_text}</span>")

        self._sync_sliders_to_hardware_or_pending(info, use_pending=True)
        self._update_conflicts()

        for card in self._dashboard_cards:
            val_key = getattr(card, "_val_key", None)
            visible = val_key in info if val_key else True
            card.set_visible(visible)

        self._update_dashboard_cards()
        self._update_slider_badges()
        self._update_status_label()

        diag = ryzen.check_system_lockdown_status()
        if hasattr(self, "diagnostic_banner"):
            is_locked = (diag["secure_boot"] or diag["lockdown_active"]) and not diag["ryzen_smu_loaded"]
            if hasattr(self, "diagnostic_banner_group") and self.diagnostic_banner_group is not None:
                self.diagnostic_banner_group.set_visible(is_locked)
            self.diagnostic_banner.set_visible(is_locked)

            reasons = []
            if diag["secure_boot"]:
                reasons.append("Secure Boot enabled")
            if diag["lockdown_active"]:
                reasons.append(f"Lockdown active ({diag['lockdown_mode']})")
            if not diag["iomem_relaxed"]:
                reasons.append("iomem=relaxed missing")

            if reasons:
                subtitle = f"{', '.join(reasons)}. Load 'ryzen_smu' driver or disable restrictions."
            else:
                subtitle = "Restrictions active. Load 'ryzen_smu' driver or disable restrictions."
            self.diagnostic_banner.set_subtitle(subtitle)

        if self.ui_settings.get("auto_switch", False):
            current_ac = ryzen.is_on_ac_power()
            self.last_ac_state = current_ac
            self._apply_auto_power_profile(current_ac)

        self._start_refresh_timer()
        self._start_power_timer()
        self._restart_persistence_timer()
        if (
            self._persistence_timer_id is not None
            and not self.applied_settings
            and self.pending_settings
            and not getattr(self, "_is_applying", False)
        ):
            self._show_toast(
                "Persistence Guard is in app fallback mode. Click Apply Settings to start reapplying limits.",
                is_error=False,
            )
        return False

    def _show_auth_required(self) -> None:
        """Show permission required screen inside toast_overlay so error toasts stay visible."""
        self._auth_granted = False
        auth_page = ui_module.build_auth_required_page(self)
        self.toast_overlay.set_child(auth_page)

    def _retry_auth(self) -> None:
        """Restore main layout and re-check root access."""
        self.toast_overlay.set_child(self.split_view)
        self._auth_granted = None
        self._do_initial_load_async()

    # ── Actions & Theme Switching ──────────────────────────────────────────────

    def _register_actions(self) -> None:
        action_reload = Gio.SimpleAction.new("reload", None)
        action_reload.connect("activate", lambda _a, _p: self.on_refresh_clicked(None))
        self.add_action(action_reload)
        self.set_accels_for_action("app.reload", ["F5"])

        action_apply = Gio.SimpleAction.new("apply", None)
        action_apply.connect("activate", lambda _a, _p: self.on_apply_clicked(None))
        self.add_action(action_apply)
        self.set_accels_for_action("app.apply", ["<Ctrl>s"])

        action_search = Gio.SimpleAction.new("search", None)
        action_search.connect("activate", self._on_focus_search)
        self.add_action(action_search)
        self.set_accels_for_action("app.search", ["<Control>f", "<Control>k"])

        action_sidebar = Gio.SimpleAction.new("toggle-sidebar", None)
        action_sidebar.connect("activate", self._on_toggle_sidebar)
        self.add_action(action_sidebar)
        self.set_accels_for_action("app.toggle-sidebar", ["F9"])

        action_about = Gio.SimpleAction.new("about", None)
        action_about.connect("activate", self.on_about_activated)
        self.add_action(action_about)

        initial_theme = self.ui_settings.get("theme", "default")
        action_theme = Gio.SimpleAction.new_stateful(
            "theme-color",
            GLib.VariantType.new("s"),
            GLib.Variant.new_string(initial_theme),
        )
        action_theme.connect("change-state", self.on_theme_color_changed)
        self.add_action(action_theme)

        self._applying_initial_theme = True
        try:
            self.on_theme_color_changed(action_theme, GLib.Variant.new_string(initial_theme))
        finally:
            self._applying_initial_theme = False

    def _on_toggle_sidebar(self, _action, _param) -> None:
        if self._auth_granted is not True:
            return
        if hasattr(self, "btn_sidebar") and self.btn_sidebar:
            self.btn_sidebar.set_active(not self.btn_sidebar.get_active())

    def _on_focus_search(self, _action, _param) -> None:
        if self._auth_granted is not True:
            return
        if hasattr(self, "btn_sidebar") and self.btn_sidebar and not self.btn_sidebar.get_active():
            self.btn_sidebar.set_active(True)
        if hasattr(self, "sidebar_search") and self.sidebar_search:
            self.sidebar_search.grab_focus()
            self.sidebar_search.select_region(0, -1)

    def on_theme_color_changed(self, action, state) -> None:
        action.set_state(state)
        color = state.get_string()

        self.ui_settings["theme"] = color
        if not self._resetting and not self._applying_initial_theme:
            self._save_ui_settings()

        palette = THEME_PALETTES.get(color, THEME_PALETTES["default"])
        accent = palette["accent"]

        root_vars = [
            f"--cpu-badge-fg: {palette['cpu_fg']};",
            f"--cpu-badge-bg: {palette['cpu_bg']};",
            f"--gpu-badge-fg: {palette['gpu_fg']};",
            f"--gpu-badge-bg: {palette['gpu_bg']};",
            f"--thermal-badge-fg: {palette['thermal_fg']};",
            f"--thermal-badge-bg: {palette['thermal_bg']};",
            f"--voltage-badge-fg: {palette['voltage_fg']};",
            f"--voltage-badge-bg: {palette['voltage_bg']};",
            f"--live-badge-fg: {palette['live_fg']};",
            f"--live-badge-bg: {palette['live_bg']};",
            f"--memory-badge-fg: {palette['memory_fg']};",
            f"--memory-badge-bg: {palette['memory_bg']};",
        ]

        extra_rules = []
        if color != "default" and accent:
            accent_fg = palette.get("accent_fg", "#ffffff")
            accent_text = palette.get("accent_text") or accent
            root_vars.extend([
                f"--accent-bg-color: {accent};",
                f"--accent-fg-color: {accent_fg};",
                f"--accent-color: {accent_text};",
            ])
            extra_rules.extend([
                ".suggested-action { background-color: var(--accent-bg-color); color: var(--accent-fg-color); }",
                "selection { background-color: var(--accent-bg-color); color: var(--accent-fg-color); }",
            ])

        css = ":root {\n    " + "\n    ".join(root_vars) + "\n}\n" + "\n".join(extra_rules)
        self.theme_css_provider.load_from_string(css)

    def on_refresh_interval_changed(self, combo_row, _spec) -> None:
        if self._resetting:
            return
        idx = combo_row.get_selected()
        values = getattr(combo_row, "_interval_values", [1000, 2000, 5000, 0])
        if idx < len(values):
            val = values[idx]
            self.ui_settings["refresh_interval"] = val
            self._save_ui_settings()
            self._start_refresh_timer()
            if val > 0:
                self._show_toast(f"Refresh rate set to {val / 1000.0:.0f}s")
            else:
                self._show_toast("Live telemetry paused (manual refresh)")

    # ── Toast & Controls ───────────────────────────────────────────────────────

    def _show_toast(self, msg: str, is_error: bool = False) -> bool:
        if self._current_toast is not None:
            try:
                self._current_toast.dismiss()
            except Exception:
                pass
        if self.toast_overlay is not None:
            toast = Adw.Toast.new(msg)
            toast.set_use_markup(False)
            toast.set_timeout(3 if is_error else 2)
            self._current_toast = toast
            self.toast_overlay.add_toast(toast)
        return False

    def _set_actions_sensitive(self, sensitive: bool) -> None:
        """Disable action controls while writing settings to hardware."""
        for attr in ("btn_apply", "btn_ps", "btn_mp", "btn_refresh"):
            widget = getattr(self, attr, None)
            if widget is not None:
                widget.set_sensitive(sensitive)
        for act_name in ("apply", "reload"):
            act = self.lookup_action(act_name)
            if act is not None:
                act.set_enabled(sensitive)

    # ── About ──────────────────────────────────────────────────────────────────

    def on_about_activated(self, _action, _param) -> None:
        about = Adw.AboutDialog()
        about.set_application_name(APP_NAME)
        about.set_application_icon(APP_ID)
        about.set_version(APP_VER)
        about.set_developer_name("Marley")
        about.set_website(REPO_URL)
        about.set_issue_url(ISSUE_URL)
        about.set_license_type(Gtk.License.GPL_3_0)
        about.set_comments(
            "A clean GTK4/Libadwaita graphical wrapper for ryzenadj.\n"
            "Adjust AMD Ryzen power limits, thermals, and curve optimizer."
        )
        about.set_developers(["Marley <warburtonmarley@proton.me>"])
        about.present(self.win)
