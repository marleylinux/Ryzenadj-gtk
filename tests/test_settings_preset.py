"""Tests for _preset persistence in settings validation."""
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO_ROOT, "src"))

import settings


class TestPresetPersistence(unittest.TestCase):
    def test_validate_param_dict_preset_handling(self):
        raw = {
            "stapm-limit": 45000,
            "_preset": "max-performance",
            "bogus_str": "drop-me",
            "bogus_bool": True,
        }
        # Profiles (allow_preset=False) must strip _preset
        self.assertEqual(settings._validate_param_dict(raw), {"stapm-limit": 45000})

        # Settings (allow_preset=True) keep valid _preset and drop other strings/bools
        self.assertEqual(
            settings._validate_param_dict(raw, allow_preset=True),
            {"stapm-limit": 45000, "_preset": "max-performance"},
        )

        # Invalid _preset values are still rejected
        self.assertEqual(
            settings._validate_param_dict({"_preset": "turbo-garbage"}, allow_preset=True),
            {},
        )

    def test_save_and_load_settings_preserves_preset_only_config(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            cfg = os.path.join(tmpdir, "settings.json")
            with patch.object(settings, "CONFIG_FILE", cfg):
                settings.save_settings({"_preset": "power-saving"})
                self.assertEqual(settings.load_settings(), {"_preset": "power-saving"})


if __name__ == "__main__":
    unittest.main()
