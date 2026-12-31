"""App action callbacks, confirmation dialogs, and conflict handling."""
import logging
import threading
import time

from gi.repository import Adw, GLib

import ryzen
from constants import make_default_ui_settings
from widgets import get_param_bounds, trigger_reboot_async

log = logging.getLogger(__name__)


class ActionsMixin:
    """App action callbacks and user event handlers."""

    def _set_apply_label(self, text: str) -> None:
        lbl = getattr(self, "btn_apply_label", None)
        if lbl is not None:
            lbl.set_label(text)
        elif getattr(self, "btn_apply", None) is not None:
            self.btn_apply.set_label(text)

    def _collect_risky_params(self, diff_settings: dict) -> list[str]:
        risky_params = []
        for param, val in diff_settings.items():
            if param.startswith("set-co"):
                risky_params.append(f"Curve Optimizer ({param}: {int(round(float(val))):+d})")
            elif param in ("oc-clk", "oc-volt"):
                risky_params.append(f"Manual Overclock ({param})")
            elif param.endswith("-limit") and val > 100000:
                risky_params.append(f"High Power Limit ({param}: {val / 1000:.1f}W)")
        return risky_params

    def confirm_and_apply(
        self,
        diff_settings: dict,
        heading: str = "Apply Hardware Settings?",
        on_confirm=None,
    ) -> None:
        """Show confirmation dialog (with extra warnings for CO/OC/boot-apply) before writing."""
        risky_params = self._collect_risky_params(diff_settings)
        has_co_or_oc = any(p.startswith("set-co") or p in ("oc-clk", "oc-volt") for p in diff_settings)

        msg = "Are you sure you want to apply these settings to hardware?"
        use_markup = False
        if risky_params:
            escaped = [GLib.markup_escape_text(item) for item in risky_params]
            risky_list = "\n - ".join(escaped)
            extra_note = ""
            if has_co_or_oc and (ryzen.is_service_enabled() or ryzen.is_persistence_timer_enabled()):
                extra_note = (
                    "\n\n<b>Boot apply or background Persistence Guard is enabled:</b> test stability under load "
                    "before rebooting, or disable them while testing new undervolt values."
                )
            msg = (
                f"<b>Risky settings detected:</b>\n - {risky_list}\n\n"
                f"Aggressive tuning may cause instability, crashes, or extra heat.{extra_note}\n\nContinue?"
            )
            use_markup = True

        dialog = Adw.AlertDialog.new(heading, msg)
        dialog.set_body_use_markup(use_markup)
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("apply", "Apply")
        dialog.set_default_response("cancel")
        dialog.set_close_response("cancel")
        dialog.set_response_appearance("apply", Adw.ResponseAppearance.SUGGESTED)

        def on_response(_d, response):
            if response == "apply":
                if on_confirm is not None:
                    on_confirm()
                else:
                    self._execute_apply(diff_settings)

        dialog.connect("response", on_response)
        dialog.present(self.win)

    def on_apply_clicked(self, _btn) -> None:
        """Apply button handler with confirmation dialog for risky changes."""
        if self._auth_granted is not True or getattr(self, "_is_applying", False):
            return
        diff_settings = {
            k: v for k, v in self.pending_settings.items()
            if self.applied_settings.get(k) != v
        }

        if not diff_settings:
            self._show_toast("No changes to apply.", is_error=False)
            return

        self.confirm_and_apply(diff_settings)

    def _execute_apply(self, diff_settings: dict) -> None:
        if getattr(self, "_is_applying", False):
            return
        self._is_applying = True
        self._set_actions_sensitive(False)
        self._set_apply_label("Applying...")

        supported = set(self.supported_params)
        cpu_fam = self.cpu_family

        def do_apply():
            ok, msg = ryzen.apply_settings(diff_settings, supported, cpu_fam)
            GLib.idle_add(self._on_apply_done, ok, msg, diff_settings)

        threading.Thread(target=do_apply, daemon=True).start()

    def _on_apply_done(self, ok: bool, msg: str, applied_diff: dict) -> bool:
        self._is_applying = False
        self._set_actions_sensitive(True)
        self._set_apply_label("Apply Settings")
        self._show_toast(msg, is_error=not ok)
        if ok:
            self.applied_settings.update(applied_diff)
            if self.ui_settings.get("active_preset"):
                self.ui_settings["active_preset"] = ""
                self._save_ui_settings()
                self._update_preset_glow()
            GLib.timeout_add(500, lambda: self._do_refresh_async(force_sync_sliders=False) or False)
        else:
            GLib.timeout_add(
                500,
                lambda: self._do_refresh_async(force_sync_sliders=True, sync_from_saved=True) or False,
            )
        return False

    # ── Presets ────────────────────────────────────────────────────────────────

    def _update_preset_glow(self) -> None:
        """Highlight whichever built-in power preset is currently active/saved."""
        active = self.ui_settings.get("active_preset", "")
        mapping = {
            "power-saving": getattr(self, "btn_ps", None),
            "max-performance": getattr(self, "btn_mp", None),
        }
        for key, btn in mapping.items():
            if btn is None:
                continue
            if key == active:
                btn.add_css_class("active-profile")
            else:
                btn.remove_css_class("active-profile")

    def _apply_preset_async(self, preset_name: str, save: bool = True, sync_persist: bool = False) -> None:
        if self._auth_granted is not True or getattr(self, "_is_applying", False):
            return
        self._is_applying = True
        self._set_actions_sensitive(False)

        def go():
            ok, msg = ryzen.apply_preset(preset_name, save=save)
            if ok and sync_persist and not save and ryzen.is_persistence_timer_enabled():
                ryzen.sync_system_settings(ryzen.build_preset_persist_settings(preset_name))
            GLib.idle_add(self._on_preset_done, ok, msg, preset_name)

        threading.Thread(target=go, daemon=True).start()

    def on_power_saving_clicked(self, _btn) -> None:
        self._apply_preset_async("power-saving", save=True)

    def on_max_performance_clicked(self, _btn) -> None:
        self._apply_preset_async("max-performance", save=True)

    def _on_preset_done(self, ok: bool, msg: str, preset_name: str = "") -> bool:
        self._is_applying = False
        self._set_actions_sensitive(True)
        self._show_toast(msg, is_error=not ok)
        if ok:
            if preset_name in ("power-saving", "max-performance"):
                self.ui_settings["active_preset"] = preset_name
                self._save_ui_settings()
                self._update_preset_glow()
            # Refresh live telemetry and badges without wiping the user's sliders/settings
            GLib.timeout_add(
                500,
                lambda: self._do_refresh_async(force_sync_sliders=False) or False,
            )
        return False

    # ── Startup Service Toggle ─────────────────────────────────────────────────

    def on_startup_switch_toggled(self, switch_row, _spec) -> None:
        if getattr(self, "_setting_service_switch", False) or getattr(self, "_resetting", False):
            return
        active = switch_row.get_active()
        if active != ryzen.is_service_enabled():
            switch_row.set_sensitive(False)

            def run_toggle():
                start_time = time.time()
                ok, msg = ryzen.set_service_enabled(active)

                elapsed = time.time() - start_time
                cooldown = 1.5
                if elapsed < cooldown:
                    time.sleep(cooldown - elapsed)

                GLib.idle_add(self._on_startup_toggle_done, ok, msg, active, switch_row)

            threading.Thread(target=run_toggle, daemon=True).start()

    def _on_startup_toggle_done(self, ok: bool, msg: str, active: bool, switch_row) -> bool:
        self._show_toast(msg, is_error=not ok)
        if not ok:
            actual_state = ryzen.is_service_enabled()
            self._setting_service_switch = True
            switch_row.set_active(actual_state)
            self._setting_service_switch = False
        switch_row.set_sensitive(True)
        return False

    # ── Persistence Guard Systemd Timer ────────────────────────────────────────

    def on_persistence_toggled(self, switch_row, _spec) -> None:
        if getattr(self, "_setting_persist_switch", False) or getattr(self, "_resetting", False):
            return
        active = switch_row.get_active()
        interval = self.ui_settings.get("persistence_interval", 30)

        # Only persist confirmed settings (never unconfirmed pending_settings)
        saved = ryzen.load_settings()
        settings_snapshot = dict(self.applied_settings or saved)
        if "_preset" not in settings_snapshot and "_preset" in saved:
            settings_snapshot["_preset"] = saved["_preset"]

        if not ryzen.is_persistence_timer_installed():
            self.ui_settings["persistence_enabled"] = active
            self._save_ui_settings()
            if getattr(self, "persist_interval_row", None):
                self.persist_interval_row.set_sensitive(active)
            self._restart_persistence_timer()
            if active:
                self._show_toast("Persistence Guard enabled (in-app mode; install system units for background persistence).", is_error=False)
            return

        switch_row.set_sensitive(False)

        def run_toggle():
            ok, msg = ryzen.set_persistence_timer_enabled(active, interval=interval, settings_override=settings_snapshot)
            GLib.idle_add(self._on_persistence_toggle_done, ok, msg, active, switch_row)

        threading.Thread(target=run_toggle, daemon=True).start()

    def _on_persistence_toggle_done(self, ok: bool, msg: str, active: bool, switch_row) -> bool:
        switch_row.set_sensitive(True)
        if ok:
            self.ui_settings["persistence_enabled"] = active
            self._save_ui_settings()
            if getattr(self, "persist_interval_row", None):
                self.persist_interval_row.set_sensitive(active)
            self._show_toast(msg, is_error=False)
        elif active:
            # Enable failed: fall back to in-app persistence timer (e.g. old sudoers)
            self.ui_settings["persistence_enabled"] = True
            self._save_ui_settings()
            if getattr(self, "persist_interval_row", None):
                self.persist_interval_row.set_sensitive(True)
            if msg != "not_installed":
                self._show_toast(f"{msg} (falling back to in-app Persistence Guard)", is_error=True)
        else:
            # Disable failed: sync UI back to actual systemd timer state
            actual_enabled = ryzen.is_persistence_timer_enabled()
            self.ui_settings["persistence_enabled"] = actual_enabled
            self._save_ui_settings()
            self._setting_persist_switch = True
            switch_row.set_active(actual_enabled)
            self._setting_persist_switch = False
            if getattr(self, "persist_interval_row", None):
                self.persist_interval_row.set_sensitive(actual_enabled)
            self._show_toast(f"Failed to disable Persistence Guard: {msg}", is_error=True)
        self._restart_persistence_timer()
        return False

    def on_persistence_interval_selected(self, row, _spec) -> None:
        if getattr(self, "_resetting", False):
            return
        idx = row.get_selected()
        values = [5, 10, 30, 60]
        if idx >= len(values):
            return
        seconds = values[idx]
        self.ui_settings["persistence_interval"] = seconds
        self._save_ui_settings()

        if ryzen.is_persistence_timer_installed() and ryzen.is_persistence_timer_enabled():
            def run_interval():
                ok, msg = ryzen.set_persistence_timer_interval(seconds)
                if not ok and msg != "not_installed":
                    GLib.idle_add(self._show_toast, msg, True)
                elif ok:
                    GLib.idle_add(self._show_toast, msg, False)

            threading.Thread(target=run_interval, daemon=True).start()
        else:
            self._restart_persistence_timer()

    # ── Factory Reset ──────────────────────────────────────────────────────────

    def on_factory_reset_clicked(self, _btn) -> None:
        dialog = Adw.AlertDialog.new(
            "Factory Reset and Wipe?",
            (
                "This will:\n"
                " - Delete all saved settings and custom profiles\n"
                " - Disable the boot-apply service\n"
                " - Clear all overrides on the next reboot\n\n"
                "Are you sure you want to continue?"
            ),
        )
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("reset", "Reset Everything")
        dialog.set_default_response("cancel")
        dialog.set_close_response("cancel")
        dialog.set_response_appearance("reset", Adw.ResponseAppearance.DESTRUCTIVE)

        def on_response(_d, response):
            if response == "reset":
                self._execute_factory_reset()

        dialog.connect("response", on_response)
        dialog.present(self.win)

    def _execute_factory_reset(self) -> None:
        self._set_actions_sensitive(False)

        def do_reset():
            ok, msg = ryzen.factory_reset()
            GLib.idle_add(self._on_factory_reset_done, ok, msg)

        threading.Thread(target=do_reset, daemon=True).start()

    def _on_factory_reset_done(self, ok: bool, msg: str) -> bool:
        self._set_actions_sensitive(True)
        if ok:
            had_gfx = any(
                p in self.applied_settings
                for p in ("min-gfxclk", "max-gfxclk", "gfx-clk")
            )
            self.pending_settings.clear()
            self.applied_settings.clear()
            if had_gfx:
                self.gfx_reboot_required = True

            # Reset in-memory UI state cleanly in case the user chooses "Later"
            self._resetting = True
            try:
                self.ui_settings = make_default_ui_settings()
                self.enthusiast_mode = False
                self._update_preset_glow()
                if getattr(self, "switch_auto", None):
                    self.switch_auto.set_active(False)
                if getattr(self, "ac_row", None):
                    self.ac_row.set_sensitive(False)
                if getattr(self, "bat_row", None):
                    self.bat_row.set_sensitive(False)
                if getattr(self, "switch_persist", None):
                    self._setting_persist_switch = True
                    self.switch_persist.set_active(False)
                    self._setting_persist_switch = False
                if getattr(self, "persist_interval_row", None):
                    self.persist_interval_row.set_selected(2)
                    self.persist_interval_row.set_sensitive(False)
                if getattr(self, "row_refresh_rate", None):
                    self.row_refresh_rate.set_selected(0)
                if getattr(self, "switch_startup", None):
                    self._setting_service_switch = True
                    self.switch_startup.set_active(False)
                    self._setting_service_switch = False
                if getattr(self, "switch_enthusiast", None):
                    self.switch_enthusiast.set_active(False)
                self._apply_slider_bounds()
                action_theme = self.lookup_action("theme-color")
                if action_theme:
                    self.on_theme_color_changed(action_theme, GLib.Variant.new_string("default"))
                if getattr(self, "refresh_profiles_list", None):
                    self.refresh_profiles_list()
                if hasattr(self, "reset_sidebar_expanded"):
                    self.reset_sidebar_expanded()
                self._start_refresh_timer()
                self._restart_persistence_timer()
            finally:
                self._resetting = False

            reboot_dialog = Adw.AlertDialog.new(
                "Reset Complete",
                (
                    "Settings have been wiped. A reboot is recommended to clear active "
                    "hardware registers and return to stock behavior.\n\n"
                    "Would you like to reboot now?"
                ),
            )
            reboot_dialog.add_response("later", "Later")
            reboot_dialog.add_response("reboot", "Reboot Now")
            reboot_dialog.set_default_response("reboot")
            reboot_dialog.set_close_response("later")
            reboot_dialog.set_response_appearance("reboot", Adw.ResponseAppearance.SUGGESTED)

            def on_reboot_response(_d, response):
                if response == "reboot":
                    trigger_reboot_async(self)
                else:
                    self._do_refresh_async(force_sync_sliders=True, sync_from_saved=False)

            reboot_dialog.connect("response", on_reboot_response)
            reboot_dialog.present(self.win)
        else:
            self._show_toast(f"Reset failed: {msg}", is_error=True)
        return False

    # ── Enthusiast Mode & Slider Bounds ────────────────────────────────────────

    def _apply_slider_bounds(self) -> None:
        """Apply current Enthusiast Mode and sysfs bounds to all sliders without mutating SETTINGS_PARAMS."""
        for param, row in self._slider_rows.items():
            meta = getattr(row, "_param_meta", None)
            slider = getattr(row, "_slider", None)
            if not meta or not slider:
                continue

            lo, hi, _is_sysfs = get_param_bounds(meta, self.enthusiast_mode, self.supported_params)
            adj = slider.get_adjustment()
            val = adj.get_value()

            row._updating_programmatically = True
            adj.set_lower(lo)
            adj.set_upper(hi)
            clamped = max(lo, min(hi, val))
            if clamped != val:
                adj.set_value(clamped)
                if param in self.pending_settings:
                    self.pending_settings[param] = int(round(clamped))
            row._updating_programmatically = False

            slider.set_tooltip_text(f"Range: {int(lo)} - {int(hi)} {meta['unit']}".strip())
            if hasattr(row, "_update_val_label"):
                row._update_val_label(slider, False)

    def on_enthusiast_toggled(self, switch_row, _spec) -> None:
        if getattr(self, "_resetting", False):
            return
        active = switch_row.get_active()
        if self.enthusiast_mode == active:
            return
        self.enthusiast_mode = active
        self.ui_settings["enthusiast_mode"] = active
        self._save_ui_settings()

        self._apply_slider_bounds()

        if active:
            self._show_toast("Enthusiast Mode enabled: power limits up to 250W and VRM currents up to 500A.", is_error=False)
        else:
            self._show_toast("Enthusiast Mode disabled: ranges reset to standard limits.", is_error=False)

    # ── Mutually Exclusive Parameter Conflict Locking ──────────────────────────

    def _update_conflicts(self) -> None:
        """Lock out conflicting settings (GFX min/max vs forced, CO all vs per-core)."""
        # 1. GFX Clocks
        if getattr(self, "gfx_reboot_required", False):
            for param in ("min-gfxclk", "max-gfxclk", "gfx-clk"):
                row = self._slider_rows.get(param)
                if not row:
                    continue
                meta = getattr(row, "_param_meta", None)
                desc_label = getattr(row, "_desc_label", None)
                if not meta or not desc_label:
                    continue

                escaped_desc = GLib.markup_escape_text(meta["desc"])
                hw_supported = ryzen.is_parameter_supported(param, self.cpu_family, self.supported_params)
                if not hw_supported:
                    row.set_sensitive(False)
                    desc_label.set_markup(
                        f"<span style='italic' size='small'>{escaped_desc} "
                        "<span color='#e01b24' weight='bold' size='small'>(Unsupported on this CPU)</span></span>"
                    )
                    continue

                row.set_sensitive(False)
                desc_label.set_markup(
                    f"<span style='italic' size='small'>{escaped_desc} "
                    "<span color='#e01b24' weight='bold' size='small'>(Reboot required to clear GFX overrides)</span></span>"
                )
        else:
            has_min_max = ("min-gfxclk" in self.pending_settings) or ("max-gfxclk" in self.pending_settings)
            has_forced = "gfx-clk" in self.pending_settings

            for param in ("min-gfxclk", "max-gfxclk", "gfx-clk"):
                row = self._slider_rows.get(param)
                if not row:
                    continue
                meta = getattr(row, "_param_meta", None)
                desc_label = getattr(row, "_desc_label", None)
                if not meta or not desc_label:
                    continue

                escaped_desc = GLib.markup_escape_text(meta["desc"])
                hw_supported = ryzen.is_parameter_supported(param, self.cpu_family, self.supported_params)
                if not hw_supported:
                    row.set_sensitive(False)
                    desc_label.set_markup(
                        f"<span style='italic' size='small'>{escaped_desc} "
                        "<span color='#e01b24' weight='bold' size='small'>(Unsupported on this CPU)</span></span>"
                    )
                    continue

                is_conflicted = False
                conflict_msg = ""
                if param in ("min-gfxclk", "max-gfxclk") and has_forced:
                    is_conflicted = True
                    conflict_msg = "conflicts with Forced iGPU Clock"
                elif param == "gfx-clk" and has_min_max:
                    is_conflicted = True
                    conflict_msg = "conflicts with min/max iGPU Clock"

                if is_conflicted:
                    row._bottom_box.set_sensitive(False)
                    desc_label.set_markup(
                        f"<span style='italic' size='small'>{escaped_desc} "
                        f"<span color='#e01b24' weight='bold' size='small'>(Locked: {conflict_msg})</span></span>"
                    )
                else:
                    row.set_sensitive(True)
                    row._bottom_box.set_sensitive(True)
                    desc_text = escaped_desc
                    if param in ("min-gfxclk", "max-gfxclk"):
                        ryzenadj_native = param in (self.supported_params or set())
                        if not ryzenadj_native and ryzen.is_sysfs_gfx_clk_available():
                            desc_text = (
                                f"{desc_text} <span color='#30d158' weight='bold' size='small'>"
                                "(AMDGPU Sysfs Overdrive - fallback)</span>"
                            )
                    desc_label.set_markup(f"<span style='italic' size='small'>{desc_text}</span>")

        # 2. Curve Optimizer (All Core vs Per Core)
        co_params = [p for p in self._slider_rows.keys() if p == "set-coall" or p.startswith("set-coper-")]
        has_coall = "set-coall" in self.pending_settings
        has_coper = any(p.startswith("set-coper-") for p in self.pending_settings)

        for param in co_params:
            row = self._slider_rows.get(param)
            if not row:
                continue
            meta = getattr(row, "_param_meta", None)
            desc_label = getattr(row, "_desc_label", None)
            if not meta or not desc_label:
                continue

            escaped_desc = GLib.markup_escape_text(meta["desc"])
            hw_supported = ryzen.is_parameter_supported(param, self.cpu_family, self.supported_params)
            if not hw_supported:
                row.set_sensitive(False)
                desc_label.set_markup(
                    f"<span style='italic' size='small'>{escaped_desc} "
                    "<span color='#e01b24' weight='bold' size='small'>(Unsupported on this CPU)</span></span>"
                )
                continue

            is_conflicted = False
            conflict_msg = ""
            if param.startswith("set-coper-") and has_coall:
                is_conflicted = True
                conflict_msg = "conflicts with All Core Offset"
            elif param == "set-coall" and has_coper:
                is_conflicted = True
                conflict_msg = "conflicts with Per Core Offsets"

            if is_conflicted:
                row._bottom_box.set_sensitive(False)
                desc_label.set_markup(
                    f"<span style='italic' size='small'>{escaped_desc} "
                    f"<span color='#e01b24' weight='bold' size='small'>(Locked: {conflict_msg})</span></span>"
                )
            else:
                row.set_sensitive(True)
                row._bottom_box.set_sensitive(True)
                desc_label.set_markup(f"<span style='italic' size='small'>{escaped_desc}</span>")
