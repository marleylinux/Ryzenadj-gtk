"""Unit tests for pure Python ryzenadj encoding, parsing, validation, and hardware checks."""
import os
import subprocess
import sys
import unittest
from unittest.mock import patch

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO_ROOT, "src"))

import params
import ryzen
import settings
import system


class TestEncodeCoper(unittest.TestCase):
    def test_zen5_strix_point_topology_encoding(self):
        strix_topo = [
            {"ui_idx": 0, "core_id": 0, "l3_rank": 0},
            {"ui_idx": 3, "core_id": 3, "l3_rank": 0},
            {"ui_idx": 4, "core_id": 8, "l3_rank": 1},
            {"ui_idx": 11, "core_id": 15, "l3_rank": 1},
        ]
        self.assertEqual(ryzen._encode_coper(0, -10, topology=strix_topo, cpu_family_num=26), 0x0000FFF6)
        self.assertEqual(ryzen._encode_coper(1, 5, topology=strix_topo, cpu_family_num=26), 0x00300005)
        self.assertEqual(ryzen._encode_coper(2, -10, topology=strix_topo, cpu_family_num=26), 0x1000FFF6)
        self.assertEqual(ryzen._encode_coper(3, -15, topology=strix_topo, cpu_family_num=26), 0x1070FFF1)

    def test_zen2_multi_ccx_encoding(self):
        zen2_topo = [
            {"ui_idx": 0, "core_id": 0, "l3_rank": 0},
            {"ui_idx": 4, "core_id": 4, "l3_rank": 1},
            {"ui_idx": 5, "core_id": 5, "l3_rank": 1},
        ]
        self.assertEqual(ryzen._encode_coper(0, -10, topology=zen2_topo, cpu_family_num=23), 0x0000FFF6)
        self.assertEqual(ryzen._encode_coper(1, -10, topology=zen2_topo, cpu_family_num=23), 0x0100FFF6)
        self.assertEqual(ryzen._encode_coper(2, 10, topology=zen2_topo, cpu_family_num=23), 0x0110000A)

    def test_coper_clamps_range_and_rejects_negative_core(self):
        topo = [{"ui_idx": 0, "core_id": 0, "l3_rank": 0}]
        self.assertEqual(
            ryzen._encode_coper(0, -99, topology=topo, cpu_family_num=25),
            ryzen._encode_coper(0, -30, topology=topo, cpu_family_num=25),
        )
        self.assertEqual(
            ryzen._encode_coper(0, 99, topology=topo, cpu_family_num=25),
            ryzen._encode_coper(0, 30, topology=topo, cpu_family_num=25),
        )
        with self.assertRaises(ValueError):
            ryzen._encode_coper(-1, -10, topology=topo, cpu_family_num=25)


class TestBuildRyzenadjArgs(unittest.TestCase):
    def test_coall_cogfx_encoding_and_clamping(self):
        main_args, coper_args = ryzen._build_ryzenadj_args({
            "set-coall": -50,
            "set-cogfx": 45,
        })
        self.assertEqual(coper_args, [])
        self.assertIn(f"--set-coall={0x100000 - 30}", main_args)
        self.assertIn("--set-cogfx=30", main_args)

        main_zero, _ = ryzen._build_ryzenadj_args({"set-coall": 0})
        self.assertEqual(main_zero, ["--set-coall=0"])

    def test_oc_volt_vid_math_and_enable_oc(self):
        # 1.25V -> (1.55 - 1.25) / 0.00625 = 48
        main_args, _ = ryzen._build_ryzenadj_args({"oc-volt": 1250, "oc-clk": 4200})
        self.assertEqual(main_args[0], "--enable-oc")
        self.assertIn("--oc-volt=48", main_args)
        self.assertIn("--oc-clk=4200", main_args)

        # Clamped to [0, 127]
        high_v, _ = ryzen._build_ryzenadj_args({"oc-volt": 1800})
        self.assertIn("--oc-volt=0", high_v)
        low_v, _ = ryzen._build_ryzenadj_args({"oc-volt": 500})
        self.assertIn("--oc-volt=127", low_v)

    def test_multicore_coper_splitting_and_order(self):
        topo = [{"ui_idx": i, "core_id": i, "l3_rank": 0} for i in range(4)]
        with patch.object(ryzen, "get_physical_core_topology", return_value=topo), \
             patch.object(ryzen, "_get_cpuinfo", return_value=("amd ryzen", 25)), \
             patch.object(ryzen, "_run_elevated", return_value=subprocess.CompletedProcess([], 0, "", "")) as mock_run:
            ok, _msg = ryzen.apply_settings(
                {"stapm-limit": 45000, "set-coper-2": -15, "set-coper-0": -10},
                supported_params={"stapm-limit"},
                cpu_family="Phoenix",
                save=False,
            )
            self.assertTrue(ok)
            cmds = [call.args[0] for call in mock_run.call_args_list]
            self.assertEqual(len(cmds), 3)
            self.assertEqual(cmds[0], ["ryzenadj", "--stapm-limit=45000"])
            self.assertEqual(cmds[1], ["ryzenadj", f"--set-coper={0x0000FFF6}"])
            self.assertEqual(cmds[2], ["ryzenadj", f"--set-coper={0x0020FFF1}"])

    def test_single_coper_combined_with_main_args(self):
        topo = [{"ui_idx": 0, "core_id": 0, "l3_rank": 0}]
        with patch.object(ryzen, "get_physical_core_topology", return_value=topo), \
             patch.object(ryzen, "_get_cpuinfo", return_value=("amd ryzen", 25)), \
             patch.object(ryzen, "_run_elevated", return_value=subprocess.CompletedProcess([], 0, "", "")) as mock_run:
            ok, _msg = ryzen.apply_settings(
                {"stapm-limit": 45000, "set-coper-0": -10},
                supported_params={"stapm-limit"},
                cpu_family="Phoenix",
                save=False,
            )
            self.assertTrue(ok)
            self.assertEqual(mock_run.call_count, 1)
            self.assertEqual(
                mock_run.call_args[0][0],
                ["ryzenadj", "--stapm-limit=45000", f"--set-coper={0x0000FFF6}"],
            )

    def test_coall_and_coper_mutually_exclusive(self):
        with patch.object(ryzen, "_get_cpuinfo", return_value=("amd ryzen", 25)):
            ok, msg = ryzen.apply_settings(
                {"set-coall": -10, "set-coper-0": -10},
                supported_params=set(),
                cpu_family="Phoenix",
                save=False,
            )
            self.assertFalse(ok)
            self.assertIn("together", msg)


class TestRyzenTableParsing(unittest.TestCase):
    SAMPLE_TABLE = """
CPU Family: Strix Point
SMU BIOS Interface Version: 18
|        Name         |   Value   |      Parameter       |
|---------------------|-----------|----------------------|
| STAPM LIMIT         |    54.000 | stapm-limit          |
| STAPM VALUE         |    12.345 |                      |
| PPT LIMIT APU       |       nan | apu-slow-limit       |
| THM VALUE CORE      |    48.500 | tctl-temp            |
| MULTI PARAM         |   100.000 | param-a / param-b    |
| NEGATIVE METRIC     |    -5.500 | neg-param            |
"""

    def test_parse_info_output(self):
        metrics = ryzen._parse_info_output(self.SAMPLE_TABLE)
        self.assertEqual(metrics["STAPM LIMIT"], 54.0)
        self.assertEqual(metrics["STAPM VALUE"], 12.345)
        self.assertEqual(metrics["THM VALUE CORE"], 48.5)
        self.assertEqual(metrics["NEGATIVE METRIC"], -5.5)
        self.assertNotIn("PPT LIMIT APU", metrics)

    def test_parse_supported_params(self):
        supported = ryzen._parse_supported_params(self.SAMPLE_TABLE)
        self.assertEqual(
            supported,
            {"stapm-limit", "tctl-temp", "param-a", "param-b", "neg-param"},
        )


class TestPresetPersistenceHelper(unittest.TestCase):
    def test_build_preset_persist_settings_keeps_non_power_limits(self):
        saved = {
            "stapm-limit": 54000,
            "fast-limit": 65000,
            "slow-limit": 54000,
            "apu-slow-limit": 45000,
            "tctl-temp": 85,
            "set-coall": -15,
            "vrm-current": 80000,
            "_preset": "max-performance",
        }
        result = settings.build_preset_persist_settings("power-saving", saved_settings=saved)
        self.assertEqual(
            result,
            {
                "tctl-temp": 85,
                "set-coall": -15,
                "vrm-current": 80000,
                "_preset": "power-saving",
            },
        )
        # Input dict must not be mutated
        self.assertIn("stapm-limit", saved)

    def test_build_preset_persist_settings_rejects_invalid_preset(self):
        result = settings.build_preset_persist_settings("bogus", saved_settings={"tctl-temp": 80})
        self.assertEqual(result, {"tctl-temp": 80})


class TestDgpuSkinTempSupport(unittest.TestCase):
    def test_strix_igpu_only_blocks_dgpu_skin_temp(self):
        with patch.object(params, "_get_cpuinfo", return_value=("amd ryzen ai 9 hx 370 w/ radeon 890m", 26)), \
             patch.object(params, "_iter_drm_cards", return_value=["/sys/class/drm/card1/device"]):
            self.assertFalse(params.is_parameter_supported("dgpu-skin-temp", "Unknown", {"dgpu-skin-temp"}))
            self.assertFalse(params.is_parameter_supported("dgpu-skin-temp", "Strix Point", {"dgpu-skin-temp"}))

    def test_strix_with_dgpu_allows_dgpu_skin_temp_when_supported(self):
        cards = ["/sys/class/drm/card0/device", "/sys/class/drm/card1/device"]
        with patch.object(params, "_get_cpuinfo", return_value=("amd ryzen ai 9 hx 370 w/ radeon 890m", 26)), \
             patch.object(params, "_iter_drm_cards", return_value=cards):
            self.assertTrue(params.is_parameter_supported("dgpu-skin-temp", "Strix Point", {"dgpu-skin-temp"}))
            self.assertFalse(params.is_parameter_supported("dgpu-skin-temp", "Strix Point", set()))


class TestSysfsAllowedRegex(unittest.TestCase):
    def test_valid_and_invalid_sysfs_paths(self):
        valid = [
            "/sys/class/drm/card0/device/pp_od_clk_voltage",
            "/sys/class/drm/card1/device/power_dpm_force_performance_level",
            "/sys/class/drm/card99/device/pp_od_clk_voltage",
        ]
        for path in valid:
            with self.subTest(valid=path):
                self.assertIsNotNone(system._SYSFS_ALLOWED_RE.match(path))

        invalid = [
            "/sys/class/drm/card00/device/pp_od_clk_voltage",
            "/sys/class/drm/card01/device/pp_od_clk_voltage",
            "/sys/class/drm/card100/device/pp_od_clk_voltage",
            "/sys/class/drm/card0/device/pp_dpm_sclk",
            "/sys/class/drm/card0/../card0/device/pp_od_clk_voltage",
            "/etc/sudoers.d/ryzenadj-gtk",
        ]
        for path in invalid:
            with self.subTest(invalid=path):
                self.assertIsNone(system._SYSFS_ALLOWED_RE.match(path))


if __name__ == "__main__":
    unittest.main()
