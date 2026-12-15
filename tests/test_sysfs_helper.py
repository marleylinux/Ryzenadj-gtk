"""Tests verifying ryzenadj-gtk-sysfs.sh rejects disallowed arguments."""
import os
import subprocess
import sys
import unittest
from unittest.mock import patch

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HELPER = os.path.join(REPO_ROOT, "src", "ryzenadj-gtk-sysfs.sh")
sys.path.insert(0, os.path.join(REPO_ROOT, "src"))

import system


class TestSysfsHelper(unittest.TestCase):
    def _run_helper(self, *args: str, stdin: str = "test\n") -> subprocess.CompletedProcess:
        return subprocess.run(
            [HELPER, *args],
            input=stdin,
            capture_output=True,
            text=True,
            timeout=5,
        )

    def test_rejects_wrong_arg_count(self):
        cases = [
            (),
            ("card0",),
            ("card0", "pp_od_clk_voltage", "/etc/sudoers.d/pwn"),
            ("card0", "power_dpm_force_performance_level", "-a", "/tmp/pwn"),
        ]
        for args in cases:
            with self.subTest(args=args):
                res = self._run_helper(*args)
                self.assertNotEqual(res.returncode, 0)
                self.assertIn("Usage:", res.stderr)

    def test_rejects_bad_card_names(self):
        bad_cards = [
            "",
            "card",
            "card00",
            "card01",
            "card100",
            "card-1",
            "carda",
            "card*",
            "card0/../card0",
            "card0 /etc/passwd",
            "card0\n",
            "-a",
            "../etc",
        ]
        for card in bad_cards:
            with self.subTest(card=card):
                res = self._run_helper(card, "pp_od_clk_voltage")
                self.assertNotEqual(res.returncode, 0)
                self.assertIn("Invalid card", res.stderr)

    def test_rejects_bad_filenames(self):
        bad_files = [
            "",
            "pp_dpm_sclk",
            "uevent",
            "../pp_od_clk_voltage",
            "pp_od_clk_voltage/extra",
            "pp_od_clk_voltage /etc/sudoers.d/pwn",
            "pp_od_clk_voltage\n",
            "power_dpm_force_performance_level\n",
            "--append",
            "*",
        ]
        for filename in bad_files:
            with self.subTest(filename=filename):
                res = self._run_helper("card0", filename)
                self.assertNotEqual(res.returncode, 0)
                self.assertIn("Invalid target file", res.stderr)

    def test_rejects_missing_sysfs_target(self):
        res = self._run_helper("card99", "pp_od_clk_voltage")
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("Target sysfs file not found", res.stderr)

    def test_python_wrapper_rejects_disallowed_paths(self):
        bad_paths = [
            "/etc/sudoers.d/pwn",
            "/sys/class/drm/card00/device/pp_od_clk_voltage",
            "/sys/class/drm/card100/device/pp_od_clk_voltage",
            "/sys/class/drm/card0/device/uevent",
            "/sys/class/drm/card0/device/pp_od_clk_voltage /etc/shadow",
        ]
        with patch("system.subprocess.run") as mock_run:
            for path in bad_paths:
                with self.subTest(path=path):
                    self.assertFalse(system._sysfs_tee_write(path, "manual"))
            mock_run.assert_not_called()

    def test_python_wrapper_calls_helper_with_split_args(self):
        with patch("system.os.geteuid", return_value=1000), patch(
            "system.subprocess.run"
        ) as mock_run:
            mock_run.return_value = subprocess.CompletedProcess(
                args=[], returncode=0, stdout="", stderr=""
            )
            ok = system._sysfs_tee_write(
                "/sys/class/drm/card1/device/power_dpm_force_performance_level",
                "manual",
            )
            self.assertTrue(ok)
            cmd = mock_run.call_args[0][0]
            self.assertEqual(
                cmd,
                [
                    "sudo",
                    "-n",
                    "/usr/share/ryzenadj-gtk/ryzenadj-gtk-sysfs.sh",
                    "card1",
                    "power_dpm_force_performance_level",
                ],
            )


if __name__ == "__main__":
    unittest.main()
