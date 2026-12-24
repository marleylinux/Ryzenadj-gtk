"""Unit tests covering core bug fixes in system, params, settings, and ryzen."""
import builtins
import io
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO_ROOT, "src"))

import params
import ryzen
import settings
import system


class TestSecureBootDetection(unittest.TestCase):
    def test_reads_efivars_file_directly_without_data_suffix(self):
        efivar_path = "/sys/firmware/efi/efivars/SecureBoot-8be4df61-93ca-11d2-aa0d-00e098032b8c"
        real_open = builtins.open

        def fake_exists(path):
            return path == efivar_path

        def fake_open(path, mode="r", *args, **kwargs):
            if path == efivar_path and "b" in mode:
                return io.BytesIO(b"\x06\x00\x00\x00\x01")
            return real_open(path, mode, *args, **kwargs)

        with patch("system.os.path.exists", side_effect=fake_exists), \
             patch("builtins.open", side_effect=fake_open):
            diag = system.check_system_lockdown_status()

        self.assertTrue(diag["secure_boot"])


class TestCpuModelDetection(unittest.TestCase):
    def test_ryzen_3700x_not_misidentified_as_strix_or_apu(self):
        with patch.object(params, "_get_cpuinfo", return_value=("amd ryzen 7 3700x 8-core processor", 23)):
            self.assertFalse(params._is_strix_phoenix_hawk("Matisse"))
            self.assertFalse(params._is_mobile_or_apu("Matisse"))

    def test_ryzen_ai_hx_370_detected_as_strix_and_apu(self):
        with patch.object(params, "_get_cpuinfo", return_value=("amd ryzen ai 9 hx 370 w/ radeon 890m", 26)):
            self.assertTrue(params._is_strix_phoenix_hawk("Unknown"))
            self.assertTrue(params._is_mobile_or_apu("Unknown"))


class TestRyzenParsingAndPresetClearing(unittest.TestCase):
    def test_parse_supported_params_ignores_table_dividers_and_nan(self):
        sample = """
CPU Family: Strix Point
|        Name         |   Value   |     Parameter      |
|---------------------|-----------|--------------------|
| STAPM LIMIT         |    54.000 | stapm-limit        |
| PPT LIMIT APU       |       nan | apu-slow-limit     |
| TDC LIMIT VDD       |    60.000 | vrm-current        |
"""
        supported = ryzen._parse_supported_params(sample)
        self.assertEqual(supported, {"stapm-limit", "vrm-current"})

    def test_apply_settings_clears_stale_preset_when_saving(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            cfg = os.path.join(tmpdir, "settings.json")
            with patch.object(settings, "CONFIG_FILE", cfg), \
                 patch.object(ryzen, "CONFIG_FILE", cfg), \
                 patch.object(ryzen, "_run_elevated", return_value=subprocess.CompletedProcess([], 0, "", "")), \
                 patch.object(ryzen, "is_service_enabled", return_value=False), \
                 patch.object(ryzen, "is_persistence_timer_enabled", return_value=False):
                settings.save_settings({"_preset": "power-saving"})
                self.assertEqual(settings.load_settings(), {"_preset": "power-saving"})

                ok, _msg = ryzen.apply_settings(
                    {"stapm-limit": 45000},
                    supported_params={"stapm-limit"},
                    cpu_family="Phoenix",
                    save=True,
                )
                self.assertTrue(ok)
                self.assertEqual(settings.load_settings(), {"stapm-limit": 45000})


class TestServiceAndFactoryReset(unittest.TestCase):
    def test_set_service_enabled_does_not_pass_now(self):
        with patch("settings.os.path.exists", return_value=True), \
             patch.object(settings, "load_settings", return_value={}), \
             patch.object(settings, "_run_elevated", return_value=subprocess.CompletedProcess([], 0, "", "")) as mock_run:
            ok, _msg = settings.set_service_enabled(True)
            self.assertTrue(ok)
            cmd = mock_run.call_args[0][0]
            self.assertEqual(cmd, ["systemctl", "enable", "ryzenadj-gtk-apply.service"])

    def test_factory_reset_reports_service_disable_failure(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            cfg = os.path.join(tmpdir, "settings.json")
            prof = os.path.join(tmpdir, "profiles.json")
            sys_cfg = os.path.join(tmpdir, "sys_settings.json")
            with patch.object(settings, "CONFIG_FILE", cfg), \
                 patch.object(settings, "PROFILES_FILE", prof), \
                 patch.object(settings, "SYSTEM_CONFIG_FILE", sys_cfg), \
                 patch.object(settings, "is_persistence_timer_installed", return_value=True), \
                 patch.object(settings, "set_persistence_timer_enabled", return_value=(False, "sudo failed")), \
                 patch("settings.os.path.exists", return_value=False):
                ok, msg = settings.factory_reset()
                self.assertFalse(ok)
                self.assertIn("sudo failed", msg)

    def test_atomic_write_json_leaves_no_tmp_files(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "settings.json")
            settings._atomic_write_json(path, {"stapm-limit": 35000})
            self.assertEqual(os.listdir(tmpdir), ["settings.json"])


if __name__ == "__main__":
    unittest.main()
