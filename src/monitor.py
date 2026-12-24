"""Background hardware monitoring, power source automation, and UI refresh loop."""
import logging
import threading

from gi.repository import GLib

import ryzen
from widgets import _bar_class, _fmt, _fmt_limit, get_cpu_name

log = logging.getLogger(__name__)

DEFAULT_REFRESH_INTERVAL_MS = 1000
POWER_CHECK_INTERVAL_MS = 2000


class MonitorMixin:
    """Background hardware monitoring and periodic UI refresh loop."""

    def _start_refresh_timer(self) -> None:
        """Start or restart the telemetry polling timer based on refresh_interval."""
        if self._refresh_timer_id is not None:
            GLib.source_remove(self._refresh_timer_id)
            self._refresh_timer_id = None

        interval = self.ui_settings.get("refresh_interval", DEFAULT_REFRESH_INTERVAL_MS)
        if not isinstance(interval, int) or isinstance(interval, bool) or interval < 0:
            interval = DEFAULT_REFRESH_INTERVAL_MS

        if interval > 0:
            self._refresh_timer_id = GLib.timeout_add(interval, self._auto_refresh)

        live_badge = getattr(self, "live_badge", None)
        if live_badge is not None:
            if interval > 0:
                live_badge.set_label("● Live")
                live_badge.remove_css_class("off")
            else:
                live_badge.set_label("● Manual")
                live_badge.add_css_class("off")

    def _start_power_timer(self) -> None:
        """Keep AC/Battery auto-switch active even when telemetry is set to Manual Only."""
        if self._power_timer_id is not None:
            GLib.source_remove(self._power_timer_id)
            self._power_timer_id = None
        self._power_timer_id = GLib.timeout_add(POWER_CHECK_INTERVAL_MS, self._power_tick)

    def _power_tick(self) -> bool:
        if self._auth_granted is True:
            self._check_power_source()
        return True

    def _restart_persistence_timer(self) -> None:
        """Start or stop the in-app fallback Persistence Guard timer.

        When the system-wide ryzenadj-gtk-persist.timer is enabled, systemd owns
        periodic re-application (even when the GUI is closed) so the in-app timer
        stays off to avoid duplicate writes.
        """
        if self._persistence_timer_id is not None:
            GLib.source_remove(self._persistence_timer_id)
            self._persistence_timer_id = None

        if not self.ui_settings.get("persistence_enabled", False):
            return

        if ryzen.is_persistence_timer_enabled():
            return

        interval = self.ui_settings.get("persistence_interval", 30)
        if not isinstance(interval, int) or isinstance(interval, bool) or interval < 5:
            interval = 30

        self._persistence_timer_id = GLib.timeout_add_seconds(interval, self._persistence_tick)

    def _persistence_tick(self) -> bool:
        if self._auth_granted is not True:
            return True
        if not self.ui_settings.get("persistence_enabled", False):
            self._persistence_timer_id = None
            return False
        if not self.applied_settings or getattr(self, "_is_applying", False):
            return True

        snapshot = dict(self.applied_settings)
        supported = set(self.supported_params)
        cpu_fam = self.cpu_family

        def run_persistence():
            ok, msg = ryzen.apply_settings(snapshot, supported, cpu_fam, save=False)
            if not ok:
                log.error("Persistence Guard failed to re-apply settings: %s", msg)

        threading.Thread(target=run_persistence, daemon=True).start()
        return True

    def _auto_refresh(self) -> bool:
        """Timer callback that schedules background hardware telemetry refresh."""
        if self._auth_granted is not True:
            return True

        if not self._refreshing:
            self._do_refresh_async(force_sync_sliders=False)
        return True

    def on_prepare_for_sleep(
        self,
        connection,
        sender_name,
        object_path,
        interface_name,
        signal_name,
        parameters,
        user_data,
    ):
        """D-Bus callback for systemd PrepareForSleep suspend/resume events."""
        try:
            is_about_to_sleep = parameters.get_child_value(0).get_boolean()
            if not is_about_to_sleep:
                log.info("System resumed from sleep; scheduling hardware restoration.")
                GLib.timeout_add(3000, self._restore_after_sleep)
        except Exception as e:
            log.error("Failed to parse PrepareForSleep parameters: %s", e)

    def _restore_after_sleep(self) -> bool:
        """Restore active hardware settings after waking from sleep."""
        if self.ui_settings.get("auto_switch", False):
            current_ac = ryzen.is_on_ac_power()
            self.last_ac_state = current_ac
            log.info("System woke from sleep; re-applying auto-switch power profile.")
            self._apply_auto_power_profile(current_ac)
            return False

        if not self.applied_settings:
            log.info("No active settings to restore after sleep.")
            return False

        snapshot = dict(self.applied_settings)
        supported = set(self.supported_params)
        cpu_fam = self.cpu_family

        def reapply():
            ok, msg = ryzen.apply_settings(snapshot, supported, cpu_fam, save=False)
            if ok:
                log.info("Restored hardware settings after system sleep.")
                GLib.idle_add(self._show_toast, "Hardware settings restored after sleep.", False)
            else:
                log.error("Failed to restore hardware settings after sleep: %s", msg)
                GLib.idle_add(self._show_toast, "Failed to restore hardware settings after sleep.", True)

        threading.Thread(target=reapply, daemon=True).start()
        return False

    def _check_power_source(self) -> None:
        """Check for AC/Battery transitions and apply configured profile."""
        current_ac = ryzen.is_on_ac_power()
        if self.last_ac_state is None:
            self.last_ac_state = current_ac
            return

        if current_ac != self.last_ac_state:
            self.last_ac_state = current_ac
            log.info("Power supply state changed: connected_to_ac=%s", current_ac)
            if self.ui_settings.get("auto_switch", False):
                self._apply_auto_power_profile(current_ac)

    def _apply_auto_power_profile(self, is_ac: bool) -> None:
        """Apply the profile or preset configured for AC or Battery."""
        profile_key = "ac_profile" if is_ac else "battery_profile"
        profile_name = self.ui_settings.get(profile_key, "")

        if not profile_name:
            return

        profiles = ryzen.load_profiles()
        source_label = "AC power" if is_ac else "battery"

        if profile_name == "__power_saving__":
            self._show_toast(f"Switched to {source_label}. Applying Power Saving preset...", is_error=False)
            self._apply_preset_async("power-saving", save=False, sync_persist=True)
        elif profile_name == "__max_performance__":
            self._show_toast(f"Switched to {source_label}. Applying Max Performance preset...", is_error=False)
            self._apply_preset_async("max-performance", save=False, sync_persist=True)
        elif profile_name in profiles:
            if getattr(self, "_is_applying", False):
                return
            self._is_applying = True
            raw_profile = dict(profiles[profile_name])
            target_settings: dict = {}

            # Clamp profile values to current slider bounds so UI and hardware always match
            for param, val in raw_profile.items():
                row_widget = self._slider_rows.get(param)
                slider = getattr(row_widget, "_slider", None) if row_widget else None
                if slider is not None:
                    adj = slider.get_adjustment()
                    clamped = max(adj.get_lower(), min(adj.get_upper(), float(val)))
                    target_settings[param] = int(round(clamped)) if float(clamped).is_integer() else clamped
                else:
                    target_settings[param] = val

            self._show_toast(f"Switched to {source_label}. Applying '{profile_name}' profile...", is_error=False)
            self._set_actions_sensitive(False)

            # Clear stale keys so previous profile values don't linger in memory or UI
            self.pending_settings.clear()
            self.applied_settings.clear()
            self.pending_settings.update(target_settings)

            for param, row_widget in self._slider_rows.items():
                slider = getattr(row_widget, "_slider", None)
                meta = getattr(row_widget, "_param_meta", None)
                if not slider or not meta:
                    continue
                adj = slider.get_adjustment()
                row_widget._updating_programmatically = True
                if param in target_settings:
                    val = max(adj.get_lower(), min(adj.get_upper(), float(target_settings[param])))
                    slider.set_value(val)
                else:
                    cur_raw = self.current_info.get(meta["value_key"])
                    if cur_raw is not None:
                        val = cur_raw * meta["display_divisor"]
                    else:
                        val = float(meta.get("default", adj.get_lower()))
                    slider.set_value(max(adj.get_lower(), min(adj.get_upper(), val)))
                row_widget._updating_programmatically = False
                if hasattr(row_widget, "_update_val_label"):
                    row_widget._update_val_label(slider, param in target_settings)

            self._update_conflicts()

            supported = set(self.supported_params)
            cpu_fam = self.cpu_family

            def run_write():
                ok, msg = ryzen.apply_settings(target_settings, supported, cpu_fam, save=False)
                if ok and ryzen.is_persistence_timer_enabled():
                    ryzen.sync_system_settings(target_settings)
                GLib.idle_add(self._on_apply_done, ok, msg, target_settings)

            threading.Thread(target=run_write, daemon=True).start()
        else:
            log.warning("Configured automation profile '%s' not found in profiles.", profile_name)

    def on_refresh_clicked(self, _btn) -> None:
        if self._auth_granted is not True or self._refreshing:
            return
        if self.btn_refresh:
            self.btn_refresh.set_sensitive(False)
        self._do_refresh_async(force_sync_sliders=True, sync_from_saved=True)

    def _do_refresh_async(self, force_sync_sliders: bool = False, sync_from_saved: bool = True) -> None:
        self._refreshing = True

        def fetch():
            info = ryzen.get_current_info()
            GLib.idle_add(self._on_refresh_done, info, force_sync_sliders, sync_from_saved)

        threading.Thread(target=fetch, daemon=True).start()

    def _on_refresh_done(
        self,
        info: dict,
        force_sync_sliders: bool = False,
        sync_from_saved: bool = True,
    ) -> bool:
        if info:
            self.current_info = info
            if force_sync_sliders:
                self.pending_settings.clear()
                if sync_from_saved:
                    saved = ryzen.load_settings()
                    if saved:
                        self.pending_settings.update({k: v for k, v in saved.items() if k != "_preset"})
                    self._sync_sliders_to_hardware_or_pending(info, use_pending=True)
                else:
                    # Sync sliders directly to live hardware values (e.g. after built-in presets)
                    self.applied_settings.clear()
                    self._sync_sliders_to_hardware_or_pending(info, use_pending=False)

        self._refreshing = False

        if self.btn_refresh:
            self.btn_refresh.set_sensitive(True)

        self._update_dashboard_cards()
        self._update_slider_badges()
        self._update_status_label()
        self._update_conflicts()
        return False

    def _update_dashboard_cards(self) -> None:
        for card in self._dashboard_cards:
            val_key = getattr(card, "_val_key", None)
            lim_key = getattr(card, "_lim_key", None)
            if not val_key:
                continue
            val = self.current_info.get(val_key)
            limit = self.current_info.get(lim_key) if lim_key else None

            val_str = f"{val:.1f}" if val is not None else "-"
            card._val_lbl.set_text(val_str)

            if val is not None and limit and limit > 0:
                frac = min(1.0, val / limit)
            else:
                frac = 0.0

            is_capped = frac >= 0.95
            lim_badge = getattr(card, "_lim_badge", None)
            lim_icon = getattr(card, "_lim_icon", None)
            lim_lbl = getattr(card, "_lim_lbl", None)

            if lim_lbl:
                limit_str = _fmt_limit(limit, card._unit)
                if is_capped:
                    lim_lbl.set_text(f"CAPPED ({limit_str.replace('Limit: ', '')})")
                else:
                    lim_lbl.set_text(limit_str)
            if lim_icon:
                lim_icon.set_visible(is_capped)
            if lim_badge:
                if is_capped:
                    lim_badge.add_css_class("bottleneck")
                else:
                    lim_badge.remove_css_class("bottleneck")

            bar = card._bar
            for cls in ("low", "medium", "high", "bottleneck"):
                bar.remove_css_class(cls)
            bar.add_css_class(_bar_class(frac))
            if is_capped:
                bar.add_css_class("bottleneck")
            bar.set_fraction(frac)

    def _update_slider_badges(self) -> None:
        for _param, row in self._slider_rows.items():
            meta = getattr(row, "_param_meta", None)
            if not meta:
                continue
            raw = self.current_info.get(meta["value_key"])
            cur_text = _fmt(raw, 1, meta["display_unit"]) if raw is not None else "-"
            badge = getattr(row, "_cur_badge", None)
            if badge:
                badge.set_text(f"Live: {cur_text}")

    def _update_status_label(self) -> None:
        if self.window_title:
            self.window_title.set_subtitle(get_cpu_name())
